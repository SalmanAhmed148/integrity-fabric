"""
connector.py - Blockchain Connector Module for Integrity Fabric

This module provides integration with Ethereum blockchain using web3.py.
It handles connection, contract interaction, and transaction management.

Author: Integrity Fabric Team
Version: 1.2.1 (Geth v1.13 / Web3 v6/v7 compatible)
"""

import json
import os
import re
import time
from typing import Optional, Dict, Any, List, Tuple
from pathlib import Path
from dataclasses import dataclass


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
    Inject POA middleware safely across web3.py versions (v5, v6, v7).
    """
    middleware_obj = None
    try:
        from web3.middleware import ExtraDataToPOAMiddleware
        middleware_obj = ExtraDataToPOAMiddleware
    except ImportError:
        try:
            from web3.middleware import geth_poa_middleware
            middleware_obj = geth_poa_middleware
        except ImportError:
            pass

    if middleware_obj is not None:
        try:
            w3.middleware_onion.inject(middleware_obj, layer=0)
        except Exception:
            # Already injected or compatible layer structure
            pass


DEFAULT_KEYSTORE_DIR = './geth-data/police/keystore'
DEFAULT_PASSPHRASE_FILE = './keystores/passphrase.txt'

NODE_ROLE_KEYSTORE_MAP = {
    'police':   ('./geth-data/police/keystore',   'POLICE_ADDRESS'),
    'forensic': ('./geth-data/forensic/keystore', 'FORENSIC_ADDRESS'),
    'court':    ('./geth-data/court/keystore',    'COURT_ADDRESS'),
}


def is_valid_private_key(key: Optional[str]) -> bool:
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
    Handles blockchain connectivity and smart contract interactions.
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
                        f"Cannot connect to blockchain at {self.provider_url}."
                    )
            except ImportError:
                raise ImportError(
                    "web3.py not installed. Install with: pip install web3"
                )
        return self._w3

    def _retry_rpc(self, fn, retries=3, delay=1.0):
        """Helper to retry RPC queries during node sync/latency windows."""
        last_err = None
        for attempt in range(retries):
            try:
                return fn()
            except Exception as e:
                last_err = e
                if attempt < retries - 1:
                    time.sleep(delay)
        raise last_err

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
                repo_root / 'ForensicRegistry_abi.json',
                repo_root / 'contracts' / 'ForensicRegistry_abi.json',
                repo_root / 'app' / 'contracts' / 'ForensicRegistry_abi.json',
            ]

            default_abi = next((c for c in candidates if c.exists()), None)

            if default_abi:
                with open(default_abi, 'r') as f:
                    abi = json.load(f)
            else:
                raise FileNotFoundError(
                    "Contract ABI not found in expected locations."
                )

        self._contract_address = w3.to_checksum_address(contract_address)
        self._abi = abi
        self._contract = w3.eth.contract(
            address=self._contract_address,
            abi=self._abi
        )
        return True

    def set_account(self, private_key: str):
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
        from eth_account import Account

        keystore_file = _find_keystore_file(keystore_dir, address)
        passphrase_path = Path(passphrase_file)
        if not passphrase_path.exists():
            raise FileNotFoundError(f"Passphrase file not found: {passphrase_file}")
        passphrase = passphrase_path.read_text().strip()

        with open(keystore_file, 'r') as f:
            keystore_json = json.load(f)

        private_key_bytes = Account.decrypt(keystore_json, passphrase)
        hex_str = private_key_bytes.hex()
        private_key = hex_str if hex_str.startswith('0x') else '0x' + hex_str
        self.set_account(private_key)

    def set_account_auto(self, explicit_key: Optional[str] = None) -> str:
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
        raw = getattr(signed_tx, 'raw_transaction', None) or getattr(signed_tx, 'rawTransaction', None)
        tx_hash = w3.eth.send_raw_transaction(raw)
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

    def _get_error_selector_map(self) -> Dict[str, str]:
        """
        Build (and cache) a {4-byte selector: human-readable name} map from
        this contract's ABI custom error definitions. Needed because the
        contract was converted from require(cond, "string") reverts to
        custom errors (error E_WrongDept(); etc.) to fit under the EIP-170
        size limit - custom errors revert as just a 4-byte selector, with
        no string message, so decoding one back to something readable
        requires matching it against the ABI's error entries ourselves.
        """
        if getattr(self, '_error_selector_cache', None) is not None:
            return self._error_selector_cache

        from web3 import Web3
        selector_map = {}
        for entry in (self._abi or []):
            if entry.get('type') != 'error':
                continue
            name = entry.get('name', '')
            types = ','.join(i.get('type', '') for i in entry.get('inputs', []))
            signature = f"{name}({types})"
            selector = Web3.keccak(text=signature)[:4].hex()
            # Turn "E_WrongDept" into "Wrong dept" for readability
            readable = name[2:] if name.startswith('E_') else name
            readable = re.sub(r'(?<!^)(?=[A-Z])', ' ', readable).strip()
            selector_map[selector] = readable or name

        self._error_selector_cache = selector_map
        return selector_map

    def _extract_revert_reason(self, fn, tx: dict, block_number: int) -> str:
        w3 = self._get_web3()
        call_tx = {k: v for k, v in tx.items() if k in ('from', 'to', 'data', 'value', 'gas')}
        try:
            w3.eth.call(call_tx, block_identifier=max(block_number - 1, 0))
            return "Reverted (no revert reason returned by the contract)"
        except Exception as e:
            msg = str(e)
            if 'execution reverted:' in msg:
                reason = msg.split('execution reverted:', 1)[1]
                reason = reason.split("', '0x", 1)[0]
                reason = reason.split('", "0x', 1)[0]
                return reason.strip().strip("'\"()")

            selector_match = re.search(r'0x([0-9a-fA-F]{8})\b', msg)
            if selector_match:
                selector = '0x' + selector_match.group(1).lower()
                readable = self._get_error_selector_map().get(selector)
                if readable:
                    return readable

            return msg

    # ============ Smart Contract Functions ============

    def add_evidence(
        self,
        case_id: str,
        file_hash: str,
        ipfs_cid: str,
        gas_limit: int = 500000
    ) -> TransactionReceipt:
        return self._build_and_send(
            self._contract.functions.addEvidence(case_id, file_hash, ipfs_cid),
            gas_limit
        )

    def get_evidence(self, evidence_id: int) -> Dict[str, Any]:
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")

        result = self._retry_rpc(lambda: self._contract.functions.getEvidence(evidence_id).call())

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

    def initiate_custody_transfer(
        self,
        evidence_id: int,
        to_address: str,
        reason: str,
        gas_limit: int = 300000
    ) -> TransactionReceipt:
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        w3 = self._get_web3()
        to_address = w3.to_checksum_address(to_address)
        return self._build_and_send(
            self._contract.functions.initiateCustodyTransfer(evidence_id, to_address, reason),
            gas_limit
        )

    def accept_custody_transfer(self, evidence_id: int, gas_limit: int = 300000) -> TransactionReceipt:
        return self._build_and_send(
            self._contract.functions.acceptCustodyTransfer(evidence_id),
            gas_limit
        )

    def reject_custody_transfer(self, evidence_id: int, gas_limit: int = 200000) -> TransactionReceipt:
        return self._build_and_send(
            self._contract.functions.rejectCustodyTransfer(evidence_id),
            gas_limit
        )

    def cancel_custody_transfer(self, evidence_id: int, gas_limit: int = 200000) -> TransactionReceipt:
        return self._build_and_send(
            self._contract.functions.cancelCustodyTransfer(evidence_id),
            gas_limit
        )

    def get_pending_transfer(self, evidence_id: int) -> Optional[Dict[str, Any]]:
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")

        result = self._retry_rpc(lambda: self._contract.functions.getPendingTransfer(evidence_id).call())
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
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(
            self._contract.functions.whitelistInvestigator(address, name, role, badge_id),
            gas_limit
        )

    DEPARTMENT_NAMES = ['None', 'Police', 'ForensicLab']

    def get_investigator(self, address: str) -> Dict[str, Any]:
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        result = self._retry_rpc(lambda: self._contract.functions.getInvestigator(address).call())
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
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        dept_index = self._retry_rpc(lambda: self._contract.functions.departmentAdminOf(address).call())
        return self.DEPARTMENT_NAMES[dept_index]

    def appoint_department_admin(self, admin_address: str, department: str, gas_limit: int = 200000) -> TransactionReceipt:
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
        w3 = self._get_web3()
        admin_address = w3.to_checksum_address(admin_address)
        return self._build_and_send(
            self._contract.functions.revokeDepartmentAdmin(admin_address),
            gas_limit
        )

    def whitelist_investigator_with_department(
        self, address: str, name: str, role: str, badge_id: str, department: str, gas_limit: int = 300000
    ) -> TransactionReceipt:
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
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(
            self._contract.functions.whitelistInvestigatorByAdmin(address, name, role, badge_id),
            gas_limit
        )

    def remove_investigator_by_admin(self, address: str, gas_limit: int = 200000) -> TransactionReceipt:
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(
            self._contract.functions.removeInvestigatorByAdmin(address),
            gas_limit
        )

    def whitelist_judge(self, address: str, name: str, gas_limit: int = 200000) -> TransactionReceipt:
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(
            self._contract.functions.whitelistJudge(address, name),
            gas_limit
        )

    def remove_judge(self, address: str, gas_limit: int = 200000) -> TransactionReceipt:
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(
            self._contract.functions.removeJudge(address),
            gas_limit
        )

    def is_judge(self, address: str) -> bool:
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._retry_rpc(lambda: self._contract.functions.isJudge(address).call())

    def suspend_judge(self, address: str, gas_limit: int = 150000) -> TransactionReceipt:
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(self._contract.functions.suspendJudge(address), gas_limit)

    def reinstate_judge(self, address: str, gas_limit: int = 150000) -> TransactionReceipt:
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(self._contract.functions.reinstateJudge(address), gas_limit)

    def suspend_investigator(self, address: str, gas_limit: int = 150000) -> TransactionReceipt:
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(self._contract.functions.suspendInvestigator(address), gas_limit)

    def reinstate_investigator(self, address: str, gas_limit: int = 150000) -> TransactionReceipt:
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(self._contract.functions.reinstateInvestigator(address), gas_limit)

    def suspend_investigator_by_admin(self, address: str, gas_limit: int = 150000) -> TransactionReceipt:
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(self._contract.functions.suspendInvestigatorByAdmin(address), gas_limit)

    def reinstate_investigator_by_admin(self, address: str, gas_limit: int = 150000) -> TransactionReceipt:
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(self._contract.functions.reinstateInvestigatorByAdmin(address), gas_limit)

    def get_chief_justice(self) -> str:
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        return self._retry_rpc(lambda: self._contract.functions.chiefJustice().call())

    def appoint_chief_justice(self, judge_address: str, gas_limit: int = 150000) -> TransactionReceipt:
        w3 = self._get_web3()
        judge_address = w3.to_checksum_address(judge_address)
        return self._build_and_send(self._contract.functions.appointChiefJustice(judge_address), gas_limit)

    def is_guardian(self, address: str) -> bool:
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._retry_rpc(lambda: self._contract.functions.isGuardian(address).call())

    def add_guardian(self, address: str, gas_limit: int = 150000) -> TransactionReceipt:
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(self._contract.functions.addGuardian(address), gas_limit)

    def remove_guardian(self, address: str, gas_limit: int = 150000) -> TransactionReceipt:
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._build_and_send(self._contract.functions.removeGuardian(address), gas_limit)

    def propose_chief_rotation(self, new_chief_address: str, gas_limit: int = 250000) -> TransactionReceipt:
        w3 = self._get_web3()
        new_chief_address = w3.to_checksum_address(new_chief_address)
        return self._build_and_send(self._contract.functions.proposeChiefRotation(new_chief_address), gas_limit)

    def approve_chief_rotation(self, gas_limit: int = 250000) -> TransactionReceipt:
        return self._build_and_send(self._contract.functions.approveChiefRotation(), gas_limit)

    def cancel_chief_rotation_proposal(self, gas_limit: int = 150000) -> TransactionReceipt:
        return self._build_and_send(self._contract.functions.cancelChiefRotationProposal(), gas_limit)

    def get_chief_proposal_status(self, block_identifier: Optional[int] = None) -> Dict[str, Any]:
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        call_kwargs = {'block_identifier': block_identifier} if block_identifier is not None else {}
        result = self._retry_rpc(lambda: self._contract.functions.getChiefProposalStatus().call(**call_kwargs))
        proposed_chief, approvals, threshold = result
        return {
            'proposed_chief': proposed_chief if proposed_chief != '0x0000000000000000000000000000000000000000' else None,
            'approvals': approvals,
            'threshold': threshold,
            'is_active': proposed_chief != '0x0000000000000000000000000000000000000000'
        }

    def flag_evidence(self, evidence_id: int, reason: str, gas_limit: int = 500000) -> TransactionReceipt:
        try:
            est = self._contract.functions.flagEvidence(evidence_id, reason).estimate_gas({'from': self._account.address})
            gas_limit = max(int(est * 1.35), gas_limit)
        except Exception:
            pass
        return self._build_and_send(
            self._contract.functions.flagEvidence(evidence_id, reason),
            gas_limit
        )

    def get_flags(self, evidence_id: int) -> List[Dict[str, Any]]:
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        flags = self._retry_rpc(lambda: self._contract.functions.getFlags(evidence_id).call())
        return [
            {'flagged_by': f[0], 'reason': f[1], 'timestamp': f[2]}
            for f in flags
        ]

    # ---- Forensic Lab analysis reports ----
    # Purely additive - never touches custody, hash, CID, or legal status.
    # Callable only by whitelisted investigators whose department is
    # ForensicLab (enforced on-chain in submitAnalysisReport's require).

    def submit_analysis_report(
        self, evidence_id: int, report_cid: str, findings: str, gas_limit: int = 300000
    ) -> TransactionReceipt:
        """
        Link a forensic analysis report (IPFS CID + short findings
        summary) to a piece of evidence. Does NOT require or grant
        custody - a lab can report on evidence it has never held.
        """
        try:
            est = self._contract.functions.submitAnalysisReport(
                evidence_id, report_cid, findings
            ).estimate_gas({'from': self._account.address})
            gas_limit = max(int(est * 1.35), gas_limit)
        except Exception:
            pass
        return self._build_and_send(
            self._contract.functions.submitAnalysisReport(evidence_id, report_cid, findings),
            gas_limit
        )

    def get_analysis_reports(self, evidence_id: int) -> List[Dict[str, Any]]:
        """Get all forensic analysis reports submitted against a piece of evidence."""
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        reports = self._retry_rpc(lambda: self._contract.functions.getAnalysisReports(evidence_id).call())
        return [
            {'analyst': r[0], 'report_cid': r[1], 'findings': r[2], 'timestamp': r[3]}
            for r in reports
        ]

    def check_authorization(self, address: str) -> bool:
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        w3 = self._get_web3()
        address = w3.to_checksum_address(address)
        return self._retry_rpc(lambda: self._contract.functions.checkAuthorization(address).call())

    def get_evidence_count(self) -> int:
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        return self._retry_rpc(lambda: self._contract.functions.evidenceCount().call())

    def get_custody_history(self, evidence_id: int) -> List[Dict[str, Any]]:
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        history = self._retry_rpc(lambda: self._contract.functions.getCustodyHistory(evidence_id).call())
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
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        return self._retry_rpc(lambda: self._contract.functions.verifyEvidenceHash(evidence_id, file_hash).call())

    def get_case_evidence(self, case_id: str) -> List[int]:
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        return self._retry_rpc(lambda: self._contract.functions.getCaseEvidence(case_id).call())

    def get_chief(self) -> str:
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        return self._retry_rpc(lambda: self._contract.functions.chief().call())

    def transfer_chief(self, new_chief_address: str, gas_limit: int = 300000) -> TransactionReceipt:
        w3 = self._get_web3()
        new_chief_address = w3.to_checksum_address(new_chief_address)
        return self._build_and_send(
            self._contract.functions.transferChief(new_chief_address),
            gas_limit
        )

    LEGAL_STATUS_NAMES = ['Active', 'SubmittedToCourt', 'LegallySuppressed', 'CaseClosed']

    def update_legal_status(self, evidence_id: int, new_status: str, gas_limit: int = 300000) -> TransactionReceipt:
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
        if self._contract is None:
            raise ValueError("Contract not loaded. Call load_contract() first.")
        status_index = self._retry_rpc(lambda: self._contract.functions.getLegalStatus(evidence_id).call())
        return self.LEGAL_STATUS_NAMES[status_index]


def connect_to_blockchain(provider_url: str = 'http://localhost:8545') -> BlockchainConnector:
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
