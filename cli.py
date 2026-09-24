#!/usr/bin/env python3
"""
cli.py - Command Line Interface for Integrity Fabric

CUSTODY TRANSFER IS NOW TWO-STEP (Semester 8):
  python cli.py transfer --id 1 --to 0x... --reason "..."   (sender initiates)
  python cli.py accept-transfer --id 1                       (recipient accepts)
  python cli.py reject-transfer --id 1                       (recipient declines)
  python cli.py cancel-transfer --id 1                       (sender backs out)
Custody only actually moves on accept-transfer. `get --id N` shows any
pending transfer alongside the completed custody history.

SIGNING (per-node/per-person auto-signing, Semester 8): commands that sign
transactions resolve WHO signs automatically, in this order:
  1. --private-key, if given explicitly - always wins.
  2. LOCAL_KEYSTORE_DIR (+ LOCAL_ADDRESS, LOCAL_PASSPHRASE_FILE) in .env -
     THIS machine's own personal identity. Set this on an individual
     investigator's/admin's/judge's own laptop so cli.py auto-signs as
     THEM, with no key ever typed.
  3. NODE_ROLE in .env (police/forensic/court) - falls back to that
     infrastructure node's own keystore/address, matching who
     start-node.sh already unlocks that node as.
  4. The Chief's keystore, as a last resort.
Run `python cli.py status` to see which identity would be used before
signing anything real - or just watch the "Signing as: ..." line that
every signing command now prints.

Author: Integrity Fabric Team
Version: 1.4.0 (Semester 8 - per-node/per-person auto-signing)
"""

import os
import sys
import json
import argparse
from pathlib import Path
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).parent))

from app.backend.hasher import FileHasher
from app.backend.storage import IPFSStorage
from app.backend.connector import BlockchainConnector, is_valid_private_key
from app.backend.orchestrator import EvidenceOrchestrator


load_dotenv()

CONTRACT_ADDRESS = os.getenv('CONTRACT_ADDRESS', '')
BLOCKCHAIN_URL = os.getenv('BLOCKCHAIN_URL', 'http://localhost:8545')
IPFS_HOST = os.getenv('IPFS_HOST', 'localhost')
IPFS_PORT = int(os.getenv('IPFS_PORT', '5001'))
CHIEF_PRIVATE_KEY = os.getenv('CHIEF_PRIVATE_KEY', '')
CHIEF_ADDRESS = os.getenv('CHIEF_ADDRESS', '')


def print_header(title: str):
    print(f"\n{'='*70}")
    print(f"  {title}")
    print(f"{'='*70}")


def print_success(message: str):
    print(f"  ✓ {message}")


def print_error(message: str):
    print(f"  ✗ {message}")


def print_info(label: str, value: str):
    print(f"  {label:<20} {value}")


def sign_with_key_or_keystore(connector: BlockchainConnector, explicit_key: str) -> str:
    """
    Set the connector's signing account using the auto-signing resolution
    chain (see connector.py's set_account_auto docstring for the full
    priority order): explicit key > this machine's own LOCAL_KEYSTORE_DIR
    identity > this node's NODE_ROLE identity > the Chief's keystore as a
    last resort. Prints which identity was resolved so nobody signs a
    transaction as the wrong person without realizing it.
    """
    resolved = connector.set_account_auto(explicit_key)
    print(f"  Signing as: {resolved}")
    return resolved


def cmd_submit(args):
    """Submit evidence to the system."""
    print_header("SUBMITTING EVIDENCE")

    if not args.file or not Path(args.file).exists():
        print_error(f"File not found: {args.file}")
        return 1

    if not args.case:
        print_error("Case ID is required")
        return 1

    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required. Set CONTRACT_ADDRESS in .env or use --contract")
        return 1

    orchestrator = EvidenceOrchestrator(
        contract_address=contract_address,
        blockchain_url=args.blockchain or BLOCKCHAIN_URL,
        ipfs_host=args.ipfs or IPFS_HOST,
        ipfs_port=IPFS_PORT
    )

    def progress(msg):
        print(f"  {msg}")

    orchestrator.set_progress_callback(progress)

    private_key = args.private_key or CHIEF_PRIVATE_KEY
    try:
        orchestrator.initialize_contract(contract_address, private_key)
    except Exception as e:
        print_error(f"Failed to set up signing account: {e}")
        print_error("Tried --private-key / CHIEF_PRIVATE_KEY, then the Chief keystore - both failed.")
        return 1

    result = orchestrator.submit_evidence(
        file_path=args.file,
        case_id=args.case,
        private_key=None
    )

    result.print_summary()

    if args.output:
        with open(args.output, 'w') as f:
            json.dump(result.to_dict(), f, indent=2, default=str)
        print_success(f"Result saved to {args.output}")

    return 0 if result.success else 1


def cmd_verify(args):
    """Verify evidence integrity."""
    print_header("VERIFYING EVIDENCE")

    if not args.file or not Path(args.file).exists():
        print_error(f"File not found: {args.file}")
        return 1

    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1

    orchestrator = EvidenceOrchestrator(
        contract_address=contract_address,
        blockchain_url=args.blockchain or BLOCKCHAIN_URL,
        ipfs_host=args.ipfs or IPFS_HOST
    )

    try:
        orchestrator.initialize_contract(contract_address, CHIEF_PRIVATE_KEY)
    except Exception as e:
        print_error(f"Failed to set up contract connection: {e}")
        return 1

    print(f"\n  Verifying evidence ID {args.id} against file...")
    result = orchestrator.verify_evidence(args.id, args.file)

    print(f"\n  {'='*50}")
    if result.get('verified'):
        print("  ✓✓✓ VERIFICATION SUCCESSFUL ✓✓✓")
    else:
        print("  ✗✗✗ VERIFICATION FAILED ✗✗✗")
    print(f"  {'='*50}")

    print_info("Evidence ID", str(result.get('evidence_id', 'N/A')))
    print_info("Hash Match", "Yes" if result.get('hash_match') else "No")
    print_info("IPFS Available", "Yes" if result.get('ipfs_available') else "No")
    print_info("Case ID", result.get('case_id', 'N/A'))
    print_info("Status", result.get('status', 'N/A'))

    if not result.get('verified'):
        print(f"\n  Provided Hash: {result.get('provided_hash', 'N/A')[:40]}...")
        print(f"  Stored Hash:   {result.get('stored_hash', 'N/A')[:40]}...")

    print()
    return 0 if result.get('verified') else 1


def cmd_get(args):
    """Get evidence details, including any pending transfer."""
    print_header(f"EVIDENCE DETAILS (ID: {args.id})")

    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1

    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.load_contract(contract_address)
    bc_status = connector.connect()

    try:
        evidence = connector.get_evidence(args.id)

        print("\n  --- Evidence Information ---")
        print_info("Evidence ID", str(evidence['id']))
        print_info("Case ID", evidence['case_id'])
        print_info("Custody Status", evidence['status'])
        try:
            legal_status = connector.get_legal_status(args.id)
            print_info("Legal Status", legal_status)
        except Exception:
            pass  # older contract without evidenceStatus feature - skip silently
        print_info("File Hash", evidence['file_hash'][:50] + "...")
        print_info("IPFS CID", evidence['ipfs_cid'])
        print_info("Uploader", evidence['uploader'])
        print_info("Current Custodian", evidence['current_custodian'])
        print_info("Timestamp", str(evidence['timestamp']))

        # Pending transfer (two-step handshake)
        try:
            pending = connector.get_pending_transfer(args.id)
            if pending:
                print("\n  --- PENDING CUSTODY TRANSFER (awaiting recipient action) ---")
                print_info("From", pending['from'])
                print_info("To", pending['to'])
                print_info("Reason", pending['reason'])
                print_info("Initiated At", str(pending['initiated_at']))
                print("  (recipient must run accept-transfer or reject-transfer;")
                print("   sender may run cancel-transfer)")
        except Exception:
            pass  # older contract without the handshake feature - skip silently

        # Dispute flags
        try:
            flags = connector.get_flags(args.id)
            if flags:
                print(f"\n  --- DISPUTE FLAGS ({len(flags)}) ---")
                for i, f in enumerate(flags, 1):
                    print(f"  Flag #{i}: by {f['flagged_by'][:20]}... at {f['timestamp']}")
                    print(f"    Reason: {f['reason']}")
        except Exception:
            pass  # older contract without flagging - skip silently

        history = connector.get_custody_history(args.id)
        if history:
            print(f"\n  --- Completed Custody History ({len(history)} transfers) ---")
            for i, h in enumerate(history, 1):
                print(f"  Transfer #{i}:")
                print(f"    From: {h['from'][:20]}...")
                print(f"    To:   {h['to'][:20]}...")
                print(f"    When: {h['timestamp']}")
                print(f"    Why:  {h['reason']}")
        else:
            print("\n  --- No completed custody transfers ---")

        print()
        return 0

    except Exception as e:
        print_error(f"Failed to get evidence: {e}")
        return 1


def cmd_list(args):
    """List evidence for a case."""
    print_header(f"EVIDENCE LIST FOR CASE: {args.case}")

    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1

    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    bc_status = connector.connect()
    connector.load_contract(contract_address)
    try:
        evidence_ids = connector.get_case_evidence(args.case)

        if not evidence_ids:
            print(f"\n  No evidence found for case {args.case}")
            return 0

        print(f"\n  Found {len(evidence_ids)} evidence item(s):\n")

        for eid in evidence_ids:
            try:
                evidence = connector.get_evidence(eid)
                print(f"  Evidence #{eid}:")
                print(f"    Status: {evidence['status']}")
                print(f"    Hash:   {evidence['file_hash'][:40]}...")
                print(f"    CID:    {evidence['ipfs_cid'][:40]}...")
                print(f"    Time:   {evidence['timestamp']}")
                print()
            except:
                print(f"  Evidence #{eid}: [Unable to retrieve details]")

        return 0

    except Exception as e:
        print_error(f"Failed to list evidence: {e}")
        return 1


def _retry_connect(check_fn, max_wait=25, interval=2, label=""):
    """Retry a connectivity check until it succeeds or max_wait seconds pass."""
    import time
    start = time.time()
    result = check_fn()
    attempt = 1
    while not result.get('connected') and (time.time() - start) < max_wait:
        attempt += 1
        print(f"  ...not ready yet, retrying{f' ({label})' if label else ''} "
              f"(attempt {attempt}, {int(time.time() - start)}s elapsed)...")
        time.sleep(interval)
        result = check_fn()
    return result


def cmd_status(args):
    """Check system status."""
    print_header("SYSTEM STATUS CHECK")

    print("\n  Testing Blockchain Connection...")
    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    bc_status = _retry_connect(connector.connect, label="blockchain")

    if bc_status['connected']:
        print_success("Blockchain connected")
        print_info("  Block Number", str(bc_status['block_number']))
        print_info("  Chain ID", str(bc_status['chain_id']))
        print_info("  Gas Price", str(bc_status['gas_price']))
    else:
        print_error(f"Blockchain connection failed: {bc_status.get('error')}")

    print("\n  Testing IPFS Connection...")
    storage = IPFSStorage(host=args.ipfs or IPFS_HOST, port=IPFS_PORT)
    ipfs_status = _retry_connect(storage.test_connection, label="IPFS")

    if ipfs_status['connected']:
        print_success("IPFS connected")
        print_info("  Version", ipfs_status['version'])
        print_info("  Node ID", ipfs_status['node_id'][:30] + "...")
    else:
        print_error(f"IPFS connection failed: {ipfs_status.get('error')}")

    contract_address = args.contract or CONTRACT_ADDRESS
    if contract_address and bc_status['connected']:
        print(f"\n  Checking Contract ({contract_address[:20]}...)...")
        try:
            connector.load_contract(contract_address)
            evidence_count = connector.get_evidence_count()
            chief = connector.get_chief()
            print_success("Contract accessible")
            print_info("  Evidence Count", str(evidence_count))
            print_info("  Chief", chief[:30] + "...")
        except Exception as e:
            print_error(f"Contract check failed: {e}")

    print()
    return 0


def cmd_hash(args):
    """Calculate hash of a file."""
    print_header("FILE HASH CALCULATION")

    if not args.file or not Path(args.file).exists():
        print_error(f"File not found: {args.file}")
        return 1

    hasher = FileHasher()
    result = hasher.calculate_hash_with_metadata(args.file)

    print(f"\n  File:     {result['file_name']}")
    print(f"  Path:     {result['file_path']}")
    print(f"  Size:     {result['file_size_human']}")
    print(f"  Algorithm: {result['algorithm']}")
    print(f"\n  {'='*60}")
    print(f"  HASH: {result['hash']}")
    print(f"  {'='*60}\n")

    return 0


def cmd_transfer(args):
    """Initiate a custody transfer (step 1 of 2 - does NOT move custody yet)."""
    print_header("INITIATING CUSTODY TRANSFER")

    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1

    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    bc_status = connector.connect()

    try:
        # Must be signed by the CURRENT custodian of this evidence.
        sign_with_key_or_keystore(connector, args.private_key or CHIEF_PRIVATE_KEY)
    except Exception as e:
        print_error(f"Failed to set up signing account: {e}")
        return 1

    connector.load_contract(contract_address)

    try:
        print(f"\n  Initiating transfer for evidence #{args.id}...")
        print(f"  To: {args.to}")
        print(f"  Reason: {args.reason}")
        print(f"  NOTE: custody will NOT move until the recipient runs 'accept-transfer'.")

        receipt = connector.initiate_custody_transfer(
            evidence_id=args.id,
            to_address=args.to,
            reason=args.reason
        )

        if receipt.status:
            print_success("Transfer initiated - awaiting recipient acceptance!")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
            print_info("Block", str(receipt.block_number))
            print_info("Gas Used", str(receipt.gas_used))
            print(f"\n  The recipient must now run:")
            print(f"    python cli.py accept-transfer --id {args.id} --private-key <their key>")
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")

        print()
        return 0 if receipt.status else 1

    except Exception as e:
        print_error(f"Transfer initiation failed: {e}")
        return 1


def cmd_accept_transfer(args):
    """Accept a pending custody transfer (step 2 - this moves custody)."""
    print_header("ACCEPTING CUSTODY TRANSFER")

    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1

    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    bc_status = connector.connect()

    try:
        # This must be signed by the DESIGNATED RECIPIENT, who is usually
        # NOT the Chief - pass --private-key explicitly for them.
        sign_with_key_or_keystore(connector, args.private_key or CHIEF_PRIVATE_KEY)
    except Exception as e:
        print_error(f"Failed to set up signing account: {e}")
        return 1

    connector.load_contract(contract_address)

    try:
        pending = connector.get_pending_transfer(args.id)
        if pending:
            print_info("Transfer from", pending['from'])
            print_info("Transfer to", pending['to'])
            print_info("Reason", pending['reason'])
        else:
            print_error(f"No pending transfer found for evidence #{args.id}")
            return 1

        receipt = connector.accept_custody_transfer(evidence_id=args.id)

        if receipt.status:
            print_success("Custody transfer accepted - custody has now moved!")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
            print_info("Block", str(receipt.block_number))
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")

        print()
        return 0 if receipt.status else 1

    except Exception as e:
        print_error(f"Accept failed: {e}")
        print_error("Common cause: you signed with an account that isn't the designated recipient.")
        return 1


def cmd_reject_transfer(args):
    """Reject a pending custody transfer (recipient declines; custody stays put)."""
    print_header("REJECTING CUSTODY TRANSFER")

    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1

    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    bc_status = connector.connect()

    try:
        sign_with_key_or_keystore(connector, args.private_key or CHIEF_PRIVATE_KEY)
    except Exception as e:
        print_error(f"Failed to set up signing account: {e}")
        return 1

    connector.load_contract(contract_address)

    try:
        receipt = connector.reject_custody_transfer(evidence_id=args.id)

        if receipt.status:
            print_success("Custody transfer rejected - custody remains with the original sender.")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
            print_info("Block", str(receipt.block_number))
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")

        print()
        return 0 if receipt.status else 1

    except Exception as e:
        print_error(f"Reject failed: {e}")
        return 1


def cmd_cancel_transfer(args):
    """Cancel a pending custody transfer you initiated (sender backs out)."""
    print_header("CANCELLING CUSTODY TRANSFER")

    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1

    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    bc_status = connector.connect()

    try:
        sign_with_key_or_keystore(connector, args.private_key or CHIEF_PRIVATE_KEY)
    except Exception as e:
        print_error(f"Failed to set up signing account: {e}")
        return 1

    connector.load_contract(contract_address)

    try:
        receipt = connector.cancel_custody_transfer(evidence_id=args.id)

        if receipt.status:
            print_success("Pending transfer cancelled.")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
            print_info("Block", str(receipt.block_number))
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")

        print()
        return 0 if receipt.status else 1

    except Exception as e:
        print_error(f"Cancel failed: {e}")
        return 1


def cmd_appoint_admin(args):
    """Appoint a Department Admin. Chief-only."""
    print_header("APPOINTING DEPARTMENT ADMIN")

    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1

    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.connect()

    try:
        sign_with_key_or_keystore(connector, args.private_key or CHIEF_PRIVATE_KEY)
    except Exception as e:
        print_error(f"Failed to set up signing account (chief only): {e}")
        return 1

    connector.load_contract(contract_address)

    try:
        print_info("Admin Address", args.address)
        print_info("Department", args.department)
        receipt = connector.appoint_department_admin(args.address, args.department)
        if receipt.status:
            print_success("Department admin appointed!")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")
        return 0 if receipt.status else 1
    except Exception as e:
        print_error(f"Appoint failed: {e}")
        return 1


def cmd_revoke_admin(args):
    """Revoke a Department Admin's privileges. Chief-only."""
    print_header("REVOKING DEPARTMENT ADMIN")

    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1

    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.connect()

    try:
        sign_with_key_or_keystore(connector, args.private_key or CHIEF_PRIVATE_KEY)
    except Exception as e:
        print_error(f"Failed to set up signing account (chief only): {e}")
        return 1

    connector.load_contract(contract_address)

    try:
        receipt = connector.revoke_department_admin(args.address)
        if receipt.status:
            print_success("Department admin privileges revoked.")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")
        return 0 if receipt.status else 1
    except Exception as e:
        print_error(f"Revoke failed: {e}")
        return 1


def cmd_whitelist_by_admin(args):
    """Whitelist an investigator into the CALLING admin's own department."""
    print_header("WHITELISTING INVESTIGATOR (DEPARTMENT ADMIN)")

    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1

    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.connect()

    try:
        # No forced --private-key anymore: if this Department Admin has
        # their own LOCAL_KEYSTORE_DIR configured (recommended) or is
        # running this on a NODE_ROLE machine that happens to be their
        # own identity, it auto-resolves. Falling all the way back to the
        # Chief keystore here is a safe no-op - the on-chain check will
        # simply reject it with "not a department admin".
        sign_with_key_or_keystore(connector, args.private_key)
    except Exception as e:
        print_error(f"Failed to set up signing account: {e}")
        return 1

    connector.load_contract(contract_address)

    try:
        print_info("Address", args.address)
        print_info("Name", args.name)
        print_info("Role", args.role)
        print_info("Badge ID", args.badge)
        print("  (department is inferred on-chain from the signer's own admin assignment)")

        receipt = connector.whitelist_investigator_by_admin(
            address=args.address, name=args.name, role=args.role, badge_id=args.badge
        )
        if receipt.status:
            print_success("Investigator whitelisted into your department!")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")
        return 0 if receipt.status else 1
    except Exception as e:
        print_error(f"Whitelist failed: {e}")
        print_error("Common cause: signer is not an appointed Department Admin - "
                     "check LOCAL_KEYSTORE_DIR / NODE_ROLE resolved to the right identity above.")
        return 1


def cmd_remove_by_admin(args):
    """Remove an investigator from the CALLING admin's own department."""
    print_header("REMOVING INVESTIGATOR (DEPARTMENT ADMIN)")

    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1

    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.connect()

    try:
        sign_with_key_or_keystore(connector, args.private_key)
    except Exception as e:
        print_error(f"Failed to set up signing account: {e}")
        return 1

    connector.load_contract(contract_address)

    try:
        receipt = connector.remove_investigator_by_admin(args.address)
        if receipt.status:
            print_success("Investigator removed from your department.")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")
        return 0 if receipt.status else 1
    except Exception as e:
        print_error(f"Remove failed: {e}")
        print_error("Common cause: investigator is not in your department, or signer is not an admin.")
        return 1


def cmd_whitelist_judge(args):
    """Whitelist a judge's own individual account. Chief-only."""
    print_header("WHITELISTING JUDGE")

    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1

    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.connect()

    try:
        sign_with_key_or_keystore(connector, args.private_key or CHIEF_PRIVATE_KEY)
    except Exception as e:
        print_error(f"Failed to set up signing account (chief only): {e}")
        return 1

    connector.load_contract(contract_address)

    try:
        print_info("Judge Address", args.address)
        print_info("Name", args.name)
        receipt = connector.whitelist_judge(args.address, args.name)
        if receipt.status:
            print_success("Judge whitelisted with their own individual account!")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")
        return 0 if receipt.status else 1
    except Exception as e:
        print_error(f"Whitelist failed: {e}")
        return 1


def cmd_remove_judge(args):
    """Remove a judge's account. Chief-only."""
    print_header("REMOVING JUDGE")

    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1

    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.connect()

    try:
        sign_with_key_or_keystore(connector, args.private_key or CHIEF_PRIVATE_KEY)
    except Exception as e:
        print_error(f"Failed to set up signing account (chief only): {e}")
        return 1

    connector.load_contract(contract_address)

    try:
        receipt = connector.remove_judge(args.address)
        if receipt.status:
            print_success("Judge account removed.")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")
        return 0 if receipt.status else 1
    except Exception as e:
        print_error(f"Remove failed: {e}")
        return 1


def cmd_suspend_judge(args):
    """Temporarily suspend a judge (chief-only). Reversible via reinstate-judge."""
    print_header("SUSPENDING JUDGE")
    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1
    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.connect()
    try:
        sign_with_key_or_keystore(connector, args.private_key or CHIEF_PRIVATE_KEY)
    except Exception as e:
        print_error(f"Failed to set up signing account (chief only): {e}")
        return 1
    connector.load_contract(contract_address)
    try:
        receipt = connector.suspend_judge(args.address)
        if receipt.status:
            print_success("Judge suspended. Use reinstate-judge to restore.")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")
        return 0 if receipt.status else 1
    except Exception as e:
        print_error(f"Suspend failed: {e}")
        return 1


def cmd_reinstate_judge(args):
    """Reinstate a previously suspended judge (chief-only)."""
    print_header("REINSTATING JUDGE")
    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1
    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.connect()
    try:
        sign_with_key_or_keystore(connector, args.private_key or CHIEF_PRIVATE_KEY)
    except Exception as e:
        print_error(f"Failed to set up signing account (chief only): {e}")
        return 1
    connector.load_contract(contract_address)
    try:
        receipt = connector.reinstate_judge(args.address)
        if receipt.status:
            print_success("Judge reinstated.")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")
        return 0 if receipt.status else 1
    except Exception as e:
        print_error(f"Reinstate failed: {e}")
        return 1


def cmd_suspend_investigator(args):
    """Temporarily suspend an investigator (chief-only). Preserves their record for reinstatement."""
    print_header("SUSPENDING INVESTIGATOR")
    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1
    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.connect()
    try:
        sign_with_key_or_keystore(connector, args.private_key or CHIEF_PRIVATE_KEY)
    except Exception as e:
        print_error(f"Failed to set up signing account (chief only): {e}")
        return 1
    connector.load_contract(contract_address)
    try:
        receipt = connector.suspend_investigator(args.address)
        if receipt.status:
            print_success("Investigator suspended. Name/role/badge preserved - use reinstate-investigator to restore.")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")
        return 0 if receipt.status else 1
    except Exception as e:
        print_error(f"Suspend failed: {e}")
        return 1


def cmd_reinstate_investigator(args):
    """Reinstate a previously suspended investigator (chief-only). No need to re-supply details."""
    print_header("REINSTATING INVESTIGATOR")
    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1
    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.connect()
    try:
        sign_with_key_or_keystore(connector, args.private_key or CHIEF_PRIVATE_KEY)
    except Exception as e:
        print_error(f"Failed to set up signing account (chief only): {e}")
        return 1
    connector.load_contract(contract_address)
    try:
        receipt = connector.reinstate_investigator(args.address)
        if receipt.status:
            print_success("Investigator reinstated using their preserved record.")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")
        return 0 if receipt.status else 1
    except Exception as e:
        print_error(f"Reinstate failed: {e}")
        return 1


def cmd_suspend_by_admin(args):
    """Suspend an investigator within YOUR department (department admin only)."""
    print_header("SUSPENDING INVESTIGATOR (DEPARTMENT ADMIN)")
    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1
    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.connect()
    try:
        sign_with_key_or_keystore(connector, args.private_key)
    except Exception as e:
        print_error(f"Failed to set up signing account: {e}")
        return 1
    connector.load_contract(contract_address)
    try:
        receipt = connector.suspend_investigator_by_admin(args.address)
        if receipt.status:
            print_success("Investigator suspended within your department.")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")
        return 0 if receipt.status else 1
    except Exception as e:
        print_error(f"Suspend failed: {e}")
        return 1


def cmd_reinstate_by_admin(args):
    """Reinstate an investigator within YOUR department (department admin only)."""
    print_header("REINSTATING INVESTIGATOR (DEPARTMENT ADMIN)")
    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1
    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.connect()
    try:
        sign_with_key_or_keystore(connector, args.private_key)
    except Exception as e:
        print_error(f"Failed to set up signing account: {e}")
        return 1
    connector.load_contract(contract_address)
    try:
        receipt = connector.reinstate_investigator_by_admin(args.address)
        if receipt.status:
            print_success("Investigator reinstated within your department.")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")
        return 0 if receipt.status else 1
    except Exception as e:
        print_error(f"Reinstate failed: {e}")
        return 1


def cmd_appoint_chief_justice(args):
    """Appoint (or replace) the Chief Justice - the only judge eligible to be a Guardian. Chief-only."""
    print_header("APPOINTING CHIEF JUSTICE")
    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1
    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.connect()
    try:
        sign_with_key_or_keystore(connector, args.private_key or CHIEF_PRIVATE_KEY)
    except Exception as e:
        print_error(f"Failed to set up signing account (chief only): {e}")
        return 1
    connector.load_contract(contract_address)
    try:
        print_info("Judge Address", args.address)
        receipt = connector.appoint_chief_justice(args.address)
        if receipt.status:
            print_success("Chief Justice appointed. This is the only judge eligible to become a Guardian.")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")
        return 0 if receipt.status else 1
    except Exception as e:
        print_error(f"Appointment failed: {e}")
        print_error("Common cause: address is not already a whitelisted judge - run whitelist-judge first.")
        return 1


def cmd_add_guardian(args):
    """Add a Guardian, eligible to force a chief rotation. Must already be a Department Admin or the Chief Justice. Chief-only."""
    print_header("ADDING GUARDIAN")
    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1
    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.connect()
    try:
        sign_with_key_or_keystore(connector, args.private_key or CHIEF_PRIVATE_KEY)
    except Exception as e:
        print_error(f"Failed to set up signing account (chief only): {e}")
        return 1
    connector.load_contract(contract_address)
    try:
        print_info("Address", args.address)
        receipt = connector.add_guardian(args.address)
        if receipt.status:
            print_success("Guardian added.")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")
        return 0 if receipt.status else 1
    except Exception as e:
        print_error(f"Add guardian failed: {e}")
        print_error("Common cause: the address must already be a Department Admin or the Chief Justice.")
        return 1


def cmd_remove_guardian(args):
    """Remove a Guardian. Chief-only."""
    print_header("REMOVING GUARDIAN")
    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1
    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.connect()
    try:
        sign_with_key_or_keystore(connector, args.private_key or CHIEF_PRIVATE_KEY)
    except Exception as e:
        print_error(f"Failed to set up signing account (chief only): {e}")
        return 1
    connector.load_contract(contract_address)
    try:
        receipt = connector.remove_guardian(args.address)
        if receipt.status:
            print_success("Guardian removed.")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")
        return 0 if receipt.status else 1
    except Exception as e:
        print_error(f"Remove guardian failed: {e}")
        return 1


def cmd_propose_chief_rotation(args):
    """Propose a FORCED chief rotation. Must be signed by a Guardian. No cooperation from the current chief required."""
    print_header("PROPOSING FORCED CHIEF ROTATION")
    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1
    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.connect()
    try:
        sign_with_key_or_keystore(connector, args.private_key)
    except Exception as e:
        print_error(f"Failed to set up signing account (must be a guardian): {e}")
        return 1
    connector.load_contract(contract_address)
    try:
        print_info("Proposed New Chief", args.new_chief)
        print("  This does NOT require the current chief's cooperation or signature.")
        receipt = connector.propose_chief_rotation(args.new_chief)
        if receipt.status:
            print_success("Proposal created (your own approval counted automatically).")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
            status = connector.get_chief_proposal_status(block_identifier=receipt.block_number)
            print_info("Approvals so far", f"{status['approvals']} / {status['threshold']}")
            print(f"\n  Other guardians must now run:")
            print(f"    python cli.py approve-chief-rotation")
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")
        return 0 if receipt.status else 1
    except Exception as e:
        print_error(f"Proposal failed: {e}")
        print_error("Common cause: signer is not a guardian.")
        return 1


def cmd_approve_chief_rotation(args):
    """Approve the current pending forced chief rotation proposal. Must be signed by a Guardian."""
    print_header("APPROVING CHIEF ROTATION")
    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1
    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.connect()
    try:
        sign_with_key_or_keystore(connector, args.private_key)
    except Exception as e:
        print_error(f"Failed to set up signing account (must be a guardian): {e}")
        return 1
    connector.load_contract(contract_address)
    try:
        status_before = connector.get_chief_proposal_status()
        if not status_before['is_active']:
            print_error("No active chief rotation proposal to approve.")
            return 1
        print_info("Proposed New Chief", status_before['proposed_chief'])
        print_info("Approvals before this", f"{status_before['approvals']} / {status_before['threshold']}")

        receipt = connector.approve_chief_rotation()
        if receipt.status:
            # Pin this read to the exact block the approval was mined in -
            # querying "latest" immediately after can, in rare cases, read
            # a snapshot that doesn't yet reflect this block, showing a
            # stale "still pending" result even though execution already
            # happened on-chain.
            status_after = connector.get_chief_proposal_status(block_identifier=receipt.block_number)
            if status_after['is_active']:
                print_success(f"Approved. {status_after['approvals']} / {status_after['threshold']} - awaiting more approvals.")
            else:
                print_success("Approved - THRESHOLD REACHED, chief rotation has EXECUTED automatically.")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")
        return 0 if receipt.status else 1
    except Exception as e:
        print_error(f"Approval failed: {e}")
        print_error("Common cause: signer is not a guardian, or already approved this proposal.")
        return 1


def cmd_cancel_chief_rotation(args):
    """Cancel the current pending forced chief rotation proposal. Any single Guardian may cancel."""
    print_header("CANCELLING CHIEF ROTATION PROPOSAL")
    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1
    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.connect()
    try:
        sign_with_key_or_keystore(connector, args.private_key)
    except Exception as e:
        print_error(f"Failed to set up signing account (must be a guardian): {e}")
        return 1
    connector.load_contract(contract_address)
    try:
        receipt = connector.cancel_chief_rotation_proposal()
        if receipt.status:
            print_success("Proposal cancelled.")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")
        return 0 if receipt.status else 1
    except Exception as e:
        print_error(f"Cancel failed: {e}")
        return 1


def cmd_chief_proposal_status(args):
    """Show the current guardian chief-rotation proposal state, if any."""
    print_header("CHIEF ROTATION PROPOSAL STATUS")
    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1
    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.connect()
    connector.load_contract(contract_address)
    try:
        status = connector.get_chief_proposal_status()
        if status['is_active']:
            print_info("Proposed New Chief", status['proposed_chief'])
            print_info("Approvals", f"{status['approvals']} / {status['threshold']}")
        else:
            print_info("Status", "No active proposal")
        print()
        return 0
    except Exception as e:
        print_error(f"Lookup failed: {e}")
        return 1


def cmd_flag_evidence(args):
    """Flag a piece of evidence with a dispute reason."""
    print_header("FLAGGING EVIDENCE")

    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1

    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.connect()

    try:
        sign_with_key_or_keystore(connector, args.private_key or CHIEF_PRIVATE_KEY)
    except Exception as e:
        print_error(f"Failed to set up signing account: {e}")
        return 1

    connector.load_contract(contract_address)

    try:
        print_info("Evidence ID", str(args.id))
        print_info("Reason", args.reason)
        print("  NOTE: this does not change the hash, CID, custody, or legal status -")
        print("  it only adds a permanent, attributable dispute record.")

        receipt = connector.flag_evidence(args.id, args.reason)
        if receipt.status:
            print_success("Evidence flagged.")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")
        return 0 if receipt.status else 1
    except Exception as e:
        print_error(f"Flag failed: {e}")
        return 1


def cmd_submit_analysis_report(args):
    """Submit a Forensic Lab analysis report linked to evidence (no custody change)."""
    print_header("SUBMITTING ANALYSIS REPORT")

    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1

    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.connect()

    try:
        sign_with_key_or_keystore(connector, args.private_key)
    except Exception as e:
        print_error(f"Failed to set up signing account: {e}")
        return 1

    connector.load_contract(contract_address)

    try:
        print_info("Evidence ID", str(args.id))
        print_info("Report CID", args.report_cid)
        print_info("Findings", args.findings)
        print("  NOTE: this does not transfer custody, change the hash, CID, or legal status -")
        print("  it only links a lab analysis report to this evidence item.")

        receipt = connector.submit_analysis_report(args.id, args.report_cid, args.findings)
        if receipt.status:
            print_success("Analysis report submitted.")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")
        return 0 if receipt.status else 1
    except Exception as e:
        print_error(f"Submission failed: {e}")
        print_error("Common cause: signer's department is not ForensicLab.")
        return 1


def cmd_fund(args):
    """Send ETH to an account so it can pay gas for its own transactions."""
    print_header("FUNDING ACCOUNT")

    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.connect()

    try:
        sign_with_key_or_keystore(connector, args.private_key or CHIEF_PRIVATE_KEY)
    except Exception as e:
        print_error(f"Failed to set up signing account (needs its own ETH balance to send from): {e}")
        return 1

    try:
        balance_before = connector.get_account_balance(args.address)
        print_info("Recipient", args.address)
        print_info("Balance before", balance_before['balance_formatted'])
        print_info("Sending", f"{args.amount} ETH")

        receipt = connector.fund_account(args.address, amount_ether=args.amount)

        if receipt.status:
            balance_after = connector.get_account_balance(args.address)
            print_success("Funded successfully!")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
            print_info("Balance after", balance_after['balance_formatted'])
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")

        print()
        return 0 if receipt.status else 1
    except Exception as e:
        print_error(f"Funding failed: {e}")
        return 1


def cmd_get_investigator(args):
    """Look up an address's investigator/admin/judge status directly, without guessing from transaction outcomes."""
    print_header("INVESTIGATOR / ROLE LOOKUP")

    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1

    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.connect()
    connector.load_contract(contract_address)

    try:
        inv = connector.get_investigator(args.address)
        print_info("Address", inv['address'])
        print_info("Name", inv['name'] or "(not whitelisted / never registered)")
        print_info("Role", inv['role'])
        print_info("Badge ID", inv['badge_id'])
        print_info("Whitelisted", "Yes" if inv['is_whitelisted'] else "No")
        print_info("Department", inv['department'])
        print_info("Registered At", str(inv['registered_at']) if inv['registered_at'] else "N/A")

        try:
            admin_of = connector.get_department_admin_of(args.address)
            if admin_of != 'None':
                print_info("Department Admin Of", admin_of)
        except Exception:
            pass  # older contract without this feature

        try:
            is_judge = connector.is_judge(args.address)
            print_info("Is Judge", "Yes" if is_judge else "No")
        except Exception:
            pass

        try:
            balance = connector.get_account_balance(args.address)
            print_info("ETH Balance", balance['balance_formatted'])
        except Exception:
            pass

        print()
        return 0
    except Exception as e:
        print_error(f"Lookup failed: {e}")
        return 1


def cmd_whitelist(args):
    """Whitelist a new investigator."""
    print_header("WHITELISTING INVESTIGATOR")

    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1

    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    bc_status = connector.connect()

    try:
        sign_with_key_or_keystore(connector, args.private_key or CHIEF_PRIVATE_KEY)
    except Exception as e:
        print_error(f"Failed to set up signing account (chief only): {e}")
        return 1

    connector.load_contract(contract_address)

    try:
        print(f"\n  Whitelisting investigator...")
        print_info("Address", args.address)
        print_info("Name", args.name)
        print_info("Role", args.role)
        print_info("Badge ID", args.badge)

        receipt = connector.whitelist_investigator(
            address=args.address,
            name=args.name,
            role=args.role,
            badge_id=args.badge
        )

        if receipt.status:
            print_success("Investigator whitelisted successfully!")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
            print_info("Block", str(receipt.block_number))
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")
            print()
            return 1

        # Optional convenience: fund the new account in the same step, so
        # a freshly-generated keystore isn't left at 0 ETH, unable to pay
        # gas for its own FIRST transaction (a real gap this session
        # uncovered live - genesis only funds Chief/Police/Forensic/Court,
        # nobody whitelisted afterward).
        if args.fund and args.fund > 0:
            print(f"\n  Funding new account with {args.fund} ETH...")
            fund_receipt = connector.fund_account(args.address, amount_ether=args.fund)
            if fund_receipt.status:
                print_success(f"Funded {args.address} with {args.fund} ETH")
            else:
                print_error("Funding transaction failed - fund manually with: python cli.py fund --address <addr> --amount <ETH>")

        print()
        return 0

    except Exception as e:
        print_error(f"Whitelist failed: {e}")
        return 1


def cmd_rotate_chief(args):
    """Transfer the Chief role to a new address (key rotation)."""
    print_header("CHIEF KEY ROTATION")

    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1

    if not args.confirm:
        print_error("This is irreversible: the CURRENT chief permanently loses all")
        print_error("Chief privileges the instant this executes, including the")
        print_error("ability to undo it. Re-run with --confirm to proceed.")
        return 1

    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    bc_status = connector.connect()

    try:
        sign_with_key_or_keystore(connector, args.private_key or CHIEF_PRIVATE_KEY)
    except Exception as e:
        print_error(f"Failed to set up signing account (must be CURRENT chief): {e}")
        return 1

    connector.load_contract(contract_address)

    try:
        current_chief = connector.get_chief()
        print_info("Current Chief", current_chief)
        print_info("New Chief", args.new_chief)
        print()
        print("  Rotating...")

        receipt = connector.transfer_chief(new_chief_address=args.new_chief)

        if receipt.status:
            print_success("Chief role transferred successfully!")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
            print_info("Block", str(receipt.block_number))
            print()
            print("  NOTE: the OLD chief address has been automatically de-whitelisted.")
            print("  Update CHIEF_ADDRESS in .env, and have the new chief generate/use")
            print("  their own keystore for future signing.")
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")

        print()
        return 0 if receipt.status else 1

    except Exception as e:
        print_error(f"Chief rotation failed: {e}")
        return 1


def cmd_set_legal_status(args):
    """Update the legal disposition of a piece of evidence."""
    print_header("UPDATE LEGAL STATUS")

    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1

    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    bc_status = connector.connect()

    try:
        sign_with_key_or_keystore(connector, args.private_key or CHIEF_PRIVATE_KEY)
    except Exception as e:
        print_error(f"Failed to set up signing account: {e}")
        return 1

    connector.load_contract(contract_address)

    try:
        print_info("Evidence ID", str(args.id))
        print_info("New Legal Status", args.new_status)
        receipt = connector.update_legal_status(args.id, args.new_status)

        if receipt.status:
            print_success("Legal status updated successfully!")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
            print_info("Block", str(receipt.block_number))
        else:
            print_error(f"Transaction failed: {receipt.revert_reason or 'unknown reason'}")

        print()
        return 0 if receipt.status else 1

    except Exception as e:
        print_error(f"Failed to update legal status: {e}")
        return 1


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description='Integrity Fabric - Blockchain Chain of Custody CLI',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Submit evidence
  python cli.py submit --file evidence.jpg --case CASE-001

  # Two-step custody transfer
  python cli.py transfer --id 1 --to 0x531... --reason "Lab analysis"
  python cli.py accept-transfer --id 1 --private-key 0x...      # recipient
  python cli.py reject-transfer --id 1 --private-key 0x...      # recipient
  python cli.py cancel-transfer --id 1                          # sender

  # Verify evidence
  python cli.py verify --id 1 --file evidence.jpg

  # Get evidence details (shows pending transfer + history)
  python cli.py get --id 1

  # List case evidence
  python cli.py list --case CASE-001

  # Check system status
  python cli.py status

  # Calculate file hash
  python cli.py hash --file evidence.jpg

  # Whitelist investigator
  python cli.py whitelist --address 0x123... --name "John Doe" --role "Detective" --badge "D-001"
        """
    )

    subparsers = parser.add_subparsers(dest='command', help='Available commands')

    parser.add_argument('--contract', help='Contract address')
    parser.add_argument('--blockchain', help='Blockchain URL')
    parser.add_argument('--ipfs', help='IPFS host')

    submit_parser = subparsers.add_parser('submit', help='Submit evidence')
    submit_parser.add_argument('--file', required=True, help='Path to evidence file')
    submit_parser.add_argument('--case', required=True, help='Case ID')
    submit_parser.add_argument('--private-key', help='Private key for transaction (optional - falls back to Chief keystore)')
    submit_parser.add_argument('--output', help='Save result to JSON file')

    verify_parser = subparsers.add_parser('verify', help='Verify evidence')
    verify_parser.add_argument('--id', type=int, required=True, help='Evidence ID')
    verify_parser.add_argument('--file', required=True, help='File to verify')

    get_parser = subparsers.add_parser('get', help='Get evidence details')
    get_parser.add_argument('--id', type=int, required=True, help='Evidence ID')

    get_inv_parser = subparsers.add_parser('get-investigator', help="Look up an address's whitelist/department/judge/admin status and ETH balance")
    get_inv_parser.add_argument('--address', required=True, help='Address to look up')

    list_parser = subparsers.add_parser('list', help='List case evidence')
    list_parser.add_argument('--case', required=True, help='Case ID')

    status_parser = subparsers.add_parser('status', help='Check system status')

    hash_parser = subparsers.add_parser('hash', help='Calculate file hash')
    hash_parser.add_argument('--file', required=True, help='File path')

    # Transfer command - now STEP 1 ONLY (initiate)
    transfer_parser = subparsers.add_parser('transfer', help='Initiate custody transfer (step 1/2 - does not move custody)')
    transfer_parser.add_argument('--id', type=int, required=True, help='Evidence ID')
    transfer_parser.add_argument('--to', required=True, help='Recipient address')
    transfer_parser.add_argument('--reason', default='Transfer', help='Transfer reason')
    transfer_parser.add_argument('--private-key', help='Private key of the CURRENT custodian (optional - falls back to Chief keystore)')

    # Accept transfer command - STEP 2 (this is what actually moves custody)
    accept_parser = subparsers.add_parser('accept-transfer', help='Accept a pending custody transfer (step 2/2 - moves custody)')
    accept_parser.add_argument('--id', type=int, required=True, help='Evidence ID')
    accept_parser.add_argument('--private-key', help="Recipient's key (optional - auto-resolves via LOCAL_KEYSTORE_DIR/NODE_ROLE)")

    # Reject transfer command
    reject_parser = subparsers.add_parser('reject-transfer', help='Reject a pending custody transfer (recipient declines)')
    reject_parser.add_argument('--id', type=int, required=True, help='Evidence ID')
    reject_parser.add_argument('--private-key', help="Recipient's key (optional - auto-resolves via LOCAL_KEYSTORE_DIR/NODE_ROLE)")

    # Cancel transfer command
    cancel_parser = subparsers.add_parser('cancel-transfer', help='Cancel a pending custody transfer you initiated')
    cancel_parser.add_argument('--id', type=int, required=True, help='Evidence ID')
    cancel_parser.add_argument('--private-key', help='Private key of the ORIGINAL SENDER (optional - falls back to Chief keystore)')

    # Department Admin management (Chief only)
    appoint_admin_parser = subparsers.add_parser('appoint-admin', help='Appoint a Department Admin (chief only)')
    appoint_admin_parser.add_argument('--address', required=True, help='Address to appoint')
    appoint_admin_parser.add_argument('--department', required=True, choices=['Police', 'ForensicLab'], help='Department to administer')
    appoint_admin_parser.add_argument('--private-key', help='Chief private key (optional - falls back to Chief keystore)')

    revoke_admin_parser = subparsers.add_parser('revoke-admin', help='Revoke Department Admin privileges (chief only)')
    revoke_admin_parser.add_argument('--address', required=True, help='Admin address to revoke')
    revoke_admin_parser.add_argument('--private-key', help='Chief private key (optional - falls back to Chief keystore)')

    # Department-scoped investigator whitelist/remove (signed by the admin themself, NOT the chief)
    wba_parser = subparsers.add_parser('whitelist-by-admin', help='Whitelist an investigator into YOUR department (department admin only)')
    wba_parser.add_argument('--address', required=True, help='Investigator address')
    wba_parser.add_argument('--name', required=True, help='Full name')
    wba_parser.add_argument('--role', required=True, help='Role/title')
    wba_parser.add_argument('--badge', required=True, help='Badge ID')
    wba_parser.add_argument('--private-key', help="The Department Admin's OWN key (optional - auto-resolves via LOCAL_KEYSTORE_DIR/NODE_ROLE)")

    rba_parser = subparsers.add_parser('remove-by-admin', help='Remove an investigator from YOUR department (department admin only)')
    rba_parser.add_argument('--address', required=True, help='Investigator address')
    rba_parser.add_argument('--private-key', help="The Department Admin's OWN key (optional - auto-resolves via LOCAL_KEYSTORE_DIR/NODE_ROLE)")

    # Judge management (Chief only)
    wj_parser = subparsers.add_parser('whitelist-judge', help='Whitelist a judge with their own individual account (chief only)')
    wj_parser.add_argument('--address', required=True, help="Judge's address")
    wj_parser.add_argument('--name', required=True, help="Judge's name")
    wj_parser.add_argument('--private-key', help='Chief private key (optional - falls back to Chief keystore)')

    rj_parser = subparsers.add_parser('remove-judge', help='Remove a judge account (chief only)')
    rj_parser.add_argument('--address', required=True, help="Judge's address")
    rj_parser.add_argument('--private-key', help='Chief private key (optional - falls back to Chief keystore)')

    # Suspend / Reinstate (cleaner alternative to remove + re-whitelist)
    sj_parser = subparsers.add_parser('suspend-judge', help='Temporarily suspend a judge (chief only)')
    sj_parser.add_argument('--address', required=True, help="Judge's address")
    sj_parser.add_argument('--private-key', help='Chief private key (optional - falls back to Chief keystore)')

    rej_parser = subparsers.add_parser('reinstate-judge', help='Reinstate a previously suspended judge (chief only)')
    rej_parser.add_argument('--address', required=True, help="Judge's address")
    rej_parser.add_argument('--private-key', help='Chief private key (optional - falls back to Chief keystore)')

    si_parser = subparsers.add_parser('suspend-investigator', help='Temporarily suspend an investigator, preserving their record (chief only)')
    si_parser.add_argument('--address', required=True, help='Investigator address')
    si_parser.add_argument('--private-key', help='Chief private key (optional - falls back to Chief keystore)')

    rei_parser = subparsers.add_parser('reinstate-investigator', help='Reinstate a suspended investigator using their preserved record (chief only)')
    rei_parser.add_argument('--address', required=True, help='Investigator address')
    rei_parser.add_argument('--private-key', help='Chief private key (optional - falls back to Chief keystore)')

    sba_parser = subparsers.add_parser('suspend-by-admin', help='Suspend an investigator in YOUR department (department admin only)')
    sba_parser.add_argument('--address', required=True, help='Investigator address')
    sba_parser.add_argument('--private-key', help="Department Admin's key (optional - auto-resolves via LOCAL_KEYSTORE_DIR/NODE_ROLE)")

    reba_parser = subparsers.add_parser('reinstate-by-admin', help='Reinstate an investigator in YOUR department (department admin only)')
    reba_parser.add_argument('--address', required=True, help='Investigator address')
    reba_parser.add_argument('--private-key', help="Department Admin's key (optional - auto-resolves via LOCAL_KEYSTORE_DIR/NODE_ROLE)")

    # Chief Justice & Guardian quorum (forced chief rotation)
    acj_parser = subparsers.add_parser('appoint-chief-justice', help='Appoint the Chief Justice - the only judge eligible to become a Guardian (chief only)')
    acj_parser.add_argument('--address', required=True, help='Must already be a whitelisted judge')
    acj_parser.add_argument('--private-key', help='Chief private key (optional - falls back to Chief keystore)')

    ag_parser = subparsers.add_parser('add-guardian', help='Add a Guardian - must already be a Department Admin or Chief Justice (chief only)')
    ag_parser.add_argument('--address', required=True, help='Address to add as guardian')
    ag_parser.add_argument('--private-key', help='Chief private key (optional - falls back to Chief keystore)')

    rg_parser = subparsers.add_parser('remove-guardian', help='Remove a Guardian (chief only)')
    rg_parser.add_argument('--address', required=True, help='Guardian address to remove')
    rg_parser.add_argument('--private-key', help='Chief private key (optional - falls back to Chief keystore)')

    pcr_parser = subparsers.add_parser('propose-chief-rotation', help='Propose a FORCED chief rotation - no cooperation from current chief needed (guardian only)')
    pcr_parser.add_argument('--new-chief', required=True, help='Proposed new chief address')
    pcr_parser.add_argument('--private-key', help="The proposing guardian's key (optional - auto-resolves via LOCAL_KEYSTORE_DIR/NODE_ROLE)")

    apcr_parser = subparsers.add_parser('approve-chief-rotation', help='Approve the current pending forced chief rotation (guardian only)')
    apcr_parser.add_argument('--private-key', help="The approving guardian's key (optional - auto-resolves via LOCAL_KEYSTORE_DIR/NODE_ROLE)")

    ccr_parser = subparsers.add_parser('cancel-chief-rotation', help='Cancel the current pending forced chief rotation proposal (any guardian)')
    ccr_parser.add_argument('--private-key', help="Any guardian's key (optional - auto-resolves via LOCAL_KEYSTORE_DIR/NODE_ROLE)")

    cps_parser = subparsers.add_parser('chief-proposal-status', help='Show the current guardian chief-rotation proposal state, if any')

    # Fraud / integrity dispute flagging
    flag_parser = subparsers.add_parser('flag-evidence', help='Flag evidence with a dispute reason (any whitelisted party, or a judge, or chief)')
    flag_parser.add_argument('--id', type=int, required=True, help='Evidence ID')
    flag_parser.add_argument('--reason', required=True, help='Reason for the flag')
    flag_parser.add_argument('--private-key', help='Your private key (optional - falls back to Chief keystore)')

    analysis_parser = subparsers.add_parser('submit-analysis-report', help='Submit a Forensic Lab analysis report linked to evidence (no custody change)')
    analysis_parser.add_argument('--id', type=int, required=True, help='Evidence ID')
    analysis_parser.add_argument('--report-cid', required=True, help='IPFS CID of the (encrypted) report document')
    analysis_parser.add_argument('--findings', required=True, help='Short on-chain findings summary')
    analysis_parser.add_argument('--private-key', help="Analyst's key (optional - auto-resolves via LOCAL_KEYSTORE_DIR/NODE_ROLE)")

    whitelist_parser = subparsers.add_parser('whitelist', help='Whitelist investigator')
    whitelist_parser.add_argument('--address', required=True, help='Investigator address')
    whitelist_parser.add_argument('--name', required=True, help='Full name')
    whitelist_parser.add_argument('--role', required=True, help='Role/department')
    whitelist_parser.add_argument('--badge', required=True, help='Badge ID')
    whitelist_parser.add_argument('--private-key', help='Chief private key (optional - falls back to Chief keystore)')
    whitelist_parser.add_argument('--fund', type=float, default=0.0,
                                   help='Also send this many ETH to the new account (freshly generated keystores start at 0 ETH and cannot pay gas otherwise). Default: 0 (no funding).')

    fund_parser = subparsers.add_parser('fund', help="Send ETH to an account so it can pay gas (new keystores start at 0)")
    fund_parser.add_argument('--address', required=True, help='Address to fund')
    fund_parser.add_argument('--amount', type=float, default=10.0, help='Amount in ETH to send (default: 10)')
    fund_parser.add_argument('--private-key', help='Sender key - must have a balance (optional - falls back to Chief keystore)')

    rotate_parser = subparsers.add_parser('rotate-chief', help='Transfer Chief role to a new address (key rotation)')
    rotate_parser.add_argument('--new-chief', required=True, help='New Chief address')
    rotate_parser.add_argument('--private-key', help='CURRENT chief private key (optional - falls back to Chief keystore)')
    rotate_parser.add_argument('--confirm', action='store_true', help='Required - confirms you understand this is irreversible')

    legal_status_parser = subparsers.add_parser('set-legal-status', help='Update evidence legal disposition')
    legal_status_parser.add_argument('--id', type=int, required=True, help='Evidence ID')
    legal_status_parser.add_argument(
        '--new-status', required=True,
        choices=['Active', 'SubmittedToCourt', 'LegallySuppressed', 'CaseClosed'],
        help='New legal status'
    )
    legal_status_parser.add_argument('--private-key', help='Chief or court private key (optional - falls back to Chief keystore)')

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return 1

    commands = {
        'submit': cmd_submit,
        'verify': cmd_verify,
        'get': cmd_get,
        'get-investigator': cmd_get_investigator,
        'list': cmd_list,
        'status': cmd_status,
        'hash': cmd_hash,
        'transfer': cmd_transfer,
        'accept-transfer': cmd_accept_transfer,
        'reject-transfer': cmd_reject_transfer,
        'cancel-transfer': cmd_cancel_transfer,
        'whitelist': cmd_whitelist,
        'fund': cmd_fund,
        'rotate-chief': cmd_rotate_chief,
        'set-legal-status': cmd_set_legal_status,
        'appoint-admin': cmd_appoint_admin,
        'revoke-admin': cmd_revoke_admin,
        'whitelist-by-admin': cmd_whitelist_by_admin,
        'remove-by-admin': cmd_remove_by_admin,
        'whitelist-judge': cmd_whitelist_judge,
        'remove-judge': cmd_remove_judge,
        'suspend-judge': cmd_suspend_judge,
        'reinstate-judge': cmd_reinstate_judge,
        'suspend-investigator': cmd_suspend_investigator,
        'reinstate-investigator': cmd_reinstate_investigator,
        'suspend-by-admin': cmd_suspend_by_admin,
        'reinstate-by-admin': cmd_reinstate_by_admin,
        'appoint-chief-justice': cmd_appoint_chief_justice,
        'add-guardian': cmd_add_guardian,
        'remove-guardian': cmd_remove_guardian,
        'propose-chief-rotation': cmd_propose_chief_rotation,
        'approve-chief-rotation': cmd_approve_chief_rotation,
        'cancel-chief-rotation': cmd_cancel_chief_rotation,
        'chief-proposal-status': cmd_chief_proposal_status,
        'flag-evidence': cmd_flag_evidence,
        'submit-analysis-report': cmd_submit_analysis_report,
    }

    handler = commands.get(args.command)
    if handler:
        return handler(args)
    else:
        parser.print_help()
        return 1


if __name__ == '__main__':
    sys.exit(main())