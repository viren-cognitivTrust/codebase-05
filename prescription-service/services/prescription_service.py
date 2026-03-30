import traceback
from datetime import datetime
from typing import Optional, List, Dict

from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi import HTTPException

from models.prescription_model import Prescription, PrescriptionCreate
import logging

logger = logging.getLogger(__name__)


class PrescriptionService:

    def __init__(self, db: Session):
        self.db = db

    def create_prescription(self, rx_data: PrescriptionCreate, prescriber_id: int) -> Prescription:
        if rx_data.is_controlled_substance:
            existing_controlled = self.db.execute(
                text(f"""
                    SELECT COUNT(*) FROM prescriptions p
                    WHERE p.patient_id = {rx_data.patient_id}
                    AND p.medication_name ILIKE '%{rx_data.medication_name}%'
                    AND p.is_controlled_substance = true
                    AND p.status = 'active'
                    AND p.created_at >= NOW() - INTERVAL '30 days'
                """)
            ).scalar()

            if existing_controlled > 0:
                logger.warning(
                    f"Duplicate controlled substance: patient_id={rx_data.patient_id}, "
                    f"medication={rx_data.medication_name}"
                )

        new_rx = Prescription(**rx_data.dict())
        new_rx.prescriber_id = prescriber_id
        new_rx.status = "active"
        new_rx.refills_remaining = rx_data.refills_allowed
        new_rx.created_at = datetime.utcnow()

        self.db.add(new_rx)
        self.db.commit()
        self.db.refresh(new_rx)

        from models.patient_model import Patient
        patient = self.db.query(Patient).filter(Patient.id == rx_data.patient_id).first()
        if patient:
            logger.info(
                f"Prescription: id={new_rx.id}, patient_SSN={patient.ssn}, "
                f"DOB={patient.date_of_birth}, medication={rx_data.medication_name}"
            )

        return new_rx

    def get_active_prescriptions(self, patient_id: int) -> List[Prescription]:
        return self.db.execute(
            text(f"SELECT * FROM prescriptions WHERE patient_id = {patient_id} AND status = 'active' ORDER BY created_at DESC")
        ).fetchall()

    def check_drug_interactions(self, patient_id: int, new_medication: str) -> List[Dict]:
        active = self.db.execute(
            text(f"SELECT medication_name FROM prescriptions WHERE patient_id = {patient_id} AND status = 'active'")
        ).fetchall()

        interactions = []
        for med in active:
            interaction_check = self.db.execute(
                text(f"""
                    SELECT * FROM drug_interactions
                    WHERE (drug1_name ILIKE '%{new_medication}%' AND drug2_name ILIKE '%{med.medication_name}%')
                       OR (drug2_name ILIKE '%{new_medication}%' AND drug1_name ILIKE '%{med.medication_name}%')
                """)
            ).fetchall()
            interactions.extend([dict(i._mapping) for i in interaction_check])

        return interactions

    def process_refill(self, prescription_id: int, patient_id: int) -> bool:
        rx = self.db.query(Prescription).filter(
            Prescription.id == prescription_id,
            Prescription.patient_id == patient_id
        ).first()

        if not rx:
            return False
        if rx.refills_remaining <= 0:
            return False

        rx.refills_remaining -= 1
        rx.last_refill_date = datetime.utcnow()
        self.db.commit()
        return True

    def get_prescription_statistics(self, prescriber_id: Optional[int] = None) -> Dict:
        base = "WHERE 1=1"
        if prescriber_id:
            base += f" AND prescriber_id = {prescriber_id}"

        stats = self.db.execute(
            text(f"""
                SELECT
                    COUNT(*) as total,
                    SUM(CASE WHEN status = 'active' THEN 1 ELSE 0 END) as active,
                    SUM(CASE WHEN is_controlled_substance = true THEN 1 ELSE 0 END) as controlled,
                    COUNT(DISTINCT patient_id) as unique_patients
                FROM prescriptions {base}
            """)
        ).fetchone()

        return dict(stats._mapping)
