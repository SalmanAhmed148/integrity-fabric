// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

/**
 * @title ForensicRegistry
 * @dev Smart contract for immutable chain of custody in digital forensics
 * @author Integrity Fabric Team - Mehran University
 * @notice This contract manages evidence registration and custody transfers on the blockchain
 */
contract ForensicRegistry {
    
    // ============ State Variables ============
    
    /// @notice Address of the chief investigator (contract owner)
    address public chief;

    /// @notice Counter for total evidence entries
    uint256 public evidenceCount;
    
    /// @notice Counter for total investigators
    uint256 public investigatorCount;

    /// @notice Counter for total judges
    uint256 public judgeCount;

    /**
     * @dev Department hierarchy. Chief appoints exactly one Department
     * Admin per department; that admin can then whitelist/remove ONLY
     * investigators within their own department, without needing the
     * Chief key for routine day-to-day roster changes. This shrinks the
     * blast radius of a compromised Chief key (see thesis security
     * analysis): a stolen Department Admin key can only affect that one
     * department's roster, not whitelist status network-wide, not legal
     * status, not Chief rotation.
     *
     * Prosecutors and Judges are deliberately NOT under a department
     * admin - they are few in number and whitelisted directly by the
     * Chief (via whitelistInvestigator / whitelistJudge), matching how
     * few individuals hold those roles in practice.
     */
    enum Department { None, Police, ForensicLab }

    /// @notice Maps an address to the department it administers.
    /// Department.None means "not a department admin".
    mapping(address => Department) public departmentAdminOf;

    /// @notice Maps an address to whether it is authorized to update
    /// evidence legal status. Judges hold their OWN individual accounts -
    /// there is no single shared "court" key, so every LegalStatusChanged
    /// event is attributable to a specific judge.
    mapping(address => bool) public isJudge;

    /**
     * @dev Chief Justice: a single, elevated judge who (along with the
     * Department Admins) is eligible to act as a Guardian for forced
     * Chief rotation. Deliberately NOT every judge - an ordinary judge
     * has no more business removing the Chief than an ordinary
     * investigator does. This is the highest-ranking judicial role in
     * the system and is the only judge-derived Guardian.
     */
    address public chiefJustice;

    /**
     * @dev Guardian quorum for FORCED Chief rotation - the answer to
     * "what if the Chief is compromised or acting corruptly and refuses
     * to step aside?" transferChief() alone cannot solve this: it is
     * onlyChief, so a Chief who won't cooperate cannot be removed by it.
     * This is a separate, parallel mechanism: a small set of Guardians
     * (by convention, the 2 Department Admins + the Chief Justice) can
     * jointly force a Chief rotation via GUARDIAN_APPROVAL_THRESHOLD
     * independent approvals, with NO cooperation from the current Chief
     * required or possible - the Chief is explicitly barred from being a
     * Guardian (see addGuardian), closing the obvious self-preservation
     * loophole of a corrupt Chief adding themselves to the quorum.
     *
     * This does NOT let anyone silently rewrite history: every proposal,
     * every approval, and the final execution are all permanently
     * on-chain events, attributable to specific Guardian addresses.
     */
    mapping(address => bool) public isGuardian;
    uint256 public guardianCount;
    uint256 public constant GUARDIAN_APPROVAL_THRESHOLD = 2;

    /// @notice The currently proposed new Chief under Guardian review (address(0) if none pending)
    address public proposedChief;
    /// @notice How many DISTINCT guardians have approved the CURRENT proposal
    uint256 public proposalApprovals;
    /// @notice Monotonically increasing ID for the current/most recent proposal - used
    /// to key per-proposal approvals so a new proposal automatically invalidates old
    /// approvals without needing to loop-clear a mapping (a known Solidity gas trap).
    uint256 public chiefProposalId;
    mapping(uint256 => mapping(address => bool)) private _hasApprovedProposal;

    /**
     * @dev Legal disposition of a piece of evidence, DISTINCT from the
     * `status` field on the Evidence struct (which tracks custody-related
     * state like "Active"/"Transferred"). This addresses the "Procedural
     * Legitimacy vs Technical Integrity" gap: the blockchain proves a
     * file hasn't been tampered with (technical integrity), but that is
     * separate from whether evidence is currently legally usable
     * (procedural legitimacy) - e.g. evidence can be technically intact
     * yet legally suppressed by a court ruling. This enum tracks the
     * latter, explicitly and on-chain.
     */
    enum LegalStatus { Active, SubmittedToCourt, LegallySuppressed, CaseClosed }

    /// @notice Maps evidence ID to its current legal disposition. Defaults
    /// to Active (enum zero value) for every evidence ID automatically.
    mapping(uint256 => LegalStatus) public legalStatus;
    
    // ============ Structs ============
    
    /**
     * @dev Structure to store evidence metadata
     * @param id Unique evidence identifier
     * @param caseId Case identifier this evidence belongs to
     * @param fileHash SHA-256 hash of the evidence file
     * @param ipfsCID IPFS Content Identifier for file retrieval
     * @param uploader Address of the investigator who uploaded
     * @param timestamp Block timestamp when evidence was added
     * @param status Current status: "Active", "TransferPending", "Transferred", "Archived"
     * @param currentCustodian Address currently responsible for this evidence
     *
     * NOTE: this struct's fields/order are UNCHANGED from the previous
     * version on purpose - connector.py's get_evidence() parses the
     * getEvidence() tuple by index position, so adding/reordering fields
     * here would silently break every caller. The two-step handshake
     * state lives in a separate `pendingTransfers` mapping instead.
     */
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
    
    /**
     * @dev Structure to store investigator information
     * @param account Ethereum address of the investigator
     * @param name Full name of the investigator
     * @param role Free-text role label (e.g., "Detective", "Forensic Analyst", "Prosecutor")
     * @param badgeId Official badge or ID number
     * @param isWhitelisted Whether this investigator is authorized
     * @param registeredAt Timestamp of registration
     * @param department Which department this investigator belongs to
     * (Department.None for roles like Prosecutor that sit outside the
     * two-department hierarchy)
     */
    struct Investigator {
        address account;
        string name;
        string role;
        string badgeId;
        bool isWhitelisted;
        uint256 registeredAt;
        Department department;
    }
    
    /**
     * @dev Structure to store custody transfer history (completed transfers only)
     * @param evidenceId ID of the evidence being transferred
     * @param from Address transferring custody
     * @param to Address receiving custody
     * @param timestamp When the transfer was ACCEPTED (not when initiated)
     * @param reason Reason for transfer
     */
    struct CustodyTransfer {
        uint256 evidenceId;
        address from;
        address to;
        uint256 timestamp;
        string reason;
    }

    /**
     * @dev Structure to store an in-flight (not yet accepted/rejected)
     * custody transfer for a piece of evidence. Only one pending transfer
     * can exist per evidence item at a time.
     * @param from Current custodian who initiated the transfer
     * @param to Designated recipient who must accept
     * @param reason Reason given at initiation time
     * @param initiatedAt When the transfer was initiated
     * @param exists Whether a pending transfer is currently active for this evidence
     */
    struct PendingTransfer {
        address from;
        address to;
        string reason;
        uint256 initiatedAt;
        bool exists;
    }
    
    // ============ Mappings ============
    
    /// @notice Maps evidence ID to Evidence struct
    mapping(uint256 => Evidence) public evidenceRegistry;
    
    /// @notice Maps investigator address to Investigator struct
    mapping(address => Investigator) public investigators;
    
    /// @notice Maps address to whitelist status
    mapping(address => bool) public isWhitelisted;
    
    /// @notice Maps evidence ID to array of COMPLETED custody transfers
    mapping(uint256 => CustodyTransfer[]) public custodyHistory;
    
    /// @notice Maps case ID to array of evidence IDs
    mapping(string => uint256[]) public caseEvidence;

    /// @notice Maps evidence ID to its current pending transfer, if any
    mapping(uint256 => PendingTransfer) public pendingTransfers;
    
    // ============ Events ============
    
    /// @notice Emitted when new evidence is added
    event EvidenceAdded(
        uint256 indexed evidenceId,
        address indexed uploader,
        string caseId,
        string fileHash,
        string ipfsCID,
        uint256 timestamp
    );
    
    /// @notice Emitted when a custody transfer is COMPLETED (i.e. accepted).
    /// Kept with the same name/signature as before for backward
    /// compatibility with anything indexing on this event.
    event CustodyTransferred(
        uint256 indexed evidenceId,
        address indexed from,
        address indexed to,
        uint256 timestamp,
        string reason
    );

    /// @notice Emitted when a custody transfer is initiated but not yet accepted
    event CustodyTransferInitiated(
        uint256 indexed evidenceId,
        address indexed from,
        address indexed to,
        uint256 timestamp,
        string reason
    );

    /// @notice Emitted when a pending transfer is cancelled (by sender) or rejected (by recipient)
    event CustodyTransferCancelled(
        uint256 indexed evidenceId,
        address indexed from,
        address to,
        address indexed cancelledBy,
        uint256 timestamp
    );
    
    /// @notice Emitted when investigator is whitelisted
    event InvestigatorWhitelisted(
        address indexed investigator,
        string name,
        string role,
        uint256 timestamp
    );
    
    /// @notice Emitted when investigator is removed from whitelist
    event InvestigatorRemoved(
        address indexed investigator,
        uint256 timestamp
    );

    /// @notice Emitted when the Chief role is transferred to a new address
    event ChiefTransferred(
        address indexed previousChief,
        address indexed newChief,
        uint256 timestamp
    );

    /// @notice Emitted when a Department Admin is appointed
    event DepartmentAdminAppointed(
        address indexed admin,
        Department indexed department,
        uint256 timestamp
    );

    /// @notice Emitted when a Department Admin's privileges are revoked
    event DepartmentAdminRevoked(
        address indexed admin,
        Department indexed department,
        uint256 timestamp
    );

    /// @notice Emitted when a judge account is whitelisted
    event JudgeWhitelisted(
        address indexed judge,
        string name,
        uint256 timestamp
    );

    /// @notice Emitted when a judge account is removed
    event JudgeRemoved(
        address indexed judge,
        uint256 timestamp
    );

    /// @notice Emitted when a judge account is temporarily suspended (data preserved)
    event JudgeSuspended(address indexed judge, uint256 timestamp);

    /// @notice Emitted when a suspended judge account is reinstated
    event JudgeReinstated(address indexed judge, uint256 timestamp);

    /// @notice Emitted when an investigator is temporarily suspended (record preserved, unlike removeInvestigator's original semantics)
    event InvestigatorSuspended(address indexed investigator, uint256 timestamp);

    /// @notice Emitted when a suspended investigator is reinstated using their preserved record
    event InvestigatorReinstated(address indexed investigator, uint256 timestamp);

    /// @notice Emitted when the Chief Justice is appointed or replaced
    event ChiefJusticeAppointed(address indexed previousChiefJustice, address indexed newChiefJustice, uint256 timestamp);

    /// @notice Emitted when a Guardian is added
    event GuardianAdded(address indexed guardian, uint256 timestamp);

    /// @notice Emitted when a Guardian is removed
    event GuardianRemoved(address indexed guardian, uint256 timestamp);

    /// @notice Emitted when a Guardian proposes a forced Chief rotation
    event ChiefRotationProposed(address indexed proposedBy, address indexed proposedChief, uint256 proposalId, uint256 timestamp);

    /// @notice Emitted on each distinct Guardian approval of the current proposal
    event ChiefRotationApproved(address indexed approver, address indexed proposedChief, uint256 approvalsSoFar, uint256 timestamp);

    /// @notice Emitted when the Guardian quorum is reached and the Chief rotation actually executes
    event ChiefRotationExecutedByGuardians(address indexed previousChief, address indexed newChief, uint256 timestamp);

    /// @notice Emitted when a pending Guardian rotation proposal is cancelled before reaching quorum
    event ChiefRotationProposalCancelled(address indexed cancelledBy, address indexed proposedChief, uint256 timestamp);

    /// @notice Emitted when evidence's legal disposition changes
    event LegalStatusChanged(
        uint256 indexed evidenceId,
        LegalStatus oldStatus,
        LegalStatus newStatus,
        address indexed changedBy,
        uint256 timestamp
    );
    
    /// @notice Emitted when evidence status changes
    event EvidenceStatusChanged(
        uint256 indexed evidenceId,
        string oldStatus,
        string newStatus,
        uint256 timestamp
    );

    /// @notice Emitted when a piece of evidence is flagged/disputed.
    /// This does NOT alter the evidence hash, CID, or custody chain - it
    /// only records that someone with standing has raised a concern,
    /// creating a permanent, un-erasable dispute record even for
    /// evidence that was fraudulently submitted before the fraud was
    /// noticed (addresses the "no post-submission dispute mechanism"
    /// gap identified in our security review).
    event EvidenceFlagged(
        uint256 indexed evidenceId,
        address indexed flaggedBy,
        string reason,
        uint256 timestamp
    );
    
    // ============ Modifiers ============
    
    modifier onlyChief() {
        require(msg.sender == chief, "Only chief");
        _;
    }

    modifier onlyJudgeOrChief() {
        require(
            msg.sender == chief || isJudge[msg.sender],
            "Only chief or judge"
        );
        _;
    }

    /// @notice Restricts to Guardians ONLY - and explicitly bars the
    /// current Chief even in the (blocked-at-addGuardian) hypothetical
    /// case they ended up flagged as a guardian. Defense in depth: the
    /// real prevention is in addGuardian(), this is a second checkpoint.
    modifier onlyGuardian() {
        require(isGuardian[msg.sender], "Only a guardian");
        require(msg.sender != chief, "Chief cannot be a guardian");
        _;
    }
    
    modifier onlyWhitelisted() {
        require(isWhitelisted[msg.sender], "Investigator not authorized");
        _;
    }
    
    modifier onlyCustodian(uint256 _evidenceId) {
        require(
            evidenceRegistry[_evidenceId].currentCustodian == msg.sender,
            "Only custodian can do this"
        );
        _;
    }
    
    modifier evidenceExists(uint256 _evidenceId) {
        require(_evidenceId > 0 && _evidenceId <= evidenceCount, "Evidence does not exist");
        _;
    }
    
    // ============ Constructor ============
    
    constructor() {
        chief = msg.sender;
        evidenceCount = 0;
        investigatorCount = 0;
        
        isWhitelisted[msg.sender] = true;
        investigators[msg.sender] = Investigator({
            account: msg.sender,
            name: "Chief Investigator",
            role: "Chief",
            badgeId: "CHIEF-001",
            isWhitelisted: true,
            registeredAt: block.timestamp,
            department: Department.None
        });
        investigatorCount++;
        
        emit InvestigatorWhitelisted(msg.sender, "Chief Investigator", "Chief", block.timestamp);
    }
    
    // ============ Department Admin Management (Chief only) ============

    /**
     * @dev Appoint a Department Admin. The admin must already be a
     * whitelisted investigator (whitelist them first if new). Only one
     * admin per department is tracked here; re-appointing overwrites the
     * previous admin's admin status for that department (their
     * investigator whitelist status is untouched).
     */
    function appointDepartmentAdmin(address _admin, Department _dept) public onlyChief {
        require(_dept != Department.None, "Must specify a real department");
        require(isWhitelisted[_admin], "Admin must be whitelisted first");

        departmentAdminOf[_admin] = _dept;
        emit DepartmentAdminAppointed(_admin, _dept, block.timestamp);
    }

    /// @dev Revoke Department Admin privileges (their investigator status is untouched).
    function revokeDepartmentAdmin(address _admin) public onlyChief {
        require(departmentAdminOf[_admin] != Department.None, "Not a department admin");

        Department dept = departmentAdminOf[_admin];
        departmentAdminOf[_admin] = Department.None;
        emit DepartmentAdminRevoked(_admin, dept, block.timestamp);
    }

    // ============ Investigator Management ============

    /**
     * @dev Chief-level whitelist - can assign ANY department (or None,
     * for roles like Prosecutor that sit outside the two-department
     * hierarchy). This is the override path; routine departmental
     * roster changes should go through whitelistInvestigatorByAdmin
     * instead so the Chief key isn't needed for everyday additions.
     */
    function whitelistInvestigator(
        address _investigator,
        string memory _name,
        string memory _role,
        string memory _badgeId
    ) public onlyChief {
        _whitelistInvestigator(_investigator, _name, _role, _badgeId, Department.None);
    }

    /// @dev Chief-level whitelist with an explicit department assignment.
    function whitelistInvestigatorWithDepartment(
        address _investigator,
        string memory _name,
        string memory _role,
        string memory _badgeId,
        Department _dept
    ) public onlyChief {
        _whitelistInvestigator(_investigator, _name, _role, _badgeId, _dept);
    }

    /**
     * @dev Department Admin whitelist - can ONLY assign investigators
     * into the admin's OWN department. A stolen Department Admin key
     * therefore cannot be used to plant an investigator in a different
     * department, whitelist a Prosecutor, or touch anything Chief-level.
     */
    function whitelistInvestigatorByAdmin(
        address _investigator,
        string memory _name,
        string memory _role,
        string memory _badgeId
    ) public {
        Department dept = departmentAdminOf[msg.sender];
        require(dept != Department.None, "Not a department admin");
        _whitelistInvestigator(_investigator, _name, _role, _badgeId, dept);
    }

    function _whitelistInvestigator(
        address _investigator,
        string memory _name,
        string memory _role,
        string memory _badgeId,
        Department _dept
    ) private {
        require(_investigator != address(0), "Invalid address");
        require(bytes(_name).length > 0, "Name cannot be empty");
        require(!isWhitelisted[_investigator], "Already whitelisted");

        isWhitelisted[_investigator] = true;
        investigators[_investigator] = Investigator({
            account: _investigator,
            name: _name,
            role: _role,
            badgeId: _badgeId,
            isWhitelisted: true,
            registeredAt: block.timestamp,
            department: _dept
        });
        investigatorCount++;

        emit InvestigatorWhitelisted(_investigator, _name, _role, block.timestamp);
    }
    
    /// @dev Chief-level removal - works on anyone in any department.
    function removeInvestigator(address _investigator) public onlyChief {
        require(isWhitelisted[_investigator], "Not whitelisted");
        require(_investigator != chief, "Cannot remove chief");
        
        isWhitelisted[_investigator] = false;
        investigators[_investigator].isWhitelisted = false;
        
        emit InvestigatorRemoved(_investigator, block.timestamp);
    }

    /**
     * @dev Department Admin removal - can ONLY remove investigators
     * within the admin's own department. Cannot remove other admins,
     * the Chief, judges, or investigators in a different department.
     */
    function removeInvestigatorByAdmin(address _investigator) public {
        Department dept = departmentAdminOf[msg.sender];
        require(dept != Department.None, "Not a department admin");
        require(isWhitelisted[_investigator], "Not whitelisted");
        require(
            investigators[_investigator].department == dept,
            "Not in your department"
        );
        require(_investigator != chief, "Cannot remove chief");

        isWhitelisted[_investigator] = false;
        investigators[_investigator].isWhitelisted = false;

        emit InvestigatorRemoved(_investigator, block.timestamp);
    }

    // ============ Suspend / Reinstate (cleaner alternative to remove + re-whitelist) ============
    //
    // removeInvestigator()/removeInvestigatorByAdmin() already preserve the
    // underlying Investigator record (name/role/badge/department) - only
    // isWhitelisted flips to false. suspendInvestigator/reinstateInvestigator
    // are semantically IDENTICAL on-chain, just named for the actual
    // workflow (temporary suspension pending review, not permanent
    // removal) and - the real UX win - reinstateInvestigator does not
    // require re-supplying name/role/badge/department, since that record
    // was never erased. This directly answers "how do I temporarily
    // suspend a detective/analyst/admin under investigation" without
    // needing to retype their details from scratch to bring them back.

    function suspendInvestigator(address _investigator) public onlyChief {
        require(isWhitelisted[_investigator], "Not currently whitelisted");
        require(_investigator != chief, "Use transferChief for the chief");

        isWhitelisted[_investigator] = false;
        investigators[_investigator].isWhitelisted = false;

        emit InvestigatorSuspended(_investigator, block.timestamp);
    }

    function reinstateInvestigator(address _investigator) public onlyChief {
        require(!isWhitelisted[_investigator], "Already whitelisted");
        require(bytes(investigators[_investigator].name).length > 0, "No prior record exists");

        isWhitelisted[_investigator] = true;
        investigators[_investigator].isWhitelisted = true;

        emit InvestigatorReinstated(_investigator, block.timestamp);
    }

    /// @dev Department-Admin-scoped suspend, mirroring removeInvestigatorByAdmin's isolation.
    function suspendInvestigatorByAdmin(address _investigator) public {
        Department dept = departmentAdminOf[msg.sender];
        require(dept != Department.None, "Not a department admin");
        require(isWhitelisted[_investigator], "Not currently whitelisted");
        require(investigators[_investigator].department == dept, "Not in your department");

        isWhitelisted[_investigator] = false;
        investigators[_investigator].isWhitelisted = false;

        emit InvestigatorSuspended(_investigator, block.timestamp);
    }

    /// @dev Department-Admin-scoped reinstatement, mirroring the isolation above.
    function reinstateInvestigatorByAdmin(address _investigator) public {
        Department dept = departmentAdminOf[msg.sender];
        require(dept != Department.None, "Not a department admin");
        require(!isWhitelisted[_investigator], "Already whitelisted");
        require(investigators[_investigator].department == dept, "Not in your department");

        isWhitelisted[_investigator] = true;
        investigators[_investigator].isWhitelisted = true;

        emit InvestigatorReinstated(_investigator, block.timestamp);
    }

    /// @dev Shared bookkeeping for installing a new Chief, used by BOTH the
    /// voluntary transferChief() path and the forced Guardian-quorum path,
    /// so the two mechanisms can never silently diverge in behavior.
    function _installNewChief(address previousChief, address newChief) private {
        chief = newChief;

        if (isWhitelisted[previousChief]) {
            isWhitelisted[previousChief] = false;
            investigators[previousChief].isWhitelisted = false;
            emit InvestigatorRemoved(previousChief, block.timestamp);
        }

        if (!isWhitelisted[newChief]) {
            isWhitelisted[newChief] = true;
            investigators[newChief] = Investigator({
                account: newChief,
                name: "Chief Investigator",
                role: "Chief",
                badgeId: "CHIEF-001",
                isWhitelisted: true,
                registeredAt: block.timestamp,
                department: Department.None
            });
            investigatorCount++;
            emit InvestigatorWhitelisted(newChief, "Chief Investigator", "Chief", block.timestamp);
        }
    }

    function transferChief(address _newChief) public onlyChief {
        require(_newChief != address(0), "Invalid address");
        require(_newChief != chief, "Same as current chief");

        address previousChief = chief;
        _installNewChief(previousChief, _newChief);

        emit ChiefTransferred(previousChief, _newChief, block.timestamp);
    }

    // ============ Chief Justice & Guardian Quorum (forced Chief rotation) ============
    //
    // transferChief() above requires the CURRENT Chief's own cooperation -
    // exactly the case that fails when the Chief is compromised, corrupt,
    // or simply refusing to step aside during an investigation into them.
    // This section is the answer: a small Guardian quorum (by convention,
    // the 2 Department Admins + the Chief Justice) can force a rotation
    // with NO Chief involvement or consent required. Every step - the
    // proposal, each individual approval, and the final execution - is a
    // permanent, individually-attributable on-chain event.

    /// @dev Appoint (or replace) the Chief Justice. Must already hold an
    /// individual judge account. Chief-only to appoint initially - like
    /// Department Admins, this requires bootstrapping while the Chief is
    /// still trusted; a Chief who refuses to ever appoint one is a known,
    /// documented limitation (see thesis security analysis), not solved
    /// by this contract.
    function appointChiefJustice(address _judge) public onlyChief {
        require(_judge != address(0), "Invalid address");
        require(isJudge[_judge], "Must already be a judge");

        address previous = chiefJustice;
        chiefJustice = _judge;

        emit ChiefJusticeAppointed(previous, _judge, block.timestamp);
    }

    /// @dev Add a Guardian. Restricted to Department Admins or the Chief
    /// Justice ONLY - deliberately NOT open to arbitrary addresses or to
    /// ordinary judges/investigators, and NEVER the Chief themselves
    /// (closes the obvious self-preservation loophole of a corrupt Chief
    /// adding themselves to the quorum that is meant to check them).
    function addGuardian(address _guardian) public onlyChief {
        require(_guardian != address(0), "Invalid address");
        require(_guardian != chief, "Chief cannot be a guardian");
        require(!isGuardian[_guardian], "Already a guardian");
        require(
            departmentAdminOf[_guardian] != Department.None || _guardian == chiefJustice,
            "Must be dept admin or chief justice"
        );

        isGuardian[_guardian] = true;
        guardianCount++;

        emit GuardianAdded(_guardian, block.timestamp);
    }

    function removeGuardian(address _guardian) public onlyChief {
        require(isGuardian[_guardian], "Not a guardian");

        isGuardian[_guardian] = false;
        guardianCount--;

        emit GuardianRemoved(_guardian, block.timestamp);
    }

    /// @dev Propose a forced Chief rotation. Starting a NEW proposal
    /// automatically supersedes any prior one (via the incrementing
    /// chiefProposalId), so a stale proposal can never accumulate
    /// leftover approvals from an earlier round. The proposer's own
    /// approval is counted immediately.
    function proposeChiefRotation(address _newChief) public onlyGuardian {
        require(_newChief != address(0), "Invalid address");
        require(_newChief != chief, "Same as current chief");

        chiefProposalId++;
        proposedChief = _newChief;
        proposalApprovals = 0;

        emit ChiefRotationProposed(msg.sender, _newChief, chiefProposalId, block.timestamp);

        _approveCurrentProposal();
    }

    /// @dev Approve the CURRENT pending proposal. Automatically executes
    /// the rotation the moment GUARDIAN_APPROVAL_THRESHOLD distinct
    /// guardians have approved - no separate "execute" call needed, so
    /// there's no window where quorum is reached but nothing happens yet.
    function approveChiefRotation() public onlyGuardian {
        require(proposedChief != address(0), "No active proposal");
        _approveCurrentProposal();
    }

    function _approveCurrentProposal() private {
        require(!_hasApprovedProposal[chiefProposalId][msg.sender], "Already approved");

        _hasApprovedProposal[chiefProposalId][msg.sender] = true;
        proposalApprovals++;

        emit ChiefRotationApproved(msg.sender, proposedChief, proposalApprovals, block.timestamp);

        if (proposalApprovals >= GUARDIAN_APPROVAL_THRESHOLD) {
            address previousChief = chief;
            address newChief = proposedChief;

            _installNewChief(previousChief, newChief);

            emit ChiefRotationExecutedByGuardians(previousChief, newChief, block.timestamp);

            proposedChief = address(0);
            proposalApprovals = 0;
        }
    }

    /// @dev Cancel the current pending proposal before it reaches quorum.
    /// Any single guardian may cancel (a lower bar than proposing/approving
    /// is intentional - it should be easy to back out of a bad proposal).
    function cancelChiefRotationProposal() public onlyGuardian {
        require(proposedChief != address(0), "No active proposal");

        address cancelled = proposedChief;
        proposedChief = address(0);
        proposalApprovals = 0;

        emit ChiefRotationProposalCancelled(msg.sender, cancelled, block.timestamp);
    }

    /// @dev Read the current proposal state in one call.
    function getChiefProposalStatus() public view returns (address proposedNewChief, uint256 approvals, uint256 threshold) {
        return (proposedChief, proposalApprovals, GUARDIAN_APPROVAL_THRESHOLD);
    }

    // ============ Judge Management (Chief only) ============
    //
    // Judges hold their OWN individual accounts rather than sharing one
    // "court" key. This means every legal-status change is attributable
    // to a specific, named judge - not an anonymous institutional key -
    // which matters directly for the thesis's procedural-legitimacy
    // argument: accountability requires knowing WHO acted, not just THAT
    // an authorized action occurred.

    /// @dev Whitelist a judge account. Judges never touch custody or
    /// evidence hashes - only legal status.
    function whitelistJudge(address _judge, string memory _name) public onlyChief {
        require(_judge != address(0), "Invalid address");
        require(bytes(_name).length > 0, "Name cannot be empty");
        require(!isJudge[_judge], "Already a judge");

        isJudge[_judge] = true;
        judgeCount++;

        emit JudgeWhitelisted(_judge, _name, block.timestamp);
    }

    /// @dev Remove a judge account.
    function removeJudge(address _judge) public onlyChief {
        require(isJudge[_judge], "Not a judge");

        isJudge[_judge] = false;
        judgeCount--;

        emit JudgeRemoved(_judge, block.timestamp);
    }

    /// @dev Temporarily suspend a judge - functionally identical to
    /// removeJudge() (no separate judge-name record exists to preserve),
    /// but named for the actual "under review, not permanently removed"
    /// workflow, and does NOT decrement judgeCount, so a suspended
    /// judge's prior tenure isn't lost from that running total.
    function suspendJudge(address _judge) public onlyChief {
        require(isJudge[_judge], "Not currently a judge");
        isJudge[_judge] = false;
        emit JudgeSuspended(_judge, block.timestamp);
    }

    function reinstateJudge(address _judge) public onlyChief {
        require(!isJudge[_judge], "Already a judge");
        isJudge[_judge] = true;
        emit JudgeReinstated(_judge, block.timestamp);
    }

    function updateLegalStatus(
        uint256 _evidenceId,
        LegalStatus _newStatus
    ) public onlyJudgeOrChief evidenceExists(_evidenceId) {
        LegalStatus oldStatus = legalStatus[_evidenceId];
        legalStatus[_evidenceId] = _newStatus;

        emit LegalStatusChanged(_evidenceId, oldStatus, _newStatus, msg.sender, block.timestamp);
    }

    function getLegalStatus(uint256 _evidenceId) public view evidenceExists(_evidenceId) returns (LegalStatus) {
        return legalStatus[_evidenceId];
    }

    // ============ Evidence Integrity Disputes (Fraud Flagging) ============
    //
    // Any whitelisted party (investigator, judge, or Chief) can flag a
    // piece of evidence with a stated concern. This does NOT change the
    // hash, CID, custody, or legal status - it is purely an additive,
    // permanent dispute record. This exists specifically to cover the
    // case where evidence was submitted using a since-compromised or
    // fraudulent account: the Chief can remove that investigator going
    // FORWARD, but cannot erase what they already submitted. Flagging
    // lets anyone with standing put a permanent mark on the record
    // instead, which a judge can then act on via updateLegalStatus.

    struct EvidenceFlag {
        address flaggedBy;
        string reason;
        uint256 timestamp;
    }

    /// @notice Maps evidence ID to all flags raised against it
    mapping(uint256 => EvidenceFlag[]) public evidenceFlags;

    /// @dev Flag a piece of evidence with a dispute reason. Callable by
    /// any whitelisted investigator, any judge, or the Chief.
    function flagEvidence(uint256 _evidenceId, string memory _reason)
        public
        evidenceExists(_evidenceId)
    {
        require(
            isWhitelisted[msg.sender] || isJudge[msg.sender] || msg.sender == chief,
            "Not authorized to flag evidence"
        );
        require(bytes(_reason).length > 0, "Reason cannot be empty");

        evidenceFlags[_evidenceId].push(EvidenceFlag({
            flaggedBy: msg.sender,
            reason: _reason,
            timestamp: block.timestamp
        }));

        emit EvidenceFlagged(_evidenceId, msg.sender, _reason, block.timestamp);
    }

    /// @dev Get all flags raised against a piece of evidence.
    function getFlags(uint256 _evidenceId) public view evidenceExists(_evidenceId) returns (EvidenceFlag[] memory) {
        return evidenceFlags[_evidenceId];
    }

    function getFlagCount(uint256 _evidenceId) public view evidenceExists(_evidenceId) returns (uint256) {
        return evidenceFlags[_evidenceId].length;
    }
    
    // ============ Evidence Management ============
    
    function addEvidence(
        string memory _caseId,
        string memory _fileHash,
        string memory _ipfsCID
    ) public onlyWhitelisted returns (uint256) {
        require(bytes(_caseId).length > 0, "Case ID cannot be empty");
        require(bytes(_fileHash).length > 0, "File hash cannot be empty");
        require(bytes(_ipfsCID).length > 0, "IPFS CID cannot be empty");
        
        evidenceCount++;
        
        evidenceRegistry[evidenceCount] = Evidence({
            id: evidenceCount,
            caseId: _caseId,
            fileHash: _fileHash,
            ipfsCID: _ipfsCID,
            uploader: msg.sender,
            timestamp: block.timestamp,
            status: "Active",
            currentCustodian: msg.sender
        });
        
        caseEvidence[_caseId].push(evidenceCount);
        
        emit EvidenceAdded(
            evidenceCount,
            msg.sender,
            _caseId,
            _fileHash,
            _ipfsCID,
            block.timestamp
        );
        
        return evidenceCount;
    }
    
    // ============ Two-Step Custody Transfer Handshake ============
    //
    // Replaces the old instant, one-sided transferCustody(). Custody now
    // only moves once the RECIPIENT explicitly accepts, mirroring a
    // real-world evidence receipt/signature. Flow:
    //   1. current custodian calls initiateCustodyTransfer(id, to, reason)
    //   2. evidence.status becomes "TransferPending"; custody has NOT moved yet
    //   3a. recipient calls acceptCustodyTransfer(id) -> custody moves,
    //       a CustodyTransfer is appended to custodyHistory, status -> "Active"
    //   3b. recipient calls rejectCustodyTransfer(id), OR the original
    //       sender calls cancelCustodyTransfer(id) -> pending transfer is
    //       dropped, status reverts to "Active", custody never moved.

    /**
     * @dev Initiate a custody transfer. Custody does NOT move yet.
     * @param _evidenceId ID of the evidence to transfer
     * @param _to Address of the intended recipient
     * @param _reason Reason for the transfer
     */
    function initiateCustodyTransfer(
        uint256 _evidenceId,
        address _to,
        string memory _reason
    ) public onlyWhitelisted evidenceExists(_evidenceId) onlyCustodian(_evidenceId) {
        require(isWhitelisted[_to], "Recipient not whitelisted");
        require(_to != msg.sender, "Cannot transfer to self");
        require(!pendingTransfers[_evidenceId].exists, "Transfer already pending");

        pendingTransfers[_evidenceId] = PendingTransfer({
            from: msg.sender,
            to: _to,
            reason: _reason,
            initiatedAt: block.timestamp,
            exists: true
        });

        Evidence storage evidence = evidenceRegistry[_evidenceId];
        string memory oldStatus = evidence.status;
        evidence.status = "TransferPending";

        emit CustodyTransferInitiated(_evidenceId, msg.sender, _to, block.timestamp, _reason);
        emit EvidenceStatusChanged(_evidenceId, oldStatus, "TransferPending", block.timestamp);
    }

    /**
     * @dev Accept a pending custody transfer. Only the designated
     * recipient may call this. This is the moment custody actually moves.
     * @param _evidenceId ID of the evidence with a pending transfer
     */
    function acceptCustodyTransfer(uint256 _evidenceId)
        public
        onlyWhitelisted
        evidenceExists(_evidenceId)
    {
        PendingTransfer memory pt = pendingTransfers[_evidenceId];
        require(pt.exists, "No pending transfer");
        require(msg.sender == pt.to, "Only recipient can accept");

        Evidence storage evidence = evidenceRegistry[_evidenceId];

        // Defensive: custody should still be with pt.from since only the
        // custodian could have initiated it and currentCustodian doesn't
        // change until acceptance - but re-check rather than assume.
        require(evidence.currentCustodian == pt.from, "Custodian changed unexpectedly");

        custodyHistory[_evidenceId].push(CustodyTransfer({
            evidenceId: _evidenceId,
            from: pt.from,
            to: pt.to,
            timestamp: block.timestamp,
            reason: pt.reason
        }));

        evidence.currentCustodian = pt.to;
        evidence.status = "Active";

        delete pendingTransfers[_evidenceId];

        emit CustodyTransferred(_evidenceId, pt.from, pt.to, block.timestamp, pt.reason);
    }

    /**
     * @dev Reject a pending custody transfer. Only the designated
     * recipient may call this. Custody stays with the original sender.
     * @param _evidenceId ID of the evidence with a pending transfer
     */
    function rejectCustodyTransfer(uint256 _evidenceId)
        public
        onlyWhitelisted
        evidenceExists(_evidenceId)
    {
        PendingTransfer memory pt = pendingTransfers[_evidenceId];
        require(pt.exists, "No pending transfer");
        require(msg.sender == pt.to, "Only recipient can reject");

        _clearPendingTransfer(_evidenceId, pt, msg.sender);
    }

    /**
     * @dev Cancel a pending custody transfer that THIS caller initiated.
     * Lets the original custodian back out before the recipient acts.
     * @param _evidenceId ID of the evidence with a pending transfer
     */
    function cancelCustodyTransfer(uint256 _evidenceId)
        public
        onlyWhitelisted
        evidenceExists(_evidenceId)
    {
        PendingTransfer memory pt = pendingTransfers[_evidenceId];
        require(pt.exists, "No pending transfer");
        require(msg.sender == pt.from, "Only initiator can cancel");

        _clearPendingTransfer(_evidenceId, pt, msg.sender);
    }

    /// @dev Shared cleanup for reject/cancel - reverts status and drops the pending record.
    function _clearPendingTransfer(uint256 _evidenceId, PendingTransfer memory pt, address _actor) private {
        Evidence storage evidence = evidenceRegistry[_evidenceId];
        string memory oldStatus = evidence.status;
        evidence.status = "Active";

        delete pendingTransfers[_evidenceId];

        emit CustodyTransferCancelled(_evidenceId, pt.from, pt.to, _actor, block.timestamp);
        emit EvidenceStatusChanged(_evidenceId, oldStatus, "Active", block.timestamp);
    }

    /**
     * @dev Get the pending transfer for a piece of evidence, if any.
     * @param _evidenceId ID of the evidence
     * @return PendingTransfer struct (exists == false if none pending)
     */
    function getPendingTransfer(uint256 _evidenceId) public view evidenceExists(_evidenceId) returns (PendingTransfer memory) {
        return pendingTransfers[_evidenceId];
    }
    
    function updateEvidenceStatus(
        uint256 _evidenceId,
        string memory _newStatus
    ) public onlyWhitelisted evidenceExists(_evidenceId) onlyCustodian(_evidenceId) {
        Evidence storage evidence = evidenceRegistry[_evidenceId];
        string memory oldStatus = evidence.status;
        
        evidence.status = _newStatus;
        
        emit EvidenceStatusChanged(_evidenceId, oldStatus, _newStatus, block.timestamp);
    }
    
    // ============ View Functions ============
    
    function getEvidence(uint256 _evidenceId) public view evidenceExists(_evidenceId) returns (Evidence memory) {
        return evidenceRegistry[_evidenceId];
    }
    
    function getInvestigator(address _investigator) public view returns (Investigator memory) {
        return investigators[_investigator];
    }
    
    function getCustodyHistory(uint256 _evidenceId) public view evidenceExists(_evidenceId) returns (CustodyTransfer[] memory) {
        return custodyHistory[_evidenceId];
    }
    
    function getCaseEvidence(string memory _caseId) public view returns (uint256[] memory) {
        return caseEvidence[_caseId];
    }
    
    function getCustodyTransferCount(uint256 _evidenceId) public view evidenceExists(_evidenceId) returns (uint256) {
        return custodyHistory[_evidenceId].length;
    }
    
    function verifyEvidenceHash(uint256 _evidenceId, string memory _fileHash) 
        public 
        view 
        evidenceExists(_evidenceId) 
        returns (bool isMatch) 
    {
        return keccak256(bytes(evidenceRegistry[_evidenceId].fileHash)) == keccak256(bytes(_fileHash));
    }
    
    function getEvidenceList(uint256 _start, uint256 _limit) public view returns (uint256[] memory) {
        require(_start > 0 && _start <= evidenceCount, "Invalid start index");
        
        uint256 end = _start + _limit - 1;
        if (end > evidenceCount) {
            end = evidenceCount;
        }
        
        uint256 size = end - _start + 1;
        uint256[] memory result = new uint256[](size);
        
        for (uint256 i = 0; i < size; i++) {
            result[i] = _start + i;
        }
        
        return result;
    }
    
    function checkAuthorization(address _address) public view returns (bool) {
        return isWhitelisted[_address];
    }
}
