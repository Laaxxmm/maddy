from datetime import datetime
from extensions import db


class Transaction(db.Model):
    __bind_key__ = "nobrokerhood"
    __tablename__ = "transactions"

    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.Date, nullable=False, index=True)
    type = db.Column(db.String(20), nullable=False)  # "income" or "expense"
    category_id = db.Column(db.Integer, db.ForeignKey("transaction_categories.id"), nullable=True)
    description = db.Column(db.String(500), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    unit_number = db.Column(db.String(50), nullable=True)
    member_name = db.Column(db.String(200), nullable=True)
    payment_mode = db.Column(db.String(50), nullable=True)
    reference_no = db.Column(db.String(100), nullable=True)
    source = db.Column(db.String(20), nullable=False, default="manual")  # scrape, upload, manual
    scrape_session_id = db.Column(db.Integer, db.ForeignKey("scrape_sessions.id"), nullable=True)
    upload_session_id = db.Column(db.Integer, db.ForeignKey("upload_sessions.id"), nullable=True)
    raw_data = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    category = db.relationship("nobrokerhood.models.category.TransactionCategory", back_populates="transactions")
    scrape_session = db.relationship("nobrokerhood.models.scrape_session.ScrapeSession", back_populates="transactions")
    upload_session = db.relationship("nobrokerhood.models.upload_session.UploadSession", back_populates="transactions")

    def __repr__(self):
        return f"<Transaction {self.date} {self.type} {self.amount}>"
