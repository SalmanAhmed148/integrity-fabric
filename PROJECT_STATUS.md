# Integrity Fabric — Project Status

*Last updated: reflects the governance-layer session — two-step custody
transfer, department admin hierarchy, individual judge accounts, Chief
Justice + Guardian quorum for forced Chief rotation, suspend/reinstate,
fraud flagging, per-person auto-signing, and a confirmed-fixed
consensus-layer bug. Use this as the anchor point for thesis writing and
picking up work in future sessions.*

---

## Current architecture (confirmed working via live testing on the real 3-node network)

- **Blockchain:** 3-node private Geth v1.13.0 Clique PoA network (police,
  forensic, court), each mining with its own signing key. Nodes now
  delay mining until real peer connectivity is confirmed at startup
  (see "Critical bug fixed" below) — verified stable across repeated
  deliberate restarts.
- **Storage:** IPFS Kubo v0.22.0, one node per role, private swarm.
  Evidence files are AES-256-GCM encrypted before upload; the on-chain
  hash always covers the original plaintext.
- **Smart contract:** `ForensicRegistry.sol` — now includes the full
  governance layer described below. Compiles clean under solc 0.8.19
  with `optimize=True, optimize_runs=1` — **this exact optimizer
  setting is required**; `runs=200` produces bytecode over the
  24576-byte EIP-170 limit and deployment will fail with "max code
  size exceeded."
- **Backend:** `cli.py` / `deploy.py` / `orchestrator.py` /
  `connector.py` — every signing command resolves identity via a
  priority chain: explicit `--private-key` → `LOCAL_KEYSTORE_DIR` (a
  person's own machine identity) → `NODE_ROLE` (infrastructure node's
  own identity) → Chief keystore fallback. Every command prints
  `Signing as: ...` so nobody signs as the wrong identity unknowingly.

---

## Feature layer added and live-verified this session

### Two-step custody transfer handshake
Replaces the old one-sided `transferCustody()`. Sender calls
`initiateCustodyTransfer()` (custody does NOT move yet, status becomes
`TransferPending`); recipient calls `acceptCustodyTransfer()` (this is
the only place custody actually moves) or `rejectCustodyTransfer()`;
sender can `cancelCustodyTransfer()` before the recipient acts.
`getEvidence()`'s 8-field return shape is unchanged, so existing
Python parsing by index position was never broken.

### Department Admin hierarchy
Chief appoints exactly one admin per department (`Police`,
`ForensicLab`) via `appointDepartmentAdmin()`. Each admin can
whitelist/remove/suspend/reinstate investigators **only within their
own department** — `whitelistInvestigatorByAdmin()`,
`removeInvestigatorByAdmin()`, `suspendInvestigatorByAdmin()`,
`reinstateInvestigatorByAdmin()`. Cross-department isolation
confirmed live: a Forensic Lab admin's attempt to remove a Police
investigator correctly reverts with `"Not in your department"`. This
shrinks the Chief key's blast radius — a stolen admin key can only
affect that one department's roster.

### Individual judge accounts
`whitelistJudge()`/`removeJudge()` — replaces the old single shared
`courtAddress`. Every `updateLegalStatus()` call is now attributable
to one specific judge's own account, not an anonymous shared key.

### Chief Justice + Guardian quorum (forced Chief rotation)
Answers "what if the Chief is compromised or corrupt and won't step
aside?" — `transferChief()` alone can't solve this, since it's
`onlyChief`. The new mechanism:
- Chief appoints exactly one **Chief Justice** (`appointChiefJustice()`)
  — must already be a whitelisted judge.
- Chief adds **Guardians** via `addGuardian()` — restricted **on-chain**
  to Department Admins or the Chief Justice only. An ordinary judge or
  investigator is rejected; the Chief cannot add themselves as a
  guardian over themselves. Both restrictions confirmed live.
- Any Guardian calls `proposeChiefRotation(newChief)` (auto-approves
  their own vote); other Guardians call `approveChiefRotation()`.
  At `GUARDIAN_APPROVAL_THRESHOLD` (currently 2-of-3) distinct
  approvals, the rotation **executes automatically in the same
  transaction** — no separate execute step, no cooperation from the
  sitting Chief required or possible.
- **Live-tested end to end**: proposed by Police Admin, approved by
  Forensic Lab Admin, Chief rotated with zero signatures from the old
  Chief anywhere in the sequence. Old Chief instantly and completely
  lost all privileges the moment the 2nd approval landed.
- `cancelChiefRotationProposal()` lets any single guardian back out
  before quorum. `getChiefProposalStatus()` shows live proposal state.

### Suspend / Reinstate
`suspendInvestigator()`/`reinstateInvestigator()` (Chief-level) and
`suspendInvestigatorByAdmin()`/`reinstateInvestigatorByAdmin()`
(department-scoped), plus `suspendJudge()`/`reinstateJudge()`.
Functionally similar to remove+re-whitelist, but reinstate does **not**
require re-supplying name/role/badge/department — the record was never
erased, only the whitelist flag toggled. Live-verified round trip:
details preserved exactly across suspend → reinstate.

### Evidence dispute flagging
`flagEvidence(evidenceId, reason)` — callable by any whitelisted
investigator, judge, or the Chief. Purely additive: confirmed live that
flagging does **not** alter the file hash, IPFS CID, custody, or legal
status. Exists specifically to give a permanent, attributable way to
dispute evidence that may have been submitted via a since-compromised
account — the Chief can stop future abuse by removing that account, but
can't erase what was already submitted; flagging is the honest
alternative.

### `fund` command
New accounts (freshly generated keystores) start at 0 ETH and cannot
pay gas for their own first transaction — only the genesis-allocated
addresses (Chief/Police/Forensic/Court) start funded. `cli.py fund
--address <addr> --amount <ETH>` sends a plain value transfer from
whichever signer is active; `whitelist --fund <ETH>` combines
whitelisting and funding into one step. This was a real onboarding gap
discovered live this session, not something obvious in advance.

### Revert-reason surfacing
Every failed transaction previously just printed "Transaction failed"
with no explanation. `connector.py` now replays a failed transaction as
a read-only `eth_call` against the pre-revert block state, decoding the
actual Solidity `require()` message (e.g. `"Not in your department"`).
All 15 failure points in `cli.py` now show the real reason.

### `get-investigator` command
`cli.py get-investigator --address <addr>` — one-shot lookup of
whitelist status, department, department-admin-of, judge status, and
ETH balance, pulled directly from on-chain state rather than inferred
from transaction outcomes.

---

## Critical bug found and fixed this session: consensus-layer state loss on restart

**Symptom:** whitelist/fund/appoint transactions that had succeeded and
been confirmed would sometimes vanish entirely after a
`docker-compose up -d` or restart — not just the contract, but
unrelated plain ETH transfers too.

**Root cause:** every node passed `--mine` at container boot, before it
had any peers. During the ~30-60s window while peer reconnection was
still in progress, each node could mine blocks completely alone under
Clique PoA rules. When nodes reconnected, Clique kept whichever fork
was canonical and silently discarded the rest — along with every
transaction that only existed on the losing side. This was **not** a
storage bug — bind-mounted `geth-data/` was never wiped; it was
correctly rewritten to match a different, but equally valid, canonical
history, which is normal Ethereum client behavior in a genuine fork.

**Fix:** `start-node.sh` no longer passes `--mine` at boot. Nodes start
unlocked but idle, wait for confirmed peer connectivity (`admin_peers`
polling), and only then call `miner_start` via RPC. Also fixed a
version-specific bug in that fix itself: geth v1.13.0's `miner_start`
takes **zero parameters**, not `[1]` (the old "thread count" argument
was removed in this version) — the original attempt was silently
failing because the RPC error was piped to `/dev/null`. The script now
explicitly verifies `eth_mining` is `true` after calling `miner_start`
and logs loudly if it isn't.

**Verified:** deployed a contract, then deliberately ran
`docker-compose restart`, confirmed peer counts back to 2/2/2 and
`eth.mining` back to `true` on all three nodes, and confirmed the same
contract address, same Chief, `Evidence Count: 0` survived intact.
Repeated successfully across multiple sessions since.

---

## Other fixes this session

- **`deploy.py` optimizer setting**: must be `optimize_runs=1`, not
  `200` — confirmed via direct byte-count testing that `runs=200`
  produces 24665 bytes of runtime code (89 bytes over the EIP-170
  limit) for this contract, while `runs=1` compiles clean with zero
  size warning. `deploy_contract()` now also explicitly checks
  `receipt['status']` and raises a clear error on revert, instead of
  the old behavior of reporting "deployed successfully" regardless of
  whether the transaction actually succeeded on-chain.
- **hexbytes prefix bug**: `Account.decrypt()`'s returned bytes'
  `.hex()` method already includes a `0x` prefix on `hexbytes >= 1.0`,
  unlike stdlib `bytes.hex()`. Blindly prepending `'0x' +` produced a
  broken `0x0x...` key, silently breaking every keystore-based signing
  path. Fixed in both `connector.py` and `deploy.py` with a
  prefix-tolerant check.
- **`fund_account()` EIP-155 rejection**: the manually-built plain ETH
  transfer transaction was missing `chainId`, which geth requires for
  replay-protected transactions. Fixed and verified with a real signed
  transfer moving actual balance.
- **Stale proposal-status read**: `get_chief_proposal_status()` queried
  immediately after a threshold-reaching approval could read a
  snapshot from just before the block that executed the rotation,
  showing a misleading "still pending" message even though the
  rotation had genuinely executed. Fixed by pinning the post-approval
  read to the exact block number the approval was mined in. Verified
  fixed on a live re-run.
- **Require-string bytecode bloat**: the redundant `"ForensicRegistry: "`
  prefix on every revert message (66 occurrences) was trimmed
  contract-wide to help fit under EIP-170 after the guardian/suspend
  feature additions pushed the contract size up again.

---

## Known open items / not yet done

- Web dashboard (Flask + React or similar) — not started, explicitly
  the final-stage deliverable per the team's own plan.
- `submitAnalysisReport()` for the forensic lab role (non-custody
  report submission) — not started.
- CASE-compliant JSON-LD metadata / PDF audit report generation — not
  started.
- Evidence-key-splitting or per-custodian IPFS access revocation — NOT
  planned; identified as a real, deliberate limitation (custody/legal
  status are audit records, not access-control mechanisms; the shared
  `EVIDENCE_ENCRYPTION_KEY` decrypts any evidence for any whitelisted
  party regardless of current custodian).
- `demo.sh` has not been re-tested against the new contract's changed
  function names (`transferCustody` → `initiateCustodyTransfer` +
  `acceptCustodyTransfer`) — will need updating before the next full
  demo run.

---

## Workflow reminder: how files actually get applied

Claude (this assistant) has **no access to the actual project
directory** on the user's machine. Every file Claude creates or edits
exists only in Claude's own sandboxed workspace. To apply any change,
the user must manually copy files (via `cp` commands or the desktop
GUI) into `~/Documents/integrity-fabric/` (and the correct
subdirectory — `app/backend/` for Python backend modules,
`contracts/` for the Solidity file). Nothing syncs automatically in
either direction.
