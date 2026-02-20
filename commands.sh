#!/bin/bash
# ============================================================
#  INTEGRITY FABRIC - COMMAND REFERENCE & QUICK RUNNER
#  Usage: ./commands.sh [command] [options]
#         ./commands.sh --help
# ============================================================

CYAN='\033[0;36m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BOLD='\033[1m'
NC='\033[0m'

source venv/bin/activate 2>/dev/null || true

show_help() {
echo -e "${BOLD}${CYAN}"
cat << 'BANNER'
 ___       _                  _ _           _____     _          _      
|_ _|_ __ | |_ ___  __ _ _ __(_) |_ _   _  |  ___|_ _| |__  _ __(_) ___ 
 | || '_ \| __/ _ \/ _` | '__| | __| | | | | |_ / _` | '_ \| '__| |/ __|
 | || | | | ||  __/ (_| | |  | | |_| |_| | |  _| (_| | |_) | |  | | (__ 
|___|_| |_|\__\___|\__, |_|  |_|\__|\__, | |_|  \__,_|_.__/|_|  |_|\___|
                   |___/            |___/                                  
BANNER
echo -e "${NC}"

echo -e "${BOLD}USAGE:${NC}"
echo -e "  python cli.py <command> [options]\n"

echo -e "${BOLD}${YELLOW}CORE COMMANDS:${NC}\n"

echo -e "${GREEN}  status${NC}"
echo -e "    Check blockchain, IPFS, and smart contract health"
echo -e "    ${CYAN}python cli.py status${NC}\n"

echo -e "${GREEN}  submit${NC}"
echo -e "    Submit a file as evidence (Hash -> IPFS -> Blockchain)"
echo -e "    ${CYAN}python cli.py submit --file <path> --case <case-id>${NC}"
echo -e "    Example:"
echo -e "    ${CYAN}python cli.py submit --file evidence/photo.jpg --case CASE-001${NC}\n"

echo -e "${GREEN}  verify${NC}"
echo -e "    Verify a file has NOT been tampered with"
echo -e "    ${CYAN}python cli.py verify --id <evidence-id> --file <path>${NC}"
echo -e "    Example:"
echo -e "    ${CYAN}python cli.py verify --id 1 --file evidence/photo.jpg${NC}\n"

echo -e "${GREEN}  get${NC}"
echo -e "    Get full details of an evidence record from blockchain"
echo -e "    ${CYAN}python cli.py get --id <evidence-id>${NC}"
echo -e "    Example:"
echo -e "    ${CYAN}python cli.py get --id 1${NC}\n"

echo -e "${GREEN}  list${NC}"
echo -e "    List all evidence submitted for a case"
echo -e "    ${CYAN}python cli.py list --case <case-id>${NC}"
echo -e "    Example:"
echo -e "    ${CYAN}python cli.py list --case CASE-001${NC}\n"

echo -e "${GREEN}  hash${NC}"
echo -e "    Calculate SHA-256 hash of any file (without submitting)"
echo -e "    ${CYAN}python cli.py hash --file <path>${NC}"
echo -e "    Example:"
echo -e "    ${CYAN}python cli.py hash --file evidence/video.mp4${NC}\n"

echo -e "${GREEN}  whitelist${NC}"
echo -e "    Add a new investigator (chief account only)"
echo -e "    ${CYAN}python cli.py whitelist --address <eth-address> --name \"Name\" --role \"Role\" --badge \"ID\"${NC}"
echo -e "    Example:"
echo -e "    ${CYAN}python cli.py whitelist --address 0x6f196... --name \"Sahal Ahmed\" --role \"Blockchain Lead\" --badge \"B-001\"${NC}\n"

echo -e "${GREEN}  transfer${NC}"
echo -e "    Transfer custody of evidence to another investigator"
echo -e "    ${CYAN}python cli.py transfer --id <evidence-id> --to <eth-address> --reason \"Reason\"${NC}"
echo -e "    Example:"
echo -e "    ${CYAN}python cli.py transfer --id 1 --to 0x6f196... --reason \"Sent to forensic lab\"${NC}\n"

echo -e "${BOLD}${YELLOW}DEMO WORKFLOW - TAMPERING DETECTION:${NC}\n"
echo -e "  ${BOLD}Step 1:${NC} Submit original evidence"
echo -e "  ${CYAN}  python cli.py submit --file evidence/original.txt --case CASE-TEST${NC}\n"
echo -e "  ${BOLD}Step 2:${NC} Verify original (should PASS)"
echo -e "  ${CYAN}  python cli.py verify --id 1 --file evidence/original.txt${NC}\n"
echo -e "  ${BOLD}Step 3:${NC} Create tampered copy"
echo -e "  ${CYAN}  cp evidence/original.txt evidence/tampered.txt${NC}"
echo -e "  ${CYAN}  echo 'TAMPERED LINE' >> evidence/tampered.txt${NC}\n"
echo -e "  ${BOLD}Step 4:${NC} Verify tampered (should FAIL and detect tampering)"
echo -e "  ${CYAN}  python cli.py verify --id 1 --file evidence/tampered.txt${NC}\n"
echo -e "  ${BOLD}Step 5:${NC} Compare hashes side by side"
echo -e "  ${CYAN}  python cli.py hash --file evidence/original.txt${NC}"
echo -e "  ${CYAN}  python cli.py hash --file evidence/tampered.txt${NC}\n"

echo -e "${BOLD}${YELLOW}GANACHE ACCOUNTS (pre-funded with 1000 ETH each):${NC}\n"
echo -e "  Account 0 (CHIEF - in your .env):"
echo -e "  ${CYAN}  0x1D978830879CaBc382fC56E1fFcD3f56d9F8f35f${NC}"
echo -e "  ${CYAN}  Key: 0xf50550c5c07aba364f1119048268dd797241b97495066a0a8747d7cab4959171${NC}\n"
echo -e "  Account 1 (Investigator - e.g. Sahal):"
echo -e "  ${CYAN}  Key: 0x6f19634bc0b167f7ac0196e8c54a3a3017e6fbb6128d0ca977762953bf1080db${NC}\n"
echo -e "  Account 2 (Investigator - e.g. Aryan):"
echo -e "  ${CYAN}  Key: 0xb380c21b89e68f16aa92f33262748ab47e9bec7e49aefa380c4f2e830fc50e11${NC}\n"

echo -e "${BOLD}${YELLOW}SCRIPTS:${NC}\n"
echo -e "  ${CYAN}./start.sh${NC}     - Start everything (run on every new terminal)"
echo -e "  ${CYAN}./demo.sh${NC}      - Full presentation demo with tampering detection"
echo -e "  ${CYAN}./commands.sh${NC}  - This help reference\n"
}

# If run with --help or no args, show help
if [ "$1" == "--help" ] || [ "$1" == "-h" ] || [ -z "$1" ]; then
    show_help
    exit 0
fi

# Otherwise pass all args to cli.py
python cli.py "$@"
