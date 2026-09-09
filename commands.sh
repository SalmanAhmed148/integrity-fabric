#!/bin/bash

# =============================================================================
# Integrity Fabric - Helper Commands
# =============================================================================

# Generate a new Ethereum account and store the keystore
generate_account() {
    local node_name=$1
    local datadir="./geth-data/$node_name"
    mkdir -p "$datadir"
    geth account new --datadir "$datadir"
}

# Extract the enode URL from a running Geth node
get_enode() {
    local node_name=$1
    local ip=$2
    local port=30303
    admin_node_info=$(curl -s -X POST --data '{"jsonrpc":"2.0","method":"admin_nodeInfo","params":[],"id":1}' http://$ip:8545)
    enode=$(echo "$admin_node_info" | jq -r '.result.enode')
    echo "Enode for $node_name: $enode"
}

# Reset the entire network (WARNING: Deletes all data!)
reset_network() {
    echo "WARNING: This will delete all Geth and IPFS data!"
    read -p "Are you sure? (y/n) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        rm -rf ./geth-data/*
        rm -rf ./ipfs-data/*
        rm -rf ./keystores/*
        rm -rf ./evidence/*
        rm -rf ./retrieved/*
        rm -rf ./logs/*
        echo "Network reset complete."
    else
        echo "Reset cancelled."
    fi
}

# Print usage instructions
usage() {
    echo "Usage: $0 [generate_account|get_enode|reset_network]"
    echo "  generate_account <node_name>  - Generate a new Ethereum account for a node (e.g., police)"
    echo "  get_enode <node_name> <ip>     - Get the enode URL for a running Geth node (e.g., police 172.20.0.10)"
    echo "  reset_network                  - Reset the entire network (WARNING: Deletes all data!)"
}

# Main script logic
case "$1" in
    generate_account)
        generate_account "$2"
        ;;
    get_enode)
        get_enode "$2" "$3"
        ;;
    reset_network)
        reset_network
        ;;
    *)
        usage
        ;;
esac