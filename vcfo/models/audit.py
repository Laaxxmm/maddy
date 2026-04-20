from datetime import datetime
from extensions import db


class AuditItem(db.Model):
    __bind_key__ = "vcfo"
    __tablename__ = "audit_items"

    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("clients.id"), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    item_name = db.Column(db.String(200), nullable=False)
    status = db.Column(db.String(30), default="Not Started")
    is_applicable = db.Column(db.Boolean, default=True)
    notes = db.Column(db.Text, nullable=True)
    responsible_person = db.Column(db.String(200), nullable=True)
    review_date = db.Column(db.Date, nullable=True)
    attachment_path = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    client = db.relationship("vcfo.models.client.Client", back_populates="audit_items")

    STATUSES = ["Not Started", "In Progress", "Completed", "Not Applicable", "Issues Found"]
    CATEGORIES = [
        "GST Reconciliation",
        "Balance Sheet & Verification",
        "Statutory Compliance",
        "Finalization",
        "Tax Audit (3CD)",
    ]

    AUDIT_ITEMS = {
        "GST Reconciliation": [
            "GSTR 1 vs GSTR 3B",
            "GSTR 1 vs Books",
            "GSTR 2B vs GSTR 3B",
            "GSTR 2B vs Books",
        ],
        "Balance Sheet & Verification": [
            "26AS Reconciliation",
            "Bank Reconciliations",
            "Closing Stock Valuation",
            "Debtors Ageing Analysis",
            "Balance Confirmations",
            "Loan Agreements",
        ],
        "Statutory Compliance": [
            "Related Party Transactions (Sec 188)",
            "Director Remuneration (Sec 197)",
            "Loans & Investments (Sec 186)",
            "CARO Report Workings",
        ],
        "Finalization": [
            "Contingent Liabilities & Provisions",
            "Subsequent Events Review",
            "Notes to Accounts",
            "Disclosure Checklist (Schedule III)",
            "Audit Adjustments & JE Summary",
            "Management Representation Letter (MRL)",
            "Audit Report",
        ],
        "Tax Audit (3CD)": [
            "Sec 40(a)(ia) - TDS Non-compliance",
            "Sec 40A(3) - Cash Payments > \u20b910,000",
            "Sec 43B - Statutory Dues (PF, GST, etc.)",
            "Sec 37 - Personal / Non-business Expenses",
            "Depreciation as per Income Tax Act",
            "Clause 21 - Disallowances",
            "Clause 26 - Sec 43B Dues",
            "Clause 27 - CENVAT/GST Adjustments",
            "Clause 32 - Losses & Carry Forward",
            "Sec 269SS / 269T Violations",
            "Cash Loans/Deposits Verification",
        ],
    }

    def __repr__(self):
        return f"<AuditItem {self.item_name} - {self.status}>"
