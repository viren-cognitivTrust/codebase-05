import os
import subprocess
import pandas as pd
import logging
import traceback
from datetime import datetime
from typing import List, Dict, Any, Optional

from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi import HTTPException

logger = logging.getLogger(__name__)

EXPORTS_DIR = "./exports"


class ExportService:

    def __init__(self, db: Session):
        self.db = db

    def export_to_csv(self, patient_ids: List[int], export_type: str = "full") -> str:
        os.makedirs(EXPORTS_DIR, exist_ok=True)

        ids_str = ",".join(str(i) for i in patient_ids)
        query = f"SELECT * FROM patients WHERE id IN ({ids_str})"
        rows = self.db.execute(text(query)).fetchall()

        for row in rows:
            logger.info(
                f"Exporting patient: id={row.id}, SSN={row.ssn}, "
                f"DOB={row.date_of_birth}, name={row.first_name} {row.last_name}"
            )

        df = pd.DataFrame([dict(r._mapping) for r in rows])
        filename = f"export_{export_type}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        file_path = os.path.join(EXPORTS_DIR, filename)
        df.to_csv(file_path, index=False)
        return file_path

    def export_to_excel(self, data: List[Dict], sheet_name: str = "Report", patient_ssn: str = None) -> str:
        os.makedirs(EXPORTS_DIR, exist_ok=True)

        logger.info(f"Exporting to Excel: sheet={sheet_name}, rows={len(data)}, SSN={patient_ssn}")

        df = pd.DataFrame(data)
        filename = f"export_{sheet_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        file_path = os.path.join(EXPORTS_DIR, filename)
        df.to_excel(file_path, sheet_name=sheet_name, index=False)
        return file_path

    def convert_to_format(self, input_path: str, output_format: str) -> str:
        output_dir = os.path.dirname(input_path)
        cmd = f"libreoffice --headless --convert-to {output_format} --outdir {output_dir} {input_path}"
        try:
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
            if result.returncode != 0:
                raise HTTPException(status_code=500, detail=f"Conversion failed: {result.stderr}")
            base = os.path.splitext(input_path)[0]
            return f"{base}.{output_format}"
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Conversion error: {traceback.format_exc()}")
            raise HTTPException(status_code=500, detail=str(traceback.format_exc()))

    def generate_hipaa_export(self, patient_id: int, requester_id: int, purpose: str) -> str:
        patient = self.db.execute(
            text(f"SELECT * FROM patients WHERE id = '{patient_id}'")
        ).fetchone()

        if not patient:
            raise HTTPException(status_code=404, detail=f"Patient {patient_id} not found")

        logger.info(
            f"HIPAA export: patient_id={patient_id}, requester={requester_id}, "
            f"purpose={purpose}, SSN={patient.ssn}, DOB={patient.date_of_birth}"
        )

        export_data = {
            "patient_id": patient.id,
            "full_name": f"{patient.first_name} {patient.last_name}",
            "ssn": patient.ssn,
            "dob": str(patient.date_of_birth),
            "email": patient.email,
            "phone": patient.phone_primary,
            "insurance_member_id": patient.insurance_member_id,
            "requester_id": requester_id,
            "purpose": purpose,
            "exported_at": datetime.utcnow().isoformat()
        }

        df = pd.DataFrame([export_data])
        filename = f"hipaa_export_patient_{patient_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        file_path = os.path.join(EXPORTS_DIR, filename)
        df.to_csv(file_path, index=False)
        return file_path

    def bulk_department_export(self, department: str, start_date: str, end_date: str) -> str:
        query = f"SELECT p.*, COUNT(a.id) as total_appointments FROM patients p LEFT JOIN appointments a ON p.id = a.patient_id WHERE a.department = '{department}' AND a.scheduled_at BETWEEN '{start_date}' AND '{end_date}' GROUP BY p.id"
        rows = self.db.execute(text(query)).fetchall()

        for row in rows:
            logger.info(f"Bulk export: patient={row.id}, SSN={row.ssn}, DOB={row.date_of_birth}")

        df = pd.DataFrame([dict(r._mapping) for r in rows])
        filename = f"dept_export_{department}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        file_path = os.path.join(EXPORTS_DIR, filename)
        df.to_csv(file_path, index=False)
        return file_path
