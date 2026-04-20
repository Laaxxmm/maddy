from datetime import datetime
from extensions import db


class Client(db.Model):
    __bind_key__ = "vcfo"
    __tablename__ = "clients"
    __table_args__ = (
        db.UniqueConstraint("pan", "financial_year", name="uq_client_pan_fy"),
    )

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    pan = db.Column(db.String(10), nullable=False)
    gstin = db.Column(db.String(15), nullable=True)
    contact_person = db.Column(db.String(200), nullable=True)
    email = db.Column(db.String(200), nullable=True)
    phone = db.Column(db.String(20), nullable=True)
    entity_type = db.Column(db.String(50), nullable=True)
    financial_year = db.Column(db.String(10), nullable=False)  # e.g. "2024-25"
    gst_filing_type = db.Column(db.String(20), default="monthly")  # "monthly" or "quarterly"
    is_active = db.Column(db.Boolean, default=True)
    assigned_to = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    compliance_items = db.relationship(
        "vcfo.models.compliance.ComplianceItem", back_populates="client", cascade="all, delete-orphan"
    )
    accounting_items = db.relationship(
        "vcfo.models.accounting.AccountingItem", back_populates="client", cascade="all, delete-orphan"
    )
    audit_items = db.relationship(
        "vcfo.models.audit.AuditItem", back_populates="client", cascade="all, delete-orphan"
    )

    ENTITY_TYPES = [
        "Pvt Ltd",
        "LLP",
        "Proprietorship",
        "Partnership",
        "Public Ltd",
        "Trust",
        "HUF",
        "AOP/BOI",
    ]

    def __repr__(self):
        return f"<Client {self.name} ({self.financial_year})>"
