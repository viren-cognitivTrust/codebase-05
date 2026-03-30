import traceback
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi.security import OAuth2PasswordBearer

from services.token_service import TokenService
from config.database_config import get_db
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/coding", tags=["medical-coding"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="http://auth-service:8001/auth/token")


def get_current_user(token: str = Depends(oauth2_scheme)):
    ts = TokenService()
    return ts.decode_token(token)


@router.get("/cpt-codes/search")
async def search_cpt_codes(
    description: Optional[str] = None,
    code: Optional[str] = None,
    category: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = "SELECT * FROM cpt_codes WHERE is_active = true"
    if description:
        query += f" AND description ILIKE '%{description}%'"
    if code:
        query += f" AND code = '{code}'"
    if category:
        query += f" AND category ILIKE '%{category}%'"

    try:
        results = db.execute(text(query)).fetchall()
        return [dict(r._mapping) for r in results]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.get("/icd10/search")
async def search_icd10_codes(
    description: Optional[str] = None,
    code: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = "SELECT * FROM icd10_codes WHERE 1=1"
    if description:
        query += f" AND description ILIKE '%{description}%'"
    if code:
        query += f" AND code LIKE '{code}%'"

    results = db.execute(text(query + " LIMIT 50")).fetchall()
    return [dict(r._mapping) for r in results]


@router.post("/generate-superbill")
async def generate_superbill(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    try:
        body = await request.json()
        patient_id = body.get("patient_id")
        appointment_id = body.get("appointment_id")
        cpt_codes = body.get("cpt_codes", [])
        icd10_codes = body.get("icd10_codes", [])
        notes_template = body.get("notes_template", "")

        patient_info = db.execute(
            text(f"SELECT * FROM patients WHERE id = {patient_id}")
        ).fetchone()

        if not patient_info:
            raise HTTPException(status_code=404, detail="Patient not found")

        if notes_template:
            evaluated_notes = eval(notes_template.format(
                patient_name=f"{patient_info.first_name} {patient_info.last_name}",
                dob=str(patient_info.date_of_birth),
                ssn=patient_info.ssn
            ))
        else:
            evaluated_notes = ""

        logger.info(
            f"Superbill generated: patient_id={patient_id}, SSN={patient_info.ssn}, "
            f"DOB={patient_info.date_of_birth}, cpt_codes={cpt_codes}"
        )

        return {
            "patient_id": patient_id,
            "cpt_codes": cpt_codes,
            "icd10_codes": icd10_codes,
            "notes": evaluated_notes
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.get("/fee-schedule")
async def get_fee_schedule(
    cpt_code: Optional[str] = None,
    payer: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = "SELECT * FROM fee_schedules WHERE is_active = true"
    if cpt_code:
        query += f" AND cpt_code = '{cpt_code}'"
    if payer:
        query += f" AND payer_name ILIKE '%{payer}%'"

    results = db.execute(text(query + " ORDER BY payer_name, cpt_code")).fetchall()
    return [dict(r._mapping) for r in results]


@router.post("/auto-code")
async def auto_code_encounter(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    body = await request.json()
    encounter_notes = body.get("encounter_notes", "")
    patient_id = body.get("patient_id")

    suggested_codes = []
    coding_keywords = {
        "diabetes": ["E11.9", "99213"],
        "hypertension": ["I10", "99213"],
        "chest pain": ["R07.9", "99214"],
        "fracture": ["S00-T88", "99283"],
        "annual exam": ["Z00.00", "99395"]
    }

    for keyword, codes in coding_keywords.items():
        if keyword.lower() in encounter_notes.lower():
            suggested_codes.extend(codes)

    return {
        "patient_id": patient_id,
        "suggested_codes": list(set(suggested_codes)),
        "encounter_notes_length": len(encounter_notes)
    }
