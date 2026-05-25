from extensions import db
from datetime import datetime


class Currency(db.Model):
    __tablename__ = "currencies"

    id           = db.Column(db.Integer, primary_key=True)
    code         = db.Column(db.String(10),  unique=True, nullable=False, index=True)
    name         = db.Column(db.String(120), nullable=False)
    symbol       = db.Column(db.String(10),  nullable=False, default="")
    flag_emoji   = db.Column(db.String(10),  default="💱")
    rate_to_usd  = db.Column(db.Float,       nullable=False)   # units of this currency per 1 USD
    is_active    = db.Column(db.Boolean,     default=True)
    source       = db.Column(db.String(50),  default="live_api")   # "live_api" | "manual"
    created_at   = db.Column(db.DateTime,    default=datetime.utcnow)
    updated_at   = db.Column(db.DateTime,    default=datetime.utcnow, onupdate=datetime.utcnow)

    history = db.relationship(
        "ExchangeRateHistory",
        backref="currency_ref",
        lazy="dynamic",
        foreign_keys="ExchangeRateHistory.currency_code",
        primaryjoin="Currency.code == ExchangeRateHistory.currency_code",
    )

    def to_dict(self):
        return dict(
            code=self.code, name=self.name, symbol=self.symbol,
            flag_emoji=self.flag_emoji, rate_to_usd=self.rate_to_usd,
            is_active=self.is_active, source=self.source,
            updated_at=self.updated_at.isoformat() if self.updated_at else None,
        )

    def __repr__(self):
        return f"<Currency {self.code} @ {self.rate_to_usd}>"


class ExchangeRateHistory(db.Model):
    __tablename__ = "exchange_rate_history"

    id            = db.Column(db.Integer, primary_key=True)
    currency_code = db.Column(db.String(10), db.ForeignKey("currencies.code"), nullable=False, index=True)
    rate_to_usd   = db.Column(db.Float, nullable=False)
    changed_by    = db.Column(db.String(60), default="system")
    created_at    = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return dict(
            rate_to_usd=self.rate_to_usd,
            changed_by=self.changed_by,
            created_at=self.created_at.strftime("%Y-%m-%d %H:%M UTC"),
        )
