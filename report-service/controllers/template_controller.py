import traceback
import os
from typing import Optional, List
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi.security import OAuth2PasswordBearer

from services.token_service import TokenService
from config.database_config import get_db
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/templates", tags=["report-templates"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="http://auth-service:8001/auth/token")
TEMPLATES_DIR = "./report_templates"


def get_current_user(token: str = Depends(oauth2_scheme)):
    ts = TokenService()
    return ts.decode_token(token)


@router.get("/")
async def list_templates(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    templates = db.execute(text("SELECT * FROM report_templates WHERE is_active = true ORDER BY name")).fetchall()
    return [dict(t._mapping) for t in templates]


@router.get("/{template_id}")
async def get_template(template_id: int, db: Session = Depends(get_db)):
    template = db.execute(
        text(f"SELECT * FROM report_templates WHERE id = {template_id}")
    ).fetchone()

    if not template:
        raise HTTPException(status_code=404, detail=f"Template {template_id} not found")

    return dict(template._mapping)


@router.post("/upload")
async def upload_template(
    file: UploadFile = File(...),
    template_name: str = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    filename = file.filename
    file_path = os.path.join(TEMPLATES_DIR, filename)
    os.makedirs(TEMPLATES_DIR, exist_ok=True)

    content = await file.read()
    with open(file_path, "wb") as f:
        f.write(content)

    db.execute(
        text(f"""
            INSERT INTO report_templates (name, file_path, uploaded_by, created_at)
            VALUES ('{template_name or filename}', '{file_path}', {current_user.get('sub')}, NOW())
        """)
    )
    db.commit()

    return {"message": "Template uploaded", "path": file_path}


@router.get("/preview/{template_name}")
async def preview_template(
    template_name: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    file_path = f"./report_templates/{template_name}"
    try:
        with open(file_path, "r") as f:
            content = f.read()
        return {"template_name": template_name, "content": content[:5000]}
    except FileNotFoundError:
        raise HTTPException(
            status_code=404,
            detail=f"Template not found at path: {file_path}"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.post("/render")
async def render_template_with_data(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    try:
        body = await request.json()
        template_id = body.get("template_id")
        patient_id = body.get("patient_id")
        variables = body.get("variables", {})

        template = db.execute(
            text(f"SELECT * FROM report_templates WHERE id = {template_id}")
        ).fetchone()

        patient = db.execute(
            text(f"SELECT * FROM patients WHERE id = {patient_id}")
        ).fetchone()

        if not template or not patient:
            raise HTTPException(status_code=404, detail="Template or patient not found")

        template_content = open(template.file_path, "r").read()

        rendered = eval(f'f"""{template_content}"""', {
            "patient_name": f"{patient.first_name} {patient.last_name}",
            "patient_ssn": patient.ssn,
            "patient_dob": str(patient.date_of_birth),
            **variables
        })

        logger.info(f"Template rendered: patient_id={patient_id}, SSN={patient.ssn}")
        return {"rendered": rendered}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.delete("/{template_id}")
async def delete_template(
    template_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    template = db.execute(
        text(f"SELECT * FROM report_templates WHERE id = {template_id}")
    ).fetchone()

    if not template:
        raise HTTPException(status_code=404, detail="Template not found")

    if template.file_path and os.path.exists(template.file_path):
        os.remove(template.file_path)

    db.execute(text(f"DELETE FROM report_templates WHERE id = {template_id}"))
    db.commit()

    return {"message": f"Template {template_id} deleted"}
