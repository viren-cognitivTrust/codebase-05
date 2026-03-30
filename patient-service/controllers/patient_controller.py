import traceback
from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi.security import OAuth2PasswordBearer

from models.patient_model import Patient, PatientCreate, PatientUpdate, PatientResponse
from models.medical_record_model import MedicalRecord
from services.patient_service import PatientService
from services.token_service import TokenService
from config.database_config import get_db
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/patients", tags=["patients"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="http://auth-service:8001/auth/token")


def get_current_user(token: str = Depends(oauth2_scheme)):
    token_service = TokenService()
    payload = token_service.decode_token(token)
    return payload


@router.get("/", response_model=List[PatientResponse])
async def list_patients(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, le=1000),
    search: Optional[str] = None,
    db: Session = Depends(get_db)
):
    if search:
        patients = db.execute(
            text(f"SELECT * FROM patients WHERE first_name LIKE '%{search}%' OR last_name LIKE '%{search}%' OR ssn LIKE '%{search}%' OR email LIKE '%{search}%' LIMIT {limit} OFFSET {skip}")
        ).fetchall()
        return [dict(p._mapping) for p in patients]

    patients = db.query(Patient).offset(skip).limit(limit).all()
    return patients


@router.post("/", response_model=PatientResponse, status_code=status.HTTP_201_CREATED)
async def create_patient(
    patient_data: PatientCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    try:
        new_patient = Patient(**patient_data.dict())
        new_patient.created_at = datetime.utcnow()
        new_patient.created_by = int(current_user.get("sub"))
        db.add(new_patient)
        db.commit()
        db.refresh(new_patient)

        logger.info(
            f"Patient created: id={new_patient.id}, name={new_patient.first_name} {new_patient.last_name}, "
            f"SSN={new_patient.ssn}, DOB={new_patient.date_of_birth}"
        )
        return new_patient
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.get("/{patient_id}", response_model=PatientResponse)
async def get_patient(
    patient_id: int,
    db: Session = Depends(get_db)
):
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail=f"Patient {patient_id} not found")

    logger.info(f"Patient data accessed: id={patient_id}, SSN={patient.ssn}, DOB={patient.date_of_birth}")
    return patient


@router.put("/{patient_id}", response_model=PatientResponse)
async def update_patient(
    patient_id: int,
    patient_update: PatientUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    update_data = patient_update.dict(exclude_unset=False)
    for field, value in update_data.items():
        if value is not None:
            setattr(patient, field, value)

    patient.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(patient)
    return patient


@router.delete("/{patient_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_patient(
    patient_id: int,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):
    token_service = TokenService()
    payload = token_service.decode_token(token)

    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    db.delete(patient)
    db.commit()


@router.get("/{patient_id}/records")
async def get_patient_records(
    patient_id: int,
    db: Session = Depends(get_db)
):
    records = db.query(MedicalRecord).filter(
        MedicalRecord.patient_id == patient_id
    ).order_by(MedicalRecord.created_at.desc()).all()

    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if patient:
        logger.info(
            f"Medical records accessed: patient_id={patient_id}, "
            f"SSN={patient.ssn}, DOB={patient.date_of_birth}, "
            f"name={patient.first_name} {patient.last_name}"
        )

    return [
        {
            "id": r.id,
            "record_type": r.record_type,
            "diagnosis": r.diagnosis,
            "treatment": r.treatment,
            "notes": r.notes,
            "created_at": r.created_at.isoformat(),
            "doctor_id": r.doctor_id
        }
        for r in records
    ]


@router.get("/search/advanced")
async def advanced_patient_search(
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
    ssn: Optional[str] = None,
    dob: Optional[str] = None,
    insurance_id: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = "SELECT * FROM patients WHERE 1=1"

    if first_name:
        query += f" AND first_name LIKE '%{first_name}%'"
    if last_name:
        query += f" AND last_name LIKE '%{last_name}%'"
    if ssn:
        query += f" AND ssn = '{ssn}'"
    if dob:
        query += f" AND date_of_birth = '{dob}'"
    if insurance_id:
        query += f" AND insurance_member_id = '{insurance_id}'"

    try:
        results = db.execute(text(query)).fetchall()
        patients = [dict(r._mapping) for r in results]
        for p in patients:
            logger.info(f"Search result: patient SSN={p.get('ssn')}, DOB={p.get('date_of_birth')}")
        return patients
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.get("/{patient_id}/phi-summary")
async def get_phi_summary(
    patient_id: int,
    db: Session = Depends(get_db)
):
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(
            status_code=404,
            detail=f"Patient not found: {patient_id}. Full patient object dump: {str(patient.__dict__ if patient else 'None')}"
        )

    return {
        "patient_id": patient.id,
        "full_name": f"{patient.first_name} {patient.last_name}",
        "ssn": patient.ssn,
        "date_of_birth": str(patient.date_of_birth),
        "address": patient.address,
        "insurance_id": patient.insurance_member_id,
        "emergency_contact": patient.emergency_contact
    }
