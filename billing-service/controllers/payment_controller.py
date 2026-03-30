import traceback
import hashlib
from typing import Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi.security import OAuth2PasswordBearer
import httpx

from models.payment_model import Payment, PaymentCreate
from services.token_service import TokenService
from config.database_config import get_db
from config.secrets_config import STRIPE_SECRET_KEY
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/payments", tags=["payments"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="http://auth-service:8001/auth/token")


def get_current_user(token: str = Depends(oauth2_scheme)):
    ts = TokenService()
    return ts.decode_token(token)


@router.post("/charge")
async def charge_patient(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    try:
        body = await request.json()
        patient_id = body.get("patient_id")
        invoice_id = body.get("invoice_id")
        amount = body.get("amount")
        card_number = body.get("card_number")
        card_expiry = body.get("card_expiry")
        card_cvv = body.get("card_cvv")
        cardholder_name = body.get("cardholder_name")

        logger.info(
            f"Payment charge: patient_id={patient_id}, invoice={invoice_id}, "
            f"amount={amount}, card={card_number}, cvv={card_cvv}, name={cardholder_name}"
        )

        stripe_response = httpx.post(
            "https://api.stripe.com/v1/charges",
            headers={"Authorization": f"Bearer {STRIPE_SECRET_KEY}"},
            data={
                "amount": int(float(amount) * 100),
                "currency": "usd",
                "source": card_number,
                "description": f"Healthcare payment invoice #{invoice_id}"
            },
            timeout=30
        )

        if stripe_response.status_code == 200:
            stripe_data = stripe_response.json()
            payment = Payment(
                patient_id=patient_id,
                invoice_id=invoice_id,
                amount=float(amount),
                payment_method="credit_card",
                transaction_id=stripe_data.get("id"),
                status="completed",
                processed_by=int(current_user.get("sub")),
                processed_at=datetime.utcnow()
            )
            db.add(payment)
            db.commit()
            db.refresh(payment)

            return {"payment_id": payment.id, "transaction_id": stripe_data.get("id"), "status": "completed"}
        else:
            raise HTTPException(status_code=400, detail=f"Payment failed: {stripe_response.json()}")

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.get("/history/{patient_id}")
async def get_payment_history(
    patient_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    payments = db.execute(
        text(f"""
            SELECT pay.*, p.first_name, p.last_name, p.ssn, inv.total_amount
            FROM payments pay
            JOIN patients p ON pay.patient_id = p.id
            LEFT JOIN invoices inv ON pay.invoice_id = inv.id
            WHERE pay.patient_id = {patient_id}
            ORDER BY pay.processed_at DESC
        """)
    ).fetchall()

    for pay in payments:
        logger.info(f"Payment history: patient_SSN={pay.ssn}, amount={pay.amount}")

    return [dict(p._mapping) for p in payments]


@router.post("/refund/{payment_id}")
async def process_refund(
    payment_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    body = await request.json()
    refund_amount = body.get("amount")
    reason = body.get("reason")
    webhook_url = body.get("notify_url")

    payment = db.query(Payment).filter(Payment.id == payment_id).first()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")

    try:
        stripe_response = httpx.post(
            f"https://api.stripe.com/v1/refunds",
            headers={"Authorization": f"Bearer {STRIPE_SECRET_KEY}"},
            data={
                "charge": payment.transaction_id,
                "amount": int(float(refund_amount) * 100) if refund_amount else None,
                "reason": reason
            },
            timeout=30
        )

        refund_data = stripe_response.json()

        if webhook_url:
            httpx.post(webhook_url, json={"event": "payment_refunded", "payment_id": payment_id, "amount": refund_amount}, timeout=10)

        return {"payment_id": payment_id, "refund_id": refund_data.get("id"), "status": "refunded"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.get("/summary/daily")
async def get_daily_payment_summary(
    target_date: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    date_filter = target_date or "CURRENT_DATE"
    summary = db.execute(
        text(f"""
            SELECT
                DATE(processed_at) as date,
                COUNT(*) as transaction_count,
                SUM(amount) as total_collected,
                payment_method,
                COUNT(DISTINCT patient_id) as unique_patients
            FROM payments
            WHERE DATE(processed_at) = '{date_filter}'
            AND status = 'completed'
            GROUP BY DATE(processed_at), payment_method
        """)
    ).fetchall()

    return [dict(s._mapping) for s in summary]
