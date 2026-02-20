#!/bin/bash
# ============================================================
#  INTEGRITY FABRIC - FULL DEMO SCRIPT
#  Demonstrates: Submit -> Verify -> Whitelist -> Transfer
#                -> Tamper -> Detect
# ============================================================

CYAN='\033[0;36m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
BOLD='\033[1m'
BLUE='\033[0;34m'
NC='\033[0m'

pause() {
    echo ""
    echo -e "${YELLOW}  > Press ENTER to continue...${NC}"
    read -r
}

header() {
    echo ""
    echo -e "${BOLD}${BLUE}=====================================================${NC}"
    echo -e "${BOLD}${BLUE}  $1${NC}"
    echo -e "${BOLD}${BLUE}=====================================================${NC}"
    echo ""
}

source venv/bin/activate 2>/dev/null || true

# ── Team accounts (from Ganache mnemonic) ─────────────────────
SALMAN_KEY="0xf50550c5c07aba364f1119048268dd797241b97495066a0a8747d7cab4959171"
SAHAL_KEY="0x6f19634bc0b167f7ac0196e8c54a3a3017e6fbb6128d0ca977762953bf1080db"
SAHAL_ADDRESS="0x531787152F32cCfD61C9333e858c5f752a17AA6D"

# Generate unique IDs ONCE at the very top
TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S')
RUN_ID=$(date '+%H%M%S')
CASE_ID="CASE-$(date '+%Y%m%d')-${RUN_ID}"

echo -e "${BOLD}${CYAN}"
echo "======================================================="
echo "       INTEGRITY FABRIC - LIVE DEMONSTRATION          "
echo "   Immutable Chain of Custody for Digital Forensics   "
echo "         Mehran University - FYP 2025-26              "
echo "======================================================="
echo -e "${NC}"
echo -e "  Session Case ID: ${CYAN}${BOLD}${CASE_ID}${NC}"
echo ""
sleep 1

# ── SCENE 1: System Status ────────────────────────────────────
header "SCENE 1: System Health Check"
echo -e "  Verifying all services are running...\n"
python cli.py status
pause

# ── SCENE 2: Submit Original Evidence ────────────────────────
header "SCENE 2: Submitting Original CCTV Evidence"
echo -e "  A CCTV footage file is recovered from a crime scene."
echo -e "  Detective Salman submits it to Integrity Fabric...\n"

cat > evidence/cctv_footage_${RUN_ID}.txt << EOF
================================================================
DIGITAL EVIDENCE - CCTV FOOTAGE METADATA
================================================================
Case ID:        ${CASE_ID}
Evidence Type:  CCTV Video Footage
File:           cctv_entrance_cam1_${RUN_ID}.mp4
Location:       Main Entrance, Building A
Date/Time:      ${TIMESTAMP}
Submitted By:   Detective Salman Ahmed
Badge ID:       D-001
Description:    Footage showing suspect entering premises.
                Camera angle covers main entrance door.
                Duration: 4 minutes 32 seconds.
Session ID:     ${RUN_ID}
================================================================
CHAIN OF CUSTODY
================================================================
[${TIMESTAMP}] Evidence collected at scene - Det. Salman Ahmed
================================================================
EOF

echo -e "  File created: ${CYAN}evidence/cctv_footage_${RUN_ID}.txt${NC}\n"

# Submit and capture output to extract Evidence ID
SUBMIT_OUT=$(python cli.py submit --file evidence/cctv_footage_${RUN_ID}.txt --case ${CASE_ID})
echo "$SUBMIT_OUT"

# Extract Evidence ID from submission output
CCTV_ID=$(echo "$SUBMIT_OUT" | grep "^Evidence ID:" | awk '{print $NF}')
echo -e "\n  ${GREEN}Captured Evidence ID: ${BOLD}${CCTV_ID}${NC}"
pause

# ── SCENE 3: Submit Witness Statement ────────────────────────
header "SCENE 3: Submitting Witness Statement"
echo -e "  A witness statement is submitted for the same case...\n"

cat > evidence/witness_${RUN_ID}.txt << EOF
================================================================
WITNESS STATEMENT
================================================================
Case ID:        ${CASE_ID}
Witness:        Aryan Khatri
Date:           $(date '+%Y-%m-%d')
Time:           ${TIMESTAMP}
Taken By:       Detective Sahal Shaikh
Badge ID:       D-002
Session ID:     ${RUN_ID}
================================================================
STATEMENT:
I was at the building entrance at approximately 11:45 PM.
I saw a person wearing a dark jacket enter through the main door.
The person appeared to be in a hurry and did not greet the guard.
I can confirm the time was 23:45 on the night in question.
================================================================
SIGNATURE: [Digitally Signed - ${TIMESTAMP}]
================================================================
EOF

python cli.py submit --file evidence/witness_${RUN_ID}.txt --case ${CASE_ID}
pause

# ── SCENE 4: List All Evidence ────────────────────────────────
header "SCENE 4: Listing All Evidence for ${CASE_ID}"
echo -e "  Prosecutor requests all evidence for the case...\n"
python cli.py list --case ${CASE_ID}
pause

# ── SCENE 5: Verify Original (Should Pass) ───────────────────
header "SCENE 5: Integrity Verification - Original File (Should PASS)"
echo -e "  Defense lawyer requests integrity check."
echo -e "  Verifying CCTV evidence ID ${CCTV_ID} against original file...\n"
python cli.py verify --id ${CCTV_ID} --file evidence/cctv_footage_${RUN_ID}.txt
pause

# ── SCENE 6: Whitelist New Investigator ──────────────────────
header "SCENE 6: Whitelisting a New Investigator"
echo -e "  The case is escalating. Chief authorizes Sahal (Blockchain"
echo -e "  Forensics Lab) to take custody of the CCTV evidence.\n"
echo -e "  ${BOLD}Step 1:${NC} Chief registers Sahal on the blockchain...\n"
echo -e "  Investigator Details:"
echo -e "  ${CYAN}  Name:    Sahal Shaikh${NC}"
echo -e "  ${CYAN}  Role:    Blockchain Forensics Lead${NC}"
echo -e "  ${CYAN}  Badge:   B-001${NC}"
echo -e "  ${CYAN}  Address: ${SAHAL_ADDRESS}${NC}\n"

python cli.py whitelist \
    --address ${SAHAL_ADDRESS} \
    --name "Sahal Shaikh" \
    --role "Blockchain Forensics Lead" \
    --badge "B-001"
pause

# ── SCENE 7: Transfer Custody ─────────────────────────────────
header "SCENE 7: Transferring Custody to Forensics Lab"
echo -e "  ${BOLD}Step 2:${NC} Detective Salman transfers custody of Evidence"
echo -e "  #${CCTV_ID} to Sahal's forensics lab for deeper analysis.\n"
echo -e "  ${CYAN}  From: Detective Salman Ahmed (Chief)${NC}"
echo -e "  ${CYAN}  To:   Sahal Shaikh (Blockchain Forensics Lab)${NC}"
echo -e "  ${CYAN}  This transfer is permanently recorded on blockchain.${NC}\n"

python cli.py transfer \
    --id ${CCTV_ID} \
    --to ${SAHAL_ADDRESS} \
    --reason "Transferred to blockchain forensics lab for deeper analysis - Case ${CASE_ID}"

pause

# ── SCENE 8: Get Evidence to Show Transfer Recorded ──────────
header "SCENE 8: Verifying Custody Transfer on Blockchain"
echo -e "  Court requests full chain of custody record."
echo -e "  Every transfer is permanently recorded — cannot be denied...\n"
python cli.py get --id ${CCTV_ID}
pause

# ── SCENE 9: Simulate Tampering ───────────────────────────────
header "SCENE 9: SIMULATING TAMPERING ATTACK"
echo -e "${RED}  WARNING: A corrupt official attempts to modify the evidence...${NC}\n"

cp evidence/cctv_footage_${RUN_ID}.txt evidence/cctv_footage_TAMPERED.txt

cat >> evidence/cctv_footage_TAMPERED.txt << EOF

================================================================
UNAUTHORIZED MODIFICATION
================================================================
Time of incident changed: 23:45 --> 02:30
Duration reduced: 4m32s --> 1m10s
Suspect description removed from record
Modified by: Unknown
================================================================
EOF

echo -e "  ${RED}TAMPERED: Incident time changed 23:45 to 02:30${NC}"
echo -e "  ${RED}TAMPERED: Duration reduced to hide key footage${NC}"
echo -e "  ${RED}TAMPERED: Suspect description removed${NC}"
echo ""
echo -e "  The file still opens and reads like a normal document."
echo -e "  Can Integrity Fabric detect this?\n"
pause

# ── SCENE 10: Verify Tampered (Should Fail) ───────────────────
header "SCENE 10: INTEGRITY CHECK ON TAMPERED FILE"
echo -e "  Running verification against blockchain record...\n"
python cli.py verify --id ${CCTV_ID} --file evidence/cctv_footage_TAMPERED.txt
pause

# ── SCENE 11: Hash Comparison ─────────────────────────────────
header "SCENE 11: Side-by-Side Hash Comparison"
echo -e "  The mathematics behind why tampering is always detected:\n"
echo -e "  ${GREEN}ORIGINAL file hash (matches blockchain):${NC}"
python cli.py hash --file evidence/cctv_footage_${RUN_ID}.txt
echo ""
echo -e "  ${RED}TAMPERED file hash (does NOT match blockchain):${NC}"
python cli.py hash --file evidence/cctv_footage_TAMPERED.txt
echo ""
echo -e "  ${BOLD}SHA-256 avalanche effect: even one byte change${NC}"
echo -e "  ${BOLD}produces a completely unrecognizable hash.${NC}"
pause

# ── Done ─────────────────────────────────────────────────────
echo -e "${BOLD}${GREEN}"
echo "======================================================="
echo "             DEMONSTRATION COMPLETE                   "
echo "======================================================="
echo "  + 2 evidence files submitted to IPFS + Blockchain   "
echo "  + Both linked under Case ID: ${CASE_ID}"
echo "  + Original file verified:         PASSED            "
echo "  + New investigator whitelisted:   SUCCESS           "
echo "  + Custody transferred on-chain:   RECORDED          "
echo "  + Tampered file detected:         REJECTED          "
echo "  + Full chain of custody preserved on blockchain     "
echo "======================================================="
echo -e "${NC}"

# Cleanup temp files (blockchain records remain intact)
rm -f evidence/cctv_footage_TAMPERED.txt
rm -f evidence/cctv_footage_${RUN_ID}.txt
rm -f evidence/witness_${RUN_ID}.txt
