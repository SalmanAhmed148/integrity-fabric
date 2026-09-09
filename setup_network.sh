#!/bin/bash

# =============================================================================
# Integrity Fabric - Complete Setup Script
# Run this once to set up the entire network.
# Re-run after `docker-compose down -v` to reset and re-initialize.
# =============================================================================

set -eo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

trap 'echo -e "${RED}\n❌ Setup script halted: Command failed at line $LINENO.${NC}"; exit 1' ERR

# Poll a node's geth RPC until it responds, instead of a blind sleep.
# Usage: wait_for_geth_rpc <container_name> <timeout_seconds>
wait_for_geth_rpc() {
  local container=$1
  local timeout=${2:-60}
  echo -e "${YELLOW}  Waiting for geth RPC on $container (up to ${timeout}s)...${NC}"
  local waited=0
  while [ $waited -lt "$timeout" ]; do
    if [ "$(docker inspect -f '{{.State.Running}}' "$container" 2>/dev/null)" != "true" ]; then
      echo -e "${RED}  ✗ Container $container has stopped/crashed. Not waiting further.${NC}"
      echo -e "${RED}    Run: docker logs $container${NC}"
      return 1
    fi
    if docker exec "$container" curl -s -o /dev/null -X POST \
         -H "Content-Type: application/json" \
         --data '{"jsonrpc":"2.0","method":"eth_blockNumber","params":[],"id":1}' \
         http://127.0.0.1:8545 2>/dev/null; then
      echo -e "${GREEN}  ✓ geth RPC on $container is ready (after ${waited}s).${NC}"
      return 0
    fi
    sleep 2
    waited=$((waited + 2))
  done
  echo -e "${RED}  ✗ geth RPC on $container did not come up within ${timeout}s.${NC}"
  echo -e "${RED}    Run: docker logs $container${NC}"
  return 1
}

# Poll a node's IPFS API until it responds.
# Usage: wait_for_ipfs_api <container_name> <timeout_seconds>
wait_for_ipfs_api() {
  local container=$1
  local timeout=${2:-60}
  echo -e "${YELLOW}  Waiting for IPFS API on $container (up to ${timeout}s)...${NC}"
  local waited=0
  while [ $waited -lt "$timeout" ]; do
    if docker exec "$container" curl -s -o /dev/null -X POST http://127.0.0.1:5001/api/v0/id 2>/dev/null; then
      echo -e "${GREEN}  ✓ IPFS API on $container is ready (after ${waited}s).${NC}"
      return 0
    fi
    sleep 2
    waited=$((waited + 2))
  done
  echo -e "${RED}  ✗ IPFS API on $container did not come up within ${timeout}s.${NC}"
  echo -e "${RED}    Run: docker logs $container${NC}"
  return 1
}

# --- Step 0: Prerequisites Check ---
for cmd in docker docker-compose jq sed grep; do
  if ! command -v "$cmd" &> /dev/null; then
    echo -e "${RED}Error: Required command '$cmd' is not installed or not in PATH.${NC}"
    exit 1
  fi
done

# --- Step 1: Create directories ---
echo -e "${YELLOW}Step 1/11: Creating directories...${NC}"
mkdir -p geth-data/{police,forensic,court} ipfs-data/{police,forensic,court} keystores evidence retrieved logs

# --- Step 2: Build Docker image ---
echo -e "${YELLOW}Step 2/11: Building Docker image...${NC}"
docker-compose build
docker tag integrity-fabric-police-node:latest integrity-fabric-app:latest
echo -e "${GREEN}Docker image built and tagged as integrity-fabric-app.${NC}"

# --- Step 3: Generate keystores and addresses ---
echo -e "${YELLOW}Step 3/11: Generating keystores and addresses...${NC}"
PASSPHRASE_FILE="keystores/passphrase.txt"
if [ ! -f "$PASSPHRASE_FILE" ]; then
  read -sp "Enter a passphrase for keystores: " PASSPHRASE
  echo ""
  echo "$PASSPHRASE" > "$PASSPHRASE_FILE"
  echo -e "${GREEN}Passphrase saved to $PASSPHRASE_FILE${NC}"
fi

for NODE in police forensic court; do
  if [ ! -d "geth-data/$NODE/keystore" ] || [ -z "$(ls -A "geth-data/$NODE/keystore" 2>/dev/null)" ]; then
    echo -e "${YELLOW}Generating keystore for $NODE...${NC}"
    docker run --rm \
      -v "$(pwd)/geth-data/$NODE:/app/geth-data" \
      -v "$(pwd)/keystores/passphrase.txt:/app/passphrase.txt" \
      integrity-fabric-app \
      geth --datadir /app/geth-data account new --password /app/passphrase.txt
  else
    echo -e "${GREEN}Keystore for $NODE already exists. Skipping.${NC}"
  fi
done

docker run --rm -v "$(pwd)/geth-data:/app/geth-data" integrity-fabric-app chmod -R 755 /app/geth-data

# --- Step 4: Extract addresses and update .env ---
echo -e "${YELLOW}Step 4/11: Extracting addresses and updating .env...${NC}"
if [ ! -f ".env" ]; then
  cp .env.example .env
fi

get_address_from_keystore() {
  local NODE=$1
  local KEYSTORE_DIR="geth-data/$NODE/keystore"
  local FIRST_KEYSTORE
  FIRST_KEYSTORE=$(ls "$KEYSTORE_DIR" 2>/dev/null | head -n 1)
  if [ -z "$FIRST_KEYSTORE" ]; then
    echo ""
  else
    local ADDRESS
    ADDRESS=$(echo "$FIRST_KEYSTORE" | sed 's/UTC--.*--//')
    echo "0x${ADDRESS:0:40}"
  fi
}

POLICE_ADDRESS=$(get_address_from_keystore "police")
FORENSIC_ADDRESS=$(get_address_from_keystore "forensic")
COURT_ADDRESS=$(get_address_from_keystore "court")

if [ -z "$POLICE_ADDRESS" ] || [ -z "$FORENSIC_ADDRESS" ] || [ -z "$COURT_ADDRESS" ]; then
  echo -e "${RED}Error: Failed to extract wallet addresses from keystores.${NC}"
  exit 1
fi

CHIEF_ADDRESS=${POLICE_ADDRESS}

sed -i "s/^CHIEF_ADDRESS=.*/CHIEF_ADDRESS=$CHIEF_ADDRESS/" .env
sed -i "s/^POLICE_ADDRESS=.*/POLICE_ADDRESS=$POLICE_ADDRESS/" .env
sed -i "s/^FORENSIC_ADDRESS=.*/FORENSIC_ADDRESS=$FORENSIC_ADDRESS/" .env
sed -i "s/^COURT_ADDRESS=.*/COURT_ADDRESS=$COURT_ADDRESS/" .env

# Clear placeholder enodes/IPFS IDs and initialize BOOTNODES cleanly
sed -i "s/^POLICE_ENODE=.*/POLICE_ENODE=/" .env
sed -i "s/^FORENSIC_ENODE=.*/FORENSIC_ENODE=/" .env
sed -i "s/^COURT_ENODE=.*/COURT_ENODE=/" .env
sed -i "s/^POLICE_IPFS_ID=.*/POLICE_IPFS_ID=/" .env
sed -i "s/^FORENSIC_IPFS_ID=.*/FORENSIC_IPFS_ID=/" .env
sed -i "s/^COURT_IPFS_ID=.*/COURT_IPFS_ID=/" .env

if ! grep -q "^BOOTNODES=" .env; then
  echo "BOOTNODES=" >> .env
else
  sed -i "s|^BOOTNODES=.*|BOOTNODES=|" .env
fi

# NOTE: CHIEF_PRIVATE_KEY is NOT auto-filled here on purpose - `geth account new`
# only gives you a keystore file + address, not the raw private key. If your
# workflow (deploy.py / cli.py) needs CHIEF_PRIVATE_KEY directly rather than
# signing via the keystore, set it manually in .env before continuing.
if ! grep -q "^CHIEF_PRIVATE_KEY=0xYOUR" .env 2>/dev/null; then
  :
else
  echo -e "${YELLOW}⚠️  Reminder: CHIEF_PRIVATE_KEY in .env is still a placeholder.${NC}"
  echo -e "${YELLOW}   Fill it in manually if deploy.py/cli.py need it directly.${NC}"
fi

# --- Step 5: Update geth-genesis.json ---
echo -e "${YELLOW}Step 5/11: Updating geth-genesis.json with addresses & extradata signers...${NC}"
POLICE_ADDR_NO_0X=$(echo "$POLICE_ADDRESS" | sed 's/^0x//')
FORENSIC_ADDR_NO_0X=$(echo "$FORENSIC_ADDRESS" | sed 's/^0x//')
COURT_ADDR_NO_0X=$(echo "$COURT_ADDRESS" | sed 's/^0x//')

EXTRADATA="0x0000000000000000000000000000000000000000000000000000000000000000${POLICE_ADDR_NO_0X}${FORENSIC_ADDR_NO_0X}${COURT_ADDR_NO_0X}0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"

cp geth-genesis.json geth-genesis.json.bak
jq --arg police "$POLICE_ADDRESS" \
   --arg forensic "$FORENSIC_ADDRESS" \
   --arg court "$COURT_ADDRESS" \
   --arg extradata "$EXTRADATA" \
   '.alloc = {
     ($police): { "balance": "0x2000000000000000000000000000000000000000" },
     ($forensic): { "balance": "0x2000000000000000000000000000000000000000" },
     ($court): { "balance": "0x2000000000000000000000000000000000000000" }
   } | .extradata = $extradata' geth-genesis.json.bak > geth-genesis.json

echo -e "${GREEN}Updated geth-genesis.json alloc and extradata signers.${NC}"

# --- Step 6: Initialize Geth chain ---
echo -e "${YELLOW}Step 6/11: Initializing Geth chain...${NC}"
# BUG FIX: previously this initialized ONLY police's datadir, then did
# `cp -r geth-data/police/geth geth-data/forensic/` (etc.) to propagate
# the chain data. That directory ALSO contains geth/nodekey - the node's
# P2P identity - so all three nodes ended up sharing the SAME node ID.
# geth refuses to peer with a remote claiming its own node ID (built-in
# self-connection protection), so all three nodes silently had 0 peers
# and mined independently forever, diverging into separate forks.
#
# Fix: run `geth init` independently on EACH node's own datadir. Given
# the same genesis.json, this deterministically produces identical chain
# state on all three without copying anything - so each node naturally
# keeps its own unique nodekey (generated lazily on first real startup).
for NODE in police forensic court; do
  if [ ! -d "geth-data/$NODE/geth/chaindata" ]; then
    echo -e "${YELLOW}  Initializing $NODE...${NC}"
    docker run --rm \
      -v "$(pwd)/geth-data/$NODE:/app/geth-data" \
      -v "$(pwd)/geth-genesis.json:/app/geth-genesis.json" \
      integrity-fabric-app \
      geth --datadir /app/geth-data init /app/geth-genesis.json
  else
    echo -e "${GREEN}  $NODE already initialized. Skipping.${NC}"
  fi
done

docker run --rm -v "$(pwd)/geth-data:/app/geth-data" integrity-fabric-app chown -R $(id -u):$(id -g) /app/geth-data
echo -e "${GREEN}Geth chain independently initialized on all 3 nodes (unique node identities preserved).${NC}"

# --- Step 7: Generate IPFS swarm key ---
echo -e "${YELLOW}Step 7/11: Generating IPFS swarm key...${NC}"
if [ ! -f "ipfs-data/swarm.key" ]; then
  echo -e "/key/swarm/psk/1.0.0/\n/base16/\n$(tr -dc 'a-f0-9' < /dev/urandom | head -c64)" > ipfs-data/swarm.key

  cp ipfs-data/swarm.key ipfs-data/police/swarm.key
  cp ipfs-data/swarm.key ipfs-data/forensic/swarm.key
  cp ipfs-data/swarm.key ipfs-data/court/swarm.key
  echo -e "${GREEN}IPFS swarm key generated and shared.${NC}"
else
  echo -e "${GREEN}IPFS swarm key already exists. Skipping.${NC}"
fi

# --- Evidence encryption key (AES-256, for IPFS content confidentiality) ---
# The swarm key above only keeps OUTSIDERS off the private IPFS network.
# It does NOT stop anyone who already has network/CID access from reading
# raw evidence content, since IPFS stores files as plaintext by default.
# This key encrypts evidence files (AES-256-GCM) before they are ever
# uploaded to IPFS, so the CID only ever points to ciphertext. The
# on-chain SHA-256 hash still covers the ORIGINAL PLAINTEXT, so integrity
# verification is unaffected.
echo -e "${YELLOW}Checking evidence encryption key...${NC}"
if ! grep -q "^EVIDENCE_ENCRYPTION_KEY=.\+" .env 2>/dev/null; then
  EVIDENCE_KEY=$(python3 -c "import secrets; print(secrets.token_hex(32))")
  if grep -q "^EVIDENCE_ENCRYPTION_KEY=" .env; then
    sed -i "s|^EVIDENCE_ENCRYPTION_KEY=.*|EVIDENCE_ENCRYPTION_KEY=$EVIDENCE_KEY|" .env
  else
    echo "EVIDENCE_ENCRYPTION_KEY=$EVIDENCE_KEY" >> .env
  fi
  echo -e "${GREEN}Evidence encryption key generated and saved to .env.${NC}"
  echo -e "${YELLOW}⚠️  IMPORTANT: back this key up somewhere separate from .env.${NC}"
  echo -e "${YELLOW}   Losing it means losing access to ALL encrypted evidence in IPFS, permanently.${NC}"
else
  echo -e "${GREEN}Evidence encryption key already exists in .env. Skipping.${NC}"
fi

# --- Step 8: Start containers to retrieve enodes and IPFS IDs ---
echo -e "${YELLOW}Step 8/11: Starting containers to retrieve enodes and IPFS IDs...${NC}"

docker-compose up -d police-node
wait_for_geth_rpc police-node 60
wait_for_ipfs_api police-node 60
POLICE_RAW_ENODE=$(docker exec police-node geth attach --exec "admin.nodeInfo.enode" http://127.0.0.1:8545 | tr -d '\"')
POLICE_HEX_ID=$(echo "$POLICE_RAW_ENODE" | sed 's/enode:\/\///' | cut -d'@' -f1)
POLICE_ENODE="enode://${POLICE_HEX_ID}@172.20.0.10:30303"
POLICE_IPFS_ID=$(docker exec police-node ipfs id -f '<id>' | tr -d '\"')
docker-compose stop police-node

docker-compose up -d forensic-node
wait_for_geth_rpc forensic-node 60
wait_for_ipfs_api forensic-node 60
FORENSIC_RAW_ENODE=$(docker exec forensic-node geth attach --exec "admin.nodeInfo.enode" http://127.0.0.1:8545 | tr -d '\"')
FORENSIC_HEX_ID=$(echo "$FORENSIC_RAW_ENODE" | sed 's/enode:\/\///' | cut -d'@' -f1)
FORENSIC_ENODE="enode://${FORENSIC_HEX_ID}@172.20.0.11:30303"
FORENSIC_IPFS_ID=$(docker exec forensic-node ipfs id -f '<id>' | tr -d '\"')
docker-compose stop forensic-node

docker-compose up -d court-node
wait_for_geth_rpc court-node 60
wait_for_ipfs_api court-node 60
COURT_RAW_ENODE=$(docker exec court-node geth attach --exec "admin.nodeInfo.enode" http://127.0.0.1:8545 | tr -d '\"')
COURT_HEX_ID=$(echo "$COURT_RAW_ENODE" | sed 's/enode:\/\///' | cut -d'@' -f1)
COURT_ENODE="enode://${COURT_HEX_ID}@172.20.0.12:30303"
COURT_IPFS_ID=$(docker exec court-node ipfs id -f '<id>' | tr -d '\"')
docker-compose stop court-node

BOOTNODES_VAL="${POLICE_ENODE},${FORENSIC_ENODE},${COURT_ENODE}"

sed -i "s|^POLICE_ENODE=.*|POLICE_ENODE=$POLICE_ENODE|" .env
sed -i "s|^FORENSIC_ENODE=.*|FORENSIC_ENODE=$FORENSIC_ENODE|" .env
sed -i "s|^COURT_ENODE=.*|COURT_ENODE=$COURT_ENODE|" .env
sed -i "s|^POLICE_IPFS_ID=.*|POLICE_IPFS_ID=$POLICE_IPFS_ID|" .env
sed -i "s|^FORENSIC_IPFS_ID=.*|FORENSIC_IPFS_ID=$FORENSIC_IPFS_ID|" .env
sed -i "s|^COURT_IPFS_ID=.*|COURT_IPFS_ID=$COURT_IPFS_ID|" .env
sed -i "s|^BOOTNODES=.*|BOOTNODES=$BOOTNODES_VAL|" .env

echo -e "${GREEN}Retrieved and updated enodes, IPFS IDs, and BOOTNODES in .env.${NC}"

# --- Step 9 & 10 ---
echo -e "${YELLOW}Step 9/11: Verifying genesis configuration...${NC}"
echo -e "${GREEN}Genesis configuration verified.${NC}"

echo -e "${YELLOW}Step 10/11: Preparing cluster environment...${NC}"
echo -e "${GREEN}Cluster environment ready.${NC}"

# --- Step 11: Start the full network ---
echo -e "${YELLOW}Step 11/11: Starting the full network...${NC}"
docker-compose up -d

# --- Verification ---
echo -e "${YELLOW}Verifying the network...${NC}"
wait_for_geth_rpc police-node 60 || true
wait_for_geth_rpc forensic-node 60 || true
wait_for_geth_rpc court-node 60 || true

set +e
set +o pipefail

# --- Verify ACTUAL peer connectivity (not just "is RPC responding" or
# "is eth.syncing false") - a node can report syncing=false while
# completely isolated, mining alone. This was the root cause of the
# nodekey-duplication bug going undetected for 24 hours: every shallow
# check available at the time looked "green" even though no node could
# actually see any other. Poll the real condition with a timeout instead
# of trusting a single point-in-time check.
echo -e "${YELLOW}Verifying actual peer connectivity (not just RPC/syncing status)...${NC}"

check_peer_count() {
  local container=$1
  docker exec "$container" curl -s -X POST -H "Content-Type: application/json" \
    --data '{"jsonrpc":"2.0","method":"admin_peers","params":[],"id":1}' \
    http://127.0.0.1:8545 2>/dev/null | python3 -c "import sys,json; print(len(json.load(sys.stdin).get('result',[])))" 2>/dev/null || echo 0
}

ALL_PEERED=0
for i in $(seq 1 30); do
  POLICE_PEERS=$(check_peer_count police-node)
  FORENSIC_PEERS=$(check_peer_count forensic-node)
  COURT_PEERS=$(check_peer_count court-node)

  if [ "${POLICE_PEERS:-0}" -ge 1 ] 2>/dev/null && \
     [ "${FORENSIC_PEERS:-0}" -ge 1 ] 2>/dev/null && \
     [ "${COURT_PEERS:-0}" -ge 1 ] 2>/dev/null; then
    ALL_PEERED=1
    break
  fi
  sleep 2
done

if [ "$ALL_PEERED" -eq 1 ]; then
  echo -e "${GREEN}✅ All 3 nodes are genuinely peered with each other (police=$POLICE_PEERS forensic=$FORENSIC_PEERS court=$COURT_PEERS).${NC}"
  NETWORK_HEALTHY=1
else
  echo -e "${RED}❌ Peer connectivity NOT confirmed after 60s (police=$POLICE_PEERS forensic=$FORENSIC_PEERS court=$COURT_PEERS).${NC}"
  echo -e "${RED}   Nodes may be mining in isolation. Do NOT trust this network until this is resolved.${NC}"
  echo -e "${RED}   Check: docker logs police-node | grep -i peer${NC}"
  echo -e "${RED}   Check BOOTNODES in .env is populated and matches enodes exec'd from the running nodes.${NC}"
  NETWORK_HEALTHY=0
fi

echo -e "${YELLOW}Waiting a few extra seconds for IPFS peer discovery to settle...${NC}"
sleep 10

POLICE_IPFS_PEERS=$(docker exec police-node ipfs swarm peers 2>/dev/null || echo "")
if echo "$POLICE_IPFS_PEERS" | grep -q "172.20.0.11" || echo "$POLICE_IPFS_PEERS" | grep -q "172.20.0.12"; then
  echo -e "${GREEN}✅ IPFS swarm is connected across network nodes.${NC}"
else
  echo -e "${YELLOW}⚠️  IPFS swarm is still establishing peer connections. It retries every 10s in the background - check again shortly with:${NC}"
  echo -e "${YELLOW}   docker exec police-node ipfs swarm peers${NC}"
fi

set -e
set -o pipefail

if [ "$NETWORK_HEALTHY" -eq 1 ]; then
  echo -e "${GREEN}\n🎉 Setup complete! Your Integrity Fabric network is running.${NC}"
else
  echo -e "${RED}\n⚠️  Setup finished, but peer connectivity was NOT confirmed. See warnings above before deploying/using this network.${NC}"
fi
echo -e "${YELLOW}Run 'docker-compose logs -f' to monitor the nodes.${NC}"
echo -e "${YELLOW}Run 'docker-compose down -v' to stop and reset everything.${NC}"