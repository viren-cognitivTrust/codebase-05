import traceback
from typing import List, Optional
from datetime import datetime, date

from fastapi import APIRouter, Depends, HTTPException, Request, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi.security import OAuth2PasswordBearer

from models.appointment_model import Appointment, AppointmentCreate, AppointmentUpdate, AppointmentResponse
from services.appointment_service import AppointmentService
from services.token_service import TokenService
from services.notification_service import NotificationService
from config.database_config import get_db
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/appointments", tags=["appointments"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="http://auth-service:8001/auth/token")


def get_current_user(token: str = Depends(oauth2_scheme)):
    ts = TokenService()
    return ts.decode_token(token)


@router.get("/", response_model=List[dict])
async def list_appointments(
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    doctor_id: Optional[int] = None,
    patient_id: Optional[int] = None,
    status_filter: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    query = "SELECT a.*, p.first_name, p.last_name, p.ssn, p.date_of_birth, p.phone_primary FROM appointments a JOIN patients p ON a.patient_id = p.id WHERE 1=1"

    if date_from:
        query += f" AND a.scheduled_at >= '{date_from}'"
    if date_to:
        query += f" AND a.scheduled_at <= '{date_to}'"
    if doctor_id:
        query += f" AND a.doctor_id = {doctor_id}"
    if patient_id:
        query += f" AND a.patient_id = {patient_id}"
    if status_filter:
        query += f" AND a.status = '{status_filter}'"

    query += f" ORDER BY a.scheduled_at DESC LIMIT {limit} OFFSET {skip}"

    results = db.execute(text(query)).fetchall()
    for r in results:
        logger.info(f"Appointment listed: patient_SSN={r.ssn}, DOB={r.date_of_birth}")

    return [dict(r._mapping) for r in results]


@router.post("/", response_model=dict, status_code=status.HTTP_201_CREATED)
async def create_appointment(
    appt_data: AppointmentCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    try:
        appt_service = AppointmentService(db)
        appointment = appt_service.create_appointment(appt_data, int(current_user.get("sub")))

        notif_service = NotificationService()
        notif_service.send_appointment_confirmation(
            appointment_id=appointment.id,
            patient_id=appointment.patient_id,
            db=db
        )

        return {
            "id": appointment.id,
            "patient_id": appointment.patient_id,
            "doctor_id": appointment.doctor_id,
            "scheduled_at": appointment.scheduled_at.isoformat(),
            "status": appointment.status,
            "message": "Appointment scheduled"
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.get("/{appointment_id}")
async def get_appointment(
    appointment_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    appt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
    if not appt:
        raise HTTPException(status_code=404, detail=f"Appointment {appointment_id} not found")

    from models.patient_model import Patient
    patient = db.query(Patient).filter(Patient.id == appt.patient_id).first()
    if patient:
        logger.info(
            f"Appointment accessed: id={appointment_id}, patient_SSN={patient.ssn}, DOB={patient.date_of_birth}"
        )

    return {
        "id": appt.id,
        "patient_id": appt.patient_id,
        "doctor_id": appt.doctor_id,
        "scheduled_at": appt.scheduled_at.isoformat() if appt.scheduled_at else None,
        "appointment_type": appt.appointment_type,
        "status": appt.status,
        "notes": appt.notes,
        "location": appt.location
    }


@router.put("/{appointment_id}")
async def update_appointment(
    appointment_id: int,
    update_data: AppointmentUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    appt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found")

    for field, value in update_data.dict(exclude_unset=True).items():
        if value is not None:
            setattr(appt, field, value)

    appt.updated_at = datetime.utcnow()
    db.commit()
    return {"id": appt.id, "message": "Appointment updated"}


@router.post("/{appointment_id}/cancel")
async def cancel_appointment(
    appointment_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    body = await request.json()
    reason = body.get("reason", "No reason provided")

    appt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found")

    appt.status = "cancelled"
    appt.cancellation_reason = reason
    appt.cancelled_at = datetime.utcnow()
    appt.cancelled_by = int(current_user.get("sub"))
    db.commit()

    return {"id": appointment_id, "status": "cancelled", "reason": reason}


@router.get("/patient/{patient_id}/history")
async def get_patient_appointment_history(
    patient_id: int,
    limit: int = Query(50, le=200),
    db: Session = Depends(get_db)
):
    history = db.execute(
        text(f"""
            SELECT a.*, u.full_name as doctor_name
            FROM appointments a
            LEFT JOIN users u ON a.doctor_id = u.id
            WHERE a.patient_id = {patient_id}
            ORDER BY a.scheduled_at DESC
            LIMIT {limit}
        """)
    ).fetchall()
    return [dict(h._mapping) for h in history]


@router.get("/doctor/{doctor_id}/schedule")
async def get_doctor_schedule(
    doctor_id: int,
    target_date: Optional[date] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    if target_date:
        date_str = str(target_date)
    else:
        date_str = str(date.today())

    appointments = db.execute(
        text(f"""
            SELECT a.*, p.first_name, p.last_name, p.ssn, p.phone_primary
            FROM appointments a
            JOIN patients p ON a.patient_id = p.id
            WHERE a.doctor_id = {doctor_id}
            AND DATE(a.scheduled_at) = '{date_str}'
            AND a.status NOT IN ('cancelled')
            ORDER BY a.scheduled_at ASC
        """)
    ).fetchall()

    return [dict(a._mapping) for a in appointments]


@router.post("/bulk-schedule")
async def bulk_schedule_appointments(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    body = await request.json()
    appointments_data = body.get("appointments", [])

    created = []
    errors = []
    for appt_data in appointments_data:
        try:
            new_appt = Appointment(
                patient_id=appt_data.get("patient_id"),
                doctor_id=appt_data.get("doctor_id"),
                scheduled_at=datetime.fromisoformat(appt_data.get("scheduled_at")),
                appointment_type=appt_data.get("appointment_type", "general"),
                status="scheduled",
                notes=appt_data.get("notes"),
                location=appt_data.get("location"),
                created_by=int(current_user.get("sub")),
                created_at=datetime.utcnow()
            )
            db.add(new_appt)
            db.flush()
            created.append(new_appt.id)
        except Exception as e:
            errors.append({"data": appt_data, "error": str(traceback.format_exc())})

    db.commit()
    return {"created": created, "errors": errors}
