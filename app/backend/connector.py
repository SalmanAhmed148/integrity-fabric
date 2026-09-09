"""
connector.py - Blockchain Connector Module for Integrity Fabric

This module provides integration with Ethereum blockchain using web3.py.
It handles connection, contract interaction, and transaction management.

Author: Integrity Fabric Team
Version: 1.2.0 (Semester 8 - department admins, individual judge accounts, fraud flagging)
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
    revert_reason: Optional[str] = None


def _inject_poa_middleware(w3):
    """
    Inject POA middleware so web3.py can parse blocks from this Clique PoA
    chain. Clique appends validator signature bytes to the block's
    extraData field, making it longer than the 32 bytes web3.py expects by
    default for non-PoA chains. Without this, ANY call that touches a
    block (get_block, eth.block_number, estimate_gas, send_raw_transaction,
    wait_for_transaction_receipt, etc.) raises ExtraDataLengthError -
    which would break every command in cli.py, not just deploy.py.
    """
    try:
        # web3.py >= 6.5 / v7+ naming
        from web3.middleware import ExtraDataToPOAMiddleware
        w3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)
    except ImportError:
        # older web3.py < 6.5 naming
        from web3.middleware import geth_poa_middleware
        w3.middleware_onion.inject(geth_poa_middleware, layer=0)


DEFAULT_KEYSTORE_DIR = './geth-data/police/keystore'
DEFAULT_PASSPHRASE_FILE = './keystores/passphrase.txt'

# Maps NODE_ROLE values to that infrastructure node's OWN keystore
# directory and the .env variable holding its OWN address. This is for
# the 3 physical/container nodes (police/forensic/court) - each already
# unlocks and mines as its own address per start-node.sh, so it makes
# sense for cli.py running ON that machine to sign as that same identity
# by default too.
NODE_ROLE_KEYSTORE_MAP = {
    'police':   ('./geth-data/police/keystore',   'POLICE_ADDRESS'),
    'forensic': ('./geth-data/forensic/keystore', 'FORENSIC_ADDRESS'),
    'court':    ('./geth-data/court/keystore',    'COURT_ADDRESS'),
}


def is_valid_private_key(key: Optional[str]) -> bool:
    """
    Check whether a string is a plausible raw private key (64 hex chars,
    optionally 0x-prefixed) - as opposed to None, empty, or a leftover
    placeholder like '0xYOUR_CHIEF_PRIVATE_KEY_HERE' in .env.
    """
    if not key:
        return False
    k = key[2:] if key.startswith('0x') else key
    if len(k) != 64:
        return False
    try:
        int(k, 16)
        return True
    except ValueError:
        return False


def _find_keystore_file(keystore_dir: str, address: Optional[str] = None) -> Path:
    """Find a keystore JSON file, preferring one matching `address` if given."""
    keystore_path = Path(keystore_dir)
    if not keystore_path.exists():
        raise FileNotFoundError(f"Keystore directory not found: {keystore_dir}")

    candidates = sorted(keystore_path.glob("UTC--*"))
    if not candidates:
        raise FileNotFoundError(f"No keystore files (UTC--*) found in {keystore_dir}")

    if address:
        addr_hex = address.lower().replace('0x', '')
        for c in candidates:
            if addr_hex in c.name.lower():
                return c

    return candidates[0]


class BlockchainConnector:
    """
    A class to handle blockchain connectivity and smart contract interactions.

    This connector uses web3.py to interact with Ethereum-based blockchains,
    specifically designed for the ForensicRegistry smart contract.
    """

    def __init__(self, provider_url: str = 'http://localhost:8545'):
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
                _inject_poa_middleware(self._w3)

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
        """Test connection to blockchain."""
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
        """Load smart contract instance."""
        w3 = self._get_web3()

        if abi_path and Path(abi_path).exists():
            with open(abi_path, 'r') as f:
                abi = json.load(f)
        else:
            repo_root = Path(__file__).parent.parent.parent
            candidates = [
                repo_root / 'ForensicRegistry_abi.json',              # deploy.py's actual output location
                repo_root / 'contracts' / 'ForensicRegistry_abi.json',
                repo_root / 'app' / 'contracts' / 'ForensicRegistry_abi.json',
            ]

            default_abi = next((c for c in candidates if c.exists()), None)

            if default_abi:
                with open(default_abi, 'r') as f:
                    abi = json.load(f)
            else:
                raise FileNotFoundError(
                    "Contract ABI not found in any of: "
                    + ", ".join(str(c) for c in candidates)
                    + ". Please deploy the contract first (python deploy.py) or provide --contract abi_path."
                )

        self._contract_address = w3.to_checksum_address(contract_address)
        self._abi = abi
        self._contract = w3.eth.contract(
            address=self._contract_address,
            abi=self._abi
        )
        return True

    def set_account(self, private_key: str):
        """Set the account for signing transactions."""
        w3 = self._get_web3()
        if not private_key.startswith('0x'):
            private_key = '0x' + private_key
        self._private_key = private_key
        self._account = w3.eth.account.from_key(private_key)

    def set_account_from_keystore(
        self,
        keystore_dir: str = DEFAULT_KEYSTORE_DIR,
        passphrase_file: str = DEFAULT_PASSPHRASE_FILE,
        address: Optional[str] = None
    ):
        """Set the signing account by decrypting a geth keystore file."""
        from eth_account import Account

        keystore_file = _find_keystore_file(keystore_dir, address)

        passphrase_path = Path(passphrase_file)
        if not passphrase_path.exists():
            raise FileNotFoundError(f"Passphrase file not found: {passphrase_file}")
        passphrase = passphrase_path.read_text().strip()

        with open(keystore_file, 'r') as f:
            keystore_json = json.load(f)

        private_key_bytes = Account.decrypt(keystore_json, passphrase)
        # NOTE: newer hexbytes (1.0+) makes HexBytes.hex() return a
        # string that ALREADY includes the "0x" prefix, unlike stdlib
        # bytes.hex(). Blindly doing '0x' + private_key_bytes.hex() then
        # produces a broken "0x0x..." key and every keystore-based
        # signing call fails. Normalize instead of assuming either way.
        hex_str = private_key_bytes.hex()
        private_key = hex_str if hex_str.startswith('0x') else '0x' + hex_str
        self.set_account(private_key)

    def set_account_auto(self, explicit_key: Optional[str] = None) -> str:
        """
        Resolve and set the signing account WITHOUT requiring a human to
        paste a private key, using this priority order:

          1. `explicit_key` if it's a genuine private key (e.g. from
             --private-key) - an explicit override always wins.
          2. LOCAL_KEYSTORE_DIR (+ optional LOCAL_ADDRESS, LOCAL_PASSPHRASE_FILE)
             from the environment - THIS machine's own personal identity.
             Meant for any individual investigator, department admin,
             prosecutor, or judge who has their own keystore on their own
             laptop, regardless of whether that laptop is one of the 3
             infrastructure nodes.
          3. NODE_ROLE from the environment (police/forensic/court) -
             falls back to that infrastructure node's OWN keystore/address,
             matching the identity start-node.sh already unlocks that
             node with for mining. Useful when cli.py is run directly on
             one of the 3 node machines/containers by whoever is
             operating it, without a personal LOCAL_KEYSTORE_DIR set up.
          4. The Chief's keystore - the original, most-privileged
             fallback. Kept last on purpose: it should be the least
             common case, not the default for everyone.

        Returns a short string describing which path was used, so
        callers (cli.py) can tell the person who they're about to sign
        as, instead of silently guessing.
        """
        if explicit_key and is_valid_private_key(explicit_key):
            self.set_account(explicit_key)
            return f"explicit --private-key ({self._account.address})"

        local_dir = os.getenv('LOCAL_KEYSTORE_DIR')
        if local_dir:
            local_address = os.getenv('LOCAL_ADDRESS') or None
            local_passphrase = os.getenv('LOCAL_PASSPHRASE_FILE', DEFAULT_PASSPHRASE_FILE)
            self.set_account_from_keystore(
                keystore_dir=local_dir,
                passphrase_file=local_passphrase,
                address=local_address
            )
            return f"LOCAL_KEYSTORE_DIR ({self._account.address})"

        node_role = (os.getenv('NODE_ROLE') or '').strip().lower()
        if node_role in NODE_ROLE_KEYSTORE_MAP:
            keystore_dir, address_env_var = NODE_ROLE_KEYSTORE_MAP[node_role]
            node_address = os.getenv(address_env_var) or None
            passphrase_file = os.getenv('PASSPHRASE_FILE', DEFAULT_PASSPHRASE_FILE)
            self.set_account_from_keystore(
                keystore_dir=keystore_dir,
                passphrase_file=passphrase_file,
                address=node_address
            )
            return f"NODE_ROLE={node_role} ({self._account.address})"

        chief_address = os.getenv('CHIEF_ADDRESS') or None
        self.set_account_from_keystore(address=chief_address)
        return f"Chief keystore fallback ({self._account.address})"

    def get_account_balance(self, address: Optional[str] = None) -> Dict[str, Any]:
        """Get ETH balance of an address."""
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

    def fund_account(self, to_address: str, amount_ether: float = 10.0, gas_limit: int = 21000) -> TransactionReceipt:
        """
        Send a plain ETH transfer (no contract call) to fund a freshly
        whitelisted account. Only the genesis-allocated addresses
        (Chief/Police/Forensic/Court) start with any balance on this
        network - every new investigator/admin/judge keystore starts at
        0 ETH and cannot pay gas for its FIRST transaction until someone
        funds it first. Must be called with an account that already has
        a balance set via set_account()/set_account_auto().
        """
        if self._account is None:
            raise ValueError("No account set. Call set_account()/set_account_auto() first.")

        w3 = self._get_web3()
        to_address = w3.to_checksum_address(to_address)
        value_wei = w3.to_wei(amount_ether, 'ether')

        tx = {
            'from': self._account.address,
            'to': to_address,
            'value': value_wei,
            'nonce': w3.eth.get_transaction_count(self._account.address),
            'gas': gas_limit,
            'gasPrice': w3.eth.gas_price,
            'chainId': w3.eth.chain_id
        }
        signed_tx = w3.eth.account.sign_transaction(tx, self._private_key)
        tx_hash = w3.eth.send_raw_transaction(
            getattr(signed_tx, 'raw_transaction', None) or getattr(signed_tx, 'rawTransaction', None)
        )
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

    def _build_and_send(self, fn, gas_limit: int) -> TransactionReceipt:
        """Shared helper: build, sign, send, and wait for any state-changing call."""
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        if self._account is None:
            raise ValueError("No account set. Call set_account() first.")

        w3 = self._get_web3()
        tx = fn.build_transaction({
            'from': self._account.address,
            'nonce': w3.eth.get_transaction_count(self._account.address),
            'gas': gas_limit,
            'gasPrice': w3.eth.gas_price
        })
        signed_tx = w3.eth.account.sign_transaction(tx, self._private_key)
        raw = getattr(signed_tx, 'raw_transaction', None) or getattr(signed_tx, 'rawTransaction', None)
        tx_hash = w3.eth.send_raw_transaction(raw)
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash)

        revert_reason = None
        if receipt['status'] != 1:
            revert_reason = self._extract_revert_reason(fn, tx, receipt['blockNumber'])

        return TransactionReceipt(
            transaction_hash=receipt['transactionHash'].hex(),
            block_number=receipt['blockNumber'],
            gas_used=receipt['gasUsed'],
            status=receipt['status'] == 1,
            from_address=receipt['from'],
            to_address=receipt['to'],
            logs=receipt.get('logs', []),
            revert_reason=revert_reason
        )

    def _extract_revert_reason(self, fn, tx: dict, block_number: int) -> str:
        """
        A mined receipt with status=0 tells you a transaction reverted,
        but not WHY - web3.py doesn't decode the revert string from a
        receipt alone. To get the actual require() message (e.g.
        "ForensicRegistry: Investigator is not in your department"),
        replay the exact same transaction as a read-only eth_call against
        the state just before it was mined - that re-executes it and
        raises a ContractLogicError carrying the real message.

        Uses w3.eth.call() with the full built transaction dict (not
        contract.functions.foo().call()) so this works uniformly across
        providers - some test/dev backends restrict the contract-function
        call helper's `from` to accounts they directly manage, but a raw
        eth_call accepts any `from` address, matching real geth behavior.
        """
        w3 = self._get_web3()
        call_tx = {k: v for k, v in tx.items() if k in ('from', 'to', 'data', 'value', 'gas')}
        try:
            w3.eth.call(call_tx, block_identifier=max(block_number - 1, 0))
            return "Reverted (no revert reason returned by the contract)"
        except Exception as e:
            msg = str(e)
            if 'execution reverted:' in msg:
                # web3 exceptions of this kind are often the str() of a
                # multi-element tuple: (readable message, raw ABI-encoded
                # revert data). A naive split on 'execution reverted:'
                # keeps everything after it, INCLUDING that trailing raw
                # hex blob and stray quote/paren characters - strip those
                # off too so only the actual require() string remains.
                reason = msg.split('execution reverted:', 1)[1]
                reason = reason.split("', '0x", 1)[0]
                reason = reason.split('", "0x', 1)[0]
                return reason.strip().strip("'\"()")
            return msg

    # ============ Smart Contract Functions ============

    def add_evidence(
        self,
        case_id: str,
        file_hash: str,
        ipfs_cid: str,
        gas_limit: int = 500000
    ) -> TransactionReceipt:
        """Add evidence to the blockchain registry."""
        return self._build_and_send(
            self._contract.functions.addEvidence(case_id, file_hash, ipfs_cid),
            gas_limit
        )

    def get_evidence(self, evidence_id: int) -> Dict[str, Any]:
        """Retrieve evidence details from blockchain."""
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

    # ---- Two-step custody transfer handshake ----
    # Replaces the old one-sided transfer_custody(). Custody now only
    # moves once the recipient explicitly accepts.

    def initiate_custody_transfer(
        self,
        evidence_id: int,
        to_address: str,
        reason: str,
        gas_limit: int = 300000
    ) -> TransactionReceipt:
        """
        Initiate a custody transfer. Must be called by the CURRENT
        custodian. Custody does NOT move yet - evidence.status becomes
        "TransferPending" until the recipient accepts or the transfer is
        cancelled/rejected.
        """
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        w3 = self._get_web3()
        to_address = w3.to_checksum_address(to_address)
        return self._build_and_send(
            self._contract.functions.initiateCustodyTransfer(evidence_id, to_address, reason),
            gas_limit
        )

    def accept_custody_transfer(self, evidence_id: int, gas_limit: int = 300000) -> TransactionReceipt:
        """
        Accept a pending custody transfer. Must be called by the
        DESIGNATED RECIPIENT. This is the moment custody actually moves
        and a completed CustodyTransfer is appended to history.
        """
        return self._build_and_send(
            self._contract.functions.acceptCustodyTransfer(evidence_id),
            gas_limit
        )

    def reject_custody_transfer(self, evidence_id: int, gas_limit: int = 200000) -> TransactionReceipt:
        """
        Reject a pending custody transfer. Must be called by the
        DESIGNATED RECIPIENT. Custody stays with the original sender.
        """
        return self._build_and_send(
            self._contract.functions.rejectCustodyTransfer(evidence_id),
            gas_limit
        )

    def cancel_custody_transfer(self, evidence_id: int, gas_limit: int = 200000) -> TransactionReceipt:
        """
        Cancel a pending custody transfer THIS account initiated. Must be
        called by the original sender (the custodian who initiated it).
        """
        return self._build_and_send(
            self._contract.functions.cancelCustodyTransfer(evidence_id),
            gas_limit
        )

    def get_pending_transfer(self, evidence_id: int) -> Optional[Dict[str, Any]]:
        """
        Get the pending transfer for a piece of evidence, if any.
        Returns None if no transfer is currently pending.
        """
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")

        result = self._contract.functions.getPendingTransfer(evidence_id).call()
        # PendingTransfer struct: (from, to, reason, initiatedAt, exists)
        if not result[4]:
            return None
        return {
            'from': result[0],
            'to': result[1],
            'reason': result[2],
            'initiated_at': result[3],
        }

    def whitelist_investigator(
        self,
        address: str,
        name: str,
        role: str,
        badge_id: str,
        gas_limit: int = 300000
    ) -> TransactionReceipt:
        """Whitelist a new investigator (chief only)."""
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(
            self._contract.functions.whitelistInvestigator(address, name, role, badge_id),
            gas_limit
        )

    # Department enum order - must match the Solidity enum
    # Department { None, Police, ForensicLab }
    DEPARTMENT_NAMES = ['None', 'Police', 'ForensicLab']

    def get_investigator(self, address: str) -> Dict[str, Any]:
        """Get investigator details, including department."""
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
            'registered_at': result[5],
            'department': self.DEPARTMENT_NAMES[result[6]]
        }

    def get_department_admin_of(self, address: str) -> str:
        """
        Returns the department this address administers ('Police' /
        'ForensicLab'), or 'None' if it isn't a Department Admin.
        """
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        dept_index = self._contract.functions.departmentAdminOf(address).call()
        return self.DEPARTMENT_NAMES[dept_index]

    # ---- Department Admin hierarchy ----
    # Shrinks the Chief key's blast radius: a Department Admin can only
    # manage investigators within their own department, never touch
    # legal status, Chief rotation, or another department's roster.

    def appoint_department_admin(self, admin_address: str, department: str, gas_limit: int = 200000) -> TransactionReceipt:
        """Appoint a Department Admin. Chief-only. department: 'Police' or 'ForensicLab'."""
        if department not in ('Police', 'ForensicLab'):
            raise ValueError("department must be 'Police' or 'ForensicLab'")
        w3 = self._get_web3()
        admin_address = w3.to_checksum_address(admin_address)
        dept_index = self.DEPARTMENT_NAMES.index(department)
        return self._build_and_send(
            self._contract.functions.appointDepartmentAdmin(admin_address, dept_index),
            gas_limit
        )

    def revoke_department_admin(self, admin_address: str, gas_limit: int = 200000) -> TransactionReceipt:
        """Revoke Department Admin privileges (their investigator status is untouched). Chief-only."""
        w3 = self._get_web3()
        admin_address = w3.to_checksum_address(admin_address)
        return self._build_and_send(
            self._contract.functions.revokeDepartmentAdmin(admin_address),
            gas_limit
        )

    def whitelist_investigator_with_department(
        self, address: str, name: str, role: str, badge_id: str, department: str, gas_limit: int = 300000
    ) -> TransactionReceipt:
        """Chief-level whitelist with an explicit department. Chief-only."""
        if department not in ('None', 'Police', 'ForensicLab'):
            raise ValueError("department must be 'None', 'Police', or 'ForensicLab'")
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        dept_index = self.DEPARTMENT_NAMES.index(department)
        return self._build_and_send(
            self._contract.functions.whitelistInvestigatorWithDepartment(address, name, role, badge_id, dept_index),
            gas_limit
        )

    def whitelist_investigator_by_admin(
        self, address: str, name: str, role: str, badge_id: str, gas_limit: int = 300000
    ) -> TransactionReceipt:
        """
        Whitelist a new investigator into the CALLING admin's own
        department. Must be signed by a Department Admin, not the Chief -
        the department is inferred on-chain from who signs this.
        """
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(
            self._contract.functions.whitelistInvestigatorByAdmin(address, name, role, badge_id),
            gas_limit
        )

    def remove_investigator_by_admin(self, address: str, gas_limit: int = 200000) -> TransactionReceipt:
        """Remove an investigator from the CALLING admin's own department only."""
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(
            self._contract.functions.removeInvestigatorByAdmin(address),
            gas_limit
        )

    # ---- Judges (individual accounts, no shared court key) ----

    def whitelist_judge(self, address: str, name: str, gas_limit: int = 200000) -> TransactionReceipt:
        """Whitelist a judge's own individual account. Chief-only."""
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(
            self._contract.functions.whitelistJudge(address, name),
            gas_limit
        )

    def remove_judge(self, address: str, gas_limit: int = 200000) -> TransactionReceipt:
        """Remove a judge's account. Chief-only."""
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(
            self._contract.functions.removeJudge(address),
            gas_limit
        )

    def is_judge(self, address: str) -> bool:
        """Check if an address is a whitelisted judge."""
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._contract.functions.isJudge(address).call()

    def suspend_judge(self, address: str, gas_limit: int = 150000) -> TransactionReceipt:
        """Temporarily suspend a judge (identical effect to remove_judge, named for the actual workflow)."""
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(self._contract.functions.suspendJudge(address), gas_limit)

    def reinstate_judge(self, address: str, gas_limit: int = 150000) -> TransactionReceipt:
        """Reinstate a previously suspended judge."""
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(self._contract.functions.reinstateJudge(address), gas_limit)

    # ---- Suspend / Reinstate investigators (cleaner than remove + re-whitelist) ----

    def suspend_investigator(self, address: str, gas_limit: int = 150000) -> TransactionReceipt:
        """Chief-level suspend. Preserves name/role/badge/department for later reinstatement."""
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(self._contract.functions.suspendInvestigator(address), gas_limit)

    def reinstate_investigator(self, address: str, gas_limit: int = 150000) -> TransactionReceipt:
        """Chief-level reinstate - no need to re-supply name/role/badge, it was never erased."""
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(self._contract.functions.reinstateInvestigator(address), gas_limit)

    def suspend_investigator_by_admin(self, address: str, gas_limit: int = 150000) -> TransactionReceipt:
        """Department-Admin-scoped suspend - only works within the caller's own department."""
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(self._contract.functions.suspendInvestigatorByAdmin(address), gas_limit)

    def reinstate_investigator_by_admin(self, address: str, gas_limit: int = 150000) -> TransactionReceipt:
        """Department-Admin-scoped reinstate - only works within the caller's own department."""
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(self._contract.functions.reinstateInvestigatorByAdmin(address), gas_limit)

    # ---- Chief Justice & Guardian quorum (forced chief rotation, no chief cooperation needed) ----

    def get_chief_justice(self) -> str:
        """Get the current Chief Justice address (zero address if none appointed)."""
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        return self._contract.functions.chiefJustice().call()

    def appoint_chief_justice(self, judge_address: str, gas_limit: int = 150000) -> TransactionReceipt:
        """
        Appoint (or replace) the Chief Justice. Chief-only. The address
        must already be a whitelisted judge - this elevates one judge to
        Guardian eligibility, it does not create a new judge.
        """
        w3 = self._get_web3()
        judge_address = w3.to_checksum_address(judge_address)
        return self._build_and_send(self._contract.functions.appointChiefJustice(judge_address), gas_limit)

    def is_guardian(self, address: str) -> bool:
        """Check if an address is a Guardian (eligible to force a chief rotation)."""
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._contract.functions.isGuardian(address).call()

    def add_guardian(self, address: str, gas_limit: int = 150000) -> TransactionReceipt:
        """
        Add a Guardian. Chief-only. Restricted ON-CHAIN to Department
        Admins or the Chief Justice - NOT arbitrary addresses, NOT
        ordinary judges, and NEVER the Chief themselves.
        """
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(self._contract.functions.addGuardian(address), gas_limit)

    def remove_guardian(self, address: str, gas_limit: int = 150000) -> TransactionReceipt:
        """Remove a Guardian. Chief-only."""
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(self._contract.functions.removeGuardian(address), gas_limit)

    def propose_chief_rotation(self, new_chief_address: str, gas_limit: int = 250000) -> TransactionReceipt:
        """
        Propose a FORCED chief rotation. Must be signed by a Guardian.
        This is the mechanism for a Chief who is compromised, corrupt, or
        under investigation and refusing to cooperate - it requires ZERO
        involvement from the current Chief. The proposer's own approval
        is counted automatically.
        """
        w3 = self._get_web3()
        new_chief_address = w3.to_checksum_address(new_chief_address)
        return self._build_and_send(self._contract.functions.proposeChiefRotation(new_chief_address), gas_limit)

    def approve_chief_rotation(self, gas_limit: int = 250000) -> TransactionReceipt:
        """
        Approve the CURRENT pending chief rotation proposal. Must be
        signed by a Guardian who hasn't already approved it. Automatically
        executes the rotation the moment the approval threshold is met -
        no separate execute step.
        """
        return self._build_and_send(self._contract.functions.approveChiefRotation(), gas_limit)

    def cancel_chief_rotation_proposal(self, gas_limit: int = 150000) -> TransactionReceipt:
        """Cancel the current pending proposal before it reaches quorum. Any single Guardian may cancel."""
        return self._build_and_send(self._contract.functions.cancelChiefRotationProposal(), gas_limit)

    def get_chief_proposal_status(self, block_identifier: Optional[int] = None) -> Dict[str, Any]:
        """
        Get the current guardian chief-rotation proposal state, if any.

        block_identifier: if given, pin the read to this specific block
        number instead of trusting the ambiguous "latest" tag. Needed
        right after approve_chief_rotation() - querying "latest"
        immediately after wait_for_transaction_receipt() returns can, in
        rare cases (observed live on a Clique PoA node producing blocks
        on its own 5s timer), read a state snapshot that doesn't yet
        reflect the just-mined block, showing a stale "still pending"
        proposal even though the rotation already executed on-chain.
        Pinning to the transaction's own receipt.block_number eliminates
        that ambiguity entirely.
        """
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        call_kwargs = {'block_identifier': block_identifier} if block_identifier is not None else {}
        result = self._contract.functions.getChiefProposalStatus().call(**call_kwargs)
        proposed_chief, approvals, threshold = result
        return {
            'proposed_chief': proposed_chief if proposed_chief != '0x0000000000000000000000000000000000000000' else None,
            'approvals': approvals,
            'threshold': threshold,
            'is_active': proposed_chief != '0x0000000000000000000000000000000000000000'
        }

    # ---- Fraud / integrity dispute flagging ----

    def flag_evidence(self, evidence_id: int, reason: str, gas_limit: int = 200000) -> TransactionReceipt:
        """
        Flag a piece of evidence with a dispute reason. Does NOT alter
        the hash, CID, custody, or legal status - purely an additive,
        permanent dispute record. Callable by any whitelisted
        investigator, any judge, or the Chief.
        """
        return self._build_and_send(
            self._contract.functions.flagEvidence(evidence_id, reason),
            gas_limit
        )

    def get_flags(self, evidence_id: int) -> List[Dict[str, Any]]:
        """Get all flags raised against a piece of evidence."""
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        flags = self._contract.functions.getFlags(evidence_id).call()
        return [
            {'flagged_by': f[0], 'reason': f[1], 'timestamp': f[2]}
            for f in flags
        ]

    def check_authorization(self, address: str) -> bool:
        """Check if an address is whitelisted."""
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._contract.functions.checkAuthorization(address).call()

    def get_evidence_count(self) -> int:
        """Get total number of evidence entries."""
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        return self._contract.functions.evidenceCount().call()

    def get_custody_history(self, evidence_id: int) -> List[Dict[str, Any]]:
        """Get COMPLETED custody transfer history for evidence."""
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
        """Verify if a file hash matches stored evidence."""
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        return self._contract.functions.verifyEvidenceHash(evidence_id, file_hash).call()

    def get_case_evidence(self, case_id: str) -> List[int]:
        """Get all evidence IDs for a case."""
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        return self._contract.functions.getCaseEvidence(case_id).call()

    def get_chief(self) -> str:
        """Get the chief investigator address."""
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        return self._contract.functions.chief().call()

    def transfer_chief(self, new_chief_address: str, gas_limit: int = 300000) -> TransactionReceipt:
        """Transfer the Chief role to a new address (key rotation)."""
        w3 = self._get_web3()
        new_chief_address = w3.to_checksum_address(new_chief_address)
        return self._build_and_send(
            self._contract.functions.transferChief(new_chief_address),
            gas_limit
        )

    # Legal status names in enum order - must match the Solidity enum
    # LegalStatus { Active, SubmittedToCourt, LegallySuppressed, CaseClosed }
    LEGAL_STATUS_NAMES = ['Active', 'SubmittedToCourt', 'LegallySuppressed', 'CaseClosed']

    def update_legal_status(self, evidence_id: int, new_status: str, gas_limit: int = 300000) -> TransactionReceipt:
        """Update the legal disposition of a piece of evidence."""
        if new_status not in self.LEGAL_STATUS_NAMES:
            raise ValueError(
                f"Invalid status '{new_status}'. Must be one of: {', '.join(self.LEGAL_STATUS_NAMES)}"
            )
        status_index = self.LEGAL_STATUS_NAMES.index(new_status)
        return self._build_and_send(
            self._contract.functions.updateLegalStatus(evidence_id, status_index),
            gas_limit
        )

    def get_legal_status(self, evidence_id: int) -> str:
        """Get the current legal disposition of a piece of evidence."""
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        status_index = self._contract.functions.getLegalStatus(evidence_id).call()
        return self.LEGAL_STATUS_NAMES[status_index]


def connect_to_blockchain(provider_url: str = 'http://localhost:8545') -> BlockchainConnector:
    """Create and return a blockchain connector."""
    connector = BlockchainConnector(provider_url)
    return connector


if __name__ == "__main__":
    import sys
    print("Testing Blockchain Connector...")
    connector = BlockchainConnector()
    conn = connector.connect()
    if conn['connected']:
        print(f"✓ Connected to blockchain")
        print(f"  Block Number: {conn['block_number']}")
        print(f"  Chain ID: {conn['chain_id']}")
        print(f"  Gas Price: {conn['gas_price']}")
    else:
        print(f"✗ Connection failed: {conn.get('error')}")
        sys.exit(1)