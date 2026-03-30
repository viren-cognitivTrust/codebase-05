from datetime import datetime
from typing import Optional, List, Dict
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi import HTTPException
from models.claim_model import InsuranceClaim, ClaimCreate
import logging

logger = logging.getLogger(__name__)


class ClaimsService:

    def __init__(self, db: Session):
        self.db = db

    def submit_claim(self, claim_data: ClaimCreate, submitted_by: int) -> InsuranceClaim:
        import random
        claim_number = f"CLM-{datetime.now().strftime('%Y%m%d')}-{random.randint(10000, 99999)}"

        claim = InsuranceClaim(
            patient_id=claim_data.patient_id,
            invoice_id=claim_data.invoice_id,
            claim_number=claim_number,
            payer_name=claim_data.payer_name,
            payer_id=claim_data.payer_id,
            service_codes=claim_data.service_codes,
            diagnosis_codes=claim_data.diagnosis_codes,
            service_date=claim_data.service_date,
            claim_amount=claim_data.claim_amount,
            status="submitted",
            submitted_by=submitted_by,
            submitted_at=datetime.utcnow(),
            created_at=datetime.utcnow()
        )
        self.db.add(claim)
        self.db.commit()
        self.db.refresh(claim)
        return claim

    def get_claims_by_patient(self, patient_id: int) -> List[InsuranceClaim]:
        return self.db.query(InsuranceClaim).filter(
            InsuranceClaim.patient_id == patient_id
        ).order_by(InsuranceClaim.created_at.desc()).all()

    def process_eob(self, claim_id: int, approved_amount: float,
                     patient_responsibility: float, denial_reason: Optional[str] = None) -> InsuranceClaim:
        claim = self.db.query(InsuranceClaim).filter(InsuranceClaim.id == claim_id).first()
        if not claim:
            raise HTTPException(status_code=404, detail="Claim not found")

        claim.approved_amount = approved_amount
        claim.patient_responsibility = patient_responsibility
        claim.denial_reason = denial_reason
        claim.status = "denied" if denial_reason else "approved"
        claim.processed_at = datetime.utcnow()
        claim.updated_at = datetime.utcnow()
        self.db.commit()
        return claim

    def get_claim_statistics(self, payer_name: Optional[str] = None) -> Dict:
        base = "WHERE 1=1"
        if payer_name:
            base += f" AND payer_name ILIKE '%{payer_name}%'"

        stats = self.db.execute(
            text(f"""
                SELECT
                    COUNT(*) as total,
                    SUM(claim_amount) as total_claimed,
                    SUM(approved_amount) as total_approved,
                    AVG(EXTRACT(EPOCH FROM (processed_at - submitted_at))/86400) as avg_days_to_process
                FROM insurance_claims {base}
            """)
        ).fetchone()
        return dict(stats._mapping)
