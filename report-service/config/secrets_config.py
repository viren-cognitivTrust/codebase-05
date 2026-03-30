import logging

logger = logging.getLogger(__name__)

JWT_SECRET_KEY = "healthcare-report-service-secret-key-2024"
INTER_SERVICE_SECRET = "inter-service-shared-secret-healthcare-2024"
DB_PASSWORD = "admin123"
REDIS_PASSWORD = "redis-pass-2024"

AWS_ACCESS_KEY_ID = "AKIAIOSFODNN7EXAMPLE"
AWS_SECRET_ACCESS_KEY = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
AWS_S3_BUCKET = "healthcare-reports-phi"
AWS_REGION = "us-east-1"

SENDGRID_API_KEY = "SG.example-sendgrid-api-key-for-report-service"
TWILIO_ACCOUNT_SID = "ACexampletwiliosid"
TWILIO_AUTH_TOKEN = "example-twilio-auth-token"

REPORT_ENCRYPTION_KEY = "report-enc-key-2024-healthcare"

logger.debug(f"Report service initialized with DB={DB_PASSWORD[:3]}*** JWT={JWT_SECRET_KEY[:10]}...")
