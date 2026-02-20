<<<<<<< HEAD
# Integrity Fabric

## Immutable Chain of Custody for Digital Forensics

[![Version](https://img.shields.io/badge/version-1.0.0-blue.svg)](https://github.com/yourusername/integrity-fabric)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Solidity](https://img.shields.io/badge/solidity-0.8.19-blue.svg)](https://soliditylang.org/)
[![Python](https://img.shields.io/badge/python-3.9+-blue.svg)](https://python.org)

> **Final Year Project - Semester 7**  
> Mehran University of Engineering & Technology  
> Supervisors: Engr. Saqib Hussain, Dr. Adnan Ashraf

---

## Project Overview

**Integrity Fabric** is a blockchain-based system that maintains an immutable chain of custody for digital forensic evidence. By combining Ethereum smart contracts, IPFS decentralized storage, and cryptographic hashing, we provide a tamper-evident system for tracking evidence from collection to courtroom.

### Key Features

- **Immutable Evidence Registry**: All evidence records stored permanently on blockchain
- **Cryptographic Integrity**: SHA-256 hashing ensures file integrity
- **Decentralized Storage**: IPFS provides distributed, content-addressed file storage
- **Chain of Custody**: Complete audit trail of evidence transfers
- **Access Control**: Role-based permissions for investigators
- **CLI Interface**: Command-line tool for all operations

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        INTEGRITY FABRIC                          │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐      │
│  │   Evidence   │───▶│   SHA-256    │───▶│    IPFS      │      │
│  │    File      │    │    Hash      │    │   Storage    │      │
│  └──────────────┘    └──────────────┘    └──────┬───────┘      │
│                                                  │               │
│                                                  ▼               │
│                                         ┌──────────────┐        │
│                                         │    CID       │        │
│                                         └──────┬───────┘        │
│                                                │                 │
│  ┌─────────────────────────────────────────────▼─────────────┐  │
│  │              FORENSIC REGISTRY SMART CONTRACT              │  │
│  │  ┌─────────────────────────────────────────────────────┐  │  │
│  │  │  Evidence ID │ Case ID │ Hash │ CID │ Uploader │ Time │  │  │
│  │  └─────────────────────────────────────────────────────┘  │  │
│  │  ┌─────────────────────────────────────────────────────┐  │  │
│  │  │           Custody Transfer History                  │  │  │
│  │  └─────────────────────────────────────────────────────┘  │  │
│  └────────────────────────────────────────────────────────────┘  │
│                              │                                   │
│                              ▼                                   │
│  ┌────────────────────────────────────────────────────────────┐  │
│  │                  ETHEREUM BLOCKCHAIN                        │  │
│  │              (Ganache - Local Development)                  │  │
│  └────────────────────────────────────────────────────────────┘  │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

---

## Quick Start

### Prerequisites

- Docker and Docker Compose
- Python 3.9+
- Git

### 1. Clone the Repository

```bash
git clone https://github.com/yourusername/integrity-fabric.git
cd integrity-fabric
```

### 2. Set Up Environment

```bash
# Copy environment template
cp .env.example .env

# Install Python dependencies
pip install -r requirements.txt
```

### 3. Start Docker Services

```bash
# Start Ganache (blockchain) and IPFS
docker-compose up -d
```

### 4. Deploy Smart Contract

```bash
# Deploy ForensicRegistry contract
python deploy.py --key 0xYOUR_GANACHE_PRIVATE_KEY
```

This will:
- Compile the Solidity contract
- Deploy to Ganache
- Save the contract address to `.env`
- Export the ABI to `app/contracts/`

### 5. Test the System

```bash
# Check system status
python cli.py status

# Calculate file hash
python cli.py hash --file evidence/sample.txt

# Submit evidence
python cli.py submit --file evidence/sample.txt --case CASE-001

# Verify evidence
python cli.py verify --id 1 --file evidence/sample.txt

# Get evidence details
python cli.py get --id 1
```

---

## CLI Commands

### Submit Evidence
```bash
python cli.py submit --file <path> --case <case-id> [--private-key <key>]
```

### Verify Evidence
```bash
python cli.py verify --id <evidence-id> --file <path>
```

### Get Evidence Details
```bash
python cli.py get --id <evidence-id>
```

### List Case Evidence
```bash
python cli.py list --case <case-id>
```

### Check System Status
```bash
python cli.py status
```

### Calculate File Hash
```bash
python cli.py hash --file <path>
```

### Transfer Custody
```bash
python cli.py transfer --id <evidence-id> --to <address> --reason "<reason>"
```

### Whitelist Investigator
```bash
python cli.py whitelist --address <addr> --name "<name>" --role "<role>" --badge "<id>"
```

---

## Project Structure

```
integrity-fabric/
├── contracts/
│   └── ForensicRegistry.sol      # Smart contract source
├── app/
│   ├── backend/
│   │   ├── hasher.py             # SHA-256 file hashing
│   │   ├── storage.py            # IPFS integration
│   │   ├── connector.py          # Blockchain/web3.py
│   │   ├── orchestrator.py       # Workflow coordination
│   │   └── admin_tools.py        # Account management
│   └── contracts/
│       └── ForensicRegistry_abi.json  # Contract ABI
├── evidence/                      # Evidence files (gitignored)
├── retrieved/                     # Downloaded files (gitignored)
├── tests/                         # Unit tests
├── docs/                          # Documentation
├── cli.py                         # Main CLI tool
├── deploy.py                      # Contract deployment
├── requirements.txt               # Python dependencies
├── .env.example                   # Environment template
└── README.md                      # This file
```

---

## Smart Contract

### ForensicRegistry.sol

The core smart contract manages:

- **Evidence Registration**: Store file hash, IPFS CID, case ID, timestamp
- **Custody Transfers**: Track chain of custody with reasons
- **Access Control**: Whitelist-based investigator authorization
- **Audit Trail**: Immutable event logs for all actions

### Key Functions

| Function | Description | Access |
|----------|-------------|--------|
| `addEvidence()` | Register new evidence | Whitelisted |
| `transferCustody()` | Transfer evidence custody | Current custodian |
| `whitelistInvestigator()` | Add authorized investigator | Chief only |
| `getEvidence()` | Retrieve evidence details | Public |
| `getCustodyHistory()` | Get transfer history | Public |
| `verifyEvidenceHash()` | Verify file integrity | Public |

---

## Python Modules

### hasher.py
SHA-256 cryptographic hashing for files
```python
from app.backend.hasher import calculate_hash

hash_value = calculate_hash('evidence.jpg')
print(f"SHA-256: {hash_value}")
```

### storage.py
IPFS upload and download
```python
from app.backend.storage import IPFSStorage

storage = IPFSStorage()
result = storage.upload_file('evidence.jpg')
print(f"CID: {result['cid']}")
```

### connector.py
Blockchain interaction via web3.py
```python
from app.backend.connector import BlockchainConnector

connector = BlockchainConnector()
connector.load_contract(CONTRACT_ADDRESS)
evidence = connector.get_evidence(1)
```

### orchestrator.py
Complete workflow coordination
```python
from app.backend.orchestrator import EvidenceOrchestrator

orchestrator = EvidenceOrchestrator()
result = orchestrator.submit_evidence(
    file_path='evidence.jpg',
    case_id='CASE-001',
    private_key='0x...'
)
```

---

## Docker Services

### docker-compose.yml

```yaml
version: '3.8'

services:
  blockchain:
    image: trufflesuite/ganache:latest
    ports:
      - "8545:8545"
    command: >
      --accounts 10
      --defaultBalanceEther 1000
      --host 0.0.0.0
      --deterministic

  ipfs:
    image: ipfs/kubo:latest
    ports:
      - "5001:5001"
      - "8080:8080"
    volumes:
      - ipfs_data:/data/ipfs

volumes:
  ipfs_data:
```

---

## Testing

```bash
# Run all tests
pytest tests/

# Run with coverage
pytest --cov=app tests/

# Run specific test
pytest tests/test_hasher.py
```

---

## Security Considerations

### Private Key Management
- **NEVER** commit private keys to version control
- Use `.env` file for local development
- Store production keys in secure key management systems

### Access Control
- Only whitelisted investigators can submit evidence
- Only chief investigator can whitelist new users
- Only current custodian can transfer evidence

### File Integrity
- SHA-256 hashes are stored on-chain
- Any file modification changes the hash
- IPFS CIDs provide content-addressed verification

---

## Team

| Name | Role | Responsibilities |
|------|------|------------------|
| Salman | Team Lead | Docker, Web UI, IPFS, Coordination |
| Sahal | Blockchain Lead | Smart Contracts, Solidity, Presentations |
| Aryan | Documentation Lead | Thesis, Research, PDF Reports |

---

## Timeline

### Semester 7 (Current - 50% Complete)
- ✅ Smart Contract Development
- ✅ Python Backend Integration
- ✅ CLI Tool
- ⏳ Mid-Year Presentation (April 20-25, 2026)

### Summer Break (Complete remaining 50%)
- Web Interface Development
- PDF Report Generation
- Verification System
- Custody Transfer UI

### Semester 8 (Polish & Defense)
- Testing & Optimization
- Thesis Completion
- Final Defense (December 2026)

---

## License

This project is licensed under the MIT License - see the LICENSE file for details.

---

## Acknowledgments

- Supervisors: Engr. Saqib Hussain, Dr. Adnan Ashraf
- Institution: Mehran University of Engineering & Technology
- Inspired by blockchain forensics research (Pathan 2024, Sinha 2025)

---

## Contact

For questions or support, please contact:
- Email: sa6773206@gmail.com
- GitHub Issues: [github.com/SalmanAhmed148/integrity-fabric/issues](https://github.com/SalmanAhmed148/integrity-fabric/issues)

---

<p align="center">
  <strong>Integrity Fabric - Trust Through Technology</strong><br>
  <em>Maintaining the Chain of Custody in the Digital Age</em>
</p>
=======
# integrity-fabric
>>>>>>> 4622c513f62afd34a42375327dced4640527baaa
