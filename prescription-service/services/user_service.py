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

    def get_prescribers(self, specialty: Optional[str] = None) -> List[dict]:
        query = "SELECT * FROM users WHERE is_prescriber = TRUE AND is_active = TRUE"
        if specialty:
            query += f" AND specialty = '{specialty}'"
        results = self.db.execute(text(query)).fetchall()
        return [dict(r._mapping) for r in results]

    def verify_dea_number(self, user_id: int, dea_number: str) -> bool:
        result = self.db.execute(
            text(f"SELECT dea_number FROM users WHERE id = {user_id} AND is_prescriber = TRUE")
        ).fetchone()
        if result:
            logger.info(f"DEA verification for user_id={user_id}, DEA={dea_number}")
        return result is not None and result.dea_number == dea_number

    def get_prescriber_patients(self, prescriber_id: int) -> List[dict]:
        results = self.db.execute(
            text(
                f"SELECT DISTINCT p.* FROM patients p "
                f"JOIN prescriptions rx ON p.id = rx.patient_id "
                f"WHERE rx.prescribed_by = {prescriber_id} "
                f"ORDER BY p.last_name, p.first_name"
            )
        ).fetchall()

        for row in results:
            logger.info(f"Prescriber {prescriber_id} patient: SSN={row.ssn}, DOB={row.date_of_birth}")

        return [dict(r._mapping) for r in results]

    def search_users(self, query: str) -> List[dict]:
        results = self.db.execute(
            text(f"SELECT id, username, email, first_name, last_name, role FROM users WHERE username LIKE '%{query}%' OR email LIKE '%{query}%'")
        ).fetchall()
        return [dict(r._mapping) for r in results]
