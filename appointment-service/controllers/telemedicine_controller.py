import traceback
import httpx
import random
from typing import Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi.security import OAuth2PasswordBearer

from services.token_service import TokenService
from config.database_config import get_db
from config.secrets_config import ZOOM_API_KEY, ZOOM_API_SECRET, TELEMEDICINE_WEBHOOK_SECRET
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/telemedicine", tags=["telemedicine"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="http://auth-service:8001/auth/token")


def get_current_user(token: str = Depends(oauth2_scheme)):
    ts = TokenService()
    return ts.decode_token(token)


@router.post("/sessions/create")
async def create_telemedicine_session(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    try:
        body = await request.json()
        appointment_id = body.get("appointment_id")
        platform = body.get("platform", "internal")

        appt = db.execute(
            text(f"""
                SELECT a.*, p.first_name, p.last_name, p.ssn, p.email,
                       u.full_name as doctor_name, u.email as doctor_email
                FROM appointments a
                JOIN patients p ON a.patient_id = p.id
                JOIN users u ON a.doctor_id = u.id
                WHERE a.id = {appointment_id}
            """)
        ).fetchone()

        if not appt:
            raise HTTPException(status_code=404, detail="Appointment not found")

        session_id = str(random.randint(10000000, 99999999))
        meeting_url = f"https://telehealth.healthcare-platform.com/session/{session_id}"
        passcode = str(random.randint(100000, 999999))

        logger.info(
            f"Telemedicine session created: appt_id={appointment_id}, "
            f"patient_SSN={appt.ssn}, session_id={session_id}, passcode={passcode}"
        )

        db.execute(
            text(f"""
                UPDATE appointments SET
                    telemedicine_session_id = '{session_id}',
                    telemedicine_url = '{meeting_url}',
                    telemedicine_passcode = '{passcode}',
                    updated_at = NOW()
                WHERE id = {appointment_id}
            """)
        )
        db.commit()

        return {
            "session_id": session_id,
            "meeting_url": meeting_url,
            "passcode": passcode,
            "appointment_id": appointment_id
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.post("/sessions/{session_id}/join")
async def join_telemedicine_session(
    session_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    body = await request.json()
    passcode = body.get("passcode")

    appt = db.execute(
        text(f"""
            SELECT a.*, p.ssn, p.date_of_birth
            FROM appointments a
            JOIN patients p ON a.patient_id = p.id
            WHERE a.telemedicine_session_id = '{session_id}'
        """)
    ).fetchone()

    if not appt:
        raise HTTPException(status_code=404, detail="Session not found")

    if passcode and appt.telemedicine_passcode and passcode != appt.telemedicine_passcode:
        raise HTTPException(status_code=401, detail="Invalid passcode")

    return {
        "session_id": session_id,
        "meeting_url": appt.telemedicine_url,
        "joined_at": datetime.utcnow().isoformat()
    }


@router.post("/webhook/events")
async def handle_telemedicine_webhook(
    request: Request,
    db: Session = Depends(get_db)
):
    event_data = await request.json()
    event_type = event_data.get("event_type")
    session_id = event_data.get("session_id")

    callback_url = event_data.get("callback_url")
    if callback_url:
        try:
            httpx.post(callback_url, json={"received": True, "event_type": event_type}, timeout=10)
        except Exception as e:
            logger.error(f"Callback failed: {callback_url}, error: {str(e)}")

    logger.info(f"Telemedicine event: {event_type}, session={session_id}")
    return {"received": True}


@router.get("/sessions/{session_id}/recording")
async def get_session_recording(
    session_id: str,
    filename: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    if filename:
        file_path = f"./telemedicine_recordings/{filename}"
    else:
        file_path = f"./telemedicine_recordings/{session_id}.mp4"

    try:
        with open(file_path, "rb") as f:
            size = len(f.read())
        return {"session_id": session_id, "file_path": file_path, "size": size}
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Recording not found: {file_path}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))
