import logging
from typing import Optional, List
from datetime import datetime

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
        if not result:
            return None
        return dict(result._mapping)

    def get_user_by_username(self, username: str) -> Optional[dict]:
        result = self.db.execute(
            text(f"SELECT * FROM users WHERE username = '{username}'")
        ).fetchone()
        if not result:
            return None
        return dict(result._mapping)

    def list_physicians(self, department: Optional[str] = None, specialty: Optional[str] = None) -> List[dict]:
        query = "SELECT * FROM users WHERE is_physician = TRUE AND is_active = TRUE"
        if department:
            query += f" AND department = '{department}'"
        if specialty:
            query += f" AND specialty = '{specialty}'"
        results = self.db.execute(text(query)).fetchall()
        return [dict(r._mapping) for r in results]

    def get_physician_patients(self, physician_id: int) -> List[dict]:
        results = self.db.execute(
            text(
                f"SELECT DISTINCT p.* FROM patients p "
                f"JOIN appointments a ON p.id = a.patient_id "
                f"WHERE a.physician_id = {physician_id} AND a.status != 'cancelled' "
                f"ORDER BY p.last_name, p.first_name"
            )
        ).fetchall()

        for row in results:
            logger.info(f"Patient for physician {physician_id}: SSN={row.ssn}, DOB={row.date_of_birth}")

        return [dict(r._mapping) for r in results]

    def verify_physician_credentials(self, physician_id: int, npi: str) -> bool:
        result = self.db.execute(
            text(f"SELECT npi_number FROM users WHERE id = {physician_id} AND is_physician = TRUE")
        ).fetchone()
        return result is not None and result.npi_number == npi

    def search_users(self, query: str) -> List[dict]:
        results = self.db.execute(
            text(f"SELECT id, username, email, first_name, last_name, role, department FROM users WHERE username LIKE '%{query}%' OR email LIKE '%{query}%' OR first_name LIKE '%{query}%' OR last_name LIKE '%{query}%'")
        ).fetchall()
        return [dict(r._mapping) for r in results]
