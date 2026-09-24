"""
Integrity Fabric Web Portal - Flask app factory.
"""

import os
import secrets
from pathlib import Path
from flask import Flask
from flask_login import LoginManager
from dotenv import load_dotenv

load_dotenv()


def create_app():
    app = Flask(__name__)

    secret_key = os.getenv('FLASK_SECRET_KEY')
    if not secret_key:
        # Dev fallback: generate + persist so sessions survive a restart
        # during testing, without ever committing a real secret to .env.
        secret_file = Path(__file__).parent.parent.parent / '.flask_secret'
        if secret_file.exists():
            secret_key = secret_file.read_text().strip()
        else:
            secret_key = secrets.token_hex(32)
            secret_file.write_text(secret_key)
    app.secret_key = secret_key

    from .models import init_db
    init_db()

    login_manager = LoginManager()
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Please sign in to continue.'
    login_manager.login_message_category = 'info'
    login_manager.init_app(app)

    from .models import PortalUser

    @login_manager.user_loader
    def load_user(user_id):
        return PortalUser.get_by_id(user_id)

    from flask_login import current_user
    from flask import request, redirect, url_for, g

    @app.context_processor
    def inject_nav_capabilities():
        """
        Makes nav_caps AND proposal_status available to every template so
        base.html can decide whether to render the Admin Panel link, and
        whether to show the "active governance motion" banner - both
        computed from LIVE chain state, never from a stored/cached role
        label, so the nav can never show stale info after a suspension,
        rotation, or chain reset.

        proposal_status is only queried for users who could plausibly act
        on it (Chief, Chief Justice, or any Guardian) - to avoid an extra
        RPC round-trip for every single investigator/judge page load.
        """
        default_caps = {
            'is_chief': False,
            'admin_department': None,
            'is_judge': False,
            'is_chief_justice': False,
            'is_guardian': False,
        }
        if not current_user.is_authenticated:
            return {'nav_caps': default_caps, 'proposal_status': None}

        if not hasattr(g, '_nav_caps'):
            try:
                from .utils import get_readonly_connector, get_capabilities
                connector = get_readonly_connector()
                g._nav_caps = get_capabilities(connector, current_user.eth_address)

                g._proposal_status = None
                caps = g._nav_caps
                if caps.get('is_chief') or caps.get('is_chief_justice') or caps.get('is_guardian'):
                    try:
                        g._proposal_status = connector.get_chief_proposal_status()
                    except Exception:
                        g._proposal_status = None
            except Exception:
                # Network hiccup on a nav render should never crash the
                # whole page - fail closed (hide admin link/banner) instead.
                g._nav_caps = default_caps
                g._proposal_status = None

        return {
            'nav_caps': g._nav_caps,
            'proposal_status': getattr(g, '_proposal_status', None),
        }

    @app.before_request
    def enforce_password_change():
        """
        If this account is flagged must_change_password (fresh whitelist
        temp password, or a resolved forgot-password request), it can
        reach NOTHING else until a real password is set - not the
        dashboard, not evidence, nothing. Logout and the change-password
        page itself, plus static assets, are the only exceptions.
        """
        if not current_user.is_authenticated:
            return
        if not getattr(current_user, 'must_change_password', False):
            return
        allowed_endpoints = {'auth.change_password', 'auth.logout', 'static'}
        if request.endpoint not in allowed_endpoints:
            return redirect(url_for('auth.change_password'))

    from . import auth, routes, admin
    app.register_blueprint(auth.bp)
    app.register_blueprint(routes.bp)
    app.register_blueprint(admin.bp)

    return app
