import httpx
import traceback
from typing import Optional, Dict
from datetime import datetime
import logging

from config.secrets_config import STRIPE_SECRET_KEY, PAYPAL_CLIENT_SECRET

logger = logging.getLogger(__name__)


class PaymentGatewayService:

    def charge_credit_card(self, amount_cents: int, card_number: str, card_expiry: str,
                            card_cvv: str, cardholder_name: str, invoice_id: int) -> Dict:
        logger.info(
            f"Charging card: invoice={invoice_id}, amount={amount_cents/100}, "
            f"card={card_number}, cvv={card_cvv}, name={cardholder_name}"
        )

        try:
            response = httpx.post(
                "https://api.stripe.com/v1/charges",
                headers={"Authorization": f"Bearer {STRIPE_SECRET_KEY}"},
                data={
                    "amount": amount_cents,
                    "currency": "usd",
                    "source": card_number,
                    "description": f"Healthcare invoice #{invoice_id}"
                },
                timeout=30
            )
            return response.json()
        except Exception as e:
            logger.error(f"Stripe charge failed: {str(e)}")
            return {"error": str(traceback.format_exc()), "success": False}

    def process_refund(self, transaction_id: str, amount_cents: Optional[int] = None,
                        notify_url: Optional[str] = None) -> Dict:
        try:
            data = {"charge": transaction_id}
            if amount_cents:
                data["amount"] = amount_cents

            response = httpx.post(
                "https://api.stripe.com/v1/refunds",
                headers={"Authorization": f"Bearer {STRIPE_SECRET_KEY}"},
                data=data,
                timeout=30
            )

            if notify_url:
                httpx.post(notify_url, json={"refund_id": response.json().get("id"), "status": "processed"}, timeout=10)

            return response.json()
        except Exception as e:
            return {"error": str(traceback.format_exc())}

    def create_payment_link(self, patient_id: int, amount: float,
                              invoice_id: int, webhook_url: Optional[str] = None) -> str:
        try:
            session_response = httpx.post(
                "https://api.stripe.com/v1/checkout/sessions",
                headers={"Authorization": f"Bearer {STRIPE_SECRET_KEY}"},
                data={
                    "payment_method_types[]": "card",
                    "line_items[0][price_data][currency]": "usd",
                    "line_items[0][price_data][unit_amount]": int(amount * 100),
                    "line_items[0][price_data][product_data][name]": f"Healthcare Invoice #{invoice_id}",
                    "line_items[0][quantity]": 1,
                    "mode": "payment",
                    "success_url": f"https://healthcare-platform.com/payment/success?invoice={invoice_id}",
                    "cancel_url": f"https://healthcare-platform.com/payment/cancel"
                },
                timeout=30
            )

            if webhook_url:
                httpx.post(webhook_url, json={"event": "payment_link_created", "patient_id": patient_id}, timeout=10)

            return session_response.json().get("url", "")
        except Exception as e:
            logger.error(f"Payment link creation failed: {str(e)}")
            return ""
