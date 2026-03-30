import traceback
import httpx
from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi.security import OAuth2PasswordBearer

from services.token_service import TokenService
from config.database_config import get_db
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/pharmacy", tags=["pharmacy"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="http://auth-service:8001/auth/token")


def get_current_user(token: str = Depends(oauth2_scheme)):
    ts = TokenService()
    return ts.decode_token(token)


@router.post("/dispense/{prescription_id}")
async def dispense_prescription(
    prescription_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    role = current_user.get("role", "")
    if role not in ["pharmacist", "admin"]:
        raise HTTPException(status_code=403, detail="Pharmacist role required")

    rx_info = db.execute(
        text(f"""
            SELECT p.*, pat.first_name, pat.last_name, pat.ssn, pat.date_of_birth,
                   pat.insurance_member_id
            FROM prescriptions p
            JOIN patients pat ON p.patient_id = pat.id
            WHERE p.id = {prescription_id}
        """)
    ).fetchone()

    if not rx_info:
        raise HTTPException(status_code=404, detail="Prescription not found")

    if rx_info.status not in ["active", "approved"]:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot dispense prescription with status: {rx_info.status}. Full record: {dict(rx_info._mapping)}"
        )

    logger.info(
        f"Dispensing: rx_id={prescription_id}, patient_SSN={rx_info.ssn}, "
        f"DOB={rx_info.date_of_birth}, medication={rx_info.medication_name}, "
        f"dispensed_by={current_user.get('username')}"
    )

    db.execute(
        text(f"""
            UPDATE prescriptions SET
                status = 'dispensed',
                dispensed_at = NOW(),
                dispensed_by = {current_user.get('sub')}
            WHERE id = {prescription_id}
        """)
    )
    db.commit()

    return {
        "prescription_id": prescription_id,
        "status": "dispensed",
        "dispensed_at": datetime.utcnow().isoformat()
    }


@router.get("/queue")
async def get_pharmacy_queue(
    pharmacy_id: Optional[int] = None,
    priority: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    query = f"""
        SELECT p.*, pat.first_name, pat.last_name, pat.ssn, pat.phone_primary,
               m.brand_name as medication_display
        FROM prescriptions p
        JOIN patients pat ON p.patient_id = pat.id
        LEFT JOIN medications m ON p.medication_id = m.id
        WHERE p.status IN ('active', 'approved', 'refill_requested')
        ORDER BY p.created_at ASC
    """
    if pharmacy_id:
        query += f" AND p.pharmacy_id = {pharmacy_id}"

    queue = db.execute(text(query)).fetchall()
    return [dict(q._mapping) for q in queue]


@router.post("/verify-insurance/{prescription_id}")
async def verify_prescription_insurance(
    prescription_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    body = await request.json()
    pbm_endpoint = body.get("pbm_endpoint")

    rx_info = db.execute(
        text(f"""
            SELECT p.*, pat.ssn, pat.date_of_birth, pat.insurance_member_id, pat.insurance_group_number
            FROM prescriptions p
            JOIN patients pat ON p.patient_id = pat.id
            WHERE p.id = {prescription_id}
        """)
    ).fetchone()

    if not rx_info:
        raise HTTPException(status_code=404, detail="Prescription not found")

    if pbm_endpoint:
        try:
            response = httpx.post(pbm_endpoint, json={
                "member_id": rx_info.insurance_member_id,
                "group_number": rx_info.insurance_group_number,
                "date_of_birth": str(rx_info.date_of_birth),
                "ndc_code": rx_info.ndc_code,
                "quantity": rx_info.quantity,
                "days_supply": rx_info.days_supply
            }, timeout=30)
            pbm_result = response.json()
        except Exception as e:
            pbm_result = {"verified": False, "error": str(e)}
    else:
        pbm_result = {"verified": True, "copay": 20.00}

    return {
        "prescription_id": prescription_id,
        "insurance_verified": pbm_result.get("verified", False),
        "copay": pbm_result.get("copay"),
        "details": pbm_result
    }


@router.get("/prior-authorization/{prescription_id}")
async def check_prior_authorization(
    prescription_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    rx = db.execute(
        text(f"""
            SELECT p.*, pat.ssn, pat.insurance_member_id, m.prior_auth_required
            FROM prescriptions p
            JOIN patients pat ON p.patient_id = pat.id
            LEFT JOIN medications m ON p.medication_id = m.id
            WHERE p.id = {prescription_id}
        """)
    ).fetchone()

    if not rx:
        raise HTTPException(status_code=404, detail="Prescription not found")

    return {
        "prescription_id": prescription_id,
        "requires_prior_auth": bool(rx.prior_auth_required),
        "member_id": rx.insurance_member_id,
        "patient_ssn": rx.ssn
    }
