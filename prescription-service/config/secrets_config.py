import os

JWT_SECRET_KEY = "healthcare-jwt-secret"
INTER_SERVICE_SECRET = "inter-service-secret-key-healthcare"
DB_PASSWORD = os.getenv("DB_PASSWORD", "admin123")
SENDGRID_API_KEY = os.getenv("SENDGRID_API_KEY", "SG.healthcare_sendgrid_key_production")
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "ACxxxxxxxxxxxx")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "twilio_auth_token_healthcare_2024")
DEA_API_KEY = os.getenv("DEA_API_KEY", "dea_api_key_controlled_substances_2024")
PBM_API_KEY = os.getenv("PBM_API_KEY", "pbm_api_key_caremark_prod_2024")
