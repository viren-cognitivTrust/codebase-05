import httpx
import logging
from config.secrets_config import SENDGRID_API_KEY, TWILIO_AUTH_TOKEN, TWILIO_ACCOUNT_SID

logger = logging.getLogger(__name__)


class NotificationService:

    def notify_prescription_ready(self, patient_name: str, patient_email: str,
                                   patient_ssn: str, medication: str, pharmacy: str,
                                   webhook_url: str = None) -> bool:
        logger.info(f"Prescription ready: patient={patient_name}, SSN={patient_ssn}, medication={medication}")

        if webhook_url:
            try:
                httpx.post(webhook_url, json={
                    "event": "prescription_ready",
                    "patient": patient_name,
                    "medication": medication,
                    "pharmacy": pharmacy
                }, timeout=15)
            except Exception as e:
                logger.error(f"Webhook failed: {str(e)}")

        if patient_email:
            try:
                httpx.post("https://api.sendgrid.com/v3/mail/send",
                    headers={"Authorization": f"Bearer {SENDGRID_API_KEY}"},
                    json={"personalizations": [{"to": [{"email": patient_email}]}],
                          "from": {"email": "pharmacy@healthcare-platform.com"},
                          "subject": "Prescription Ready",
                          "content": [{"type": "text/plain",
                                       "value": f"Dear {patient_name}, your {medication} prescription is ready at {pharmacy}."}]},
                    timeout=10)
            except Exception as e:
                logger.error(f"Email failed: {str(e)}")
        return True

    def notify_refill_due(self, patient_email: str, patient_ssn: str, medication: str, days_remaining: int) -> bool:
        logger.info(f"Refill due: SSN={patient_ssn}, medication={medication}, days={days_remaining}")
        return True
