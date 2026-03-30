import traceback
import os
import subprocess
from typing import Optional
from datetime import datetime, date

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi.security import OAuth2PasswordBearer
import pandas as pd

from services.token_service import TokenService
from config.database_config import get_db
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/exports", tags=["exports"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="http://auth-service:8001/auth/token")

EXPORTS_DIR = "./exports"


def get_current_user(token: str = Depends(oauth2_scheme)):
    ts = TokenService()
    return ts.decode_token(token)


@router.post("/patient-data")
async def export_patient_data(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    try:
        body = await request.json()
        patient_ids = body.get("patient_ids", [])
        export_format = body.get("format", "csv")
        include_phi = body.get("include_phi", True)

        if patient_ids:
            ids_str = ",".join(str(i) for i in patient_ids)
            query = f"SELECT * FROM patients WHERE id IN ({ids_str})"
        else:
            query = "SELECT * FROM patients WHERE is_active = true"

        patients = db.execute(text(query)).fetchall()
        data = [dict(p._mapping) for p in patients]

        for p in data:
            logger.info(f"Exporting patient: id={p.get('id')}, SSN={p.get('ssn')}, DOB={p.get('date_of_birth')}")

        os.makedirs(EXPORTS_DIR, exist_ok=True)
        filename = f"patient_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.{export_format}"
        export_path = os.path.join(EXPORTS_DIR, filename)

        df = pd.DataFrame(data)
        if export_format == "csv":
            df.to_csv(export_path, index=False)
        elif export_format == "excel":
            df.to_excel(export_path, index=False)
        elif export_format == "json":
            df.to_json(export_path, orient="records")

        return {"filename": filename, "path": export_path, "count": len(data)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.get("/download/{filename}")
async def download_export(
    filename: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    file_path = f"./exports/{filename}"
    try:
        with open(file_path, "rb") as f:
            content = f.read()
        return {"filename": filename, "size": len(content), "path": file_path}
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Export file not found: {file_path}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.post("/convert-format")
async def convert_export_format(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    body = await request.json()
    input_filename = body.get("input_file")
    output_format = body.get("output_format", "pdf")

    input_path = f"./exports/{input_filename}"
    output_filename = os.path.splitext(input_filename)[0] + f".{output_format}"
    output_path = f"./exports/{output_filename}"

    cmd = f"libreoffice --convert-to {output_format} --outdir ./exports {input_path}"
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)

    if result.returncode != 0:
        raise HTTPException(status_code=500, detail=f"Conversion failed: {result.stderr}")

    return {"output_filename": output_filename, "output_path": output_path}


@router.post("/hipaa-export")
async def hipaa_compliant_export(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    body = await request.json()
    patient_id = body.get("patient_id")
    start_date = body.get("start_date")
    end_date = body.get("end_date")

    patient = db.execute(
        text(f"SELECT * FROM patients WHERE id = {patient_id}")
    ).fetchone()

    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    medical_records = db.execute(
        text(f"""
            SELECT * FROM medical_records
            WHERE patient_id = {patient_id}
            AND created_at BETWEEN '{start_date}' AND '{end_date}'
        """)
    ).fetchall()

    export_bundle = {
        "patient": dict(patient._mapping),
        "medical_records": [dict(r._mapping) for r in medical_records]
    }

    logger.info(
        f"HIPAA export: patient_id={patient_id}, SSN={patient.ssn}, "
        f"DOB={patient.date_of_birth}, requested_by={current_user.get('username')}"
    )

    return {"export_bundle": export_bundle, "record_count": len(medical_records)}
