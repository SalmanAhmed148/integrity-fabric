#!/usr/bin/env python3
"""
deploy.py - Smart Contract Deployment Script for Integrity Fabric

This script compiles and deploys the ForensicRegistry smart contract
to the local Ganache blockchain.

Usage:
    python deploy.py
    python deploy.py --key 0x... --url http://blockchain:8545

Author: Integrity Fabric Team
Version: 1.0.0
"""

import os
import sys
import json
import argparse
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()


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


def check_dependencies():
    """Check if required dependencies are installed."""
    try:
        from web3 import Web3
        print_success("web3.py installed")
    except ImportError:
        print_error("web3.py not installed. Run: pip install web3")
        return False
    
    try:
        import solcx
        print_success("py-solc-x installed")
    except ImportError:
        print_error("py-solc-x not installed. Run: pip install py-solc-x")
        return False
    
    return True


def install_solc_version(version: str = '0.8.19'):
    """Install specific Solidity compiler version."""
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
    """Compile the smart contract."""
    from solcx import compile_source, set_solc_version
    
    set_solc_version(solc_version)
    
    with open(contract_path, 'r') as f:
        source = f.read()
    
    print("Compiling contract...")
    compiled = compile_source(
        source,
        output_values=['abi', 'bin'],
        solc_version=solc_version
    )
    
    # Get the main contract
    contract_id = None
    for key in compiled.keys():
        if 'ForensicRegistry' in key:
            contract_id = key
            break
    
    if not contract_id:
        contract_id = list(compiled.keys())[0]
    
    return compiled[contract_id]


def deploy_contract(
    w3: 'Web3',
    contract_interface: dict,
    chief_key: str
) -> dict:
    """Deploy contract to blockchain."""
    
    # Get chief account
    if not chief_key.startswith('0x'):
        chief_key = '0x' + chief_key
    
    chief_account = w3.eth.account.from_key(chief_key)
    
    print_info("Chief Address", chief_account.address)
    
    # Create contract
    Contract = w3.eth.contract(
        abi=contract_interface['abi'],
        bytecode=contract_interface['bin']
    )
    
    # Build deployment transaction
    tx = Contract.constructor().build_transaction({
        'from': chief_account.address,
        'nonce': w3.eth.get_transaction_count(chief_account.address),
        'gas': 6000000,
        'gasPrice': w3.eth.gas_price
    })
    
    print("Signing transaction...")
    signed_tx = w3.eth.account.sign_transaction(tx, chief_key)
    
    print("Sending deployment transaction...")
    tx_hash = w3.eth.send_raw_transaction(signed_tx.raw_transaction)
    
    print(f"Waiting for confirmation... (tx: {tx_hash.hex()[:30]}...)")
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)
    
    return {
        'contract_address': receipt['contractAddress'],
        'transaction_hash': receipt['transactionHash'].hex(),
        'block_number': receipt['blockNumber'],
        'gas_used': receipt['gasUsed'],
        'chief_address': chief_account.address
    }


def save_deployment_info(info: dict, output_dir: str = 'app/contracts'):
    """Save deployment information to files."""
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    # Save ABI
    abi_file = output_path / 'ForensicRegistry_abi.json'
    with open(abi_file, 'w') as f:
        json.dump(info['abi'], f, indent=2)
    
    # Save deployment info
    deployment_file = output_path / 'deployment.json'
    deployment_info = {
        'contract_address': info['contract_address'],
        'transaction_hash': info['transaction_hash'],
        'block_number': info['block_number'],
        'gas_used': info['gas_used'],
        'chief_address': info['chief_address'],
        'deployed_at': info.get('deployed_at', ''),
        'network': info.get('network', 'ganache')
    }
    with open(deployment_file, 'w') as f:
        json.dump(deployment_info, f, indent=2)
    
    return abi_file, deployment_file


def update_env_file(contract_address: str, chief_key: str):
    """Update .env file with deployment info."""
    env_file = Path('.env')
    
    env_content = f"""# Integrity Fabric Environment Configuration
# Generated automatically by deploy.py

# Blockchain Configuration
BLOCKCHAIN_URL=http://localhost:8545
CONTRACT_ADDRESS={contract_address}
CHAIN_ID=1337

# IPFS Configuration
IPFS_HOST=localhost
IPFS_PORT=5001

# Chief Investigator Account (GANACHE ACCOUNT 0)
CHIEF_PRIVATE_KEY={chief_key}
CHIEF_ADDRESS=auto-derived-from-key

# Security Warning: Keep this file secure and never commit to version control!
"""
    
    with open(env_file, 'w') as f:
        f.write(env_content)
    
    return env_file


def main():
    """Main deployment function."""
    parser = argparse.ArgumentParser(
        description='Deploy ForensicRegistry Smart Contract'
    )
    parser.add_argument(
        '--key',
        help='Chief investigator private key (or set CHIEF_PRIVATE_KEY env)'
    )
    parser.add_argument(
        '--url',
        default='http://localhost:8545',
        help='Blockchain URL (default: http://blockchain:8545)'
    )
    parser.add_argument(
        '--contract',
        default='contracts/ForensicRegistry.sol',
        help='Path to contract file'
    )
    parser.add_argument(
        '--solc',
        default='0.8.19',
        help='Solidity version (default: 0.8.19)'
    )
    
    args = parser.parse_args()
    
    print_header("INTEGRITY FABRIC - SMART CONTRACT DEPLOYMENT")
    
    # Check dependencies
    print("\nChecking dependencies...")
    if not check_dependencies():
        print_error("Missing dependencies. Please install requirements.")
        return 1
    
    # Get private key
    chief_key = args.key or os.getenv('CHIEF_PRIVATE_KEY')
    if not chief_key:
        print_error("Chief private key required. Use --key or set CHIEF_PRIVATE_KEY")
        return 1
    
    # Connect to blockchain
    print(f"\nConnecting to blockchain at {args.url}...")
    try:
        from web3 import Web3
        w3 = Web3(Web3.HTTPProvider(args.url))
        
        if not w3.is_connected():
            print_error(f"Cannot connect to blockchain at {args.url}")
            return 1
        
        print_success("Connected to blockchain")
        print_info("Block Number", str(w3.eth.block_number))
        print_info("Chain ID", str(w3.eth.chain_id))
    except Exception as e:
        print_error(f"Connection failed: {e}")
        return 1
    
    # Install Solidity
    print(f"\nSetting up Solidity compiler...")
    try:
        solc_version = install_solc_version(args.solc)
    except Exception as e:
        print_error(f"Failed to install Solidity: {e}")
        return 1
    
    # Compile contract
    print(f"\nCompiling contract...")
    try:
        contract_interface = compile_contract(args.contract, solc_version)
        print_success("Contract compiled successfully")
    except Exception as e:
        print_error(f"Compilation failed: {e}")
        return 1
    
    # Deploy contract
    print(f"\nDeploying contract...")
    try:
        deployment = deploy_contract(w3, contract_interface, chief_key)
        deployment['abi'] = contract_interface['abi']
        deployment['network'] = 'ganache'
        deployment['deployed_at'] = str(w3.eth.get_block(deployment['block_number'])['timestamp'])
        
        print_success("Contract deployed successfully!")
    except Exception as e:
        print_error(f"Deployment failed: {e}")
        import traceback
        traceback.print_exc()
        return 1
    
    # Save deployment info
    print(f"\nSaving deployment information...")
    try:
        abi_file, deployment_file = save_deployment_info(deployment)
        print_success(f"ABI saved to: {abi_file}")
        print_success(f"Deployment info saved to: {deployment_file}")
    except Exception as e:
        print_error(f"Failed to save deployment info: {e}")
    
    # Update .env file
    print(f"\nUpdating environment configuration...")
    try:
        env_file = update_env_file(deployment['contract_address'], chief_key)
        print_success(f".env file updated: {env_file}")
    except Exception as e:
        print_error(f"Failed to update .env: {e}")
    
    # Print summary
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
    print("  1. Copy the contract address above")
    print("  2. Test with: python cli.py status")
    print("  3. Submit evidence: python cli.py submit --file <file> --case <case>")
    print()
    
    return 0


if __name__ == '__main__':
    sys.exit(main())