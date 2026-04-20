from datetime import datetime
from extensions import db


class ScrapeSession(db.Model):
    __bind_key__ = "nobrokerhood"
    __tablename__ = "scrape_sessions"

    id = db.Column(db.Integer, primary_key=True)
    started_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    completed_at = db.Column(db.DateTime, nullable=True)
    status = db.Column(db.String(20), default="running")  # running, success, failed
    records_found = db.Column(db.Integer, default=0)
    records_added = db.Column(db.Integer, default=0)
    error_message = db.Column(db.Text, nullable=True)
    triggered_by = db.Column(db.String(20), default="manual")  # manual, scheduled
    user_id = db.Column(db.Integer, nullable=True)

    transactions = db.relationship("nobrokerhood.models.transaction.Transaction", back_populates="scrape_session")

    def __repr__(self):
        return f"<ScrapeSession {self.id} {self.status}>"
