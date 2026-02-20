#!/usr/bin/env python3
"""
setup.py - Automated Setup Script for Integrity Fabric

This script automates the initial setup process:
1. Checks dependencies
2. Starts Docker services
3. Installs Python packages
4. Deploys smart contract
5. Configures environment

Usage:
    python setup.py

Author: Integrity Fabric Team
Version: 1.0.0
"""

import os
import sys
import time
import subprocess
from pathlib import Path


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


def print_info(label: str, value: str = ""):
    """Print info line."""
    if value:
        print(f"  {label:<25} {value}")
    else:
        print(f"  {label}")


def run_command(cmd: list, check: bool = True) -> subprocess.CompletedProcess:
    """Run a shell command."""
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=check
        )
        return result
    except subprocess.CalledProcessError as e:
        print_error(f"Command failed: {' '.join(cmd)}")
        print(f"  Error: {e.stderr}")
        raise


def check_docker():
    """Check if Docker is installed and running."""
    print_info("Checking Docker...")
    try:
        result = run_command(['docker', '--version'], check=False)
        if result.returncode != 0:
            print_error("Docker not found. Please install Docker.")
            return False
        
        result = run_command(['docker', 'info'], check=False)
        if result.returncode != 0:
            print_error("Docker daemon not running. Please start Docker.")
            return False
        
        print_success("Docker is running")
        return True
    except FileNotFoundError:
        print_error("Docker not installed")
        return False


def check_docker_compose():
    """Check if Docker Compose is installed."""
    print_info("Checking Docker Compose...")
    try:
        # Try docker compose (v2) first
        result = run_command(['docker', 'compose', 'version'], check=False)
        if result.returncode == 0:
            print_success("Docker Compose v2 found")
            return 'docker compose'
        
        # Try docker-compose (v1)
        result = run_command(['docker-compose', '--version'], check=False)
        if result.returncode == 0:
            print_success("Docker Compose v1 found")
            return 'docker-compose'
        
        print_error("Docker Compose not found")
        return None
    except FileNotFoundError:
        print_error("Docker Compose not installed")
        return None


def check_python():
    """Check Python version."""
    print_info("Checking Python...")
    version = sys.version_info
    if version.major >= 3 and version.minor >= 9:
        print_success(f"Python {version.major}.{version.minor}.{version.micro}")
        return True
    else:
        print_error(f"Python 3.9+ required, found {version.major}.{version.minor}")
        return False


def start_services(compose_cmd: str):
    """Start Docker services."""
    print_header("STARTING DOCKER SERVICES")
    
    print_info("Starting Ganache and IPFS...")
    cmd = compose_cmd.split() + ['up', '-d']
    run_command(cmd)
    
    print_info("Waiting for services to be ready (30 seconds)...")
    for i in range(30, 0, -1):
        print(f"  {i} seconds remaining...", end='\r')
        time.sleep(1)
    print()
    
    # Check services
    cmd = compose_cmd.split() + ['ps']
    result = run_command(cmd, check=False)
    if 'Up' in result.stdout or 'running' in result.stdout:
        print_success("Services are running")
        return True
    else:
        print_error("Services may not be fully ready yet")
        return False


def install_dependencies():
    """Install Python dependencies."""
    print_header("INSTALLING PYTHON DEPENDENCIES")
    
    print_info("Installing packages from requirements.txt...")
    run_command([sys.executable, '-m', 'pip', 'install', '-r', 'requirements.txt'])
    
    print_success("Dependencies installed")


def get_ganache_key():
    """Get the first Ganache account private key."""
    print_info("Retrieving Ganache account key...")
    
    # Default Ganache deterministic key for first account
    # This is the same for all Ganache instances with default settings
    default_key = "0x4f3edf983ac636a65a842ce7c78d9aa706d3b113bce9c46f30d7d21715b23b1d"
    
    try:
        # Try to get from Docker logs
        result = run_command(
            ['docker', 'logs', 'integrity-fabric-blockchain'],
            check=False
        )
        
        # Parse logs to find private key
        lines = result.stdout.split('\n')
        for i, line in enumerate(lines):
            if 'Private Keys' in line:
                # Next line should have the first key
                for j in range(i+1, min(i+15, len(lines))):
                    if ') ' in lines[j] and '0x' in lines[j]:
                        key = lines[j].split('0x')[1].strip()
                        if len(key) == 64:
                            return '0x' + key
        
        print_info("Using default Ganache key")
        return default_key
        
    except Exception as e:
        print_info(f"Using default key: {e}")
        return default_key


def setup_env(private_key: str):
    """Set up environment file."""
    print_header("CONFIGURING ENVIRONMENT")
    
    env_file = Path('.env')
    
    if env_file.exists():
        print_info(".env file already exists")
        response = input("  Overwrite? (y/n): ").lower()
        if response != 'y':
            print_info("Skipping .env setup")
            return
    
    env_content = f"""# Integrity Fabric Environment Configuration
# Generated by setup.py

# Blockchain Configuration
BLOCKCHAIN_URL=http://localhost:8545
CONTRACT_ADDRESS=
CHAIN_ID=1337

# IPFS Configuration
IPFS_HOST=localhost
IPFS_PORT=5001

# Chief Investigator Account
CHIEF_PRIVATE_KEY={private_key}

# Application Settings
DEBUG=True
LOG_LEVEL=INFO
"""
    
    with open(env_file, 'w') as f:
        f.write(env_content)
    
    print_success(".env file created")
    print_info("Private key configured")


def deploy_contract():
    """Deploy smart contract."""
    print_header("DEPLOYING SMART CONTRACT")
    
    print_info("This may take a minute...")
    
    try:
        result = run_command([sys.executable, 'deploy.py'], check=False)
        
        if 'DEPLOYMENT COMPLETE' in result.stdout:
            print_success("Contract deployed successfully")
            
            # Extract contract address
            for line in result.stdout.split('\n'):
                if 'Contract Address' in line and '0x' in line:
                    address = line.split('0x')[1].strip()
                    print_info("Contract Address", '0x' + address[:20] + "...")
                    break
            
            return True
        else:
            print_error("Deployment may have failed")
            print(result.stdout)
            print(result.stderr)
            return False
            
    except Exception as e:
        print_error(f"Deployment failed: {e}")
        return False


def test_system():
    """Test the system."""
    print_header("TESTING SYSTEM")
    
    print_info("Checking system status...")
    result = run_command([sys.executable, 'cli.py', 'status'], check=False)
    
    if '✓ Blockchain connected' in result.stdout and '✓ IPFS connected' in result.stdout:
        print_success("System is operational")
        return True
    else:
        print_error("System test failed")
        print(result.stdout)
        return False


def print_final_message():
    """Print final setup completion message."""
    print_header("SETUP COMPLETE!")
    
    print("\n  Integrity Fabric is ready to use!")
    print("\n  Quick Commands:")
    print("    python cli.py status              Check system status")
    print("    python cli.py hash --file <path>  Calculate file hash")
    print("    python cli.py submit --file <path> --case <id>")
    print("                                      Submit evidence")
    print("    python cli.py verify --id <id> --file <path>")
    print("                                      Verify evidence")
    print("\n  Documentation:")
    print("    QUICKSTART.md                     Quick start guide")
    print("    README.md                         Full documentation")
    print("\n  Docker Commands:")
    print("    docker-compose up -d              Start services")
    print("    docker-compose down               Stop services")
    print("    docker-compose logs -f            View logs")
    print()


def main():
    """Main setup function."""
    print_header("INTEGRITY FABRIC - SETUP")
    print("\n  This script will set up Integrity Fabric automatically.")
    print("  It will:")
    print("    1. Check prerequisites")
    print("    2. Start Docker services")
    print("    3. Install Python dependencies")
    print("    4. Deploy smart contract")
    print("    5. Test the system")
    
    response = input("\n  Continue? (y/n): ").lower()
    if response != 'y':
        print("\n  Setup cancelled.")
        return 0
    
    # Step 1: Check prerequisites
    print_header("CHECKING PREREQUISITES")
    
    if not check_python():
        return 1
    
    if not check_docker():
        return 1
    
    compose_cmd = check_docker_compose()
    if not compose_cmd:
        return 1
    
    # Step 2: Start services
    try:
        start_services(compose_cmd)
    except Exception as e:
        print_error(f"Failed to start services: {e}")
        return 1
    
    # Step 3: Install dependencies
    try:
        install_dependencies()
    except Exception as e:
        print_error(f"Failed to install dependencies: {e}")
        return 1
    
    # Step 4: Get Ganache key and setup env
    private_key = get_ganache_key()
    setup_env(private_key)
    
    # Step 5: Deploy contract
    if not deploy_contract():
        print_error("Contract deployment failed")
        return 1
    
    # Step 6: Test system
    if not test_system():
        print_error("System test failed")
        return 1
    
    # Print final message
    print_final_message()
    
    return 0


if __name__ == '__main__':
    sys.exit(main())