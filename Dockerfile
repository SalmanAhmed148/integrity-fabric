# =============================================================================
# Integrity Fabric - Node Image
# Bundles: geth (Clique PoA), IPFS (Kubo), Python backend/CLI
# =============================================================================

FROM python:3.11-slim

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    curl \
    git \
    wget \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# --- geth (Clique PoA capable) ---
COPY --from=ethereum/client-go:v1.13.0 /usr/local/bin/geth /usr/local/bin/geth
RUN geth version

# --- IPFS (Kubo) ---
RUN wget https://dist.ipfs.tech/kubo/v0.22.0/kubo_v0.22.0_linux-amd64.tar.gz && \
    tar -xvf kubo_v0.22.0_linux-amd64.tar.gz && \
    mv kubo/ipfs /usr/local/bin/ && \
    rm -rf kubo* && \
    ipfs --version

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN pip install py-solc-x && \
    python -c "from solcx import install_solc; install_solc('0.8.19')"

COPY . .

# Startup script - replaces the old inline `sh -c "..."` command in
# docker-compose.yml, which was fragile (nested quoting/escaping across
# && and & in one YAML folded scalar) and was silently truncating geth's
# arguments (--networkid, --nodiscover, --mine, --unlock never applied).
COPY start-node.sh /app/start-node.sh
RUN chmod +x /app/start-node.sh

RUN mkdir -p \
    evidence \
    retrieved \
    logs \
    ipfs-data \
    geth-data

ENV PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    GETH_DATA_DIR=/app/geth-data \
    IPFS_PATH=/app/ipfs-data \
    IPFS_DATA_DIR=/app/ipfs-data

# NODE_ROLE is set per-service in docker-compose.yml (police|forensic|court)
CMD ["/app/start-node.sh"]

LABEL com.docker.compose.image.builder=classic