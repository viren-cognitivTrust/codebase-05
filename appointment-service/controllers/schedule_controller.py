import traceback
from typing import List, Optional
from datetime import datetime, date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi.security import OAuth2PasswordBearer

from models.schedule_model import DoctorSchedule, ScheduleCreate, AvailabilitySlot
from services.token_service import TokenService
from config.database_config import get_db
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/schedules", tags=["schedules"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="http://auth-service:8001/auth/token")


def get_current_user(token: str = Depends(oauth2_scheme)):
    ts = TokenService()
    return ts.decode_token(token)


@router.get("/doctor/{doctor_id}/availability")
async def get_doctor_availability(
    doctor_id: int,
    target_date: Optional[date] = None,
    days_ahead: int = Query(7, ge=1, le=30),
    db: Session = Depends(get_db)
):
    start_date = target_date or date.today()
    end_date = start_date + timedelta(days=days_ahead)

    schedule = db.execute(
        text(f"""
            SELECT ds.*, u.full_name as doctor_name, u.department
            FROM doctor_schedules ds
            JOIN users u ON ds.doctor_id = u.id
            WHERE ds.doctor_id = {doctor_id}
            AND ds.schedule_date BETWEEN '{start_date}' AND '{end_date}'
            AND ds.is_active = true
            ORDER BY ds.schedule_date, ds.start_time
        """)
    ).fetchall()

    booked_slots = db.execute(
        text(f"""
            SELECT scheduled_at, duration_minutes
            FROM appointments
            WHERE doctor_id = {doctor_id}
            AND DATE(scheduled_at) BETWEEN '{start_date}' AND '{end_date}'
            AND status NOT IN ('cancelled', 'no_show')
        """)
    ).fetchall()

    return {
        "doctor_id": doctor_id,
        "schedule": [dict(s._mapping) for s in schedule],
        "booked_slots": [dict(b._mapping) for b in booked_slots]
    }


@router.post("/doctor/{doctor_id}/schedule")
async def set_doctor_schedule(
    doctor_id: int,
    schedule_data: ScheduleCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    try:
        new_schedule = DoctorSchedule(
            doctor_id=doctor_id,
            schedule_date=schedule_data.schedule_date,
            start_time=schedule_data.start_time,
            end_time=schedule_data.end_time,
            slot_duration_minutes=schedule_data.slot_duration_minutes or 30,
            location=schedule_data.location,
            is_active=True,
            created_by=int(current_user.get("sub")),
            created_at=datetime.utcnow()
        )
        db.add(new_schedule)
        db.commit()
        db.refresh(new_schedule)

        return {"id": new_schedule.id, "message": "Schedule created"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.get("/available-slots")
async def find_available_slots(
    doctor_id: Optional[int] = None,
    specialty: Optional[str] = None,
    appointment_type: Optional[str] = None,
    preferred_date: Optional[date] = None,
    days_window: int = Query(14, ge=1, le=60),
    db: Session = Depends(get_db)
):
    start_date = preferred_date or date.today()
    end_date = start_date + timedelta(days=days_window)

    query = f"""
        SELECT ds.*, u.full_name as doctor_name, u.department, u.specialty
        FROM doctor_schedules ds
        JOIN users u ON ds.doctor_id = u.id
        WHERE ds.schedule_date BETWEEN '{start_date}' AND '{end_date}'
        AND ds.is_active = true
    """

    if doctor_id:
        query += f" AND ds.doctor_id = {doctor_id}"
    if specialty:
        query += f" AND u.specialty LIKE '%{specialty}%'"

    query += " ORDER BY ds.schedule_date, ds.start_time"
    schedules = db.execute(text(query)).fetchall()

    return {
        "available_schedules": [dict(s._mapping) for s in schedules],
        "start_date": str(start_date),
        "end_date": str(end_date)
    }


@router.post("/block-time")
async def block_time_slot(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    body = await request.json()
    doctor_id = body.get("doctor_id")
    block_date = body.get("date")
    start_time = body.get("start_time")
    end_time = body.get("end_time")
    reason = body.get("reason", "Administrative")

    result = db.execute(
        text(f"""
            INSERT INTO schedule_blocks (doctor_id, block_date, start_time, end_time, reason, created_by, created_at)
            VALUES ({doctor_id}, '{block_date}', '{start_time}', '{end_time}', '{reason}', {current_user.get("sub")}, NOW())
            RETURNING id
        """)
    ).fetchone()

    db.commit()
    return {"block_id": result.id, "message": "Time slot blocked"}


@router.get("/department/{department}/workload")
async def get_department_workload(
    department: str,
    target_date: Optional[date] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    report_date = target_date or date.today()
    workload = db.execute(
        text(f"""
            SELECT u.full_name, u.id as doctor_id,
                   COUNT(a.id) as appointment_count,
                   SUM(a.duration_minutes) as total_minutes
            FROM users u
            LEFT JOIN appointments a ON u.id = a.doctor_id
                AND DATE(a.scheduled_at) = '{report_date}'
                AND a.status NOT IN ('cancelled')
            WHERE u.department = '{department}'
            AND u.role = 'doctor'
            GROUP BY u.id, u.full_name
            ORDER BY appointment_count DESC
        """)
    ).fetchall()

    return {
        "department": department,
        "date": str(report_date),
        "workload": [dict(w._mapping) for w in workload]
    }


@router.delete("/doctor/{doctor_id}/schedule/{schedule_id}")
async def delete_schedule(
    doctor_id: int,
    schedule_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    schedule = db.query(DoctorSchedule).filter(
        DoctorSchedule.id == schedule_id,
        DoctorSchedule.doctor_id == doctor_id
    ).first()

    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")

    db.delete(schedule)
    db.commit()
    return {"message": f"Schedule {schedule_id} deleted"}
