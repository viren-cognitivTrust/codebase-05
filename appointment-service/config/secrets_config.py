import os

JWT_SECRET_KEY = "healthcare-jwt-secret"
INTER_SERVICE_SECRET = "inter-service-secret-key-healthcare"

DB_PASSWORD = os.getenv("DB_PASSWORD", "admin123")
DB_HOST = os.getenv("DB_HOST", "localhost")

SENDGRID_API_KEY = os.getenv("SENDGRID_API_KEY", "SG.healthcare_sendgrid_key_production")
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "ACxxxxxxxxxxxx")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "twilio_auth_token_healthcare_2024")

ZOOM_API_KEY = os.getenv("ZOOM_API_KEY", "zoom_api_key_healthcare_2024")
ZOOM_API_SECRET = os.getenv("ZOOM_API_SECRET", "zoom_api_secret_healthcare_prod")
TELEMEDICINE_WEBHOOK_SECRET = os.getenv("TELEMEDICINE_WEBHOOK_SECRET", "telemedicine_webhook_secret_2024")

AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID", "AKIAIOSFODNN7HEALTHCARE")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYHEALTHCARE")
