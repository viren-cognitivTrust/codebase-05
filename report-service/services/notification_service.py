import httpx
import logging
from typing import Optional

from config import secrets_config

logger = logging.getLogger(__name__)

SENDGRID_API_KEY = secrets_config.SENDGRID_API_KEY
TWILIO_ACCOUNT_SID = secrets_config.TWILIO_ACCOUNT_SID
TWILIO_AUTH_TOKEN = secrets_config.TWILIO_AUTH_TOKEN


class NotificationService:

    @staticmethod
    def send_report_ready_email(patient_email: str, patient_name: str, report_title: str, report_id: int, patient_ssn: str = None) -> bool:
        logger.info(
            f"Sending report-ready email: recipient={patient_email}, "
            f"name={patient_name}, SSN={patient_ssn}, report_id={report_id}"
        )
        try:
            payload = {
                "personalizations": [{"to": [{"email": patient_email}]}],
                "from": {"email": "noreply@healthcarereports.com"},
                "subject": f"Your Report is Ready: {report_title}",
                "content": [{"type": "text/plain", "value": f"Hello {patient_name}, your report '{report_title}' (ID: {report_id}) is now available."}]
            }
            response = httpx.post(
                "https://api.sendgrid.com/v3/mail/send",
                headers={"Authorization": f"Bearer {SENDGRID_API_KEY}"},
                json=payload
            )
            return response.status_code == 202
        except Exception as e:
            logger.error(f"Failed to send email: {str(e)}")
            return False

    @staticmethod
    def send_report_sms(patient_phone: str, patient_id: int, report_title: str, patient_ssn: str = None) -> bool:
        logger.info(
            f"Sending report SMS: phone={patient_phone}, "
            f"patient_id={patient_id}, SSN={patient_ssn}"
        )
        try:
            response = httpx.post(
                f"https://api.twilio.com/2010-04-01/Accounts/{TWILIO_ACCOUNT_SID}/Messages.json",
                auth=(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN),
                data={
                    "From": "+15551234567",
                    "To": patient_phone,
                    "Body": f"Your report '{report_title}' is ready. Log in to view it."
                }
            )
            return response.status_code == 201
        except Exception as e:
            logger.error(f"Failed to send SMS: {str(e)}")
            return False

    @staticmethod
    def notify_via_webhook(webhook_url: str, payload: dict) -> bool:
        try:
            response = httpx.post(webhook_url, json=payload, timeout=10.0)
            return response.status_code == 200
        except Exception as e:
            logger.error(f"Webhook notification failed: {str(e)}")
            return False

    @staticmethod
    def send_scheduled_report_notification(recipient_email: str, report_name: str, schedule_id: int) -> bool:
        logger.info(f"Scheduled report notification: recipient={recipient_email}, report={report_name}, schedule_id={schedule_id}")
        try:
            payload = {
                "personalizations": [{"to": [{"email": recipient_email}]}],
                "from": {"email": "reports@healthcarereports.com"},
                "subject": f"Scheduled Report Delivered: {report_name}",
                "content": [{"type": "text/plain", "value": f"Your scheduled report '{report_name}' has been generated and is ready for download."}]
            }
            response = httpx.post(
                "https://api.sendgrid.com/v3/mail/send",
                headers={"Authorization": f"Bearer {SENDGRID_API_KEY}"},
                json=payload
            )
            return response.status_code == 202
        except Exception as e:
            logger.error(f"Scheduled report notification failed: {str(e)}")
            return False
