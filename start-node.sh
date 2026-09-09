#!/bin/bash
# =============================================================================
# start-node.sh - Node startup script for Integrity Fabric (v3 - hardened)
#
# ROOT CAUSE FOUND THIS SESSION: peer count alone is NOT sufficient to
# safely start mining. The previous version waited for
# `admin.peers.length >= 1` and then called miner_start - but a node can
# show a live peer connection while `eth.syncing` is STILL actively
# catching up its own chain in the background. If mining starts during
# that window, this node seals new blocks on top of its own STALE,
# pre-restart head instead of the real canonical tip - producing exactly
# the kind of fork/reorg confirmed in this session's logs
# (`drop=3 add=371`), even on a plain restart with no data wipe.
#
# THE FIX: gate mining on TWO independent conditions, not one:
#   1. Peer count >= 2 (both other nodes, not just one - stronger margin
#      than the previous >=1 threshold, since this network only has 3
#      nodes total)
#   2. eth.syncing === false, checked TWICE, 5 seconds apart (one clean
#      read isn't proof against a brief flap where syncing flickers false
#      then true again as the node ingests a late-arriving batch of
#      headers)
# Only when BOTH hold, for BOTH checks, does this node start mining.
#
# ALSO: this version expects static-nodes.json to already be present at
# <datadir>/geth/static-nodes.json (written by add_static_nodes.sh or by
# setup_network.sh on a fresh install) - geth reconnects to those peers
# automatically and immediately on boot, before this script's own
# admin_addPeer loop below even gets a chance to run. The admin_addPeer
# loop is kept as a redundant fallback, not the primary mechanism.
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

# --- 1. Init geth chain (idempotent) ---------------------------------------
if [ ! -d /app/geth-data/geth/chaindata ]; then
  echo "==> [geth] Initializing chain from genesis..."
  geth --datadir /app/geth-data init /app/geth-genesis.json
else
  echo "==> [geth] Chain already initialized, skipping."
fi

# --- 1a. Confirm static-nodes.json is present -------------------------------
STATIC_NODES_FILE="/app/geth-data/geth/static-nodes.json"
if [ -f "$STATIC_NODES_FILE" ]; then
  echo "==> [geth] static-nodes.json found - will reconnect to listed peers immediately on boot."
else
  echo "WARNING: [geth] No static-nodes.json at $STATIC_NODES_FILE." >&2
  echo "         This node will rely ONLY on the admin_addPeer loop below," >&2
  echo "         which is slower and less reliable after every restart." >&2
  echo "         Run add_static_nodes.sh from the host, then restart." >&2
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
  --http.api eth,net,web3,admin,miner
  --http.corsdomain "*"
  --http.vhosts "*"
  --networkid 1337
  --nodiscover
  --allow-insecure-unlock
)

if [ -n "$SELF_ADDRESS" ]; then
  GETH_ARGS+=(
    --unlock "$SELF_ADDRESS"
    --password /app/keystores/passphrase.txt
    --miner.etherbase "$SELF_ADDRESS"
  )
  echo "==> [geth] This node ($NODE_ROLE) will sign/mine as its OWN address: $SELF_ADDRESS (once peered AND synced)"
else
  echo "WARNING: ${SELF_ADDRESS_VAR} is empty - this node will start WITHOUT an unlocked account and WITHOUT a miner etherbase." >&2
fi

if [ -n "${BOOTNODES:-}" ]; then
  GETH_ARGS+=(--bootnodes "$BOOTNODES")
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

# --- 5a. admin_addPeer loop kept as a REDUNDANT fallback --------------------
# static-nodes.json (step 1a) is now the primary reconnection mechanism and
# takes effect before this loop even starts. This stays as a second line of
# defense in case static-nodes.json is missing or a peer's enode changed.
(
  PEER1_ENODE="${!PEER1_ENODE_VAR:-}"
  PEER2_ENODE="${!PEER2_ENODE_VAR:-}"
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

# --- 5b. Helper: read peer count and syncing status -------------------------
get_peer_count() {
  curl -s -X POST -H "Content-Type: application/json" \
    --data '{"jsonrpc":"2.0","method":"admin_peers","params":[],"id":1}' \
    http://127.0.0.1:8545 2>/dev/null \
    | python3 -c "import sys,json; print(len(json.load(sys.stdin).get('result',[])))" 2>/dev/null || echo 0
}

is_fully_synced() {
  # eth_syncing returns `false` (JSON literal) when fully synced, or an
  # object with progress fields while still syncing. We only care about
  # the boolean case here.
  local result
  result=$(curl -s -X POST -H "Content-Type: application/json" \
    --data '{"jsonrpc":"2.0","method":"eth_syncing","params":[],"id":1}' \
    http://127.0.0.1:8545 2>/dev/null \
    | python3 -c "import sys,json; r=json.load(sys.stdin).get('result'); print('true' if r is False else 'false')" 2>/dev/null || echo "false")
  echo "$result"
}

# --- 5c. Wait for peer connections (now requires BOTH other nodes) ---------
echo "==> [geth] Waiting for peer connections (need 2 - both other nodes)..."
PEERS_READY=0
for i in $(seq 1 90); do
  PEER_COUNT=$(get_peer_count)
  if [ "${PEER_COUNT:-0}" -ge 2 ] 2>/dev/null; then
    echo "==> [geth] Connected to $PEER_COUNT peer(s) (after ${i}s)."
    PEERS_READY=1
    break
  fi
  sleep 1
done
if [ "$PEERS_READY" -eq 0 ]; then
  echo "WARNING: [geth] Fewer than 2 peers after 90s (have: $(get_peer_count))." >&2
  echo "         Proceeding to the sync check anyway, but this is a bad sign -" >&2
  echo "         check static-nodes.json and BOOTNODES." >&2
fi

# --- 5d. THE ACTUAL FIX: wait for full sync, confirmed TWICE ----------------
# This is the check the previous version of this script was missing
# entirely. Peer count alone was proven insufficient this session.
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
    echo "==> [geth] Confirmed fully synced (2 consecutive checks, ~5s apart)."
    SYNC_CONFIRMED=1
    break
  fi
  sleep 5
done

if [ "$SYNC_CONFIRMED" -eq 0 ]; then
  echo "ERROR: [geth] Could not confirm full sync after 10 minutes." >&2
  echo "       Refusing to start mining - this node would risk building on" >&2
  echo "       a stale head and forking the chain again." >&2
  echo "       Check: docker exec $NODE_ROLE-node geth attach --exec eth.syncing http://127.0.0.1:8545" >&2
fi

# --- 5e. ONLY NOW start mining, with a background retry loop ---------------
start_mining_when_safe() {
  for i in $(seq 1 120); do
    PEER_COUNT=$(get_peer_count)
    SYNCED=$(is_fully_synced)
    if [ "${PEER_COUNT:-0}" -ge 2 ] 2>/dev/null && [ "$SYNCED" = "true" ]; then
      curl -s -X POST -H "Content-Type: application/json" \
        --data '{"jsonrpc":"2.0","method":"miner_start","params":[],"id":1}' \
        http://127.0.0.1:8545 >/dev/null 2>&1
      echo "==> [geth] Mining started (peers=$PEER_COUNT, synced=$SYNCED)."
      return 0
    fi
    sleep 2
  done
  echo "WARNING: [geth] Never confirmed peers+sync after 4 minutes - mining NOT started." >&2
  return 1
}

if [ "$SYNC_CONFIRMED" -eq 1 ] && [ "$PEERS_READY" -eq 1 ]; then
  curl -s -X POST -H "Content-Type: application/json" \
    --data '{"jsonrpc":"2.0","method":"miner_start","params":[],"id":1}' \
    http://127.0.0.1:8545 >/dev/null
  IS_MINING=$(curl -s -X POST -H "Content-Type: application/json" \
    --data '{"jsonrpc":"2.0","method":"eth_mining","params":[],"id":1}' \
    http://127.0.0.1:8545 | python3 -c "import sys,json; print(json.load(sys.stdin).get('result', False))" 2>/dev/null)
  if [ "$IS_MINING" = "True" ]; then
    echo "==> [geth] Mining confirmed started."
  else
    echo "ERROR: [geth] miner_start call sent but eth_mining still reports false." >&2
    start_mining_when_safe &
  fi
else
  echo "WARNING: [geth] Skipping immediate mining start (peers ready: $PEERS_READY, sync confirmed: $SYNC_CONFIRMED)." >&2
  echo "         Retrying safely in the background instead of guessing." >&2
  start_mining_when_safe &
fi

# --- 6. Wait for IPFS API to actually respond -------------------------------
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
if [ "$IPFS_READY" -eq 0 ]; then
  echo "ERROR: [ipfs] API never came up after 30s. Check 'docker logs' for this container." >&2
fi

# --- 7. Best-effort swarm connects to peers, retried in the background -----
(
  PEER1_ID="${!PEER1_ID_VAR:-}"
  PEER2_ID="${!PEER2_ID_VAR:-}"
  for i in $(seq 1 30); do
    if [ -n "$PEER1_ID" ]; then
      if ipfs swarm connect "/ip4/${PEER1_IP}/tcp/4001/ipfs/${PEER1_ID}" >/dev/null 2>&1; then
        echo "==> [ipfs] Connected to $PEER1_NAME ($PEER1_ID)"
      fi
    fi
    if [ -n "$PEER2_ID" ]; then
      if ipfs swarm connect "/ip4/${PEER2_IP}/tcp/4001/ipfs/${PEER2_ID}" >/dev/null 2>&1; then
        echo "==> [ipfs] Connected to $PEER2_NAME ($PEER2_ID)"
      fi
    fi
    sleep 10
  done
) &

# --- 8. Optional one-shot status print, non-fatal ---------------------------
if [ -n "${CONTRACT_ADDRESS:-}" ]; then
  python cli.py status || echo "WARNING: 'python cli.py status' failed (non-fatal)." >&2
fi

echo "=============================================================="
echo " Node '$NODE_ROLE' startup complete. Tailing geth+ipfs..."
echo "=============================================================="

# --- 9. Keep the container alive, but tied to the real processes -----------
wait -n "$GETH_PID" "$IPFS_PID"
EXIT_CODE=$?
echo "ERROR: a core process (geth or ipfs) exited. Container stopping." >&2
exit "$EXIT_CODE"
