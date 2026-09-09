#!/bin/bash
# =============================================================================
# start-node.sh - Node startup script for Integrity Fabric (v3.1 - Geth v1.13 hardened)
#
# Requires NODE_ROLE env var to be set to one of: police, forensic, court
# =============================================================================

set -euo pipefail

NODE_ROLE="${NODE_ROLE:?NODE_ROLE env var must be set (police|forensic|court)}"

case "$NODE_ROLE" in
  police)
    SELF_ADDRESS_VAR=POLICE_ADDRESS
    PEER1_IP=172.20.0.11; PEER1_ID_VAR=FORENSIC_IPFS_ID; PEER1_NAME=forensic; PEER1_ENODE_VAR=FORENSIC_ENODE
    PEER2_IP=172.20.0.12; PEER2_ID_VAR=COURT_IPFS_ID;    PEER2_NAME=court;    PEER2_ENODE_VAR=COURT_ENODE
    ;;
  forensic)
    SELF_ADDRESS_VAR=FORENSIC_ADDRESS
    PEER1_IP=172.20.0.10; PEER1_ID_VAR=POLICE_IPFS_ID; PEER1_NAME=police; PEER1_ENODE_VAR=POLICE_ENODE
    PEER2_IP=172.20.0.12; PEER2_ID_VAR=COURT_IPFS_ID;  PEER2_NAME=court;  PEER2_ENODE_VAR=COURT_ENODE
    ;;
  court)
    SELF_ADDRESS_VAR=COURT_ADDRESS
    PEER1_IP=172.20.0.10; PEER1_ID_VAR=POLICE_IPFS_ID;   PEER1_NAME=police;   PEER1_ENODE_VAR=POLICE_ENODE
    PEER2_IP=172.20.0.11; PEER2_ID_VAR=FORENSIC_IPFS_ID; PEER2_NAME=forensic; PEER2_ENODE_VAR=FORENSIC_ENODE
    ;;
  *)
    echo "FATAL: unknown NODE_ROLE '$NODE_ROLE' (expected police|forensic|court)" >&2
    exit 1
    ;;
esac

SELF_ADDRESS="${!SELF_ADDRESS_VAR:-}"

echo "=============================================================="
echo " Integrity Fabric - starting node: $NODE_ROLE"
echo "=============================================================="

# Signal handler for graceful shutdown
shutdown_handler() {
  echo "==> [shutdown] Received termination signal. Initiating graceful shutdown..."
  
  if [ -n "${GETH_PID:-}" ] && kill -0 "$GETH_PID" 2>/dev/null; then
    echo "==> [shutdown] Sending SIGTERM to Geth (PID $GETH_PID)..."
    kill -TERM "$GETH_PID" 2>/dev/null || true
  fi

  if [ -n "${IPFS_PID:-}" ] && kill -0 "$IPFS_PID" 2>/dev/null; then
    echo "==> [shutdown] Sending SIGTERM to IPFS (PID $IPFS_PID)..."
    kill -TERM "$IPFS_PID" 2>/dev/null || true
  fi

  if [ -n "${GETH_PID:-}" ]; then
    echo "==> [shutdown] Waiting for Geth to flush state and exit..."
    wait "$GETH_PID" 2>/dev/null || true
  fi

  if [ -n "${IPFS_PID:-}" ]; then
    echo "==> [shutdown] Waiting for IPFS to exit..."
    wait "$IPFS_PID" 2>/dev/null || true
  fi

  echo "==> [shutdown] All background services stopped cleanly."
  exit 0
}

trap 'shutdown_handler' SIGTERM SIGINT

# --- 1. Init geth chain (idempotent) ---------------------------------------
if [ ! -d /app/geth-data/geth/chaindata ]; then
  echo "==> [geth] Initializing chain from genesis..."
  geth --datadir /app/geth-data init /app/geth-genesis.json
else
  echo "==> [geth] Chain already initialized, skipping."
fi

# --- 1a. Confirm config.toml is present -----------------------------------
CONFIG_TOML="/app/geth-data/geth/config.toml"
if [ ! -f "$CONFIG_TOML" ] && [ -f "/app/geth-data/config.toml" ]; then
  CONFIG_TOML="/app/geth-data/config.toml"
fi

if [ -f "$CONFIG_TOML" ]; then
  echo "==> [geth] config.toml found at $CONFIG_TOML - static nodes active."
else
  echo "WARNING: [geth] No config.toml at $CONFIG_TOML." >&2
  echo "         Run add_static_nodes.sh from host if peering is slow." >&2
fi

# --- 2. Init IPFS repo (idempotent) -----------------------------------------
if [ ! -f /app/ipfs-data/config ]; then
  echo "==> [ipfs] Initializing repo..."
  ipfs init
else
  echo "==> [ipfs] Repo already initialized, skipping."
fi

echo "==> [ipfs] Configuring API to listen on all interfaces (container-internal only)..."
ipfs config Addresses.API /ip4/0.0.0.0/tcp/5001

# --- 3. Start IPFS daemon in background -------------------------------------
echo "==> [ipfs] Starting daemon..."
ipfs daemon --enable-pubsub-experiment &
IPFS_PID=$!

# --- 4. Start geth in background, WITHOUT --mine -----------------------------
echo "==> [geth] Starting node (mining will start only after peering AND full sync)..."

GETH_ARGS=(
  --datadir /app/geth-data
  --syncmode full
  --http
  --http.addr 0.0.0.0
  --http.port 8545
  --http.api eth,net,web3,admin,miner
  --http.corsdomain "*"
  --http.vhosts "*"
  --networkid 1337
  --nodiscover
  --allow-insecure-unlock
)

if [ -f "$CONFIG_TOML" ]; then
  GETH_ARGS+=(--config "$CONFIG_TOML")
fi

if [ -n "$SELF_ADDRESS" ]; then
  GETH_ARGS+=(
    --unlock "$SELF_ADDRESS"
    --password /app/keystores/passphrase.txt
    --miner.etherbase "$SELF_ADDRESS"
  )
  echo "==> [geth] This node ($NODE_ROLE) will sign/mine as its OWN address: $SELF_ADDRESS"
else
  echo "WARNING: ${SELF_ADDRESS_VAR} is empty - this node will start WITHOUT an unlocked account." >&2
fi

PEER1_ENODE="${!PEER1_ENODE_VAR:-}"
PEER2_ENODE="${!PEER2_ENODE_VAR:-}"
DYNAMIC_BOOTNODES=""

if [ -n "$PEER1_ENODE" ] && [ -n "$PEER2_ENODE" ]; then
  DYNAMIC_BOOTNODES="${PEER1_ENODE},${PEER2_ENODE}"
elif [ -n "$PEER1_ENODE" ]; then
  DYNAMIC_BOOTNODES="${PEER1_ENODE}"
elif [ -n "$PEER2_ENODE" ]; then
  DYNAMIC_BOOTNODES="${PEER2_ENODE}"
fi

FINAL_BOOTNODES="${BOOTNODES:-$DYNAMIC_BOOTNODES}"
if [ -n "$FINAL_BOOTNODES" ]; then
  GETH_ARGS+=(--bootnodes "$FINAL_BOOTNODES")
fi

geth "${GETH_ARGS[@]}" &
GETH_PID=$!

# --- 5. Wait for geth RPC to actually respond before doing anything else ---
echo "==> [geth] Waiting for RPC to come up..."
GETH_READY=0
for i in $(seq 1 30); do
  if curl -s -o /dev/null -X POST -H "Content-Type: application/json" \
       --data '{"jsonrpc":"2.0","method":"eth_blockNumber","params":[],"id":1}' \
       http://127.0.0.1:8545; then
    echo "==> [geth] RPC is up (after ${i}s)."
    GETH_READY=1
    break
  fi
  sleep 1
done
if [ "$GETH_READY" -eq 0 ]; then
  echo "ERROR: [geth] RPC never came up after 30s. Check 'docker logs' for this container." >&2
fi

# --- 5a. admin_addPeer loop kept as fallback -------------------------------
(
  for i in $(seq 1 60); do
    if [ -n "$PEER1_ENODE" ]; then
      curl -s -X POST -H "Content-Type: application/json" \
        --data "{\"jsonrpc\":\"2.0\",\"method\":\"admin_addPeer\",\"params\":[\"$PEER1_ENODE\"],\"id\":1}" \
        http://127.0.0.1:8545 >/dev/null 2>&1
    fi
    if [ -n "$PEER2_ENODE" ]; then
      curl -s -X POST -H "Content-Type: application/json" \
        --data "{\"jsonrpc\":\"2.0\",\"method\":\"admin_addPeer\",\"params\":[\"$PEER2_ENODE\"],\"id\":1}" \
        http://127.0.0.1:8545 >/dev/null 2>&1
    fi
    sleep 5
  done
) &

# --- 5b. Helper functions for peer & sync checks ----------------------------
get_peer_count() {
  curl -s -X POST -H "Content-Type: application/json" \
    --data '{"jsonrpc":"2.0","method":"admin_peers","params":[],"id":1}' \
    http://127.0.0.1:8545 2>/dev/null \
    | python3 -c "import sys,json; print(len(json.load(sys.stdin).get('result',[])))" 2>/dev/null || echo 0
}

is_fully_synced() {
  local result
  result=$(curl -s -X POST -H "Content-Type: application/json" \
    --data '{"jsonrpc":"2.0","method":"eth_syncing","params":[],"id":1}' \
    http://127.0.0.1:8545 2>/dev/null \
    | python3 -c "import sys,json; r=json.load(sys.stdin).get('result'); print('true' if r is False else 'false')" 2>/dev/null || echo "false")
  echo "$result"
}

# --- 5c. Wait for peer connections (need >= 1 peer to sync/mine safely) -----
echo "==> [geth] Waiting for peer connections..."
PEERS_READY=0
for i in $(seq 1 90); do
  PEER_COUNT=$(get_peer_count)
  if [ "${PEER_COUNT:-0}" -ge 1 ] 2>/dev/null; then
    echo "==> [geth] Connected to $PEER_COUNT peer(s) (after ${i}s)."
    PEERS_READY=1
    break
  fi
  sleep 1
done

# --- 5d. Wait for full sync, confirmed twice --------------------------------
echo "==> [geth] Waiting for full sync (eth.syncing == false), confirmed twice..."
SYNC_CONFIRMED=0
CONSECUTIVE_SYNCED=0
for i in $(seq 1 120); do
  SYNCED=$(is_fully_synced)
  if [ "$SYNCED" = "true" ]; then
    CONSECUTIVE_SYNCED=$((CONSECUTIVE_SYNCED + 1))
  else
    CONSECUTIVE_SYNCED=0
  fi

  if [ "$CONSECUTIVE_SYNCED" -ge 2 ]; then
    echo "==> [geth] Confirmed fully synced."
    SYNC_CONFIRMED=1
    break
  fi
  sleep 3
done

# --- 5e. Start mining when safe --------------------------------------------
start_mining_when_safe() {
  for i in $(seq 1 60); do
    PEER_COUNT=$(get_peer_count)
    SYNCED=$(is_fully_synced)
    if [ "${PEER_COUNT:-0}" -ge 1 ] 2>/dev/null && [ "$SYNCED" = "true" ]; then
      curl -s -X POST -H "Content-Type: application/json" \
        --data '{"jsonrpc":"2.0","method":"miner_start","params":[],"id":1}' \
        http://127.0.0.1:8545 >/dev/null 2>&1
      echo "==> [geth] Mining started (peers=$PEER_COUNT, synced=$SYNCED)."
      return 0
    fi
    sleep 3
  done
  echo "WARNING: [geth] Mining loop timed out - will continue without forcing mining." >&2
  return 1
}

if [ "$SYNC_CONFIRMED" -eq 1 ]; then
  curl -s -X POST -H "Content-Type: application/json" \
    --data '{"jsonrpc":"2.0","method":"miner_start","params":[],"id":1}' \
    http://127.0.0.1:8545 >/dev/null 2>&1
  echo "==> [geth] Mining start requested."
else
  start_mining_when_safe &
fi

# --- 6. Wait for IPFS API ---------------------------------------------------
echo "==> [ipfs] Waiting for API to come up..."
IPFS_READY=0
for i in $(seq 1 30); do
  if curl -s -o /dev/null -X POST http://127.0.0.1:5001/api/v0/id; then
    echo "==> [ipfs] API is up (after ${i}s)."
    IPFS_READY=1
    break
  fi
  sleep 1
done

# --- 7. IPFS peer connection loop -------------------------------------------
(
  PEER1_ID="${!PEER1_ID_VAR:-}"
  PEER2_ID="${!PEER2_ID_VAR:-}"
  for i in $(seq 1 20); do
    if [ -n "$PEER1_ID" ]; then
      ipfs swarm connect "/ip4/${PEER1_IP}/tcp/4001/ipfs/${PEER1_ID}" >/dev/null 2>&1 || true
    fi
    if [ -n "$PEER2_ID" ]; then
      ipfs swarm connect "/ip4/${PEER2_IP}/tcp/4001/ipfs/${PEER2_ID}" >/dev/null 2>&1 || true
    fi
    sleep 5
  done
) &

# --- 8. Contract health check with extended wait ----------------------------
if [ -n "${CONTRACT_ADDRESS:-}" ]; then
  echo "==> [health-check] Verifying contract availability..."
  STATUS_OK=0
  for attempt in $(seq 1 12); do
    if python3 cli.py status >/dev/null 2>&1; then
      echo "==> [health-check] Contract accessibility confirmed."
      STATUS_OK=1
      break
    fi
    echo "    Waiting for contract/node sync (attempt $attempt/12)..."
    sleep 5
  done
  if [ "$STATUS_OK" -eq 0 ]; then
    echo "WARNING: Contract health check timed out. Node will complete boot and sync in background." >&2
  fi
fi

echo "=============================================================="
echo " Node '$NODE_ROLE' startup complete. Tailing geth+ipfs..."
echo "=============================================================="

wait -n "$GETH_PID" "$IPFS_PID" || true
EXIT_CODE=$?
echo "ERROR: a core process (geth or ipfs) exited. Container stopping." >&2
exit "$EXIT_CODE"
