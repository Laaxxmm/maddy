from datetime import datetime
from extensions import db


class AccountingItem(db.Model):
    __bind_key__ = "vcfo"
    __tablename__ = "accounting_items"
    __table_args__ = (
        db.UniqueConstraint("client_id", "month", "item_name", name="uq_accounting_item"),
    )

    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("clients.id"), nullable=False)
    month = db.Column(db.String(10), nullable=False)  # e.g. "Apr-2024"
    item_name = db.Column(db.String(200), nullable=False)
    status = db.Column(db.String(30), default="Not Started")
    is_applicable = db.Column(db.Boolean, default=True)
    notes = db.Column(db.Text, nullable=True)
    responsible_person = db.Column(db.String(200), nullable=True)
    attachment_path = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    client = db.relationship("vcfo.models.client.Client", back_populates="accounting_items")

    STATUSES = ["Not Started", "In Progress", "Completed", "Issues Found", "Not Applicable"]

    ITEM_TYPES = [
        "All Purchase Transactions",
        "All Sales Transactions",
        "Bank Entries",
        "Expenses Booked",
        "Bank Reconciliations",
        "Monthly Regular Entries (Rent, EB, Reimbursements)",
        "Payroll Payments",
        "Payroll Entries",
        "Fixed Asset Register",
        "Books vs GSTR-1",
        "Books vs GSTR-3B",
        "Pending Items Summary",
        "Reports",
    ]

    def __repr__(self):
        return f"<AccountingItem {self.item_name} - {self.month}>"
