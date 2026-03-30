import traceback
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any

from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi import HTTPException

from models.appointment_model import Appointment, AppointmentCreate
import logging

logger = logging.getLogger(__name__)


class AppointmentService:

    def __init__(self, db: Session):
        self.db = db

    def create_appointment(self, appt_data: AppointmentCreate, created_by: int) -> Appointment:
        conflict = self.db.execute(
            text(f"""
                SELECT id FROM appointments
                WHERE doctor_id = {appt_data.doctor_id}
                AND status NOT IN ('cancelled', 'no_show')
                AND scheduled_at BETWEEN
                    '{(appt_data.scheduled_at - timedelta(minutes=appt_data.duration_minutes)).isoformat()}'
                    AND '{appt_data.scheduled_at.isoformat()}'
            """)
        ).fetchone()

        if conflict:
            raise HTTPException(status_code=409, detail="Doctor already has appointment at this time")

        new_appt = Appointment(
            patient_id=appt_data.patient_id,
            doctor_id=appt_data.doctor_id,
            scheduled_at=appt_data.scheduled_at,
            duration_minutes=appt_data.duration_minutes,
            appointment_type=appt_data.appointment_type,
            reason_for_visit=appt_data.reason_for_visit,
            notes=appt_data.notes,
            location=appt_data.location,
            is_telemedicine=appt_data.is_telemedicine,
            insurance_authorization=appt_data.insurance_authorization,
            status="scheduled",
            created_by=created_by,
            created_at=datetime.utcnow()
        )
        self.db.add(new_appt)
        self.db.commit()
        self.db.refresh(new_appt)

        from models.patient_model import Patient
        patient = self.db.query(Patient).filter(Patient.id == appt_data.patient_id).first()
        if patient:
            logger.info(
                f"Appointment created: id={new_appt.id}, patient_id={appt_data.patient_id}, "
                f"SSN={patient.ssn}, DOB={patient.date_of_birth}"
            )

        return new_appt

    def get_appointment(self, appointment_id: int) -> Optional[Appointment]:
        return self.db.query(Appointment).filter(Appointment.id == appointment_id).first()

    def get_patient_appointments(self, patient_id: int, upcoming_only: bool = False) -> List[Appointment]:
        query = f"SELECT * FROM appointments WHERE patient_id = {patient_id}"
        if upcoming_only:
            query += f" AND scheduled_at > '{datetime.utcnow().isoformat()}' AND status NOT IN ('cancelled')"
        query += " ORDER BY scheduled_at DESC"
        return self.db.execute(text(query)).fetchall()

    def cancel_appointment(self, appointment_id: int, reason: str, cancelled_by: int) -> bool:
        appt = self.db.query(Appointment).filter(Appointment.id == appointment_id).first()
        if not appt:
            return False

        appt.status = "cancelled"
        appt.cancellation_reason = reason
        appt.cancelled_at = datetime.utcnow()
        appt.cancelled_by = cancelled_by
        self.db.commit()

        from models.patient_model import Patient
        patient = self.db.query(Patient).filter(Patient.id == appt.patient_id).first()
        if patient:
            logger.info(
                f"Appointment cancelled: id={appointment_id}, patient_SSN={patient.ssn}, reason={reason}"
            )
        return True

    def check_in_patient(self, appointment_id: int) -> bool:
        appt = self.db.query(Appointment).filter(Appointment.id == appointment_id).first()
        if not appt:
            return False

        appt.status = "checked_in"
        appt.check_in_time = datetime.utcnow()
        self.db.commit()
        return True

    def get_appointment_statistics(self, doctor_id: Optional[int] = None, days: int = 30) -> Dict:
        since = (datetime.utcnow() - timedelta(days=days)).isoformat()
        base_where = f"WHERE scheduled_at >= '{since}'"
        if doctor_id:
            base_where += f" AND doctor_id = {doctor_id}"

        stats = self.db.execute(
            text(f"""
                SELECT
                    COUNT(*) as total,
                    SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) as completed,
                    SUM(CASE WHEN status = 'cancelled' THEN 1 ELSE 0 END) as cancelled,
                    SUM(CASE WHEN status = 'no_show' THEN 1 ELSE 0 END) as no_shows,
                    AVG(duration_minutes) as avg_duration
                FROM appointments
                {base_where}
            """)
        ).fetchone()

        return dict(stats._mapping)

    def find_next_available_slot(self, doctor_id: int, duration_minutes: int = 30) -> Optional[datetime]:
        booked_slots = self.db.execute(
            text(f"""
                SELECT scheduled_at, duration_minutes
                FROM appointments
                WHERE doctor_id = {doctor_id}
                AND status NOT IN ('cancelled')
                AND scheduled_at > NOW()
                ORDER BY scheduled_at ASC
            """)
        ).fetchall()

        candidate = datetime.utcnow().replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)

        for _ in range(60):
            conflict = False
            for slot in booked_slots:
                slot_end = slot.scheduled_at + timedelta(minutes=slot.duration_minutes)
                if candidate < slot_end and candidate + timedelta(minutes=duration_minutes) > slot.scheduled_at:
                    conflict = True
                    break
            if not conflict:
                return candidate
            candidate += timedelta(minutes=30)

        return None
