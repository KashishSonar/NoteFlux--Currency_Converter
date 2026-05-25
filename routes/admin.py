from flask import Blueprint, render_template, request, session as flask_session, redirect, url_for, flash
from functools import wraps
from extensions import db
from models.currency   import Currency, ExchangeRateHistory
from models.admin      import Admin
from models.conversion import ConversionHistory
from datetime import datetime, timedelta
import os

admin_bp = Blueprint("admin", __name__)


# ── auth guard ────────────────────────────────────────────────────────────────

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not flask_session.get("admin_logged_in"):
            flash("Please log in to access the admin panel.", "warning")
            return redirect(url_for("admin.login"))
        return f(*args, **kwargs)
    return decorated


# ── login / logout ────────────────────────────────────────────────────────────

@admin_bp.route("/login", methods=["GET", "POST"])
def login():
    if flask_session.get("admin_logged_in"):
        return redirect(url_for("admin.dashboard"))
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        admin    = Admin.query.filter_by(username=username).first()
        if admin and admin.check_password(password):
            flask_session["admin_logged_in"] = True
            flask_session["admin_username"]  = username
            flask_session.permanent          = True
            flash(f"Welcome back, {username}! 👋", "success")
            return redirect(url_for("admin.dashboard"))
        error = "Invalid username or password."
    return render_template("admin/login.html", error=error)


@admin_bp.route("/logout")
def logout():
    flask_session.pop("admin_logged_in", None)
    flask_session.pop("admin_username",  None)
    flash("Logged out successfully.", "info")
    return redirect(url_for("converter.index"))


# ── dashboard ─────────────────────────────────────────────────────────────────

@admin_bp.route("/")
@admin_required
def dashboard():
    currencies = Currency.query.order_by(Currency.code).all()
    total_currencies  = Currency.query.filter_by(is_active=True).count()
    total_conversions = ConversionHistory.query.count()

    cutoff   = datetime.utcnow() - timedelta(hours=24)
    outdated = Currency.query.filter(Currency.is_active == True,
                                     Currency.updated_at < cutoff).count()
    last_sync = (Currency.query.filter_by(source="live_api")
                 .order_by(Currency.updated_at.desc()).first())

    return render_template(
        "admin/dashboard.html",
        currencies=currencies,
        total_currencies=total_currencies,
        total_conversions=total_conversions,
        outdated_count=outdated,
        last_sync=last_sync.updated_at if last_sync else None,
        admin_username=flask_session.get("admin_username", "Admin"),
    )


# ── sync live rates ───────────────────────────────────────────────────────────

@admin_bp.route("/sync-rates", methods=["POST"])
@admin_required
def sync_rates():
    from services.rate_service import sync_rates_to_db
    from flask import current_app
    created, updated = sync_rates_to_db(current_app._get_current_object())
    flash(f"✓ Live rates refreshed — {created} new, {updated} updated currencies.", "success")
    return redirect(url_for("admin.dashboard"))


# ── add currency ──────────────────────────────────────────────────────────────

@admin_bp.route("/currencies/add", methods=["POST"])
@admin_required
def add_currency():
    code   = request.form.get("code", "").upper().strip()
    name   = request.form.get("name", "").strip()
    symbol = request.form.get("symbol", "").strip()
    flag   = request.form.get("flag",   "💱").strip() or "💱"
    try:
        rate = float(request.form.get("rate", 0))
    except ValueError:
        flash("Invalid rate value.", "error")
        return redirect(url_for("admin.dashboard"))

    if not code or not name or not symbol or rate <= 0:
        flash("All fields are required and rate must be > 0.", "error")
        return redirect(url_for("admin.dashboard"))

    if Currency.query.filter_by(code=code).first():
        flash(f"Currency {code} already exists. Use 'Update Rate' to change its rate.", "error")
        return redirect(url_for("admin.dashboard"))

    c = Currency(code=code, name=name, symbol=symbol, flag_emoji=flag,
                 rate_to_usd=rate, is_active=True, source="manual")
    db.session.add(c)
    db.session.add(ExchangeRateHistory(
        currency_code=code, rate_to_usd=rate,
        changed_by=flask_session.get("admin_username", "admin")))
    db.session.commit()
    flash(f"✓ Currency {code} — {name} added successfully!", "success")
    return redirect(url_for("admin.dashboard"))


# ── update rate ───────────────────────────────────────────────────────────────

@admin_bp.route("/currencies/<code>/rate", methods=["POST"])
@admin_required
def update_rate(code):
    currency = Currency.query.filter_by(code=code).first_or_404()
    try:
        new_rate = float(request.form.get("rate", 0))
    except ValueError:
        flash("Invalid rate value.", "error")
        return redirect(url_for("admin.dashboard"))

    if new_rate <= 0:
        flash("Rate must be a positive number.", "error")
        return redirect(url_for("admin.dashboard"))

    old_rate              = currency.rate_to_usd
    currency.rate_to_usd  = new_rate
    currency.updated_at   = datetime.utcnow()
    currency.source       = "manual"
    db.session.add(ExchangeRateHistory(
        currency_code=code, rate_to_usd=new_rate,
        changed_by=flask_session.get("admin_username", "admin")))
    db.session.commit()
    flash(f"✓ {code} rate updated: {old_rate} → {new_rate}", "success")
    return redirect(url_for("admin.dashboard"))


# ── toggle active ─────────────────────────────────────────────────────────────

@admin_bp.route("/currencies/<code>/toggle", methods=["POST"])
@admin_required
def toggle_currency(code):
    if code == "USD":
        flash("Cannot deactivate the base currency (USD).", "error")
        return redirect(url_for("admin.dashboard"))
    currency = Currency.query.filter_by(code=code).first_or_404()
    currency.is_active = not currency.is_active
    db.session.commit()
    status = "activated" if currency.is_active else "deactivated"
    flash(f"✓ {code} has been {status}.", "success")
    return redirect(url_for("admin.dashboard"))


# ── delete currency ───────────────────────────────────────────────────────────

@admin_bp.route("/currencies/<code>/delete", methods=["POST"])
@admin_required
def delete_currency(code):
    if code == "USD":
        flash("Cannot delete the base currency (USD).", "error")
        return redirect(url_for("admin.dashboard"))
    currency = Currency.query.filter_by(code=code).first_or_404()
    ExchangeRateHistory.query.filter_by(currency_code=code).delete()
    db.session.delete(currency)
    db.session.commit()
    flash(f"✓ {code} deleted permanently.", "success")
    return redirect(url_for("admin.dashboard"))


# ── rate history ──────────────────────────────────────────────────────────────

@admin_bp.route("/currencies/<code>/history")
@admin_required
def rate_history(code):
    currency = Currency.query.filter_by(code=code).first_or_404()
    history  = (ExchangeRateHistory.query
                .filter_by(currency_code=code)
                .order_by(ExchangeRateHistory.created_at.desc())
                .limit(100).all())
    # Build chart data (last 30 entries, oldest→newest)
    chart_labels = [h.created_at.strftime("%b %d %H:%M") for h in reversed(history[:30])]
    chart_data   = [h.rate_to_usd for h in reversed(history[:30])]
    return render_template(
        "admin/history.html",
        currency=currency,
        history=history,
        chart_labels=chart_labels,
        chart_data=chart_data,
    )


# ── change password ───────────────────────────────────────────────────────────

@admin_bp.route("/change-password", methods=["POST"])
@admin_required
def change_password():
    current  = request.form.get("current_password",  "")
    new_pass = request.form.get("new_password",      "")
    confirm  = request.form.get("confirm_password",  "")

    if new_pass != confirm:
        flash("New passwords do not match.", "error")
        return redirect(url_for("admin.dashboard"))
    if len(new_pass) < 6:
        flash("Password must be at least 6 characters.", "error")
        return redirect(url_for("admin.dashboard"))

    admin = Admin.query.filter_by(username=flask_session.get("admin_username")).first()
    if not admin or not admin.check_password(current):
        flash("Current password is incorrect.", "error")
        return redirect(url_for("admin.dashboard"))

    admin.set_password(new_pass)
    db.session.commit()
    flash("✓ Password changed successfully!", "success")
    return redirect(url_for("admin.dashboard"))
