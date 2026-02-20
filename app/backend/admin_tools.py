"""
admin_tools.py - Administrative Tools for Integrity Fabric

This module provides tools for account management, investigator
whitelisting, and system administration.

Author: Integrity Fabric Team
Version: 1.0.0
"""

import os
import json
from typing import Dict, Any, Optional
from pathlib import Path
from dataclasses import dataclass, asdict
from datetime import datetime

from eth_account import Account


@dataclass
class InvestigatorAccount:
    """Represents an investigator account."""
    address: str
    private_key: str
    name: str
    role: str
    badge_id: str
    created_at: str
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary (excludes private key for safety)."""
        return {
            'address': self.address,
            'name': self.name,
            'role': self.role,
            'badge_id': self.badge_id,
            'created_at': self.created_at
        }
    
    def to_secure_dict(self) -> Dict[str, Any]:
        """Convert to dictionary with private key (for secure storage)."""
        return {
            'address': self.address,
            'private_key': self.private_key,
            'name': self.name,
            'role': self.role,
            'badge_id': self.badge_id,
            'created_at': self.created_at
        }


class AccountManager:
    """
    Manages Ethereum accounts for investigators.
    
    This class provides functionality to:
    - Create new investigator accounts
    - Store and retrieve account information
    - Manage whitelisting on the blockchain
    """
    
    def __init__(self, accounts_file: str = 'accounts.json'):
        """
        Initialize account manager.
        
        Args:
            accounts_file: File to store account information
        """
        self.accounts_file = Path(accounts_file)
        self._accounts: Dict[str, InvestigatorAccount] = {}
        self._load_accounts()
    
    def _load_accounts(self):
        """Load accounts from file."""
        if self.accounts_file.exists():
            try:
                with open(self.accounts_file, 'r') as f:
                    data = json.load(f)
                    for addr, acc in data.items():
                        self._accounts[addr] = InvestigatorAccount(**acc)
            except Exception as e:
                print(f"Warning: Could not load accounts: {e}")
    
    def _save_accounts(self):
        """Save accounts to file."""
        data = {addr: acc.to_secure_dict() for addr, acc in self._accounts.items()}
        with open(self.accounts_file, 'w') as f:
            json.dump(data, f, indent=2)
    
    def create_account(
        self,
        name: str,
        role: str,
        badge_id: str,
        extra_entropy: str = ''
    ) -> InvestigatorAccount:
        """
        Create a new Ethereum account for an investigator.
        
        Args:
            name: Full name of investigator
            role: Role/department
            badge_id: Official badge number
            extra_entropy: Extra entropy for key generation
            
        Returns:
            InvestigatorAccount: New account details
        """
        # Create new account
        account = Account.create(extra_entropy + name + badge_id + str(datetime.now()))
        
        investigator = InvestigatorAccount(
            address=account.address,
            private_key=account.key.hex(),
            name=name,
            role=role,
            badge_id=badge_id,
            created_at=datetime.now().isoformat()
        )
        
        # Store account
        self._accounts[investigator.address] = investigator
        self._save_accounts()
        
        return investigator
    
    def get_account(self, address: str) -> Optional[InvestigatorAccount]:
        """
        Get account by address.
        
        Args:
            address: Ethereum address
            
        Returns:
            InvestigatorAccount or None
        """
        return self._accounts.get(address)
    
    def get_all_accounts(self) -> list:
        """
        Get all accounts (without private keys).
        
        Returns:
            list: List of account dictionaries
        """
        return [acc.to_dict() for acc in self._accounts.values()]
    
    def get_private_key(self, address: str) -> Optional[str]:
        """
        Get private key for an address.
        
        Args:
            address: Ethereum address
            
        Returns:
            str: Private key or None
        """
        account = self._accounts.get(address)
        return account.private_key if account else None
    
    def delete_account(self, address: str) -> bool:
        """
        Delete an account.
        
        Args:
            address: Ethereum address to delete
            
        Returns:
            bool: True if deleted
        """
        if address in self._accounts:
            del self._accounts[address]
            self._save_accounts()
            return True
        return False
    
    def import_account(
        self,
        private_key: str,
        name: str,
        role: str,
        badge_id: str
    ) -> InvestigatorAccount:
        """
        Import an existing account.
        
        Args:
            private_key: Private key (with or without 0x prefix)
            name: Full name
            role: Role/department
            badge_id: Badge number
            
        Returns:
            InvestigatorAccount: Imported account
        """
        # Ensure 0x prefix
        if not private_key.startswith('0x'):
            private_key = '0x' + private_key
        
        account = Account.from_key(private_key)
        
        investigator = InvestigatorAccount(
            address=account.address,
            private_key=private_key,
            name=name,
            role=role,
            badge_id=badge_id,
            created_at=datetime.now().isoformat()
        )
        
        self._accounts[investigator.address] = investigator
        self._save_accounts()
        
        return investigator


class SystemInitializer:
    """
    Initializes the Integrity Fabric system.
    
    Handles initial setup including:
    - Contract deployment
    - Chief account setup
    - Initial configuration
    """
    
    def __init__(self, blockchain_url: str = 'http://localhost:8545'):
        """
        Initialize system initializer.
        
        Args:
            blockchain_url: Blockchain node URL
        """
        self.blockchain_url = blockchain_url
    
    def deploy_contract(
        self,
        chief_private_key: str,
        contract_path: str = 'contracts/ForensicRegistry.sol'
    ) -> Dict[str, Any]:
        """
        Deploy the ForensicRegistry smart contract.
        
        Args:
            chief_private_key: Private key of chief investigator
            contract_path: Path to contract source
            
        Returns:
            dict: Deployment result with contract address
        """
        try:
            from web3 import Web3
            from solcx import compile_source
        except ImportError as e:
            raise ImportError(f"Required library not installed: {e}")
        
        # Connect to blockchain
        w3 = Web3(Web3.HTTPProvider(self.blockchain_url))
        
        if not w3.is_connected():
            raise ConnectionError(f"Cannot connect to blockchain at {self.blockchain_url}")
        
        # Set up chief account
        if not chief_private_key.startswith('0x'):
            chief_private_key = '0x' + chief_private_key
        
        chief_account = w3.eth.account.from_key(chief_private_key)
        
        # Read and compile contract
        contract_file = Path(contract_path)
        if not contract_file.exists():
            raise FileNotFoundError(f"Contract not found: {contract_path}")
        
        with open(contract_file, 'r') as f:
            source = f.read()
        
        print("Compiling contract...")
        compiled = compile_source(source, output_values=['abi', 'bin'])
        
        # Get contract interface
        contract_id, contract_interface = compiled.popitem()
        abi = contract_interface['abi']
        bytecode = contract_interface['bin']
        
        # Deploy contract
        print("Deploying contract...")
        Contract = w3.eth.contract(abi=abi, bytecode=bytecode)
        
        tx = Contract.constructor().build_transaction({
            'from': chief_account.address,
            'nonce': w3.eth.get_transaction_count(chief_account.address),
            'gas': 2000000,
            'gasPrice': w3.eth.gas_price
        })
        
        signed_tx = w3.eth.account.sign_transaction(tx, chief_private_key)
        tx_hash = w3.eth.send_raw_transaction(signed_tx.raw_transaction)
        
        print(f"Waiting for deployment... (tx: {tx_hash.hex()[:20]}...)")
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
        
        contract_address = receipt['contractAddress']
        
        # Save ABI
        abi_file = Path('app/contracts/ForensicRegistry_abi.json')
        abi_file.parent.mkdir(parents=True, exist_ok=True)
        with open(abi_file, 'w') as f:
            json.dump(abi, f, indent=2)
        
        return {
            'success': True,
            'contract_address': contract_address,
            'transaction_hash': receipt['transactionHash'].hex(),
            'block_number': receipt['blockNumber'],
            'gas_used': receipt['gasUsed'],
            'chief_address': chief_account.address,
            'abi_file': str(abi_file)
        }
    
    def setup_demo_accounts(self, ganache_accounts: list) -> Dict[str, Any]:
        """
        Set up demo accounts from Ganache.
        
        Args:
            ganache_accounts: List of (address, private_key) tuples
            
        Returns:
            dict: Setup results
        """
        manager = AccountManager()
        created = []
        
        # First account is chief
        if ganache_accounts:
            chief_addr, chief_key = ganache_accounts[0]
            manager.import_account(
                private_key=chief_key,
                name="Chief Investigator",
                role="Chief",
                badge_id="CHIEF-001"
            )
            created.append({
                'address': chief_addr,
                'name': "Chief Investigator",
                'role': "Chief"
            })
        
        # Create additional investigators
        roles = [
            ("Detective", "DET"),
            ("Forensic Analyst", "FA"),
            ("Prosecutor", "PRO"),
            ("Lab Technician", "LT")
        ]
        
        for i, (addr, key) in enumerate(ganache_accounts[1:6], 1):
            if i <= len(roles):
                role, prefix = roles[i-1]
                account = manager.import_account(
                    private_key=key,
                    name=f"{role} {i}",
                    role=role,
                    badge_id=f"{prefix}-{i:03d}"
                )
                created.append({
                    'address': addr,
                    'name': account.name,
                    'role': role
                })
        
        return {
            'success': True,
            'accounts_created': len(created),
            'accounts': created
        }


def print_account_info(account: InvestigatorAccount, show_private_key: bool = False):
    """Print formatted account information."""
    print(f"\n{'='*60}")
    print("INVESTIGATOR ACCOUNT")
    print(f"{'='*60}")
    print(f"Name:       {account.name}")
    print(f"Role:       {account.role}")
    print(f"Badge ID:   {account.badge_id}")
    print(f"Address:    {account.address}")
    if show_private_key:
        print(f"Private Key: {account.private_key}")
    print(f"Created:    {account.created_at}")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    # Demo when run directly
    print("Admin Tools for Integrity Fabric")
    print("="*50)
    
    # Create account manager
    manager = AccountManager()
    
    # Create a demo account
    print("\nCreating demo investigator account...")
    account = manager.create_account(
        name="Detective Sarah Khan",
        role="Homicide Investigation",
        badge_id="HKD-4521"
    )
    
    print_account_info(account, show_private_key=True)
    
    print(f"Total accounts: {len(manager.get_all_accounts())}")