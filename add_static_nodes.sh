#!/bin/bash
# =============================================================================
# add_static_nodes.sh - Add persistent peer reconnection to an EXISTING
# network using Geth v1.13+ config.toml format with ZERO data loss.
#
# WHY THIS EXISTS:
# Geth v1.13+ deprecated static-nodes.json in favor of [Node.P2P] StaticNodes
# inside a Geth TOML config file.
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

  local toml="[Node.P2P]\nStaticNodes = [\n"
  local first=1
  for enode in "$@"; do
    if [ $first -eq 0 ]; then toml="${toml},\n"; fi
    toml="${toml}  \"${enode}\""
    first=0
  done
  toml="${toml}\n]\n"

  echo -e "$toml" > "${target_dir}/config.toml"
  # Also write to parent geth-data directory for standard config lookup
  echo -e "$toml" > "geth-data/${node_name}/config.toml"
  echo -e "${GREEN}  ✓ Wrote ${target_dir}/config.toml${NC}"
}

echo -e "${YELLOW}Writing config.toml with StaticNodes for each node...${NC}"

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
