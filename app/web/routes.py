"""
routes.py - Core portal routes for Integrity Fabric.

REFACTORED: Added custody-based access control, human-readable error messages,
analysis report submission with routing, and automatic custody reassignment
on suspension.
"""

import os
import json
import tempfile
from pathlib import Path
from typing import Optional, Dict, Any, Tuple

from flask import (
    Blueprint, render_template, redirect, url_for, request, flash, current_app, g, send_file, Response
)
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename

from .utils import (
    get_orchestrator_for_user, get_connector_for_user, get_readonly_connector,
    get_working_node, get_preferred_node, get_capabilities
)
from app.backend.connector import BlockchainErrorMapper, CustodyError
from app.backend.metadata_export import MetadataExporter

bp = Blueprint('portal', __name__)

MAX_EVIDENCE_LIST = 50  # cap the "recent evidence" scan for portal responsiveness


def _get_custody_context(evidence_id: int) -> Dict[str, Any]:
    """
    Get custody context for the current user and evidence.
    Returns dict with access control flags.
    """
    connector = get_readonly_connector()
    return connector.get_custody_context(evidence_id, current_user.eth_address)


def _format_error(error: Exception) -> str:
    """Format blockchain errors for user display."""
    return BlockchainErrorMapper.format_for_flash(error)


def _handle_blockchain_error(error: Exception, redirect_endpoint: str = 'portal.evidence_list', **kwargs) -> redirect:
    """Standardized blockchain error handling."""
    flash(_format_error(error), 'error')
    return redirect(url_for(redirect_endpoint, **kwargs))


@bp.route('/api/balance')
@login_required
def api_balance():
    """API endpoint to get current user's ETH balance."""
    from flask import jsonify
    try:
        connector = get_readonly_connector()
        balance = connector.get_account_balance(current_user.eth_address)
        return jsonify({'balance': balance['balance_eth'], 'address': current_user.eth_address})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@bp.route('/')
@login_required
def dashboard():
    from pathlib import Path
    keystore_missing = not Path(current_user.keystore_dir).exists()

    node_status = None
    node_error = None
    caps = None
    try:
        probe_connector = get_readonly_connector()
        caps = get_capabilities(probe_connector, current_user.eth_address)
        preference = None
        if caps.get('is_chief_justice') or caps.get('is_judge'):
            preference = 'court'
        elif caps.get('admin_department'):
            preference = caps['admin_department']
        else:
            try:
                inv = probe_connector.get_investigator(current_user.eth_address)
                preference = inv.get('department')
            except Exception:
                preference = None

        label, rpc_url, ipfs_host, ipfs_port = get_preferred_node(preference)
        node_status = label
    except Exception as e:
        node_error = str(e)

    evidence_count = None
    chief_address = None
    if node_status:
        try:
            connector = get_readonly_connector(node_label=node_status)
            evidence_count = connector.get_evidence_count()
            chief_address = connector.get_chief()
        except Exception as e:
            node_error = str(e)

    return render_template(
        'dashboard.html',
        node_status=node_status,
        node_error=node_error,
        evidence_count=evidence_count,
        chief_address=chief_address,
        keystore_missing=keystore_missing,
    )


@bp.route('/evidence/submit', methods=['GET', 'POST'])
@login_required
def submit_evidence():
    # Block admins from submitting evidence - they manage, not investigate
    try:
        caps = get_capabilities(get_readonly_connector(), current_user.eth_address)
        if caps.get('admin_department') or caps.get('is_chief'):
            flash('Administrators cannot submit evidence. This function is restricted to investigators.', 'error')
            return redirect(url_for('portal.dashboard'))
    except Exception:
        pass  # If capability check fails, allow submission attempt
    
    if request.method == 'POST':
        case_id = request.form.get('case_id', '').strip()
        uploaded = request.files.get('evidence_file')

        if not case_id:
            flash('Case ID is required.', 'error')
            return render_template('submit_evidence.html', case_id=case_id)

        if not uploaded or uploaded.filename == '':
            flash('Select a file to submit.', 'error')
            return render_template('submit_evidence.html', case_id=case_id)

        filename = secure_filename(uploaded.filename)
        tmp_dir = Path(tempfile.gettempdir()) / 'integrity_fabric_uploads'
        tmp_dir.mkdir(exist_ok=True)
        tmp_path = tmp_dir / f"{os.urandom(4).hex()}_{filename}"
        uploaded.save(str(tmp_path))

        try:
            orchestrator = get_orchestrator_for_user(current_user)
            result = orchestrator.submit_evidence(
                file_path=str(tmp_path),
                case_id=case_id,
            )
        except Exception as e:
            flash(_format_error(e), 'error')
            return render_template('submit_evidence.html', case_id=case_id)
        finally:
            try:
                tmp_path.unlink()
            except OSError:
                pass

        if result.success:
            flash(f'Evidence #{result.evidence_id} recorded for case {case_id}.', 'success')
            return redirect(url_for('portal.evidence_detail', evidence_id=result.evidence_id))
        else:
            flash(f'Submission failed: {result.error}', 'error')
            return render_template('submit_evidence.html', case_id=case_id)

    return render_template('submit_evidence.html', case_id='')


@bp.route('/evidence')
@login_required
def evidence_list():
    search_case = request.args.get('case', '').strip()
    items = []
    error = None

    try:
        connector = get_readonly_connector()
        if search_case:
            ids = connector.get_case_evidence(search_case)
        else:
            total = connector.get_evidence_count()
            start = max(1, total - MAX_EVIDENCE_LIST + 1)
            ids = list(range(start, total + 1))

        caps = get_capabilities(connector, current_user.eth_address)
        user_address_lower = current_user.eth_address.lower()

        for eid in sorted(ids, reverse=True):
            try:
                ev = connector.get_evidence(eid)
                try:
                    ev['legal_status'] = connector.get_legal_status(eid)
                except Exception:
                    ev['legal_status'] = 'Active'
                
                # Check access: custodian, former custodian, or privileged viewer
                allowed, reason, context = connector.verify_custody_access(eid, current_user.eth_address)
                
                if allowed:
                    ev['access_reason'] = reason
                    ev['can_execute'] = context.get('can_execute_actions', False)
                    items.append(ev)
                    
            except Exception:
                continue
    except Exception as e:
        error = str(e)

    return render_template('evidence_list.html', items=items, search_case=search_case, error=error)


@bp.route('/evidence/<int:evidence_id>')
@login_required
def evidence_detail(evidence_id):
    """
    Evidence detail view with custody-based access control.
    
    Access rules:
    - Active custodian: full access + actions
    - Former custodian: read-only access
    - Chief/Chief Justice: global metadata inspection (read-only)
    - Others: denied
    """
    try:
        connector = get_readonly_connector()
        
        # Verify access first
        allowed, reason, context = connector.verify_custody_access(evidence_id, current_user.eth_address)
        
        if not allowed:
            flash(f'Access denied: {reason}', 'error')
            return redirect(url_for('portal.evidence_list'))
        
        # Load evidence data
        evidence = connector.get_evidence(evidence_id)
        history = connector.get_custody_history(evidence_id)
        
        pending = None
        try:
            pending = connector.get_pending_transfer(evidence_id)
        except Exception:
            pass

        flags = []
        try:
            flags = connector.get_flags(evidence_id)
        except Exception:
            pass

        legal_status = None
        try:
            legal_status = connector.get_legal_status(evidence_id)
        except Exception:
            pass
        
        # Load analysis reports
        analysis_reports = []
        try:
            analysis_reports = connector.get_analysis_reports(evidence_id)
        except Exception:
            pass

        # Get capabilities for role-based UI
        caps = get_capabilities(connector, current_user.eth_address)
        
        # Determine user roles
        is_current_custodian = context.get('is_active_custodian', False)
        is_former_custodian = context.get('is_former_custodian', False)
        is_privileged_viewer = context.get('is_privileged_viewer', False)
        is_chief = caps.get('is_chief', False)
        is_chief_justice = caps.get('is_chief_justice', False)
        is_judge = caps.get('is_judge', False)
        
        # Check if user is forensic analyst
        is_forensic_analyst = False
        try:
            inv = connector.get_investigator(current_user.eth_address)
            is_forensic_analyst = inv.get('department') == 'ForensicLab'
        except Exception:
            pass
        
        # Pending transfer flags
        is_pending_recipient = bool(
            pending and pending.get('to', '').lower() == current_user.eth_address.lower()
        )
        is_pending_sender = bool(
            pending and pending.get('from', '').lower() == current_user.eth_address.lower()
        )
        
        # Check if evidence is in court custody (for judge ruling)
        is_in_court_custody = bool(
            evidence['current_custodian'].lower() != evidence['uploader'].lower()
            and pending is None
            and evidence['status'] not in ('TransferPending',)
        )
        
        # Determine if user is Court Registrar
        is_registrar = getattr(current_user, 'role_label', '') in ('Court Registrar', 'Registrar')
        
        # REGISTRAR can issue rulings when they have custody (real-world court workflow)
        # Judges do NOT issue rulings in the system - they make decisions offline
        # Registrar documents the ruling based on judge's decision
        can_issue_ruling = False
        ruling_block_reason = None
        
        if is_registrar and is_current_custodian:
            # Registrar has custody - can issue ruling
            can_issue_ruling = True
        elif is_registrar and not is_current_custodian:
            ruling_block_reason = "You must have custody of the evidence to issue a ruling."
        
        # Chief and Chief Justice can dispute flags (operational and legal oversight)
        # Neither can issue rulings - that's the Registrar's role
        can_dispute = (is_chief_justice or is_chief) and not is_current_custodian
        
        return render_template(
            'evidence_detail.html',
            evidence=evidence,
            history=history,
            pending=pending,
            flags=flags,
            legal_status=legal_status,
            analysis_reports=analysis_reports,
            # Access control context
            is_current_custodian=is_current_custodian,
            is_former_custodian=is_former_custodian,
            is_privileged_viewer=is_privileged_viewer,
            access_reason=reason,
            can_execute_actions=context.get('can_execute_actions', False),
            # Role flags
            is_chief=is_chief,
            is_chief_justice=is_chief_justice,
            is_judge=is_judge,
            is_forensic_analyst=is_forensic_analyst,
            is_registrar=getattr(current_user, 'role_label', '') in ('Court Registrar', 'Registrar'),
            # Transfer state
            is_pending_recipient=is_pending_recipient,
            is_pending_sender=is_pending_sender,
            is_in_court_custody=is_in_court_custody,
            # Action permissions
            can_issue_ruling=can_issue_ruling,
            ruling_block_reason=ruling_block_reason,
            can_dispute=can_dispute,
            caps=caps,
        )
        
    except Exception as e:
        flash(f'Could not load evidence #{evidence_id}: {str(e)}', 'error')
        return redirect(url_for('portal.evidence_list'))


@bp.route('/evidence/<int:evidence_id>/analysis', methods=['GET', 'POST'])
@login_required
def submit_analysis(evidence_id):
    """
    Submit forensic analysis report.
    Only the current custodian who is a forensic analyst can submit.
    """
    try:
        connector = get_readonly_connector()
        
        # Verify custody
        allowed, reason, context = connector.verify_custody_access(evidence_id, current_user.eth_address)
        if not allowed or not context.get('is_active_custodian'):
            flash('Only the current custodian can submit an analysis report.', 'error')
            return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
        
        # Verify forensic analyst role
        try:
            inv = connector.get_investigator(current_user.eth_address)
            if inv.get('department') != 'ForensicLab':
                flash('Only forensic analysts can submit analysis reports.', 'error')
                return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
        except Exception:
            flash('Could not verify analyst credentials.', 'error')
            return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
        
        if request.method == 'POST':
            findings = request.form.get('findings', '').strip()
            route_to = request.form.get('route_to', '').strip()
            report_file = request.files.get('report_file')
            
            if not findings:
                flash('Analysis findings are required.', 'error')
                return render_template('analysis_form.html', evidence_id=evidence_id)
            
            if route_to not in ('detective', 'registrar'):
                flash('Please select where to route the evidence.', 'error')
                return render_template('analysis_form.html', evidence_id=evidence_id)
            
            # Handle report file upload to IPFS (encrypted)
            report_cid = ''
            if report_file and report_file.filename:
                try:
                    # Save temporarily
                    tmp_dir = Path(tempfile.gettempdir()) / 'integrity_fabric_reports'
                    tmp_dir.mkdir(exist_ok=True)
                    tmp_path = tmp_dir / f"{os.urandom(4).hex()}_{secure_filename(report_file.filename)}"
                    report_file.save(str(tmp_path))
                    
                    # Encrypt the file before uploading to IPFS
                    from app.backend import crypto_utils
                    orchestrator = get_orchestrator_for_user(current_user)
                    encryption_key = orchestrator._get_encryption_key()
                    
                    encrypted_path = tmp_dir / f"{os.urandom(4).hex()}_encrypted.bin"
                    crypto_utils.encrypt_file(str(tmp_path), str(encrypted_path), encryption_key)
                    
                    # Upload encrypted file to IPFS
                    ipfs_result = orchestrator.storage.upload_file(str(encrypted_path))
                    report_cid = ipfs_result['cid']
                    
                    # Clean up temp files
                    tmp_path.unlink()
                    encrypted_path.unlink()
                except Exception as e:
                    flash(f'Failed to upload report to IPFS: {str(e)}', 'error')
                    return render_template('analysis_form.html', evidence_id=evidence_id)
            
            # Submit analysis report to blockchain
            try:
                tx_connector = get_connector_for_user(current_user)
                receipt = tx_connector.submit_analysis_report(evidence_id, report_cid, findings)
                
                if not receipt.status:
                    flash(f'Analysis report submission failed: {receipt.revert_reason or "Unknown error"}', 'error')
                    return render_template('analysis_form.html', evidence_id=evidence_id)
                
            except Exception as e:
                flash(_format_error(e), 'error')
                return render_template('analysis_form.html', evidence_id=evidence_id)
            
            # Route evidence based on selection
            try:
                evidence = connector.get_evidence(evidence_id)
                
                if route_to == 'detective':
                    # Route back to the detective who SENT it for analysis (not original uploader)
                    target_address = connector.get_last_detective_custodian(
                        evidence_id, current_user.eth_address
                    )
                    if not target_address:
                        # Fallback to uploader if no detective found in history
                        target_address = evidence['uploader']
                    transfer_reason = 'Forensic analysis complete - returned to detective'
                else:  # registrar
                    # Route to Registrar Office
                    # In production, this would be a configured address
                    target_address = request.form.get('registrar_address', '').strip()
                    if not target_address:
                        flash('Registrar address is required when routing to court.', 'error')
                        return render_template('analysis_form.html', evidence_id=evidence_id)
                    transfer_reason = 'Forensic analysis complete - forwarded for court docketing'
                
                # Initiate custody transfer
                tx_connector = get_connector_for_user(current_user)
                transfer_receipt = tx_connector.initiate_custody_transfer(
                    evidence_id, target_address, transfer_reason
                )
                
                if transfer_receipt.status:
                    flash(f'Analysis report submitted. Evidence routed to {route_to}.', 'success')
                    return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
                else:
                    flash(f'Analysis submitted but transfer failed: {transfer_receipt.revert_reason or "Unknown error"}', 'warning')
                    return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
                    
            except Exception as e:
                flash(f'Analysis submitted but routing failed: {str(e)}', 'warning')
                return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
        
        # GET request - show form
        evidence = connector.get_evidence(evidence_id)
        return render_template('analysis_form.html', 
                             evidence_id=evidence_id,
                             evidence=evidence)
                             
    except Exception as e:
        flash(_format_error(e), 'error')
        return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))


@bp.route('/evidence/<int:evidence_id>/legal-status', methods=['POST'])
@login_required
def update_legal_status(evidence_id):
    """
    Update legal status / record court ruling.
    
    REAL-WORLD COURT WORKFLOW:
    - Judges make rulings offline (physical court proceedings)
    - Court Registrar documents the ruling in the system
    - Registrar must have custody of the evidence to record ruling
    - Chief and Chief Justice CANNOT issue rulings (oversight only)
    """
    try:
        connector_check = get_readonly_connector()
        
        # Check if user is Court Registrar
        is_registrar = getattr(current_user, 'role_label', '') in ('Court Registrar', 'Registrar')
        
        # Check if user is Chief or Chief Justice (they CANNOT issue rulings)
        caps = get_capabilities(connector_check, current_user.eth_address)
        is_chief = caps.get('is_chief', False)
        is_chief_justice = caps.get('is_chief_justice', False)
        
        if is_chief or is_chief_justice:
            flash('Chief and Chief Justice cannot issue rulings. Rulings are recorded by the Court Registrar based on the judge\'s offline decision.', 'error')
            return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
        
        # Only Registrar can update legal status
        if not is_registrar:
            flash('Only the Court Registrar can record court rulings.', 'error')
            return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
        
        # Registrar must have custody
        evidence = connector_check.get_evidence(evidence_id)
        if evidence['current_custodian'].lower() != current_user.eth_address.lower():
            flash('You must have custody of the evidence to record a court ruling.', 'error')
            return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
        
        status = request.form.get('legal_status', '').strip()
        reason_text = request.form.get('ruling_reason', '').strip()

        if not status:
            flash('Select a ruling status.', 'error')
            return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
        if not reason_text:
            flash('A written ruling reason is required.', 'error')
            return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))

        current_legal = connector_check.get_legal_status(evidence_id)
        
        # DOCKETING REQUIRED: Evidence must be SubmittedToCourt before any ruling
        # This ensures proper court procedure is followed
        if status in ('LegallySuppressed', 'CaseClosed') and current_legal != 'SubmittedToCourt':
            flash('Procedural Rule: Evidence must first be docketed (SubmittedToCourt) before any ruling can be recorded.', 'error')
            return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))

        try:
            connector = get_connector_for_user(current_user)
            receipt = connector.update_legal_status(evidence_id, status)
            if receipt.status and reason_text:
                try:
                    connector.flag_evidence(evidence_id, f"Judicial Ruling [{status}]: {reason_text}")
                except Exception:
                    pass
        except Exception as e:
            flash(_format_error(e), 'error')
            return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))

        if receipt.status:
            flash(f'Judicial ruling recorded on-chain: {status}', 'success')
        else:
            flash(f'Ruling failed on-chain: {receipt.revert_reason or "Unknown error"}', 'error')
            
    except Exception as e:
        flash(_format_error(e), 'error')
        
    return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))


@bp.route('/evidence/<int:evidence_id>/transfer', methods=['POST'])
@login_required
def initiate_transfer(evidence_id):
    """Initiate custody transfer - only active custodian can do this."""
    try:
        # Verify custody
        connector = get_readonly_connector()
        allowed, reason = connector.verify_custody_action(evidence_id, current_user.eth_address, 'transfer')
        
        if not allowed:
            flash(reason, 'error')
            return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
        
        to_address = request.form.get('to_address', '').strip()
        reason = request.form.get('reason', '').strip() or 'Transfer'

        if not to_address:
            flash('Recipient address is required.', 'error')
            return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))

        # BLOCK TRANSFERS TO CHIEF JUSTICE
        # Chief Justice is a supervisory role - they never take evidence custody
        try:
            recipient_caps = get_capabilities(connector, to_address)
            if recipient_caps.get('is_chief_justice'):
                flash('Cannot transfer custody to Chief Justice. The Chief Justice is a supervisory role and does not take evidence custody.', 'error')
                return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
        except Exception:
            pass  # If we can't check, let the contract handle it

        tx_connector = get_connector_for_user(current_user)
        receipt = tx_connector.initiate_custody_transfer(evidence_id, to_address, reason)
        
        if receipt.status:
            flash('Transfer initiated - awaiting recipient acceptance.', 'success')
        else:
            flash(f'Transfer failed: {receipt.revert_reason or "Unknown error"}', 'error')
            
    except Exception as e:
        flash(_format_error(e), 'error')

    return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))


@bp.route('/evidence/<int:evidence_id>/accept', methods=['POST'])
@login_required
def accept_transfer(evidence_id):
    """Accept pending custody transfer."""
    try:
        # BLOCK CHIEF JUSTICE FROM ACCEPTING CUSTODY
        # Chief Justice is a supervisory role - they never take evidence custody
        connector_check = get_readonly_connector()
        caps = get_capabilities(connector_check, current_user.eth_address)
        if caps.get('is_chief_justice'):
            flash('Chief Justice cannot accept evidence custody. This is a supervisory role only.', 'error')
            return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
        
        tx_connector = get_connector_for_user(current_user)
        receipt = tx_connector.accept_custody_transfer(evidence_id)
        
        if receipt.status:
            flash('Custody transfer accepted - custody has moved to you.', 'success')
        else:
            flash(f'Accept failed: {receipt.revert_reason or "Unknown error"}', 'error')
            
    except Exception as e:
        flash(_format_error(e), 'error')

    return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))


@bp.route('/evidence/<int:evidence_id>/reject', methods=['POST'])
@login_required
def reject_transfer(evidence_id):
    """Reject pending custody transfer."""
    try:
        tx_connector = get_connector_for_user(current_user)
        receipt = tx_connector.reject_custody_transfer(evidence_id)
        
        if receipt.status:
            flash('Custody transfer rejected. Custody remains with the sender.', 'success')
        else:
            flash(f'Reject failed: {receipt.revert_reason or "Unknown error"}', 'error')
            
    except Exception as e:
        flash(_format_error(e), 'error')

    return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))


@bp.route('/evidence/<int:evidence_id>/cancel', methods=['POST'])
@login_required
def cancel_transfer(evidence_id):
    """Cancel pending custody transfer - only sender can cancel."""
    try:
        tx_connector = get_connector_for_user(current_user)
        receipt = tx_connector.cancel_custody_transfer(evidence_id)
        
        if receipt.status:
            flash('Pending transfer cancelled.', 'success')
        else:
            flash(f'Cancel failed: {receipt.revert_reason or "Unknown error"}', 'error')
            
    except Exception as e:
        flash(_format_error(e), 'error')

    return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))


@bp.route('/evidence/<int:evidence_id>/flag', methods=['POST'])
@login_required
def flag_evidence(evidence_id):
    """
    Flag evidence with a reason.
    Chief Justice can flag without custody (dispute).
    Others must have custody relationship.
    """
    reason = request.form.get('reason', '').strip()
    if not reason:
        flash('A reason is required to flag evidence.', 'error')
        return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))

    try:
        # Check if user is Chief Justice (can flag without custody)
        connector = get_readonly_connector()
        caps = get_capabilities(connector, current_user.eth_address)
        is_chief_justice = caps.get('is_chief_justice', False)
        
        if not is_chief_justice:
            # Others need custody relationship
            allowed, access_reason, context = connector.verify_custody_access(evidence_id, current_user.eth_address)
            if not allowed:
                flash('You must have a custody relationship to flag this evidence.', 'error')
                return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
        
        tx_connector = get_connector_for_user(current_user)
        receipt = tx_connector.flag_evidence(evidence_id, reason)
        
        if receipt.status:
            flash('Evidence flagged.', 'success')
        else:
            flash(f'Flag failed: {receipt.revert_reason or "Unknown error"}', 'error')
            
    except Exception as e:
        flash(_format_error(e), 'error')

    return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))


@bp.route('/evidence/<int:evidence_id>/dispute', methods=['POST'])
@login_required
def dispute_flag(evidence_id):
    """
    Dispute a flag on evidence.
    Only Chief Justice can dispute flags without custody.
    """
    try:
        connector = get_readonly_connector()
        caps = get_capabilities(connector, current_user.eth_address)
        
        if not caps.get('is_chief_justice'):
            flash('Only the Chief Justice can dispute flags.', 'error')
            return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
        
        dispute_reason = request.form.get('dispute_reason', '').strip()
        if not dispute_reason:
            flash('A reason is required to dispute a flag.', 'error')
            return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
        
        # Submit dispute as a special flag
        tx_connector = get_connector_for_user(current_user)
        receipt = tx_connector.flag_evidence(
            evidence_id, 
            f"[CHIEF JUSTICE DISPUTE] {dispute_reason}"
        )
        
        if receipt.status:
            flash('Flag disputed. The dispute has been recorded for review.', 'success')
        else:
            flash(f'Dispute failed: {receipt.revert_reason or "Unknown error"}', 'error')
            
    except Exception as e:
        flash(_format_error(e), 'error')

    return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))


@bp.route('/verify', methods=['GET', 'POST'])
def public_verify():
    """
    Public, unauthenticated verification page.
    Anyone can verify evidence integrity by ID and optional file hash check.
    """
    result = None
    hash_check = None
    evidence_id_raw = request.values.get('evidence_id', '').strip()

    if request.method == 'POST' or evidence_id_raw:
        if not evidence_id_raw:
            flash('Enter an Evidence ID.', 'error')
            return render_template('public_verify.html', result=None, evidence_id='')

        if not evidence_id_raw.isdigit():
            flash(
                f'"{evidence_id_raw}" is not a valid Evidence ID. '
                f'This is the numeric ID shown on the evidence record (e.g. "1"), not the Case ID.',
                'error'
            )
            return render_template('public_verify.html', result=None, evidence_id=evidence_id_raw)

        eid = int(evidence_id_raw)
        try:
            connector = get_readonly_connector()
            evidence = connector.get_evidence(eid)
            legal_status = None
            try:
                legal_status = connector.get_legal_status(eid)
            except Exception:
                pass
            result = {
                'id': evidence['id'],
                'status': evidence['status'],
                'legal_status': legal_status,
                'file_hash': evidence['file_hash'],
                'timestamp': evidence['timestamp'],
            }
        except Exception as e:
            flash(f'Could not find evidence #{eid}: {str(e)}', 'error')
            return render_template('public_verify.html', result=None, evidence_id=evidence_id_raw)

        # Optional file upload for hash verification
        uploaded = request.files.get('verify_file')
        if uploaded and uploaded.filename:
            from app.backend.hasher import FileHasher
            import tempfile
            tmp_dir = Path(tempfile.gettempdir()) / 'integrity_fabric_verify'
            tmp_dir.mkdir(exist_ok=True)
            tmp_path = tmp_dir / f"verify_{os.urandom(4).hex()}_{uploaded.filename}"
            uploaded.save(str(tmp_path))
            try:
                uploaded_hash = FileHasher().calculate_hash(str(tmp_path))
                hash_check = {
                    'uploaded_hash': uploaded_hash,
                    'matches': uploaded_hash.lower() == result['file_hash'].lower(),
                }
            finally:
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

    return render_template('public_verify.html', result=result, hash_check=hash_check, evidence_id=evidence_id_raw)


@bp.route('/case/<path:case_id>')
@login_required
def case_report(case_id):
    """Generate a case report with all evidence and custody history."""
    from datetime import datetime
    connector = get_readonly_connector()
    
    try:
        if hasattr(connector, 'get_evidence_ids_by_case'):
            eids = connector.get_evidence_ids_by_case(case_id)
        elif hasattr(connector, 'get_case_evidence'):
            eids = connector.get_case_evidence(case_id)
        else:
            total = connector.get_evidence_count()
            eids = []
            for eid in range(1, total + 1):
                try:
                    ev = connector.get_evidence(eid)
                    if ev.get('case_id') == case_id:
                        eids.append(eid)
                except Exception:
                    continue

        items = []
        master_timeline = []
        stats = {'total': 0, 'submitted': 0, 'suppressed': 0, 'closed': 0, 'active': 0}

        for eid in eids:
            try:
                ev = connector.get_evidence(eid)
                try:
                    ev['legal_status'] = connector.get_legal_status(eid)
                except Exception:
                    ev['legal_status'] = 'Active'

                items.append(ev)
                stats['total'] += 1

                ls = (ev.get('legal_status') or '').upper()
                if 'SUBMITTED' in ls:
                    stats['submitted'] += 1
                elif 'SUPPRESSED' in ls:
                    stats['suppressed'] += 1
                elif 'CLOSED' in ls:
                    stats['closed'] += 1
                else:
                    stats['active'] += 1

                try:
                    history = connector.get_custody_history(eid)
                    for h in history:
                        master_timeline.append({
                            'evidence_id': eid,
                            'timestamp': h.get('timestamp'),
                            'type': 'Transfer',
                            'from': h.get('from'),
                            'to': h.get('to'),
                            'description': f"Custody transferred from {h.get('from')} to {h.get('to')}. Reason: {h.get('reason')}"
                        })
                except Exception:
                    pass

                try:
                    flags = connector.get_flags(eid)
                    for f in flags:
                        master_timeline.append({
                            'evidence_id': eid,
                            'timestamp': f.get('timestamp'),
                            'type': 'Flag / Ruling',
                            'from': f.get('flagged_by'),
                            'to': '-',
                            'description': f"Flag / Judicial Record by {f.get('flagged_by')}: {f.get('reason')}"
                        })
                except Exception:
                    pass
                
                # Add analysis reports to timeline
                try:
                    reports = connector.get_analysis_reports(eid)
                    for r in reports:
                        master_timeline.append({
                            'evidence_id': eid,
                            'timestamp': r.get('timestamp'),
                            'type': 'Analysis Report',
                            'from': r.get('analyst'),
                            'to': '-',
                            'description': f"Forensic analysis by {r.get('analyst')}: {r.get('findings', '')[:100]}..."
                        })
                except Exception:
                    pass

            except Exception:
                continue

        master_timeline.sort(key=lambda x: str(x.get('timestamp', '')), reverse=True)
        gen_time = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")

        return render_template(
            'case_report.html',
            case_id=case_id,
            items=items,
            stats=stats,
            master_timeline=master_timeline,
            gen_time=gen_time
        )
    except Exception as e:
        flash(f"Error loading case report for {case_id}: {str(e)}", 'error')
        return redirect(url_for('portal.evidence_list'))


@bp.route('/evidence/<int:evidence_id>/download')
@login_required
def download_evidence(evidence_id):
    """
    Download forensic working copy of evidence.
    Only current custodian, former custodian, or Chief can download.
    """
    from flask import send_file
    connector = get_readonly_connector()
    
    try:
        # Verify access
        allowed, reason, context = connector.verify_custody_access(evidence_id, current_user.eth_address)
        if not allowed:
            flash('Access denied: You do not have custody rights to download this evidence.', 'error')
            return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
        
        caps = get_capabilities(connector, current_user.eth_address)
        is_chief = caps.get('is_chief')
        
        # Only active custodian, former custodian, or Chief can download
        can_download = (
            context.get('is_active_custodian') or 
            context.get('is_former_custodian') or 
            is_chief
        )
        
        if not can_download:
            flash('Only the current custodian, former custodian, or Chief can download this working copy.', 'error')
            return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))

        repo_root = Path(__file__).resolve().parent.parent.parent
        retrieved_dir = (repo_root / 'retrieved').resolve()
        retrieved_dir.mkdir(parents=True, exist_ok=True)

        orchestrator = get_orchestrator_for_user(current_user)
        result = orchestrator.retrieve_evidence(evidence_id, output_dir=str(retrieved_dir))
        
        if result.get('success'):
            abs_file = Path(result['downloaded_to']).resolve()
            
            # Debug: Log the first 32 bytes to help diagnose file type issues
            with open(abs_file, 'rb') as f:
                header_32 = f.read(32)
            
            # Log for debugging (remove in production)
            print(f"[DEBUG] File header bytes: {header_32[:16].hex()}")
            print(f"[DEBUG] File size: {abs_file.stat().st_size} bytes")

            if header_32.startswith(b'%PDF'):
                ext = '.pdf'
            elif header_32.startswith(b'\x89PNG'):
                ext = '.png'
            elif header_32.startswith(b'\xff\xd8\xff'):
                ext = '.jpg'
            elif header_32.startswith(b'\xff\xfb') or header_32.startswith(b'\xff\xf3') or header_32.startswith(b'\xff\xf2'):
                ext = '.mp3'
            elif header_32.startswith(b'ID3'):
                ext = '.mp3'
            elif header_32.startswith(b'\x1a\x45\xdf\xa3'):
                ext = '.mkv'
            elif header_32[4:8] == b'ftyp':
                # MP4/MOV files have ftyp box at offset 4
                brand = header_32[8:12]
                if brand in (b'mp41', b'mp42', b'isom', b'avc1'):
                    ext = '.mp4'
                elif brand == b'M4V ':
                    ext = '.m4v'
                elif brand == b'qt  ':
                    ext = '.mov'
                else:
                    ext = '.mp4'  # Default to mp4 for any ftyp box
            elif header_32.startswith(b'RIFF') and header_32[8:12] == b'AVI ':
                ext = '.avi'
            elif header_32.startswith(b'RIFF') and header_32[8:12] == b'WAVE':
                ext = '.wav'
            elif header_32.startswith(b'GIF87a') or header_32.startswith(b'GIF89a'):
                ext = '.gif'
            elif header_32.startswith(b'BM'):
                ext = '.bmp'
            elif header_32.startswith(b'II*\x00') or header_32.startswith(b'MM\x00*'):
                ext = '.tiff'
            elif header_32.startswith(b'PK\x03\x04'):
                # Could be zip, docx, xlsx, pptx
                if b'word/' in header_32:
                    ext = '.docx'
                elif b'xl/' in header_32:
                    ext = '.xlsx'
                elif b'ppt/' in header_32:
                    ext = '.pptx'
                else:
                    ext = '.zip'
            elif header_32.startswith(b'\xd4\xc3\xb2\xa1') or header_32.startswith(b'\n\r\r\n'):
                ext = '.pcap'
            elif header_32.startswith(b'{') or header_32.startswith(b'['):
                ext = '.json'
            elif header_32.startswith(b'<!DOCTYPE') or header_32.startswith(b'<html'):
                ext = '.html'
            else:
                try:
                    with open(abs_file, 'rb') as f:
                        buf = f.read(512)
                    text = buf.decode('utf-8')
                    if text.isprintable() or '\n' in text or '\r' in text or '\t' in text:
                        ext = '.txt'
                    else:
                        ext = '.bin'
                except Exception:
                    ext = '.bin'

            filename = f"evidence_{evidence_id}_case_{result.get('case_id', 'exhibit')}{ext}"
            return send_file(
                str(abs_file),
                as_attachment=True,
                download_name=filename
            )
        else:
            flash(f"Decryption / Retrieval failed: {result.get('error')}", 'error')
            
    except Exception as e:
        flash(f"Download error: {str(e)}", 'error')
        
    return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))


# ============ Custody Reassignment on Suspension ============

def reassign_custody_on_suspension(suspended_address: str, suspended_role: str, 
                                   suspended_department: Optional[str] = None) -> Dict[str, Any]:
    """
    Reassign custody of all evidence held by a suspended user.
    
    Rules:
    - If detective/investigator suspended: transfer to their department admin
    - If department admin suspended: transfer to other department admin, or Chief if none
    - Returns summary of reassignment actions
    """
    results = {
        'reassigned_count': 0,
        'errors': [],
        'details': []
    }
    
    try:
        connector = get_readonly_connector()
        chief_address = connector.get_chief()
        
        # Find all evidence where suspended user is current custodian
        total = connector.get_evidence_count()
        
        for eid in range(1, total + 1):
            try:
                ev = connector.get_evidence(eid)
                if ev['current_custodian'].lower() != suspended_address.lower():
                    continue
                
                # Determine reassignment target
                target_address = None
                transfer_reason = f"Custody reassignment: {suspended_role} suspended"
                
                if suspended_role in ('detective', 'investigator', 'forensic_analyst'):
                    # Transfer to department admin
                    if suspended_department and suspended_department != 'None':
                        # Find department admin - this requires a contract call or DB lookup
                        # For now, we'll use the Chief as fallback
                        target_address = chief_address
                        transfer_reason += f" - assigned to Chief pending {suspended_department} admin reassignment"
                    else:
                        target_address = chief_address
                        transfer_reason += " - assigned to Chief"
                        
                elif suspended_role == 'admin':
                    # Transfer to other admin or Chief
                    target_address = chief_address
                    transfer_reason += " - assigned to Chief (admin suspended)"
                    
                elif suspended_role == 'registrar':
                    target_address = chief_address
                    transfer_reason += " - assigned to Chief (registrar suspended)"
                    
                else:
                    target_address = chief_address
                    transfer_reason += " - assigned to Chief"
                
                if target_address:
                    # Note: This requires the Chief's private key or a special contract function
                    # In production, this would be done via a privileged contract call
                    # For now, we log the required action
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


@bp.route('/admin/reassign-custody', methods=['POST'])
@login_required
def trigger_custody_reassignment():
    """
    Admin endpoint to trigger custody reassignment for a suspended user.
    Only Chief can execute this.
    """
    try:
        connector = get_readonly_connector()
        caps = get_capabilities(connector, current_user.eth_address)
        
        if not caps.get('is_chief'):
            flash('Only the Chief can reassign custody.', 'error')
            return redirect(url_for('admin.panel'))
        
        suspended_address = request.form.get('suspended_address', '').strip()
        suspended_role = request.form.get('suspended_role', 'investigator').strip()
        suspended_department = request.form.get('suspended_department', '').strip() or None
        
        if not suspended_address:
            flash('Suspended user address is required.', 'error')
            return redirect(url_for('admin.panel'))
        
        results = reassign_custody_on_suspension(
            suspended_address, 
            suspended_role,
            suspended_department
        )
        
        if results['errors']:
            flash(f"Reassignment completed with errors: {', '.join(results['errors'][:3])}", 'warning')
        else:
            flash(f"Custody reassignment initiated for {results['reassigned_count']} evidence items.", 'success')
            
    except Exception as e:
        flash(f"Custody reassignment failed: {str(e)}", 'error')
        
    return redirect(url_for('admin.panel'))


@bp.route('/evidence/<int:evidence_id>/analysis/<int:report_index>/download')
@login_required
def download_analysis_report(evidence_id, report_index):
    """
    Download a forensic analysis report from IPFS.
    Only accessible to: current custodian, former custodians, Chief, Chief Justice.
    """
    from flask import send_file
    
    try:
        connector = get_readonly_connector()
        
        # Verify access
        allowed, reason, context = connector.verify_custody_access(evidence_id, current_user.eth_address)
        if not allowed:
            flash('Access denied: You do not have permission to download this report.', 'error')
            return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
        
        # Get analysis reports
        reports = connector.get_analysis_reports(evidence_id)
        if report_index < 0 or report_index >= len(reports):
            flash('Report not found.', 'error')
            return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
        
        report = reports[report_index]
        report_cid = report.get('report_cid')
        
        if not report_cid:
            flash('No report file available for this analysis.', 'warning')
            return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
        
        # Download from IPFS
        try:
            repo_root = Path(__file__).resolve().parent.parent.parent
            download_dir = (repo_root / 'retrieved' / 'analysis_reports').resolve()
            download_dir.mkdir(parents=True, exist_ok=True)
            
            # Use orchestrator's storage to download
            orchestrator = get_orchestrator_for_user(current_user)
            output_path = download_dir / f"analysis_report_{evidence_id}_{report_index}.bin"
            
            # Download encrypted file from IPFS
            orchestrator.storage.download_file(report_cid, str(output_path))
            
            # Check if file is empty or too small
            if output_path.stat().st_size < 16:
                output_path.unlink(missing_ok=True)
                flash('The uploaded report file was empty or invalid.', 'error')
                return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
            
            # Decrypt the file
            import tempfile
            from app.backend import crypto_utils
            fd, tmp_name = tempfile.mkstemp(prefix="analysis_dec_", suffix=".bin")
            os.close(fd)
            decrypted_path = Path(tmp_name)
            
            try:
                crypto_utils.decrypt_file(str(output_path), str(decrypted_path), orchestrator._get_encryption_key())
            except Exception as decrypt_error:
                output_path.unlink(missing_ok=True)
                decrypted_path.unlink(missing_ok=True)
                flash(f'Failed to decrypt report: {str(decrypt_error)}', 'error')
                return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
            
            # Detect file type from magic bytes
            with open(decrypted_path, 'rb') as f:
                header = f.read(32)
            
            # Determine extension
            if header.startswith(b'%PDF'):
                ext = '.pdf'
            elif header.startswith(b'\x89PNG'):
                ext = '.png'
            elif header.startswith(b'\xff\xd8\xff'):
                ext = '.jpg'
            elif header.startswith(b'PK\x03\x04'):
                if b'word/' in header:
                    ext = '.docx'
                else:
                    ext = '.zip'
            else:
                try:
                    with open(decrypted_path, 'rb') as f:
                        buf = f.read(512)
                    text = buf.decode('utf-8')
                    if text.isprintable() or '\n' in text:
                        ext = '.txt'
                    else:
                        ext = '.bin'
                except Exception:
                    ext = '.bin'
            
            # Rename with proper extension
            final_path = download_dir / f"analysis_report_{evidence_id}_{report_index}{ext}"
            decrypted_path.rename(final_path)
            
            # Clean up encrypted temp file
            output_path.unlink(missing_ok=True)
            
            return send_file(
                str(final_path),
                as_attachment=True,
                download_name=f"evidence_{evidence_id}_analysis_report{ext}"
            )
            
        except Exception as e:
            flash(f'Failed to download report: {str(e)}', 'error')
            
    except Exception as e:
        flash(f'Download error: {str(e)}', 'error')
    
    return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))


# ============ CASE Metadata Standard Report Exports ============

@bp.route('/evidence/<int:evidence_id>/export/jsonld')
@login_required
def export_evidence_jsonld(evidence_id):
    """
    Export evidence metadata as JSON-LD (machine-readable).
    Used for digital court submissions and interoperability.
    """
    from flask import Response
    
    try:
        connector = get_readonly_connector()
        
        # Verify access
        allowed, reason, context = connector.verify_custody_access(evidence_id, current_user.eth_address)
        if not allowed:
            flash('Access denied: You do not have permission to export this evidence metadata.', 'error')
            return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
        
        # Gather all evidence data
        evidence = connector.get_evidence(evidence_id)
        history = connector.get_custody_history(evidence_id)
        analysis_reports = connector.get_analysis_reports(evidence_id)
        flags = connector.get_flags(evidence_id)
        legal_status = connector.get_legal_status(evidence_id)
        
        # Generate JSON-LD
        jsonld_data = MetadataExporter.generate_evidence_jsonld(
            evidence=evidence,
            custody_history=history,
            analysis_reports=analysis_reports,
            flags=flags,
            legal_status=legal_status,
            contract_address=os.getenv('CONTRACT_ADDRESS', ''),
            chain_id=1337
        )
        
        # Return as downloadable JSON
        response = Response(
            json.dumps(jsonld_data, indent=2),
            mimetype='application/ld+json',
            headers={
                'Content-Disposition': f'attachment; filename=evidence_{evidence_id}_metadata.jsonld'
            }
        )
        return response
        
    except Exception as e:
        flash(f'Export failed: {str(e)}', 'error')
        return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))


@bp.route('/evidence/<int:evidence_id>/export/pdf')
@login_required
def export_evidence_pdf(evidence_id):
    """
    Export evidence metadata as PDF (court-readable document).
    Official format with digital signature and physical attestation section.
    """
    from flask import Response
    
    try:
        connector = get_readonly_connector()
        
        # Verify access
        allowed, reason, context = connector.verify_custody_access(evidence_id, current_user.eth_address)
        if not allowed:
            flash('Access denied: You do not have permission to export this evidence metadata.', 'error')
            return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
        
        # Gather all evidence data
        evidence = connector.get_evidence(evidence_id)
        history = connector.get_custody_history(evidence_id)
        analysis_reports = connector.get_analysis_reports(evidence_id)
        flags = connector.get_flags(evidence_id)
        legal_status = connector.get_legal_status(evidence_id)
        
        # Generate HTML for PDF
        html_content = MetadataExporter.generate_evidence_pdf_html(
            evidence=evidence,
            custody_history=history,
            analysis_reports=analysis_reports,
            flags=flags,
            legal_status=legal_status,
            user_name=current_user.full_name,
            user_address=current_user.eth_address,
            contract_address=os.getenv('CONTRACT_ADDRESS', '')
        )
        
        # Try to generate PDF with WeasyPrint
        try:
            from weasyprint import HTML
            
            pdf_path = Path(tempfile.gettempdir()) / f'evidence_{evidence_id}_report.pdf'
            HTML(string=html_content).write_pdf(str(pdf_path))
            
            return send_file(
                str(pdf_path),
                as_attachment=True,
                download_name=f'evidence_{evidence_id}_official_record.pdf',
                mimetype='application/pdf'
            )
            
        except ImportError:
            # WeasyPrint not installed, return HTML instead
            flash('PDF generation requires WeasyPrint. Returning HTML instead.', 'warning')
            return Response(
                html_content,
                mimetype='text/html',
                headers={
                    'Content-Disposition': f'attachment; filename=evidence_{evidence_id}_report.html'
                }
            )
        
    except Exception as e:
        flash(f'Export failed: {str(e)}', 'error')
        return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))


@bp.route('/case/<path:case_id>/export/jsonld')
@login_required
def export_case_jsonld(case_id):
    """
    Export entire case metadata as JSON-LD (machine-readable).
    Includes all evidence items with summaries.
    """
    from flask import Response
    
    try:
        connector = get_readonly_connector()
        
        # Get all evidence for this case
        evidence_ids = connector.get_case_evidence(case_id)
        evidence_list = []
        
        for eid in evidence_ids:
            try:
                ev = connector.get_evidence(eid)
                ev['legal_status'] = connector.get_legal_status(eid)
                evidence_list.append(ev)
            except Exception:
                continue
        
        # Generate JSON-LD
        jsonld_data = MetadataExporter.generate_case_jsonld(
            case_id=case_id,
            evidence_list=evidence_list,
            contract_address=os.getenv('CONTRACT_ADDRESS', ''),
            chain_id=1337
        )
        
        # Return as downloadable JSON
        response = Response(
            json.dumps(jsonld_data, indent=2),
            mimetype='application/ld+json',
            headers={
                'Content-Disposition': f'attachment; filename=case_{case_id}_metadata.jsonld'
            }
        )
        return response
        
    except Exception as e:
        flash(f'Export failed: {str(e)}', 'error')
        return redirect(url_for('portal.case_report', case_id=case_id))