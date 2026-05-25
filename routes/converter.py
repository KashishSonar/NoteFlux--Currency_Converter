from flask import Blueprint, render_template, request, session as flask_session, redirect, url_for
from extensions import db
from models.currency   import Currency
from models.conversion import ConversionHistory, FavoritePair
from datetime import datetime
import uuid

converter_bp = Blueprint("converter", __name__)


def _get_session_id() -> str:
    if "session_id" not in flask_session:
        flask_session["session_id"] = "s-" + uuid.uuid4().hex[:16]
    return flask_session["session_id"]


@converter_bp.route("/", methods=["GET", "POST"])
def index():
    sid        = _get_session_id()
    currencies = Currency.query.filter_by(is_active=True).order_by(Currency.code).all()
    result     = None
    error      = None

    # Preserve form state
    from_code  = request.form.get("from_currency") or request.args.get("from", "USD")
    to_code    = request.form.get("to_currency")   or request.args.get("to",   "EUR")
    try:
        amount = float(request.form.get("amount") or request.args.get("amount", 100))
    except ValueError:
        amount = 100.0

    if request.method == "POST":
        action = request.form.get("action", "convert")

        if action == "swap":
            from_code, to_code = to_code, from_code

        elif action == "use_favorite":
            from_code = request.form.get("fav_from", from_code)
            to_code   = request.form.get("fav_to",   to_code)

        elif action == "convert":
            if amount <= 0:
                error = "Amount must be greater than zero."
            else:
                src = Currency.query.filter_by(code=from_code, is_active=True).first()
                dst = Currency.query.filter_by(code=to_code,   is_active=True).first()

                if not src or not dst:
                    error = "One or both currencies are not available."
                else:
                    # Both rates are relative to USD, so:
                    # amount (src) → USD → dst
                    usd_amount       = amount / src.rate_to_usd
                    converted_amount = usd_amount * dst.rate_to_usd
                    rate             = dst.rate_to_usd / src.rate_to_usd

                    # Persist to history
                    db.session.add(ConversionHistory(
                        from_currency=from_code, to_currency=to_code,
                        amount=amount, converted_amount=round(converted_amount, 8),
                        rate_used=rate, session_id=sid,
                    ))

                    # Upsert favorite pair
                    pair = FavoritePair.query.filter_by(
                        from_currency=from_code, to_currency=to_code, session_id=sid
                    ).first()
                    if pair:
                        pair.usage_count += 1
                        pair.last_used    = datetime.utcnow()
                    else:
                        db.session.add(FavoritePair(
                            from_currency=from_code, to_currency=to_code, session_id=sid
                        ))
                    db.session.commit()

                    result = {
                        "from_code":    from_code,
                        "to_code":      to_code,
                        "from_name":    src.name,
                        "to_name":      dst.name,
                        "from_symbol":  src.symbol,
                        "to_symbol":    dst.symbol,
                        "from_flag":    src.flag_emoji,
                        "to_flag":      dst.flag_emoji,
                        "amount":       amount,
                        "converted":    round(converted_amount, 6),
                        "rate":         round(rate, 8),
                        "inverse_rate": round(1.0 / rate, 8) if rate else 0,
                        "updated_at":   src.updated_at or src.created_at,
                        "source":       src.source,
                    }

    # Sidebar widgets
    history_items = (
        ConversionHistory.query
        .filter_by(session_id=sid)
        .order_by(ConversionHistory.created_at.desc())
        .limit(12).all()
    )
    favorites = (
        FavoritePair.query
        .filter_by(session_id=sid)
        .order_by(FavoritePair.usage_count.desc())
        .limit(6).all()
    )

    # Live rate snapshot table (top 15 vs selected from_currency)
    src_curr = Currency.query.filter_by(code=from_code, is_active=True).first()
    rate_table = []
    if src_curr:
        highlight = ["EUR", "GBP", "JPY", "CNY", "INR", "AUD", "CAD", "CHF",
                     "AED", "SGD", "HKD", "KRW", "BRL", "MXN", "ZAR"]
        for code in highlight:
            c = Currency.query.filter_by(code=code, is_active=True).first()
            if c and c.code != from_code:
                r = c.rate_to_usd / src_curr.rate_to_usd
                rate_table.append({
                    "flag": c.flag_emoji, "code": c.code,
                    "name": c.name, "rate": round(r, 6),
                })

    return render_template(
        "converter.html",
        currencies=currencies,
        result=result,
        error=error,
        from_code=from_code,
        to_code=to_code,
        amount=amount,
        history_items=history_items,
        favorites=favorites,
        rate_table=rate_table,
    )
