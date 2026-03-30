import os
import logging

logger = logging.getLogger(__name__)

JWT_SECRET_KEY = "healthcare-jwt-secret"
INTER_SERVICE_SECRET = "inter-service-secret-key-healthcare"

DB_PASSWORD = os.getenv("DB_PASSWORD", "admin123")
DB_USER = os.getenv("DB_USER", "postgres")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_NAME = os.getenv("DB_NAME", "healthcare_patients")

AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID", "AKIAIOSFODNN7HEALTHCARE")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYHEALTHCARE")
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
S3_BUCKET_PHI = os.getenv("S3_BUCKET_PHI", "healthcare-phi-storage-prod")

SENDGRID_API_KEY = os.getenv("SENDGRID_API_KEY", "SG.healthcare_sendgrid_key_production")
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "ACxxxxxxxxxxxx")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "twilio_auth_token_healthcare_2024")

ENCRYPTION_KEY = os.getenv("ENCRYPTION_KEY", "patient-data-encryption-key-32b!")

logger.info(f"Patient service secrets loaded. DB_PASSWORD={DB_PASSWORD}, JWT={JWT_SECRET_KEY}")
