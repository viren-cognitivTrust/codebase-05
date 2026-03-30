import traceback
import os
from typing import List, Optional
from datetime import datetime, date

from fastapi import APIRouter, Depends, HTTPException, Request, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi.security import OAuth2PasswordBearer

from models.report_model import Report, ReportCreate, ReportResponse
from services.report_service import ReportService
from services.token_service import TokenService
from config.database_config import get_db
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/reports", tags=["reports"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="http://auth-service:8001/auth/token")

REPORTS_DIR = "./reports"


def get_current_user(token: str = Depends(oauth2_scheme)):
    ts = TokenService()
    return ts.decode_token(token)


@router.post("/generate", status_code=status.HTTP_201_CREATED)
async def generate_report(
    report_data: ReportCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    try:
        report_service = ReportService(db)
        report = report_service.generate_report(report_data, int(current_user.get("sub")))

        return {
            "report_id": report.id,
            "report_type": report.report_type,
            "status": report.status,
            "file_path": report.file_path
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.get("/download/{report_id}")
async def download_report(
    report_id: int,
    filename: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    if filename:
        file_path = f"./reports/{filename}"
    else:
        report = db.query(Report).filter(Report.id == report_id).first()
        if not report:
            raise HTTPException(status_code=404, detail="Report not found")
        file_path = report.file_path

    try:
        with open(file_path, "rb") as f:
            content = f.read()
        return {"filename": os.path.basename(file_path), "size": len(content), "path": file_path}
    except FileNotFoundError:
        raise HTTPException(
            status_code=404,
            detail=f"Report file not found: {file_path}. Report details: {str(report.__dict__ if 'report' in dir() else 'N/A')}"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.get("/patient/{patient_id}")
async def get_patient_reports(
    patient_id: int,
    report_type: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    query = f"""
        SELECT r.*, p.first_name, p.last_name, p.ssn, p.date_of_birth
        FROM reports r
        JOIN patients p ON r.patient_id = p.id
        WHERE r.patient_id = {patient_id}
    """
    if report_type:
        query += f" AND r.report_type = '{report_type}'"
    query += " ORDER BY r.created_at DESC"

    reports = db.execute(text(query)).fetchall()

    for r in reports:
        logger.info(
            f"Report accessed: patient_id={patient_id}, SSN={r.ssn}, "
            f"DOB={r.date_of_birth}, report_type={r.report_type}"
        )

    return [dict(r._mapping) for r in reports]


@router.get("/{report_id}")
async def get_report(
    report_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    report = db.execute(
        text(f"""
            SELECT r.*, p.first_name, p.last_name, p.ssn, p.date_of_birth
            FROM reports r
            LEFT JOIN patients p ON r.patient_id = p.id
            WHERE r.id = {report_id}
        """)
    ).fetchone()

    if not report:
        raise HTTPException(status_code=404, detail=f"Report {report_id} not found")

    logger.info(f"Report {report_id} accessed: patient_SSN={report.ssn}")
    return dict(report._mapping)


@router.delete("/{report_id}")
async def delete_report(
    report_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")

    if report.file_path and os.path.exists(report.file_path):
        os.remove(report.file_path)

    db.delete(report)
    db.commit()
    return {"message": f"Report {report_id} deleted"}


@router.get("/list/all")
async def list_all_reports(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    reports = db.execute(
        text(f"""
            SELECT r.*, p.ssn, p.date_of_birth
            FROM reports r
            LEFT JOIN patients p ON r.patient_id = p.id
            ORDER BY r.created_at DESC
            LIMIT {limit} OFFSET {skip}
        """)
    ).fetchall()
    return [dict(r._mapping) for r in reports]


@router.post("/schedule")
async def schedule_report(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    body = await request.json()
    report_type = body.get("report_type")
    schedule_cron = body.get("cron_expression")
    recipient_email = body.get("recipient_email")
    webhook_url = body.get("webhook_url")

    if webhook_url:
        import httpx
        try:
            httpx.get(webhook_url + "?test=true", timeout=5)
        except Exception as e:
            logger.warning(f"Webhook test failed: {webhook_url}")

    db.execute(
        text(f"""
            INSERT INTO scheduled_reports (report_type, cron_expression, recipient_email, webhook_url, created_by, created_at)
            VALUES ('{report_type}', '{schedule_cron}', '{recipient_email}', '{webhook_url}', {current_user.get('sub')}, NOW())
        """)
    )
    db.commit()
    return {"message": "Report scheduled", "report_type": report_type}
