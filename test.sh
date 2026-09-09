echo "--- Block number per node ---"
docker exec police-node geth attach --exec "eth.blockNumber" http://127.0.0.1:8545
docker exec forensic-node geth attach --exec "eth.blockNumber" http://127.0.0.1:8545
docker exec court-node geth attach --exec "eth.blockNumber" http://127.0.0.1:8545

echo "--- Peer count per node ---"
docker exec police-node geth attach --exec "admin.peers.length" http://127.0.0.1:8545
docker exec forensic-node geth attach --exec "admin.peers.length" http://127.0.0.1:8545
docker exec court-node geth attach --exec "admin.peers.length" http://127.0.0.1:8545

echo "--- Genesis hash match across all 3 (should be IDENTICAL) ---"
docker exec police-node geth attach --exec "eth.getBlock(0).hash" http://127.0.0.1:8545
docker exec forensic-node geth attach --exec "eth.getBlock(0).hash" http://127.0.0.1:8545
docker exec court-node geth attach --exec "eth.getBlock(0).hash" http://127.0.0.1:8545

echo "--- Does the deployment tx exist on police-node's current chain? ---"
docker exec police-node geth attach --exec "eth.getTransactionReceipt('0x1171caf99402d22d26d865fb1641566c4a413581')" http://127.0.0.1:8545
