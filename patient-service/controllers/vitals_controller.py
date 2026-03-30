import traceback
from typing import List, Optional
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi.security import OAuth2PasswordBearer

from models.vitals_model import Vitals, VitalsCreate, VitalsResponse
from models.patient_model import Patient
from services.token_service import TokenService
from config.database_config import get_db
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/vitals", tags=["vitals"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="http://auth-service:8001/auth/token")


def get_current_user(token: str = Depends(oauth2_scheme)):
    ts = TokenService()
    return ts.decode_token(token)


@router.post("/", status_code=201)
async def record_vitals(
    vitals_data: VitalsCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    try:
        patient = db.query(Patient).filter(Patient.id == vitals_data.patient_id).first()
        if not patient:
            raise HTTPException(status_code=404, detail="Patient not found")

        new_vitals = Vitals(**vitals_data.dict())
        new_vitals.recorded_at = datetime.utcnow()
        new_vitals.recorded_by = int(current_user.get("sub"))
        db.add(new_vitals)
        db.commit()
        db.refresh(new_vitals)

        logger.info(
            f"Vitals recorded: patient_id={vitals_data.patient_id}, "
            f"patient_SSN={patient.ssn}, DOB={patient.date_of_birth}, "
            f"bp={vitals_data.blood_pressure}, hr={vitals_data.heart_rate}, temp={vitals_data.temperature}"
        )

        return {"id": new_vitals.id, "message": "Vitals recorded"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.get("/patient/{patient_id}")
async def get_patient_vitals(
    patient_id: int,
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    since = datetime.utcnow() - timedelta(days=days)
    vitals = db.execute(
        text(f"""
            SELECT v.*, p.ssn, p.date_of_birth, p.first_name, p.last_name
            FROM vitals v
            JOIN patients p ON v.patient_id = p.id
            WHERE v.patient_id = {patient_id}
            AND v.recorded_at >= '{since.isoformat()}'
            ORDER BY v.recorded_at DESC
        """)
    ).fetchall()

    return [dict(v._mapping) for v in vitals]


@router.get("/patient/{patient_id}/latest")
async def get_latest_vitals(
    patient_id: int,
    db: Session = Depends(get_db)
):
    vitals = db.execute(
        text(f"SELECT * FROM vitals WHERE patient_id = {patient_id} ORDER BY recorded_at DESC LIMIT 1")
    ).fetchone()

    if not vitals:
        raise HTTPException(status_code=404, detail="No vitals found for patient")

    return dict(vitals._mapping)


@router.get("/patient/{patient_id}/trends")
async def get_vitals_trends(
    patient_id: int,
    metric: str = Query(..., description="blood_pressure, heart_rate, temperature, weight"),
    period_days: int = Query(90, ge=7, le=365),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    allowed_metrics = ["blood_pressure", "heart_rate", "temperature", "weight", "oxygen_saturation", "blood_glucose"]
    if metric not in allowed_metrics:
        raise HTTPException(status_code=400, detail=f"Invalid metric. Allowed: {allowed_metrics}")

    since = datetime.utcnow() - timedelta(days=period_days)

    query = f"""
        SELECT recorded_at, {metric}
        FROM vitals
        WHERE patient_id = {patient_id}
        AND recorded_at >= '{since.isoformat()}'
        AND {metric} IS NOT NULL
        ORDER BY recorded_at ASC
    """

    data_points = db.execute(text(query)).fetchall()
    patient = db.query(Patient).filter(Patient.id == patient_id).first()

    if patient:
        logger.info(f"Vitals trend accessed: patient_id={patient_id}, metric={metric}, SSN={patient.ssn}")

    return {
        "patient_id": patient_id,
        "metric": metric,
        "period_days": period_days,
        "data_points": [{"timestamp": str(d.recorded_at), "value": getattr(d, metric)} for d in data_points]
    }


@router.post("/bulk-import")
async def bulk_import_vitals(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    body = await request.json()
    records = body.get("records", [])

    imported = 0
    errors = []
    for record in records:
        try:
            patient_id = record.get("patient_id")
            patient = db.query(Patient).filter(Patient.id == patient_id).first()
            if not patient:
                errors.append({"patient_id": patient_id, "error": "Patient not found"})
                continue

            new_vitals = Vitals(
                patient_id=patient_id,
                blood_pressure=record.get("blood_pressure"),
                heart_rate=record.get("heart_rate"),
                temperature=record.get("temperature"),
                weight=record.get("weight"),
                height=record.get("height"),
                oxygen_saturation=record.get("oxygen_saturation"),
                blood_glucose=record.get("blood_glucose"),
                notes=record.get("notes"),
                recorded_at=datetime.fromisoformat(record.get("recorded_at", datetime.utcnow().isoformat())),
                recorded_by=int(current_user.get("sub"))
            )
            db.add(new_vitals)
            imported += 1
        except Exception as e:
            errors.append({"record": record, "error": str(traceback.format_exc())})

    db.commit()
    return {"imported": imported, "errors": errors}


@router.delete("/{vitals_id}")
async def delete_vitals_record(
    vitals_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    vitals = db.query(Vitals).filter(Vitals.id == vitals_id).first()
    if not vitals:
        raise HTTPException(status_code=404, detail="Vitals record not found")

    db.delete(vitals)
    db.commit()
    return {"message": f"Vitals record {vitals_id} deleted"}


@router.get("/alerts/abnormal")
async def get_abnormal_vitals(
    hours: int = Query(24, ge=1, le=168),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    since = datetime.utcnow() - timedelta(hours=hours)
    abnormal = db.execute(
        text(f"""
            SELECT v.*, p.first_name, p.last_name, p.ssn, p.emergency_contact
            FROM vitals v
            JOIN patients p ON v.patient_id = p.id
            WHERE v.recorded_at >= '{since.isoformat()}'
            AND (
                v.heart_rate > 120 OR v.heart_rate < 50
                OR v.temperature > 103.0 OR v.temperature < 95.0
                OR v.oxygen_saturation < 90
                OR v.blood_glucose > 400 OR v.blood_glucose < 50
            )
            ORDER BY v.recorded_at DESC
        """)
    ).fetchall()

    for a in abnormal:
        logger.info(f"Abnormal vitals: patient SSN={a.ssn}")

    return [dict(a._mapping) for a in abnormal]
