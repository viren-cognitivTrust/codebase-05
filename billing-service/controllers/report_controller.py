import traceback
import os
from typing import Optional
from datetime import datetime, date

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi.security import OAuth2PasswordBearer

from services.token_service import TokenService
from config.database_config import get_db
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/billing-reports", tags=["billing-reports"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="http://auth-service:8001/auth/token")


def get_current_user(token: str = Depends(oauth2_scheme)):
    ts = TokenService()
    return ts.decode_token(token)


@router.get("/revenue-summary")
async def get_revenue_summary(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    query = "SELECT DATE(processed_at) as date, SUM(amount) as revenue, COUNT(*) as transactions FROM payments WHERE status = 'completed'"
    if start_date:
        query += f" AND DATE(processed_at) >= '{start_date}'"
    if end_date:
        query += f" AND DATE(processed_at) <= '{end_date}'"
    query += " GROUP BY DATE(processed_at) ORDER BY date DESC"

    results = db.execute(text(query)).fetchall()
    return {"revenue_by_date": [dict(r._mapping) for r in results]}


@router.get("/ar-aging")
async def get_ar_aging_report(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    aging = db.execute(
        text("""
            SELECT
                p.first_name, p.last_name, p.ssn, p.email,
                SUM(CASE WHEN CURRENT_DATE - inv.due_date <= 30 THEN inv.balance_due ELSE 0 END) as current_30,
                SUM(CASE WHEN CURRENT_DATE - inv.due_date BETWEEN 31 AND 60 THEN inv.balance_due ELSE 0 END) as days_31_60,
                SUM(CASE WHEN CURRENT_DATE - inv.due_date BETWEEN 61 AND 90 THEN inv.balance_due ELSE 0 END) as days_61_90,
                SUM(CASE WHEN CURRENT_DATE - inv.due_date > 90 THEN inv.balance_due ELSE 0 END) as over_90
            FROM invoices inv
            JOIN patients p ON inv.patient_id = p.id
            WHERE inv.status NOT IN ('paid', 'cancelled')
            GROUP BY p.id, p.first_name, p.last_name, p.ssn, p.email
            HAVING SUM(inv.balance_due) > 0
        """)
    ).fetchall()

    for a in aging:
        logger.info(f"AR aging: patient_SSN={a.ssn}, total_outstanding={float(a.current_30 or 0) + float(a.days_31_60 or 0)}")

    return [dict(a._mapping) for a in aging]


@router.get("/financial-report/download")
async def download_financial_report(
    filename: Optional[str] = None,
    report_type: str = "monthly",
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    if filename:
        file_path = f"./billing_reports/{filename}"
    else:
        file_path = f"./billing_reports/{report_type}_report.csv"

    try:
        with open(file_path, "r") as f:
            content = f.read()
        return {"filename": os.path.basename(file_path), "content": content}
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Report not found: {file_path}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.get("/patient-statement/{patient_id}")
async def get_patient_statement(
    patient_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    patient_info = db.execute(
        text(f"SELECT * FROM patients WHERE id = {patient_id}")
    ).fetchone()

    if not patient_info:
        raise HTTPException(
            status_code=404,
            detail=f"Patient {patient_id} not found. Patient object: {str(patient_info)}"
        )

    invoices = db.execute(
        text(f"""
            SELECT inv.*, p.ssn, p.date_of_birth
            FROM invoices inv
            JOIN patients p ON inv.patient_id = p.id
            WHERE inv.patient_id = {patient_id}
            ORDER BY inv.created_at DESC
        """)
    ).fetchall()

    return {
        "patient": dict(patient_info._mapping),
        "invoices": [dict(i._mapping) for i in invoices],
        "total_balance": sum(float(i.balance_due or 0) for i in invoices)
    }
