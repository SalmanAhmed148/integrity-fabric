#!/usr/bin/env python3
"""
deploy.py - Smart Contract Deployment Script for Integrity Fabric
(Semester 8 - Geth PoA network version)

Compiles and deploys the ForensicRegistry smart contract to the
Geth Clique PoA network set up by setup_network.sh.

KEY CHANGE FROM THE OLD (Ganache) VERSION:
`geth account new` only produces an encrypted keystore file + address,
never a raw private key. So instead of requiring CHIEF_PRIVATE_KEY to
already be set in .env, this script decrypts the Chief's keystore file
in memory (using the same passphrase.txt that geth itself uses to
unlock the account) to get a signing key for THIS deployment
transaction only. Nothing is written to disk in decrypted form.

Usage:
    python deploy.py
    python deploy.py --url http://localhost:8545
    python deploy.py --keystore-dir ./geth-data/police/keystore --passphrase-file ./keystores/passphrase.txt

Author: Integrity Fabric Team
Version: 2.1.0 (Semester 8 - fixed optimizer runs to actually fit under EIP-170)
"""

import os
import re
import sys
import json
import argparse
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv

load_dotenv()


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


def check_dependencies():
    try:
        from web3 import Web3  # noqa: F401
        print_success("web3.py installed")
    except ImportError:
        print_error("web3.py not installed. Run: pip install web3")
        return False

    try:
        import solcx  # noqa: F401
        print_success("py-solc-x installed")
    except ImportError:
        print_error("py-solc-x not installed. Run: pip install py-solc-x")
        return False

    try:
        from eth_account import Account  # noqa: F401
        print_success("eth-account installed")
    except ImportError:
        print_error("eth-account not installed. Run: pip install eth-account")
        return False

    return True


def install_solc_version(version: str = '0.8.19'):
    from solcx import install_solc, get_installed_solc_versions

    installed = get_installed_solc_versions()
    if version not in [str(v) for v in installed]:
        print(f"Installing Solidity {version}...")
        install_solc(version)
        print_success(f"Solidity {version} installed")
    else:
        print_success(f"Solidity {version} already installed")

    return version


def compile_contract(contract_path: str, solc_version: str):
    from solcx import compile_source, set_solc_version

    set_solc_version(solc_version)

    with open(contract_path, 'r') as f:
        source = f.read()

    print("Compiling contract...")
    # optimize_runs=1: this contract sits right up against Ethereum's
    # 24576-byte EIP-170 contract-size ceiling (enforced on this network -
    # confirmed via genesis config activating Spurious Dragon rules).
    # runs=200 (a common "gas-efficient for frequent calls" default)
    # actually produces LARGER bytecode than runs=1 for a contract this
    # size, and was confirmed to push this specific contract to 24665
    # bytes - 89 bytes over the limit, causing a hard "max code size
    # exceeded" deployment failure. runs=1 tells the optimizer to favor
    # the smallest possible bytecode over the cheapest possible per-call
    # gas cost, which is the correct tradeoff when you're this close to
    # the ceiling and running on a private, effectively-zero-gas-cost
    # network anyway. Confirmed clean (0 size warnings) at runs=1.
    compiled = compile_source(
        source,
        output_values=['abi', 'bin'],
        solc_version=solc_version,
        optimize=True,
        optimize_runs=1,
    )

    contract_id = None
    for key in compiled.keys():
        if 'ForensicRegistry' in key:
            contract_id = key
            break

    if not contract_id:
        contract_id = list(compiled.keys())[0]

    return compiled[contract_id]


def find_keystore_file(keystore_dir: str, chief_address: str = None) -> Path:
    """
    Find the keystore JSON file in a directory. If chief_address is given,
    prefer a file whose name contains that address (case-insensitive,
    with or without 0x prefix). Otherwise, just take the first UTC--* file.
    """
    keystore_path = Path(keystore_dir)
    if not keystore_path.exists():
        raise FileNotFoundError(f"Keystore directory not found: {keystore_dir}")

    candidates = sorted(keystore_path.glob("UTC--*"))
    if not candidates:
        raise FileNotFoundError(f"No keystore files (UTC--*) found in {keystore_dir}")

    if chief_address:
        addr_hex = chief_address.lower().replace('0x', '')
        for c in candidates:
            if addr_hex in c.name.lower():
                return c

    # Fall back to the first (or only) keystore file present
    return candidates[0]


def load_chief_key_from_keystore(keystore_dir: str, passphrase_file: str, chief_address: str = None) -> str:
    """
    Decrypt the Chief's keystore file using the passphrase file to obtain
    a raw private key for signing THIS transaction. The decrypted key is
    kept only in memory for the lifetime of this script.

    Returns:
        str: 0x-prefixed private key
    """
    from eth_account import Account

    keystore_file = find_keystore_file(keystore_dir, chief_address)
    print_info("Keystore file", str(keystore_file))

    passphrase_path = Path(passphrase_file)
    if not passphrase_path.exists():
        raise FileNotFoundError(f"Passphrase file not found: {passphrase_file}")
    passphrase = passphrase_path.read_text().strip()

    with open(keystore_file, 'r') as f:
        keystore_json = json.load(f)

    private_key_bytes = Account.decrypt(keystore_json, passphrase)
    # NOTE: newer hexbytes (1.0+) makes HexBytes.hex() return a string
    # that ALREADY includes the "0x" prefix, unlike stdlib bytes.hex().
    # Blindly doing '0x' + private_key_bytes.hex() produces a broken
    # "0x0x..." key. Normalize instead of assuming either way.
    hex_str = private_key_bytes.hex()
    private_key = hex_str if hex_str.startswith('0x') else '0x' + hex_str
    return private_key


def deploy_contract(w3: 'Web3', contract_interface: dict, chief_key: str) -> dict:
    """Deploy contract to blockchain."""

    if not chief_key.startswith('0x'):
        chief_key = '0x' + chief_key

    chief_account = w3.eth.account.from_key(chief_key)

    print_info("Chief Address", chief_account.address)

    Contract = w3.eth.contract(
        abi=contract_interface['abi'],
        bytecode=contract_interface['bin']
    )

    print("Estimating gas required for deployment...")
    estimated_gas = Contract.constructor().estimate_gas({'from': chief_account.address})
    gas_limit = int(estimated_gas * 1.2)  # 20% safety buffer

    block_gas_limit = w3.eth.get_block('latest')['gasLimit']
    print_info("Estimated gas", f"{estimated_gas:,}")
    print_info("Gas limit (buffered)", f"{gas_limit:,}")
    print_info("Block gas limit", f"{block_gas_limit:,}")

    if gas_limit > block_gas_limit:
        if estimated_gas >= block_gas_limit:
            raise RuntimeError(
                f"Contract needs ~{estimated_gas:,} gas but this network's block "
                f"gas limit is only {block_gas_limit:,}. The buffer alone doesn't "
                f"fit either. Increase --miner.gaslimit on the nodes (it ratchets "
                f"up gradually), or reset the chain with a higher genesis gasLimit."
            )
        gas_limit = block_gas_limit - 1
        print(f"  ⚠ Buffered estimate exceeded the block limit; capped to {gas_limit:,}")

    tx = Contract.constructor().build_transaction({
        'from': chief_account.address,
        'nonce': w3.eth.get_transaction_count(chief_account.address),
        'gas': gas_limit,
        'gasPrice': w3.eth.gas_price
    })

    print("Signing transaction...")
    signed_tx = w3.eth.account.sign_transaction(tx, chief_key)

    print("Sending deployment transaction...")
    raw = getattr(signed_tx, 'raw_transaction', None) or getattr(signed_tx, 'rawTransaction', None)
    tx_hash = w3.eth.send_raw_transaction(raw)

    print(f"Waiting for confirmation... (tx: {tx_hash.hex()[:30]}...)")
    print("  (Clique block period is 5s in your genesis - this may take a few seconds)")
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)

    if receipt['status'] != 1:
        raise RuntimeError(
            "Deployment transaction was mined but REVERTED (status=0). "
            "This usually means the deployed bytecode still exceeds the "
            "24576-byte EIP-170 limit even after optimization - check the "
            "compiler output above for a 'Contract code size' warning."
        )

    return {
        'contract_address': receipt['contractAddress'],
        'transaction_hash': receipt['transactionHash'].hex(),
        'block_number': receipt['blockNumber'],
        'gas_used': receipt['gasUsed'],
        'chief_address': chief_account.address
    }


def save_deployment_info(info: dict, output_dir: str = '.'):
    """Save ABI and deployment info at repo root, matching existing project layout."""
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    abi_file = output_path / 'ForensicRegistry_abi.json'
    with open(abi_file, 'w') as f:
        json.dump(info['abi'], f, indent=2)

    deployment_file = output_path / 'deployment.json'
    deployment_info = {
        'contract_address': info['contract_address'],
        'transaction_hash': info['transaction_hash'],
        'block_number': info['block_number'],
        'gas_used': info['gas_used'],
        'chief_address': info['chief_address'],
        'deployed_at': info.get('deployed_at', ''),
        'network': info.get('network', 'geth-poa')
    }
    with open(deployment_file, 'w') as f:
        json.dump(deployment_info, f, indent=2)

    return abi_file, deployment_file


def update_env_contract_address(contract_address: str, env_file: str = '.env'):
    """
    Update ONLY the CONTRACT_ADDRESS line in .env, in place.
    """
    env_path = Path(env_file)

    if not env_path.exists():
        print_error(f"{env_file} not found - run setup_network.sh first.")
        return None

    content = env_path.read_text()

    if re.search(r'^CONTRACT_ADDRESS=.*$', content, flags=re.MULTILINE):
        content = re.sub(
            r'^CONTRACT_ADDRESS=.*$',
            f'CONTRACT_ADDRESS={contract_address}',
            content,
            flags=re.MULTILINE
        )
    else:
        content = content.rstrip('\n') + f'\nCONTRACT_ADDRESS={contract_address}\n'

    env_path.write_text(content)
    return env_path


def resolve_contract_path(explicit_path: Optional[str]) -> str:
    """
    Resolve the ForensicRegistry.sol path. Tries, in order:
    1. An explicit --contract path if given
    2. contracts/ForensicRegistry.sol (the actual project layout)
    3. ForensicRegistry.sol at repo root (fallback, in case of a different checkout)
    """
    if explicit_path:
        if Path(explicit_path).exists():
            return explicit_path
        raise FileNotFoundError(f"Contract file not found at explicit path: {explicit_path}")

    candidates = [
        Path('contracts/ForensicRegistry.sol'),
        Path('ForensicRegistry.sol'),
    ]
    for c in candidates:
        if c.exists():
            return str(c)

    raise FileNotFoundError(
        "Could not find ForensicRegistry.sol in 'contracts/' or the repo root. "
        "Pass its location explicitly with --contract <path>."
    )


def inject_poa_middleware(w3: 'Web3'):
    """
    Inject POA middleware so web3.py can parse blocks from a Clique PoA
    chain.
    """
    try:
        from web3.middleware import ExtraDataToPOAMiddleware
        w3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)
    except ImportError:
        from web3.middleware import geth_poa_middleware
        w3.middleware_onion.inject(geth_poa_middleware, layer=0)


def main():
    parser = argparse.ArgumentParser(
        description='Deploy ForensicRegistry Smart Contract to the Geth PoA network'
    )
    parser.add_argument(
        '--url',
        default=os.getenv('BLOCKCHAIN_URL', 'http://localhost:8545'),
        help='Blockchain URL (default: http://localhost:8545, the police-node port mapped to the host)'
    )
    parser.add_argument(
        '--contract',
        default=None,
        help='Path to contract file (default: auto-detects contracts/ForensicRegistry.sol or ./ForensicRegistry.sol)'
    )
    parser.add_argument(
        '--solc',
        default='0.8.19',
        help='Solidity version (default: 0.8.19)'
    )
    parser.add_argument(
        '--keystore-dir',
        default='./geth-data/police/keystore',
        help='Directory containing the Chief keystore file (default: ./geth-data/police/keystore)'
    )
    parser.add_argument(
        '--passphrase-file',
        default='./keystores/passphrase.txt',
        help='Path to the keystore passphrase file (default: ./keystores/passphrase.txt)'
    )
    parser.add_argument(
        '--key',
        help='(Optional) raw private key override - skips keystore decryption if provided'
    )

    args = parser.parse_args()

    print_header("INTEGRITY FABRIC - SMART CONTRACT DEPLOYMENT (Geth PoA)")

    print("\nChecking dependencies...")
    if not check_dependencies():
        print_error("Missing dependencies. Please install requirements.")
        return 1

    chief_key = args.key
    if not chief_key:
        chief_address = os.getenv('CHIEF_ADDRESS')
        print(f"\nDecrypting Chief keystore from {args.keystore_dir} ...")
        try:
            chief_key = load_chief_key_from_keystore(
                args.keystore_dir,
                args.passphrase_file,
                chief_address
            )
            print_success("Keystore decrypted successfully")
        except Exception as e:
            print_error(f"Failed to decrypt keystore: {e}")
            print_error("You can also pass a raw key directly with --key 0x...")
            return 1

    print(f"\nConnecting to blockchain at {args.url}...")
    try:
        from web3 import Web3
        w3 = Web3(Web3.HTTPProvider(args.url))
        inject_poa_middleware(w3)

        if not w3.is_connected():
            print_error(f"Cannot connect to blockchain at {args.url}")
            print_error("Is the network running? Try: docker-compose up -d")
            return 1

        print_success("Connected to blockchain")
        print_info("Block Number", str(w3.eth.block_number))
        print_info("Chain ID", str(w3.eth.chain_id))
    except Exception as e:
        print_error(f"Connection failed: {e}")
        return 1

    print(f"\nSetting up Solidity compiler...")
    try:
        solc_version = install_solc_version(args.solc)
    except Exception as e:
        print_error(f"Failed to install Solidity: {e}")
        return 1

    print(f"\nCompiling contract...")
    try:
        contract_path = resolve_contract_path(args.contract)
        print_info("Contract file", contract_path)
        contract_interface = compile_contract(contract_path, solc_version)
        print_success("Contract compiled successfully")
    except Exception as e:
        print_error(f"Compilation failed: {e}")
        return 1

    print(f"\nDeploying contract...")
    try:
        deployment = deploy_contract(w3, contract_interface, chief_key)
        deployment['abi'] = contract_interface['abi']
        deployment['network'] = 'geth-poa'
        deployment['deployed_at'] = str(w3.eth.get_block(deployment['block_number'])['timestamp'])

        print_success("Contract deployed successfully!")
    except Exception as e:
        print_error(f"Deployment failed: {e}")
        import traceback
        traceback.print_exc()
        return 1

    print(f"\nSaving deployment information...")
    try:
        abi_file, deployment_file = save_deployment_info(deployment)
        print_success(f"ABI saved to: {abi_file}")
        print_success(f"Deployment info saved to: {deployment_file}")
    except Exception as e:
        print_error(f"Failed to save deployment info: {e}")

    print(f"\nUpdating .env (CONTRACT_ADDRESS only)...")
    try:
        env_file = update_env_contract_address(deployment['contract_address'])
        if env_file:
            print_success(f".env updated: {env_file}")
    except Exception as e:
        print_error(f"Failed to update .env: {e}")

    print_header("DEPLOYMENT SUMMARY")
    print_info("Contract Address", deployment['contract_address'])
    print_info("Transaction Hash", deployment['transaction_hash'][:40] + "...")
    print_info("Block Number", str(deployment['block_number']))
    print_info("Gas Used", str(deployment['gas_used']))
    print_info("Chief Address", deployment['chief_address'])

    print("\n" + "="*70)
    print("  DEPLOYMENT COMPLETE!")
    print("="*70)
    print("\n  Next steps:")
    print("  1. Test with: python cli.py status")
    print("  2. Submit evidence: python cli.py submit --file <file> --case <case>")
    print("  (No need to restart containers - cli.py reads CONTRACT_ADDRESS from .env directly)")
    print()

    return 0


if __name__ == '__main__':
    sys.exit(main())