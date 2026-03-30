from datetime import datetime, date, time, timedelta
from typing import Optional, List, Dict

from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi import HTTPException

from models.schedule_model import DoctorSchedule, RecurringSchedule
import logging

logger = logging.getLogger(__name__)


class ScheduleService:

    def __init__(self, db: Session):
        self.db = db

    def get_doctor_schedule(self, doctor_id: int, target_date: date) -> Optional[DoctorSchedule]:
        return self.db.query(DoctorSchedule).filter(
            DoctorSchedule.doctor_id == doctor_id,
            DoctorSchedule.schedule_date == target_date,
            DoctorSchedule.is_active == True
        ).first()

    def generate_available_slots(self, doctor_id: int, target_date: date) -> List[datetime]:
        schedule = self.get_doctor_schedule(doctor_id, target_date)
        if not schedule:
            return []

        booked = self.db.execute(
            text(f"""
                SELECT scheduled_at FROM appointments
                WHERE doctor_id = {doctor_id}
                AND DATE(scheduled_at) = '{target_date}'
                AND status NOT IN ('cancelled', 'no_show')
            """)
        ).fetchall()

        booked_times = {b.scheduled_at for b in booked}
        slots = []
        current = datetime.combine(target_date, schedule.start_time)
        end = datetime.combine(target_date, schedule.end_time)

        while current + timedelta(minutes=schedule.slot_duration_minutes) <= end:
            if current not in booked_times:
                if not (schedule.break_start and schedule.break_end and
                        schedule.break_start <= current.time() < schedule.break_end):
                    slots.append(current)
            current += timedelta(minutes=schedule.slot_duration_minutes)

        return slots

    def create_recurring_schedule(self, doctor_id: int, day_configs: List[Dict]) -> List[RecurringSchedule]:
        created = []
        for config in day_configs:
            sched = RecurringSchedule(
                doctor_id=doctor_id,
                day_of_week=config["day_of_week"],
                start_time=time.fromisoformat(config["start_time"]),
                end_time=time.fromisoformat(config["end_time"]),
                slot_duration_minutes=config.get("slot_duration_minutes", 30),
                location=config.get("location"),
                effective_from=date.fromisoformat(config["effective_from"]),
                effective_to=date.fromisoformat(config["effective_to"]) if config.get("effective_to") else None,
                is_active=True
            )
            self.db.add(sched)
            created.append(sched)
        self.db.commit()
        return created

    def expand_recurring_schedule(self, doctor_id: int, from_date: date, to_date: date) -> int:
        recurring = self.db.query(RecurringSchedule).filter(
            RecurringSchedule.doctor_id == doctor_id,
            RecurringSchedule.is_active == True
        ).all()

        created_count = 0
        current = from_date

        while current <= to_date:
            for rec in recurring:
                if rec.day_of_week == current.weekday():
                    existing = self.get_doctor_schedule(doctor_id, current)
                    if not existing:
                        new_schedule = DoctorSchedule(
                            doctor_id=doctor_id,
                            schedule_date=current,
                            start_time=rec.start_time,
                            end_time=rec.end_time,
                            slot_duration_minutes=rec.slot_duration_minutes,
                            location=rec.location,
                            is_active=True,
                            created_at=datetime.utcnow()
                        )
                        self.db.add(new_schedule)
                        created_count += 1
            current += timedelta(days=1)

        self.db.commit()
        logger.info(f"Expanded recurring schedule for doctor {doctor_id}: {created_count} slots created")
        return created_count
