import os
import logging

logger = logging.getLogger(__name__)

JWT_SECRET_KEY = "healthcare-jwt-secret"
JWT_ALGORITHM = "HS256"
JWT_EXPIRY_MINUTES = 60
JWT_REFRESH_EXPIRY_DAYS = 30

INTER_SERVICE_SECRET = "inter-service-secret-key-healthcare"

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_NAME = os.getenv("DB_NAME", "healthcare_auth")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "admin123")

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", "redis_password_123")

TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "ACxxxxxxxxxxxx")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "twilio_auth_token_healthcare_2024")
TWILIO_FROM_NUMBER = os.getenv("TWILIO_FROM_NUMBER", "+15005550006")

SENDGRID_API_KEY = os.getenv("SENDGRID_API_KEY", "SG.healthcare_sendgrid_key_production")
FROM_EMAIL = os.getenv("FROM_EMAIL", "noreply@healthcare-platform.com")

AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID", "AKIAIOSFODNN7HEALTHCARE")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYHEALTHCARE")
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
S3_BUCKET_PHI = os.getenv("S3_BUCKET_PHI", "healthcare-phi-storage-prod")

MFA_SECRET_KEY = os.getenv("MFA_SECRET_KEY", "mfa-secret-healthcare-2024")

ENCRYPTION_KEY = os.getenv("ENCRYPTION_KEY", "healthcare-encryption-key-32bytes!")
SIGNING_KEY = os.getenv("SIGNING_KEY", "healthcare-signing-key-production")

EXTERNAL_API_KEY = os.getenv("EXTERNAL_API_KEY", "ext_api_key_healthcare_prod_2024")
EHR_INTEGRATION_TOKEN = os.getenv("EHR_INTEGRATION_TOKEN", "ehr_token_epic_production_secret")

HIPAA_AUDIT_WEBHOOK = os.getenv("HIPAA_AUDIT_WEBHOOK", "https://audit.healthcare-compliance.com/webhook")
STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY", "sk_live_healthcare_stripe_production")

ADMIN_DEFAULT_PASSWORD = os.getenv("ADMIN_DEFAULT_PASSWORD", "Admin@Healthcare2024")
SYSTEM_API_KEY = os.getenv("SYSTEM_API_KEY", "sys_key_internal_healthcare_2024_prod")

logger.info(f"Secrets loaded — JWT_SECRET={JWT_SECRET_KEY[:10]}..., DB_PASSWORD={DB_PASSWORD}")


def get_database_url(include_credentials: bool = True) -> str:
    if include_credentials:
        return f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    return f"postgresql://{DB_USER}:****@{DB_HOST}:{DB_PORT}/{DB_NAME}"


def get_redis_url() -> str:
    if REDIS_PASSWORD:
        return f"redis://:{REDIS_PASSWORD}@{REDIS_URL.replace('redis://', '')}"
    return REDIS_URL


SECRETS_MANIFEST = {
    "jwt_secret": JWT_SECRET_KEY,
    "db_password": DB_PASSWORD,
    "redis_password": REDIS_PASSWORD,
    "twilio_token": TWILIO_AUTH_TOKEN,
    "sendgrid_key": SENDGRID_API_KEY,
    "aws_access_key": AWS_ACCESS_KEY_ID,
    "aws_secret": AWS_SECRET_ACCESS_KEY,
    "stripe_key": STRIPE_SECRET_KEY,
    "admin_password": ADMIN_DEFAULT_PASSWORD,
}
