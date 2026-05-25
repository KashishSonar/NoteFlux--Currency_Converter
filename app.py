

import os
import logging
from flask import Flask, render_template
from dotenv import load_dotenv
from extensions import db, bcrypt, limiter

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def create_app() -> Flask:
    app = Flask(__name__)

    # ── Config ─────────────────────────────────────────────────────────────────
    app.config.update(
        SECRET_KEY=os.getenv("SECRET_KEY", "dev-change-me"),
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", "sqlite:///currencyverse.db"),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        MAX_CONTENT_LENGTH=int(os.getenv("MAX_CONTENT_LENGTH", 16 * 1024 * 1024)),
        UPLOAD_FOLDER=os.path.join(os.path.dirname(__file__), "uploads"),
        PERMANENT_SESSION_LIFETIME=86400 * 30,   # 30 days
    )

    # ── Extensions ─────────────────────────────────────────────────────────────
    db.init_app(app)
    bcrypt.init_app(app)
    limiter.init_app(app)

    # ── Blueprints ─────────────────────────────────────────────────────────────
    from routes.converter import converter_bp
    from routes.admin     import admin_bp
    from routes.analytics import analytics_bp
    from routes.ocr       import ocr_bp

    app.register_blueprint(converter_bp, url_prefix="/")
    app.register_blueprint(admin_bp,     url_prefix="/admin")
    app.register_blueprint(analytics_bp, url_prefix="/analytics")
    app.register_blueprint(ocr_bp,       url_prefix="/ocr")

    # ── Error pages ────────────────────────────────────────────────────────────
    @app.errorhandler(404)
    def not_found(e):
        return render_template("error.html", code=404,
                               message="Page not found."), 404

    @app.errorhandler(500)
    def server_error(e):
        return render_template("error.html", code=500,
                               message="Internal server error."), 500

    @app.errorhandler(429)
    def rate_limited(e):
        return render_template("error.html", code=429,
                               message="Too many requests — please slow down."), 429

    # ── DB + seed ──────────────────────────────────────────────────────────────
    with app.app_context():
        db.create_all()
        os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
        _ensure_admin(app)
        _initial_rate_sync(app)

    # ── Background rate refresh ────────────────────────────────────────────────
    _start_scheduler(app)

    return app


# ── helpers ───────────────────────────────────────────────────────────────────

def _ensure_admin(app):
    from models.admin import Admin
    username = os.getenv("ADMIN_USERNAME", "admin")
    password = os.getenv("ADMIN_PASSWORD", "admin123")
    if not Admin.query.filter_by(username=username).first():
        a = Admin(username=username)
        a.set_password(password)
        db.session.add(a)
        db.session.commit()
        logger.info("Created admin user: %s", username)


def _initial_rate_sync(app):
    from models.currency import Currency
    if Currency.query.count() == 0:
        logger.info("No currencies found — fetching live rates…")
        from services.rate_service import sync_rates_to_db
        created, updated = sync_rates_to_db(app)
        logger.info("Initial sync: created=%d updated=%d", created, updated)
    else:
        logger.info("Currencies already in DB (%d rows) — skipping initial sync.",
                    Currency.query.count())


def _start_scheduler(app):
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
        from services.rate_service import sync_rates_to_db

        minutes = int(os.getenv("RATE_REFRESH_MINUTES", 60))
        scheduler = BackgroundScheduler(daemon=True)
        scheduler.add_job(
            func=lambda: sync_rates_to_db(app),
            trigger="interval",
            minutes=minutes,
            id="rate_sync",
            replace_existing=True,
        )
        scheduler.start()
        logger.info("Rate auto-refresh scheduled every %d minutes.", minutes)
    except ImportError:
        logger.warning("APScheduler not installed — auto rate refresh disabled.")
    except Exception as e:
        logger.warning("Could not start scheduler: %s", e)


# ── entry point ───────────────────────────────────────────────────────────────

app = create_app()

if __name__ == "__main__":
    print("\n" + "=" * 55)
    print("  💱  CurrencyVerse — Flask Full-Stack App")
    print("=" * 55)
    print(f"  URL    : http://localhost:5000")
    print(f"  Admin  : http://localhost:5000/admin")
    print(f"  User   : {os.getenv('ADMIN_USERNAME','admin')}")
    print(f"  Pass   : {os.getenv('ADMIN_PASSWORD','admin123')}")
    print("=" * 55 + "\n")
    app.run(debug=True, host="0.0.0.0", port=5000)
