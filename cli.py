#!/usr/bin/env python3
"""
cli.py - Command Line Interface for Integrity Fabric

This CLI tool provides interaction with the blockchain-based
chain of custody system for digital forensics.

Usage:
    python cli.py submit --file evidence.jpg --case CASE-001
    python cli.py verify --id 1 --file evidence.jpg
    python cli.py get --id 1
    python cli.py list --case CASE-001
    python cli.py status

Author: Integrity Fabric Team
Version: 1.0.0
"""

import os
import sys
import json
import argparse
from pathlib import Path
from dotenv import load_dotenv

# Add app directory to path
sys.path.insert(0, str(Path(__file__).parent))

from app.backend.hasher import FileHasher
from app.backend.storage import IPFSStorage
from app.backend.connector import BlockchainConnector
from app.backend.orchestrator import EvidenceOrchestrator


# Load environment variables
load_dotenv()

# Configuration
CONTRACT_ADDRESS = os.getenv('CONTRACT_ADDRESS', '')
BLOCKCHAIN_URL = os.getenv('BLOCKCHAIN_URL', 'http://localhost:8545')
IPFS_HOST = os.getenv('IPFS_HOST', 'localhost')
IPFS_PORT = int(os.getenv('IPFS_PORT', '5001'))
CHIEF_PRIVATE_KEY = os.getenv('CHIEF_PRIVATE_KEY', '')


def print_header(title: str):
    """Print formatted header."""
    print(f"\n{'='*70}")
    print(f"  {title}")
    print(f"{'='*70}")


def print_success(message: str):
    """Print success message."""
    print(f"  ✓ {message}")


def print_error(message: str):
    """Print error message."""
    print(f"  ✗ {message}")


def print_info(label: str, value: str):
    """Print info line."""
    print(f"  {label:<20} {value}")


def cmd_submit(args):
    """Submit evidence to the system."""
    print_header("SUBMITTING EVIDENCE")
    
    # Validate inputs
    if not args.file or not Path(args.file).exists():
        print_error(f"File not found: {args.file}")
        return 1
    
    if not args.case:
        print_error("Case ID is required")
        return 1
    
    private_key = args.private_key or CHIEF_PRIVATE_KEY
    if not private_key:
        print_error("Private key required. Set CHIEF_PRIVATE_KEY in .env or use --private-key")
        return 1
    
    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required. Set CONTRACT_ADDRESS in .env or use --contract")
        return 1
    
    # Initialize orchestrator
    orchestrator = EvidenceOrchestrator(
        contract_address=contract_address,
        blockchain_url=args.blockchain or BLOCKCHAIN_URL,
        ipfs_host=args.ipfs or IPFS_HOST,
        ipfs_port=IPFS_PORT
    )
    
    # Set progress callback
    def progress(msg):
        print(f"  {msg}")
    
    orchestrator.set_progress_callback(progress)
    orchestrator.initialize_contract(contract_address, private_key)
    
    # Submit evidence
    result = orchestrator.submit_evidence(
        file_path=args.file,
        case_id=args.case,
        private_key=private_key
    )
    
    # Print result
    result.print_summary()
    
    # Save result to file if requested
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
    
    # Initialize orchestrator
    orchestrator = EvidenceOrchestrator(
        contract_address=contract_address,
        blockchain_url=args.blockchain or BLOCKCHAIN_URL,
        ipfs_host=args.ipfs or IPFS_HOST
    )
    orchestrator.initialize_contract(contract_address, os.getenv("CHIEF_PRIVATE_KEY"))
    
    
    # Verify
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
    """Get evidence details."""
    print_header(f"EVIDENCE DETAILS (ID: {args.id})")
    
    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1
    
    # Initialize connector
    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    connector.load_contract(contract_address)
    bc_status = connector.connect()
    
    try:
        # Get evidence details
        evidence = connector.get_evidence(args.id)
        
        print("\n  --- Evidence Information ---")
        print_info("Evidence ID", str(evidence['id']))
        print_info("Case ID", evidence['case_id'])
        print_info("Status", evidence['status'])
        print_info("File Hash", evidence['file_hash'][:50] + "...")
        print_info("IPFS CID", evidence['ipfs_cid'])
        print_info("Uploader", evidence['uploader'])
        print_info("Current Custodian", evidence['current_custodian'])
        print_info("Timestamp", str(evidence['timestamp']))
        
        # Get custody history
        history = connector.get_custody_history(args.id)
        if history:
            print(f"\n  --- Custody History ({len(history)} transfers) ---")
            for i, h in enumerate(history, 1):
                print(f"  Transfer #{i}:")
                print(f"    From: {h['from'][:20]}...")
                print(f"    To:   {h['to'][:20]}...")
                print(f"    When: {h['timestamp']}")
                print(f"    Why:  {h['reason']}")
        else:
            print("\n  --- No custody transfers ---")
        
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
    
    # Initialize connector
    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    bc_status = connector.connect()
    
    connector.load_contract(contract_address)
    try:
        # Get evidence IDs for case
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


def cmd_status(args):
    """Check system status."""
    print_header("SYSTEM STATUS CHECK")
    
    # Test blockchain connection
    print("\n  Testing Blockchain Connection...")
    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    bc_status = connector.connect()
    
    if bc_status['connected']:
        print_success("Blockchain connected")
        print_info("  Block Number", str(bc_status['block_number']))
        print_info("  Chain ID", str(bc_status['chain_id']))
        print_info("  Gas Price", str(bc_status['gas_price']))
    else:
        print_error(f"Blockchain connection failed: {bc_status.get('error')}")
    
    # Test IPFS connection
    print("\n  Testing IPFS Connection...")
    storage = IPFSStorage(host=args.ipfs or IPFS_HOST, port=IPFS_PORT)
    ipfs_status = storage.test_connection()
    
    if ipfs_status['connected']:
        print_success("IPFS connected")
        print_info("  Version", ipfs_status['version'])
        print_info("  Node ID", ipfs_status['node_id'][:30] + "...")
    else:
        print_error(f"IPFS connection failed: {ipfs_status.get('error')}")
    
    # Check contract if address provided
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
    """Transfer custody of evidence."""
    print_header("TRANSFERRING CUSTODY")
    
    private_key = args.private_key or CHIEF_PRIVATE_KEY
    if not private_key:
        print_error("Private key required")
        return 1
    
    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1
    
    # Initialize connector
    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    bc_status = connector.connect()
    connector.set_account(private_key)
    connector.load_contract(contract_address)
    
    try:
        print(f"\n  Transferring evidence #{args.id}...")
        print(f"  To: {args.to}")
        print(f"  Reason: {args.reason}")
        
        receipt = connector.transfer_custody(
            evidence_id=args.id,
            to_address=args.to,
            reason=args.reason
        )
        
        if receipt.status:
            print_success("Custody transferred successfully!")
            print_info("Transaction", receipt.transaction_hash[:40] + "...")
            print_info("Block", str(receipt.block_number))
            print_info("Gas Used", str(receipt.gas_used))
        else:
            print_error("Transaction failed")
        
        print()
        return 0 if receipt.status else 1
        
    except Exception as e:
        print_error(f"Transfer failed: {e}")
        return 1


def cmd_whitelist(args):
    """Whitelist a new investigator."""
    print_header("WHITELISTING INVESTIGATOR")
    
    private_key = args.private_key or CHIEF_PRIVATE_KEY
    if not private_key:
        print_error("Private key required (chief only)")
        return 1
    
    contract_address = args.contract or CONTRACT_ADDRESS
    if not contract_address:
        print_error("Contract address required")
        return 1
    
    # Initialize connector
    connector = BlockchainConnector(provider_url=args.blockchain or BLOCKCHAIN_URL)
    bc_status = connector.connect()
    connector.set_account(private_key)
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
            print_error("Transaction failed")
        
        print()
        return 0 if receipt.status else 1
        
    except Exception as e:
        print_error(f"Whitelist failed: {e}")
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
  
  # Verify evidence
  python cli.py verify --id 1 --file evidence.jpg
  
  # Get evidence details
  python cli.py get --id 1
  
  # List case evidence
  python cli.py list --case CASE-001
  
  # Check system status
  python cli.py status
  
  # Calculate file hash
  python cli.py hash --file evidence.jpg
  
  # Transfer custody
  python cli.py transfer --id 1 --to 0x123... --reason "Lab analysis"
  
  # Whitelist investigator
  python cli.py whitelist --address 0x123... --name "John Doe" --role "Detective" --badge "D-001"
        """
    )
    
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # Global options
    parser.add_argument('--contract', help='Contract address')
    parser.add_argument('--blockchain', help='Blockchain URL')
    parser.add_argument('--ipfs', help='IPFS host')
    
    # Submit command
    submit_parser = subparsers.add_parser('submit', help='Submit evidence')
    submit_parser.add_argument('--file', required=True, help='Path to evidence file')
    submit_parser.add_argument('--case', required=True, help='Case ID')
    submit_parser.add_argument('--private-key', help='Private key for transaction')
    submit_parser.add_argument('--output', help='Save result to JSON file')
    
    # Verify command
    verify_parser = subparsers.add_parser('verify', help='Verify evidence')
    verify_parser.add_argument('--id', type=int, required=True, help='Evidence ID')
    verify_parser.add_argument('--file', required=True, help='File to verify')
    
    # Get command
    get_parser = subparsers.add_parser('get', help='Get evidence details')
    get_parser.add_argument('--id', type=int, required=True, help='Evidence ID')
    
    # List command
    list_parser = subparsers.add_parser('list', help='List case evidence')
    list_parser.add_argument('--case', required=True, help='Case ID')
    
    # Status command
    status_parser = subparsers.add_parser('status', help='Check system status')
    
    # Hash command
    hash_parser = subparsers.add_parser('hash', help='Calculate file hash')
    hash_parser.add_argument('--file', required=True, help='File path')
    
    # Transfer command
    transfer_parser = subparsers.add_parser('transfer', help='Transfer custody')
    transfer_parser.add_argument('--id', type=int, required=True, help='Evidence ID')
    transfer_parser.add_argument('--to', required=True, help='Recipient address')
    transfer_parser.add_argument('--reason', default='Transfer', help='Transfer reason')
    transfer_parser.add_argument('--private-key', help='Private key')
    
    # Whitelist command
    whitelist_parser = subparsers.add_parser('whitelist', help='Whitelist investigator')
    whitelist_parser.add_argument('--address', required=True, help='Investigator address')
    whitelist_parser.add_argument('--name', required=True, help='Full name')
    whitelist_parser.add_argument('--role', required=True, help='Role/department')
    whitelist_parser.add_argument('--badge', required=True, help='Badge ID')
    whitelist_parser.add_argument('--private-key', help='Chief private key')
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return 1
    
    # Route to command handler
    commands = {
        'submit': cmd_submit,
        'verify': cmd_verify,
        'get': cmd_get,
        'list': cmd_list,
        'status': cmd_status,
        'hash': cmd_hash,
        'transfer': cmd_transfer,
        'whitelist': cmd_whitelist,
    }
    
    handler = commands.get(args.command)
    if handler:
        return handler(args)
    else:
        parser.print_help()
        return 1


if __name__ == '__main__':
    sys.exit(main())