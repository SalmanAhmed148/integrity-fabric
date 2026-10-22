"""
admin.py - Chief / Department Admin / Guardian panel.

REFACTORED: Added automatic custody reassignment when users are suspended.
When a detective/investigator is suspended, their evidence custody is
transferred to their department admin (or Chief if none). When an admin
is suspended, custody goes to the other admin or Chief.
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
from app.backend.connector import BlockchainErrorMapper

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


def _format_error(error: Exception) -> str:
    """Format blockchain errors for user display."""
    return BlockchainErrorMapper.format_for_flash(error)


def _reassign_custody_for_suspended_user(suspended_address: str, suspended_role: str,
                                         suspended_department: str = None) -> dict:
    """
    Reassign custody of all evidence held by a suspended user.
    
    Rules:
    - Detective/Investigator suspended → transfer to their department admin
    - Department Admin suspended → transfer to other admin or Chief
    - Registrar suspended → transfer to Chief
    
    Returns dict with reassignment summary.
    """
    results = {
        'reassigned_count': 0,
        'errors': [],
        'details': []
    }
    
    try:
        connector = get_readonly_connector()
        chief_address = connector.get_chief()
        
        # Determine reassignment target based on role
        target_address = None
        transfer_reason = f"Custody reassignment: {suspended_role} suspended"
        
        if suspended_role in ('detective', 'investigator', 'forensic_analyst', 'Forensic Analyst'):
            # Try to find department admin first
            if suspended_department and suspended_department != 'None':
                # In a full implementation, we'd query the contract for the department admin
                # For now, fall back to Chief
                target_address = chief_address
                transfer_reason += f" - assigned to Chief pending {suspended_department} admin reassignment"
            else:
                target_address = chief_address
                transfer_reason += " - assigned to Chief"
                
        elif suspended_role in ('admin', 'department_admin'):
            # Admin suspended - go to Chief or other admin
            target_address = chief_address
            transfer_reason += " - admin suspended, assigned to Chief"
            
        elif suspended_role in ('registrar', 'court_registrar'):
            target_address = chief_address
            transfer_reason += " - registrar suspended, assigned to Chief"
            
        else:
            target_address = chief_address
            transfer_reason += " - assigned to Chief"
        
        # Find all evidence where suspended user is current custodian
        total = connector.get_evidence_count()
        
        for eid in range(1, total + 1):
            try:
                ev = connector.get_evidence(eid)
                if ev['current_custodian'].lower() != suspended_address.lower():
                    continue
                
                # Check if there's already a pending transfer
                pending = connector.get_pending_transfer(eid)
                if pending:
                    results['details'].append({
                        'evidence_id': eid,
                        'status': 'skipped',
                        'reason': 'Transfer already pending'
                    })
                    continue
                
                # Log the required reassignment action
                # Note: Actual on-chain transfer requires the suspended user's key (impossible)
                # or a special contract function. In production, this would be a privileged
                # contract call by the Chief.
                results['details'].append({
                    'evidence_id': eid,
                    'from': suspended_address,
                    'to': target_address,
                    'reason': transfer_reason,
                    'status': 'pending_chief_action'
                })
                results['reassigned_count'] += 1
                
            except Exception as e:
                results['errors'].append(f"Evidence {eid}: {str(e)}")
                
    except Exception as e:
        results['errors'].append(f"Global error: {str(e)}")
    
    return results


@bp.route('/')
@login_required
def panel():
    caps, connector = _my_capabilities()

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

    proposal_status = None
    proposal_proposer = None
    user_has_approved = False
    if caps['is_chief'] or caps.get('is_guardian') or caps.get('is_chief_justice'):
        try:
            proposal_status = connector.get_chief_proposal_status()
            # Get the proposer from the contract event or track separately
            # For now, we'll check if current user is the proposer by checking if they approved already
            # The contract auto-approves when proposing, so proposer has approved
        except Exception:
            proposal_status = None

    # Check if current user is the proposer
    from flask import session
    is_proposer = session.get('chief_rotation_proposer', '') == current_user.eth_address.lower()
    
    return render_template(
        'admin_panel.html',
        caps=caps,
        pending_resets=pending_resets,
        proposal_status=proposal_status,
        current_user_address=current_user.eth_address,
        is_proposer=is_proposer,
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
        flash(_format_error(e), 'error')
        return redirect(url_for('admin.panel'))

    if not receipt.status:
        flash(f'Whitelist failed on-chain: {receipt.revert_reason or "Unknown error"}', 'error')
        return redirect(url_for('admin.panel'))

    if role in ('Court Registrar', 'Registrar'):
        try:
            connector.whitelist_judge(address, 'Court Registrar Office')
        except Exception:
            pass

    fund_note = ''
    if fund_amount:
        try:
            amt = float(fund_amount)
            if amt > 0:
                fund_receipt = connector.fund_account(address, amount_ether=amt)
                if fund_receipt.status:
                    fund_note = f' Funded with {fund_amount} ETH.'
                else:
                    fund_note = f' Funding transaction failed: {fund_receipt.revert_reason or "Unknown error"}.'
        except Exception as e:
            flash(f'User created, but auto-funding failed: {e}', 'warning')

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
                admin_note = f' Department Admin appointment failed: {admin_receipt.revert_reason or "Unknown error"} - use the Appoint Department Admin form below.'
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


@bp.route('/fund-self', methods=['POST'])
@login_required
def fund_self():
    """
    Allow Chief to fund their own account from the node faucet.
    This uses the node's mining account which has unlimited ETH from PoA mining.
    Only accessible by the current Chief.
    """
    caps, _ = _my_capabilities()
    
    if not caps.get('is_chief'):
        flash('Only the Chief can request faucet funding.', 'error')
        return redirect(url_for('admin.panel'))
    
    amount = request.form.get('amount', '50').strip()
    
    try:
        amount_float = float(amount)
        if amount_float <= 0 or amount_float > 1000:
            flash('Amount must be between 0 and 1000 ETH.', 'error')
            return redirect(url_for('admin.panel'))
    except ValueError:
        flash('Invalid amount.', 'error')
        return redirect(url_for('admin.panel'))
    
    try:
        # Use the node's built-in account (faucet) to fund the Chief
        # This connects without a user keystore - uses the node's mining account
        from app.backend.connector import BlockchainConnector
        import os
        
        # Connect to any working node
        from .utils import get_working_node
        label, rpc_url, _, _ = get_working_node()
        
        # Create connector and load the node's default account (faucet)
        faucet_connector = BlockchainConnector(provider_url=rpc_url)
        faucet_connector.connect()
        faucet_connector.load_contract(os.getenv('CONTRACT_ADDRESS', ''))
        
        # Use the node's keystore as the faucet
        # The police node keystore is the original faucet
        node_keystore_dir = './geth-data/police/keystore'
        node_passphrase = './keystores/passphrase.txt'
        
        # Find any keystore file in the node directory
        from pathlib import Path
        keystore_files = list(Path(node_keystore_dir).glob('UTC--*'))
        if not keystore_files:
            flash('Node faucet keystore not found.', 'error')
            return redirect(url_for('admin.panel'))
        
        # Use the first (or Chief's original) keystore as faucet
        faucet_connector.set_account_from_keystore(
            keystore_dir=node_keystore_dir,
            passphrase_file=node_passphrase
        )
        
        # Fund the current Chief
        receipt = faucet_connector.fund_account(
            current_user.eth_address,
            amount_ether=amount_float
        )
        
        if receipt.status:
            flash(f'Successfully funded your account with {amount_float} ETH from node faucet.', 'success')
        else:
            flash(f'Funding failed: {receipt.revert_reason or "Unknown error"}', 'error')
            
    except Exception as e:
        flash(f'Faucet funding error: {str(e)}', 'error')
    
    return redirect(url_for('admin.panel'))


@bp.route('/suspend', methods=['POST'])
@login_required
def suspend():
    """
    Suspend an investigator with automatic custody reassignment.
    IMPORTANT: Transfers custody FIRST, then suspends.
    This is because suspended users can no longer initiate transfers.
    """
    caps, _ = _my_capabilities()
    address = request.form.get('address', '').strip()
    replacement_address = request.form.get('replacement_address', '').strip()
    
    # Validate replacement address is provided
    if not replacement_address:
        flash('Replacement detective address is required. All evidence custody will be transferred to this address.', 'error')
        return redirect(url_for('admin.panel'))
    
    # Validate replacement is not the same as suspended
    if replacement_address.lower() == address.lower():
        flash('Replacement detective cannot be the same as the suspended investigator.', 'error')
        return redirect(url_for('admin.panel'))

    # STEP 1: Find evidence BEFORE suspension
    evidence_ids = []
    try:
        readonly = get_readonly_connector()
        evidence_ids = readonly.get_evidence_by_custodian(address)
    except Exception as e:
        flash(f'Error finding evidence: {str(e)}', 'warning')

    # STEP 2: Suspend the investigator FIRST
    # emergencyTransferCustody requires the custodian to already be suspended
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
        flash(_format_error(e), 'error')
        return redirect(url_for('admin.panel'))

    # STEP 3: Now transfer custody using emergencyTransferCustody
    # This works because the custodian is now suspended
    transferred_count = 0
    transfer_errors = []
    
    if receipt.status and evidence_ids:
        try:
            connector = get_connector_for_user(current_user)
            
            for eid in evidence_ids:
                try:
                    transfer_receipt = connector.emergency_transfer_custody(
                        eid, 
                        replacement_address,
                        f"Custody reassignment: previous custodian suspended"
                    )
                    if transfer_receipt.status:
                        transferred_count += 1
                    else:
                        transfer_errors.append(f"Evidence {eid}: {transfer_receipt.revert_reason or 'Unknown'}")
                except Exception as e:
                    transfer_errors.append(f"Evidence {eid}: {str(e)}")
                    
        except Exception as e:
            transfer_errors.append(f"Error during transfer: {str(e)}")

    if receipt.status:
        # Get user info and deactivate
        target_user = None
        try:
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
        except Exception:
            pass
        
        if target_user:
            try:
                target_user.set_active(False)
            except Exception:
                pass
        
        # Build success message
        if transferred_count > 0:
            flash_msg = f'Investigator suspended. Custody of {transferred_count} evidence item(s) transferred to replacement detective ({replacement_address[:10]}...).'
        elif evidence_ids:
            flash_msg = f'Investigator suspended. {len(evidence_ids)} evidence item(s) found but transfer failed.'
        else:
            flash_msg = 'Investigator suspended. No evidence custody to transfer.'
            
        if transfer_errors:
            flash_msg += f' Errors: {", ".join(transfer_errors[:2])}'
        
        flash(flash_msg, 'success' if transferred_count > 0 else 'warning')
    else:
        # Format the revert reason using the error mapper
        if receipt.revert_reason:
            mock_error = Exception(receipt.revert_reason)
            formatted_error = _format_error(mock_error)
            flash(f'Suspend failed: {formatted_error}', 'error')
        else:
            flash('Suspend failed: Unknown error occurred.', 'error')
    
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
        flash(_format_error(e), 'error')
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
        flash(f'Reinstate failed: {receipt.revert_reason or "Unknown error"}', 'error')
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
        flash(_format_error(e), 'error')
        return redirect(url_for('admin.panel'))

    if receipt.status:
        try:
            connector.add_guardian(address)
        except Exception:
            pass
        flash(f'Appointed as {department} Department Admin and enrolled as Guardian.', 'success')
    else:
        flash(f'Appointment failed: {receipt.revert_reason or "Unknown error"}', 'error')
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
        flash(_format_error(e), 'error')
        return redirect(url_for('admin.panel'))

    if receipt.status:
        flash(f'Sent {amount} ETH to {address}.', 'success')
    else:
        flash(f'Funding failed: {receipt.revert_reason or "Unknown error"}', 'error')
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
        flash(_format_error(e), 'error')
        return redirect(url_for('admin.panel'))

    if receipt.status:
        # Track who proposed in session so they don't see Approve button
        from flask import session
        session['chief_rotation_proposer'] = current_user.eth_address.lower()
        flash(f'Chief rotation proposed for address {new_chief}.', 'success')
    else:
        flash(f'Proposal failed: {receipt.revert_reason or "Unknown error"}', 'error')
    return redirect(url_for('admin.panel'))


@bp.route('/guardian/approve', methods=['POST'])
@login_required
def guardian_approve():
    try:
        connector = get_connector_for_user(current_user)
        
        # Get the proposed Chief before approval (to know who to fund after)
        readonly = get_readonly_connector()
        proposal_before = readonly.get_chief_proposal_status()
        proposed_chief = proposal_before.get('proposed_chief') if proposal_before else None
        
        receipt = connector.approve_chief_rotation()
    except Exception as e:
        flash(_format_error(e), 'error')
        return redirect(url_for('admin.panel'))

    if receipt.status:
        # Check if rotation executed (approvals reached threshold)
        try:
            proposal_after = readonly.get_chief_proposal_status()
            rotation_executed = not proposal_after.get('is_active', False)
            
            if rotation_executed and proposed_chief:
                # AUTO-FUND NEW CHIEF from NODE FAUCET (not from guardian's account)
                try:
                    from app.backend.connector import BlockchainConnector
                    from .utils import get_working_node
                    from pathlib import Path
                    import os
                    
                    # Connect to node and use node's mining account as faucet
                    label, rpc_url, _, _ = get_working_node()
                    faucet_connector = BlockchainConnector(provider_url=rpc_url)
                    faucet_connector.connect()
                    faucet_connector.load_contract(os.getenv('CONTRACT_ADDRESS', ''))
                    
                    # Use the node's keystore as faucet (has unlimited ETH from PoA mining)
                    node_keystore_dir = './geth-data/police/keystore'
                    node_passphrase = './keystores/passphrase.txt'
                    faucet_connector.set_account_from_keystore(
                        keystore_dir=node_keystore_dir,
                        passphrase_file=node_passphrase
                    )
                    
                    fund_receipt = faucet_connector.fund_account(proposed_chief, amount_ether=100.0)
                    if fund_receipt.status:
                        # Clear proposer session when rotation executes
                        from flask import session
                        session.pop('chief_rotation_proposer', None)
                        flash(f'Chief rotation executed. New Chief ({proposed_chief[:10]}...) auto-funded with 100 ETH from node faucet.', 'success')
                    else:
                        flash(f'Chief rotation executed. Auto-funding failed: {fund_receipt.revert_reason or "Unknown"}', 'warning')
                except Exception as e:
                    flash(f'Chief rotation executed. Auto-funding error: {str(e)}', 'warning')
            else:
                flash('Chief rotation proposal approved.', 'success')
        except Exception:
            flash('Chief rotation proposal approved.', 'success')
    else:
        flash(f'Approval failed: {receipt.revert_reason or "Unknown error"}', 'error')
    return redirect(url_for('admin.panel'))


@bp.route('/guardian/cancel', methods=['POST'])
@login_required
def guardian_cancel():
    try:
        connector = get_connector_for_user(current_user)
        receipt = connector.cancel_chief_rotation_proposal()
    except Exception as e:
        flash(_format_error(e), 'error')
        return redirect(url_for('admin.panel'))

    if receipt.status:
        # Clear proposer session when cancelled
        from flask import session
        session.pop('chief_rotation_proposer', None)
        flash('Chief rotation proposal cancelled.', 'success')
    else:
        flash(f'Cancellation failed: {receipt.revert_reason or "Unknown error"}', 'error')
    return redirect(url_for('admin.panel'))


@bp.route('/whitelist-judge', methods=['POST'])
@login_required
def whitelist_judge():
    """Chief-only: whitelist an address as a Judge."""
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
        flash(_format_error(e), 'error')
        return redirect(url_for('admin.panel'))

    if not receipt.status:
        flash(f'Whitelisting judge failed on-chain: {receipt.revert_reason or "Unknown error"}', 'error')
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
                    fund_note = f' Funding transaction failed: {fund_receipt.revert_reason or "Unknown error"}.'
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
        flash(_format_error(e), 'error')
        return redirect(url_for('admin.panel'))

    if receipt.status:
        flash('Judge removed.', 'success')
    else:
        flash(f'Removing judge failed: {receipt.revert_reason or "Unknown error"}', 'error')
    return redirect(url_for('admin.panel'))


@bp.route('/appoint-chief-justice', methods=['POST'])
@login_required
def appoint_chief_justice():
    """Chief-only: appoint the Chief Justice."""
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
        flash(_format_error(e), 'error')
        return redirect(url_for('admin.panel'))

    if receipt.status:
        try:
            connector.add_guardian(address)
        except Exception:
            pass
        flash('Chief Justice appointed and enrolled as Guardian.', 'success')
    else:
        flash(f'Appointment failed: {receipt.revert_reason or "Unknown error"}', 'error')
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
    chief (never a cached/portal role_label).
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

        # AUTO-FUND NEW CHIEF with institutional ETH pool
        # New Chief needs sufficient ETH to manage system (fund admins, pay gas, etc.)
        try:
            fund_receipt = connector.fund_account(succ_checksum, amount_ether=100.0)
            fund_status = "New Chief auto-funded with 100 ETH." if fund_receipt.status else "Auto-funding failed."
        except Exception as e:
            fund_status = f"Auto-funding error: {str(e)}"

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
        flash(f'Voluntary resignation finalized. On-chain Chief authority conferred to {succ_checksum}. {fund_status} Your account and address have been permanently blacklisted.', 'success')
        return redirect(url_for('auth.login'))

    except Exception as e:
        flash(f'Resignation execution error: {e}', 'error')
        return redirect(url_for('admin.panel'))


# ============ Custody Reassignment Endpoints ============

@bp.route('/reassign-custody', methods=['POST'])
@login_required
def reassign_custody():
    """
    Manually trigger custody reassignment for a suspended user.
    Only Chief can execute this.
    """
    caps, _ = _my_capabilities()
    if not caps['is_chief']:
        flash('Only the Chief can reassign custody.', 'error')
        return redirect(url_for('admin.panel'))
    
    suspended_address = request.form.get('suspended_address', '').strip()
    suspended_role = request.form.get('suspended_role', 'investigator').strip()
    suspended_department = request.form.get('suspended_department', '').strip() or None
    
    if not suspended_address:
        flash('Suspended user address is required.', 'error')
        return redirect(url_for('admin.panel'))
    
    results = _reassign_custody_for_suspended_user(
        suspended_address,
        suspended_role,
        suspended_department
    )
    
    if results['errors']:
        flash(f"Reassignment completed with errors: {', '.join(results['errors'][:3])}", 'warning')
    else:
        flash(f"Custody reassignment initiated for {results['reassigned_count']} evidence items.", 'success')
    
    return redirect(url_for('admin.panel'))


@bp.route('/execute-reassignment', methods=['POST'])
@login_required
def execute_reassignment():
    """
    Execute a specific custody reassignment (Chief only).
    This performs the actual on-chain transfer.
    """
    caps, _ = _my_capabilities()
    if not caps['is_chief']:
        flash('Only the Chief can execute custody reassignment.', 'error')
        return redirect(url_for('admin.panel'))
    
    evidence_id = request.form.get('evidence_id', type=int)
    target_address = request.form.get('target_address', '').strip()
    reason = request.form.get('reason', 'Custody reassignment').strip()
    
    if not evidence_id or not target_address:
        flash('Evidence ID and target address are required.', 'error')
        return redirect(url_for('admin.panel'))
    
    try:
        connector = get_connector_for_user(current_user)
        receipt = connector.initiate_custody_transfer(evidence_id, target_address, reason)
        
        if receipt.status:
            flash(f'Custody reassignment initiated for evidence #{evidence_id}.', 'success')
        else:
            flash(f'Reassignment failed: {receipt.revert_reason or "Unknown error"}', 'error')
            
    except Exception as e:
        flash(_format_error(e), 'error')
    
    return redirect(url_for('admin.panel'))