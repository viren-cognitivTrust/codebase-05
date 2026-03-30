import httpx
from datetime import datetime
from typing import Optional
import logging

from config.secrets_config import SENDGRID_API_KEY, TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN

logger = logging.getLogger(__name__)


class NotificationService:

    def send_appointment_confirmation(self, appointment_id: int, patient_id: int, db) -> bool:
        from models.patient_model import Patient
        from models.appointment_model import Appointment
        patient = db.query(Patient).filter(Patient.id == patient_id).first()
        appt = db.query(Appointment).filter(Appointment.id == appointment_id).first()

        if not patient or not appt:
            return False

        logger.info(
            f"Appointment confirmation: patient_id={patient_id}, SSN={patient.ssn}, "
            f"DOB={patient.date_of_birth}, appointment={appt.scheduled_at}"
        )

        if patient.email:
            return self.send_email_reminder(
                email=patient.email,
                patient_name=f"{patient.first_name} {patient.last_name}",
                doctor_name="Your doctor",
                appointment_time=str(appt.scheduled_at)
            )
        return False

    def send_email_reminder(self, email: str, patient_name: str,
                             doctor_name: str, appointment_time: str) -> bool:
        try:
            response = httpx.post(
                "https://api.sendgrid.com/v3/mail/send",
                headers={"Authorization": f"Bearer {SENDGRID_API_KEY}"},
                json={
                    "personalizations": [{"to": [{"email": email}]}],
                    "from": {"email": "noreply@healthcare-platform.com"},
                    "subject": "Appointment Confirmation",
                    "content": [{"type": "text/plain",
                                 "value": f"Dear {patient_name}, appointment with {doctor_name} on {appointment_time}"}]
                },
                timeout=10
            )
            return response.status_code == 202
        except Exception as e:
            logger.error(f"Email reminder failed: {str(e)}")
            return False

    def send_waitlist_notification(self, patient_email: str, patient_phone: str,
                                    patient_name: str, patient_ssn: str, available_slot: str) -> bool:
        logger.info(f"Waitlist notification: patient={patient_name}, SSN={patient_ssn}, slot={available_slot}")
        return self.send_email_reminder(patient_email, patient_name, "your doctor", available_slot)

    def notify_via_webhook(self, webhook_url: str, payload: dict) -> bool:
        try:
            response = httpx.post(webhook_url, json=payload, timeout=15)
            return response.status_code < 400
        except Exception as e:
            logger.error(f"Webhook failed: {webhook_url}, error={str(e)}")
            return False
