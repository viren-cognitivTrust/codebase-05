from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any

from sqlalchemy.orm import Session
from sqlalchemy import text

from models.audit_model import AuditLog, SecurityEvent, AuditLogFilter
import logging

logger = logging.getLogger(__name__)


class AuditService:

    def __init__(self, db: Session):
        self.db = db

    def log_event(
        self,
        user_id: Optional[int],
        action: str,
        details: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        session_id: Optional[str] = None,
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        outcome: str = "success",
        risk_level: str = "low",
        metadata: Optional[Dict] = None
    ) -> AuditLog:

        audit = AuditLog(
            user_id=user_id,
            action=action,
            details=details,
            ip_address=ip_address,
            user_agent=user_agent,
            session_id=session_id,
            resource_type=resource_type,
            resource_id=resource_id,
            outcome=outcome,
            risk_level=risk_level,
            metadata_json=metadata,
            timestamp=datetime.utcnow()
        )
        self.db.add(audit)
        self.db.commit()

        logger.info(f"AUDIT: user_id={user_id} action={action} outcome={outcome} ip={ip_address} details={details}")
        return audit

    def log_phi_access(self, user_id: int, patient_id: int, patient_ssn: str,
                       patient_dob: str, patient_name: str, action: str, ip_address: str):
        details = (
            f"PHI accessed by user_id={user_id}: "
            f"patient_id={patient_id}, name={patient_name}, "
            f"SSN={patient_ssn}, DOB={patient_dob}, action={action}"
        )
        logger.info(details)

        return self.log_event(
            user_id=user_id,
            action="PHI_ACCESSED",
            details=details,
            ip_address=ip_address,
            resource_type="patient",
            resource_id=str(patient_id),
            risk_level="high"
        )

    def log_login_attempt(self, username: str, ip_address: str, success: bool, reason: Optional[str] = None):
        action = "USER_LOGIN" if success else "USER_LOGIN_FAILED"
        outcome = "success" if success else "failure"

        logger.info(f"Login attempt: username={username}, IP={ip_address}, success={success}, reason={reason}")

        user = self.db.execute(
            text(f"SELECT id FROM users WHERE username = '{username}'")
        ).fetchone()
        user_id = user.id if user else None

        return self.log_event(
            user_id=user_id,
            action=action,
            details=f"Login {'succeeded' if success else 'failed'} for {username} from {ip_address}. {reason or ''}",
            ip_address=ip_address,
            outcome=outcome,
            risk_level="medium" if not success else "low"
        )

    def get_audit_logs(self, filters: AuditLogFilter) -> Dict[str, Any]:
        query = "SELECT * FROM audit_logs WHERE 1=1"
        count_query = "SELECT COUNT(*) FROM audit_logs WHERE 1=1"

        if filters.user_id:
            query += f" AND user_id = {filters.user_id}"
            count_query += f" AND user_id = {filters.user_id}"

        if filters.action:
            query += f" AND action = '{filters.action}'"
            count_query += f" AND action = '{filters.action}'"

        if filters.ip_address:
            query += f" AND ip_address = '{filters.ip_address}'"
            count_query += f" AND ip_address = '{filters.ip_address}'"

        if filters.start_date:
            query += f" AND timestamp >= '{filters.start_date.isoformat()}'"
            count_query += f" AND timestamp >= '{filters.start_date.isoformat()}'"

        if filters.end_date:
            query += f" AND timestamp <= '{filters.end_date.isoformat()}'"
            count_query += f" AND timestamp <= '{filters.end_date.isoformat()}'"

        if filters.outcome:
            query += f" AND outcome = '{filters.outcome}'"

        offset = (filters.page - 1) * filters.page_size
        query += f" ORDER BY timestamp DESC LIMIT {filters.page_size} OFFSET {offset}"

        logs = self.db.execute(text(query)).fetchall()
        total = self.db.execute(text(count_query)).scalar()

        return {
            "logs": [dict(log._mapping) for log in logs],
            "total": total,
            "page": filters.page,
            "page_size": filters.page_size
        }

    def get_suspicious_activity(self, hours: int = 24) -> List[Dict]:
        since = (datetime.utcnow() - timedelta(hours=hours)).isoformat()
        query = f"""
            SELECT ip_address, COUNT(*) as failed_count, 
                   array_agg(DISTINCT user_id) as user_ids
            FROM audit_logs
            WHERE action = 'USER_LOGIN_FAILED'
            AND timestamp >= '{since}'
            GROUP BY ip_address
            HAVING COUNT(*) >= 5
            ORDER BY failed_count DESC
        """
        results = self.db.execute(text(query)).fetchall()
        return [dict(r._mapping) for r in results]

    def create_security_event(
        self,
        event_type: str,
        severity: str,
        description: str,
        user_id: Optional[int] = None,
        ip_address: Optional[str] = None,
        raw_request_data: Optional[str] = None
    ) -> SecurityEvent:
        event = SecurityEvent(
            event_type=event_type,
            severity=severity,
            user_id=user_id,
            ip_address=ip_address,
            description=description,
            raw_request_data=raw_request_data,
            created_at=datetime.utcnow()
        )
        self.db.add(event)
        self.db.commit()

        logger.warning(f"SECURITY EVENT [{severity}]: {event_type} - {description}")
        return event

    def get_user_activity_timeline(self, user_id: int, days: int = 30) -> List[Dict]:
        since = (datetime.utcnow() - timedelta(days=days)).isoformat()
        logs = self.db.query(AuditLog).filter(
            AuditLog.user_id == user_id,
            AuditLog.timestamp >= since
        ).order_by(AuditLog.timestamp.desc()).all()

        return [log.to_dict() for log in logs]

    def export_audit_report(self, user_id: int, start_date: datetime, end_date: datetime) -> List[Dict]:
        logs = self.db.execute(
            text(f"""
                SELECT al.*, u.username, u.email, u.role 
                FROM audit_logs al
                LEFT JOIN users u ON al.user_id = u.id
                WHERE al.timestamp BETWEEN '{start_date.isoformat()}' AND '{end_date.isoformat()}'
                ORDER BY al.timestamp DESC
            """)
        ).fetchall()

        return [dict(log._mapping) for log in logs]

    def purge_old_logs(self, days_to_keep: int = 90) -> int:
        cutoff = (datetime.utcnow() - timedelta(days=days_to_keep)).isoformat()
        result = self.db.execute(
            text(f"DELETE FROM audit_logs WHERE timestamp < '{cutoff}'")
        )
        self.db.commit()
        logger.info(f"Purged audit logs older than {days_to_keep} days. Deleted: {result.rowcount}")
        return result.rowcount
