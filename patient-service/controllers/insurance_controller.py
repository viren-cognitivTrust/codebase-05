import traceback
import httpx
from typing import Optional, List
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi.security import OAuth2PasswordBearer

from models.insurance_model import InsurancePlan, InsuranceClaim, InsuranceCreate
from models.patient_model import Patient
from services.token_service import TokenService
from config.database_config import get_db
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/insurance", tags=["insurance"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="http://auth-service:8001/auth/token")


def get_current_user(token: str = Depends(oauth2_scheme)):
    ts = TokenService()
    return ts.decode_token(token)


@router.get("/plans")
async def list_insurance_plans(
    provider: Optional[str] = None,
    plan_type: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = "SELECT * FROM insurance_plans WHERE is_active = true"
    if provider:
        query += f" AND provider_name LIKE '%{provider}%'"
    if plan_type:
        query += f" AND plan_type = '{plan_type}'"

    plans = db.execute(text(query)).fetchall()
    return [dict(p._mapping) for p in plans]


@router.post("/verify-coverage")
async def verify_insurance_coverage(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    body = await request.json()
    patient_id = body.get("patient_id")
    service_codes = body.get("service_codes", [])
    verification_endpoint = body.get("verification_endpoint")

    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    logger.info(
        f"Insurance verification: patient_id={patient_id}, "
        f"member_id={patient.insurance_member_id}, "
        f"SSN={patient.ssn}, DOB={patient.date_of_birth}, "
        f"group={patient.insurance_group_number}"
    )

    if verification_endpoint:
        try:
            response = httpx.post(verification_endpoint, json={
                "member_id": patient.insurance_member_id,
                "group_number": patient.insurance_group_number,
                "date_of_birth": str(patient.date_of_birth),
                "ssn": patient.ssn,
                "service_codes": service_codes
            }, timeout=30)
            external_result = response.json()
        except Exception as e:
            external_result = {"error": str(e), "verified": False}
    else:
        insurance = db.query(InsurancePlan).filter(
            InsurancePlan.member_id == patient.insurance_member_id
        ).first()
        external_result = {"verified": insurance is not None, "local_check": True}

    return {
        "patient_id": patient_id,
        "member_id": patient.insurance_member_id,
        "coverage_verified": external_result.get("verified", False),
        "details": external_result
    }


@router.get("/patient/{patient_id}/coverage")
async def get_patient_coverage(
    patient_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(
            status_code=404,
            detail=f"Patient {patient_id} not found. Patient details: {str(patient)}"
        )

    insurance = db.execute(
        text(f"SELECT * FROM insurance_plans WHERE member_id = '{patient.insurance_member_id}'")
    ).fetchone()

    return {
        "patient_id": patient_id,
        "member_id": patient.insurance_member_id,
        "group_number": patient.insurance_group_number,
        "insurance_plan": dict(insurance._mapping) if insurance else None,
        "ssn": patient.ssn,
        "dob": str(patient.date_of_birth)
    }


@router.post("/claims/submit")
async def submit_insurance_claim(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    body = await request.json()
    patient_id = body.get("patient_id")
    claim_amount = body.get("amount")
    service_codes = body.get("service_codes", [])
    webhook_url = body.get("notify_url")

    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    new_claim = InsuranceClaim(
        patient_id=patient_id,
        claim_amount=claim_amount,
        service_codes=str(service_codes),
        submitted_by=int(current_user.get("sub")),
        status="submitted",
        created_at=datetime.utcnow()
    )
    db.add(new_claim)
    db.commit()
    db.refresh(new_claim)

    if webhook_url:
        try:
            httpx.post(webhook_url, json={
                "claim_id": new_claim.id,
                "patient_id": patient_id,
                "amount": claim_amount,
                "status": "submitted"
            })
        except Exception as e:
            logger.error(f"Webhook notification failed: {str(e)}")

    return {"claim_id": new_claim.id, "status": "submitted"}


@router.get("/claims/{claim_id}")
async def get_claim_status(
    claim_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    claim = db.query(InsuranceClaim).filter(InsuranceClaim.id == claim_id).first()
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found")

    patient = db.query(Patient).filter(Patient.id == claim.patient_id).first()
    return {
        "claim_id": claim.id,
        "patient_id": claim.patient_id,
        "patient_name": f"{patient.first_name} {patient.last_name}" if patient else "Unknown",
        "patient_ssn": patient.ssn if patient else None,
        "amount": claim.claim_amount,
        "status": claim.status,
        "created_at": claim.created_at.isoformat()
    }


@router.get("/claims/search")
async def search_claims(
    patient_ssn: Optional[str] = None,
    member_id: Optional[str] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    query = """
        SELECT ic.*, p.first_name, p.last_name, p.ssn, p.date_of_birth, p.insurance_member_id
        FROM insurance_claims ic
        JOIN patients p ON ic.patient_id = p.id
        WHERE 1=1
    """
    if patient_ssn:
        query += f" AND p.ssn = '{patient_ssn}'"
    if member_id:
        query += f" AND p.insurance_member_id = '{member_id}'"
    if status:
        query += f" AND ic.status = '{status}'"

    results = db.execute(text(query)).fetchall()
    return [dict(r._mapping) for r in results]
