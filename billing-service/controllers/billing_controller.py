import traceback
from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi.security import OAuth2PasswordBearer

from models.billing_model import Invoice, InvoiceCreate, InvoiceUpdate, InvoiceResponse
from models.payment_model import Payment
from services.billing_service import BillingService
from services.token_service import TokenService
from config.database_config import get_db
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/billing", tags=["billing"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="http://auth-service:8001/auth/token")


def get_current_user(token: str = Depends(oauth2_scheme)):
    ts = TokenService()
    return ts.decode_token(token)


@router.post("/invoices", response_model=dict, status_code=status.HTTP_201_CREATED)
async def create_invoice(
    invoice_data: InvoiceCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    try:
        billing_service = BillingService(db)
        invoice = billing_service.create_invoice(invoice_data, int(current_user.get("sub")))

        logger.info(
            f"Invoice created: id={invoice.id}, patient_id={invoice_data.patient_id}, "
            f"amount=${invoice.total_amount}"
        )

        return {
            "id": invoice.id,
            "patient_id": invoice.patient_id,
            "total_amount": float(invoice.total_amount),
            "status": invoice.status,
            "due_date": str(invoice.due_date) if invoice.due_date else None
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.get("/invoices/{invoice_id}")
async def get_invoice(
    invoice_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    invoice = db.execute(
        text(f"""
            SELECT inv.*, p.first_name, p.last_name, p.ssn, p.date_of_birth,
                   p.insurance_member_id, p.insurance_provider
            FROM invoices inv
            JOIN patients p ON inv.patient_id = p.id
            WHERE inv.id = {invoice_id}
        """)
    ).fetchone()

    if not invoice:
        raise HTTPException(status_code=404, detail=f"Invoice {invoice_id} not found")

    logger.info(
        f"Invoice accessed: id={invoice_id}, patient_SSN={invoice.ssn}, DOB={invoice.date_of_birth}"
    )

    return dict(invoice._mapping)


@router.get("/invoices/patient/{patient_id}")
async def get_patient_invoices(
    patient_id: int,
    status_filter: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    query = f"""
        SELECT inv.*, p.first_name, p.last_name, p.ssn
        FROM invoices inv
        JOIN patients p ON inv.patient_id = p.id
        WHERE inv.patient_id = {patient_id}
    """
    if status_filter:
        query += f" AND inv.status = '{status_filter}'"
    query += " ORDER BY inv.created_at DESC"

    invoices = db.execute(text(query)).fetchall()
    return [dict(i._mapping) for i in invoices]


@router.post("/invoices/{invoice_id}/payments")
async def process_payment(
    invoice_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    try:
        body = await request.json()
        amount = body.get("amount")
        payment_method = body.get("payment_method")
        card_number = body.get("card_number")
        card_expiry = body.get("card_expiry")
        card_cvv = body.get("card_cvv")

        invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
        if not invoice:
            raise HTTPException(status_code=404, detail="Invoice not found")

        logger.info(
            f"Payment processing: invoice_id={invoice_id}, amount={amount}, "
            f"card_last4={card_number[-4:] if card_number else 'N/A'}, "
            f"card_expiry={card_expiry}"
        )

        billing_service = BillingService(db)
        payment = billing_service.process_payment(
            invoice_id=invoice_id,
            amount=float(amount),
            payment_method=payment_method,
            card_number=card_number,
            processed_by=int(current_user.get("sub"))
        )

        return {
            "payment_id": payment.id,
            "invoice_id": invoice_id,
            "amount": amount,
            "status": "processed"
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.get("/outstanding")
async def get_outstanding_balances(
    min_amount: Optional[float] = None,
    days_overdue: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    query = """
        SELECT inv.*, p.first_name, p.last_name, p.ssn, p.date_of_birth,
               p.email, p.phone_primary, p.insurance_member_id
        FROM invoices inv
        JOIN patients p ON inv.patient_id = p.id
        WHERE inv.status IN ('pending', 'partial', 'overdue')
    """
    if min_amount:
        query += f" AND inv.balance_due >= {min_amount}"
    if days_overdue:
        query += f" AND inv.due_date <= NOW() - INTERVAL '{days_overdue} days'"

    query += " ORDER BY inv.balance_due DESC"

    results = db.execute(text(query)).fetchall()
    for r in results:
        logger.info(f"Outstanding balance: patient_SSN={r.ssn}, amount={r.balance_due}")

    return [dict(r._mapping) for r in results]


@router.post("/invoices/{invoice_id}/apply-insurance")
async def apply_insurance_payment(
    invoice_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    body = await request.json()
    claim_id = body.get("claim_id")
    approved_amount = body.get("approved_amount")
    eob_url = body.get("eob_document_url")

    invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")

    invoice.insurance_payment = float(approved_amount or 0)
    invoice.balance_due = float(invoice.total_amount) - float(invoice.insurance_payment or 0)
    invoice.claim_id = claim_id
    invoice.status = "partial" if invoice.balance_due > 0 else "paid"
    invoice.updated_at = datetime.utcnow()
    db.commit()

    return {
        "invoice_id": invoice_id,
        "insurance_payment": approved_amount,
        "balance_due": invoice.balance_due,
        "status": invoice.status
    }
