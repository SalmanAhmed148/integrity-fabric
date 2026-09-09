"""
orchestrator.py - Workflow Orchestrator for Integrity Fabric

This module coordinates the complete evidence submission workflow:
File -> Hash (plaintext) -> Encrypt -> IPFS (ciphertext) -> Blockchain

SECURITY UPDATE: evidence files are now encrypted (AES-256-GCM, see
crypto_utils.py) BEFORE upload to IPFS. The IPFS CID stored on-chain
points to the ENCRYPTED blob, not the raw file - closing a confidentiality
gap where anyone with IPFS/swarm access could previously read evidence
content directly. The on-chain SHA-256 hash is unaffected: it is still
computed over the ORIGINAL PLAINTEXT file, so tamper-detection and
verify_evidence() behave exactly as before.

Author: Integrity Fabric Team
Version: 1.2.0 (Semester 8 - uses per-person auto-signing, not just Chief keystore)
"""

import os
import json
import tempfile
from typing import Optional, Dict, Any, Callable
from pathlib import Path
from dataclasses import dataclass, asdict
from datetime import datetime

from .hasher import FileHasher
from .storage import IPFSStorage
from .connector import BlockchainConnector
from . import crypto_utils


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
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, default=str)

    def print_summary(self):
        status = "✓ SUCCESS" if self.success else "✗ FAILED"
        print(f"\n{'='*70}")
        print(f"EVIDENCE SUBMISSION RESULT: {status}")
        print(f"{'='*70}")

        if self.success:
            print(f"Evidence ID:     {self.evidence_id}")
            print(f"Case ID:         {self.case_id}")
            print(f"File:            {Path(self.file_path).name}")
            print(f"File Size:       {self._format_size(self.file_size)}")
            print(f"File Hash:       {self.file_hash[:32]}... (of ORIGINAL plaintext)")
            print(f"IPFS CID:        {self.ipfs_cid} (of ENCRYPTED blob)")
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
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size_bytes < 1024.0:
                return f"{size_bytes:.2f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.2f} PB"


class EvidenceOrchestrator:
    """Orchestrates the complete evidence submission workflow."""

    def __init__(
        self,
        contract_address: Optional[str] = None,
        contract_abi_path: Optional[str] = None,
        blockchain_url: str = 'http://localhost:8545',
        ipfs_host: str = 'localhost',
        ipfs_port: int = 5001
    ):
        self.hasher = FileHasher()
        self.storage = IPFSStorage(host=ipfs_host, port=ipfs_port)
        self.connector = BlockchainConnector(provider_url=blockchain_url)
        self.connector.connect()

        self.contract_address = contract_address
        self.contract_abi_path = contract_abi_path

        self._progress_callback: Optional[Callable[[str], None]] = None
        self._encryption_key: Optional[bytes] = None

    def set_progress_callback(self, callback: Callable[[str], None]):
        self._progress_callback = callback

    def _notify(self, message: str):
        if self._progress_callback:
            self._progress_callback(message)

    def _get_encryption_key(self) -> bytes:
        if self._encryption_key is None:
            self._encryption_key = crypto_utils.load_key_from_env()
        return self._encryption_key

    def initialize_contract(self, contract_address: str, private_key: Optional[str] = None):
        """
        Initialize contract connection.

        SIGNING: uses the SAME auto-signing resolution as every other
        command (connector.set_account_auto) - explicit private_key wins
        if valid, otherwise LOCAL_KEYSTORE_DIR (this machine's own
        personal identity), then NODE_ROLE, then the Chief's keystore as
        a last resort. Previously this method only ever fell back to the
        Chief keystore, which meant `submit` always signed as Chief even
        when a person's own LOCAL_KEYSTORE_DIR was configured - fixed.

        Args:
            contract_address: Deployed contract address
            private_key: Private key for transactions (optional - auto-resolves otherwise)
        """
        self.contract_address = contract_address
        self.connector.load_contract(contract_address, self.contract_abi_path)

        resolved = self.connector.set_account_auto(private_key)
        self._notify(f"Signing as: {resolved}")

    def submit_evidence(
        self,
        file_path: str,
        case_id: str,
        private_key: Optional[str] = None,
        pin_to_ipfs: bool = True
    ) -> SubmissionResult:
        """
        Submit evidence through the complete workflow.

        Args:
            file_path: Path to evidence file
            case_id: Case identifier
            private_key: only re-resolves the signer if EXPLICITLY given
                and valid; otherwise keeps whatever initialize_contract()
                already auto-resolved, so a real auto-signed identity
                isn't accidentally clobbered back to Chief.
            pin_to_ipfs: Whether to pin file in IPFS
        """
        file_path = Path(file_path)
        encrypted_tmp_path: Optional[Path] = None

        try:
            if not file_path.exists():
                return self._create_error_result(file_path, case_id, "File not found")

            from .connector import is_valid_private_key
            if private_key and is_valid_private_key(private_key) and self.contract_address:
                self.connector.set_account(private_key)

            if not self.connector._contract:
                return self._create_error_result(file_path, case_id, "Contract not initialized")

            encryption_key = self._get_encryption_key()

            self._notify("Step 1/4: Calculating SHA-256 hash of original file...")
            file_hash = self.hasher.calculate_hash(file_path)
            self._notify(f"  ✓ Hash: {file_hash[:16]}...")

            self._notify("Step 2/4: Encrypting file (AES-256-GCM)...")
            fd, tmp_name = tempfile.mkstemp(prefix="evidence_enc_", suffix=".bin")
            os.close(fd)
            encrypted_tmp_path = Path(tmp_name)
            crypto_utils.encrypt_file(str(file_path), str(encrypted_tmp_path), encryption_key)
            self._notify("  ✓ File encrypted")

            self._notify("Step 3/4: Uploading encrypted file to IPFS...")
            ipfs_result = self.storage.upload_file(str(encrypted_tmp_path), pin=pin_to_ipfs)
            ipfs_cid = ipfs_result['cid']
            self._notify(f"  ✓ CID: {ipfs_cid[:20]}... (points to ciphertext)")

            self._notify("Step 4/4: Recording on blockchain...")
            tx_receipt = self.connector.add_evidence(
                case_id=case_id, file_hash=file_hash, ipfs_cid=ipfs_cid
            )
            self._notify(f"  ✓ Transaction: {tx_receipt.transaction_hash[:20]}...")

            evidence_id = self.connector.get_evidence_count()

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

            self._notify("Submission complete! (evidence encrypted at rest in IPFS)")
            return result

        except crypto_utils.EncryptionKeyError as e:
            error_msg = f"Encryption key error: {str(e)}"
            self._notify(f"✗ {error_msg}")
            return self._create_error_result(file_path, case_id, error_msg)
        except Exception as e:
            error_msg = f"Submission failed: {str(e)}"
            self._notify(f"✗ {error_msg}")
            return self._create_error_result(file_path, case_id, error_msg)
        finally:
            if encrypted_tmp_path is not None and encrypted_tmp_path.exists():
                try:
                    encrypted_tmp_path.unlink()
                except OSError:
                    pass

    def verify_evidence(self, evidence_id: int, file_path: str) -> Dict[str, Any]:
        try:
            stored = self.connector.get_evidence(evidence_id)
            file_hash = self.hasher.calculate_hash(file_path)
            hash_match = file_hash.lower() == stored['file_hash'].lower()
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
            return {'evidence_id': evidence_id, 'verified': False, 'error': str(e)}

    def retrieve_evidence(self, evidence_id: int, output_dir: str = "./retrieved") -> Dict[str, Any]:
        encrypted_tmp_path: Optional[Path] = None
        try:
            evidence = self.connector.get_evidence(evidence_id)
            output_path = Path(output_dir)
            output_path.mkdir(parents=True, exist_ok=True)

            file_name = f"evidence_{evidence_id}_{evidence['case_id']}.bin"
            output_file = output_path / file_name

            fd, tmp_name = tempfile.mkstemp(prefix="evidence_dl_", suffix=".enc")
            os.close(fd)
            encrypted_tmp_path = Path(tmp_name)
            self.storage.download_file(evidence['ipfs_cid'], str(encrypted_tmp_path))

            encryption_key = self._get_encryption_key()
            crypto_utils.decrypt_file(str(encrypted_tmp_path), str(output_file), encryption_key)

            downloaded_hash = self.hasher.calculate_hash(str(output_file))
            hash_match = downloaded_hash.lower() == evidence['file_hash'].lower()

            return {
                'success': True,
                'evidence_id': evidence_id,
                'downloaded_to': str(output_file),
                'file_size': output_file.stat().st_size,
                'hash_verified': hash_match,
                'original_hash': evidence['file_hash'],
                'downloaded_hash': downloaded_hash,
                'ipfs_cid': evidence['ipfs_cid']
            }
        except crypto_utils.EncryptionKeyError as e:
            return {'success': False, 'evidence_id': evidence_id, 'error': f"Encryption key error: {e}"}
        except ValueError as e:
            return {
                'success': False, 'evidence_id': evidence_id,
                'error': f"Decryption/authentication failed (possible tampering "
                         f"of stored evidence, or wrong key): {e}"
            }
        except Exception as e:
            return {'success': False, 'evidence_id': evidence_id, 'error': str(e)}
        finally:
            if encrypted_tmp_path is not None and encrypted_tmp_path.exists():
                try:
                    encrypted_tmp_path.unlink()
                except OSError:
                    pass

    def get_evidence_details(self, evidence_id: int) -> Dict[str, Any]:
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
            return {'evidence_id': evidence_id, 'error': str(e)}

    def _create_error_result(self, file_path: Path, case_id: str, error: str) -> SubmissionResult:
        return SubmissionResult(
            success=False, evidence_id=None, file_hash="", ipfs_cid="",
            transaction_hash="", block_number=0, case_id=case_id,
            file_path=str(file_path), file_size=0,
            timestamp=datetime.now().isoformat(), uploader="", gas_used=0, error=error
        )

    def test_connections(self) -> Dict[str, Any]:
        return {'blockchain': self.connector.connect(), 'ipfs': self.storage.test_connection()}

    def close(self):
        self.storage.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


def submit_evidence(
    file_path: str, case_id: str, contract_address: str, private_key: str,
    blockchain_url: str = 'http://localhost:8545', ipfs_host: str = 'localhost'
) -> SubmissionResult:
    orchestrator = EvidenceOrchestrator(
        contract_address=contract_address, blockchain_url=blockchain_url, ipfs_host=ipfs_host
    )
    orchestrator.initialize_contract(contract_address, private_key)
    return orchestrator.submit_evidence(file_path=file_path, case_id=case_id)


if __name__ == "__main__":
    print("Evidence Orchestrator Module")
    print("="*50)
    print("This module coordinates the evidence submission workflow.")
    print("Evidence is now encrypted (AES-256-GCM) before upload to IPFS -")
    print("see crypto_utils.py. Use CLI tool or import for programmatic access.")
