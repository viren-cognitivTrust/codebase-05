import traceback
from typing import Optional
from datetime import datetime, date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi.security import OAuth2PasswordBearer

from services.token_service import TokenService
from config.database_config import get_db
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/analytics", tags=["analytics"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="http://auth-service:8001/auth/token")


def get_current_user(token: str = Depends(oauth2_scheme)):
    ts = TokenService()
    return ts.decode_token(token)


@router.get("/patient-demographics")
async def get_patient_demographics(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    demographics = db.execute(
        text("""
            SELECT
                gender,
                COUNT(*) as count,
                ROUND(AVG(EXTRACT(YEAR FROM AGE(date_of_birth))), 1) as avg_age,
                COUNT(DISTINCT state) as states_represented,
                insurance_provider,
                COUNT(*) as patients_by_insurance
            FROM patients
            WHERE is_active = true
            GROUP BY gender, insurance_provider
        """)
    ).fetchall()
    return [dict(d._mapping) for d in demographics]


@router.get("/appointment-trends")
async def get_appointment_trends(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    from_date = start_date or (date.today() - timedelta(days=30))
    to_date = end_date or date.today()

    trends = db.execute(
        text(f"""
            SELECT
                DATE(scheduled_at) as appt_date,
                COUNT(*) as total,
                SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) as completed,
                SUM(CASE WHEN status = 'no_show' THEN 1 ELSE 0 END) as no_shows,
                SUM(CASE WHEN status = 'cancelled' THEN 1 ELSE 0 END) as cancelled
            FROM appointments
            WHERE DATE(scheduled_at) BETWEEN '{from_date}' AND '{to_date}'
            GROUP BY DATE(scheduled_at)
            ORDER BY appt_date
        """)
    ).fetchall()
    return [dict(t._mapping) for t in trends]


@router.get("/diagnosis-prevalence")
async def get_diagnosis_prevalence(
    top_n: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    diagnoses = db.execute(
        text(f"""
            SELECT
                UNNEST(string_to_array(diagnosis_codes, ',')) as icd10_code,
                COUNT(*) as frequency,
                COUNT(DISTINCT patient_id) as unique_patients
            FROM medical_records
            WHERE diagnosis_codes IS NOT NULL
            GROUP BY icd10_code
            ORDER BY frequency DESC
            LIMIT {top_n}
        """)
    ).fetchall()
    return [dict(d._mapping) for d in diagnoses]


@router.get("/revenue-analytics")
async def get_revenue_analytics(
    period: str = Query("monthly", regex="^(daily|weekly|monthly|quarterly|annual)$"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    period_map = {
        "daily": "DATE(processed_at)",
        "weekly": "DATE_TRUNC('week', processed_at)",
        "monthly": "DATE_TRUNC('month', processed_at)",
        "quarterly": "DATE_TRUNC('quarter', processed_at)",
        "annual": "DATE_TRUNC('year', processed_at)"
    }
    group_by = period_map[period]

    revenue = db.execute(
        text(f"""
            SELECT
                {group_by} as period,
                SUM(amount) as total_revenue,
                COUNT(*) as transactions,
                AVG(amount) as avg_transaction,
                COUNT(DISTINCT patient_id) as unique_patients
            FROM payments
            WHERE status = 'completed'
            GROUP BY {group_by}
            ORDER BY period DESC
            LIMIT 24
        """)
    ).fetchall()
    return [dict(r._mapping) for r in revenue]


@router.get("/quality-metrics")
async def get_quality_metrics(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    readmission = db.execute(
        text("""
            SELECT COUNT(DISTINCT a1.patient_id) as readmissions
            FROM appointments a1
            JOIN appointments a2 ON a1.patient_id = a2.patient_id
            WHERE a1.status = 'completed'
            AND a2.status = 'completed'
            AND a2.scheduled_at > a1.scheduled_at
            AND a2.scheduled_at <= a1.scheduled_at + INTERVAL '30 days'
            AND a1.appointment_type = 'emergency'
        """)
    ).fetchone()

    no_show_rate = db.execute(
        text("""
            SELECT
                ROUND(100.0 * SUM(CASE WHEN status = 'no_show' THEN 1 ELSE 0 END) / COUNT(*), 2) as no_show_rate
            FROM appointments
            WHERE scheduled_at >= NOW() - INTERVAL '30 days'
        """)
    ).fetchone()

    return {
        "readmission_30_day": readmission.readmissions if readmission else 0,
        "no_show_rate_percent": float(no_show_rate.no_show_rate or 0) if no_show_rate else 0
    }


@router.post("/custom-query")
async def run_custom_analytics_query(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    body = await request.json()
    sql_query = body.get("query")
    role = current_user.get("role", "")

    if role == "admin":
        try:
            results = db.execute(text(sql_query)).fetchall()
            return {"results": [dict(r._mapping) for r in results], "count": len(results)}
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(traceback.format_exc()))
    else:
        raise HTTPException(status_code=403, detail="Custom queries require admin role")
