#!/bin/bash
# ============================================================
#  INTEGRITY FABRIC - FULL DEMO SCRIPT
#  Demonstrates: Submit -> Verify -> Tamper -> Detect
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
echo -e "  Officer submits it to Integrity Fabric...\n"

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
[${TIMESTAMP}] Evidence collected at scene - Det. Salman
================================================================
EOF

echo -e "  File created: ${CYAN}evidence/cctv_footage_${RUN_ID}.txt${NC}\n"

# Submit and capture FULL output so we can extract the Evidence ID
SUBMIT_OUT=$(python cli.py submit --file evidence/cctv_footage_${RUN_ID}.txt --case ${CASE_ID})
echo "$SUBMIT_OUT"

# Extract Evidence ID from the submission output line "Evidence ID:     3"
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

# ── SCENE 6: Simulate Tampering ───────────────────────────────
header "SCENE 6: SIMULATING TAMPERING ATTACK"
echo -e "${RED}  WARNING: A corrupt official attempts to modify the evidence...${NC}\n"

cp evidence/cctv_footage_${RUN_ID}.txt evidence/cctv_footage_TAMPERED.txt

# Append lines to guarantee hash change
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

# ── SCENE 7: Verify Tampered (Should Fail) ───────────────────
header "SCENE 7: INTEGRITY CHECK ON TAMPERED FILE"
echo -e "  Running verification against blockchain record...\n"
python cli.py verify --id ${CCTV_ID} --file evidence/cctv_footage_TAMPERED.txt
pause

# ── SCENE 8: Hash Comparison ──────────────────────────────────
header "SCENE 8: Side-by-Side Hash Comparison"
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

# ── SCENE 9: Full Record ──────────────────────────────────────
header "SCENE 9: Immutable Blockchain Record"
echo -e "  Court requests the complete tamper-proof record for Evidence #${CCTV_ID}...\n"
python cli.py get --id ${CCTV_ID}
pause

# ── Done ─────────────────────────────────────────────────────
echo -e "${BOLD}${GREEN}"
echo "======================================================="
echo "             DEMONSTRATION COMPLETE                   "
echo "======================================================="
echo "  + 2 evidence files submitted to IPFS + Blockchain   "
echo "  + Both linked under Case ID: ${CASE_ID}   "
echo "  + Original file verified:    PASSED                 "
echo "  + Tampered file detected:    REJECTED               "
echo "  + Immutable record preserved forever on blockchain  "
echo "======================================================="
echo -e "${NC}"

# Cleanup temp files (blockchain records remain intact)
rm -f evidence/cctv_footage_TAMPERED.txt
rm -f evidence/cctv_footage_${RUN_ID}.txt
rm -f evidence/witness_${RUN_ID}.txt
