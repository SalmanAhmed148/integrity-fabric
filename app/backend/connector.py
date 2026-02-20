"""
connector.py - Blockchain Connector Module for Integrity Fabric

This module provides integration with Ethereum blockchain using web3.py.
It handles connection, contract interaction, and transaction management.

Author: Integrity Fabric Team
Version: 1.0.0
"""

import json
import os
from typing import Optional, Dict, Any, List, Tuple
from pathlib import Path
from dataclasses import dataclass
from decimal import Decimal


@dataclass
class TransactionReceipt:
    """Data class for transaction receipt information."""
    transaction_hash: str
    block_number: int
    gas_used: int
    status: bool
    from_address: str
    to_address: str
    logs: List[Dict]


class BlockchainConnector:
    """
    A class to handle blockchain connectivity and smart contract interactions.
    
    This connector uses web3.py to interact with Ethereum-based blockchains,
    specifically designed for the ForensicRegistry smart contract.
    """
    
    def __init__(self, provider_url: str = 'http://localhost:8545'):
        """
        Initialize blockchain connector.
        
        Args:
            provider_url: URL of the Ethereum node (default: Ganache in Docker)
        """
        self.provider_url = provider_url
        self._w3 = None
        self._contract = None
        self._contract_address = None
        self._abi = None
        self._account = None
        self._private_key = None
    
    def _get_web3(self):
        """Lazy initialization of Web3 connection."""
        if self._w3 is None:
            try:
                from web3 import Web3
                self._w3 = Web3(Web3.HTTPProvider(self.provider_url))
                
                if not self._w3.is_connected():
                    raise ConnectionError(
                        f"Cannot connect to blockchain at {self.provider_url}. "
                        f"Ensure Ganache/Ethereum node is running."
                    )
            except ImportError:
                raise ImportError(
                    "web3.py not installed. "
                    "Install with: pip install web3"
                )
        return self._w3
    
    def connect(self) -> Dict[str, Any]:
        """
        Test connection to blockchain.
        
        Returns:
            dict: Connection status and node info
        """
        try:
            w3 = self._get_web3()
            
            return {
                'connected': True,
                'block_number': w3.eth.block_number,
                'chain_id': w3.eth.chain_id,
                'gas_price': w3.eth.gas_price,
                'provider': self.provider_url
            }
        except Exception as e:
            return {
                'connected': False,
                'error': str(e),
                'provider': self.provider_url
            }
    
    def load_contract(self, contract_address: str, abi_path: Optional[str] = None) -> bool:
        """
        Load smart contract instance.
        
        Args:
            contract_address: Deployed contract address
            abi_path: Path to ABI JSON file (optional)
            
        Returns:
            bool: True if contract loaded successfully
        """
        w3 = self._get_web3()
        
        # Load ABI from file or use embedded
        if abi_path and Path(abi_path).exists():
            with open(abi_path, 'r') as f:
                abi = json.load(f)
        else:
            # Try to load from default location
            default_abi = Path(__file__).parent.parent / 'contracts' / 'ForensicRegistry_abi.json'
            if default_abi.exists():
                with open(default_abi, 'r') as f:
                    abi = json.load(f)
            else:
                raise FileNotFoundError(
                    "Contract ABI not found. "
                    "Please deploy contract first or provide ABI path."
                )
        
        # Store checksum address
        self._contract_address = w3.to_checksum_address(contract_address)
        self._abi = abi
        
        # Create contract instance
        self._contract = w3.eth.contract(
            address=self._contract_address,
            abi=self._abi
        )
        
        return True
    
    def set_account(self, private_key: str):
        """
        Set the account for signing transactions.
        
        Args:
            private_key: Ethereum private key (with or without 0x prefix)
        """
        w3 = self._get_web3()
        
        # Ensure private key has 0x prefix
        if not private_key.startswith('0x'):
            private_key = '0x' + private_key
        
        self._private_key = private_key
        self._account = w3.eth.account.from_key(private_key)
    
    def get_account_balance(self, address: Optional[str] = None) -> Dict[str, Any]:
        """
        Get ETH balance of an address.
        
        Args:
            address: Ethereum address (default: current account)
            
        Returns:
            dict: Balance in wei and ether
        """
        w3 = self._get_web3()
        
        if address is None:
            if self._account is None:
                raise ValueError("No account set. Call set_account() first.")
            address = self._account.address
        
        address = w3.to_checksum_address(address)
        balance_wei = w3.eth.get_balance(address)
        balance_eth = w3.from_wei(balance_wei, 'ether')
        
        return {
            'address': address,
            'balance_wei': balance_wei,
            'balance_eth': float(balance_eth),
            'balance_formatted': f"{float(balance_eth):.4f} ETH"
        }
    
    # ============ Smart Contract Functions ============
    
    def add_evidence(
        self,
        case_id: str,
        file_hash: str,
        ipfs_cid: str,
        gas_limit: int = 500000
    ) -> TransactionReceipt:
        """
        Add evidence to the blockchain registry.
        
        Args:
            case_id: Case identifier
            file_hash: SHA-256 hash of the evidence file
            ipfs_cid: IPFS Content Identifier
            gas_limit: Maximum gas for transaction
            
        Returns:
            TransactionReceipt: Transaction details
        """
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        
        if self._account is None:
            raise ValueError("No account set. Call set_account() first.")
        
        w3 = self._get_web3()
        
        # Build transaction
        tx = self._contract.functions.addEvidence(
            case_id,
            file_hash,
            ipfs_cid
        ).build_transaction({
            'from': self._account.address,
            'nonce': w3.eth.get_transaction_count(self._account.address),
            'gas': gas_limit,
            'gasPrice': w3.eth.gas_price
        })
        
        # Sign and send transaction
        signed_tx = w3.eth.account.sign_transaction(tx, self._private_key)
        tx_hash = w3.eth.send_raw_transaction(signed_tx.raw_transaction)
        
        # Wait for receipt
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
        
        return TransactionReceipt(
            transaction_hash=receipt['transactionHash'].hex(),
            block_number=receipt['blockNumber'],
            gas_used=receipt['gasUsed'],
            status=receipt['status'] == 1,
            from_address=receipt['from'],
            to_address=receipt['to'],
            logs=receipt.get('logs', [])
        )
    
    def get_evidence(self, evidence_id: int) -> Dict[str, Any]:
        """
        Retrieve evidence details from blockchain.
        
        Args:
            evidence_id: ID of the evidence
            
        Returns:
            dict: Evidence details
        """
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        
        result = self._contract.functions.getEvidence(evidence_id).call()
        
        return {
            'id': result[0],
            'case_id': result[1],
            'file_hash': result[2],
            'ipfs_cid': result[3],
            'uploader': result[4],
            'timestamp': result[5],
            'status': result[6],
            'current_custodian': result[7]
        }
    
    def transfer_custody(
        self,
        evidence_id: int,
        to_address: str,
        reason: str,
        gas_limit: int = 300000
    ) -> TransactionReceipt:
        """
        Transfer custody of evidence to another investigator.
        
        Args:
            evidence_id: ID of the evidence
            to_address: Address of recipient
            reason: Reason for transfer
            gas_limit: Maximum gas for transaction
            
        Returns:
            TransactionReceipt: Transaction details
        """
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        
        if self._account is None:
            raise ValueError("No account set. Call set_account() first.")
        
        w3 = self._get_web3()
        to_address = w3.to_checksum_address(to_address)
        
        tx = self._contract.functions.transferCustody(
            evidence_id,
            to_address,
            reason
        ).build_transaction({
            'from': self._account.address,
            'nonce': w3.eth.get_transaction_count(self._account.address),
            'gas': gas_limit,
            'gasPrice': w3.eth.gas_price
        })
        
        signed_tx = w3.eth.account.sign_transaction(tx, self._private_key)
        tx_hash = w3.eth.send_raw_transaction(signed_tx.raw_transaction)
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
        
        return TransactionReceipt(
            transaction_hash=receipt['transactionHash'].hex(),
            block_number=receipt['blockNumber'],
            gas_used=receipt['gasUsed'],
            status=receipt['status'] == 1,
            from_address=receipt['from'],
            to_address=receipt['to'],
            logs=receipt.get('logs', [])
        )
    
    def whitelist_investigator(
        self,
        address: str,
        name: str,
        role: str,
        badge_id: str,
        gas_limit: int = 300000
    ) -> TransactionReceipt:
        """
        Whitelist a new investigator (chief only).
        
        Args:
            address: Investigator's Ethereum address
            name: Full name
            role: Role/department
            badge_id: Badge number
            gas_limit: Maximum gas for transaction
            
        Returns:
            TransactionReceipt: Transaction details
        """
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        
        if self._account is None:
            raise ValueError("No account set. Call set_account() first.")
        
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        
        tx = self._contract.functions.whitelistInvestigator(
            address,
            name,
            role,
            badge_id
        ).build_transaction({
            'from': self._account.address,
            'nonce': w3.eth.get_transaction_count(self._account.address),
            'gas': gas_limit,
            'gasPrice': w3.eth.gas_price
        })
        
        signed_tx = w3.eth.account.sign_transaction(tx, self._private_key)
        tx_hash = w3.eth.send_raw_transaction(signed_tx.raw_transaction)
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
        
        return TransactionReceipt(
            transaction_hash=receipt['transactionHash'].hex(),
            block_number=receipt['blockNumber'],
            gas_used=receipt['gasUsed'],
            status=receipt['status'] == 1,
            from_address=receipt['from'],
            to_address=receipt['to'],
            logs=receipt.get('logs', [])
        )
    
    def get_investigator(self, address: str) -> Dict[str, Any]:
        """
        Get investigator details.
        
        Args:
            address: Investigator's Ethereum address
            
        Returns:
            dict: Investigator details
        """
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        
        result = self._contract.functions.getInvestigator(address).call()
        
        return {
            'address': result[0],
            'name': result[1],
            'role': result[2],
            'badge_id': result[3],
            'is_whitelisted': result[4],
            'registered_at': result[5]
        }
    
    def check_authorization(self, address: str) -> bool:
        """
        Check if an address is whitelisted.
        
        Args:
            address: Ethereum address to check
            
        Returns:
            bool: True if whitelisted
        """
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        
        return self._contract.functions.checkAuthorization(address).call()
    
    def get_evidence_count(self) -> int:
        """
        Get total number of evidence entries.
        
        Returns:
            int: Evidence count
        """
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        
        return self._contract.functions.evidenceCount().call()
    
    def get_custody_history(self, evidence_id: int) -> List[Dict[str, Any]]:
        """
        Get custody transfer history for evidence.
        
        Args:
            evidence_id: ID of the evidence
            
        Returns:
            list: List of custody transfers
        """
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        
        history = self._contract.functions.getCustodyHistory(evidence_id).call()
        
        return [
            {
                'evidence_id': h[0],
                'from': h[1],
                'to': h[2],
                'timestamp': h[3],
                'reason': h[4]
            }
            for h in history
        ]
    
    def verify_evidence_hash(self, evidence_id: int, file_hash: str) -> bool:
        """
        Verify if a file hash matches stored evidence.
        
        Args:
            evidence_id: ID of the evidence
            file_hash: Hash to verify
            
        Returns:
            bool: True if hashes match
        """
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        
        return self._contract.functions.verifyEvidenceHash(evidence_id, file_hash).call()
    
    def get_case_evidence(self, case_id: str) -> List[int]:
        """
        Get all evidence IDs for a case.
        
        Args:
            case_id: Case identifier
            
        Returns:
            list: List of evidence IDs
        """
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        
        return self._contract.functions.getCaseEvidence(case_id).call()
    
    def get_chief(self) -> str:
        """
        Get the chief investigator address.
        
        Returns:
            str: Chief's Ethereum address
        """
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        
        return self._contract.functions.chief().call()


# Convenience functions
def connect_to_blockchain(provider_url: str = 'http://localhost:8545') -> BlockchainConnector:
    """
    Create and return a blockchain connector.
    
    Args:
        provider_url: URL of the Ethereum node
        
    Returns:
        BlockchainConnector: Connected connector instance
    """
    connector = BlockchainConnector(provider_url)
    return connector


if __name__ == "__main__":
    # Test when run directly
    import sys
    
    print("Testing Blockchain Connector...")
    connector = BlockchainConnector()
    
    # Test connection
    conn = connector.connect()
    if conn['connected']:
        print(f"✓ Connected to blockchain")
        print(f"  Block Number: {conn['block_number']}")
        print(f"  Chain ID: {conn['chain_id']}")
        print(f"  Gas Price: {conn['gas_price']}")
    else:
        print(f"✗ Connection failed: {conn.get('error')}")
        sys.exit(1)