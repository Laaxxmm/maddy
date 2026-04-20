from datetime import datetime
from extensions import db


class UploadSession(db.Model):
    __bind_key__ = "nobrokerhood"
    __tablename__ = "upload_sessions"

    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(300), nullable=False)
    file_type = db.Column(db.String(10), nullable=False)  # csv, pdf
    file_path = db.Column(db.String(500), nullable=False)
    uploaded_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    status = db.Column(db.String(20), default="processing")  # processing, success, failed
    records_found = db.Column(db.Integer, default=0)
    records_added = db.Column(db.Integer, default=0)
    error_message = db.Column(db.Text, nullable=True)
    user_id = db.Column(db.Integer, nullable=True)

    transactions = db.relationship("nobrokerhood.models.transaction.Transaction", back_populates="upload_session")

    def __repr__(self):
        return f"<UploadSession {self.filename} {self.status}>"
