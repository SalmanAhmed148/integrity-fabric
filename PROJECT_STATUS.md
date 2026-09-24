# Integrity Fabric — Project Status

Last updated: September 2026. Comprehensive status report incorporating Need-to-Know evidence access control, Chief voluntary resignation and blacklisting, on-chain Guardian quorum rotation, courtroom-ready docketing, and the verified live installation of `chief_sahal`.

---

## Current Architecture

* **Blockchain Network:** 3-node private Geth v1.13.0 Clique Proof-of-Authority (PoA) network (`police-node`, `forensic-node`, `court-node`), mining blocks with independent validator signing keys.


* **Decentralized Storage:** IPFS Kubo v0.22.0 nodes running in a private swarm with shared `swarm.key` isolation.


* **Evidence Confidentiality & Integrity:** Authenticated AES-256-GCM symmetric encryption at rest prior to IPFS pinning (`crypto_utils.py`); immutable on-chain SHA-256 integrity hash calculated strictly over plaintext bits (`hasher.py`).


* **Smart Contract Layer (`contracts/ForensicRegistry.sol`):**
* Two-step custody transfer handshake (`initiateCustodyTransfer`, `acceptCustodyTransfer`, `rejectCustodyTransfer`, `cancelCustodyTransfer`).


* Procedural legitimacy vs. technical integrity separation via four-state `LegalStatus` (`Active`, `SubmittedToCourt`, `LegallySuppressed`, `CaseClosed`).


* Attributable dispute and judicial fraud flagging (`flagEvidence`, `getFlags`).


* Tripartite constitutional governance: Department Admins (`Police`, `ForensicLab`) and Chief Justice acting as on-chain Guardians.


* Fixed Byzantine fault-tolerant emergency succession quorum: `GUARDIAN_APPROVAL_THRESHOLD = 2` out of 3 Guardians.


* Executive rotation mechanisms: Voluntary Chief abdication (`transferChief`) and forced Guardian quorum rotation (`proposeChiefRotation`, `approveChiefRotation`, `cancelChiefRotationProposal`).




* **Application & Access Control Layer (`app/web/`):** Flask web portal with per-user Web3 keystore signing (`get_connector_for_user`), granular capabilities detection (`get_capabilities`), and zero chain-state caching in SQLite (`portal_users.db`).



---

## Completed & Verified Milestones

### 1. Granular Access Control & Scoped "Need-to-Know" Visibility

* **Evidence Scoping in `app/web/routes.py`:** Access to `/evidence` and individual exhibits is strictly restricted. Department Admins, Investigators, and Trial Judges only view evidence records where they are the original uploader, the current custodian, a designated recipient of a pending transfer, or an explicit party in the historical custody log.


* **Executive Oversight:** Unrestricted global visibility across all case exhibits is scoped exclusively to the reigning on-chain Chief and Chief Justice (`is_privileged = caps.get('is_chief') or caps.get('is_chief_justice')`).


* **Judicial Custody Gating:** Trial judges cannot enter dispositive suppression rulings or close cases unless formal evidence custody has been transferred directly to the court chambers.



### 2. Courtroom Docketing & Evidentiary Dossier

* **Case Dossier View (`/case/<case_id>`):** Aggregated judicial reporting compiling all exhibits, status breakdowns, and a unified reverse-chronological custody/flagging timeline.


* **Court-Ready Print Layout:** Clean CSS `@media print` layout rendering A4-formatted audit reports complete with verification QR spaces and a 3-officer physical attestation signature block.


* **MIME-Aware Artifact Downloads (`/evidence/<id>/download`):** Magic-byte stream inspection automatically detects decrypted binary signatures to deliver correct file extensions (`.pdf`, `.png`, `.jpg`, `.pcap`, `.zip`, `.txt`).



### 3. Chief Voluntary Resignation & Permanent Decommissioning

* **On-Chain Relinquishment:** Implemented `/admin/resign-chief` in `app/web/admin.py`, executing `connector.transfer_chief()` to transfer contract ownership to an authorized, whitelisted judicial successor.


* **Irreversible Address Blacklisting:** Resigning addresses are permanently appended to `data/blacklisted_addresses.json`. Any future attempt to re-register or whitelist that address triggers a hard security prohibition in `admin.py`.


* **Account Revocation:** The stepping-down Chief's database record is marked inactive (`is_active = False`), and their active web session is immediately destroyed.



### 4. Live Emergency Guardian Quorum Rotation (Verified Live)

* **On-Chain Guardian Enrollment:** Successfully promoted active Department Admins (`ahmed_admin`, `faizan_admin`) and the Chief Justice (`0x626D08...`) to registered on-chain Guardians via live transactions mined on the PoA network.


* **Execution of Forced Succession:**
1. Guardian 1 (`ahmed_admin`) initiated `propose_chief_rotation` nominating `chief_sahal` (`0xAe657040b0634A20794c92B2e71A34580e82A632`).


2. Guardian 2 (`faizan_admin`) executed `approve_chief_rotation` via the Web GUI.


3. The contract automatically reached the 2-of-3 threshold (`GUARDIAN_APPROVAL_THRESHOLD = 2`) and triggered internal execution.




* **Deposition Verification:**
* `chief_sahal` was installed as the active on-chain Chief (`contract.functions.chief().call()`).


* Former Chief (`chief` / Salman) was automatically de-whitelisted by the contract (`isWhitelisted = false`), instantly denying login access at the authentication gate (`Access Denied: Your on-chain investigator status is suspended or revoked`).





---

## Identified Defects & Immediate Refinement Queue

1. **Scope Resignation Card in Template (`app/web/templates/admin_panel.html`):**
* *Issue:* The "Voluntary Resignation & Succession" card currently renders for Department Admins.


* *Fix:* Enclose the card markup inside a Jinja capability gate (`{% if caps.is_chief %} ... {% endif %}`).




2. **Chief Justice Access to Guardian Governance:**
* *Issue:* `app/web/admin.py` restricts panel entry using `if not (caps['is_chief'] or caps['admin_department'])`. Because the Chief Justice is judicial rather than departmental (`admin_department = None`), they are locked out of `/admin/` and cannot cast Guardian votes in the GUI.


* *Fix:* Expand access gating to include `caps.get('is_guardian')` or `caps.get('is_chief_justice')`, rendering a dedicated Guardian Quorum voting card for judicial authorities.




3. **Dynamic State-Aware Guardian Governance Card:**
* *Issue:* `approveChiefRotation()` requires no parameters because it votes for the pending candidate address stored in the contract state. Currently, the GUI does not display who the pending candidate is or how many votes have been cast, requiring guardians to vote without context.


* *Fix:* Query `connector.get_chief_proposal_status()` during panel rendering. If `is_active` is True, display the proposed candidate address, a progress indicator (`1 / 2 Approvals`), and conditionally show the Approve/Cancel actions.




4. **Active Motion Alert Banner:**
* *Issue:* Guardians have no visual indication that an emergency succession motion has been initiated unless they manually navigate to the bottom of the admin panel.


* *Fix:* Inject a high-visibility warning banner across portal templates whenever an on-chain proposal is active (`is_active == True`), directing authorized guardians to review and cast their vote.





---

## Remaining Roadmap

1. **Refine Guardian GUI & Notifications:** Implement the template scoping, Chief Justice access routing, and dynamic proposal status indicators in `admin_panel.html` and `admin.py`.


2. **Container Shutdown Hardening Verification:** Verify that Docker `SIGTERM` process trapping in `start-node.sh` cleanly flushes Geth LevelDB state to eliminate restart-induced chain reorgs (`stop_grace_period: 30s`).


3. **Suspended Department Admin Authorization Guard:** Update `ForensicRegistry.sol` to ensure departmental functions (`whitelistInvestigatorByAdmin`, etc.) explicitly check `isWhitelisted[msg.sender]` to prevent suspended admins from continuing to manage rosters.


4. **Performance Benchmarking & Metrics:** Conduct formal measurements on the live 3-node cluster for thesis evaluation:
* Evidence submission latency (small images vs. large multi-megabyte binaries).


* Gas consumption across complex workflows (custody transfers, dispute flags, multi-guardian rotations).


* IPFS retrieval and client-side SHA-256 verification throughput.