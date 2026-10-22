#!/bin/bash
# Quick Start After Restoration

cd ~/Documents/integrity-fabric
source venv/bin/activate

# Ensure Python path
export PYTHONPATH=$(pwd):$PYTHONPATH

echo "Starting Integrity Fabric..."
echo ""

# Check if Docker is running
if ! docker-compose ps | grep -q "Up"; then
    echo "Starting Docker containers..."
    docker-compose up -d
    echo "Waiting for initialization..."
    sleep 15
fi

echo "Starting web portal..."
echo "Access at: http://127.0.0.1:5050"
echo ""
python run_portal.py
