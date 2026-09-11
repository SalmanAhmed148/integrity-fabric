"""
admin.py - Chief / Department Admin panel.

Every write action here goes through the SAME on-chain functions as
cli.py (whitelist_investigator / whitelist_investigator_by_admin /
suspend*/reinstate*) - this page is a UI on top of connector.py, not a
parallel permission system. If someone's capabilities are wrong, the
contract's own modifiers reject the transaction exactly as they would
from the CLI; get_capabilities() below only decides what this page
SHOWS, never what it allows.
"""

from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_required, current_user

from .models import PortalUser, PasswordResetRequest
from .utils import (
    get_connector_for_user, get_readonly_connector, get_capabilities,
    generate_temp_password, generate_new_identity, get_investigator_department,
    can_approve_reset_for,
)

bp = Blueprint('admin', __name__, url_prefix='/admin')


def _my_capabilities():
    """
    Reuses the same per-request cache the nav context processor
    populates (see app/web/__init__.py) so visiting the Admin Panel
    itself doesn't trigger the capability check twice.
    """
    from flask import g
    connector = get_readonly_connector()
    if hasattr(g, '_nav_caps'):
        return g._nav_caps, connector
    caps = get_capabilities(connector, current_user.eth_address)
    g._nav_caps = caps
    return caps, connector


@bp.route('/')
@login_required
def panel():
    caps, connector = _my_capabilities()

    if not (caps['is_chief'] or caps['admin_department']):
        flash('The admin panel is only available to the Chief or a Department Admin.', 'error')
        return redirect(url_for('portal.dashboard'))

    pending_resets = []
    for row in PasswordResetRequest.list_pending():
        target_dept = get_investigator_department(connector, row['eth_address'])
        target_is_judge = False
        try:
            target_is_judge = connector.is_judge(row['eth_address'])
        except Exception:
            pass
        if can_approve_reset_for(caps, target_dept, target_is_judge):
            pending_resets.append(row)

    return render_template('admin_panel.html', caps=caps, pending_resets=pending_resets)


@bp.route('/whitelist', methods=['POST'])
@login_required
def whitelist():
    caps, _ = _my_capabilities()
    if not (caps['is_chief'] or caps['admin_department']):
        flash('Not authorized.', 'error')
        return redirect(url_for('portal.dashboard'))

    identity_mode = request.form.get('identity_mode', 'generate')
    name = request.form.get('name', '').strip()
    role = request.form.get('role', '').strip()
    badge = request.form.get('badge', '').strip()
    department = request.form.get('department', 'None')
    also_appoint_admin = request.form.get('also_appoint_admin') == 'on'
    username = request.form.get('username', '').strip()
    fund_amount = request.form.get('fund_amount', '').strip()

    if not all([name, role, badge, username]):
        flash('Name, role, badge, and username are all required.', 'error')
        return redirect(url_for('admin.panel'))

    if PortalUser.get_by_username(username):
        flash(f'Username "{username}" is already taken - choose another.', 'error')
        return redirect(url_for('admin.panel'))

    # Resolve the identity: either generate a brand-new keypair/keystore
    # on the spot, or use an address/keystore that already exists (e.g.
    # from before the portal existed, or generated via geth manually).
    generated_passphrase_file = None
    if identity_mode == 'generate':
        try:
            identity = generate_new_identity(username)
        except Exception as e:
            flash(f'Could not generate a new identity: {e}', 'error')
            return redirect(url_for('admin.panel'))
        address = identity['address']
        keystore_dir = identity['keystore_dir']
        generated_passphrase_file = identity['passphrase_file']
    else:
        address = request.form.get('address', '').strip()
        keystore_dir = request.form.get('keystore_dir', '').strip()
        if not address or not keystore_dir:
            flash('Address and keystore directory are required when using an existing identity.', 'error')
            return redirect(url_for('admin.panel'))

    try:
        connector = get_connector_for_user(current_user)
        if caps['is_chief']:
            receipt = connector.whitelist_investigator_with_department(
                address, name, role, badge, department
            )
        else:
            receipt = connector.whitelist_investigator_by_admin(address, name, role, badge)
    except Exception as e:
        flash(f'Whitelist failed: {e}', 'error')
        return redirect(url_for('admin.panel'))

    if not receipt.status:
        flash(f'Whitelist failed on-chain: {receipt.revert_reason or "unknown reason"}', 'error')
        return redirect(url_for('admin.panel'))

    if role in ('Court Registrar', 'Registrar'):
        try:
            connector.whitelist_judge(address, 'Court Registrar Office')
        except Exception:
            pass

    # A freshly generated address has 0 ETH and can't pay gas for its own
    # first transaction - fund it directly from the master node faucet.
    fund_note = ''
    if fund_amount:
        try:
            amt = float(fund_amount)
            if amt > 0:
                w3 = getattr(connector, 'w3', getattr(connector, '_w3', None))
                faucet = connector.w3.eth.accounts[0] if hasattr(connector, 'w3') else connector._w3.eth.accounts[0]
                tx_hash = w3.eth.send_transaction({
                    'from': faucet,
                    'to': address,
                    'value': w3.to_wei(amt, 'ether')
                })
                w3.eth.wait_for_transaction_receipt(tx_hash)
                fund_note = f' Funded with {fund_amount} ETH.'
        except Exception as e:
            flash(f'User created, but auto-funding failed: {e}', 'warning')

    # "Whitelisted with department X" only TAGS the person - it does NOT
    # grant Department Admin capability. That is a separate on-chain call
    # (appointDepartmentAdmin), which is easy to forget as a second step,
    # so it's offered here as one checkbox instead of two disconnected
    # actions in two different panel sections.
    admin_note = ''
    if also_appoint_admin and caps['is_chief'] and department in ('Police', 'ForensicLab'):
        try:
            admin_receipt = connector.appoint_department_admin(address, department)
            if admin_receipt.status:
                admin_note = f' Also appointed as {department} Department Admin.'
            else:
                admin_note = f' Department Admin appointment failed: {admin_receipt.revert_reason or "unknown reason"} - use the Appoint Department Admin form below.'
        except Exception as e:
            admin_note = f' Department Admin appointment failed ({e}) - use the form below.'

    temp_password = generate_temp_password()
    PortalUser.create(
        username=username,
        password=temp_password,
        full_name=name,
        eth_address=address,
        keystore_dir=keystore_dir,
        role_label=role,
        passphrase_file=generated_passphrase_file,
        must_change_password=True,
    )

    flash(f'CREDENTIALS::{username}::{temp_password}::{address}', 'credentials')
    flash(f'{name} whitelisted on-chain and portal login created.{fund_note}{admin_note}', 'success')
    return redirect(url_for('admin.panel'))


@bp.route('/suspend', methods=['POST'])
@login_required
def suspend():
    caps, _ = _my_capabilities()
    address = request.form.get('address', '').strip()

    try:
        connector = get_connector_for_user(current_user)
        if caps['is_chief']:
            receipt = connector.suspend_investigator(address)
        elif caps['admin_department']:
            receipt = connector.suspend_investigator_by_admin(address)
        else:
            flash('Not authorized.', 'error')
            return redirect(url_for('portal.dashboard'))
    except Exception as e:
        flash(f'Suspend failed: {e}', 'error')
        return redirect(url_for('admin.panel'))

    if receipt.status:
        target_user = PortalUser.get_by_address(address) if hasattr(PortalUser, 'get_by_address') else None
        if not target_user:
            # Fallback lookup if get_by_address is not defined on PortalUser model
            from .models import get_db
            conn = get_db()
            row = conn.execute('SELECT id FROM portal_users WHERE LOWER(eth_address) = LOWER(?)', (address,)).fetchone()
            if row:
                target_user = PortalUser.get_by_id(row['id'])
        if target_user:
            target_user.set_active(False)
        flash('Investigator suspended.', 'success')
    else:
        flash(f'Suspend failed: {receipt.revert_reason or "unknown reason"}', 'error')
    return redirect(url_for('admin.panel'))


@bp.route('/reinstate', methods=['POST'])
@login_required
def reinstate():
    caps, _ = _my_capabilities()
    address = request.form.get('address', '').strip()

    try:
        connector = get_connector_for_user(current_user)
        if caps['is_chief']:
            receipt = connector.reinstate_investigator(address)
        elif caps['admin_department']:
            receipt = connector.reinstate_investigator_by_admin(address)
        else:
            flash('Not authorized.', 'error')
            return redirect(url_for('portal.dashboard'))
    except Exception as e:
        flash(f'Reinstate failed: {e}', 'error')
        return redirect(url_for('admin.panel'))

    if receipt.status:
        target_user = PortalUser.get_by_address(address) if hasattr(PortalUser, 'get_by_address') else None
        if not target_user:
            # Fallback lookup if get_by_address is not defined on PortalUser model
            from .models import get_db
            conn = get_db()
            row = conn.execute('SELECT id FROM portal_users WHERE LOWER(eth_address) = LOWER(?)', (address,)).fetchone()
            if row:
                target_user = PortalUser.get_by_id(row['id'])
        if target_user:
            target_user.set_active(True)
        flash('Investigator reinstated.', 'success')
    else:
        flash(f'Reinstate failed: {receipt.revert_reason or "unknown reason"}', 'error')
    return redirect(url_for('admin.panel'))


@bp.route('/appoint-admin', methods=['POST'])
@login_required
def appoint_admin():
    """Chief-only: designate a Department Admin among already-whitelisted investigators."""
    caps, _ = _my_capabilities()
    if not caps['is_chief']:
        flash('Only the Chief can appoint Department Admins.', 'error')
        return redirect(url_for('admin.panel'))

    address = request.form.get('address', '').strip()
    department = request.form.get('department', '').strip()

    try:
        connector = get_connector_for_user(current_user)
        receipt = connector.appoint_department_admin(address, department)
    except Exception as e:
        flash(f'Appointment failed: {e}', 'error')
        return redirect(url_for('admin.panel'))

    if receipt.status:
        flash(f'Appointed as {department} Department Admin.', 'success')
    else:
        flash(f'Appointment failed: {receipt.revert_reason or "unknown reason"}', 'error')
    return redirect(url_for('admin.panel'))


@bp.route('/fund', methods=['POST'])
@login_required
def fund():
    """Chief & Dept Admin: send ETH to any address."""
    caps, _ = _my_capabilities()
    if not (caps['is_chief'] or caps['admin_department']):
        flash('Not authorized to send funds.', 'error')
        return redirect(url_for('admin.panel'))

    address = request.form.get('fund_address', '').strip()
    amount = request.form.get('fund_amount', '').strip()

    if not address or not amount:
        flash('Address and amount are required.', 'error')
        return redirect(url_for('admin.panel'))

    try:
        connector = get_connector_for_user(current_user)
        receipt = connector.fund_account(address, amount_ether=float(amount))
    except Exception as e:
        flash(f'Funding failed: {e}', 'error')
        return redirect(url_for('admin.panel'))

    if receipt.status:
        flash(f'Sent {amount} ETH to {address}.', 'success')
    else:
        flash(f'Funding failed: {receipt.revert_reason or "unknown reason"}', 'error')
    return redirect(url_for('admin.panel'))


@bp.route('/guardian/propose', methods=['POST'])
@login_required
def guardian_propose():
    new_chief = request.form.get('new_chief', '').strip()
    if not new_chief:
        flash('New Chief address is required.', 'error')
        return redirect(url_for('admin.panel'))

    try:
        connector = get_connector_for_user(current_user)
        receipt = connector.propose_chief_rotation(new_chief)
    except Exception as e:
        flash(f'Proposal failed: {e}', 'error')
        return redirect(url_for('admin.panel'))

    if receipt.status:
        flash(f'Chief rotation proposed for address {new_chief}.', 'success')
    else:
        flash(f'Proposal failed: {receipt.revert_reason or "unknown reason"}', 'error')
    return redirect(url_for('admin.panel'))


@bp.route('/guardian/approve', methods=['POST'])
@login_required
def guardian_approve():
    try:
        connector = get_connector_for_user(current_user)
        receipt = connector.approve_chief_rotation()
    except Exception as e:
        flash(f'Approval failed: {e}', 'error')
        return redirect(url_for('admin.panel'))

    if receipt.status:
        flash('Chief rotation proposal approved.', 'success')
    else:
        flash(f'Approval failed: {receipt.revert_reason or "unknown reason"}', 'error')
    return redirect(url_for('admin.panel'))


@bp.route('/guardian/cancel', methods=['POST'])
@login_required
def guardian_cancel():
    try:
        connector = get_connector_for_user(current_user)
        receipt = connector.cancel_chief_rotation_proposal()
    except Exception as e:
        flash(f'Cancellation failed: {e}', 'error')
        return redirect(url_for('admin.panel'))

    if receipt.status:
        flash('Chief rotation proposal cancelled.', 'success')
    else:
        flash(f'Cancellation failed: {receipt.revert_reason or "unknown reason"}', 'error')
    return redirect(url_for('admin.panel'))


@bp.route('/whitelist-judge', methods=['POST'])
@login_required
def whitelist_judge():
    """Chief-only: whitelist an address as a Judge, with the same
    auto-identity-generation + auto-provision-login flow as investigators."""
    caps, _ = _my_capabilities()
    if not caps['is_chief']:
        flash('Only the Chief can whitelist judges.', 'error')
        return redirect(url_for('admin.panel'))

    identity_mode = request.form.get('judge_identity_mode', 'generate')
    name = request.form.get('judge_name', '').strip()
    badge = request.form.get('judge_badge', '').strip()
    username = request.form.get('judge_username', '').strip()
    fund_amount = request.form.get('judge_fund_amount', '').strip()

    if not all([name, badge, username]):
        flash('Name, badge, and username are all required.', 'error')
        return redirect(url_for('admin.panel'))

    if PortalUser.get_by_username(username):
        flash(f'Username "{username}" is already taken - choose another.', 'error')
        return redirect(url_for('admin.panel'))

    generated_passphrase_file = None
    if identity_mode == 'generate':
        try:
            identity = generate_new_identity(username)
        except Exception as e:
            flash(f'Could not generate a new identity: {e}', 'error')
            return redirect(url_for('admin.panel'))
        address = identity['address']
        keystore_dir = identity['keystore_dir']
        generated_passphrase_file = identity['passphrase_file']
    else:
        address = request.form.get('judge_address', '').strip()
        keystore_dir = request.form.get('judge_keystore_dir', '').strip()
        generated_passphrase_file = request.form.get('judge_passphrase_file', '').strip() or None
        if not address or not keystore_dir:
            flash('Address and keystore directory are required when using an existing identity.', 'error')
            return redirect(url_for('admin.panel'))

    try:
        connector = get_connector_for_user(current_user)
        # NOTE: verify this matches your actual connector.py signature -
        # written to match the convention of whitelist_investigator_with_department(),
        # adjust if your whitelistJudge() wrapper takes different args.
        receipt = connector.whitelist_judge(address, badge)
    except Exception as e:
        flash(f'Whitelisting judge failed: {e}', 'error')
        return redirect(url_for('admin.panel'))

    if not receipt.status:
        flash(f'Whitelisting judge failed on-chain: {receipt.revert_reason or "unknown reason"}', 'error')
        return redirect(url_for('admin.panel'))

    fund_note = ''
    if fund_amount:
        try:
            amt = float(fund_amount)
            if amt > 0:
                w3 = getattr(connector, 'w3', getattr(connector, '_w3', None))
                faucet = connector.w3.eth.accounts[0] if hasattr(connector, 'w3') else connector._w3.eth.accounts[0]
                tx_hash = w3.eth.send_transaction({
                    'from': faucet,
                    'to': address,
                    'value': w3.to_wei(amt, 'ether')
                })
                w3.eth.wait_for_transaction_receipt(tx_hash)
                fund_note = f' Funded with {fund_amount} ETH.'
        except Exception as e:
            flash(f'User created, but auto-funding failed: {e}', 'warning')

    temp_password = generate_temp_password()
    PortalUser.create(
        username=username,
        password=temp_password,
        full_name=name,
        eth_address=address,
        keystore_dir=keystore_dir,
        role_label='Judge',
        passphrase_file=generated_passphrase_file,
        must_change_password=True,
    )

    flash(f'CREDENTIALS::{username}::{temp_password}::{address}', 'credentials')
    flash(f'{name} whitelisted as Judge and portal login created.{fund_note}', 'success')
    return redirect(url_for('admin.panel'))


@bp.route('/judge/remove', methods=['POST'])
@login_required
def remove_judge():
    caps, _ = _my_capabilities()
    if not caps['is_chief']:
        flash('Only the Chief can remove judges.', 'error')
        return redirect(url_for('admin.panel'))

    address = request.form.get('remove_judge_address', '').strip()
    if not address:
        flash('Address is required.', 'error')
        return redirect(url_for('admin.panel'))

    try:
        connector = get_connector_for_user(current_user)
        # NOTE: verify this method name against connector.py - adjust if
        # your wrapper is named suspend_judge/reinstate_judge instead.
        receipt = connector.remove_judge(address)
    except Exception as e:
        flash(f'Removing judge failed: {e}', 'error')
        return redirect(url_for('admin.panel'))

    if receipt.status:
        flash('Judge removed.', 'success')
    else:
        flash(f'Removing judge failed: {receipt.revert_reason or "unknown reason"}', 'error')
    return redirect(url_for('admin.panel'))


@bp.route('/appoint-chief-justice', methods=['POST'])
@login_required
def appoint_chief_justice():
    """Chief-only. NOTE: the panel lets you type any address here rather
    than picking from a dropdown of whitelisted judges, because
    enumerating all judges would need a connector method (e.g.
    get_all_judges()) that may not exist if the contract only stores
    isJudge as a mapping rather than an array - tell me if you do have
    such a method and I'll wire up a proper dropdown."""
    caps, _ = _my_capabilities()
    if not caps['is_chief']:
        flash('Only the Chief can appoint the Chief Justice.', 'error')
        return redirect(url_for('admin.panel'))

    address = request.form.get('chief_justice_address', '').strip()
    if not address:
        flash('Address is required.', 'error')
        return redirect(url_for('admin.panel'))

    try:
        connector = get_connector_for_user(current_user)
        receipt = connector.appoint_chief_justice(address)
    except Exception as e:
        flash(f'Appointment failed: {e}', 'error')
        return redirect(url_for('admin.panel'))

    if receipt.status:
        flash('Chief Justice appointed.', 'success')
    else:
        flash(f'Appointment failed: {receipt.revert_reason or "unknown reason"}', 'error')
    return redirect(url_for('admin.panel'))


@bp.route('/reset/<int:request_id>/approve', methods=['POST'])
@login_required
def approve_reset(request_id):
    caps, connector = _my_capabilities()

    pending = [r for r in PasswordResetRequest.list_pending() if r['request_id'] == request_id]
    if not pending:
        flash('Request not found or already resolved.', 'error')
        return redirect(url_for('admin.panel'))
    row = pending[0]

    target_dept = get_investigator_department(connector, row['eth_address'])
    target_is_judge = False
    try:
        target_is_judge = connector.is_judge(row['eth_address'])
    except Exception:
        pass

    if not can_approve_reset_for(caps, target_dept, target_is_judge):
        flash('You are not the correct approver for this request.', 'error')
        return redirect(url_for('admin.panel'))

    new_password = generate_temp_password()
    user = PasswordResetRequest.resolve(request_id, current_user.username, new_password)

    flash(f'CREDENTIALS::{user.username}::{new_password}', 'credentials')
    flash(f'Password reset for {user.full_name}.', 'success')
    return redirect(url_for('admin.panel'))
