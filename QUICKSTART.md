# Integrity Fabric - Quick Start Guide

## 5-Minute Setup

This guide will get you up and running with Integrity Fabric in 5 minutes.

---

## Prerequisites

- Docker and Docker Compose installed
- Python 3.9+ installed
- Git (optional)

---

## Step 1: Start Infrastructure (2 minutes)

```bash
# Start Ganache (blockchain) and IPFS
docker-compose up -d

# Wait for services to be ready
sleep 10

# Check status
docker-compose ps
```

You should see both `blockchain` and `ipfs` services running.

---

## Step 2: Install Dependencies (1 minute)

```bash
# Create virtual environment (recommended)
python -m venv venv

# Activate virtual environment
# On Linux/Mac:
source venv/bin/activate
# On Windows:
venv\Scripts\activate

# Install Python dependencies
pip install -r requirements.txt
```

---

## Step 3: Configure Environment (1 minute)

```bash
# Copy environment template
cp .env.example .env

# Get the first Ganache account private key
docker logs integrity-fabric-blockchain 2>&1 | grep "Private Keys" -A 12

# Edit .env file and update CHIEF_PRIVATE_KEY
# It should look like:
# CHIEF_PRIVATE_KEY=0x4f3edf983ac636a65a842ce7c78d9aa706d3b113bce9c46f30d7d21715b23b1d
```

**Note:** The default Ganache mnemonic generates deterministic accounts. The first account's private key is always the same.

---

## Step 4: Deploy Smart Contract (1 minute)

```bash
# Deploy the ForensicRegistry contract
python deploy.py
```

If successful, you'll see:
```
======================================================================
  DEPLOYMENT SUMMARY
======================================================================
  Contract Address     0x...
  Transaction Hash     0x...
  Block Number         1
  Gas Used             ...
  Chief Address        0x...
======================================================================
  DEPLOYMENT COMPLETE!
======================================================================
```

---

## Step 5: Test the System

### Check System Status

```bash
python cli.py status
```

Expected output:
```
======================================================================
  SYSTEM STATUS CHECK
======================================================================

  Testing Blockchain Connection...
  ✓ Blockchain connected
    Block Number         X
    Chain ID             1337
    Gas Price            ...

  Testing IPFS Connection...
  ✓ IPFS connected
    Version              0.XX.X
    Node ID              ...
```

### Calculate File Hash

```bash
python cli.py hash --file evidence/sample-evidence.txt
```

### Submit Evidence

```bash
python cli.py submit --file evidence/sample-evidence.txt --case CASE-001
```

Expected output:
```
======================================================================
  EVIDENCE SUBMISSION RESULT: ✓ SUCCESS
======================================================================
Evidence ID:     1
Case ID:         CASE-001
File:            sample-evidence.txt
File Size:       X.XX KB
File Hash:       ...
IPFS CID:        Qm...
Transaction:     0x...
Block Number:    X
Gas Used:        ...
======================================================================
```

### Verify Evidence

```bash
python cli.py verify --id 1 --file evidence/sample-evidence.txt
```

Expected output:
```
======================================================================
  ✓✓✓ VERIFICATION SUCCESSFUL ✓✓✓
======================================================================
```

### Get Evidence Details

```bash
python cli.py get --id 1
```

---

## Common Commands

```bash
# List all evidence for a case
python cli.py list --case CASE-001

# Transfer custody
python cli.py transfer --id 1 --to 0x... --reason "Lab analysis"

# Whitelist new investigator (chief only)
python cli.py whitelist --address 0x... --name "John Doe" --role "Detective" --badge "D-001"
```

---

## Troubleshooting

### Docker services won't start

```bash
# Check Docker is running
docker info

# Check for port conflicts
lsof -i :8545  # Ganache port
lsof -i :5001  # IPFS API port

# Restart services
docker-compose down
docker-compose up -d
```

### Contract deployment fails

```bash
# Check blockchain connection
python -c "from web3 import Web3; w3 = Web3(Web3.HTTPProvider('http://localhost:8545')); print(w3.is_connected())"

# Check Ganache logs
docker logs integrity-fabric-blockchain

# Ensure correct private key format (should start with 0x)
```

### IPFS connection fails

```bash
# Check IPFS is running
docker logs integrity-fabric-ipfs

# Test IPFS connection
curl http://localhost:5001/api/v0/id
```

---

## Next Steps

1. **Explore the CLI**: Try all available commands with `python cli.py --help`
2. **Read the Code**: Check out the smart contract in `contracts/ForensicRegistry.sol`
3. **Run Tests**: Execute `pytest tests/`
4. **Read Documentation**: See `README.md` for detailed information

---

## Shutdown

```bash
# Stop all services
docker-compose down

# To also remove volumes (WARNING: deletes all data)
docker-compose down -v
```

---

## Support

For issues or questions:
- Check the troubleshooting section above
- Review `README.md` for detailed documentation
- Contact the Integrity Fabric Team

---

**You're all set!** Start using Integrity Fabric for immutable chain of custody in digital forensics.