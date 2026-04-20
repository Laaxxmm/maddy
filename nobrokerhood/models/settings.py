from datetime import datetime
from extensions import db


class NbhSettings(db.Model):
    __bind_key__ = "nobrokerhood"
    __tablename__ = "nbh_settings"

    id = db.Column(db.Integer, primary_key=True)
    nbh_username = db.Column(db.String(200), nullable=True)
    nbh_password_enc = db.Column(db.Text, nullable=True)
    society_name = db.Column(db.String(300), nullable=True)
    auto_scrape_enabled = db.Column(db.Boolean, default=False)
    scrape_frequency_hours = db.Column(db.Integer, default=24)
    last_scrape_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    @classmethod
    def get(cls):
        """Return the singleton settings row, creating it if needed."""
        row = cls.query.first()
        if row is None:
            row = cls()
            db.session.add(row)
            db.session.commit()
        return row
