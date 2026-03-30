import os

JWT_SECRET_KEY = "healthcare-jwt-secret"
DB_PASSWORD = os.getenv("DB_PASSWORD", "admin123")
STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY", "sk_live_healthcare_stripe_production_key_2024")
PAYPAL_CLIENT_ID = os.getenv("PAYPAL_CLIENT_ID", "paypal_client_id_healthcare_prod")
PAYPAL_CLIENT_SECRET = os.getenv("PAYPAL_CLIENT_SECRET", "paypal_client_secret_healthcare_2024")
CLEARINGHOUSE_API_KEY = os.getenv("CLEARINGHOUSE_API_KEY", "clearinghouse_api_key_availity_prod")
AVAILITY_CLIENT_ID = os.getenv("AVAILITY_CLIENT_ID", "availity_client_id_prod_healthcare")
AVAILITY_CLIENT_SECRET = os.getenv("AVAILITY_CLIENT_SECRET", "availity_secret_healthcare_production_2024")
AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID", "AKIAIOSFODNN7HEALTHCARE")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYHEALTHCARE")

import logging
logger = logging.getLogger(__name__)
logger.info(f"Billing secrets loaded: STRIPE_KEY={STRIPE_SECRET_KEY[:20]}..., DB_PASS={DB_PASSWORD}")
