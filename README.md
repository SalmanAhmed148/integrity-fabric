# Integrity Fabric

## Immutable Chain of Custody for Digital Forensics

[![Version](https://img.shields.io/badge/version-2.0.0-blue.svg)](https://github.com/yourusername/integrity-fabric)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Solidity](https://img.shields.io/badge/solidity-0.8.19-blue.svg)](https://soliditylang.org/)
[![Python](https://img.shields.io/badge/python-3.12-blue.svg)](https://python.org)
[![Status](https://img.shields.io/badge/status-complete-brightgreen.svg)]()

> **Final Year Project — Semesters 7 & 8 (Complete)**
> Mehran University of Engineering & Technology
> Supervisors: Engr. Saqib Hussain, Dr. Adnan Ashraf

---

## Project Overview

**Integrity Fabric** is a blockchain-based system that maintains an immutable chain of custody for digital forensic evidence. By combining Ethereum smart contracts, IPFS decentralized storage, and SHA-256 cryptographic hashing, the system provides a tamper-evident pipeline for tracking evidence from the crime scene to the courtroom.

If anyone modifies an evidence file — even by a single character — the hash changes and the system immediately detects and rejects it.

### Key Features (Semester 7 + 8)

**Core Evidence Management:**
- **Immutable Evidence Registry** — All evidence permanently recorded on blockchain
- **Cryptographic Integrity** — SHA-256 hashing creates a unique fingerprint for every file
- **Decentralized Storage** — IPFS stores files with content-addressed retrieval
- **Chain of Custody** — Complete audit trail of every evidence transfer
- **Tampering Detection** — Detects even steganographic modifications invisible to human eye

**Semester 8 Advanced Features:**
- **Web Portal** — Full Flask-based graphical interface
- **Role-Based Access Control** — Chief, Chief Justice, Registrar, Department Admins, Detectives, Analysts
- **Two-Step Custody Transfer** — Initiate → Accept/Reject handshake
- **Forensic Analysis Reports** — Analysts submit findings without taking custody
- **Judicial Workflow** — Registrar dockets evidence and records court rulings
- **Emergency Custody Transfer** — Automatic reassignment on user suspension
- **Chief Succession** — Guardian quorum and voluntary resignation with auto-funding
- **Dispute Mechanism** — Chief and Chief Justice can flag procedural/legal issues
- **Metadata Export** — JSON-LD and PDF reports for court submission
- **Password Reset** — Admin-approved temporary credentials
- **ETH Balance Display** — Real-time account funding status

---

## System Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           INTEGRITY FABRIC v2.0                             │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐                   │
│  │   Evidence   │───▶   SHA-256    │───▶   AES-256    │                   │
│  │    File      │    │    Hash      │    │  Encryption  │                   │
│  └──────────────┘    └──────────────┘    └──────┬───────┘                   │
│                                                  │                          │
│                                                  ▼                          │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐                   │
│  │    IPFS      │◀──│   Upload     │    │  Encrypted   │                   │
│  │   Storage    │    │   to IPFS    │    │    File      │                   │
│  └──────┬───────┘    └──────────────┘    └──────────────┘                   │
│         │                                                                   │
│         ▼                                                                   │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │              FORENSIC REGISTRY SMART CONTRACT                       │    │
│  │  ┌───────────────────────────────────────────────────────────────┐  │    │
│  │  │ Evidence ID │ Case ID │ Hash │ CID │ Custodian │ Legal Status │  │    │
│  │  └───────────────────────────────────────────────────────────────┘  │    │
│  │  ┌───────────────────────────────────────────────────────────────┐  │    │
│  │  │              Custody Transfer History                         │  │    │
│  │  └───────────────────────────────────────────────────────────────┘  │    │
│  │  ┌───────────────────────────────────────────────────────────────┐  │    │
│  │  │         Forensic Analysis Reports                             │  │    │
│  │  └───────────────────────────────────────────────────────────────┘  │    │
│  │  ┌───────────────────────────────────────────────────────────────┐  │    │
│  │  │         Flags & Disputes                                      │  │    │
│  │  └───────────────────────────────────────────────────────────────┘  │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                              │                                              │
│                              ▼                                              │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │              ETHEREUM BLOCKCHAIN (Geth Clique PoA)                  │    │
│  │              3 Nodes: Police │ Forensic │ Court                     │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                                                                             │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │              FLASK WEB PORTAL                                       │    │
│  │  Dashboard │ Evidence │ Admin Panel │ Public Verification           │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Technology Stack

| Component | Technology | Version |
|---|---|---|
| Blockchain Client | Geth (Go-Ethereum) | v1.13.0 |
| Consensus | Clique PoA (Proof of Authority) | - |
| Smart Contract | Solidity | 0.8.19 |
| File Storage | IPFS (Kubo) | 0.22.0 |
| Backend | Python | 3.12 |
| Blockchain Library | web3.py | ≥7.0.0 |
| IPFS Library | requests (direct HTTP API) | ≥2.31.0 |
| Encryption | cryptography (AES-256-GCM) | 41.0.7 |
| Web Framework | Flask | latest |
| PDF Generation | WeasyPrint | latest |
| Solidity Compiler | py-solc-x | 2.0.5 |
| Container | Docker + Docker Compose | latest |

---

## Role-Based Access Control

| Role | Submit Evidence | Take Custody | Issue Rulings | Dispute Flags | Admin Panel | Analysis Reports |
|------|-----------------|--------------|---------------|---------------|-------------|------------------|
| **Chief** | ❌ | Optional | ❌ | ✅ Operational | ✅ Full | ❌ |
| **Chief Justice** | ❌ | ❌ Never | ❌ | ✅ Legal | ✅ Guardian | ❌ |
| **Registrar** | ❌ | ✅ Yes | ✅ Yes | ❌ | ❌ | ❌ |
| **Police Admin** | ❌ | ❌ | ❌ | ❌ | ✅ Department | ❌ |
| **Forensic Admin** | ❌ | ❌ | ❌ | ❌ | ✅ Department | ❌ |
| **Detective** | ✅ Yes | ✅ Yes | ❌ | ❌ | ❌ | ❌ |
| **Analyst** | ❌ | ✅ Yes | ❌ | ❌ | ❌ | ✅ Yes |

### Role Descriptions

**Chief**
- System administrator with full control
- Can whitelist investigators, judges, and admins
- Can appoint Chief Justice and Department Admins
- Can dispute flags on procedural grounds
- Can resign and transfer authority to successor
- Auto-funded with 100 ETH on succession

**Chief Justice**
- Highest judicial authority (supervisory only)
- Can dispute flags on legal/constitutional grounds
- Member of Guardian quorum for Chief rotation
- **Cannot** take evidence custody or issue rulings

**Court Registrar**
- Manages evidence during court proceedings
- Dockets evidence (SubmittedToCourt status)
- Records court rulings based on judge's offline decisions
- Must have custody to perform actions

**Department Admin (Police/Forensic)**
- Manages investigators within their department
- Can whitelist, suspend, reinstate investigators
- Can request password resets for their department
- Member of Guardian quorum

**Detective**
- Collects and submits evidence
- Transfers custody to other detectives or analysts
- Cannot access admin functions

**Forensic Analyst**
- Receives evidence for analysis
- Submits analysis reports with findings
- Returns evidence to sending detective or forwards to registrar

---

## Prerequisites

### Linux (Ubuntu / Pop!_OS)

```bash
sudo apt update
sudo apt install docker.io docker-compose python3.12 python3.12-venv git -y
sudo usermod -aG docker $USER   # Re-login required
```

### Windows

- [Docker Desktop for Windows](https://www.docker.com/products/docker-desktop/)
- [Python 3.12](https://www.python.org/downloads/)
- [Git for Windows](https://git-scm.com/download/win)

---

## Setup (First Time)

### Step 1 — Clone Repository

```bash
git clone https://github.com/yourusername/integrity-fabric.git
cd integrity-fabric
```

### Step 2 — Python Virtual Environment

```bash
python3 -m venv venv
source venv/bin/activate
pip install setuptools
pip install -r requirements.txt
```

### Step 3 — Start Network

```bash
./setup_network.sh
docker-compose up -d
```

### Step 4 — Deploy Smart Contract

```bash
python deploy.py
```

### Step 5 — Create Chief Portal User

```bash
python create_portal_user.py \
  --username chief \
  --full-name "Chief Investigator" \
  --address $(grep CHIEF_ADDRESS .env | cut -d= -f2) \
  --keystore-dir ./geth-data/police/keystore \
  --passphrase-file ./keystores/passphrase.txt \
  --role "Chief"
```

### Step 6 — Start Web Portal

```bash
python run_portal.py
```

Access at: `http://127.0.0.1:5050`

---

## Daily Startup

```bash
cd integrity-fabric
docker-compose up -d
source venv/bin/activate
python run_portal.py
```

---

## CLI Commands

### System Status
```bash
python cli.py status
```

### Submit Evidence
```bash
python cli.py submit --file evidence/photo.jpg --case CASE-001
```

### Verify Evidence
```bash
python cli.py verify --id 1 --file evidence/photo.jpg
```

### Get Evidence Details
```bash
python cli.py get --id 1
```

### List Case Evidence
```bash
python cli.py list --case CASE-001
```

### Submit Analysis Report
```bash
python cli.py submit-analysis-report \
  --id 1 \
  --report-cid QmReportCID... \
  --findings "Hash verified. No tampering detected."
```

---

## Web Portal Usage

### Login
Navigate to `http://127.0.0.1:5050/login`

### Dashboard
- View network status
- Check ETH balance
- Quick actions

### Submit Evidence (Detectives only)
1. Navigate to "Submit Evidence"
2. Enter Case ID
3. Upload file
4. Submit

### Transfer Custody
1. Open evidence detail page
2. Enter recipient address
3. Provide reason
4. Initiate transfer
5. Recipient accepts/rejects

### Forensic Analysis (Analysts only)
1. Receive custody transfer
2. Open evidence detail
3. Click "Submit Analysis Report"
4. Enter findings
5. Route back to detective or forward to registrar

### Court Proceedings (Registrar only)
1. Receive evidence from detective
2. Click "Confirm & Docket Exhibit"
3. Enter docketing notes
4. Evidence status → SubmittedToCourt
5. Record ruling based on judge's decision

### Admin Panel (Chief/Admins)
- Whitelist new investigators
- Suspend/reinstate users
- Manage password resets
- Guardian governance (Chief rotation)
- Fund accounts

---

## Smart Contract — ForensicRegistry.sol

### Data Structures

**Evidence**
```solidity
struct Evidence {
    uint256 id;
    string caseId;
    string fileHash;
    string ipfsCID;
    address uploader;
    uint256 timestamp;
    string status;
    address currentCustodian;
}
```

**Investigator**
```solidity
struct Investigator {
    address account;
    string name;
    string role;
    string badgeId;
    bool isWhitelisted;
    uint256 registeredAt;
    Department department;
}
```

**CustodyTransfer**
```solidity
struct CustodyTransfer {
    uint256 evidenceId;
    address from;
    address to;
    uint256 timestamp;
    string reason;
}
```

**AnalysisReport**
```solidity
struct AnalysisReport {
    address analyst;
    string reportCID;
    string findings;
    uint256 timestamp;
}
```

### Access Control Modifiers

| Modifier | Description |
|----------|-------------|
| `onlyChief` | Only the Chief account |
| `onlyJudgeOrChief` | Judges or Chief |
| `onlyGuardian` | Guardian quorum members |
| `onlyWhitelisted` | Any whitelisted investigator |
| `onlyCustodian` | Current evidence custodian |
| `evidenceExists` | Valid evidence ID |

### Key Functions

| Function | Access | Description |
|----------|--------|-------------|
| `addEvidence()` | Whitelisted | Register evidence on chain |
| `initiateCustodyTransfer()` | Custodian | Start custody transfer |
| `acceptCustodyTransfer()` | Recipient | Accept custody |
| `rejectCustodyTransfer()` | Recipient | Reject custody |
| `cancelCustodyTransfer()` | Initiator | Cancel pending transfer |
| `emergencyTransferCustody()` | Chief/Admin | Transfer from suspended user |
| `submitAnalysisReport()` | ForensicLab | Submit analysis findings |
| `updateLegalStatus()` | Judge/Registrar | Change legal status |
| `flagEvidence()` | Various | Flag/dispute evidence |
| `whitelistInvestigator()` | Chief | Add new investigator |
| `suspendInvestigator()` | Chief/Admin | Suspend user |
| `reinstateInvestigator()` | Chief/Admin | Reinstate user |
| `transferChief()` | Chief | Transfer Chief role |
| `proposeChiefRotation()` | Guardian | Propose new Chief |
| `approveChiefRotation()` | Guardian | Approve rotation |

---

## Network Architecture

### Docker Services

| Service | Container | Ports |
|---------|-----------|-------|
| Police Node | police-node | 8545 (RPC), 5001 (IPFS) |
| Forensic Node | forensic-node | 8546 (RPC), 5002 (IPFS) |
| Court Node | court-node | 8547 (RPC), 5003 (IPFS) |

### Blockchain Configuration

- **Client**: Geth v1.13.0
- **Consensus**: Clique PoA
- **Chain ID**: 1337
- **Block Time**: 5 seconds
- **Validators**: 3 (Police, Forensic, Court)

---

## Metadata Export

### JSON-LD (Machine-Readable)

**Evidence Level:**
```bash
GET /evidence/<id>/export/jsonld
```

**Case Level:**
```bash
GET /case/<case_id>/export/jsonld
```

### PDF (Court Document)

```bash
GET /evidence/<id>/export/pdf
```

Includes:
- Digital signature
- Chain of custody
- Forensic analysis
- Physical attestation section

---

## Benchmarking

Run performance benchmarks:

```bash
python benchmark_suite.py --all --iterations 10
```

Generates:
- `benchmark_results.json` — Raw data
- `benchmark_results.png` — Visualizations

### Sample Results

| Operation | Mean Time | Gas Used |
|-----------|-----------|----------|
| addEvidence() | 4.8s | 27,250 |
| custodyTransfer() | 5.0s | 26,145 |
| SHA-256 (100MB) | 349ms | - |
| AES-256 (100MB) | 555ms | - |
| IPFS Upload (100MB) | 799ms | - |

---

## Project Structure

```
integrity-fabric/
├── app/
│   ├── backend/
│   │   ├── connector.py              # Blockchain interaction
│   │   ├── orchestrator.py           # Evidence workflow
│   │   ├── hasher.py                 # SHA-256 hashing
│   │   ├── storage.py                # IPFS operations
│   │   ├── crypto_utils.py           # Encryption/decryption
│   │   └── metadata_export.py        # JSON-LD/PDF export
│   ├── web/
│   │   ├── __init__.py               # Flask app factory
│   │   ├── auth.py                   # Authentication
│   │   ├── routes.py                 # Portal routes
│   │   ├── admin.py                  # Admin panel
│   │   ├── models.py                 # Database models
│   │   ├── utils.py                  # Helper functions
│   │   ├── static/
│   │   │   └── css/
│   │   │       └── style.css         # Institutional theme
│   │   └── templates/
│   │       ├── base.html
│   │       ├── dashboard.html
│   │       ├── login.html
│   │       ├── evidence_list.html
│   │       ├── evidence_detail.html
│   │       ├── submit_evidence.html
│   │       ├── analysis_form.html
│   │       ├── case_report.html
│   │       ├── admin_panel.html
│   │       ├── public_verify.html
│   │       └── ...
│   └── contracts/
│       └── ForensicRegistry_abi.json
├── contracts/
│   └── ForensicRegistry.sol          # Smart contract
├── geth-data/                        # Blockchain data
├── ipfs-data/                        # IPFS data
├── personal-keystores/               # User keystores
├── evidence/                         # Uploaded evidence
├── retrieved/                        # Downloaded files
├── cli.py                            # CLI entry point
├── deploy.py                         # Contract deployment
├── run_portal.py                     # Web portal entry
├── create_portal_user.py             # User creation
├── benchmark_suite.py                # Performance testing
├── setup_network.sh                  # Network initialization
├── docker-compose.yml                # Docker configuration
├── requirements.txt                  # Python dependencies
└── .env                              # Environment variables
```

---

## Environment Variables

```env
# Blockchain
CONTRACT_ADDRESS=0x...
CHIEF_ADDRESS=0x...
CHAIN_ID=1337

# Node RPC URLs
POLICE_PORTAL_RPC=http://127.0.0.1:8545
FORENSIC_PORTAL_RPC=http://127.0.0.1:8546
COURT_PORTAL_RPC=http://127.0.0.1:8547

# IPFS
POLICE_PORTAL_IPFS_HOST=127.0.0.1
POLICE_PORTAL_IPFS_PORT=5001
FORENSIC_PORTAL_IPFS_PORT=5002
COURT_PORTAL_IPFS_PORT=5003

# Encryption
EVIDENCE_ENCRYPTION_KEY=...

# Flask
FLASK_SECRET_KEY=...
PORTAL_PORT=5050
```

---

## Security Features

- **Immutable Records**: All actions permanently on blockchain
- **Cryptographic Integrity**: SHA-256 hashes verify evidence
- **Encryption at Rest**: AES-256-GCM for stored files
- **Access Control**: Role-based with custody verification
- **Audit Trail**: Complete history of all actions
- **Per-User Signing**: Each action signed with user's key
- **Department Isolation**: Admins can only manage own department
- **Emergency Procedures**: Custody transfer on suspension
- **Blacklist**: Resigned Chiefs cannot be re-registered

---

## Testing

### Verification Checklist

- [x] Chief bootstrap via terminal
- [x] Department Admin creation
- [x] Chief Justice appointment
- [x] Registrar account setup
- [x] Detective and Analyst accounts
- [x] Evidence submission and verification
- [x] Custody transfer (initiate/accept/reject)
- [x] Forensic analysis reports
- [x] Judicial workflow (docketing → ruling)
- [x] Dispute flagging
- [x] Suspend/reinstate with custody transfer
- [x] Chief resignation and guardian quorum
- [x] Password reset flow
- [x] Metadata export (JSON-LD/PDF)
- [x] Public verification page

---

## Performance Metrics

| Metric | Value |
|--------|-------|
| Block Time | 5 seconds |
| Evidence Submission | ~5 seconds |
| Custody Transfer | ~5 seconds |
| SHA-256 Throughput | 287 MB/s |
| AES-256 Throughput | 180 MB/s |
| IPFS Upload | 125 MB/s |
| Gas per Transaction | ~27,000 |

---

## Team

| Name | Role | Responsibilities |
|------|------|------------------|
| Salman | Team Lead | Docker, backend, IPFS, orchestration |
| Sahal | Blockchain Lead | Smart contract, web3.py, presentations |
| Aryan | Documentation Lead | Thesis, research, PDF reports |

**Supervisors:** Engr. Saqib Hussain, Dr. Adnan Ashraf
**Institution:** Mehran University of Engineering & Technology

---

## Project Timeline

### Semester 7 (Dec 2025 – May 2026) ✅
- Smart contract development
- Python backend modules
- CLI tool
- Docker environment
- Basic evidence workflow

### Semester 8 (Jul – Dec 2026) ✅
- Flask web portal
- Role-based access control
- Two-step custody transfer
- Forensic analysis reports
- Judicial workflow
- Emergency custody transfer
- Chief succession mechanisms
- Metadata export (JSON-LD/PDF)
- Password reset system
- UI/UX overhaul
- Comprehensive testing
- Performance benchmarking

---

## License

MIT License — see LICENSE file.

---

## Acknowledgments

- Supervisors: Engr. Saqib Hussain, Dr. Adnan Arain
- Institution: Mehran University of Engineering & Technology
- Inspired by blockchain forensics research

---

<p align="center">
  <strong>Integrity Fabric v2.0 — Complete</strong><br>
  <em>Maintaining the Chain of Custody in the Digital Age</em>
</p>
