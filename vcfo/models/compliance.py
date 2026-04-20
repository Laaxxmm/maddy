from datetime import datetime
from extensions import db


class ComplianceItem(db.Model):
    __bind_key__ = "vcfo"
    __tablename__ = "compliance_items"

    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("clients.id"), nullable=False)
    category = db.Column(db.String(50), nullable=False)  # GST, TDS, Income Tax, Reconciliation
    item_name = db.Column(db.String(200), nullable=False)
    period = db.Column(db.String(30), nullable=True)  # e.g. "Apr-2024", "Q1", "Annual"
    status = db.Column(db.String(30), default="Pending")  # Pending, In Progress, Completed, Overdue
    due_date = db.Column(db.Date, nullable=True)
    completion_date = db.Column(db.Date, nullable=True)
    filed_date = db.Column(db.Date, nullable=True)
    amount = db.Column(db.Float, nullable=True)
    late_fees = db.Column(db.Float, default=0.0)
    interest = db.Column(db.Float, default=0.0)
    payment_status = db.Column(db.String(30), nullable=True)  # Paid, Unpaid, Partial
    is_applicable = db.Column(db.Boolean, default=True)
    notes = db.Column(db.Text, nullable=True)
    attachment_path = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    client = db.relationship("vcfo.models.client.Client", back_populates="compliance_items")

    STATUSES = ["Pending", "In Progress", "Completed", "Overdue", "Not Applicable"]
    CATEGORIES = ["GST", "TDS", "Income Tax", "Reconciliation"]
    PAYMENT_STATUSES = ["Paid", "Unpaid", "Partial", "N/A"]

    def __repr__(self):
        return f"<ComplianceItem {self.item_name} - {self.status}>"
