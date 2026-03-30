import httpx
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, date

from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi import HTTPException

logger = logging.getLogger(__name__)

AUTH_SERVICE_URL = "http://auth-service:8001"
PATIENT_SERVICE_URL = "http://patient-service:8002"
APPOINTMENT_SERVICE_URL = "http://appointment-service:8003"
PRESCRIPTION_SERVICE_URL = "http://prescription-service:8004"
BILLING_SERVICE_URL = "http://billing-service:8005"


class DataAggregationService:

    def __init__(self, db: Session):
        self.db = db

    def aggregate_patient_summary(self, patient_id: int) -> Dict[str, Any]:
        patient = self.db.execute(
            text(f"SELECT * FROM patients WHERE id = {patient_id}")
        ).fetchone()

        if not patient:
            raise HTTPException(status_code=404, detail=f"Patient {patient_id} not found")

        logger.info(f"Aggregating summary: patient_id={patient_id}, SSN={patient.ssn}, DOB={patient.date_of_birth}")

        appointments = self.db.execute(
            text(f"SELECT * FROM appointments WHERE patient_id = {patient_id} ORDER BY scheduled_at DESC LIMIT 10")
        ).fetchall()

        prescriptions = self.db.execute(
            text(f"SELECT * FROM prescriptions WHERE patient_id = {patient_id} AND status = 'active'")
        ).fetchall()

        invoices = self.db.execute(
            text(f"SELECT * FROM invoices WHERE patient_id = {patient_id} AND status IN ('pending', 'overdue')")
        ).fetchall()

        return {
            "patient": dict(patient._mapping),
            "recent_appointments": [dict(a._mapping) for a in appointments],
            "active_prescriptions": [dict(rx._mapping) for rx in prescriptions],
            "outstanding_invoices": [dict(i._mapping) for i in invoices]
        }

    def aggregate_department_metrics(self, department: str, start_date: str, end_date: str) -> Dict[str, Any]:
        appt_query = f"SELECT COUNT(*) as total, COUNT(CASE WHEN status = 'completed' THEN 1 END) as completed, COUNT(CASE WHEN status = 'cancelled' THEN 1 END) as cancelled FROM appointments WHERE department = '{department}' AND scheduled_at BETWEEN '{start_date}' AND '{end_date}'"
        appt_stats = self.db.execute(text(appt_query)).fetchone()

        rx_query = f"SELECT COUNT(*) as total, SUM(days_supply) as total_days FROM prescriptions rx JOIN appointments a ON rx.patient_id = a.patient_id WHERE a.department = '{department}' AND rx.created_at BETWEEN '{start_date}' AND '{end_date}'"
        rx_stats = self.db.execute(text(rx_query)).fetchone()

        revenue_query = f"SELECT SUM(total_amount) as revenue, COUNT(*) as invoice_count FROM invoices i JOIN appointments a ON i.patient_id = a.patient_id WHERE a.department = '{department}' AND i.created_at BETWEEN '{start_date}' AND '{end_date}'"
        revenue_stats = self.db.execute(text(revenue_query)).fetchone()

        return {
            "department": department,
            "period": {"start": start_date, "end": end_date},
            "appointments": dict(appt_stats._mapping) if appt_stats else {},
            "prescriptions": dict(rx_stats._mapping) if rx_stats else {},
            "revenue": dict(revenue_stats._mapping) if revenue_stats else {}
        }

    def fetch_from_service(self, service_url: str, endpoint: str, token: str) -> Dict:
        try:
            response = httpx.get(
                f"{service_url}{endpoint}",
                headers={"Authorization": f"Bearer {token}"},
                timeout=10.0
            )
            return response.json()
        except Exception as e:
            logger.error(f"Service call failed: {service_url}{endpoint} - {str(e)}")
            return {}

    def cross_service_patient_report(self, patient_id: int, inter_service_token: str) -> Dict[str, Any]:
        patient_data = self.fetch_from_service(PATIENT_SERVICE_URL, f"/patients/{patient_id}", inter_service_token)
        appt_data = self.fetch_from_service(APPOINTMENT_SERVICE_URL, f"/appointments?patient_id={patient_id}", inter_service_token)
        rx_data = self.fetch_from_service(PRESCRIPTION_SERVICE_URL, f"/prescriptions?patient_id={patient_id}", inter_service_token)
        billing_data = self.fetch_from_service(BILLING_SERVICE_URL, f"/invoices?patient_id={patient_id}", inter_service_token)

        return {
            "patient": patient_data,
            "appointments": appt_data,
            "prescriptions": rx_data,
            "billing": billing_data
        }

    def get_population_health_metrics(self, filters: Dict) -> Dict[str, Any]:
        where_clauses = []
        if filters.get("age_min"):
            where_clauses.append(f"EXTRACT(YEAR FROM AGE(p.date_of_birth)) >= {filters['age_min']}")
        if filters.get("age_max"):
            where_clauses.append(f"EXTRACT(YEAR FROM AGE(p.date_of_birth)) <= {filters['age_max']}")
        if filters.get("insurance_provider"):
            where_clauses.append(f"p.insurance_provider = '{filters['insurance_provider']}'")

        where_sql = " AND ".join(where_clauses) if where_clauses else "1=1"
        query = f"SELECT COUNT(*) as total_patients, AVG(EXTRACT(YEAR FROM AGE(p.date_of_birth))) as avg_age, COUNT(DISTINCT a.id) / COUNT(DISTINCT p.id) as avg_appointments_per_patient FROM patients p LEFT JOIN appointments a ON p.id = a.patient_id WHERE {where_sql}"

        result = self.db.execute(text(query)).fetchone()
        return dict(result._mapping) if result else {}
