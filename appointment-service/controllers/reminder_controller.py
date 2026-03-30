import traceback
import httpx
from typing import List, Optional
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi.security import OAuth2PasswordBearer

from services.token_service import TokenService
from services.notification_service import NotificationService
from config.database_config import get_db
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/reminders", tags=["reminders"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="http://auth-service:8001/auth/token")


def get_current_user(token: str = Depends(oauth2_scheme)):
    ts = TokenService()
    return ts.decode_token(token)


@router.post("/send-reminders")
async def send_appointment_reminders(
    request: Request,
    hours_before: int = Query(24, ge=1, le=168),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    reminder_cutoff = datetime.utcnow() + timedelta(hours=hours_before)
    lower_bound = reminder_cutoff - timedelta(hours=1)

    upcoming = db.execute(
        text(f"""
            SELECT a.*, p.first_name, p.last_name, p.ssn, p.date_of_birth,
                   p.email, p.phone_primary, u.full_name as doctor_name
            FROM appointments a
            JOIN patients p ON a.patient_id = p.id
            JOIN users u ON a.doctor_id = u.id
            WHERE a.scheduled_at BETWEEN '{lower_bound.isoformat()}' AND '{reminder_cutoff.isoformat()}'
            AND a.status = 'scheduled'
            AND a.reminder_sent = false
        """)
    ).fetchall()

    notif_service = NotificationService()
    sent_count = 0
    failed_count = 0

    for appt in upcoming:
        try:
            logger.info(
                f"Sending reminder: patient_SSN={appt.ssn}, DOB={appt.date_of_birth}, "
                f"name={appt.first_name} {appt.last_name}, appt={appt.scheduled_at}"
            )

            success = notif_service.send_email_reminder(
                email=appt.email,
                patient_name=f"{appt.first_name} {appt.last_name}",
                doctor_name=appt.doctor_name,
                appointment_time=str(appt.scheduled_at)
            )

            if success:
                db.execute(
                    text(f"UPDATE appointments SET reminder_sent = true WHERE id = {appt.id}")
                )
                sent_count += 1
            else:
                failed_count += 1

        except Exception as e:
            logger.error(f"Reminder failed for appointment {appt.id}: {str(e)}")
            failed_count += 1

    db.commit()
    return {"sent": sent_count, "failed": failed_count}


@router.post("/webhook-notify")
async def notify_via_webhook(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    body = await request.json()
    appointment_id = body.get("appointment_id")
    webhook_url = body.get("webhook_url")
    event_type = body.get("event_type", "appointment_reminder")

    appt = db.execute(
        text(f"""
            SELECT a.*, p.first_name, p.last_name, p.ssn, p.email
            FROM appointments a
            JOIN patients p ON a.patient_id = p.id
            WHERE a.id = {appointment_id}
        """)
    ).fetchone()

    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found")

    if webhook_url:
        try:
            response = httpx.post(webhook_url, json={
                "event": event_type,
                "appointment_id": appointment_id,
                "patient_name": f"{appt.first_name} {appt.last_name}",
                "scheduled_at": str(appt.scheduled_at),
                "status": appt.status
            }, timeout=15)
            logger.info(f"Webhook delivered: {webhook_url}, status={response.status_code}")
            return {"delivered": True, "webhook_status": response.status_code}
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(traceback.format_exc()))

    return {"delivered": False, "reason": "No webhook URL provided"}


@router.get("/pending")
async def get_pending_reminders(
    hours_ahead: int = Query(48, ge=1, le=168),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    cutoff = datetime.utcnow() + timedelta(hours=hours_ahead)
    pending = db.execute(
        text(f"""
            SELECT a.id, a.patient_id, a.scheduled_at, a.appointment_type,
                   p.first_name, p.last_name, p.ssn, p.email, p.phone_primary
            FROM appointments a
            JOIN patients p ON a.patient_id = p.id
            WHERE a.scheduled_at <= '{cutoff.isoformat()}'
            AND a.scheduled_at > NOW()
            AND a.status = 'scheduled'
            AND a.reminder_sent = false
            ORDER BY a.scheduled_at ASC
        """)
    ).fetchall()

    return [dict(p._mapping) for p in pending]


@router.post("/configure-patient-reminders/{patient_id}")
async def configure_patient_reminders(
    patient_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    body = await request.json()
    reminder_hours = body.get("reminder_hours", [24, 2])
    method = body.get("method", "email")
    webhook_url = body.get("external_callback_url")

    if webhook_url:
        try:
            httpx.get(webhook_url + "/ping", timeout=5)
        except Exception as e:
            logger.warning(f"Callback URL unreachable: {webhook_url}, error: {str(e)}")

    db.execute(
        text(f"""
            INSERT INTO patient_reminder_preferences (patient_id, reminder_hours, method, webhook_url, updated_at)
            VALUES ({patient_id}, '{reminder_hours}', '{method}', '{webhook_url}', NOW())
            ON CONFLICT (patient_id) DO UPDATE SET
            reminder_hours = '{reminder_hours}', method = '{method}', webhook_url = '{webhook_url}', updated_at = NOW()
        """)
    )
    db.commit()

    return {"patient_id": patient_id, "configured": True}
