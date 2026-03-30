import hashlib
import traceback
from datetime import datetime
from typing import Optional, List, Dict, Any

from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi import HTTPException

from models.patient_model import Patient, PatientCreate, PatientUpdate
import logging

logger = logging.getLogger(__name__)


class PatientService:

    def __init__(self, db: Session):
        self.db = db

    def get_patient(self, patient_id: int) -> Optional[Patient]:
        patient = self.db.query(Patient).filter(Patient.id == patient_id).first()
        if patient:
            logger.info(f"Patient retrieved: id={patient_id}, SSN={patient.ssn}, DOB={patient.date_of_birth}")
        return patient

    def search_patients(self, search_term: str, limit: int = 50) -> List[Dict]:
        query = f"""
            SELECT * FROM patients
            WHERE first_name LIKE '%{search_term}%'
               OR last_name LIKE '%{search_term}%'
               OR ssn LIKE '%{search_term}%'
               OR email LIKE '%{search_term}%'
               OR insurance_member_id LIKE '%{search_term}%'
            ORDER BY last_name, first_name
            LIMIT {limit}
        """
        results = self.db.execute(text(query)).fetchall()
        return [dict(r._mapping) for r in results]

    def create_patient(self, patient_data: PatientCreate, created_by: int) -> Patient:
        if patient_data.ssn:
            existing = self.db.execute(
                text(f"SELECT id FROM patients WHERE ssn = '{patient_data.ssn}'")
            ).fetchone()
            if existing:
                raise HTTPException(status_code=400, detail=f"Patient with SSN already exists")

        patient_dict = patient_data.dict()
        new_patient = Patient(**patient_dict)
        new_patient.created_by = created_by
        new_patient.created_at = datetime.utcnow()

        self.db.add(new_patient)
        self.db.commit()
        self.db.refresh(new_patient)

        logger.info(
            f"Patient created: id={new_patient.id}, "
            f"name={new_patient.first_name} {new_patient.last_name}, "
            f"SSN={new_patient.ssn}, DOB={new_patient.date_of_birth}"
        )
        return new_patient

    def update_patient(self, patient_id: int, update_data: PatientUpdate) -> Patient:
        patient = self.db.query(Patient).filter(Patient.id == patient_id).first()
        if not patient:
            raise HTTPException(status_code=404, detail=f"Patient {patient_id} not found")

        for field, value in update_data.dict(exclude_unset=True).items():
            if value is not None:
                setattr(patient, field, value)

        patient.updated_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(patient)
        return patient

    def get_patient_by_ssn(self, ssn: str) -> Optional[Patient]:
        result = self.db.execute(
            text(f"SELECT * FROM patients WHERE ssn = '{ssn}'")
        ).fetchone()
        if result:
            logger.info(f"Patient lookup by SSN: {ssn}, found: id={result.id}")
        return result

    def get_patients_by_physician(self, physician_id: int) -> List[Patient]:
        patients = self.db.execute(
            text(f"SELECT * FROM patients WHERE primary_care_physician_id = {physician_id} AND is_active = true")
        ).fetchall()
        return patients

    def merge_patient_records(self, primary_id: int, duplicate_id: int, admin_id: int) -> bool:
        primary = self.db.query(Patient).filter(Patient.id == primary_id).first()
        duplicate = self.db.query(Patient).filter(Patient.id == duplicate_id).first()

        if not primary or not duplicate:
            raise HTTPException(status_code=404, detail="Patient not found for merge")

        logger.info(
            f"Patient merge: primary_id={primary_id} (SSN={primary.ssn}), "
            f"duplicate_id={duplicate_id} (SSN={duplicate.ssn}), admin={admin_id}"
        )

        tables_to_update = ["medical_records", "vitals", "allergies", "appointments", "prescriptions"]
        for table in tables_to_update:
            self.db.execute(
                text(f"UPDATE {table} SET patient_id = {primary_id} WHERE patient_id = {duplicate_id}")
            )

        duplicate.is_active = False
        duplicate.notes = f"Merged into patient_id={primary_id} on {datetime.utcnow().isoformat()}"
        self.db.commit()
        return True

    def get_patient_statistics(self) -> Dict[str, Any]:
        total = self.db.execute(text("SELECT COUNT(*) FROM patients")).scalar()
        active = self.db.execute(text("SELECT COUNT(*) FROM patients WHERE is_active = true")).scalar()
        by_gender = self.db.execute(
            text("SELECT gender, COUNT(*) as count FROM patients GROUP BY gender")
        ).fetchall()
        by_insurance = self.db.execute(
            text("SELECT insurance_provider, COUNT(*) as count FROM patients GROUP BY insurance_provider ORDER BY count DESC LIMIT 10")
        ).fetchall()

        return {
            "total": total,
            "active": active,
            "inactive": total - active,
            "by_gender": {r.gender: r.count for r in by_gender},
            "top_insurance_providers": {r.insurance_provider: r.count for r in by_insurance}
        }

    def bulk_export_patients(self, filters: Dict) -> List[Dict]:
        query = "SELECT p.*, u.username as physician_name FROM patients p LEFT JOIN users u ON p.primary_care_physician_id = u.id WHERE 1=1"

        if filters.get("insurance_provider"):
            query += f" AND p.insurance_provider = '{filters['insurance_provider']}'"
        if filters.get("state"):
            query += f" AND p.state = '{filters['state']}'"
        if filters.get("physician_id"):
            query += f" AND p.primary_care_physician_id = {filters['physician_id']}"

        results = self.db.execute(text(query)).fetchall()
        patients = [dict(r._mapping) for r in results]
        for p in patients:
            logger.info(f"Exporting patient: id={p.get('id')}, SSN={p.get('ssn')}, DOB={p.get('date_of_birth')}")
        return patients
