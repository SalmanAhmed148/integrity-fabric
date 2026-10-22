# Integrity Fabric - Final Project Status
## Chain of Custody Registry for Digital Forensics

**Institution:** Mehran University of Engineering & Technology, Jamshoro  
**Project Type:** Final Year Project (FYP)  
**Status:** ✅ COMPLETE - All Objectives Achieved  
**Date:** September 26, 2026

---

## Executive Summary

Integrity Fabric is a blockchain-based chain of custody system for digital forensic evidence. It ensures immutable, auditable, and legally admissible tracking of evidence from collection through court proceedings. The system implements institutional-grade security, role-based access control, and standardized metadata export for court submission.

---

## Core Features Implemented

### 1. Evidence Management

| Feature | Status | Description |
|---------|--------|-------------|
| Evidence Submission | ✅ | SHA-256 hash + IPFS CID recorded on-chain |
| File Encryption | ✅ | AES-256-GCM encryption before IPFS storage |
| Hash Verification | ✅ | Public verification page (no login required) |
| File Download | ✅ | Decrypt and download with original file extension |
| File Type Detection | ✅ | 15+ formats (PDF, PNG, JPG, MP4, MP3, DOCX, etc.) |

### 2. Chain of Custody

| Feature | Status | Description |
|---------|--------|-------------|
| Two-Step Transfer | ✅ | Initiate → Accept/Reject handshake |
| Custody History | ✅ | Immutable record of all transfers |
| Transfer Reasons | ✅ | Required reason for each transfer |
| Emergency Transfer | ✅ | Chief/Admin can transfer from suspended users |
| Pending Transfers | ✅ | Visible to both sender and recipient |

### 3. Role-Based Access Control

| Role | Submit Evidence | Take Custody | Issue Rulings | Dispute Flags | Admin Panel |
|------|-----------------|--------------|---------------|---------------|-------------|
| **Chief** | ❌ No | Optional | ❌ No | ✅ Operational | ✅ Full |
| **Chief Justice** | ❌ No | ❌ No | ❌ No | ✅ Legal | ✅ Guardian |
| **Registrar** | ❌ No | ✅ Yes | ✅ Yes | ❌ No | ❌ No |
| **Dept Admin** | ❌ No | ❌ No | ❌ No | ❌ No | ✅ Department |
| **Detective** | ✅ Yes | ✅ Yes | ❌ No | ❌ No | ❌ No |
| **Analyst** | ❌ No | ✅ Yes | ❌ No | ❌ No | ❌ No |

### 4. Forensic Analysis

| Feature | Status | Description |
|---------|--------|-------------|
| Analysis Reports | ✅ | Findings + IPFS CID stored on-chain |
| Report Download | ✅ | Decrypt and download full report |
| Department Restriction | ✅ | Only ForensicLab can submit |
| Custody Required | ✅ | Analyst must have custody to submit |
| Smart Routing | ✅ | Returns to sending detective, not original uploader |

### 5. Judicial Workflow

| Feature | Status | Description |
|---------|--------|-------------|
| Court Docketing | ✅ | Registrar confirms receipt (SubmittedToCourt) |
| Ruling Recording | ✅ | Registrar records judge's offline decision |
| Docketing Required | ✅ | Must docket before ruling |
| Legal Statuses | ✅ | Active → SubmittedToCourt → Suppressed/Closed |
| Auto-Flag on Ruling | ✅ | Ruling automatically creates flag entry |

### 6. Dispute Mechanism

| Feature | Status | Description |
|---------|--------|-------------|
| Chief Disputes | ✅ | Operational/procedural grounds |
| Chief Justice Disputes | ✅ | Legal/constitutional grounds |
| Flag Without Custody | ✅ | Both can dispute without custody |
| Immutable Record | ✅ | Disputes permanently on-chain |

### 7. User Management

| Feature | Status | Description |
|---------|--------|-------------|
| Whitelist Investigator | ✅ | Chief or Dept Admin (department-restricted) |
| Whitelist Judge | ✅ | Chief only |
| Appoint Chief Justice | ✅ | Chief only, must be judge |
| Suspend/Reinstate | ✅ | With automatic custody reassignment |
| Department Isolation | ✅ | Admins can only manage own department |
| Password Reset | ✅ | Admin-approved with temp password |

### 8. Chief Succession

| Feature | Status | Description |
|---------|--------|-------------|
| Voluntary Resignation | ✅ | Transfer to successor + auto-blacklist |
| Guardian Quorum | ✅ | 2-of-3 forced rotation |
| Auto-Funding | ✅ | New Chief gets 100 ETH from node faucet |
| Chief Faucet | ✅ | Chief can self-fund from node (1000 ETH max) |
| Blacklist Enforcement | ✅ | Resigned Chief cannot be re-registered |

### 9. Security Features

| Feature | Status | Description |
|---------|--------|-------------|
| Per-User Signing | ✅ | Each action signed with user's own key |
| Keystore Encryption | ✅ | V3 encrypted keystores with passphrase |
| Session Security | ✅ | Flask-Login with forced password change |
| Suspension Handling | ✅ | Suspended users cannot login or act |
| Emergency Custody | ✅ | Prevents orphaned evidence on suspension |
| Chief Justice Restriction | ✅ | Cannot receive custody (supervisory only) |

---

## Metadata Export Standards

### 1. Evidence-Level JSON-LD

**Route:** `/evidence/<id>/export/jsonld`

**Features:**
- W3C JSON-LD format
- NIEM-inspired legal evidence schema
- Complete custody chain
- Forensic analysis linkage
- Blockchain provenance
- Digital signature (SHA-256)
- ISO 8601 timestamps

**Use Case:** Digital court submission, interoperability with other systems

### 2. Evidence-Level PDF

**Route:** `/evidence/<id>/export/pdf`

**Features:**
- Professional court document styling
- Official letterhead
- Digital signature block
- Physical attestation section (if printed)
- Chain of custody table
- QR code placeholder (links to /verify/<id>)
- Page numbers and footer

**Use Case:** Printed court document, physical evidence submission

### 3. Case-Level JSON-LD

**Route:** `/case/<case_id>/export/jsonld`

**Features:**
- Complete case metadata
- All evidence summaries
- Case statistics
- Blockchain provenance

**Use Case:** Case-level digital submission, audit records

### 4. Case Dossier PDF (Existing)

**Route:** `/case/<case_id>`

**Features:**
- Visual case summary
- Statistics dashboard
- Master timeline
- Print-friendly layout

**Use Case:** Human-readable case overview

---

## Technical Architecture

### Blockchain Layer

| Component | Technology | Purpose |
|-----------|------------|---------|
| Blockchain | Ethereum (Geth) | Immutable evidence registry |
| Consensus | Clique PoA | Fast, institutional-friendly |
| Chain ID | 1337 | Private network |
| Smart Contract | Solidity 0.8.19 | ForensicRegistry |
| Contract Size | 23,158 bytes | Under 24KB limit |

### Storage Layer

| Component | Technology | Purpose |
|-----------|------------|---------|
| Distributed Storage | IPFS | Evidence file storage |
| Encryption | AES-256-GCM | File encryption at rest |
| Hashing | SHA-256 | Integrity verification |
| File Detection | Magic Bytes | Original extension preservation |

### Application Layer

| Component | Technology | Purpose |
|-----------|------------|---------|
| Backend | Python 3.11 | Business logic |
| Web Framework | Flask | Portal application |
| Blockchain Lib | Web3.py | Contract interaction |
| PDF Generation | WeasyPrint | Court document export |
| Database | SQLite | User management |

### Network Architecture

| Node | Purpose | RPC Port | IPFS Port |
|------|---------|----------|-----------|
| Police Node | Law enforcement | 8545 | 5001 |
| Forensic Node | Lab analysis | 8546 | 5002 |
| Court Node | Judicial | 8547 | 5003 |

---

## Smart Contract Functions

### Evidence Management

```solidity
addEvidence(caseId, fileHash, ipfsCID)
getEvidence(evidenceId)
verifyEvidenceHash(evidenceId, fileHash)
updateEvidenceStatus(evidenceId, newStatus)
```

### Custody Transfer

```solidity
initiateCustodyTransfer(evidenceId, to, reason)
acceptCustodyTransfer(evidenceId)
rejectCustodyTransfer(evidenceId)
cancelCustodyTransfer(evidenceId)
getPendingTransfer(evidenceId)
getCustodyHistory(evidenceId)
emergencyTransferCustody(evidenceId, newCustodian, reason)  // NEW
getEvidenceByCustodian(custodian)  // NEW
```

### Forensic Analysis

```solidity
submitAnalysisReport(evidenceId, reportCID, findings)
getAnalysisReports(evidenceId)
```

### Legal Status

```solidity
updateLegalStatus(evidenceId, newStatus)
getLegalStatus(evidenceId)
flagEvidence(evidenceId, reason)
getFlags(evidenceId)
```

### User Management

```solidity
whitelistInvestigator(address, name, role, badgeId)
whitelistInvestigatorWithDepartment(address, name, role, badgeId, dept)
whitelistInvestigatorByAdmin(address, name, role, badgeId)
removeInvestigator(address)
removeInvestigatorByAdmin(address)
suspendInvestigator(address)
reinstateInvestigator(address)
suspendInvestigatorByAdmin(address)
reinstateInvestigatorByAdmin(address)
```

### Judge Management

```solidity
whitelistJudge(address, name)
removeJudge(address)
suspendJudge(address)
reinstateJudge(address)
appointChiefJustice(judge)
```

### Department Admin

```solidity
appointDepartmentAdmin(admin, department)
revokeDepartmentAdmin(admin)
```

### Guardian Quorum

```solidity
addGuardian(guardian)
removeGuardian(guardian)
proposeChiefRotation(newChief)
approveChiefRotation()
cancelChiefRotationProposal()
getChiefProposalStatus()
```

### Chief Management

```solidity
transferChief(newChief)
```

---

## Error Handling

### Human-Readable Error Messages

| Error Code | Message |
|------------|---------|
| 0x0b4cd9f | Not Current Custodian |
| 0x2c4ec8d5 | Invalid Ethereum Address |
| 0x8f4eb5d | Transfer Already Pending |
| 0x6c9c2b8a | Evidence Not Active |
| 0x5e88d9e1 | Unauthorized Role |
| 0x3f8b7a2c | Custody Verification Failed |
| 0xf0b4cd9f | Wrong Department |
| 0xd80cde48 | Only Custodian Can Transfer |

### Error Mapper

All blockchain errors are mapped to human-readable messages with:
- **Title:** Brief error category
- **Message:** Detailed explanation
- **Suggestion:** How to resolve

---

## Access Control Matrix

### Evidence Viewing

| User Type | Access Level |
|-----------|--------------|
| Current Custodian | Full access + actions |
| Former Custodian | Read-only |
| Pending Recipient | Can view + accept/reject |
| Pending Sender | Can view + cancel |
| Chief | Global metadata inspection |
| Chief Justice | Global metadata inspection |
| Others | Access denied |

### Evidence Actions

| Action | Current Custodian | Former Custodian | Chief | Chief Justice | Registrar |
|--------|-------------------|------------------|-------|---------------|-----------|
| View Details | ✅ | ✅ | ✅ | ✅ | ✅ |
| Download | ✅ | ✅ | ✅ | ❌ | ✅ |
| Transfer | ✅ | ❌ | ❌ | ❌ | ✅ |
| Submit Analysis | ✅* | ❌ | ❌ | ❌ | ❌ |
| Flag | ✅ | ✅ | ✅ | ✅ | ✅ |
| Dispute | ❌ | ❌ | ✅ | ✅ | ❌ |
| Record Ruling | ❌ | ❌ | ❌ | ❌ | ✅** |
| Docket | ❌ | ❌ | ❌ | ❌ | ✅** |

*Must be ForensicLab department  
**Must have custody

---

## Testing Completed

### Verification Checklist

| Phase | Description | Status |
|-------|-------------|--------|
| Phase 0 | Clean slate setup | ✅ |
| Phase 1 | Chief bootstrap | ✅ |
| Phase 2 | Departmental governance | ✅ |
| Phase 3 | Rank-and-file accounts | ✅ |
| Phase 4 | Evidence submission & verification | ✅ |
| Phase 5 | Forensic analysis reports | ✅ |
| Phase 6 | Two-step custody transfer | ✅ |
| Phase 7 | Suspend/reinstate with custody transfer | ✅ |
| Phase 8 | Judicial workflow (docketing → ruling) | ✅ |
| Phase 9 | Dispute flagging | ✅ |
| Phase 10 | Guardian quorum (propose/approve/cancel) | ✅ |
| Phase 11 | Voluntary resignation & blacklist | ✅ |
| Phase 12 | Case dossier & metadata export | ✅ |

### New Features Tested

| Feature | Test Result |
|---------|-------------|
| Admin cannot submit evidence | ✅ Pass |
| Analysis routes to sending detective | ✅ Pass |
| Suspension with custody transfer | ✅ Pass |
| Chief Justice cannot receive custody | ✅ Pass |
| Docketing required before ruling | ✅ Pass |
| Chief auto-funding on succession | ✅ Pass |
| Chief self-funding from faucet | ✅ Pass |
| Guardian proposer sees Cancel only | ✅ Pass |
| JSON-LD export | ✅ Pass |
| PDF export with signature | ✅ Pass |
| Case JSON-LD export | ✅ Pass |

---

## File Structure

```
integrity-fabric/
├── app/
│   ├── backend/
│   │   ├── connector.py          # Blockchain interaction
│   │   ├── orchestrator.py       # Evidence workflow
│   │   ├── crypto_utils.py       # Encryption/decryption
│   │   ├── hasher.py             # SHA-256 hashing
│   │   ├── storage.py            # IPFS operations
│   │   └── metadata_export.py    # JSON-LD/PDF export
│   ├── web/
│   │   ├── __init__.py           # App factory
│   │   ├── auth.py               # Authentication
│   │   ├── routes.py             # Portal routes
│   │   ├── admin.py              # Admin panel
│   │   ├── models.py             # Database models
│   │   ├── utils.py              # Helper functions
│   │   └── templates/
│   │       ├── base.html
│   │       ├── dashboard.html
│   │       ├── evidence_list.html
│   │       ├── evidence_detail.html
│   │       ├── analysis_form.html
│   │       ├── submit_evidence.html
│   │       ├── case_report.html
│   │       ├── admin_panel.html
│   │       ├── login.html
│   │       ├── public_verify.html
│   │       └── ...
│   └── contracts/
│       └── ForensicRegistry.sol  # Smart contract
├── contracts/
│   └── ForensicRegistry_abi.json
├── geth-data/                    # Blockchain data
├── ipfs-data/                    # IPFS data
├── personal-keystores/           # User keystores
├── evidence/                     # Uploaded evidence
├── retrieved/                    # Downloaded evidence
├── cli.py                        # Command-line interface
├── deploy.py                     # Contract deployment
├── run_portal.py                 # Portal entry point
├── create_portal_user.py         # User creation
├── docker-compose.yml            # Docker setup
├── setup_network.sh              # Network initialization
└── requirements.txt              # Python dependencies
```

---

## API Endpoints

### Public Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET/POST | `/verify` | Public evidence verification |
| GET/POST | `/login` | User login |
| GET/POST | `/forgot-password` | Password reset request |

### Authenticated Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | Dashboard |
| GET | `/evidence` | Evidence list |
| GET | `/evidence/<id>` | Evidence detail |
| GET/POST | `/evidence/submit` | Submit evidence |
| POST | `/evidence/<id>/transfer` | Initiate transfer |
| POST | `/evidence/<id>/accept` | Accept transfer |
| POST | `/evidence/<id>/reject` | Reject transfer |
| POST | `/evidence/<id>/cancel` | Cancel transfer |
| POST | `/evidence/<id>/flag` | Flag evidence |
| POST | `/evidence/<id>/dispute` | Dispute flag |
| GET/POST | `/evidence/<id>/analysis` | Submit analysis |
| GET | `/evidence/<id>/download` | Download evidence |
| GET | `/evidence/<id>/export/jsonld` | Export JSON-LD |
| GET | `/evidence/<id>/export/pdf` | Export PDF |
| GET | `/case/<case_id>` | Case dossier |
| GET | `/case/<case_id>/export/jsonld` | Export case JSON-LD |
| POST | `/evidence/<id>/legal-status` | Update legal status |

### Admin Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/admin` | Admin panel |
| POST | `/admin/whitelist` | Whitelist investigator |
| POST | `/admin/suspend` | Suspend investigator |
| POST | `/admin/reinstate` | Reinstate investigator |
| POST | `/admin/appoint-admin` | Appoint dept admin |
| POST | `/admin/fund` | Fund account |
| POST | `/admin/fund-self` | Chief self-funding |
| POST | `/admin/whitelist-judge` | Whitelist judge |
| POST | `/admin/appoint-chief-justice` | Appoint Chief Justice |
| POST | `/admin/guardian/propose` | Propose Chief rotation |
| POST | `/admin/guardian/approve` | Approve rotation |
| POST | `/admin/guardian/cancel` | Cancel rotation |
| POST | `/admin/resign-chief` | Voluntary resignation |

---

## Configuration

### Environment Variables (.env)

```bash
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

## Performance Metrics

| Metric | Value |
|--------|-------|
| Block Time | 5 seconds |
| Gas Limit | 30,000,000 |
| Contract Size | 23,158 bytes |
| Evidence Upload | ~2-5 seconds |
| Custody Transfer | ~5-10 seconds |
| PDF Generation | ~1-2 seconds |
| JSON-LD Export | <1 second |

---

## Security Audit

### Strengths

1. **Immutable Records:** All actions permanently on blockchain
2. **Cryptographic Integrity:** SHA-256 hashes verify evidence
3. **Encryption at Rest:** AES-256-GCM for stored files
4. **Access Control:** Role-based with custody verification
5. **Audit Trail:** Complete history of all actions
6. **Separation of Duties:** No single point of control
7. **Emergency Procedures:** Custody transfer on suspension
8. **Digital Signatures:** Cryptographic proof of custody

### Institutional Compliance

| Standard | Compliance |
|----------|------------|
| ISO/IEC 27037 | ✅ Digital evidence handling |
| Chain of Custody | ✅ Complete audit trail |
| Legal Admissibility | ✅ Immutable records + signatures |
| Data Protection | ✅ Encryption + access control |
| Audit Requirements | ✅ Complete transaction history |

---

## Future Enhancements (Post-FYP)

### Potential Improvements

1. **Multi-Signature Support:** Require multiple approvals for critical actions
2. **Time-Locked Transfers:** Delay custody transfers for review period
3. **Evidence Retention Policies:** Automatic archival after case closure
4. **Integration:** Connect with existing police/court systems
5. **Mobile App:** Field evidence collection via mobile devices
6. **Advanced Analytics:** AI-powered evidence analysis
7. **Zero-Knowledge Proofs:** Verify without revealing evidence content
8. **Cross-Chain Support:** Interoperability with other blockchains

---

## Conclusion

Integrity Fabric successfully demonstrates:

✅ **Technical Excellence:** Blockchain, IPFS, encryption, smart contracts  
✅ **Legal Compliance:** Chain of custody, audit trail, digital signatures  
✅ **Institutional Realism:** Role-based access, court workflows  
✅ **Security:** Immutable records, encryption, access control  
✅ **Usability:** Web portal, human-readable errors, professional reports  
✅ **Interoperability:** JSON-LD export, standardized metadata  
✅ **Completeness:** Full evidence lifecycle from collection to court  

**The project is ready for FYP submission and demonstration.**

---

**Document Version:** 1.0  
**Last Updated:** September 26, 2026  
**Author:** Integrity Fabric Team  
**Status:** FINAL
