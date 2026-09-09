"""
routes.py - Core portal routes for Integrity Fabric.
"""

import os
import tempfile
from pathlib import Path

from flask import (
    Blueprint, render_template, redirect, url_for, request, flash, current_app
)
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename

from .utils import (
    get_orchestrator_for_user, get_connector_for_user, get_readonly_connector,
    get_working_node
)

bp = Blueprint('portal', __name__)

MAX_EVIDENCE_LIST = 50  # cap the "recent evidence" scan for portal responsiveness


@bp.route('/')
@login_required
def dashboard():
    from pathlib import Path
    keystore_missing = not Path(current_user.keystore_dir).exists()

    node_status = None
    node_error = None
    try:
        label, rpc_url, ipfs_host, ipfs_port = get_working_node()
        node_status = label
    except Exception as e:
        node_error = str(e)

    evidence_count = None
    chief_address = None
    if node_status:
        try:
            connector = get_readonly_connector()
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
            flash(f'Submission failed before reaching the chain: {e}', 'error')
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

        for eid in sorted(ids, reverse=True):
            try:
                items.append(connector.get_evidence(eid))
            except Exception:
                continue
    except Exception as e:
        error = str(e)

    return render_template('evidence_list.html', items=items, search_case=search_case, error=error)


@bp.route('/evidence/<int:evidence_id>')
@login_required
def evidence_detail(evidence_id):
    try:
        connector = get_readonly_connector()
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

    except Exception as e:
        flash(f'Could not load evidence #{evidence_id}: {e}', 'error')
        return redirect(url_for('portal.evidence_list'))

    is_current_custodian = (
        evidence['current_custodian'].lower() == current_user.eth_address.lower()
    )
    is_pending_recipient = bool(
        pending and pending['to'].lower() == current_user.eth_address.lower()
    )
    is_pending_sender = bool(
        pending and pending['from'].lower() == current_user.eth_address.lower()
    )

    return render_template(
        'evidence_detail.html',
        evidence=evidence,
        history=history,
        pending=pending,
        flags=flags,
        legal_status=legal_status,
        is_current_custodian=is_current_custodian,
        is_pending_recipient=is_pending_recipient,
        is_pending_sender=is_pending_sender,
    )


@bp.route('/evidence/<int:evidence_id>/transfer', methods=['POST'])
@login_required
def initiate_transfer(evidence_id):
    to_address = request.form.get('to_address', '').strip()
    reason = request.form.get('reason', '').strip() or 'Transfer'

    try:
        connector = get_connector_for_user(current_user)
        receipt = connector.initiate_custody_transfer(evidence_id, to_address, reason)
        if receipt.status:
            flash('Transfer initiated - awaiting recipient acceptance.', 'success')
        else:
            flash(f'Transfer failed: {receipt.revert_reason or "unknown reason"}', 'error')
    except Exception as e:
        flash(f'Transfer failed: {e}', 'error')

    return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))


@bp.route('/evidence/<int:evidence_id>/accept', methods=['POST'])
@login_required
def accept_transfer(evidence_id):
    try:
        connector = get_connector_for_user(current_user)
        receipt = connector.accept_custody_transfer(evidence_id)
        if receipt.status:
            flash('Custody transfer accepted - custody has moved to you.', 'success')
        else:
            flash(f'Accept failed: {receipt.revert_reason or "unknown reason"}', 'error')
    except Exception as e:
        flash(f'Accept failed: {e}', 'error')

    return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))


@bp.route('/evidence/<int:evidence_id>/reject', methods=['POST'])
@login_required
def reject_transfer(evidence_id):
    try:
        connector = get_connector_for_user(current_user)
        receipt = connector.reject_custody_transfer(evidence_id)
        if receipt.status:
            flash('Custody transfer rejected. Custody remains with the sender.', 'success')
        else:
            flash(f'Reject failed: {receipt.revert_reason or "unknown reason"}', 'error')
    except Exception as e:
        flash(f'Reject failed: {e}', 'error')

    return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))


@bp.route('/evidence/<int:evidence_id>/cancel', methods=['POST'])
@login_required
def cancel_transfer(evidence_id):
    try:
        connector = get_connector_for_user(current_user)
        receipt = connector.cancel_custody_transfer(evidence_id)
        if receipt.status:
            flash('Pending transfer cancelled.', 'success')
        else:
            flash(f'Cancel failed: {receipt.revert_reason or "unknown reason"}', 'error')
    except Exception as e:
        flash(f'Cancel failed: {e}', 'error')

    return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))


@bp.route('/evidence/<int:evidence_id>/flag', methods=['POST'])
@login_required
def flag_evidence(evidence_id):
    reason = request.form.get('reason', '').strip()
    if not reason:
        flash('A reason is required to flag evidence.', 'error')
        return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))

    try:
        connector = get_connector_for_user(current_user)
        receipt = connector.flag_evidence(evidence_id, reason)
        if receipt.status:
            flash('Evidence flagged.', 'success')
        else:
            flash(f'Flag failed: {receipt.revert_reason or "unknown reason"}', 'error')
    except Exception as e:
        flash(f'Flag failed: {e}', 'error')

    return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))


@bp.route('/verify', methods=['GET', 'POST'])
def public_verify():
    """
    Public, unauthenticated verification page - matches the Tier 3 access
    model from the Semester 8 plan: anyone can check integrity + legal
    status by evidence ID, without seeing sensitive case metadata.

    Also supports the actual "drag-and-drop verification experience"
    described in the thesis: upload a file alongside an Evidence ID and
    get a direct PASS/FAIL on whether that exact file matches the
    on-chain record - this is the real tamper-detection check, not just
    a lookup of what hash is on file.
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
            flash(f'Could not find evidence #{eid}: {e}', 'error')
            return render_template('public_verify.html', result=None, evidence_id=evidence_id_raw)

        # Optional file upload: hash it locally and compare to the
        # on-chain record. This is the actual tamper check - a plain
        # lookup only shows what hash IS on record, this proves whether
        # a specific file matches it.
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
