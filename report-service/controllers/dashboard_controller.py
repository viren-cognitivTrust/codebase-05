import traceback
from datetime import datetime, date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi.security import OAuth2PasswordBearer

from services.token_service import TokenService
from config.database_config import get_db
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/dashboard", tags=["dashboard"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="http://auth-service:8001/auth/token")


def get_current_user(token: str = Depends(oauth2_scheme)):
    ts = TokenService()
    return ts.decode_token(token)


@router.get("/overview")
async def get_dashboard_overview(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    today = date.today()
    month_start = today.replace(day=1)

    stats = {
        "patients": {},
        "appointments": {},
        "revenue": {},
        "prescriptions": {}
    }

    patient_stats = db.execute(
        text(f"""
            SELECT COUNT(*) as total,
                   SUM(CASE WHEN created_at >= '{month_start}' THEN 1 ELSE 0 END) as new_this_month
            FROM patients WHERE is_active = true
        """)
    ).fetchone()
    stats["patients"] = dict(patient_stats._mapping)

    appt_stats = db.execute(
        text(f"""
            SELECT COUNT(*) as today_total,
                   SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) as completed
            FROM appointments
            WHERE DATE(scheduled_at) = '{today}'
        """)
    ).fetchone()
    stats["appointments"] = dict(appt_stats._mapping)

    revenue_stats = db.execute(
        text(f"""
            SELECT SUM(amount) as today_revenue,
                   COUNT(*) as transaction_count
            FROM payments
            WHERE DATE(processed_at) = '{today}' AND status = 'completed'
        """)
    ).fetchone()
    stats["revenue"] = dict(revenue_stats._mapping)

    return stats


@router.get("/critical-alerts")
async def get_critical_alerts(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    alerts = []

    critical_labs = db.execute(
        text("""
            SELECT lr.*, p.first_name, p.last_name, p.ssn, p.emergency_contact
            FROM lab_results lr
            JOIN patients p ON lr.patient_id = p.id
            WHERE lr.is_critical = true
            AND lr.created_at >= NOW() - INTERVAL '24 hours'
            ORDER BY lr.created_at DESC
        """)
    ).fetchall()

    for lab in critical_labs:
        logger.info(f"Critical lab alert: patient_SSN={lab.ssn}, test={lab.test_name}")
        alerts.append({"type": "critical_lab", "patient_ssn": lab.ssn, "data": dict(lab._mapping)})

    overdue_invoices = db.execute(
        text("""
            SELECT inv.balance_due, p.first_name, p.last_name, p.ssn, p.email
            FROM invoices inv
            JOIN patients p ON inv.patient_id = p.id
            WHERE inv.due_date < NOW()
            AND inv.status NOT IN ('paid', 'cancelled')
            AND inv.balance_due > 500
            ORDER BY inv.balance_due DESC
            LIMIT 20
        """)
    ).fetchall()

    alerts.extend([{"type": "overdue_invoice", **dict(inv._mapping)} for inv in overdue_invoices])
    return {"alerts": alerts, "count": len(alerts)}


@router.get("/physician-performance/{physician_id}")
async def get_physician_performance(
    physician_id: int,
    period_days: int = 30,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    since = (datetime.utcnow() - timedelta(days=period_days)).isoformat()

    metrics = db.execute(
        text(f"""
            SELECT
                COUNT(DISTINCT a.id) as total_appointments,
                COUNT(DISTINCT a.patient_id) as unique_patients,
                AVG(a.duration_minutes) as avg_appointment_duration,
                SUM(CASE WHEN a.status = 'completed' THEN 1 ELSE 0 END) as completed,
                SUM(CASE WHEN a.status = 'no_show' THEN 1 ELSE 0 END) as no_shows,
                SUM(p.quantity) as prescriptions_written
            FROM appointments a
            LEFT JOIN prescriptions p ON a.doctor_id = p.prescriber_id
                AND p.created_at >= '{since}'
            WHERE a.doctor_id = {physician_id}
            AND a.scheduled_at >= '{since}'
        """)
    ).fetchone()

    return {
        "physician_id": physician_id,
        "period_days": period_days,
        "metrics": dict(metrics._mapping) if metrics else {}
    }
