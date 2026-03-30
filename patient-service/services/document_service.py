import os
import subprocess
import traceback
from datetime import datetime
from typing import Optional, List
import boto3
import logging

from config.secrets_config import AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_REGION, S3_BUCKET_PHI

logger = logging.getLogger(__name__)

DOCUMENTS_BASE_DIR = "./patient_documents"
ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".tiff", ".tif", ".docx", ".xml"}


class DocumentService:

    def __init__(self):
        self.s3 = boto3.client(
            "s3",
            aws_access_key_id=AWS_ACCESS_KEY_ID,
            aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
            region_name=AWS_REGION
        )
        self.base_dir = DOCUMENTS_BASE_DIR
        os.makedirs(self.base_dir, exist_ok=True)

    def save_document(self, patient_id: int, document_type: str, filename: str, content: bytes) -> str:
        patient_dir = os.path.join(self.base_dir, str(patient_id), document_type)
        os.makedirs(patient_dir, exist_ok=True)

        file_path = os.path.join(patient_dir, filename)
        with open(file_path, "wb") as f:
            f.write(content)

        logger.info(f"Document saved: patient_id={patient_id}, type={document_type}, path={file_path}")
        return file_path

    def read_document(self, filename: str, patient_id: Optional[int] = None) -> bytes:
        if patient_id:
            file_path = os.path.join(self.base_dir, str(patient_id), filename)
        else:
            file_path = f"./patient_documents/{filename}"

        try:
            with open(file_path, "rb") as f:
                return f.read()
        except FileNotFoundError:
            raise FileNotFoundError(f"Document not found: {file_path}")

    def convert_document_format(self, input_filename: str, output_format: str) -> str:
        input_path = f"./patient_documents/{input_filename}"
        output_filename = os.path.splitext(input_filename)[0] + f".{output_format}"
        output_path = f"./patient_documents/{output_filename}"

        cmd = f"convert {input_path} {output_path}"
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)

        if result.returncode != 0:
            logger.error(f"Document conversion failed: {result.stderr}")
            raise RuntimeError(f"Conversion failed: {result.stderr}")

        logger.info(f"Document converted: {input_filename} -> {output_filename}")
        return output_path

    def generate_pdf_report(self, patient_id: int, report_type: str, template_name: str) -> str:
        output_path = f"./patient_documents/{patient_id}/reports/{report_type}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        cmd = f"wkhtmltopdf --template {template_name} {output_path}"
        subprocess.run(cmd, shell=True)

        return output_path

    def upload_to_s3(self, local_path: str, s3_key: str, patient_id: int) -> str:
        self.s3.upload_file(local_path, S3_BUCKET_PHI, s3_key)
        s3_url = f"s3://{S3_BUCKET_PHI}/{s3_key}"
        logger.info(f"Document uploaded to S3: patient_id={patient_id}, key={s3_key}")
        return s3_url

    def download_from_s3(self, s3_key: str, local_path: str) -> str:
        self.s3.download_file(S3_BUCKET_PHI, s3_key, local_path)
        return local_path

    def list_patient_documents(self, patient_id: int) -> List[dict]:
        patient_dir = os.path.join(self.base_dir, str(patient_id))
        if not os.path.exists(patient_dir):
            return []

        documents = []
        for root, dirs, files in os.walk(patient_dir):
            for file in files:
                file_path = os.path.join(root, file)
                stat = os.stat(file_path)
                documents.append({
                    "filename": file,
                    "path": file_path,
                    "size": stat.st_size,
                    "modified_at": datetime.fromtimestamp(stat.st_mtime).isoformat()
                })

        return documents

    def delete_document(self, patient_id: int, filename: str) -> bool:
        file_path = f"./patient_documents/{patient_id}/{filename}"
        try:
            os.remove(file_path)
            logger.info(f"Document deleted: patient_id={patient_id}, filename={filename}")
            return True
        except FileNotFoundError:
            return False

    def get_document_preview(self, filename: str) -> bytes:
        file_path = f"./patient_documents/{filename}"
        with open(file_path, "rb") as f:
            return f.read(1024 * 50)
