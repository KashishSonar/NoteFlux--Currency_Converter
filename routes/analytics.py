from flask import Blueprint, render_template
from extensions import db
from models.currency   import Currency, ExchangeRateHistory
from models.conversion import ConversionHistory
from datetime import datetime, timedelta
from sqlalchemy import func

analytics_bp = Blueprint("analytics", __name__)


@analytics_bp.route("/")
def dashboard():
    # ── Basic stats ────────────────────────────────────────────────────────────
    now              = datetime.utcnow()
    thirty_days_ago  = now - timedelta(days=30)
    seven_days_ago   = now - timedelta(days=7)

    total_conversions  = ConversionHistory.query.count()
    recent_conversions = ConversionHistory.query.filter(
        ConversionHistory.created_at >= thirty_days_ago).count()
    total_amount_usd   = db.session.query(
        func.sum(ConversionHistory.amount)).scalar() or 0
    active_currencies  = Currency.query.filter_by(is_active=True).count()

    # ── Top currencies by usage ────────────────────────────────────────────────
    from_counts = db.session.query(
        ConversionHistory.from_currency.label("code"),
        func.count(ConversionHistory.id).label("cnt")
    ).group_by(ConversionHistory.from_currency).all()

    to_counts = db.session.query(
        ConversionHistory.to_currency.label("code"),
        func.count(ConversionHistory.id).label("cnt")
    ).group_by(ConversionHistory.to_currency).all()

    usage_map = {}
    for row in list(from_counts) + list(to_counts):
        usage_map[row.code] = usage_map.get(row.code, 0) + row.cnt

    top_currencies = []
    for code, count in sorted(usage_map.items(), key=lambda x: x[1], reverse=True)[:10]:
        c = Currency.query.filter_by(code=code).first()
        if c:
            top_currencies.append({"currency": c, "count": count})

    # ── Popular pairs ──────────────────────────────────────────────────────────
    popular_pairs = db.session.query(
        ConversionHistory.from_currency,
        ConversionHistory.to_currency,
        func.count(ConversionHistory.id).label("cnt")
    ).group_by(
        ConversionHistory.from_currency,
        ConversionHistory.to_currency
    ).order_by(func.count(ConversionHistory.id).desc()).limit(8).all()

    # ── Outdated rates (>24 h) ─────────────────────────────────────────────────
    cutoff   = now - timedelta(hours=24)
    outdated = Currency.query.filter(
        Currency.is_active == True,
        Currency.updated_at < cutoff
    ).order_by(Currency.updated_at.asc()).all()

    # ── Daily trend (last 14 days) ─────────────────────────────────────────────
    trend_labels, trend_data = [], []
    for i in range(13, -1, -1):
        day_s = (now - timedelta(days=i)).replace(hour=0, minute=0, second=0, microsecond=0)
        day_e = day_s + timedelta(days=1)
        cnt   = ConversionHistory.query.filter(
            ConversionHistory.created_at >= day_s,
            ConversionHistory.created_at <  day_e,
        ).count()
        trend_labels.append(day_s.strftime("%b %d"))
        trend_data.append(cnt)

    # ── AI Predictions (linear regression) ────────────────────────────────────
    predictions = []
    try:
        from sklearn.linear_model import LinearRegression
        import numpy as np

        for currency in Currency.query.filter_by(is_active=True).order_by(Currency.code).all():
            hist = (ExchangeRateHistory.query
                    .filter_by(currency_code=currency.code)
                    .order_by(ExchangeRateHistory.created_at.asc()).all())
            if len(hist) >= 3:
                X         = np.array(range(len(hist))).reshape(-1, 1)
                y         = np.array([h.rate_to_usd for h in hist])
                model     = LinearRegression().fit(X, y)
                predicted = model.predict([[len(hist)]])[0]
                pct       = ((predicted - currency.rate_to_usd) / currency.rate_to_usd) * 100
                predictions.append({
                    "currency":   currency,
                    "predicted":  round(predicted, 6),
                    "current":    round(currency.rate_to_usd, 6),
                    "direction":  "up" if predicted > currency.rate_to_usd else "down",
                    "pct_change": round(pct, 3),
                })
        predictions.sort(key=lambda x: abs(x["pct_change"]), reverse=True)
        predictions = predictions[:10]
    except ImportError:
        pass

    # ── Top currencies chart data ──────────────────────────────────────────────
    top_labels = [x["currency"].code for x in top_currencies]
    top_values = [x["count"] for x in top_currencies]

    return render_template(
        "analytics/dashboard.html",
        total_conversions=total_conversions,
        recent_conversions=recent_conversions,
        total_amount_usd=round(total_amount_usd, 2),
        avg_per_day=round(recent_conversions / 30, 1),
        active_currencies=active_currencies,
        top_currencies=top_currencies,
        popular_pairs=popular_pairs,
        outdated=outdated,
        trend_labels=trend_labels,
        trend_data=trend_data,
        predictions=predictions,
        top_labels=top_labels,
        top_values=top_values,
    )
