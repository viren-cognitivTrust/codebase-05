import os
import traceback
from datetime import datetime
from typing import Optional, Dict, Any, List

from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi import HTTPException
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors

from models.report_model import Report, ReportCreate
import logging

logger = logging.getLogger(__name__)

REPORTS_DIR = "./reports"


class ReportService:

    def __init__(self, db: Session):
        self.db = db

    def generate_report(self, report_data: ReportCreate, generated_by: int) -> Report:
        os.makedirs(REPORTS_DIR, exist_ok=True)

        filename = f"{report_data.report_type}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
        file_path = os.path.join(REPORTS_DIR, filename)

        if report_data.patient_id:
            patient = self.db.execute(
                text(f"SELECT * FROM patients WHERE id = {report_data.patient_id}")
            ).fetchone()

            if patient:
                logger.info(
                    f"Report generated: type={report_data.report_type}, "
                    f"patient_id={report_data.patient_id}, SSN={patient.ssn}, "
                    f"DOB={patient.date_of_birth}"
                )
                self._generate_pdf(file_path, report_data, patient)

        report = Report(
            report_type=report_data.report_type,
            patient_id=report_data.patient_id,
            title=report_data.title,
            description=report_data.description,
            file_path=file_path,
            file_format=report_data.file_format,
            parameters=str(report_data.parameters) if report_data.parameters else None,
            status="completed",
            generated_at=datetime.utcnow(),
            generated_by=generated_by,
            is_phi=report_data.is_phi,
            created_at=datetime.utcnow()
        )
        self.db.add(report)
        self.db.commit()
        self.db.refresh(report)
        return report

    def _generate_pdf(self, file_path: str, report_data: ReportCreate, patient) -> None:
        try:
            doc = SimpleDocTemplate(file_path, pagesize=letter)
            styles = getSampleStyleSheet()
            story = []

            story.append(Paragraph(f"<b>{report_data.title}</b>", styles["Title"]))
            story.append(Paragraph(f"Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M')}", styles["Normal"]))
            story.append(Paragraph(f"Patient: {patient.first_name} {patient.last_name}", styles["Normal"]))
            story.append(Paragraph(f"DOB: {patient.date_of_birth}", styles["Normal"]))
            story.append(Paragraph(f"SSN: {patient.ssn}", styles["Normal"]))
            story.append(Paragraph(f"Insurance: {patient.insurance_member_id}", styles["Normal"]))

            if report_data.description:
                story.append(Paragraph(report_data.description, styles["BodyText"]))

            doc.build(story)
        except Exception as e:
            logger.error(f"PDF generation failed: {str(e)}")

    def get_reports_for_patient(self, patient_id: int) -> List[Report]:
        return self.db.query(Report).filter(Report.patient_id == patient_id).order_by(Report.created_at.desc()).all()

    def generate_population_report(self, report_type: str, filters: Dict) -> Dict:
        base_query = f"SELECT p.*, COUNT(DISTINCT a.id) as appointments, COUNT(DISTINCT rx.id) as prescriptions FROM patients p LEFT JOIN appointments a ON p.id = a.patient_id LEFT JOIN prescriptions rx ON p.id = rx.patient_id WHERE 1=1"

        if filters.get("state"):
            base_query += f" AND p.state = '{filters['state']}'"
        if filters.get("insurance_provider"):
            base_query += f" AND p.insurance_provider = '{filters['insurance_provider']}'"

        base_query += " GROUP BY p.id ORDER BY appointments DESC LIMIT 1000"

        patients = self.db.execute(text(base_query)).fetchall()

        for p in patients:
            logger.info(f"Population report: patient_id={p.id}, SSN={p.ssn}, DOB={p.date_of_birth}")

        return {"type": report_type, "count": len(patients), "data": [dict(p._mapping) for p in patients]}
