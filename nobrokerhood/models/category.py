from datetime import datetime
from extensions import db


class TransactionCategory(db.Model):
    __bind_key__ = "nobrokerhood"
    __tablename__ = "transaction_categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    type = db.Column(db.String(20), nullable=False)  # "income" or "expense"
    is_system = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    transactions = db.relationship("nobrokerhood.models.transaction.Transaction", back_populates="category")

    DEFAULTS = [
        ("Maintenance", "income"),
        ("Sinking Fund", "income"),
        ("Parking Charges", "income"),
        ("Corpus Fund", "income"),
        ("Penalty / Interest", "income"),
        ("Other Income", "income"),
        ("Electricity", "expense"),
        ("Water Charges", "expense"),
        ("Security & Housekeeping", "expense"),
        ("Lift Maintenance", "expense"),
        ("Repairs & Maintenance", "expense"),
        ("Vendor Payment", "expense"),
        ("Insurance", "expense"),
        ("Other Expense", "expense"),
    ]

    @classmethod
    def seed_defaults(cls):
        """Insert default categories if the table is empty."""
        if cls.query.count() == 0:
            for name, cat_type in cls.DEFAULTS:
                db.session.add(cls(name=name, type=cat_type, is_system=True))
            db.session.commit()

    def __repr__(self):
        return f"<Category {self.name} ({self.type})>"
