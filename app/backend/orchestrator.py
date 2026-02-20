"""
orchestrator.py - Workflow Orchestrator for Integrity Fabric

This module coordinates the complete evidence submission workflow:
File → Hash → IPFS → Blockchain

Author: Integrity Fabric Team
Version: 1.0.0
"""

import os
import json
from typing import Optional, Dict, Any, Callable
from pathlib import Path
from dataclasses import dataclass, asdict
from datetime import datetime

from .hasher import FileHasher
from .storage import IPFSStorage
from .connector import BlockchainConnector


@dataclass
class SubmissionResult:
    """Complete result of evidence submission workflow."""
    success: bool
    evidence_id: Optional[int]
    file_hash: str
    ipfs_cid: str
    transaction_hash: str
    block_number: int
    case_id: str
    file_path: str
    file_size: int
    timestamp: str
    uploader: str
    gas_used: int
    error: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return asdict(self)
    
    def to_json(self, indent: int = 2) -> str:
        """Convert to JSON string."""
        return json.dumps(self.to_dict(), indent=indent, default=str)
    
    def print_summary(self):
        """Print formatted summary of submission."""
        status = "✓ SUCCESS" if self.success else "✗ FAILED"
        print(f"\n{'='*70}")
        print(f"EVIDENCE SUBMISSION RESULT: {status}")
        print(f"{'='*70}")
        
        if self.success:
            print(f"Evidence ID:     {self.evidence_id}")
            print(f"Case ID:         {self.case_id}")
            print(f"File:            {Path(self.file_path).name}")
            print(f"File Size:       {self._format_size(self.file_size)}")
            print(f"File Hash:       {self.file_hash[:32]}...")
            print(f"IPFS CID:        {self.ipfs_cid}")
            print(f"Transaction:     {self.transaction_hash[:42]}...")
            print(f"Block Number:    {self.block_number}")
            print(f"Gas Used:        {self.gas_used:,}")
            print(f"Timestamp:       {self.timestamp}")
            print(f"Uploader:        {self.uploader}")
        else:
            print(f"Error: {self.error}")
        
        print(f"{'='*70}\n")
    
    @staticmethod
    def _format_size(size_bytes: int) -> str:
        """Convert bytes to human-readable format."""
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size_bytes < 1024.0:
                return f"{size_bytes:.2f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.2f} PB"


class EvidenceOrchestrator:
    """
    Orchestrates the complete evidence submission workflow.
    
    This class coordinates:
    1. File hashing (SHA-256)
    2. IPFS upload
    3. Blockchain registration
    
    Usage:
        orchestrator = EvidenceOrchestrator()
        result = orchestrator.submit_evidence(
            file_path="evidence.jpg",
            case_id="CASE-001",
            private_key="0x..."
        )
    """
    
    def __init__(
        self,
        contract_address: Optional[str] = None,
        contract_abi_path: Optional[str] = None,
        blockchain_url: str = 'http://localhost:8545',
        ipfs_host: str = 'localhost',
        ipfs_port: int = 5001
    ):
        """
        Initialize the orchestrator.
        
        Args:
            contract_address: Deployed contract address
            contract_abi_path: Path to contract ABI JSON
            blockchain_url: Blockchain node URL
            ipfs_host: IPFS node hostname
            ipfs_port: IPFS API port
        """
        self.hasher = FileHasher()
        self.storage = IPFSStorage(host=ipfs_host, port=ipfs_port)
        self.connector = BlockchainConnector(provider_url=blockchain_url)
        self.connector.connect()
        
        self.contract_address = contract_address
        self.contract_abi_path = contract_abi_path
        
        self._progress_callback: Optional[Callable[[str], None]] = None
    
    def set_progress_callback(self, callback: Callable[[str], None]):
        """
        Set a callback function for progress updates.
        
        Args:
            callback: Function that accepts a progress message string
        """
        self._progress_callback = callback
    
    def _notify(self, message: str):
        """Send progress notification."""
        if self._progress_callback:
            self._progress_callback(message)
    
    def initialize_contract(self, contract_address: str, private_key: str):
        """
        Initialize contract connection.
        
        Args:
            contract_address: Deployed contract address
            private_key: Private key for transactions
        """
        self.contract_address = contract_address
        self.connector.load_contract(contract_address, self.contract_abi_path)
        self.connector.set_account(private_key)
    
    def submit_evidence(
        self,
        file_path: str,
        case_id: str,
        private_key: Optional[str] = None,
        pin_to_ipfs: bool = True
    ) -> SubmissionResult:
        """
        Submit evidence through the complete workflow.
        
        Workflow:
        1. Calculate SHA-256 hash of file
        2. Upload file to IPFS
        3. Register on blockchain with hash and CID
        
        Args:
            file_path: Path to evidence file
            case_id: Case identifier
            private_key: Private key for blockchain transaction
            pin_to_ipfs: Whether to pin file in IPFS
            
        Returns:
            SubmissionResult: Complete submission details
        """
        file_path = Path(file_path)
        
        try:
            # Validate file
            if not file_path.exists():
                return self._create_error_result(
                    file_path, case_id, "File not found"
                )
            
            # Initialize contract if private key provided
            if private_key and self.contract_address:
                self.connector.set_account(private_key)
            
            if not self.connector._contract:
                return self._create_error_result(
                    file_path, case_id, "Contract not initialized"
                )
            
            # Step 1: Calculate file hash
            self._notify("Step 1/3: Calculating SHA-256 hash...")
            file_hash = self.hasher.calculate_hash(file_path)
            self._notify(f"  ✓ Hash: {file_hash[:16]}...")
            
            # Step 2: Upload to IPFS
            self._notify("Step 2/3: Uploading to IPFS...")
            ipfs_result = self.storage.upload_file(str(file_path), pin=pin_to_ipfs)
            ipfs_cid = ipfs_result['cid']
            self._notify(f"  ✓ CID: {ipfs_cid[:20]}...")
            
            # Step 3: Register on blockchain
            self._notify("Step 3/3: Recording on blockchain...")
            tx_receipt = self.connector.add_evidence(
                case_id=case_id,
                file_hash=file_hash,
                ipfs_cid=ipfs_cid
            )
            self._notify(f"  ✓ Transaction: {tx_receipt.transaction_hash[:20]}...")
            
            # Get the evidence ID from transaction logs or count
            evidence_id = self.connector.get_evidence_count()
            
            # Build success result
            result = SubmissionResult(
                success=True,
                evidence_id=evidence_id,
                file_hash=file_hash,
                ipfs_cid=ipfs_cid,
                transaction_hash=tx_receipt.transaction_hash,
                block_number=tx_receipt.block_number,
                case_id=case_id,
                file_path=str(file_path),
                file_size=file_path.stat().st_size,
                timestamp=datetime.now().isoformat(),
                uploader=self.connector._account.address if self.connector._account else "",
                gas_used=tx_receipt.gas_used,
                error=None
            )
            
            self._notify("Submission complete!")
            return result
            
        except Exception as e:
            error_msg = f"Submission failed: {str(e)}"
            self._notify(f"✗ {error_msg}")
            return self._create_error_result(file_path, case_id, error_msg)
    
    def verify_evidence(
        self,
        evidence_id: int,
        file_path: str
    ) -> Dict[str, Any]:
        """
        Verify if a file matches registered evidence.
        
        Args:
            evidence_id: ID of evidence to verify against
            file_path: Path to file to verify
            
        Returns:
            dict: Verification results
        """
        try:
            # Get stored evidence from blockchain
            stored = self.connector.get_evidence(evidence_id)
            
            # Calculate hash of provided file
            file_hash = self.hasher.calculate_hash(file_path)
            
            # Compare hashes
            hash_match = file_hash.lower() == stored['file_hash'].lower()
            
            # Check if file exists in IPFS
            ipfs_available = self.storage.is_available(stored['ipfs_cid'])
            
            return {
                'evidence_id': evidence_id,
                'verified': hash_match,
                'hash_match': hash_match,
                'provided_hash': file_hash,
                'stored_hash': stored['file_hash'],
                'ipfs_cid': stored['ipfs_cid'],
                'ipfs_available': ipfs_available,
                'case_id': stored['case_id'],
                'uploader': stored['uploader'],
                'timestamp': stored['timestamp'],
                'status': stored['status']
            }
            
        except Exception as e:
            return {
                'evidence_id': evidence_id,
                'verified': False,
                'error': str(e)
            }
    
    def retrieve_evidence(
        self,
        evidence_id: int,
        output_dir: str = "./retrieved"
    ) -> Dict[str, Any]:
        """
        Retrieve evidence file from IPFS using blockchain record.
        
        Args:
            evidence_id: ID of evidence to retrieve
            output_dir: Directory to save retrieved file
            
        Returns:
            dict: Retrieval results
        """
        try:
            # Get evidence details from blockchain
            evidence = self.connector.get_evidence(evidence_id)
            
            # Create output directory
            output_path = Path(output_dir)
            output_path.mkdir(parents=True, exist_ok=True)
            
            # Download from IPFS
            file_name = f"evidence_{evidence_id}_{evidence['case_id']}.bin"
            output_file = output_path / file_name
            
            download_result = self.storage.download_file(
                evidence['ipfs_cid'],
                str(output_file)
            )
            
            # Verify downloaded file
            downloaded_hash = self.hasher.calculate_hash(str(output_file))
            hash_match = downloaded_hash.lower() == evidence['file_hash'].lower()
            
            return {
                'success': True,
                'evidence_id': evidence_id,
                'downloaded_to': str(output_file),
                'file_size': download_result['file_size'],
                'hash_verified': hash_match,
                'original_hash': evidence['file_hash'],
                'downloaded_hash': downloaded_hash,
                'ipfs_cid': evidence['ipfs_cid']
            }
            
        except Exception as e:
            return {
                'success': False,
                'evidence_id': evidence_id,
                'error': str(e)
            }
    
    def get_evidence_details(self, evidence_id: int) -> Dict[str, Any]:
        """
        Get complete details of evidence including custody history.
        
        Args:
            evidence_id: ID of evidence
            
        Returns:
            dict: Complete evidence details
        """
        try:
            evidence = self.connector.get_evidence(evidence_id)
            custody_history = self.connector.get_custody_history(evidence_id)
            
            return {
                'evidence_id': evidence_id,
                'details': evidence,
                'custody_history': custody_history,
                'num_transfers': len(custody_history)
            }
            
        except Exception as e:
            return {
                'evidence_id': evidence_id,
                'error': str(e)
            }
    
    def _create_error_result(
        self,
        file_path: Path,
        case_id: str,
        error: str
    ) -> SubmissionResult:
        """Create error result."""
        return SubmissionResult(
            success=False,
            evidence_id=None,
            file_hash="",
            ipfs_cid="",
            transaction_hash="",
            block_number=0,
            case_id=case_id,
            file_path=str(file_path),
            file_size=0,
            timestamp=datetime.now().isoformat(),
            uploader="",
            gas_used=0,
            error=error
        )
    
    def test_connections(self) -> Dict[str, Any]:
        """
        Test all service connections.
        
        Returns:
            dict: Connection status for each service
        """
        return {
            'blockchain': self.connector.connect(),
            'ipfs': self.storage.test_connection()
        }
    
    def close(self):
        """Close all connections."""
        self.storage.close()
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


# Convenience function
def submit_evidence(
    file_path: str,
    case_id: str,
    contract_address: str,
    private_key: str,
    blockchain_url: str = 'http://localhost:8545',
    ipfs_host: str = 'localhost'
) -> SubmissionResult:
    """
    Convenience function to submit evidence.
    
    Args:
        file_path: Path to evidence file
        case_id: Case identifier
        contract_address: Deployed contract address
        private_key: Private key for blockchain transaction
        blockchain_url: Blockchain node URL
        ipfs_host: IPFS node hostname
        
    Returns:
        SubmissionResult: Submission details
    """
    orchestrator = EvidenceOrchestrator(
        contract_address=contract_address,
        blockchain_url=blockchain_url,
        ipfs_host=ipfs_host
    )
    
    orchestrator.initialize_contract(contract_address, private_key)
    
    return orchestrator.submit_evidence(
        file_path=file_path,
        case_id=case_id
    )


if __name__ == "__main__":
    # Test when run directly
    print("Evidence Orchestrator Module")
    print("="*50)
    print("This module coordinates the evidence submission workflow.")
    print("Use CLI tool or import for programmatic access.")