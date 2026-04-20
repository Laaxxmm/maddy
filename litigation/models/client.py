import re
from datetime import datetime
from extensions import db


class Client(db.Model):
    __bind_key__ = "litigation"
    __tablename__ = "clients"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    pan = db.Column(db.String(10), unique=True, nullable=False)
    portal_username = db.Column(db.String(200), nullable=True)
    portal_password_enc = db.Column(db.Text, nullable=True)
    otp_strategy = db.Column(db.String(20), default="manual")  # 'manual' | 'email'
    otp_email = db.Column(db.String(200), nullable=True)
    folder_path = db.Column(db.String(500), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_sync_at = db.Column(db.DateTime, nullable=True)
    last_sync_status = db.Column(db.String(50), nullable=True)  # 'success'|'failed'|'otp_required'
    is_active = db.Column(db.Boolean, default=True)

    notices = db.relationship("litigation.models.notice.Notice", back_populates="client", cascade="all, delete-orphan")
    cases = db.relationship("litigation.models.case.Case", back_populates="client", cascade="all, delete-orphan")

    @staticmethod
    def validate_pan(pan: str) -> bool:
        return bool(re.match(r"^[A-Z]{5}[0-9]{4}[A-Z]$", pan.upper()))

    def __repr__(self):
        return f"<Client {self.name} ({self.pan})>"
