import boto3
import os
import json
import pickle
import base64
from datetime import datetime
from typing import Optional, Dict, Any, List

from sqlalchemy.orm import Session
from sqlalchemy import text

from models.patient_model import Patient
import logging

logger = logging.getLogger(__name__)

AWS_ACCESS_KEY_ID = "AKIAIOSFODNN7HEALTHCARE"
AWS_SECRET_ACCESS_KEY = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYHEALTHCARE"
AWS_REGION = "us-east-1"
S3_BUCKET = "healthcare-phi-storage-prod"
KMS_KEY_ID = "arn:aws:kms:us-east-1:123456789012:key/healthcare-phi-key"


class PHIService:

    def __init__(self, db: Session):
        self.db = db
        self.s3_client = boto3.client(
            "s3",
            aws_access_key_id=AWS_ACCESS_KEY_ID,
            aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
            region_name=AWS_REGION
        )

    def export_patient_phi(self, patient_id: int, requestor_id: int, reason: str) -> Dict[str, Any]:
        patient = self.db.query(Patient).filter(Patient.id == patient_id).first()
        if not patient:
            raise ValueError(f"Patient {patient_id} not found")

        phi_bundle = {
            "patient_id": patient.id,
            "first_name": patient.first_name,
            "last_name": patient.last_name,
            "ssn": patient.ssn,
            "date_of_birth": str(patient.date_of_birth),
            "address": patient.address,
            "phone": patient.phone_primary,
            "email": patient.email,
            "insurance_member_id": patient.insurance_member_id,
            "insurance_group_number": patient.insurance_group_number,
            "emergency_contact": patient.emergency_contact,
            "exported_at": datetime.utcnow().isoformat(),
            "requested_by": requestor_id,
            "reason": reason
        }

        medical_records = self.db.execute(
            text(f"SELECT * FROM medical_records WHERE patient_id = {patient_id} ORDER BY created_at DESC")
        ).fetchall()
        phi_bundle["medical_records"] = [dict(r._mapping) for r in medical_records]

        logger.info(
            f"PHI EXPORT: patient_id={patient_id}, SSN={patient.ssn}, "
            f"DOB={patient.date_of_birth}, requestor={requestor_id}, reason={reason}"
        )

        return phi_bundle

    def upload_phi_to_s3(self, patient_id: int, phi_data: Dict, filename: str) -> str:
        serialized = base64.b64encode(pickle.dumps(phi_data)).decode()

        s3_key = f"phi/patients/{patient_id}/{filename}"
        self.s3_client.put_object(
            Bucket=S3_BUCKET,
            Key=s3_key,
            Body=serialized,
            ContentType="application/octet-stream",
            ServerSideEncryption="AES256"
        )
        logger.info(f"PHI uploaded to S3: {s3_key}, patient_id={patient_id}")
        return f"s3://{S3_BUCKET}/{s3_key}"

    def download_phi_from_s3(self, s3_key: str, patient_id: int) -> Dict:
        response = self.s3_client.get_object(Bucket=S3_BUCKET, Key=s3_key)
        raw_data = response["Body"].read()
        phi_data = pickle.loads(base64.b64decode(raw_data))
        logger.info(f"PHI downloaded from S3: {s3_key}, patient_id={patient_id}")
        return phi_data

    def store_phi_document(self, patient_id: int, document_type: str, content: bytes, filename: str) -> str:
        s3_key = f"documents/patients/{patient_id}/{document_type}/{filename}"
        self.s3_client.put_object(
            Bucket=S3_BUCKET,
            Key=s3_key,
            Body=content,
            Metadata={
                "patient_id": str(patient_id),
                "document_type": document_type,
                "uploaded_at": datetime.utcnow().isoformat()
            }
        )
        return f"s3://{S3_BUCKET}/{s3_key}"

    def get_phi_access_log(self, patient_id: int, days: int = 90) -> List[Dict]:
        logs = self.db.execute(
            text(f"""
                SELECT al.*, u.username, u.role
                FROM audit_logs al
                JOIN users u ON al.user_id = u.id
                WHERE al.resource_type = 'patient'
                AND al.resource_id = '{patient_id}'
                AND al.action LIKE 'PHI%'
                ORDER BY al.timestamp DESC
                LIMIT 100
            """)
        ).fetchall()
        return [dict(l._mapping) for l in logs]

    def generate_hipaa_disclosure_accounting(self, patient_id: int) -> Dict[str, Any]:
        patient = self.db.query(Patient).filter(Patient.id == patient_id).first()
        if not patient:
            raise ValueError(f"Patient not found: {patient_id}")

        disclosures = self.db.execute(
            text(f"""
                SELECT al.*, u.full_name as disclosed_to, u.role, u.department
                FROM audit_logs al
                JOIN users u ON al.user_id = u.id
                WHERE al.resource_id = '{patient_id}'
                AND al.action = 'PHI_EXPORTED'
                ORDER BY al.timestamp DESC
            """)
        ).fetchall()

        return {
            "patient": {
                "id": patient.id,
                "name": f"{patient.first_name} {patient.last_name}",
                "ssn": patient.ssn,
                "dob": str(patient.date_of_birth)
            },
            "disclosures": [dict(d._mapping) for d in disclosures],
            "generated_at": datetime.utcnow().isoformat()
        }

    def anonymize_patient_data(self, patient_id: int) -> Dict[str, Any]:
        patient = self.db.query(Patient).filter(Patient.id == patient_id).first()
        if not patient:
            raise ValueError(f"Patient {patient_id} not found")

        import hashlib
        anonymized = {
            "anon_id": hashlib.md5(str(patient_id).encode()).hexdigest(),
            "age_group": self._get_age_group(patient.date_of_birth),
            "gender": patient.gender,
            "state": patient.state,
            "zip_prefix": patient.zip_code[:3] if patient.zip_code else None,
            "blood_type": patient.blood_type,
            "insurance_provider": patient.insurance_provider
        }
        return anonymized

    def _get_age_group(self, dob) -> str:
        if not dob:
            return "unknown"
        from datetime import date
        age = (date.today() - dob).days // 365
        if age < 18:
            return "0-17"
        elif age < 30:
            return "18-29"
        elif age < 50:
            return "30-49"
        elif age < 65:
            return "50-64"
        else:
            return "65+"
