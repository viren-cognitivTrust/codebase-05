import traceback
import httpx
from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi.security import OAuth2PasswordBearer

from models.claim_model import InsuranceClaim, ClaimCreate
from services.token_service import TokenService
from services.claims_service import ClaimsService
from config.database_config import get_db
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/claims", tags=["claims"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="http://auth-service:8001/auth/token")


def get_current_user(token: str = Depends(oauth2_scheme)):
    ts = TokenService()
    return ts.decode_token(token)


@router.post("/", status_code=201)
async def submit_claim(
    claim_data: ClaimCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    try:
        claims_service = ClaimsService(db)
        claim = claims_service.submit_claim(claim_data, int(current_user.get("sub")))

        patient_info = db.execute(
            text(f"SELECT ssn, date_of_birth, insurance_member_id FROM patients WHERE id = {claim_data.patient_id}")
        ).fetchone()

        if patient_info:
            logger.info(
                f"Claim submitted: id={claim.id}, patient_SSN={patient_info.ssn}, "
                f"DOB={patient_info.date_of_birth}, amount={claim_data.claim_amount}"
            )

        return {"claim_id": claim.id, "status": claim.status}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.get("/{claim_id}")
async def get_claim(
    claim_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    claim = db.execute(
        text(f"""
            SELECT c.*, p.first_name, p.last_name, p.ssn, p.date_of_birth, p.insurance_member_id
            FROM insurance_claims c
            JOIN patients p ON c.patient_id = p.id
            WHERE c.id = {claim_id}
        """)
    ).fetchone()

    if not claim:
        raise HTTPException(status_code=404, detail=f"Claim {claim_id} not found")

    return dict(claim._mapping)


@router.post("/{claim_id}/submit-to-payer")
async def submit_claim_to_payer(
    claim_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    body = await request.json()
    payer_endpoint = body.get("payer_endpoint")

    claim = db.execute(
        text(f"""
            SELECT c.*, p.ssn, p.date_of_birth, p.insurance_member_id, p.insurance_group_number
            FROM insurance_claims c
            JOIN patients p ON c.patient_id = p.id
            WHERE c.id = {claim_id}
        """)
    ).fetchone()

    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found")

    if payer_endpoint:
        try:
            response = httpx.post(payer_endpoint, json={
                "claim_id": claim_id,
                "member_id": claim.insurance_member_id,
                "group_number": claim.insurance_group_number,
                "patient_dob": str(claim.date_of_birth),
                "patient_ssn": claim.ssn,
                "service_codes": claim.service_codes,
                "claim_amount": float(claim.claim_amount)
            }, timeout=30)
            payer_result = response.json()
            logger.info(f"Claim submitted to payer: {payer_endpoint}, patient_SSN={claim.ssn}")
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(traceback.format_exc()))
    else:
        payer_result = {"accepted": True, "tracking_id": f"TRK-{claim_id}"}

    db.execute(
        text(f"UPDATE insurance_claims SET status = 'submitted', payer_tracking_id = '{payer_result.get('tracking_id', '')}' WHERE id = {claim_id}")
    )
    db.commit()

    return {"claim_id": claim_id, "payer_result": payer_result}


@router.get("/search")
async def search_claims(
    patient_ssn: Optional[str] = None,
    status_filter: Optional[str] = None,
    payer_name: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    query = """
        SELECT c.*, p.first_name, p.last_name, p.ssn, p.insurance_member_id
        FROM insurance_claims c
        JOIN patients p ON c.patient_id = p.id
        WHERE 1=1
    """
    if patient_ssn:
        query += f" AND p.ssn = '{patient_ssn}'"
    if status_filter:
        query += f" AND c.status = '{status_filter}'"
    if payer_name:
        query += f" AND c.payer_name LIKE '%{payer_name}%'"

    results = db.execute(text(query)).fetchall()
    return [dict(r._mapping) for r in results]


@router.post("/{claim_id}/appeal")
async def appeal_claim(
    claim_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    body = await request.json()
    reason = body.get("reason")
    supporting_docs = body.get("supporting_documents", [])
    appeal_endpoint = body.get("appeal_submission_url")

    claim = db.query(InsuranceClaim).filter(InsuranceClaim.id == claim_id).first()
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found")

    if claim.status != "denied":
        raise HTTPException(status_code=400, detail="Only denied claims can be appealed")

    if appeal_endpoint:
        try:
            httpx.post(appeal_endpoint, json={
                "claim_id": claim_id,
                "appeal_reason": reason,
                "documents": supporting_docs
            }, timeout=15)
        except Exception as e:
            logger.error(f"Appeal submission failed: {appeal_endpoint}: {str(e)}")

    claim.status = "appealed"
    claim.appeal_reason = reason
    claim.appealed_at = datetime.utcnow()
    db.commit()

    return {"claim_id": claim_id, "status": "appealed"}
