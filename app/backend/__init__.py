"""
Backend modules for Integrity Fabric.

This package contains modules for:
- hasher: SHA-256 file hashing
- storage: IPFS integration
- connector: Blockchain/web3.py integration
- orchestrator: Workflow coordination
- admin_tools: Account and system management
"""

from .hasher import FileHasher, calculate_hash, verify_file
from .storage import IPFSStorage, upload_to_ipfs, download_from_ipfs
from .connector import BlockchainConnector, connect_to_blockchain
from .orchestrator import EvidenceOrchestrator, submit_evidence, SubmissionResult
from .admin_tools import AccountManager, SystemInitializer, InvestigatorAccount

__all__ = [
    'FileHasher',
    'calculate_hash',
    'verify_file',
    'IPFSStorage',
    'upload_to_ipfs',
    'download_from_ipfs',
    'BlockchainConnector',
    'connect_to_blockchain',
    'EvidenceOrchestrator',
    'submit_evidence',
    'SubmissionResult',
    'AccountManager',
    'SystemInitializer',
    'InvestigatorAccount',
]