# Integrity Fabric

**A Decentralized System for Digital Forensic Chain of Custody**

[![Solidity](https://img.shields.io/badge/Solidity-0.8.19-363636?logo=solidity)](https://soliditylang.org/)
[![Ethereum Clique PoA](https://img.shields.io/badge/Consensus-Clique%20PoA%20(Chain%20ID%201337)-3C3C3D?logo=ethereum)](https://eips.ethereum.org/EIPS/eip-225)
[![IPFS Kubo](https://img.shields.io/badge/Storage-Private%20IPFS%20Kubo%20v0.22.0-65C2CB?logo=ipfs)](https://ipfs.tech/)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python)](https://www.python.org/)
[![Standard](https://img.shields.io/badge/Compliance-ISO%2FIEC%2027037%20%7C%20FRE%20902(14)%20%7C%20CASE%2FUCO-0A66C2)](https://caseontology.org/)

**Integrity Fabric** is a private, permissioned blockchain and decentralized off-chain storage framework designed to preserve an immutable, legally admissible chain of custody for digital forensic exhibits across law enforcement agencies, forensic laboratories, and the judiciary.

Unlike conventional Digital Evidence Management Systems (DEMS) backed by mutable relational databases—or academic blockchain prototypes that rely on unilateral handovers, single-admin keys, and unencrypted public swarms—Integrity Fabric enforces reciprocal custody handshakes, client-side authenticated encryption, separation of judicial powers, and Byzantine-resilient institutional governance.

---

## Table of Contents

- [Core Architectural Innovations](#core-architectural-innovations)
- [System Architecture](#system-architecture)
- [Cryptographic Ingestion & Dual-Storage Pipeline](#cryptographic-ingestion--dual-storage-pipeline)
- [Role-Based Governance & Judicial Workflow](#role-based-governance--judicial-workflow)
- [Public Verification & Courtroom Reporting](#public-verification--courtroom-reporting)
- [Empirical Performance Benchmarks](#empirical-performance-benchmarks)
- [Network Topology & Node Specifications](#network-topology--node-specifications)
- [REST & Web3 RPC Interface Overview](#rest--web3-rpc-interface-overview)
- [Standards & Regulatory Alignment](#standards--regulatory-alignment)
- [Project Authors & Supervision](#project-authors--supervision)

---

## Core Architectural Innovations

1. **Decoupled Dual-Storage Architecture:** Separates on-chain state commitments from multi-gigabyte binary payloads. Large forensic disk images and CCTV streams are processed via an unbuffered 4,096-byte streaming SHA-256 engine ($\mathcal{O}(1)$ RAM footprint of 24–64 MB), encrypted locally with **AES-256-GCM** (`IV || Ciphertext || 16-byte Tag`), and pinned to a private **IPFS Kubo v0.22.0** swarm isolated via a 64-character pre-shared `swarm.key`.
2. **Atomic, Gas-Invariant Smart Contract (`ForensicRegistry.sol`):** Compiled with Solidity `0.8.19` (200 optimizer runs) to **23,158 bytes**—safely below the EIP-170 limit of 24,576 bytes—encapsulating evidence registration, two-step handshakes, laboratory analysis logging, judicial state transitions, and guardian succession in a single contract.
3. **Reciprocal Two-Step Custody Handshake:** Eliminates unilateral evidence dumping and contested handovers. Calling `initiateCustodyTransfer()` places an exhibit into `TransferPending`; legal custody only transfers when the nominated recipient explicitly signs `acceptCustodyTransfer()` on-chain (or rejects/cancels cleanly).
4. **Separation of Judicial Rulings & Custody:** Trial judges hold no interactive software accounts. The **Court Registrar** records physical intake (`SubmittedToCourt`) and offline bench verdicts (`LegallySuppressed`, `CaseClosed`) only after holding active on-chain custody, while the **Chief Justice** exercises non-custodial oversight via legal dispute flags.
5. **Byzantine-Resilient 2-of-3 Guardian Quorum:** Replaces single-owner (`Ownable`) administrative risk with a tripartite guardian quorum (**Police Department Admin**, **Forensic Lab Admin**, and **Chief Justice**) capable of deposing a compromised or unresponsive Chief Investigator without their cooperation. Voluntary Chief resignations permanently append the retiring address to `data/blacklisted_addresses.json`.
6. **Court-Ready Interoperability & Public Auditability:** Exports **W3C CASE / UCO JSON-LD** semantic graphs, renders certified **WeasyPrint PDF dossiers** with physical attestation lines, and exposes an unauthenticated `/verify` gateway for dual-scan integrity checks by defense counsel and independent auditors.

---

## System Architecture

Integrity Fabric is organized into three decoupled tiers spanning three independent institutional containers (**Police Department**, **Forensic Laboratory**, and **Judiciary**) over an isolated Docker bridge subnet (`172.20.0.0/16`).

![Three-Tier Architecture of Integrity Fabric](assets/architecture-three-tier.png)

* **Tier 1 — Application & Identity Layer:** Multi-role Flask web portal (Port `5050`) enforcing need-to-know registry scoping and V3 JSON Ethereum keystore signing (`personal-keystores/`).
* **Tier 2 — Integrity Bridge & Workflow Orchestrator (Python 3.12):** Coordinates chunked SHA-256 hashing (`hasher.py`), client-side AES-256-GCM encryption (`crypto_utils.py`), Web3 transaction signing (`web3.py`), and legal reporting (`metadata_export.py` & WeasyPrint).
* **Tier 3A — Decentralized Off-Chain Storage:** Private 3-node **IPFS Kubo v0.22.0** swarm isolated with a shared PSK (`swarm.key`) and recursive pinning (`pin=True`).
* **Tier 3B — Private Consensus Ledger:** 3-node **Go-Ethereum (Geth v1.13.0)** network running **Clique Proof-of-Authority (EIP-225)** on private Chain ID `1337` with a deterministic 5-second block epoch and zero transaction fees.

---

## Cryptographic Ingestion & Dual-Storage Pipeline

Raw forensic artifacts never leave the investigator's workstation in plaintext and never touch smart contract storage directly.

![End-to-End Cryptographic Evidence Ingestion and Dual-Storage Lifecycle](assets/ingestion-pipeline.png)

1. **Streamed Plaintext Digest (`hasher.py`):** Reads binary bitstreams (`rb`) in 4,096-byte chunks to compute the baseline courtroom digest ($h_{\text{plain}}$) without exhausting system memory on multi-gigabyte disk captures.
2. **Authenticated Encryption at Rest (`crypto_utils.py`):** Generates a 12-byte cryptographically random IV (`os.urandom`) and seals the payload using AES-256-GCM, producing `IV || Ciphertext || Tag` (16-byte authentication tag).
3. **Private Swarm Pinning (`storage.py`):** Uploads the ciphertext to the local Kubo daemon (`/api/v0/add`), constructing a UnixFS DAG and returning a Base58 root Content Identifier (`CID`).
4. **On-Chain Commitment (`addEvidence`):** Anchors `(caseId, fileHash, ipfsCID)` into `ForensicRegistry.sol` via a `secp256k1`-signed transaction.

### Evidence Submission Portal

![Evidence Ingestion Interface](assets/ui-submit-evidence.png)

---

## Role-Based Governance & Judicial Workflow

Permissions are enforced directly on-chain via custom Solidity modifiers (`onlyChief`, `onlyCustodian`, `onlyWhitelisted`, `onlyGuardian`, `onlyCourtRegistrar`, `onlyChiefJustice`) alongside backend session scoping.

| Institutional Role | Submit Evidence | Hold Custody | Record Rulings | Dispute Flags | Succession Vote |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Detective** | Yes | Yes | No | No | No |
| **Forensic Analyst** | No | Yes | No | No | No |
| **Court Registrar** | No | Yes | Yes | No | No |
| **Chief Investigator** | No | Optional | No | Operational | Resign Only |
| **Chief Justice** | No | **Never** | No | Legal | Yes (Guardian) |
| **Department Admin** | No | No | No | No | Yes (Guardian) |

### Two-Step Custody Handshake

When a custodian initiates a transfer (`initiateCustodyTransfer`), the exhibit enters `TransferPending` while legal responsibility remains with the sender until the designated receiver inspects physical seals and signs `acceptCustodyTransfer()`.

![Two-Step Custody Handshake Panel](assets/ui-custody-handshake.png)

### Byzantine 2-of-3 Guardian Quorum

Any two of the three institutional Guardians (**Police Admin**, **Forensic Lab Admin**, **Chief Justice**) can propose and ratify an emergency Chief Investigator rotation (`proposeChiefRotation` / `approveChiefRotation`), immediately revoking `isWhitelisted` privileges from a compromised key.

![Guardian Quorum Governance Interface](assets/ui-guardian-quorum.png)

---

## Public Verification & Courtroom Reporting

### Unauthenticated Dual-Scan Verification (`/verify`)

Defense attorneys, journalists, and trial observers can verify any exhibit without credentials by querying its numeric `Evidence ID` and optionally uploading a candidate file for local 4,096-byte SHA-256 comparison against the immutable ledger anchor.

| Authentic Bitstream Match | Tampered Artifact Detection (Single-Byte Flip) |
| :---: | :---: |
| ![Authentic Evidence Verification Match](assets/ui-public-verify-tamper-green.png) | ![Tampered Artifact Detection Alert](assets/ui-public-verify-tamper-red.png) |

Across controlled tamper-detection test cases—including single-byte stream flips, stripped PDF EXIF metadata, appended EOF null bytes on `E01` disk images, and modified encrypted IPFS blocks—the gateway achieved **0% false positives and 0% false negatives**.

### Court-Ready Chain-of-Custody Dossier & CASE JSON-LD

To bridge blockchain provenance with courtroom procedures, Integrity Fabric compiles print-ready PDF dossiers (avg. `1.42 s` generation time) containing itemized exhibits, reverse-chronological custody and judicial ruling timelines, and physical attestation signature blocks—alongside machine-readable **W3C CASE / UCO JSON-LD** exports (`< 250 ms`).

![Official Chain-of-Custody Dossier](assets/ui-case-dossier.png)

---

## Empirical Performance Benchmarks

Evaluated on an isolated physical testbed (8-core Intel Core i5, 15.49 GB RAM, Pop!_OS Linux kernel `6.9.3`, Docker Compose `v2.27`) across payloads scaling from `100 KB` up to `4,000 MB` (4 GB):

![Integrity Fabric Performance Benchmarks](assets/benchmark.png)

### Multi-Gigabyte Cryptographic & Storage Throughput

| Operation | Payload Size | Duration | Throughput | Peak RAM | Verification |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **SHA-256 Streamed Hashing** | 1,000 MB | 3.42 s | **292.29 MB/s** | 48.04 MB | Verified |
| **SHA-256 Streamed Hashing** | 2,000 MB | 7.78 s | **256.96 MB/s** | 24.64 MB | Verified |
| **SHA-256 Streamed Hashing** | 4,000 MB | 18.09 s | **221.14 MB/s** | 63.62 MB | Verified |
| **AES-256-GCM Encryption** | 1,000 MB | 4.52 s | **221.07 MB/s** | 52.18 MB | Tag Generated |
| **AES-256-GCM Decryption** | 1,000 MB | 5.20 s | **192.38 MB/s** | 54.30 MB | Auth Pass |
| **Private IPFS Upload (Pinned)** | 4,000 MB | 83.25 s | **48.05 MB/s** | 49.80 MB | Pinned |
| **Private IPFS Download** | 4,000 MB | 43.54 s | **91.86 MB/s** | 46.10 MB | Bitwise Match |

### Smart Contract Execution Latency & Gas Invariance

Because on-chain state writes store fixed-length strings (case IDs, 64-char SHA-256 hex digests, Base58 CIDs), execution gas remains deterministic and invariant across runs, while confirmation latency couples tightly to the **5-second Clique PoA block epoch**:

| Contract Method | Runs ($n$) | Mean Latency | Std Dev | Gas Consumed | Variance |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `addEvidence()` | 10 | 4,820.38 ms | 550.09 ms | **27,250 gas** | $\pm 0\%$ |
| `custodyTransfer()` | 10 | 5,000.61 ms | 39.31 ms | **26,145 gas** | $\pm 0\%$ |
| `submitAnalysisReport()` | 5 | 4,980.92 ms | 36.16 ms | **26,498 gas** | $\pm 0\%$ |
| `full_submission` (E2E) | 5 | 4,261.48 ms | 1,601.84 ms | **27,840 gas** | $\pm 1.2\%$ |

---

## Network Topology & Node Specifications

| Institution | Container Name | Docker Subnet IP | Geth JSON-RPC Port | Geth P2P Port | IPFS Kubo API Port | Role |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **Police Department** | `police-node` | `172.20.0.10` | `8545` | `30303` | `5001` | Clique Sealer & IPFS Peer |
| **Forensic Laboratory** | `forensic-node` | `172.20.0.20` | `8546` | `30304` | `5002` | Clique Sealer & IPFS Peer |
| **Judiciary (Court)** | `court-node` | `172.20.0.30` | `8547` | `30305` | `5003` | Clique Sealer & IPFS Peer |

---

## REST & Web3 RPC Interface Overview

| Endpoint | Method | Authorized Role | Description |
| :--- | :---: | :--- | :--- |
| `/evidence/submit` | `POST` | Detective | Streams SHA-256, encrypts via AES-256-GCM, pins to IPFS, and commits on-chain. |
| `/evidence/<id>/transfer` | `POST` | Current Custodian | Initiates two-step handshake (`TransferPending`). |
| `/evidence/<id>/accept` | `POST` | Designated Recipient | Signs acceptance on-chain and updates `currentCustodian`. |
| `/evidence/<id>/reject` | `POST` | Designated Recipient | Rejects handover and reverts exhibit status to `Active`. |
| `/evidence/<id>/cancel` | `POST` | Initiating Custodian | Cancels pending transfer prior to recipient signature. |
| `/evidence/<id>/analyze` | `POST` | Forensic Analyst | Commits laboratory findings and encrypted PDF report CID on-chain. |
| `/court/<id>/docket` | `POST` | Court Registrar | Dockets physical intake (`SubmittedToCourt`). |
| `/court/<id>/ruling` | `POST` | Court Registrar | Records offline rulings (`LegallySuppressed`, `CaseClosed`). |
| `/supervisory/<id>/flag` | `POST` | Chief Justice / Admin | Appends non-custodial `Legal` or `Operational` dispute flags. |
| `/governance/propose` | `POST` | Authorized Guardian | Proposes emergency Chief Investigator rotation. |
| `/governance/approve` | `POST` | Authorized Guardian | Casts second vote to execute 2-of-3 quorum succession. |
| `/evidence/<id>/export/jsonld` | `GET` | Case Stakeholders | Exports W3C CASE / UCO compliant JSON-LD provenance graph. |
| `/verify` | `POST` | **Public (Unauth)** | Performs dual-scan bitstream verification against on-chain SHA-256 digest. |

---

## Standards & Regulatory Alignment

* **ISO/IEC 27037:2012:** Guarantees repeatable bitstream acquisition, environmental provenance logging, and an unbroken judicial audit trail.
* **U.S. Federal Rules of Evidence (FRE 901 & 902(14)):** Provides self-authenticating cryptographic digests, `secp256k1` handler signatures, and certified examiner dossiers.
* **NIST SP 800-86:** Enforces strict separation across *Collection*, *Examination*, *Analysis*, and *Reporting* lifecycle stages.
* **W3C CASE / Unified Cyber Ontology (UCO):** Serializes observables, investigative actions, and blockchain provenance anchors in vendor-neutral JSON-LD.
* **UN Sustainable Development Goal 16 (Targets 16.3, 16.6, 16.10):** Promotes equal access to justice for defense counsel, non-repudiable institutional accountability, and public auditability.

---

## Project Authors & Supervision

Developed in the **Department of Cyber Security (Telecommunication Engineering)**, **Mehran University of Engineering & Technology (MUET), Jamshoro** (2026):

* **Salman Ahmed** (`22BSCYS005`) — Group Leader
* **Sahal Shaikh** (`22BSCYS009`)
* **Aryan Khatri** (`22BSCYS012`)

**Supervision:**
* **Supervisor:** Engr. Saqib Hussain
* **Co-Supervisor:** Dr. Adnan Ashraf Arain