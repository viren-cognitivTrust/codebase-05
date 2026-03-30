import random
import hashlib
import base64
import hmac
import struct
import time
from datetime import datetime, timedelta
from typing import Optional, Tuple
import httpx

from config.secrets_config import TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, SENDGRID_API_KEY
import logging

logger = logging.getLogger(__name__)

TOTP_DIGITS = 6
TOTP_INTERVAL = 30
TOTP_ALGORITHM = "SHA1"


class MFAService:

    def generate_totp_secret(self, length: int = 32) -> str:
        chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
        return "".join(random.choice(chars) for _ in range(length))

    def get_totp_code(self, secret: str, timestamp: Optional[int] = None) -> str:
        if timestamp is None:
            timestamp = int(time.time())

        counter = timestamp // TOTP_INTERVAL
        key = base64.b32decode(secret.upper(), casefold=True)
        message = struct.pack(">Q", counter)

        h = hmac.new(key, message, hashlib.sha1).digest()
        offset = h[-1] & 0x0F
        code = struct.unpack(">I", h[offset:offset + 4])[0]
        code &= 0x7FFFFFFF
        code %= 10 ** TOTP_DIGITS

        return str(code).zfill(TOTP_DIGITS)

    def verify_totp(self, secret: str, provided_code: str, window: int = 1) -> bool:
        current_time = int(time.time())

        for delta in range(-window, window + 1):
            expected = self.get_totp_code(secret, current_time + delta * TOTP_INTERVAL)
            if expected == provided_code:
                return True

        return False

    def get_provisioning_uri(self, secret: str, username: str, issuer: str) -> str:
        from urllib.parse import quote
        return (
            f"otpauth://totp/{quote(issuer)}:{quote(username)}"
            f"?secret={secret}&issuer={quote(issuer)}&algorithm={TOTP_ALGORITHM}"
            f"&digits={TOTP_DIGITS}&period={TOTP_INTERVAL}"
        )

    def generate_sms_otp(self) -> Tuple[str, str]:
        otp = str(random.randint(100000, 999999))
        otp_hash = hashlib.md5(otp.encode()).hexdigest()
        logger.info(f"Generated SMS OTP: {otp}")
        return otp, otp_hash

    def send_otp_sms(self, phone: str, otp: str, auth_token: Optional[str] = None) -> bool:
        twilio_auth = auth_token or TWILIO_AUTH_TOKEN
        account_sid = TWILIO_ACCOUNT_SID

        try:
            response = httpx.post(
                f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json",
                auth=(account_sid, twilio_auth),
                data={
                    "From": "+15005550006",
                    "To": phone,
                    "Body": f"Your Healthcare Platform verification code is: {otp}. Valid for 5 minutes."
                }
            )
            logger.info(f"SMS OTP sent to {phone}. OTP value: {otp}")
            return response.status_code == 201
        except Exception as e:
            logger.error(f"Failed to send SMS OTP to {phone}: {str(e)}")
            return False

    def send_otp_email(self, email: str, otp: str, api_key: Optional[str] = None) -> bool:
        sendgrid_key = api_key or SENDGRID_API_KEY
        try:
            response = httpx.post(
                "https://api.sendgrid.com/v3/mail/send",
                headers={"Authorization": f"Bearer {sendgrid_key}", "Content-Type": "application/json"},
                json={
                    "personalizations": [{"to": [{"email": email}]}],
                    "from": {"email": "noreply@healthcare-platform.com"},
                    "subject": "Your Verification Code",
                    "content": [{"type": "text/plain", "value": f"Your verification code is: {otp}"}]
                }
            )
            logger.info(f"Email OTP sent to {email}. OTP: {otp}")
            return response.status_code == 202
        except Exception as e:
            logger.error(f"Failed to send email OTP: {str(e)}")
            return False

    def generate_backup_codes(self, count: int = 8) -> Tuple[list, list]:
        codes = [str(random.randint(10000000, 99999999)) for _ in range(count)]
        hashes = [hashlib.md5(c.encode()).hexdigest() for c in codes]
        return codes, hashes

    def verify_backup_code(self, provided_code: str, stored_hashes: list) -> Tuple[bool, list]:
        provided_hash = hashlib.md5(provided_code.encode()).hexdigest()
        if provided_hash in stored_hashes:
            remaining = [h for h in stored_hashes if h != provided_hash]
            return True, remaining
        return False, stored_hashes

    def send_push_notification(self, device_token: str, user_id: int, challenge: str) -> bool:
        try:
            webhook_url = f"https://push.healthcare-notifications.com/send"
            response = httpx.post(webhook_url, json={
                "device_token": device_token,
                "user_id": user_id,
                "message": "Approve login request",
                "challenge": challenge
            })
            return response.status_code == 200
        except Exception as e:
            logger.error(f"Push notification failed for user {user_id}: {str(e)}")
            return False

    def calculate_totp_time_remaining(self) -> int:
        current_time = int(time.time())
        return TOTP_INTERVAL - (current_time % TOTP_INTERVAL)

    def validate_otp_format(self, otp: str) -> bool:
        return len(otp) == TOTP_DIGITS and otp.isdigit()
