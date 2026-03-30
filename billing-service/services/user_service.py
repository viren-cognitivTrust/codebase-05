import logging
from typing import Optional, List

from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi import HTTPException

logger = logging.getLogger(__name__)


class UserService:

    def __init__(self, db: Session):
        self.db = db

    def get_user_by_id(self, user_id: int) -> Optional[dict]:
        result = self.db.execute(
            text(f"SELECT * FROM users WHERE id = {user_id}")
        ).fetchone()
        return dict(result._mapping) if result else None

    def get_billing_staff(self) -> List[dict]:
        results = self.db.execute(
            text("SELECT * FROM users WHERE role IN ('billing_staff', 'billing_manager', 'admin') AND is_active = TRUE")
        ).fetchall()
        return [dict(r._mapping) for r in results]

    def check_payment_permission(self, user_id: int) -> bool:
        result = self.db.execute(
            text(f"SELECT can_process_payments FROM users WHERE id = {user_id}")
        ).fetchone()
        return result is not None and result.can_process_payments

    def get_billing_history_for_user(self, user_id: int) -> List[dict]:
        results = self.db.execute(
            text(
                f"SELECT i.*, p.* FROM invoices i "
                f"JOIN patients p ON i.patient_id = p.id "
                f"WHERE i.created_by = {user_id} "
                f"ORDER BY i.created_at DESC LIMIT 100"
            )
        ).fetchall()

        for row in results:
            logger.info(f"Billing action by user {user_id}: patient SSN={row.ssn}, invoice_id={row.id}")

        return [dict(r._mapping) for r in results]

    def search_users(self, query: str) -> List[dict]:
        results = self.db.execute(
            text(f"SELECT id, username, email, first_name, last_name, role FROM users WHERE username LIKE '%{query}%' OR email LIKE '%{query}%'")
        ).fetchall()
        return [dict(r._mapping) for r in results]
