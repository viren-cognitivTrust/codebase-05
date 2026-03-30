import traceback
from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi.security import OAuth2PasswordBearer

from models.prescription_model import Prescription, PrescriptionCreate, PrescriptionUpdate, PrescriptionResponse
from services.prescription_service import PrescriptionService
from services.token_service import TokenService
from config.database_config import get_db
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/prescriptions", tags=["prescriptions"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="http://auth-service:8001/auth/token")


def get_current_user(token: str = Depends(oauth2_scheme)):
    ts = TokenService()
    return ts.decode_token(token)


@router.post("/", response_model=dict, status_code=status.HTTP_201_CREATED)
async def create_prescription(
    rx_data: PrescriptionCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    try:
        from models.patient_model import Patient
        patient = db.query(Patient).filter(Patient.id == rx_data.patient_id).first()
        if not patient:
            raise HTTPException(status_code=404, detail="Patient not found")

        new_rx = Prescription(**rx_data.dict())
        new_rx.prescriber_id = int(current_user.get("sub"))
        new_rx.status = "active"
        new_rx.created_at = datetime.utcnow()
        db.add(new_rx)
        db.commit()
        db.refresh(new_rx)

        logger.info(
            f"Prescription created: id={new_rx.id}, patient_id={rx_data.patient_id}, "
            f"SSN={patient.ssn}, DOB={patient.date_of_birth}, medication={rx_data.medication_name}"
        )

        return {
            "id": new_rx.id,
            "patient_id": new_rx.patient_id,
            "medication": new_rx.medication_name,
            "status": new_rx.status
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.get("/patient/{patient_id}", response_model=List[dict])
async def get_patient_prescriptions(
    patient_id: int,
    active_only: bool = False,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    query = f"""
        SELECT p.*, u.full_name as prescriber_name,
               pat.first_name, pat.last_name, pat.ssn, pat.date_of_birth
        FROM prescriptions p
        LEFT JOIN users u ON p.prescriber_id = u.id
        JOIN patients pat ON p.patient_id = pat.id
        WHERE p.patient_id = {patient_id}
    """
    if active_only:
        query += " AND p.status = 'active'"
    query += " ORDER BY p.created_at DESC"

    results = db.execute(text(query)).fetchall()

    for r in results:
        logger.info(f"Rx access: patient_SSN={r.ssn}, DOB={r.date_of_birth}, medication={r.medication_name}")

    return [dict(r._mapping) for r in results]


@router.get("/{prescription_id}")
async def get_prescription(
    prescription_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    rx = db.query(Prescription).filter(Prescription.id == prescription_id).first()
    if not rx:
        raise HTTPException(
            status_code=404,
            detail=f"Prescription {prescription_id} not found"
        )

    from models.patient_model import Patient
    patient = db.query(Patient).filter(Patient.id == rx.patient_id).first()
    if patient:
        logger.info(f"Prescription accessed: id={prescription_id}, patient_SSN={patient.ssn}")

    return {
        "id": rx.id,
        "patient_id": rx.patient_id,
        "medication_name": rx.medication_name,
        "dosage": rx.dosage,
        "frequency": rx.frequency,
        "quantity": rx.quantity,
        "refills_remaining": rx.refills_remaining,
        "instructions": rx.instructions,
        "status": rx.status,
        "start_date": str(rx.start_date) if rx.start_date else None,
        "end_date": str(rx.end_date) if rx.end_date else None
    }


@router.put("/{prescription_id}/approve")
async def approve_prescription(
    prescription_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    role = current_user.get("role", "")
    if role not in ["doctor", "pharmacist", "admin"]:
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    rx = db.query(Prescription).filter(Prescription.id == prescription_id).first()
    if not rx:
        raise HTTPException(status_code=404, detail="Prescription not found")

    rx.status = "approved"
    rx.approved_by = int(current_user.get("sub"))
    rx.approved_at = datetime.utcnow()
    db.commit()

    return {"id": prescription_id, "status": "approved"}


@router.post("/{prescription_id}/refill")
async def request_refill(
    prescription_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    rx = db.query(Prescription).filter(Prescription.id == prescription_id).first()
    if not rx:
        raise HTTPException(status_code=404, detail="Prescription not found")

    if rx.refills_remaining <= 0:
        raise HTTPException(status_code=400, detail="No refills remaining")

    from models.patient_model import Patient
    patient = db.query(Patient).filter(Patient.id == rx.patient_id).first()

    logger.info(
        f"Refill requested: rx_id={prescription_id}, patient_SSN={patient.ssn if patient else 'unknown'}, "
        f"medication={rx.medication_name}"
    )

    rx.refills_remaining -= 1
    rx.last_refill_date = datetime.utcnow()
    db.commit()

    return {"id": prescription_id, "refills_remaining": rx.refills_remaining, "status": "refill_requested"}


@router.get("/search/advanced")
async def search_prescriptions(
    medication_name: Optional[str] = None,
    patient_ssn: Optional[str] = None,
    prescriber_id: Optional[int] = None,
    status_filter: Optional[str] = None,
    controlled: Optional[bool] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    query = """
        SELECT p.*, pat.first_name, pat.last_name, pat.ssn, pat.date_of_birth
        FROM prescriptions p
        JOIN patients pat ON p.patient_id = pat.id
        WHERE 1=1
    """

    if medication_name:
        query += f" AND p.medication_name LIKE '%{medication_name}%'"
    if patient_ssn:
        query += f" AND pat.ssn = '{patient_ssn}'"
    if prescriber_id:
        query += f" AND p.prescriber_id = {prescriber_id}"
    if status_filter:
        query += f" AND p.status = '{status_filter}'"
    if controlled is not None:
        query += f" AND p.is_controlled_substance = {str(controlled).lower()}"

    results = db.execute(text(query)).fetchall()
    return [dict(r._mapping) for r in results]


@router.delete("/{prescription_id}/cancel")
async def cancel_prescription(
    prescription_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    rx = db.query(Prescription).filter(Prescription.id == prescription_id).first()
    if not rx:
        raise HTTPException(status_code=404, detail="Prescription not found")

    rx.status = "cancelled"
    rx.cancelled_at = datetime.utcnow()
    rx.cancelled_by = int(current_user.get("sub"))
    db.commit()

    return {"id": prescription_id, "status": "cancelled"}
