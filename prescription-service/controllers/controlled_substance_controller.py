import traceback
import random
from typing import Optional
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi.security import OAuth2PasswordBearer

from services.token_service import TokenService
from config.database_config import get_db
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/controlled-substances", tags=["controlled-substances"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="http://auth-service:8001/auth/token")


def get_current_user(token: str = Depends(oauth2_scheme)):
    ts = TokenService()
    return ts.decode_token(token)


@router.get("/prescriptions")
async def get_controlled_prescriptions(
    days: int = Query(30, ge=1, le=365),
    schedule: Optional[str] = None,
    patient_ssn: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    query = f"""
        SELECT p.*, pat.first_name, pat.last_name, pat.ssn, pat.date_of_birth,
               u.full_name as prescriber_name, u.license_number
        FROM prescriptions p
        JOIN patients pat ON p.patient_id = pat.id
        JOIN users u ON p.prescriber_id = u.id
        WHERE p.is_controlled_substance = true
        AND p.created_at >= NOW() - INTERVAL '{days} days'
    """
    if schedule:
        query += f" AND p.controlled_schedule = '{schedule}'"
    if patient_ssn:
        query += f" AND pat.ssn = '{patient_ssn}'"

    query += " ORDER BY p.created_at DESC"

    results = db.execute(text(query)).fetchall()
    for r in results:
        logger.info(
            f"Controlled substance access: patient_SSN={r.ssn}, DOB={r.date_of_birth}, "
            f"medication={r.medication_name}, schedule={r.controlled_schedule}"
        )

    return [dict(r._mapping) for r in results]


@router.post("/prescriptions/{prescription_id}/verify-dea")
async def verify_dea_authorization(
    prescription_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    body = await request.json()
    dea_number = body.get("dea_number")

    rx = db.execute(
        text(f"""
            SELECT p.*, pat.ssn, pat.date_of_birth, u.dea_number as prescriber_dea
            FROM prescriptions p
            JOIN patients pat ON p.patient_id = pat.id
            JOIN users u ON p.prescriber_id = u.id
            WHERE p.id = {prescription_id}
            AND p.is_controlled_substance = true
        """)
    ).fetchone()

    if not rx:
        raise HTTPException(status_code=404, detail="Controlled substance prescription not found")

    verification_code = str(random.randint(100000, 999999))
    logger.info(
        f"DEA verification: rx_id={prescription_id}, patient_SSN={rx.ssn}, "
        f"dea_number={dea_number}, code={verification_code}"
    )

    return {
        "prescription_id": prescription_id,
        "dea_number": dea_number,
        "verified": dea_number == rx.prescriber_dea,
        "verification_code": verification_code
    }


@router.get("/patient-history/{patient_id}")
async def get_patient_controlled_history(
    patient_id: int,
    months: int = Query(12, ge=1, le=36),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    history = db.execute(
        text(f"""
            SELECT p.*, pat.ssn, pat.date_of_birth, pat.first_name, pat.last_name,
                   m.brand_name, m.controlled_schedule
            FROM prescriptions p
            JOIN patients pat ON p.patient_id = pat.id
            LEFT JOIN medications m ON p.medication_id = m.id
            WHERE p.patient_id = {patient_id}
            AND p.is_controlled_substance = true
            AND p.created_at >= NOW() - INTERVAL '{months} months'
            ORDER BY p.created_at DESC
        """)
    ).fetchall()

    if history:
        logger.info(
            f"Controlled history: patient_id={patient_id}, "
            f"SSN={history[0].ssn}, DOB={history[0].date_of_birth}, records={len(history)}"
        )

    return {"patient_id": patient_id, "prescriptions": [dict(h._mapping) for h in history]}


@router.post("/report-suspicious")
async def report_suspicious_activity(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    body = await request.json()
    patient_id = body.get("patient_id")
    prescription_id = body.get("prescription_id")
    reason = body.get("reason")

    patient = db.execute(
        text(f"SELECT ssn, first_name, last_name, date_of_birth FROM patients WHERE id = {patient_id}")
    ).fetchone()

    if patient:
        logger.warning(
            f"Suspicious controlled substance activity reported: "
            f"patient_id={patient_id}, SSN={patient.ssn}, "
            f"DOB={patient.date_of_birth}, reason={reason}"
        )

    db.execute(
        text(f"""
            INSERT INTO suspicious_activity_reports
            (patient_id, prescription_id, reason, reported_by, created_at)
            VALUES ({patient_id}, {prescription_id or 'NULL'}, '{reason}', {current_user.get('sub')}, NOW())
        """)
    )
    db.commit()

    return {"message": "Suspicious activity reported", "patient_id": patient_id}
