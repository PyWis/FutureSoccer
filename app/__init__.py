from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_bcrypt import Bcrypt
from flask_migrate import Migrate
from flask_wtf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from dotenv import load_dotenv
from sqlalchemy.exc import OperationalError, ProgrammingError
import os
import secrets

load_dotenv()

db = SQLAlchemy()
login_manager = LoginManager()
bcrypt = Bcrypt()
migrate = Migrate()
csrf = CSRFProtect()
limiter = Limiter(key_func=get_remote_address, default_limits=[])

_DEFAULT_SECRET = 'dev-secret-key'


def create_app():
    app = Flask(__name__)

    is_prod = os.environ.get('FLASK_ENV') == 'production'
    secret = os.environ.get('SECRET_KEY')
    if not secret:
        if is_prod:
            raise RuntimeError('SECRET_KEY must be set in production.')
        # Dev fallback: random per-process key (sessions reset on restart, never hard-coded)
        secret = secrets.token_hex(32)
    app.config['SECRET_KEY'] = secret
    db_url = os.environ.get('DATABASE_URL', 'sqlite:///futuresoccer.db')
    # Heroku/Render style URLs use the deprecated "postgres://" scheme.
    if db_url.startswith('postgres://'):
        db_url = 'postgresql://' + db_url[len('postgres://'):]
    app.config['SQLALCHEMY_DATABASE_URI'] = db_url
    if db_url.startswith('postgresql'):
        # Drop dead connections after DB restarts / idle timeouts.
        app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {'pool_pre_ping': True, 'pool_recycle': 280}
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    # ── Session / cookie hardening ──
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
    app.config['SESSION_COOKIE_SECURE'] = is_prod
    app.config['REMEMBER_COOKIE_HTTPONLY'] = True
    app.config['REMEMBER_COOKIE_SAMESITE'] = 'Lax'
    app.config['REMEMBER_COOKIE_SECURE'] = is_prod

    db.init_app(app)
    bcrypt.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)
    limiter.init_app(app)

    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Accedi per continuare.'
    login_manager.login_message_category = 'warning'

    from app.routes.main import main_bp
    from app.routes.auth import auth_bp
    from app.routes.admin import admin_bp
    from app.routes.game import game_bp
    from app.routes.events import events_bp
    from app.routes.match import match_bp
    from app.routes.private_league import league_bp
    from app.routes.championship import championship_bp
    from app.routes.premium import premium_bp
    from app.routes.notifications import notifications_bp, pwa_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(admin_bp, url_prefix='/admin')
    app.register_blueprint(game_bp, url_prefix='/game')
    app.register_blueprint(events_bp, url_prefix='/events')
    app.register_blueprint(match_bp, url_prefix='/match')
    app.register_blueprint(league_bp, url_prefix='/leagues')
    app.register_blueprint(championship_bp, url_prefix='/championship')
    app.register_blueprint(premium_bp, url_prefix='/premium')
    app.register_blueprint(notifications_bp, url_prefix='/notifications')
    app.register_blueprint(pwa_bp)

    from app.models.team import potential_to_stars
    app.jinja_env.globals['potential_stars'] = potential_to_stars

    @app.errorhandler(403)
    def _forbidden(error):
        from flask import render_template
        return render_template('403.html'), 403

    @app.before_request
    def _apply_due_team_events():
        """Process all matured day-tick events for the active manager's team,
        on every page, so sponsor/loan/etc. always fire when the game day advances."""
        from flask import request
        from flask_login import current_user
        if request.endpoint in (None, 'static') or request.endpoint.startswith('pwa.'):
            return
        # Lightweight polling endpoint: never run the whole event loop for it.
        if request.endpoint == 'notifications.api_unread':
            return
        if not current_user.is_authenticated:
            return
        team = getattr(current_user, 'team', None)
        if not team:
            return
        from app.services.team_events import process_due_team_events
        try:
            process_due_team_events(team)
        except Exception:
            # Never let event processing brick a page load; leave DB clean.
            db.session.rollback()
        try:
            from app.utils.league_engine import process_due_league_events
            process_due_league_events()
        except Exception:
            db.session.rollback()
        try:
            from app.utils.championship_engine import process_due_championship_events
            process_due_championship_events()
        except Exception:
            db.session.rollback()
        try:
            from app.utils.tournament_engine import process_due_tournament_events
            process_due_tournament_events()
        except Exception:
            db.session.rollback()

    @app.context_processor
    def inject_game_globals():
        from app.utils.gameclock import (
            get_game_date, format_game_date,
            get_game_weekday, is_training_day, is_sponsor_day,
        )
        from flask_login import current_user
        try:
            gd = get_game_date()
            fed_streak = 0
            fed_weeks_left = 0
            if current_user.is_authenticated and getattr(current_user, 'team', None):
                fed_streak = current_user.team.federation_loan_streak or 0
                fed_weeks_left = max(0, 25 - fed_streak) if fed_streak > 0 else 0
            unread = 0
            if current_user.is_authenticated:
                from app.services.notifications import unread_count
                unread = unread_count(current_user)
            return dict(
                g_unread=unread,
                g_date=format_game_date(gd),
                g_weekday=get_game_weekday(),
                g_is_training=is_training_day(),
                g_is_sponsor=is_sponsor_day(),
                g_fed_streak=fed_streak,
                g_fed_weeks_left=fed_weeks_left,
            )
        except Exception:
            return dict(g_date='', g_weekday=0, g_is_training=False, g_is_sponsor=False,
                        g_fed_streak=0, g_fed_weeks_left=0, g_unread=0)

    @app.before_request
    def _require_setup():
        from flask import request as req, redirect, url_for
        from app.models.user import User
        exempt = {'auth.setup', 'static', 'pwa.service_worker', 'pwa.manifest', 'pwa.offline'}
        if req.endpoint in exempt:
            return
        if not User.query.filter_by(role='superadmin').first():
            return redirect(url_for('auth.setup'))

    with app.app_context():
        # Register model metadata for tables not imported via the blueprints above,
        # so a fresh DB (even without running migrations) gets every table created.
        # NOTE: aliased imports — a bare `import app.models.x` would rebind the
        # local `app` (the Flask instance) to the package module.
        import app.models.private_league as _pl_models  # noqa: F401
        import app.models.championship as _ch_models    # noqa: F401
        import app.models.notification as _nt_models    # noqa: F401
        db.create_all()
        try:
            _seed_admin()
            _init_game_clock()
        except (OperationalError, ProgrammingError):
            # Existing database with an older schema (new columns missing):
            # let `flask db upgrade` run instead of crashing at import time.
            db.session.rollback()
            app.logger.warning('Schema del database non aggiornato: esegui `flask db upgrade`.')

    return app


_DEFAULT_ADMIN_PASSWORD = 'admin'


def _seed_admin():
    """Seeds superadmin from env vars only when ADMIN_PASSWORD is explicitly configured."""
    from app.models.user import User
    if User.query.filter_by(role='superadmin').first():
        return
    password = os.environ.get('ADMIN_PASSWORD', '')
    if not password or password == _DEFAULT_ADMIN_PASSWORD:
        # No env-var seed configured — the setup wizard will handle creation.
        return
    is_prod = os.environ.get('FLASK_ENV') == 'production'
    if is_prod and len(password) < 12:
        raise RuntimeError('ADMIN_PASSWORD must be at least 12 characters in production.')
    admin = User(
        username=os.environ.get('ADMIN_USERNAME', 'fusoccer'),
        email=os.environ.get('ADMIN_EMAIL', 'admin@futuresoccer.com'),
        role='superadmin',
        is_verified=True,
    )
    admin.set_password(password)
    db.session.add(admin)
    db.session.commit()


def _init_game_clock():
    from app.models.game import GameConfig, Investment  # Investment imported to register metadata
    import app.models.private_league  # register private league tables
    import app.models.championship    # register championship tables
    from datetime import datetime
    if not GameConfig.query.first():
        db.session.add(GameConfig(real_start=datetime.utcnow()))
        db.session.commit()
