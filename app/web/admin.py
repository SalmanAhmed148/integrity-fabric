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
from web3 import Web3

from .models import PortalUser, PasswordResetRequest
from .utils import (
    get_connector_for_user, get_readonly_connector, get_capabilities,
    generate_temp_password, generate_new_identity, get_investigator_department,
    can_approve_reset_for,
)

bp = Blueprint('admin', __name__, url_prefix='/admin')


def _my_capabilities():
    connector = get_readonly_connector()
    return get_capabilities(connector, current_user.eth_address), connector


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

    if not Web3.is_address(address):
        flash(f'Invalid Ethereum address format: "{address}". Must be 0x followed by 40 hex characters.', 'error')
        return redirect(url_for('admin.panel'))

    address = Web3.to_checksum_address(address)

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

    # Create the user in the portal DB only AFTER on-chain confirmation succeeds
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

    # A freshly generated address has 0 ETH and can't pay gas for its own
    # first transaction - fund it now if an amount was given, using the
    # SAME connector/signer that just whitelisted it.
    fund_note = ''
    if fund_amount:
        try:
            fund_receipt = connector.fund_account(address, amount_ether=float(fund_amount))
            if fund_receipt.status:
                fund_note = f' Funded with {fund_amount} ETH.'
            else:
                fund_note = ' Funding transaction failed - fund manually from the panel below.'
        except Exception as e:
            fund_note = f' Funding failed ({e}) - fund manually from the panel below.'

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
    """Chief-only: send ETH to any address - mainly for bootstrapping a
    Department Admin's OWN account when they themselves were provisioned
    with a fresh zero-balance identity."""
    caps, _ = _my_capabilities()
    if not caps['is_chief']:
        flash('Only the Chief can send funds directly.', 'error')
        return redirect(url_for('admin.panel'))

    address = request.form.get('fund_address', '').strip()
    amount = request.form.get('fund_only_amount', '').strip()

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
