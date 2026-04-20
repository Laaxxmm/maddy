from extensions import db


class AppSettings(db.Model):
    """Single-row table for practitioner-level configuration."""
    __bind_key__ = "litigation"
    __tablename__ = "app_settings"

    id = db.Column(db.Integer, primary_key=True, default=1)
    vidur_username = db.Column(db.String(200), nullable=True)
    vidur_password_enc = db.Column(db.Text, nullable=True)
    indiankanoon_api_key = db.Column(db.Text, nullable=True)
    scheduler_day = db.Column(db.String(10), default="sun")
    scheduler_hour = db.Column(db.Integer, default=23)

    @classmethod
    def get(cls):
        """Get the single settings row, create if not exists."""
        settings = cls.query.first()
        if not settings:
            settings = cls()
            from extensions import db as _db
            _db.session.add(settings)
            _db.session.commit()
        return settings
