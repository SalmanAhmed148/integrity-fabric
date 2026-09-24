"""
auth.py - Login/logout for the Integrity Fabric web portal.
"""

from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_user, logout_user, login_required, current_user

from .models import PortalUser, PasswordResetRequest

bp = Blueprint('auth', __name__)


@bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('portal.dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        user = PortalUser.get_by_username(username)
        if user is None or not user.check_password(password):
            flash('Incorrect username or password.', 'error')
            return render_template('login.html', prefill_username=username)

        if not user.is_active:
            flash('This account has been deactivated. Contact the Chief.', 'error')
            return render_template('login.html', prefill_username=username)

        try:
            from .utils import get_readonly_connector
            conn = get_readonly_connector()
            is_auth = (
                conn.check_authorization(user.eth_address)
                or conn.is_judge(user.eth_address)
                or (user.eth_address.lower() == conn.get_chief().lower())
            )
            if not is_auth:
                flash('Access Denied: Your on-chain investigator status is suspended or revoked.', 'error')
                return render_template('login.html', prefill_username=username)
        except Exception:
            pass

        login_user(user)
        next_page = request.args.get('next')
        return redirect(next_page or url_for('portal.dashboard'))

    return render_template('login.html', prefill_username='')


@bp.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    """
    Self-service ONLY to the extent of raising the request. No password is
    changed here - that happens when the correct approver (their own
    Department Admin, or the Chief) resolves it from the admin panel. This
    intentionally never asks security questions or emails anything; it's a
    small institution, the approver knows who's asking.
    """
    submitted = False
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        user = PortalUser.get_by_username(username)
        if user:
            PasswordResetRequest.create(user.id)
        # Always show the same confirmation regardless of whether the
        # username existed, so this can't be used to enumerate accounts.
        submitted = True

    return render_template('forgot_password.html', submitted=submitted)


@bp.route('/logout', methods=['GET', 'POST'])
@login_required
def logout():
    logout_user()
    flash('You have been signed out.', 'info')
    return redirect(url_for('auth.login'))


@bp.route('/change-password', methods=['GET', 'POST'])
@login_required
def change_password():
    forced = current_user.must_change_password

    if request.method == 'POST':
        current_pw = request.form.get('current_password', '')
        new_pw = request.form.get('new_password', '')
        confirm_pw = request.form.get('confirm_password', '')

        # Skip the current-password check ONLY when this is a forced
        # change from a temp password - they just proved possession of it
        # by logging in this session. A voluntary change always requires
        # re-entering the current password.
        if not forced and not current_user.check_password(current_pw):
            flash('Current password is incorrect.', 'error')
            return render_template('change_password.html', forced=forced)

        if len(new_pw) < 8:
            flash('New password must be at least 8 characters.', 'error')
            return render_template('change_password.html', forced=forced)

        if new_pw != confirm_pw:
            flash('New passwords do not match.', 'error')
            return render_template('change_password.html', forced=forced)

        if new_pw == current_pw:
            flash('New password must be different from your current one.', 'error')
            return render_template('change_password.html', forced=forced)

        current_user.set_password(new_pw, force_change=False)
        flash('Password updated.', 'success')
        return redirect(url_for('portal.dashboard'))

    return render_template('change_password.html', forced=forced)
