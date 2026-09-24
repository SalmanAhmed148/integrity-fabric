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
    get_working_node, get_preferred_node, get_capabilities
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
    caps = None
    try:
        # Read this person's live role/department once, purely to pick a
        # cosmetically-appropriate node - functionally any reachable
        # node works identically (see utils.py for why).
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

        caps = get_capabilities(connector, current_user.eth_address)
        is_registrar = getattr(current_user, 'role_label', '') in ('Court Registrar', 'Registrar')
        is_privileged = caps.get('is_chief') or caps.get('is_chief_justice') or getattr(current_user, 'role_label', '') in ('Chief Justice', 'Chief')

        for eid in sorted(ids, reverse=True):
            try:
                ev = connector.get_evidence(eid)
                try:
                    ev['legal_status'] = connector.get_legal_status(eid)
                except Exception:
                    ev['legal_status'] = 'Active' 
                if is_privileged:
                    items.append(ev)
                elif ev['uploader'].lower() == current_user.eth_address.lower() or ev['current_custodian'].lower() == current_user.eth_address.lower():
                    items.append(ev)
                else:
                    # Also show if incoming transfer OR user is in custody history
                    matched = False
                    try:
                        pt = connector.get_pending_transfer(eid)
                        if pt and pt.get('to', '').lower() == current_user.eth_address.lower():
                            items.append(ev)
                            matched = True
                    except Exception:
                        pass
                    if not matched:
                        try:
                            for h in connector.get_custody_history(eid):
                                if h.get('from', '').lower() == current_user.eth_address.lower() or h.get('to', '').lower() == current_user.eth_address.lower():
                                    items.append(ev)
                                    break
                        except Exception:
                            pass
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

    # Live judge check - NEVER read from a stored/portal-side field,
    # since is_judge is chain state and the portal never duplicates it.
    is_judge = False
    try:
        caps = get_capabilities(connector, current_user.eth_address)
        is_judge = bool(caps.get('is_judge') or caps.get('is_chief_justice'))
    except Exception:
        pass

    is_in_court_custody = bool(
        evidence['current_custodian'].lower() != evidence['uploader'].lower()
        and pending is None
        and evidence['status'] not in ('TransferPending',)
    )
    # NOTE: this only checks "custody has moved at least once and isn't
    # mid-transfer" as a soft proxy for "reached court" - it does NOT
    # confirm the current custodian is specifically the court address,
    # since routes.py doesn't currently expose a COURT_ADDRESS constant.
    # Treated as advisory (shown as a warning, not a hard block) below -
    # the contract's own modifiers are the real authority on whether a
    # ruling is allowed.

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
        is_judge=is_judge,
        is_registrar=getattr(current_user, 'role_label', '') in ('Court Registrar', 'Registrar'),
        is_in_court_custody=is_in_court_custody,
        caps=caps,
    )


@bp.route('/evidence/<int:evidence_id>/legal-status', methods=['POST'])
@login_required
def update_legal_status(evidence_id):
    connector_check = get_readonly_connector()
    caps = get_capabilities(connector_check, current_user.eth_address)
    is_registrar = getattr(current_user, 'role_label', '') in ('Court Registrar', 'Registrar')
    is_judge = (caps.get('is_judge') or caps.get('is_chief_justice')) and not is_registrar

    if not (is_judge or is_registrar or caps.get('is_chief')):
        flash('Only a Judge, Court Registrar, or Chief can update legal standing.', 'error')
        return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))

    evidence = connector_check.get_evidence(evidence_id)
    is_custodian = evidence['current_custodian'].lower() == current_user.eth_address.lower()
    if not (is_custodian or caps.get('is_chief')):
        flash('Procedural Rejection: The court does not have custody of this evidence. Custody must be transferred to the judge before entering a ruling.', 'error')
        return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))

    status = request.form.get('legal_status', '').strip()
    reason = request.form.get('ruling_reason', '').strip()

    if not status:
        flash('Select a ruling status.', 'error')
        return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
    if not reason:
        flash('A written ruling reason is required.', 'error')
        return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))

    current_legal = connector_check.get_legal_status(evidence_id)
    if status in ('LegallySuppressed', 'CaseClosed') and current_legal not in ('SubmittedToCourt', 'LegallySuppressed'):
        flash('Procedural Rule: Evidence must first be marked SubmittedToCourt before a judge can issue a dispositive suppression or closure ruling.', 'error')
        return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))

    try:
        connector = get_connector_for_user(current_user)
        receipt = connector.update_legal_status(evidence_id, status)
        if receipt.status and reason:
            try:
                connector.flag_evidence(evidence_id, f"Judicial Ruling [{status}]: {reason}")
            except Exception:
                pass
    except Exception as e:
        flash(f'Ruling failed: {e}', 'error')
        return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))

    if receipt.status:
        flash(f'Judicial ruling recorded on-chain: {status}', 'success')
    else:
        flash(f'Ruling failed on-chain: {receipt.revert_reason or "unknown reason"}', 'error')
    return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))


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


@bp.route('/case/<path:case_id>')
@login_required
def case_report(case_id):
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
        flash(f"Error loading case report for {case_id}: {e}", 'error')
        return redirect(url_for('portal.evidence_list'))


@bp.route('/evidence/<int:evidence_id>/download')
@login_required
def download_evidence(evidence_id):
    from flask import send_file
    connector = get_readonly_connector()
    ev = connector.get_evidence(evidence_id)
    caps = get_capabilities(connector, current_user.eth_address)

    is_custodian = ev['current_custodian'].lower() == current_user.eth_address.lower()
    is_uploader = ev['uploader'].lower() == current_user.eth_address.lower()
    is_chief = caps.get('is_chief')

    if not (is_custodian or is_uploader or is_chief):
        flash('Access Denied: You must be the current custodian or original uploader to download this working copy.', 'error')
        return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))

    try:
        repo_root = Path(__file__).resolve().parent.parent.parent
        retrieved_dir = (repo_root / 'retrieved').resolve()
        retrieved_dir.mkdir(parents=True, exist_ok=True)

        orchestrator = get_orchestrator_for_user(current_user)
        result = orchestrator.retrieve_evidence(evidence_id, output_dir=str(retrieved_dir))
        if result.get('success'):
            abs_file = Path(result['downloaded_to']).resolve()
            
            with open(abs_file, 'rb') as f:
                header_32 = f.read(32)

            if header_32.startswith(b'%PDF'):
                ext = '.pdf'
            elif header_32.startswith(b'\x89PNG'):
                ext = '.png'
            elif header_32.startswith(b'\xff\xd8\xff'):
                ext = '.jpg'
            elif header_32.startswith(b'PK\x03\x04'):
                ext = '.zip'
            elif header_32.startswith(b'\xd4\xc3\xb2\xa1') or header_32.startswith(b'\n\r\r\n'):
                ext = '.pcap'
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
        flash(f"Download error: {e}", 'error')
    return redirect(url_for('portal.evidence_detail', evidence_id=evidence_id))
