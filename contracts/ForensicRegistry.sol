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
    
    // ============ Structs ============
    
    /**
     * @dev Structure to store evidence metadata
     * @param id Unique evidence identifier
     * @param caseId Case identifier this evidence belongs to
     * @param fileHash SHA-256 hash of the evidence file
     * @param ipfsCID IPFS Content Identifier for file retrieval
     * @param uploader Address of the investigator who uploaded
     * @param timestamp Block timestamp when evidence was added
     * @param status Current status: "Active", "Transferred", "Archived"
     * @param currentCustodian Address currently responsible for this evidence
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
     * @param role Role/department (e.g., "Police", "Forensic Lab", "Prosecutor")
     * @param badgeId Official badge or ID number
     * @param isWhitelisted Whether this investigator is authorized
     * @param registeredAt Timestamp of registration
     */
    struct Investigator {
        address account;
        string name;
        string role;
        string badgeId;
        bool isWhitelisted;
        uint256 registeredAt;
    }
    
    /**
     * @dev Structure to store custody transfer history
     * @param evidenceId ID of the evidence being transferred
     * @param from Address transferring custody
     * @param to Address receiving custody
     * @param timestamp When transfer occurred
     * @param reason Reason for transfer
     */
    struct CustodyTransfer {
        uint256 evidenceId;
        address from;
        address to;
        uint256 timestamp;
        string reason;
    }
    
    // ============ Mappings ============
    
    /// @notice Maps evidence ID to Evidence struct
    mapping(uint256 => Evidence) public evidenceRegistry;
    
    /// @notice Maps investigator address to Investigator struct
    mapping(address => Investigator) public investigators;
    
    /// @notice Maps address to whitelist status
    mapping(address => bool) public isWhitelisted;
    
    /// @notice Maps evidence ID to array of custody transfers
    mapping(uint256 => CustodyTransfer[]) public custodyHistory;
    
    /// @notice Maps case ID to array of evidence IDs
    mapping(string => uint256[]) public caseEvidence;
    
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
    
    /// @notice Emitted when custody is transferred
    event CustodyTransferred(
        uint256 indexed evidenceId,
        address indexed from,
        address indexed to,
        uint256 timestamp,
        string reason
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
    
    /// @notice Emitted when evidence status changes
    event EvidenceStatusChanged(
        uint256 indexed evidenceId,
        string oldStatus,
        string newStatus,
        uint256 timestamp
    );
    
    // ============ Modifiers ============
    
    /// @notice Restricts function to chief investigator only
    modifier onlyChief() {
        require(msg.sender == chief, "ForensicRegistry: Only chief can call this function");
        _;
    }
    
    /// @notice Restricts function to whitelisted investigators only
    modifier onlyWhitelisted() {
        require(isWhitelisted[msg.sender], "ForensicRegistry: Investigator not authorized");
        _;
    }
    
    /// @notice Restricts function to current custodian of specific evidence
    modifier onlyCustodian(uint256 _evidenceId) {
        require(
            evidenceRegistry[_evidenceId].currentCustodian == msg.sender,
            "ForensicRegistry: Only current custodian can perform this action"
        );
        _;
    }
    
    /// @notice Ensures evidence ID exists
    modifier evidenceExists(uint256 _evidenceId) {
        require(_evidenceId > 0 && _evidenceId <= evidenceCount, "ForensicRegistry: Evidence does not exist");
        _;
    }
    
    // ============ Constructor ============
    
    /**
     * @dev Sets the deployer as the chief investigator
     */
    constructor() {
        chief = msg.sender;
        evidenceCount = 0;
        investigatorCount = 0;
        
        // Auto-whitelist the chief
        isWhitelisted[msg.sender] = true;
        investigators[msg.sender] = Investigator({
            account: msg.sender,
            name: "Chief Investigator",
            role: "Chief",
            badgeId: "CHIEF-001",
            isWhitelisted: true,
            registeredAt: block.timestamp
        });
        investigatorCount++;
        
        emit InvestigatorWhitelisted(msg.sender, "Chief Investigator", "Chief", block.timestamp);
    }
    
    // ============ Investigator Management ============
    
    /**
     * @dev Whitelist a new investigator
     * @param _investigator Address of the investigator to whitelist
     * @param _name Full name of the investigator
     * @param _role Role/department
     * @param _badgeId Official badge number
     */
    function whitelistInvestigator(
        address _investigator,
        string memory _name,
        string memory _role,
        string memory _badgeId
    ) public onlyChief {
        require(_investigator != address(0), "ForensicRegistry: Invalid address");
        require(bytes(_name).length > 0, "ForensicRegistry: Name cannot be empty");
        require(!isWhitelisted[_investigator], "ForensicRegistry: Already whitelisted");
        
        isWhitelisted[_investigator] = true;
        investigators[_investigator] = Investigator({
            account: _investigator,
            name: _name,
            role: _role,
            badgeId: _badgeId,
            isWhitelisted: true,
            registeredAt: block.timestamp
        });
        investigatorCount++;
        
        emit InvestigatorWhitelisted(_investigator, _name, _role, block.timestamp);
    }
    
    /**
     * @dev Remove investigator from whitelist
     * @param _investigator Address to remove
     */
    function removeInvestigator(address _investigator) public onlyChief {
        require(isWhitelisted[_investigator], "ForensicRegistry: Not whitelisted");
        require(_investigator != chief, "ForensicRegistry: Cannot remove chief");
        
        isWhitelisted[_investigator] = false;
        investigators[_investigator].isWhitelisted = false;
        
        emit InvestigatorRemoved(_investigator, block.timestamp);
    }
    
    // ============ Evidence Management ============
    
    /**
     * @dev Add new evidence to the registry
     * @param _caseId Case identifier
     * @param _fileHash SHA-256 hash of the evidence file
     * @param _ipfsCID IPFS Content Identifier
     * @return evidenceId The ID of the newly added evidence
     */
    function addEvidence(
        string memory _caseId,
        string memory _fileHash,
        string memory _ipfsCID
    ) public onlyWhitelisted returns (uint256) {
        require(bytes(_caseId).length > 0, "ForensicRegistry: Case ID cannot be empty");
        require(bytes(_fileHash).length > 0, "ForensicRegistry: File hash cannot be empty");
        require(bytes(_ipfsCID).length > 0, "ForensicRegistry: IPFS CID cannot be empty");
        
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
    
    /**
     * @dev Transfer custody of evidence to another investigator
     * @param _evidenceId ID of the evidence to transfer
     * @param _to Address of the receiving investigator
     * @param _reason Reason for the transfer
     */
    function transferCustody(
        uint256 _evidenceId,
        address _to,
        string memory _reason
    ) public onlyWhitelisted evidenceExists(_evidenceId) onlyCustodian(_evidenceId) {
        require(isWhitelisted[_to], "ForensicRegistry: Recipient not whitelisted");
        require(_to != msg.sender, "ForensicRegistry: Cannot transfer to self");
        
        Evidence storage evidence = evidenceRegistry[_evidenceId];
        address from = evidence.currentCustodian;
        
        // Record transfer in history
        custodyHistory[_evidenceId].push(CustodyTransfer({
            evidenceId: _evidenceId,
            from: from,
            to: _to,
            timestamp: block.timestamp,
            reason: _reason
        }));
        
        // Update current custodian
        evidence.currentCustodian = _to;
        evidence.status = "Transferred";
        
        emit CustodyTransferred(_evidenceId, from, _to, block.timestamp, _reason);
    }
    
    /**
     * @dev Update evidence status (e.g., to "Archived")
     * @param _evidenceId ID of the evidence
     * @param _newStatus New status string
     */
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
    
    /**
     * @dev Get complete evidence details
     * @param _evidenceId ID of the evidence
     * @return Evidence struct with all details
     */
    function getEvidence(uint256 _evidenceId) public view evidenceExists(_evidenceId) returns (Evidence memory) {
        return evidenceRegistry[_evidenceId];
    }
    
    /**
     * @dev Get investigator details
     * @param _investigator Address of the investigator
     * @return Investigator struct with all details
     */
    function getInvestigator(address _investigator) public view returns (Investigator memory) {
        return investigators[_investigator];
    }
    
    /**
     * @dev Get custody transfer history for evidence
     * @param _evidenceId ID of the evidence
     * @return Array of CustodyTransfer structs
     */
    function getCustodyHistory(uint256 _evidenceId) public view evidenceExists(_evidenceId) returns (CustodyTransfer[] memory) {
        return custodyHistory[_evidenceId];
    }
    
    /**
     * @dev Get all evidence IDs for a case
     * @param _caseId Case identifier
     * @return Array of evidence IDs
     */
    function getCaseEvidence(string memory _caseId) public view returns (uint256[] memory) {
        return caseEvidence[_caseId];
    }
    
    /**
     * @dev Get total number of custody transfers for evidence
     * @param _evidenceId ID of the evidence
     * @return Number of transfers
     */
    function getCustodyTransferCount(uint256 _evidenceId) public view evidenceExists(_evidenceId) returns (uint256) {
        return custodyHistory[_evidenceId].length;
    }
    
    /**
     * @dev Verify if a file hash matches stored evidence
     * @param _evidenceId ID of the evidence to verify
     * @param _fileHash Hash to compare
     * @return isMatch True if hashes match
     */
    function verifyEvidenceHash(uint256 _evidenceId, string memory _fileHash) 
        public 
        view 
        evidenceExists(_evidenceId) 
        returns (bool isMatch) 
    {
        return keccak256(bytes(evidenceRegistry[_evidenceId].fileHash)) == keccak256(bytes(_fileHash));
    }
    
    /**
     * @dev Get all evidence IDs (pagination support)
     * @param _start Starting index (1-based)
     * @param _limit Maximum number to return
     * @return Array of evidence IDs
     */
    function getEvidenceList(uint256 _start, uint256 _limit) public view returns (uint256[] memory) {
        require(_start > 0 && _start <= evidenceCount, "ForensicRegistry: Invalid start index");
        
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
    
    /**
     * @dev Check if address is whitelisted
     * @param _address Address to check
     * @return bool True if whitelisted
     */
    function checkAuthorization(address _address) public view returns (bool) {
        return isWhitelisted[_address];
    }
}