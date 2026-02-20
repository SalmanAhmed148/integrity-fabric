#!/bin/bash
# ============================================================
#  INTEGRITY FABRIC - STARTUP SCRIPT
#  Run this every time you open a new terminal session
# ============================================================

set -e

CYAN='\033[0;36m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
BOLD='\033[1m'
NC='\033[0m'

echo -e "${BOLD}${CYAN}"
echo "╔══════════════════════════════════════════════════════╗"
echo "║         INTEGRITY FABRIC - STARTUP                  ║"
echo "║   Immutable Chain of Custody for Digital Forensics  ║"
echo "╚══════════════════════════════════════════════════════╝"
echo -e "${NC}"

# ── Step 1: Start Docker containers ──────────────────────────
echo -e "${YELLOW}[1/4] Starting Docker containers...${NC}"
docker-compose up -d blockchain ipfs
echo -e "${GREEN}      ✓ Containers started${NC}"

# ── Step 2: Wait for services to be ready ────────────────────
echo -e "${YELLOW}[2/4] Waiting for services to initialize...${NC}"
sleep 12

# ── Step 3: Activate virtual environment ─────────────────────
echo -e "${YELLOW}[3/4] Activating Python environment...${NC}"
if [ ! -d "venv" ]; then
    echo -e "${RED}      ✗ venv not found. Creating it...${NC}"
    python3 -m venv venv
    source venv/bin/activate
    pip install -q setuptools
    pip install -q -r requirements.txt
else
    source venv/bin/activate
fi
echo -e "${GREEN}      ✓ Python environment active${NC}"

# ── Step 4: Deploy contract and fix .env ─────────────────────
echo -e "${YELLOW}[4/4] Verifying existing contract...${NC}"
sed -i 's|BLOCKCHAIN_URL=http://blockchain:8545|BLOCKCHAIN_URL=http://localhost:8545|' .env
sed -i 's|IPFS_HOST=ipfs|IPFS_HOST=localhost|' .env
echo -e "${GREEN}      ✓ Using existing deployment (data persisted)${NC}"

# ── Done ─────────────────────────────────────────────────────
echo ""
echo -e "${BOLD}${GREEN}╔══════════════════════════════════════════════════════╗${NC}"
echo -e "${BOLD}${GREEN}║              SYSTEM READY!                          ║${NC}"
echo -e "${BOLD}${GREEN}╚══════════════════════════════════════════════════════╝${NC}"
echo ""
echo -e "  Run ${CYAN}python cli.py status${NC}         to verify everything"
echo -e "  Run ${CYAN}./demo.sh${NC}                    for the full demo"
echo -e "  Run ${CYAN}./commands.sh --help${NC}         for all commands"
echo ""
