"""
admin.py - Chief / Department Admin / Guardian panel.

Every write action here goes through the SAME on-chain functions as
cli.py (whitelist_investigator / whitelist_investigator_by_admin /
suspend*/reinstate* / propose_chief_rotation / approve_chief_rotation /
etc.) - this page is a UI on top of connector.py, not a parallel
permission system. If someone's capabilities are wrong, the contract's
own modifiers reject the transaction exactly as they would from the CLI;
get_capabilities() / this file's own gates only decide what this page
SHOWS, never what it allows.
"""

from pathlib import Path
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

    # Panel is open to: the Chief, any Department Admin, the Chief
    # Justice, and any Guardian (Guardians are usually Dept Admins or the
    # Chief Justice already, but this covers the general case cleanly).
    # Previously this excluded the Chief Justice entirely, since they
    # have no admin_department - fixed.
    if not (caps['is_chief'] or caps['admin_department'] or caps.get('is_guardian') or caps.get('is_chief_justice')):
        flash('The admin panel is only available to the Chief, a Department Admin, or a Guardian.', 'error')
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

    # Live proposal state, so the template can show who's proposed and
    # how many approvals exist, instead of guardians voting blind.
    proposal_status = None
    if caps['is_chief'] or caps.get('is_guardian') or caps.get('is_chief_justice'):
        try:
            proposal_status = connector.get_chief_proposal_status()
        except Exception:
            proposal_status = None

    return render_template(
        'admin_panel.html',
        caps=caps,
        pending_resets=pending_resets,
        proposal_status=proposal_status,
    )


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
                fund_receipt = connector.fund_account(address, amount_ether=amt)
                if fund_receipt.status:
                    fund_note = f' Funded with {fund_amount} ETH.'
                else:
                    fund_note = f' Funding transaction failed: {fund_receipt.revert_reason or "unknown reason"}.'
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
                admin_note = f' Also appointed as {department} Department Admin and enrolled as Guardian.'
                try:
                    connector.add_guardian(address)
                except Exception:
                    pass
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
        try:
            target_user = None
            if hasattr(PortalUser, 'get_by_address'):
                target_user = PortalUser.get_by_address(address)
            if not target_user:
                from .models import get_db
                conn = get_db()
                row = conn.execute(
                    'SELECT id FROM portal_users WHERE LOWER(eth_address) = LOWER(?)', (address,)
                ).fetchone()
                if row:
                    target_user = PortalUser.get_by_id(row['id'])
            if target_user:
                target_user.set_active(False)
        except Exception:
            pass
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
        try:
            target_user = None
            if hasattr(PortalUser, 'get_by_address'):
                target_user = PortalUser.get_by_address(address)
            if not target_user:
                from .models import get_db
                conn = get_db()
                row = conn.execute(
                    'SELECT id FROM portal_users WHERE LOWER(eth_address) = LOWER(?)', (address,)
                ).fetchone()
                if row:
                    target_user = PortalUser.get_by_id(row['id'])
            if target_user:
                target_user.set_active(True)
        except Exception:
            pass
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
        try:
            connector.add_guardian(address)
        except Exception:
            pass
        flash(f'Appointed as {department} Department Admin and enrolled as Guardian.', 'success')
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
        receipt = connector.whitelist_judge(address, name or badge)
        try:
            connector.whitelist_investigator(
                address,
                name or badge or 'Judge',
                'Judiciary',
                badge or 'JUDGE'
            )
        except Exception:
            pass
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
                fund_receipt = connector.fund_account(address, amount_ether=amt)
                if fund_receipt.status:
                    fund_note = f' Funded with {fund_amount} ETH.'
                else:
                    fund_note = f' Funding transaction failed: {fund_receipt.revert_reason or "unknown reason"}.'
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

    bl_path = Path('data/blacklisted_addresses.json')
    if bl_path.exists():
        try:
            import json
            if address.lower() in [b.lower() for b in json.loads(bl_path.read_text())]:
                flash('Security Violation: Address belongs to a permanently decommissioned Chief and cannot be re-registered.', 'error')
                return redirect(url_for('admin.panel'))
        except Exception:
            pass

    if not address:
        flash('Address is required.', 'error')
        return redirect(url_for('admin.panel'))

    try:
        connector = get_connector_for_user(current_user)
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
    """Chief-only. Enter an address directly (see PROJECT_STATUS notes on
    adding a get_all_judges() view if a dropdown becomes worth the gas)."""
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
        try:
            connector.add_guardian(address)
        except Exception:
            pass
        flash('Chief Justice appointed and enrolled as Guardian.', 'success')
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


@bp.route('/resign-chief', methods=['POST'])
@login_required
def resign_chief():
    """
    Chief-only voluntary abdication. Strictly gated on the LIVE on-chain
    chief (never a cached/portal role_label), because this is the single
    most irreversible action in the system - executing it as the wrong
    person permanently blacklists the wrong address.
    """
    import json
    from flask_login import logout_user

    connector = get_connector_for_user(current_user)
    try:
        onchain_chief = connector.get_chief().lower()
    except Exception:
        onchain_chief = ''

    if onchain_chief != (current_user.eth_address or '').lower():
        flash('Security Violation: Only the reigning on-chain Chief may execute resignation.', 'error')
        return redirect(url_for('admin.panel'))

    successor = request.form.get('successor_address', '').strip()
    statement = request.form.get('resignation_statement', '').strip()

    if not successor or not statement:
        flash('Successor address and official declaration are required.', 'error')
        return redirect(url_for('admin.panel'))

    try:
        succ_checksum = connector._w3.to_checksum_address(successor)

        if not connector.check_authorization(succ_checksum) and not connector.is_judge(succ_checksum):
            flash(f'Succession Denied: Address {succ_checksum} is not a whitelisted judicial official.', 'error')
            return redirect(url_for('admin.panel'))

        bl_file = Path('data/blacklisted_addresses.json')
        if bl_file.exists():
            bl = [a.lower() for a in json.loads(bl_file.read_text())]
            if succ_checksum.lower() in bl:
                flash('Succession Denied: Successor address is permanently blacklisted.', 'error')
                return redirect(url_for('admin.panel'))

        receipt = connector.transfer_chief(succ_checksum)
        if not receipt.status:
            flash(f'On-chain transfer failed: {receipt.revert_reason or "Reverted"}', 'error')
            return redirect(url_for('admin.panel'))

        bl_file.parent.mkdir(parents=True, exist_ok=True)
        bl_list = []
        if bl_file.exists():
            try:
                bl_list = json.loads(bl_file.read_text())
            except Exception:
                bl_list = []
        resigning_addr = current_user.eth_address
        if resigning_addr.lower() not in [x.lower() for x in bl_list]:
            bl_list.append(resigning_addr)
            bl_file.write_text(json.dumps(bl_list, indent=2))

        current_user.set_active(False)

        logout_user()
        flash(f'Voluntary resignation finalized. On-chain Chief authority conferred to {succ_checksum}. Your account and address have been permanently blacklisted.', 'success')
        return redirect(url_for('auth.login'))

    except Exception as e:
        flash(f'Resignation execution error: {e}', 'error')
        return redirect(url_for('admin.panel'))
