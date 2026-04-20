from datetime import datetime
from extensions import db


class Attachment(db.Model):
    __bind_key__ = "vcfo"
    __tablename__ = "attachments"

    id = db.Column(db.Integer, primary_key=True)
    item_type = db.Column(db.String(20), nullable=False)  # "compliance", "accounting", "audit"
    item_id = db.Column(db.Integer, nullable=False)
    client_id = db.Column(db.Integer, db.ForeignKey("clients.id"), nullable=False)
    filename = db.Column(db.String(300), nullable=False)
    filepath = db.Column(db.String(500), nullable=False)
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)

    client = db.relationship("vcfo.models.client.Client", backref="attachments")

    def __repr__(self):
        return f"<Attachment {self.filename} for {self.item_type}:{self.item_id}>"
