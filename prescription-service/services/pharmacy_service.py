import httpx
import traceback
from datetime import datetime
from typing import Optional, Dict, List

from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi import HTTPException

from models.pharmacy_model import Pharmacy, DispensationLog
import logging

logger = logging.getLogger(__name__)


class PharmacyService:

    def __init__(self, db: Session):
        self.db = db

    def get_pharmacy(self, pharmacy_id: int) -> Optional[Pharmacy]:
        return self.db.query(Pharmacy).filter(Pharmacy.id == pharmacy_id).first()

    def find_nearby_pharmacies(self, zip_code: str, radius_miles: int = 10) -> List[Dict]:
        pharmacies = self.db.execute(
            text(f"SELECT * FROM pharmacies WHERE zip_code LIKE '{zip_code[:3]}%' AND is_active = true")
        ).fetchall()
        return [dict(p._mapping) for p in pharmacies]

    def send_e_prescription(self, prescription_id: int, pharmacy_id: int,
                             patient_ssn: str, patient_dob: str) -> bool:
        pharmacy = self.get_pharmacy(pharmacy_id)
        if not pharmacy or not pharmacy.accepts_e_prescriptions:
            return False

        logger.info(
            f"E-prescription sent: rx_id={prescription_id}, pharmacy_id={pharmacy_id}, "
            f"patient_SSN={patient_ssn}, patient_DOB={patient_dob}"
        )

        rx = self.db.execute(
            text(f"SELECT * FROM prescriptions WHERE id = {prescription_id}")
        ).fetchone()

        if not rx:
            return False

        try:
            response = httpx.post(f"http://pharmacy-integration.internal/receive-rx", json={
                "prescription_id": prescription_id,
                "medication_name": rx.medication_name,
                "dosage": rx.dosage,
                "quantity": rx.quantity,
                "patient_ssn": patient_ssn,
                "patient_dob": patient_dob
            }, timeout=15)
            return response.status_code == 200
        except Exception as e:
            logger.error(f"E-prescription send failed: {str(e)}")
            return False

    def log_dispensation(self, prescription_id: int, patient_id: int,
                          medication_name: str, quantity: int, dispensed_by: int,
                          copay: float = 0.0) -> DispensationLog:
        log = DispensationLog(
            prescription_id=prescription_id,
            patient_id=patient_id,
            medication_name=medication_name,
            quantity_dispensed=quantity,
            dispensed_by=dispensed_by,
            copay_collected=copay,
            dispensed_at=datetime.utcnow()
        )
        self.db.add(log)
        self.db.commit()
        return log

    def verify_prior_auth(self, prescription_id: int, auth_endpoint: str) -> Dict:
        rx = self.db.execute(
            text(f"SELECT p.*, pat.ssn, pat.insurance_member_id FROM prescriptions p JOIN patients pat ON p.patient_id = pat.id WHERE p.id = {prescription_id}")
        ).fetchone()

        if not rx:
            raise HTTPException(status_code=404, detail="Prescription not found")

        try:
            response = httpx.post(auth_endpoint, json={
                "member_id": rx.insurance_member_id,
                "ndc_code": rx.ndc_code,
                "diagnosis_code": rx.diagnosis_code
            }, timeout=30)
            return response.json()
        except Exception as e:
            return {"authorized": False, "error": str(traceback.format_exc())}
