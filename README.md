<<<<<<< HEAD
=======

>>>>>>> 0d67fcf3450be0d65e278f27f3d7e84f30350c0b
# Integrity Fabric

## Immutable Chain of Custody for Digital Forensics

[![Version](https://img.shields.io/badge/version-1.0.0-blue.svg)](https://github.com/yourusername/integrity-fabric)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Solidity](https://img.shields.io/badge/solidity-0.8.19-blue.svg)](https://soliditylang.org/)
[![Python](https://img.shields.io/badge/python-3.12-blue.svg)](https://python.org)

> **Final Year Project — Semester 7**
> Mehran University of Engineering & Technology
> Supervisors: Engr. Saqib Hussain, Dr. Adnan Ashraf

---

## Project Overview

**Integrity Fabric** is a blockchain-based system that maintains an immutable chain of custody for digital forensic evidence. By combining Ethereum smart contracts, IPFS decentralized storage, and SHA-256 cryptographic hashing, the system provides a tamper-evident pipeline for tracking evidence from the crime scene to the courtroom.

If anyone modifies an evidence file — even by a single character — the hash changes and the system immediately detects and rejects it.

### Key Features

- **Immutable Evidence Registry** — All evidence permanently recorded on blockchain
- **Cryptographic Integrity** — SHA-256 hashing creates a unique fingerprint for every file
- **Decentralized Storage** — IPFS stores files with content-addressed retrieval
- **Chain of Custody** — Complete audit trail of every evidence transfer
- **Access Control** — Role-based permissions (Chief, Investigator)
- **Tampering Detection** — Detects even steganographic modifications invisible to human eye
- **CLI Interface** — Full command-line tool for all operations

---

## Architecture

```
<<<<<<< HEAD
  Evidence File
       │
       ▼
  SHA-256 Hash ──────────────────────────────┐
       │                                      │
       ▼                                      │
  IPFS Upload → CID                           │
       │                                      │
       ▼                                      ▼
  ┌─────────────────────────────────────────────────┐
  │         ForensicRegistry Smart Contract         │
  │  Evidence ID | Case ID | Hash | CID | Custodian │
  │  Custody Transfer History                       │
  │  Investigator Whitelist                         │
  └─────────────────────────────────────────────────┘
                        │
                        ▼
          Ganache Private Ethereum Blockchain
=======
┌─────────────────────────────────────────────────────────────────┐
│                        INTEGRITY FABRIC                         │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐       │
│  │   Evidence   │───▶│   SHA-256    │───▶│    IPFS      │       │
│  │    File      │    │    Hash      │    │   Storage    │       │
│  └──────────────┘    └──────────────┘    └──────┬───────┘       │
│                                                  │              │
│                                                  ▼              │
│                                         ┌──────────────┐        │
│                                         │    CID       │        │
│                                         └──────┬───────┘        │
│                                                │                │
│  ┌─────────────────────────────────────────────▼─────────────┐  │
│  │              FORENSIC REGISTRY SMART CONTRACT             │  │
│  │  ┌─────────────────────────────────────────────────────┐  │  │
│  │  │Evidence ID │ Case ID │ Hash │ CID │ Uploader │ Time │  │  │
│  │  └─────────────────────────────────────────────────────┘  │  │
│  │  ┌─────────────────────────────────────────────────────┐  │  │
│  │  │           Custody Transfer History                  │  │  │
│  │  └─────────────────────────────────────────────────────┘  │  │
│  └────────────────────────────────────────────────────────────  │
│                              │                                  │
│                              ▼                                  │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │                  ETHEREUM BLOCKCHAIN                       │ │
│  │              (Ganache - Local Development)                 │ │
│  └────────────────────────────────────────────────────────────┘ │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
>>>>>>> 0d67fcf3450be0d65e278f27f3d7e84f30350c0b
```

---

## Tech Stack

| Component | Technology | Version |
|---|---|---|
| Blockchain | Ganache (local Ethereum) | latest |
| Smart Contract | Solidity | 0.8.19 |
| File Storage | IPFS (go-ipfs) | 0.7.0 |
| Backend | Python | 3.12 |
| Blockchain Library | web3.py | ≥7.0.0 |
| IPFS Library | ipfshttpclient | 0.7.0 |
| Solidity Compiler | py-solc-x | 2.0.5 |
| Container | Docker + Docker Compose | latest |

---

## Prerequisites

### Linux (Ubuntu / Pop!_OS)

- Docker and Docker Compose
- Python 3.12
- Git

```bash
sudo apt update
sudo apt install docker.io docker-compose python3.12 python3.12-venv git -y
sudo usermod -aG docker $USER   # allow docker without sudo (relogin required)
```

### Windows

- [Docker Desktop for Windows](https://www.docker.com/products/docker-desktop/) — install and start it
- [Python 3.12](https://www.python.org/downloads/) — check "Add to PATH" during install
- [Git for Windows](https://git-scm.com/download/win)

> **Windows users:** All commands below use `python` and `source`. Replace:
> - `source venv/bin/activate` → `venv\Scripts\activate`
> - `python` → `python` (should work if added to PATH, otherwise use `python3`)
> - `./start.sh` → run each step manually (see Windows Startup section below)

---

## Setup (First Time Only)

### Step 1 — Clone the Repository

```bash
git clone https://github.com/yourusername/integrity-fabric.git
cd integrity-fabric
```

### Step 2 — Create Python Virtual Environment

**Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

**Windows (PowerShell):**
```powershell
python -m venv venv
venv\Scripts\activate
```

### Step 3 — Install Python Dependencies

```bash
pip install setuptools
pip install -r requirements.txt
```

> `setuptools` must be installed first — required by some dependencies on Python 3.12.

### Step 4 — Start Docker Services

```bash
docker-compose up -d blockchain ipfs
```

Wait about 10-12 seconds for Ganache and IPFS to fully initialize.

### Step 5 — Deploy the Smart Contract

```bash
python deploy.py
```

Then fix the `.env` hostnames (deploy.py resets them to Docker-internal names):

**Linux:**
```bash
sed -i 's|BLOCKCHAIN_URL=http://blockchain:8545|BLOCKCHAIN_URL=http://localhost:8545|' .env
sed -i 's|IPFS_HOST=ipfs|IPFS_HOST=localhost|' .env
```

**Windows (PowerShell):**
```powershell
(Get-Content .env) -replace 'BLOCKCHAIN_URL=http://blockchain:8545','BLOCKCHAIN_URL=http://localhost:8545' | Set-Content .env
(Get-Content .env) -replace 'IPFS_HOST=ipfs','IPFS_HOST=localhost' | Set-Content .env
```

### Step 6 — Verify Everything Works

```bash
python cli.py status
```

You should see all three green ticks:
```
✓ Blockchain connected
✓ IPFS connected
✓ Contract accessible
```

---

## Daily Startup (After First Setup)

### Linux — use the startup script:

```bash
cd integrity-fabric
./start.sh
source venv/bin/activate
```

### Windows — run these steps manually every session:

```powershell
cd integrity-fabric
docker-compose up -d blockchain ipfs
# Wait 12 seconds
venv\Scripts\activate
python cli.py status
```

> **Important:** Blockchain data now persists across restarts (Docker volume). You do NOT need to redeploy the contract every session unless you ran `docker-compose down -v`.

---

## Shutdown

```bash
# Safe shutdown — data is preserved
docker-compose down

# Full reset — WIPES ALL BLOCKCHAIN DATA (use with caution)
docker-compose down -v
```

> After `docker-compose down -v`, you must run `python deploy.py` again to redeploy the contract.

---

## CLI Commands Reference

### Check System Status
```bash
python cli.py status
```

### Submit Evidence
```bash
python cli.py submit --file evidence/photo.jpg --case CASE-001
```
Hashes the file → uploads to IPFS → records on blockchain. Returns an Evidence ID.

### Verify Evidence Integrity
```bash
python cli.py verify --id 1 --file evidence/photo.jpg
```
Rehashes the file and compares against what is stored on blockchain.
- `✓ VERIFICATION SUCCESSFUL` — file is authentic and unmodified
- `✗ VERIFICATION FAILED` — file has been tampered with

### Get Evidence Details
```bash
python cli.py get --id 1
```
Returns full record: case ID, hash, IPFS CID, uploader, custodian, timestamp.

### List All Evidence for a Case
```bash
python cli.py list --case CASE-001
```

### Calculate File Hash Only (without submitting)
```bash
python cli.py hash --file evidence/photo.jpg
```

### Whitelist a New Investigator (Chief only)
```bash
python cli.py whitelist \
  --address 0x531787152F32cCfD61C9333e858c5f752a17AA6D \
  --name "Sahal Shaikh" \
  --role "Blockchain Forensics Lead" \
  --badge "B-001"
```

> To get an investigator's public address from their private key:
> ```bash
> python -c "from web3 import Web3; print(Web3().eth.account.from_key('PRIVATE_KEY_HERE').address)"
> ```

### Transfer Custody
```bash
python cli.py transfer \
  --id 1 \
  --to 0x531787152F32cCfD61C9333e858c5f752a17AA6D \
  --reason "Sent to forensic lab for analysis"
```
> Recipient must be whitelisted before transfer. The sender must be the current custodian.

---

## Demo Script

Run the full presentation demo (11 scenes, press ENTER between each):

```bash
./demo.sh
```

**What the demo covers:**
1. System health check
2. Submit CCTV evidence (unique per run)
3. Submit witness statement (same case ID)
4. List all evidence for the case
5. Verify original file — **PASSES**
6. Whitelist Sahal as forensics investigator
7. Transfer custody to Sahal's lab
8. View full chain of custody record
9. Simulate tampering (hidden modification to file)
10. Verify tampered file — **FAILS, detected**
11. Side-by-side hash comparison showing why

---

## Project Structure

```
integrity-fabric/
├── contracts/
│   └── ForensicRegistry.sol          # Ethereum smart contract (Solidity 0.8.19)
├── app/
│   ├── backend/
│   │   ├── hasher.py                 # SHA-256 file hashing
│   │   ├── storage.py                # IPFS upload/download (ipfshttpclient 0.7.0)
│   │   ├── connector.py              # Blockchain interaction (web3.py ≥7.0.0)
│   │   ├── orchestrator.py           # Coordinates all modules
│   │   └── admin_tools.py            # Investigator management
│   └── contracts/
│       ├── ForensicRegistry_abi.json # Auto-generated on deploy
│       └── deployment.json           # Auto-generated on deploy
├── evidence/                         # Place evidence files here
├── cli.py                            # Main CLI entry point
├── deploy.py                         # Compiles + deploys smart contract
├── docker-compose.yml                # Ganache + IPFS container config
├── requirements.txt                  # Python dependencies
├── .env                              # Environment variables (never commit this)
├── start.sh                          # Linux startup script
├── demo.sh                           # Full presentation demo
└── commands.sh                       # Command reference / quick runner
```

---

## Smart Contract — ForensicRegistry.sol

### Data Structures

**Evidence** — stored for every submitted file:
```
id, caseId, fileHash, ipfsCID, uploader, timestamp, status, currentCustodian
```

**Investigator** — stored for every whitelisted user:
```
account, name, role, badgeId, isWhitelisted, registeredAt
```

**CustodyTransfer** — stored for every transfer:
```
evidenceId, from, to, timestamp, reason
```

### Access Control Modifiers

| Modifier | Who can call |
|---|---|
| `onlyChief` | Account that deployed the contract |
| `onlyWhitelisted` | Any registered investigator |
| `onlyCustodian` | Current holder of specific evidence |
| `evidenceExists` | Validates evidence ID is in range |

### Key Functions

| Function | Access | Description |
|---|---|---|
| `addEvidence()` | Whitelisted | Register file hash + IPFS CID on chain |
| `transferCustody()` | Current custodian | Transfer evidence to another investigator |
| `whitelistInvestigator()` | Chief only | Authorize a new investigator |
| `removeInvestigator()` | Chief only | Revoke investigator access |
| `verifyEvidenceHash()` | Public | Compare hash against stored record |
| `getEvidence()` | Public | Retrieve full evidence record |
| `getCustodyHistory()` | Public | Get all transfers for evidence |
| `getCaseEvidence()` | Public | Get all evidence IDs for a case |

---

## Ganache Accounts

Generated deterministically from mnemonic: `"integrity fabric forensic blockchain custody evidence"`

| # | Role | Private Key | Public Address |
|---|---|---|---|
| 0 | Chief (Salman) | `0xf50550c5c07aba364f1119048268dd797241b97495066a0a8747d7cab4959171` | `0x1D978830879CaBc382fC56E1fFcD3f56d9F8f35f` |
| 1 | Investigator (Sahal) | `0x6f19634bc0b167f7ac0196e8c54a3a3017e6fbb6128d0ca977762953bf1080db` | `0x531787152F32cCfD61C9333e858c5f752a17AA6D` |
| 2 | Investigator (Aryan) | `0xb380c21b89e68f16aa92f33262748ab47e9bec7e49aefa380c4f2e830fc50e11` | *(derive with command below)* |

To list all 10 accounts:
```bash
docker logs integrity-fabric-blockchain 2>&1 | grep "Private Keys" -A 12
```

To derive a public address from a private key:
```bash
python -c "from web3 import Web3; print(Web3().eth.account.from_key('0xYOUR_PRIVATE_KEY').address)"
```

> **Security note:** These keys are for local development only. Never use them on any real network. Never commit your `.env` file to Git.

---

## Environment Variables (.env)

```env
BLOCKCHAIN_URL=http://localhost:8545
IPFS_HOST=localhost
IPFS_PORT=5001
CONTRACT_ADDRESS=0xD8dd7F6B5042D1E63975D67957D0836535E50f7F
CHIEF_PRIVATE_KEY=0xf50550c5c07aba364f1119048268dd797241b97495066a0a8747d7cab4959171
```

> `deploy.py` resets `BLOCKCHAIN_URL` and `IPFS_HOST` to Docker-internal hostnames every time it runs. The `start.sh` script corrects this automatically. On Windows, use the PowerShell commands in the Setup section.

---

## Troubleshooting

### "Contract not loaded" error
```bash
# Check contract address in .env matches what was deployed
python cli.py status
```

### "python command not found" (Linux)
```bash
sudo apt install python-is-python3 -y
```

### Containers not starting
```bash
docker-compose down
docker-compose up -d blockchain ipfs
# Wait 12 seconds then check
docker ps
```

### MetaMask stuck transactions (Semester 8)
Go to MetaMask → Settings → Advanced → Reset Account

### Fresh reset (nuclear option)
```bash
docker-compose down -v
docker-compose up -d blockchain ipfs
sleep 12
source venv/bin/activate   # Windows: venv\Scripts\activate
python deploy.py
# Fix .env hostnames (see Setup Step 5)
python cli.py status
```

---

## Security Notes

- **Never** commit `.env` or private keys to Git (`.gitignore` covers this)
- Private keys in this project are for **local Ganache development only**
- Only whitelisted investigators can submit evidence
- Only the chief can whitelist new investigators
- Only the current custodian can transfer evidence
- All transactions are cryptographically signed — non-repudiation guaranteed

---

## Team

| Name | Role | Responsibilities |
|---|---|---|
| Salman | Team Lead | Docker, backend integration, IPFS, orchestration |
| Sahal | Blockchain Lead | Smart contract, Solidity, web3.py, presentations |
| Aryan | Documentation Lead | Thesis, research, PDF report generation |

**Supervisors:** Engr. Saqib Hussain, Dr. Adnan Ashraf
**Institution:** Mehran University of Engineering & Technology

---

## Project Timeline

### Semester 7 (Dec 2025 – May 2026) — 50% Complete
- ✅ Smart contract development (ForensicRegistry.sol)
- ✅ Python backend (hasher, storage, connector, orchestrator)
- ✅ Full CLI tool with all commands working
- ✅ Docker environment (Ganache + IPFS)
- ✅ Evidence submit, verify, get, list
- ✅ Investigator whitelisting
- ✅ Custody transfer
- ✅ Demo and presentation scripts
- ⏳ Mid-year presentation: April 20–25, 2026

### Summer Break (May – July 2026)
- Flask web portal development
- MetaMask wallet integration
- PDF audit report generation
- Custody transfer UI

### Semester 8 (Jul – Dec 2026)
- Multi-node IPFS + blockchain testing (3 laptops)
- CASE standard integration
- Complete thesis (80–100 pages)
- Final defense: December 2026

---

## License

This project is licensed under the MIT License — see the LICENSE file for details.

---

## Acknowledgments

- Supervisors: Engr. Saqib Hussain, Dr. Adnan Ashraf
- Institution: Mehran University of Engineering & Technology
- Inspired by blockchain forensics research (Pathan 2024, Sinha 2025)

---

<p align="center">
  <strong>Integrity Fabric — Trust Through Technology</strong><br>
  <em>Maintaining the Chain of Custody in the Digital Age</em>
</p>
<<<<<<< HEAD
=======

>>>>>>> 0d67fcf3450be0d65e278f27f3d7e84f30350c0b
