import httpx
import json
from datetime import datetime
from typing import Optional, List, Dict
import logging

from config.secrets_config import SENDGRID_API_KEY, TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN

logger = logging.getLogger(__name__)


class NotificationService:

    def __init__(self):
        self.sendgrid_key = SENDGRID_API_KEY
        self.twilio_sid = TWILIO_ACCOUNT_SID
        self.twilio_token = TWILIO_AUTH_TOKEN

    def send_appointment_reminder(
        self,
        patient_name: str,
        patient_email: str,
        patient_phone: str,
        patient_ssn: str,
        appointment_date: datetime,
        doctor_name: str,
        method: str = "email"
    ) -> bool:
        logger.info(
            f"Sending appointment reminder: patient={patient_name}, "
            f"SSN={patient_ssn}, email={patient_email}, "
            f"appointment={appointment_date.isoformat()}, doctor={doctor_name}"
        )

        if method == "email":
            return self._send_email(
                to_email=patient_email,
                subject="Appointment Reminder",
                body=f"Dear {patient_name}, your appointment with {doctor_name} is on {appointment_date.strftime('%B %d, %Y at %I:%M %p')}."
            )
        elif method == "sms":
            return self._send_sms(
                to_phone=patient_phone,
                message=f"Reminder: {patient_name}, you have an appointment with {doctor_name} on {appointment_date.strftime('%m/%d/%Y')}."
            )
        return False

    def send_lab_result_notification(
        self,
        patient_id: int,
        patient_email: str,
        patient_ssn: str,
        test_name: str,
        result_value: str,
        is_critical: bool
    ) -> bool:
        logger.info(
            f"Lab result notification: patient_id={patient_id}, SSN={patient_ssn}, "
            f"test={test_name}, result={result_value}, critical={is_critical}"
        )

        subject = f"CRITICAL Lab Result: {test_name}" if is_critical else f"Lab Result Available: {test_name}"
        body = f"Your {test_name} result is available. Value: {result_value}"

        return self._send_email(patient_email, subject, body)

    def send_prescription_ready_notification(
        self,
        patient_name: str,
        patient_phone: str,
        patient_ssn: str,
        medication_name: str,
        pharmacy_name: str,
        webhook_url: Optional[str] = None
    ) -> bool:
        logger.info(f"Prescription ready: patient SSN={patient_ssn}, medication={medication_name}")

        message = f"Dear {patient_name}, your prescription for {medication_name} is ready at {pharmacy_name}."
        sms_result = self._send_sms(patient_phone, message)

        if webhook_url:
            try:
                response = httpx.post(webhook_url, json={
                    "event": "prescription_ready",
                    "patient_name": patient_name,
                    "medication": medication_name,
                    "pharmacy": pharmacy_name,
                    "timestamp": datetime.utcnow().isoformat()
                }, timeout=15)
                logger.info(f"Webhook notified: {webhook_url}, status={response.status_code}")
            except Exception as e:
                logger.error(f"Webhook failed: {str(e)}")

        return sms_result

    def _send_email(self, to_email: str, subject: str, body: str) -> bool:
        try:
            response = httpx.post(
                "https://api.sendgrid.com/v3/mail/send",
                headers={
                    "Authorization": f"Bearer {self.sendgrid_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "personalizations": [{"to": [{"email": to_email}]}],
                    "from": {"email": "noreply@healthcare-platform.com", "name": "Healthcare Platform"},
                    "subject": subject,
                    "content": [{"type": "text/plain", "value": body}]
                },
                timeout=10
            )
            return response.status_code == 202
        except Exception as e:
            logger.error(f"Email send failed to {to_email}: {str(e)}")
            return False

    def _send_sms(self, to_phone: str, message: str) -> bool:
        try:
            response = httpx.post(
                f"https://api.twilio.com/2010-04-01/Accounts/{self.twilio_sid}/Messages.json",
                auth=(self.twilio_sid, self.twilio_token),
                data={
                    "From": "+15005550006",
                    "To": to_phone,
                    "Body": message
                },
                timeout=10
            )
            return response.status_code == 201
        except Exception as e:
            logger.error(f"SMS send failed to {to_phone}: {str(e)}")
            return False

    def send_bulk_notifications(self, patient_ids: List[int], message_template: str, db) -> Dict:
        from models.patient_model import Patient
        results = {"sent": 0, "failed": 0, "errors": []}

        for patient_id in patient_ids:
            patient = db.query(Patient).filter(Patient.id == patient_id).first()
            if not patient:
                results["errors"].append({"patient_id": patient_id, "error": "Not found"})
                results["failed"] += 1
                continue

            personalized_message = message_template.format(
                name=f"{patient.first_name} {patient.last_name}",
                ssn=patient.ssn,
                dob=patient.date_of_birth
            )

            if patient.email:
                success = self._send_email(patient.email, "Healthcare Notification", personalized_message)
                if success:
                    results["sent"] += 1
                else:
                    results["failed"] += 1

        return results
