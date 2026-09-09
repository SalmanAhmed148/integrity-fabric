#!/bin/bash

# =============================================================================
# Integrity Fabric - Startup Script
# =============================================================================

# Ensure the shared swarm key is in place for all IPFS nodes
SWARM_KEY_FILE="./ipfs-data/swarm.key"
if [ ! -f "$SWARM_KEY_FILE" ]; then
    echo "Generating shared IPFS swarm key..."
    ipfs swarm keygen > "$SWARM_KEY_FILE"
    cp "$SWARM_KEY_FILE" ./ipfs-data/police/swarm.key
    cp "$SWARM_KEY_FILE" ./ipfs-data/forensic/swarm.key
    cp "$SWARM_KEY_FILE" ./ipfs-data/court/swarm.key
fi

# Ensure keystores and passphrase are in place
if [ ! -d "./keystores" ]; then
    echo "Error: ./keystores directory not found. Please generate keystores first."
    exit 1
fi

if [ ! -f "./keystores/passphrase.txt" ]; then
    echo "Error: ./keystores/passphrase.txt not found. Please create it."
    exit 1
fi

# Start the Docker Compose setup
echo "Starting Integrity Fabric network..."
docker-compose up -d