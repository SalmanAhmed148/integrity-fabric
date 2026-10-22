#!/bin/bash
# Verify Integrity Fabric Restoration

echo "=========================================="
echo "VERIFYING INTEGRITY FABRIC RESTORATION"
echo "=========================================="
echo ""

cd ~/Documents/integrity-fabric

# Check critical files
echo "1. Checking critical files..."
files=(
    "app/backend/connector.py"
    "app/backend/orchestrator.py"
    "app/backend/hasher.py"
    "app/backend/storage.py"
    "app/backend/crypto_utils.py"
    "app/web/routes.py"
    "app/web/admin.py"
    "app/web/__init__.py"
    "contracts/ForensicRegistry.sol"
    "run_portal.py"
    "deploy.py"
    ".env"
    "docker-compose.yml"
)

all_present=true
for file in "${files[@]}"; do
    if [ -f "$file" ]; then
        echo "   ✓ $file"
    else
        echo "   ✗ MISSING: $file"
        all_present=false
    fi
done

echo ""
echo "2. Checking Python import..."
python3 -c "from app.web import create_app; print('   ✓ Import successful')" 2>&1 || echo "   ✗ Import failed - check PYTHONPATH"

echo ""
echo "3. Checking templates..."
template_count=$(ls app/web/templates/*.html 2>/dev/null | wc -l)
echo "   Found $template_count HTML templates"

echo ""
echo "4. Checking Docker..."
if docker-compose ps | grep -q "Up"; then
    echo "   ✓ Docker containers running"
    docker-compose ps --format "table {{.Name}}\t{{.Status}}"
else
    echo "   ✗ Docker containers not running"
    echo "   Run: docker-compose up -d"
fi

echo ""
echo "5. Checking virtual environment..."
if [ -d "venv" ]; then
    echo "   ✓ venv exists"
    if [ -f "venv/bin/activate" ]; then
        echo "   ✓ Activation script present"
    fi
else
    echo "   ✗ venv missing"
fi

echo ""
echo "=========================================="
if [ "$all_present" = true ]; then
    echo "✓ RESTORATION SUCCESSFUL - All files present"
    echo ""
    echo "Next steps:"
    echo "  1. source venv/bin/activate"
    echo "  2. docker-compose up -d (if not running)"
    echo "  3. python run_portal.py"
else
    echo "⚠ SOME FILES MISSING - Check output above"
fi
echo "=========================================="
