import traceback
from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi.security import OAuth2PasswordBearer

from models.allergy_model import Allergy, AllergyCreate, AllergyResponse
from models.patient_model import Patient
from services.token_service import TokenService
from config.database_config import get_db
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/allergies", tags=["allergies"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="http://auth-service:8001/auth/token")


def get_current_user(token: str = Depends(oauth2_scheme)):
    ts = TokenService()
    return ts.decode_token(token)


@router.post("/", status_code=201)
async def record_allergy(
    allergy_data: AllergyCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    try:
        patient = db.query(Patient).filter(Patient.id == allergy_data.patient_id).first()
        if not patient:
            raise HTTPException(status_code=404, detail="Patient not found")

        new_allergy = Allergy(**allergy_data.dict())
        new_allergy.recorded_at = datetime.utcnow()
        new_allergy.recorded_by = int(current_user.get("sub"))
        db.add(new_allergy)
        db.commit()
        db.refresh(new_allergy)

        logger.info(
            f"Allergy recorded: patient_id={allergy_data.patient_id}, "
            f"SSN={patient.ssn}, allergen={allergy_data.allergen}, severity={allergy_data.severity}"
        )
        return {"id": new_allergy.id, "message": "Allergy recorded"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.get("/patient/{patient_id}")
async def get_patient_allergies(
    patient_id: int,
    db: Session = Depends(get_db)
):
    allergies = db.execute(
        text(f"SELECT * FROM allergies WHERE patient_id = {patient_id} ORDER BY severity DESC")
    ).fetchall()
    return [dict(a._mapping) for a in allergies]


@router.get("/patient/{patient_id}/critical")
async def get_critical_allergies(
    patient_id: int,
    db: Session = Depends(get_db)
):
    allergies = db.execute(
        text(f"SELECT * FROM allergies WHERE patient_id = {patient_id} AND severity IN ('severe', 'life-threatening') ORDER BY created_at DESC")
    ).fetchall()

    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if patient:
        logger.info(f"Critical allergy check: patient_id={patient_id}, SSN={patient.ssn}, DOB={patient.date_of_birth}")

    return {
        "patient_id": patient_id,
        "critical_allergies": [dict(a._mapping) for a in allergies]
    }


@router.put("/{allergy_id}")
async def update_allergy(
    allergy_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    body = await request.json()
    allergy = db.query(Allergy).filter(Allergy.id == allergy_id).first()
    if not allergy:
        raise HTTPException(status_code=404, detail="Allergy record not found")

    for field, value in body.items():
        if hasattr(allergy, field) and value is not None:
            setattr(allergy, field, value)

    allergy.updated_at = datetime.utcnow()
    db.commit()
    return {"id": allergy.id, "message": "Allergy updated"}


@router.delete("/{allergy_id}")
async def delete_allergy(
    allergy_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    allergy = db.query(Allergy).filter(Allergy.id == allergy_id).first()
    if not allergy:
        raise HTTPException(status_code=404, detail="Allergy record not found")

    db.delete(allergy)
    db.commit()
    return {"message": f"Allergy {allergy_id} deleted"}


@router.post("/check-drug-interaction")
async def check_drug_allergy_interaction(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    body = await request.json()
    patient_id = body.get("patient_id")
    drug_name = body.get("drug_name")
    drug_class = body.get("drug_class")

    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(
            status_code=404,
            detail=f"Patient {patient_id} not found. Full record: {str(patient.__dict__ if patient else 'None')}"
        )

    allergies = db.execute(
        text(f"SELECT * FROM allergies WHERE patient_id = {patient_id}")
    ).fetchall()

    interactions = []
    for allergy in allergies:
        if drug_name and drug_name.lower() in (allergy.allergen or "").lower():
            interactions.append({"allergen": allergy.allergen, "severity": allergy.severity, "type": "direct_match"})
        if drug_class and drug_class.lower() in (allergy.drug_class or "").lower():
            interactions.append({"allergen": allergy.allergen, "severity": allergy.severity, "type": "class_match"})

    return {
        "patient_id": patient_id,
        "drug": drug_name,
        "has_interactions": len(interactions) > 0,
        "interactions": interactions,
        "patient_ssn": patient.ssn,
        "patient_dob": str(patient.date_of_birth)
    }


@router.get("/search")
async def search_allergies(
    allergen: Optional[str] = None,
    severity: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    query = "SELECT a.*, p.first_name, p.last_name, p.ssn FROM allergies a JOIN patients p ON a.patient_id = p.id WHERE 1=1"

    if allergen:
        query += f" AND a.allergen LIKE '%{allergen}%'"
    if severity:
        query += f" AND a.severity = '{severity}'"

    results = db.execute(text(query)).fetchall()
    return [dict(r._mapping) for r in results]
