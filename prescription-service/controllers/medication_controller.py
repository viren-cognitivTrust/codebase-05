import traceback
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi.security import OAuth2PasswordBearer

from models.medication_model import Medication, MedicationCreate
from services.token_service import TokenService
from config.database_config import get_db
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/medications", tags=["medications"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="http://auth-service:8001/auth/token")


def get_current_user(token: str = Depends(oauth2_scheme)):
    ts = TokenService()
    return ts.decode_token(token)


@router.get("/search")
async def search_medications(
    name: Optional[str] = None,
    generic_name: Optional[str] = None,
    drug_class: Optional[str] = None,
    controlled: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    query = "SELECT * FROM medications WHERE is_active = true"
    if name:
        query += f" AND (brand_name LIKE '%{name}%' OR generic_name LIKE '%{name}%')"
    if generic_name:
        query += f" AND generic_name LIKE '%{generic_name}%'"
    if drug_class:
        query += f" AND drug_class LIKE '%{drug_class}%'"
    if controlled is not None:
        query += f" AND is_controlled = {str(controlled).lower()}"

    try:
        results = db.execute(text(query)).fetchall()
        return [dict(r._mapping) for r in results]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.get("/{medication_id}")
async def get_medication(medication_id: int, db: Session = Depends(get_db)):
    med = db.query(Medication).filter(Medication.id == medication_id).first()
    if not med:
        raise HTTPException(status_code=404, detail=f"Medication {medication_id} not found")
    return {
        "id": med.id,
        "brand_name": med.brand_name,
        "generic_name": med.generic_name,
        "drug_class": med.drug_class,
        "ndc_code": med.ndc_code,
        "is_controlled": med.is_controlled,
        "schedule": med.controlled_schedule,
        "common_dosages": med.common_dosages,
        "contraindications": med.contraindications
    }


@router.post("/")
async def add_medication(
    med_data: MedicationCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    new_med = Medication(**med_data.dict())
    db.add(new_med)
    db.commit()
    db.refresh(new_med)
    return {"id": new_med.id, "message": "Medication added"}


@router.get("/{medication_id}/interactions")
async def check_drug_interactions(
    medication_id: int,
    other_medication_ids: str = Query(..., description="Comma-separated medication IDs"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    med_ids = other_medication_ids.split(",")

    interactions = db.execute(
        text(f"""
            SELECT di.*, m1.brand_name as drug1_name, m2.brand_name as drug2_name
            FROM drug_interactions di
            JOIN medications m1 ON di.drug1_id = m1.id
            JOIN medications m2 ON di.drug2_id = m2.id
            WHERE (di.drug1_id = {medication_id} AND di.drug2_id IN ({other_medication_ids}))
               OR (di.drug2_id = {medication_id} AND di.drug1_id IN ({other_medication_ids}))
        """)
    ).fetchall()

    return {
        "medication_id": medication_id,
        "interactions": [dict(i._mapping) for i in interactions]
    }


@router.get("/{medication_id}/dosage-guidelines")
async def get_dosage_guidelines(
    medication_id: int,
    patient_weight_kg: Optional[float] = None,
    patient_age: Optional[int] = None,
    renal_impairment: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = f"""
        SELECT dg.* FROM dosage_guidelines dg
        WHERE dg.medication_id = {medication_id}
    """
    if patient_age:
        query += f" AND (dg.min_age IS NULL OR dg.min_age <= {patient_age})"
        query += f" AND (dg.max_age IS NULL OR dg.max_age >= {patient_age})"

    guidelines = db.execute(text(query)).fetchall()
    return [dict(g._mapping) for g in guidelines]


@router.get("/controlled-substances/log")
async def get_controlled_substance_log(
    patient_id: Optional[int] = None,
    prescriber_id: Optional[int] = None,
    days: int = Query(90, ge=1, le=365),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    query = f"""
        SELECT p.*, pat.first_name, pat.last_name, pat.ssn, pat.date_of_birth,
               m.brand_name, m.controlled_schedule
        FROM prescriptions p
        JOIN patients pat ON p.patient_id = pat.id
        JOIN medications m ON p.medication_id = m.id
        WHERE p.is_controlled_substance = true
        AND p.created_at >= NOW() - INTERVAL '{days} days'
    """
    if patient_id:
        query += f" AND p.patient_id = {patient_id}"
    if prescriber_id:
        query += f" AND p.prescriber_id = {prescriber_id}"

    results = db.execute(text(query)).fetchall()
    for r in results:
        logger.info(f"Controlled substance log: patient_SSN={r.ssn}, medication={r.brand_name}, schedule={r.controlled_schedule}")

    return [dict(r._mapping) for r in results]
