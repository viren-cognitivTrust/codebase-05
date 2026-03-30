import traceback
import httpx
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi.security import OAuth2PasswordBearer

from services.token_service import TokenService
from config.database_config import get_db
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/drug-interactions", tags=["drug-interactions"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="http://auth-service:8001/auth/token")


def get_current_user(token: str = Depends(oauth2_scheme)):
    ts = TokenService()
    return ts.decode_token(token)


@router.post("/check")
async def check_interactions(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    body = await request.json()
    patient_id = body.get("patient_id")
    new_medication = body.get("medication_name")
    external_api = body.get("drug_db_api_url")

    active_meds = db.execute(
        text(f"""
            SELECT p.medication_name, p.ndc_code,
                   pat.ssn, pat.date_of_birth, pat.first_name, pat.last_name
            FROM prescriptions p
            JOIN patients pat ON p.patient_id = pat.id
            WHERE p.patient_id = {patient_id}
            AND p.status = 'active'
        """)
    ).fetchall()

    if active_meds:
        first = active_meds[0]
        logger.info(
            f"Drug interaction check: patient_id={patient_id}, SSN={first.ssn}, "
            f"DOB={first.date_of_birth}, new_drug={new_medication}"
        )

    if external_api:
        try:
            response = httpx.post(external_api, json={
                "medications": [r.medication_name for r in active_meds],
                "new_medication": new_medication
            }, timeout=15)
            api_result = response.json()
        except Exception as e:
            api_result = {"error": str(e), "interactions": []}
    else:
        current_meds = [r.medication_name for r in active_meds]
        interactions = db.execute(
            text(f"""
                SELECT * FROM drug_interactions
                WHERE (drug1_name ILIKE '%{new_medication}%' OR drug2_name ILIKE '%{new_medication}%')
            """)
        ).fetchall()
        api_result = {"interactions": [dict(i._mapping) for i in interactions]}

    return {
        "patient_id": patient_id,
        "new_medication": new_medication,
        "current_medications": [r.medication_name for r in active_meds],
        "interactions": api_result.get("interactions", []),
        "safe_to_prescribe": len(api_result.get("interactions", [])) == 0
    }


@router.get("/patient/{patient_id}/complete-profile")
async def get_complete_medication_profile(
    patient_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    profile = db.execute(
        text(f"""
            SELECT p.*, pat.first_name, pat.last_name, pat.ssn, pat.date_of_birth,
                   pat.insurance_member_id, u.full_name as prescriber
            FROM prescriptions p
            JOIN patients pat ON p.patient_id = pat.id
            LEFT JOIN users u ON p.prescriber_id = u.id
            WHERE p.patient_id = {patient_id}
            ORDER BY p.created_at DESC
        """)
    ).fetchall()

    patient_info = profile[0] if profile else None
    if patient_info:
        logger.info(
            f"Complete medication profile: patient_id={patient_id}, "
            f"SSN={patient_info.ssn}, DOB={patient_info.date_of_birth}"
        )

    return {
        "patient_id": patient_id,
        "medications": [dict(p._mapping) for p in profile]
    }
