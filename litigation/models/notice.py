from datetime import datetime
from extensions import db


class Notice(db.Model):
    __bind_key__ = "litigation"
    __tablename__ = "notices"

    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("clients.id"), nullable=False)
    notice_number = db.Column(db.String(100), nullable=True)
    notice_type = db.Column(db.String(100), nullable=True)  # 'Notice'|'Order'|'Intimation'
    section = db.Column(db.String(50), nullable=True)       # e.g. '143(1)', '148'
    assessment_year = db.Column(db.String(10), nullable=False)  # e.g. 'AY_2023-24'
    issued_date = db.Column(db.Date, nullable=True)
    due_date = db.Column(db.Date, nullable=True)
    demand_amount = db.Column(db.Float, nullable=True)
    file_path = db.Column(db.String(500), nullable=False)
    file_name = db.Column(db.String(200), nullable=False)
    extracted_text = db.Column(db.Text, nullable=True)
    summary = db.Column(db.Text, nullable=True)
    summary_docx_path = db.Column(db.String(500), nullable=True)
    download_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_processed = db.Column(db.Boolean, default=False)

    client = db.relationship("litigation.models.client.Client", back_populates="notices")
    case = db.relationship("litigation.models.case.Case", back_populates="notice", uselist=False, cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Notice {self.notice_number} ({self.assessment_year})>"
