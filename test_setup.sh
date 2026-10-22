#!/bin/bash
# Integrity Fabric - Test Environment Setup Script
# This script helps you quickly set up a test environment for the new features

set -e

echo "=========================================="
echo "Integrity Fabric - Test Setup"
echo "=========================================="
echo ""

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Check if we're in the right directory
if [ ! -f "cli.py" ]; then
    echo -e "${RED}Error: cli.py not found. Run this from integrity-fabric root directory.${NC}"
    exit 1
fi

echo -e "${YELLOW}Step 1: Checking Python syntax...${NC}"
python3 -m py_compile app/backend/connector.py app/web/routes.py app/web/admin.py 2>/dev/null && echo -e "${GREEN}✓ Syntax OK${NC}" || echo -e "${RED}✗ Syntax Error${NC}"

echo ""
echo -e "${YELLOW}Step 2: Checking required files...${NC}"

files=(
    "app/backend/connector.py"
    "app/web/routes.py"
    "app/web/admin.py"
    "app/web/templates/evidence/evidence_detail.html"
    "app/web/templates/evidence/analysis_form.html"
)

for file in "${files[@]}"; do
    if [ -f "$file" ]; then
        echo -e "${GREEN}✓ $file exists${NC}"
    else
        echo -e "${RED}✗ $file MISSING${NC}"
    fi
done

echo ""
echo -e "${YELLOW}Step 3: Checking Docker services...${NC}"

if docker-compose ps | grep -q "Up"; then
    echo -e "${GREEN}✓ Docker services running${NC}"
    docker-compose ps --format "table {{.Name}}\t{{.Status}}"
else
    echo -e "${RED}✗ Docker services not running${NC}"
    echo "Run: docker-compose up -d"
fi

echo ""
echo -e "${YELLOW}Step 4: Checking blockchain connection...${NC}"

if python3 cli.py status 2>/dev/null | grep -q "Connected"; then
    echo -e "${GREEN}✓ Blockchain connected${NC}"
    python3 cli.py status | head -10
else
    echo -e "${RED}✗ Blockchain not connected${NC}"
    echo "Check if nodes are running: docker-compose logs geth-police"
fi

echo ""
echo -e "${YELLOW}Step 5: Checking contract deployment...${NC}"

if grep -q "CONTRACT_ADDRESS=0x" .env 2>/dev/null; then
    CONTRACT=$(grep CONTRACT_ADDRESS .env | cut -d= -f2)
    echo -e "${GREEN}✓ Contract deployed at: $CONTRACT${NC}"
else
    echo -e "${RED}✗ Contract not deployed${NC}"
    echo "Run: python3 deploy.py"
fi

echo ""
echo "=========================================="
echo "Setup Summary"
echo "=========================================="

echo ""
echo "Next steps:"
echo "1. If all checks pass, start the portal:"
echo "   python3 run_portal.py"
echo ""
echo "2. Open browser: http://127.0.0.1:5050"
echo ""
echo "3. Follow the testing guide:"
echo "   - Phase 1: Create test accounts"
echo "   - Phase 2: Submit test evidence"
echo "   - Phase 3-10: Test each feature"
echo ""
echo "4. Key test accounts to create:"
echo "   - chief (Chief)"
echo "   - police_admin (Police Dept Admin)"
echo "   - forensic_admin (Forensic Lab Admin)"
echo "   - judge_amina (Judge + Chief Justice)"
echo "   - registrar (Court Registrar)"
echo "   - det_bilal (Detective)"
echo "   - analyst_farah (Forensic Analyst)"
echo "   - det_zara (Second Detective)"
echo ""

# Check if portal is running
if curl -s http://127.0.0.1:5050 > /dev/null 2>&1; then
    echo -e "${GREEN}✓ Portal is running at http://127.0.0.1:5050${NC}"
else
    echo -e "${YELLOW}! Portal not detected at http://127.0.0.1:5050${NC}"
    echo "Start it with: python3 run_portal.py"
fi

echo ""
echo "=========================================="
