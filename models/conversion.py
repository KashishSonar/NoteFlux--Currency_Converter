from extensions import db
from datetime import datetime


class ConversionHistory(db.Model):
    __tablename__ = "conversion_history"

    id               = db.Column(db.Integer, primary_key=True)
    from_currency    = db.Column(db.String(10), nullable=False)
    to_currency      = db.Column(db.String(10), nullable=False)
    amount           = db.Column(db.Float,      nullable=False)
    converted_amount = db.Column(db.Float,      nullable=False)
    rate_used        = db.Column(db.Float,      nullable=False)
    session_id       = db.Column(db.String(100), nullable=False, index=True)
    created_at       = db.Column(db.DateTime,   default=datetime.utcnow)

    def to_dict(self):
        return dict(
            from_currency=self.from_currency,
            to_currency=self.to_currency,
            amount=self.amount,
            converted_amount=self.converted_amount,
            rate_used=self.rate_used,
            created_at=self.created_at.strftime("%b %d %Y, %H:%M"),
        )


class FavoritePair(db.Model):
    __tablename__ = "favorite_pairs"

    id            = db.Column(db.Integer, primary_key=True)
    from_currency = db.Column(db.String(10), nullable=False)
    to_currency   = db.Column(db.String(10), nullable=False)
    session_id    = db.Column(db.String(100), nullable=False, index=True)
    usage_count   = db.Column(db.Integer,    default=1)
    created_at    = db.Column(db.DateTime,   default=datetime.utcnow)
    last_used     = db.Column(db.DateTime,   default=datetime.utcnow)

    __table_args__ = (
        db.UniqueConstraint("from_currency", "to_currency", "session_id", name="uq_pair_session"),
    )
