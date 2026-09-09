#!/bin/bash
# =============================================================================
# add_static_nodes.sh - Add persistent peer reconnection to an EXISTING
# network, with ZERO data loss.
#
# WHY THIS EXISTS:
# Your current start-node.sh relies entirely on a bash loop calling
# admin_addPeer every 5s AFTER geth has already booted. That's a real gap:
# for the first several seconds of every restart - and any time the loop
# has to re-establish a dropped connection - this node has 0 peers by
# design, not by accident. static-nodes.json fixes this at the geth level:
# geth reconnects to listed peers immediately on boot and keeps retrying
# automatically for the life of the process, with no bash loop involved.
#
# THE MISTAKE THAT MADE THIS LOOK BROKEN BEFORE:
# static-nodes.json must live at <datadir>/geth/static-nodes.json - note
# the nested `geth/` subdirectory. A file placed at <datadir>/static-nodes.json
# (one level too high) is silently ignored by geth, which is
# indistinguishable from "this feature doesn't work" unless you know to
# check the exact path. Current geth docs confirm the feature is fully
# supported at the correct path.
#
# This script only WRITES A FILE into your existing, already-initialized
# geth-data/*/geth/ directories - it does not touch chaindata, does not
# require `docker-compose down -v`, and does not lose any on-chain state.
# You only need to restart the containers afterward for geth to pick it up.
#
# Usage:
#   ./add_static_nodes.sh
#   docker-compose restart
# =============================================================================

set -eo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

if [ ! -f .env ]; then
  echo -e "${RED}Error: .env not found. Run this from the integrity-fabric repo root.${NC}"
  exit 1
fi

source .env

if [ -z "${POLICE_ENODE:-}" ] || [ -z "${FORENSIC_ENODE:-}" ] || [ -z "${COURT_ENODE:-}" ]; then
  echo -e "${RED}Error: One or more of POLICE_ENODE/FORENSIC_ENODE/COURT_ENODE is empty in .env.${NC}"
  echo -e "${RED}Re-run setup_network.sh's enode-discovery step first, or check .env manually.${NC}"
  exit 1
fi

write_static_nodes() {
  local node_name=$1
  shift
  local target_dir="geth-data/${node_name}/geth"

  if [ ! -d "$target_dir" ]; then
    echo -e "${RED}  ✗ ${target_dir} does not exist - is this node initialized? Skipping.${NC}"
    return 1
  fi

  local json="["
  local first=1
  for enode in "$@"; do
    if [ $first -eq 0 ]; then json="${json},"; fi
    json="${json}\n  \"${enode}\""
    first=0
  done
  json="${json}\n]"

  echo -e "$json" > "${target_dir}/static-nodes.json"
  echo -e "${GREEN}  ✓ Wrote ${target_dir}/static-nodes.json${NC}"
}

echo -e "${YELLOW}Writing static-nodes.json for each node (pointing at the other two)...${NC}"

write_static_nodes "police"   "$FORENSIC_ENODE" "$COURT_ENODE"
write_static_nodes "forensic" "$POLICE_ENODE"   "$COURT_ENODE"
write_static_nodes "court"    "$POLICE_ENODE"   "$FORENSIC_ENODE"

echo ""
echo -e "${GREEN}Done. No chain data was touched.${NC}"
echo -e "${YELLOW}Restart the containers now for geth to pick this up:${NC}"
echo -e "  docker-compose restart"
echo ""
echo -e "${YELLOW}Then verify peering came up fast and stayed up:${NC}"
echo -e "  docker exec police-node geth attach --exec \"admin.peers.length\" http://127.0.0.1:8545"
echo -e "  docker exec forensic-node geth attach --exec \"admin.peers.length\" http://127.0.0.1:8545"
echo -e "  docker exec court-node geth attach --exec \"admin.peers.length\" http://127.0.0.1:8545"
