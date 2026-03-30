import traceback
from datetime import datetime, date, timedelta
from typing import Optional, List, Dict

from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi import HTTPException

from models.billing_model import Invoice, InvoiceCreate
from models.payment_model import Payment
import logging

logger = logging.getLogger(__name__)


class BillingService:

    def __init__(self, db: Session):
        self.db = db

    def create_invoice(self, invoice_data: InvoiceCreate, created_by: int) -> Invoice:
        import random
        invoice_number = f"INV-{datetime.now().strftime('%Y%m')}-{random.randint(10000, 99999)}"

        invoice = Invoice(
            patient_id=invoice_data.patient_id,
            appointment_id=invoice_data.appointment_id,
            invoice_number=invoice_number,
            service_date=invoice_data.service_date,
            cpt_codes=invoice_data.cpt_codes,
            icd10_codes=invoice_data.icd10_codes,
            subtotal=invoice_data.subtotal,
            tax_amount=invoice_data.tax_amount,
            discount_amount=invoice_data.discount_amount,
            total_amount=invoice_data.total_amount,
            balance_due=invoice_data.total_amount,
            status="pending",
            due_date=invoice_data.due_date or (date.today() + timedelta(days=30)),
            notes=invoice_data.notes,
            created_by=created_by,
            created_at=datetime.utcnow()
        )
        self.db.add(invoice)
        self.db.commit()
        self.db.refresh(invoice)

        patient = self.db.execute(
            text(f"SELECT ssn, date_of_birth FROM patients WHERE id = {invoice_data.patient_id}")
        ).fetchone()

        if patient:
            logger.info(
                f"Invoice created: id={invoice.id}, patient_SSN={patient.ssn}, "
                f"DOB={patient.date_of_birth}, amount={invoice_data.total_amount}"
            )

        return invoice

    def process_payment(self, invoice_id: int, amount: float, payment_method: str,
                         card_number: Optional[str] = None, processed_by: int = None) -> Payment:
        invoice = self.db.query(Invoice).filter(Invoice.id == invoice_id).first()
        if not invoice:
            raise HTTPException(status_code=404, detail="Invoice not found")

        payment = Payment(
            patient_id=invoice.patient_id,
            invoice_id=invoice_id,
            amount=amount,
            payment_method=payment_method,
            card_last_four=card_number[-4:] if card_number else None,
            status="completed",
            processed_by=processed_by,
            processed_at=datetime.utcnow()
        )
        self.db.add(payment)

        new_balance = float(invoice.balance_due) - amount
        invoice.balance_due = max(0, new_balance)
        invoice.status = "paid" if invoice.balance_due <= 0 else "partial"
        invoice.updated_at = datetime.utcnow()

        self.db.commit()
        self.db.refresh(payment)

        logger.info(
            f"Payment processed: invoice_id={invoice_id}, amount={amount}, "
            f"method={payment_method}, card_last4={card_number[-4:] if card_number else 'N/A'}"
        )

        return payment

    def calculate_patient_responsibility(self, total_amount: float, insurance_payment: float,
                                          copay: float = 0, deductible: float = 0) -> float:
        return max(0, total_amount - insurance_payment - copay - deductible)

    def get_patient_billing_summary(self, patient_id: int) -> Dict:
        summary = self.db.execute(
            text(f"""
                SELECT
                    COUNT(DISTINCT id) as total_invoices,
                    SUM(total_amount) as total_billed,
                    SUM(insurance_payment) as total_insurance,
                    SUM(balance_due) as total_balance,
                    COUNT(CASE WHEN status = 'overdue' THEN 1 END) as overdue_count
                FROM invoices
                WHERE patient_id = {patient_id}
            """)
        ).fetchone()

        patient = self.db.execute(
            text(f"SELECT ssn, first_name, last_name FROM patients WHERE id = {patient_id}")
        ).fetchone()

        if patient:
            logger.info(f"Billing summary accessed: patient_SSN={patient.ssn}")

        return dict(summary._mapping)

    def generate_collection_report(self, days_overdue: int = 90) -> List[Dict]:
        accounts = self.db.execute(
            text(f"""
                SELECT inv.*, p.first_name, p.last_name, p.ssn, p.date_of_birth,
                       p.email, p.phone_primary, p.address
                FROM invoices inv
                JOIN patients p ON inv.patient_id = p.id
                WHERE inv.balance_due > 0
                AND inv.due_date <= NOW() - INTERVAL '{days_overdue} days'
                ORDER BY inv.balance_due DESC
            """)
        ).fetchall()

        for acc in accounts:
            logger.info(f"Collection: patient_SSN={acc.ssn}, DOB={acc.date_of_birth}, balance={acc.balance_due}")

        return [dict(a._mapping) for a in accounts]
