#!/bin/bash
# Integrity Fabric - Install Refactored Files
# This script copies the refactored files to the correct locations

set -e

echo "=========================================="
echo "Integrity Fabric - Install Refactored Files"
echo "=========================================="
echo ""

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

# Check if we're in the right directory
if [ ! -f "cli.py" ]; then
    echo -e "${RED}Error: cli.py not found. Run this from integrity-fabric root directory.${NC}"
    exit 1
fi

# Create necessary directories
echo -e "${YELLOW}Creating directories...${NC}"
mkdir -p app/web/templates/evidence
mkdir -p backup_original

# Backup original files
echo -e "${YELLOW}Backing up original files...${NC}"
[ -f app/backend/connector.py ] && cp app/backend/connector.py backup_original/connector.py.bak
[ -f app/web/routes.py ] && cp app/web/routes.py backup_original/routes.py.bak
[ -f app/web/admin.py ] && cp app/web/admin.py backup_original/admin.py.bak
[ -f app/web/templates/evidence/evidence_detail.html ] && cp app/web/templates/evidence/evidence_detail.html backup_original/evidence_detail.html.bak
echo -e "${GREEN}✓ Backups created in backup_original/${NC}"

# Copy refactored Python files
echo -e "${YELLOW}Installing refactored Python files...${NC}"

if [ -f "/mnt/agents/output/refactored/connector.py" ]; then
    cp /mnt/agents/output/refactored/connector.py app/backend/connector.py
    echo -e "${GREEN}✓ app/backend/connector.py${NC}"
else
    echo -e "${RED}✗ connector.py not found in refactored directory${NC}"
fi

if [ -f "/mnt/agents/output/refactored/routes.py" ]; then
    cp /mnt/agents/output/refactored/routes.py app/web/routes.py
    echo -e "${GREEN}✓ app/web/routes.py${NC}"
else
    echo -e "${RED}✗ routes.py not found in refactored directory${NC}"
fi

if [ -f "/mnt/agents/output/refactored/admin.py" ]; then
    cp /mnt/agents/output/refactored/admin.py app/web/admin.py
    echo -e "${GREEN}✓ app/web/admin.py${NC}"
else
    echo -e "${RED}✗ admin.py not found in refactored directory${NC}"
fi

# Copy templates
echo -e "${YELLOW}Installing templates...${NC}"

if [ -f "/mnt/agents/output/refactored/templates/evidence/evidence_detail.html" ]; then
    cp /mnt/agents/output/refactored/templates/evidence/evidence_detail.html app/web/templates/evidence/
    echo -e "${GREEN}✓ evidence_detail.html${NC}"
else
    echo -e "${RED}✗ evidence_detail.html not found${NC}"
fi

if [ -f "/mnt/agents/output/refactored/templates/evidence/analysis_form.html" ]; then
    cp /mnt/agents/output/refactored/templates/evidence/analysis_form.html app/web/templates/evidence/
    echo -e "${GREEN}✓ analysis_form.html${NC}"
else
    echo -e "${RED}✗ analysis_form.html not found${NC}"
fi

# Verify syntax
echo ""
echo -e "${YELLOW}Verifying Python syntax...${NC}"
python3 -m py_compile app/backend/connector.py app/web/routes.py app/web/admin.py 2>/dev/null && \
    echo -e "${GREEN}✓ All files compile successfully${NC}" || \
    echo -e "${RED}✗ Syntax error detected${NC}"

# Check imports
echo ""
echo -e "${YELLOW}Verifying imports...${NC}"
if grep -q "from app.backend.connector import" app/web/routes.py; then
    echo -e "${GREEN}✓ routes.py import correct${NC}"
else
    echo -e "${RED}✗ routes.py import issue${NC}"
fi

if grep -q "from app.backend.connector import" app/web/admin.py; then
    echo -e "${GREEN}✓ admin.py import correct${NC}"
else
    echo -e "${RED}✗ admin.py import issue${NC}"
fi

# List installed files
echo ""
echo -e "${YELLOW}Installed files:${NC}"
ls -la app/backend/connector.py app/web/routes.py app/web/admin.py
ls -la app/web/templates/evidence/

echo ""
echo "=========================================="
echo -e "${GREEN}Installation complete!${NC}"
echo "=========================================="
echo ""
echo "Next steps:"
echo "1. Restart the portal:"
echo "   pkill -f run_portal.py"
echo "   python3 run_portal.py"
echo ""
echo "2. Or if using a production server:"
echo "   sudo systemctl restart integrity-fabric"
echo ""
echo "3. Test the portal at http://127.0.0.1:5050"
echo ""
