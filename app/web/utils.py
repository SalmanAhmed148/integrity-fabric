"""
utils.py - Shared helpers for the Integrity Fabric web portal.

Multi-node wiring: the portal is written to reach ANY of the 3 nodes,
not hardcoded to police-node only, matching the distributed design (this
also means the portal still works if you later split nodes across two
laptops for the live demo - only the URLs in .env change, not this code).
For now (single laptop, testing phase) all 3 URLs point back to
127.0.0.1 on different ports, per docker-compose.yml's port mappings.

Per-user signing: every route that submits a transaction builds its own
BlockchainConnector and signs with the LOGGED-IN user's own keystore
directly (connector.set_account_from_keystore), rather than mutating
global LOCAL_KEYSTORE_DIR env vars per-request - the latter would be
unsafe if the dev server ever handled two people's requests concurrently.
"""

import os
from pathlib import Path
from typing import Optional

from app.backend.connector import BlockchainConnector
from app.backend.orchestrator import EvidenceOrchestrator
from app.backend.storage import IPFSStorage

CONTRACT_ADDRESS = os.getenv('CONTRACT_ADDRESS', '')

# (label, blockchain RPC URL, IPFS API host, IPFS API port) for each of
# the 3 nodes, as reachable from the machine the portal itself runs on.
# Defaults assume the portal runs on the SAME laptop as all 3 docker
# containers (host-mapped ports from docker-compose.yml). Override any of
# these with env vars if the portal ends up running inside a container or
# on a different laptop than the nodes.
NODES = [
    ('police',   os.getenv('POLICE_PORTAL_RPC', 'http://127.0.0.1:8545'), os.getenv('POLICE_PORTAL_IPFS_HOST', '127.0.0.1'), int(os.getenv('POLICE_PORTAL_IPFS_PORT', 5001))),
    ('forensic', os.getenv('FORENSIC_PORTAL_RPC', 'http://127.0.0.1:8546'), os.getenv('FORENSIC_PORTAL_IPFS_HOST', '127.0.0.1'), int(os.getenv('FORENSIC_PORTAL_IPFS_PORT', 5002))),
    ('court',    os.getenv('COURT_PORTAL_RPC', 'http://127.0.0.1:8547'), os.getenv('COURT_PORTAL_IPFS_HOST', '127.0.0.1'), int(os.getenv('COURT_PORTAL_IPFS_PORT', 5003))),
]


def get_working_node() -> tuple:
    """
    Try each node in order and return the first one that responds. Since
    all 3 nodes share the same replicated chain state and IPFS swarm,
    it doesn't matter WHICH one serves a given request - this just adds
    resilience if one node/container happens to be down.

    Returns (label, blockchain_url, ipfs_host, ipfs_port). Raises
    ConnectionError if none of the 3 nodes are reachable.
    """
    last_error = None
    for label, rpc_url, ipfs_host, ipfs_port in NODES:
        try:
            connector = BlockchainConnector(provider_url=rpc_url)
            status = connector.connect()
            if status.get('connected'):
                return label, rpc_url, ipfs_host, ipfs_port
        except Exception as e:
            last_error = e
            continue
    raise ConnectionError(
        f"Could not reach any of the 3 nodes (tried police/forensic/court RPC URLs). "
        f"Is the network running (docker-compose ps)? Last error: {last_error}"
    )


def get_connector_for_user(user, node_label: Optional[str] = None) -> BlockchainConnector:
    """
    Build a BlockchainConnector signed as `user`'s own on-chain identity,
    connected to a live node. Does NOT touch global environment
    variables, so this is safe even if two people's requests happen to
    overlap.
    """
    if node_label:
        node = next((n for n in NODES if n[0] == node_label), None)
        if node is None:
            raise ValueError(f"Unknown node label: {node_label}")
        _, rpc_url, _, _ = node
    else:
        _, rpc_url, _, _ = get_working_node()

    connector = BlockchainConnector(provider_url=rpc_url)
    connector.connect()
    connector.load_contract(CONTRACT_ADDRESS)
    connector.set_account_from_keystore(
        keystore_dir=user.keystore_dir,
        passphrase_file=resolve_passphrase_file(user),
        address=user.eth_address,
    )
    return connector


def get_orchestrator_for_user(user) -> EvidenceOrchestrator:
    """
    Build an EvidenceOrchestrator (hash + encrypt + IPFS + chain) signed
    as `user`'s own identity, wired to a live node.
    """
    label, rpc_url, ipfs_host, ipfs_port = get_working_node()

    orchestrator = EvidenceOrchestrator(
        contract_address=CONTRACT_ADDRESS,
        blockchain_url=rpc_url,
        ipfs_host=ipfs_host,
        ipfs_port=ipfs_port,
    )
    orchestrator.connector.load_contract(CONTRACT_ADDRESS)
    orchestrator.connector.set_account_from_keystore(
        keystore_dir=user.keystore_dir,
        passphrase_file=resolve_passphrase_file(user),
        address=user.eth_address,
    )
    return orchestrator


def get_capabilities(connector, address: str) -> dict:
    """
    Determine what this address can actually do, straight from chain
    state - never from a trusted portal role_label. This is what gates
    which admin-panel sections render; the contract's own modifiers are
    still the real enforcement, this just avoids showing buttons that
    would only fail on submit.
    """
    caps = {
        'is_chief': False,
        'admin_department': None,   # 'Police' / 'ForensicLab' / None
        'is_judge': False,
        'is_chief_justice': False,
        'is_guardian': False,
    }
    try:
        caps['is_chief'] = connector.get_chief().lower() == address.lower()
    except Exception:
        pass
    try:
        dept = connector.get_department_admin_of(address)
        caps['admin_department'] = dept if dept != 'None' else None
    except Exception:
        pass
    try:
        caps['is_judge'] = connector.is_judge(address)
    except Exception:
        pass
    try:
        caps['is_chief_justice'] = connector.get_chief_justice().lower() == address.lower()
    except Exception:
        pass
    try:
        caps['is_guardian'] = connector.is_guardian(address)
    except Exception:
        pass
    return caps


def generate_temp_password() -> str:
    """
    One-time-display temporary password: 6 digits, easy for an admin to
    read aloud or type on someone's behalf. Deliberately short - this is
    safe ONLY because it's paired with must_change_password=True, which
    forces a real password to be set before the account can do anything
    else. Never used for anything other than a first-login bootstrap.
    """
    import secrets
    return f"{secrets.randbelow(1_000_000):06d}"


def generate_new_identity(username: str) -> dict:
    """
    Generate a brand-new Ethereum keypair and write it out as a standard
    V3 encrypted keystore file - the SAME format `geth account new`
    produces, just created in pure Python via eth_account instead of
    shelling out to geth/Docker. This is what lets the Chief/an admin
    provision someone entirely from the browser, with no terminal step.

    The encryption passphrase is a random 32-character string, generated
    fresh per person and stored ONLY in that person's own keystore
    directory (personal-keystores/<username>/passphrase.txt) - never
    shared with the common keystores/passphrase.txt used by the 3
    infrastructure nodes. This matches the existing per-person override
    support already in PortalUser.passphrase_file.

    Returns: {'address': ..., 'keystore_dir': ..., 'passphrase_file': ...}
    """
    import json
    import secrets
    import string
    from datetime import datetime, timezone
    from eth_account import Account

    account = Account.create()
    passphrase = ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(32))

    keystore_json = Account.encrypt(account.key, passphrase)

    keystore_dir = Path('personal-keystores') / username / 'keystore'
    keystore_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H-%M-%S.%f')[:-3] + 'Z'
    address_no_prefix = account.address[2:].lower()
    keystore_file = keystore_dir / f"UTC--{timestamp}--{address_no_prefix}"
    keystore_file.write_text(json.dumps(keystore_json))

    passphrase_file = Path('personal-keystores') / username / 'passphrase.txt'
    passphrase_file.write_text(passphrase)

    return {
        'address': account.address,
        'keystore_dir': str(keystore_dir),
        'passphrase_file': str(passphrase_file),
    }


def get_investigator_department(connector, address: str) -> str:
    """Returns 'Police' / 'ForensicLab' / 'None' for an on-chain investigator address."""
    try:
        return connector.get_investigator(address)['department']
    except Exception:
        return 'None'


def can_approve_reset_for(approver_caps: dict, target_department: str, target_is_judge: bool) -> bool:
    """
    Mirrors the on-chain scoping rules exactly:
    - Chief can approve anyone.
    - A Department Admin can only approve people IN their own department.
    - Judges have no department - only Chief manages their resets.
    """
    if approver_caps['is_chief']:
        return True
    if target_is_judge:
        return False
    return bool(approver_caps['admin_department']) and approver_caps['admin_department'] == target_department


def resolve_passphrase_file(user) -> str:
    """
    Figures out which passphrase file actually unlocks a person's
    keystore, trying the most likely locations in order rather than
    blindly falling back to the shared node passphrase. This exists
    because wrong-passphrase-file mismatches (surfacing as "MAC
    mismatch") have been the single most repeated bug this session -
    personal keystores almost always use their OWN distinct passphrase,
    not the shared one used by the 3 infrastructure nodes.

    Order tried:
    1. user.passphrase_file, if explicitly set (always wins - this is
       an intentional override, never second-guessed).
    2. <keystore_dir>/passphrase.txt
    3. <keystore_dir's parent>/passphrase.txt  (matches the
       personal-keystores/<name>/passphrase.txt convention used
       elsewhere in this project, where keystore_dir points at the
       nested .../keystore subfolder)
    4. Shared default (./keystores/passphrase.txt) as a last resort.
    """
    if user.passphrase_file:
        return user.passphrase_file

    keystore_dir = Path(user.keystore_dir)
    candidates = [
        keystore_dir / 'passphrase.txt',
        keystore_dir.parent / 'passphrase.txt',
    ]
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)

    return './keystores/passphrase.txt'


# Cosmetic-only node preference by department/role - since all 3 nodes
# share identical synced chain state (confirmed this session), which
# endpoint serves a given request has NO functional effect on
# correctness. This exists purely so the "Network Status" card reflects
# a person's own department for a more realistic demo, with automatic
# fallback to any reachable node if their preferred one is down.
DEPARTMENT_NODE_PREFERENCE = {
    'police': 'police',
    'forensiclab': 'forensic',
    'forensic lab': 'forensic',
    'court': 'court',
    'judge': 'court',
    'chief justice': 'court',
}


def get_preferred_node(department_or_role: Optional[str] = None) -> tuple:
    """
    Returns (label, rpc_url, ipfs_host, ipfs_port) for the node matching
    the given department/role, falling back to get_working_node() (any
    reachable node) if there's no match or the preferred node is down.
    """
    preferred_label = None
    if department_or_role:
        preferred_label = DEPARTMENT_NODE_PREFERENCE.get(department_or_role.strip().lower())

    if preferred_label:
        node = next((n for n in NODES if n[0] == preferred_label), None)
        if node:
            label, rpc_url, ipfs_host, ipfs_port = node
            try:
                connector = BlockchainConnector(provider_url=rpc_url)
                if connector.connect().get('connected'):
                    return node
            except Exception:
                pass  # fall through to generic fallback below

    return get_working_node()


def get_readonly_connector(node_label: Optional[str] = None) -> BlockchainConnector:
    """Read-only connector (no signing) for public/verification pages and list views.
    Optionally pinned to a specific node label, so a page that already
    decided which node to display (e.g. via get_preferred_node) reads
    from that SAME node rather than a possibly-different one."""
    if node_label:
        node = next((n for n in NODES if n[0] == node_label), None)
        if node is None:
            raise ValueError(f"Unknown node label: {node_label}")
        _, rpc_url, _, _ = node
    else:
        _, rpc_url, _, _ = get_working_node()
    connector = BlockchainConnector(provider_url=rpc_url)
    connector.connect()
    connector.load_contract(CONTRACT_ADDRESS)
    return connector

