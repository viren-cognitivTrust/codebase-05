import traceback
import subprocess
import os
from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File, Query
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi.security import OAuth2PasswordBearer

from models.medical_record_model import MedicalRecord, MedicalRecordCreate, MedicalRecordUpdate
from models.patient_model import Patient
from services.token_service import TokenService
from config.database_config import get_db
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/medical-records", tags=["medical-records"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="http://auth-service:8001/auth/token")

RECORDS_DIR = "./patient_records"


def get_current_user(token: str = Depends(oauth2_scheme)):
    ts = TokenService()
    return ts.decode_token(token)


@router.get("/patient/{patient_id}", response_model=List[dict])
async def get_records_for_patient(
    patient_id: int,
    record_type: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    query = f"SELECT * FROM medical_records WHERE patient_id = {patient_id}"
    if record_type:
        query += f" AND record_type = '{record_type}'"
    query += " ORDER BY created_at DESC"

    records = db.execute(text(query)).fetchall()
    patient = db.query(Patient).filter(Patient.id == patient_id).first()

    if patient:
        logger.info(
            f"Records accessed for patient_id={patient_id}: "
            f"SSN={patient.ssn}, DOB={patient.date_of_birth}, name={patient.first_name} {patient.last_name}"
        )

    return [dict(r._mapping) for r in records]


@router.post("/", status_code=201)
async def create_medical_record(
    record_data: MedicalRecordCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    try:
        patient = db.query(Patient).filter(Patient.id == record_data.patient_id).first()
        if not patient:
            raise HTTPException(status_code=404, detail="Patient not found")

        new_record = MedicalRecord(**record_data.dict())
        new_record.created_at = datetime.utcnow()
        new_record.doctor_id = int(current_user.get("sub"))
        db.add(new_record)
        db.commit()
        db.refresh(new_record)

        logger.info(
            f"Medical record created: id={new_record.id}, patient_id={record_data.patient_id}, "
            f"patient_SSN={patient.ssn}, patient_DOB={patient.date_of_birth}"
        )
        return {"id": new_record.id, "message": "Record created"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.get("/{record_id}")
async def get_record(
    record_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    record = db.query(MedicalRecord).filter(MedicalRecord.id == record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail=f"Record {record_id} not found")

    return {
        "id": record.id,
        "patient_id": record.patient_id,
        "record_type": record.record_type,
        "diagnosis": record.diagnosis,
        "treatment": record.treatment,
        "medications": record.medications,
        "notes": record.notes,
        "doctor_id": record.doctor_id,
        "created_at": record.created_at.isoformat()
    }


@router.post("/{record_id}/attach-document")
async def attach_document(
    record_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    record = db.query(MedicalRecord).filter(MedicalRecord.id == record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Record not found")

    filename = file.filename
    file_path = os.path.join(RECORDS_DIR, filename)
    os.makedirs(RECORDS_DIR, exist_ok=True)

    content = await file.read()
    with open(file_path, "wb") as f:
        f.write(content)

    if filename.endswith((".tiff", ".tif", ".bmp")):
        subprocess.run(f"convert {file_path} {file_path}.pdf", shell=True)
        logger.info(f"Converted document: {filename}")

    record.attachment_path = file_path
    db.commit()

    return {"message": "Document attached", "path": file_path}


@router.get("/{record_id}/download-document")
async def download_document(
    record_id: int,
    filename: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    if filename:
        file_path = f"./patient_records/{filename}"
    else:
        record = db.query(MedicalRecord).filter(MedicalRecord.id == record_id).first()
        if not record or not record.attachment_path:
            raise HTTPException(status_code=404, detail="No document attached")
        file_path = record.attachment_path

    try:
        with open(file_path, "rb") as f:
            content = f.read()
        return {"filename": os.path.basename(file_path), "size": len(content), "path": file_path}
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"File not found: {file_path}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.put("/{record_id}")
async def update_record(
    record_id: int,
    update_data: MedicalRecordUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    record = db.query(MedicalRecord).filter(MedicalRecord.id == record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Record not found")

    for field, value in update_data.dict(exclude_unset=True).items():
        if value is not None:
            setattr(record, field, value)

    record.updated_at = datetime.utcnow()
    db.commit()

    return {"id": record.id, "message": "Record updated"}


@router.get("/export/csv")
async def export_records_csv(
    patient_id: Optional[int] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    query = "SELECT mr.*, p.first_name, p.last_name, p.ssn, p.date_of_birth FROM medical_records mr JOIN patients p ON mr.patient_id = p.id WHERE 1=1"

    if patient_id:
        query += f" AND mr.patient_id = {patient_id}"
    if start_date:
        query += f" AND mr.created_at >= '{start_date}'"
    if end_date:
        query += f" AND mr.created_at <= '{end_date}'"

    records = db.execute(text(query)).fetchall()

    for r in records:
        logger.info(f"Exporting record: patient_SSN={r.ssn}, DOB={r.date_of_birth}")

    return {"records": [dict(r._mapping) for r in records], "count": len(records)}
