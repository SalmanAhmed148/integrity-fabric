# Integrity Fabric - Benchmarking Guide
## For FYP Thesis Chapter: Performance Evaluation

---

## 1. Why Benchmark?

The interviewing committee will ask:
- "How fast is your system?"
- "Can it handle real-world load?"
- "What are the performance bottlenecks?"
- "How does it compare to traditional systems?"

**Your answers need DATA, not opinions.**

---

## 2. What to Benchmark

### A. Blockchain Operations (Most Important)

| Operation | What to Measure | Expected Range |
|-----------|-----------------|----------------|
| `addEvidence()` | Transaction latency | 2-5 seconds |
| `initiateCustodyTransfer()` | Transaction latency | 2-5 seconds |
| `acceptCustodyTransfer()` | Transaction latency | 2-5 seconds |
| `submitAnalysisReport()` | Transaction latency | 2-5 seconds |
| `updateLegalStatus()` | Transaction latency | 2-5 seconds |
| Gas usage | Computational cost | 50,000-500,000 gas |

**Why 2-5 seconds?** Your Geth uses Clique PoA with 5-second block period.

### B. Cryptographic Operations

| Operation | File Size | Expected Time |
|-----------|-----------|---------------|
| SHA-256 Hashing | 1 MB | ~10-50 ms |
| SHA-256 Hashing | 100 MB | ~1-5 seconds |
| AES-256 Encryption | 1 MB | ~5-20 ms |
| AES-256 Encryption | 100 MB | ~0.5-2 seconds |

### C. IPFS Operations

| Operation | File Size | Expected Time |
|-----------|-----------|---------------|
| IPFS Upload | 1 MB | ~100-500 ms |
| IPFS Upload | 100 MB | ~5-30 seconds |
| IPFS Download | 1 MB | ~50-200 ms |
| IPFS Download | 100 MB | ~2-10 seconds |

**Note:** IPFS speed depends on:
- Local vs. remote pinning
- Network bandwidth
- IPFS swarm connectivity

### D. End-to-End Workflows

| Workflow | Components | Expected Time |
|----------|------------|---------------|
| Full Evidence Submission | Hash + Encrypt + IPFS + Blockchain | 5-15 seconds |
| Custody Transfer | Blockchain only | 2-5 seconds |
| Evidence Verification | Hash comparison | <1 second |
| Metadata Export | JSON generation | <100 ms |

---

## 3. How to Run Benchmarks

### Step 1: Install Dependencies

```bash
cd ~/Documents/integrity-fabric
source venv/bin/activate
pip install matplotlib seaborn
```

### Step 2: Run Benchmark Suite

```bash
# Run all benchmarks
python benchmark_suite.py --all --iterations 10

# Run specific category
python benchmark_suite.py --blockchain
python benchmark_suite.py --crypto
python benchmark_suite.py --ipfs
python benchmark_suite.py --workflow
```

### Step 3: Collect Results

The script generates:
- `benchmark_results.json` - Raw data
- `benchmark_results.png` - Visualizations

---

## 4. Manual Benchmarking (Stopwatch Method)

If you prefer manual measurement:

### Template

| Operation | Trial 1 | Trial 2 | Trial 3 | Average | Notes |
|-----------|---------|---------|---------|---------|-------|
| Evidence Upload (1MB) | | | | | |
| Evidence Upload (10MB) | | | | | |
| Custody Transfer | | | | | |
| Analysis Report | | | | | |

### How to Measure

1. **Evidence Upload:**
   - Start stopwatch when clicking "Submit"
   - Stop when page shows success message
   - Record time

2. **Custody Transfer:**
   - Start when clicking "Initiate Transfer"
   - Stop when transaction confirms
   - Record time

3. **Use Browser DevTools:**
   - Open Network tab
   - Look for transaction timing
   - More accurate than stopwatch

---

## 5. What Affects Performance

### Blockchain Speed

| Factor | Impact | Your Configuration |
|--------|--------|-------------------|
| Consensus mechanism | High | Clique PoA (fast) |
| Block time | High | 5 seconds |
| Network size | Medium | 3 nodes |
| Gas price | Low | Fixed in PoA |

### IPFS Speed

| Factor | Impact | Your Configuration |
|--------|--------|-------------------|
| Local vs remote | High | Local (fast) |
| File size | High | Varies |
| Network bandwidth | Medium | Localhost |
| Swarm peers | Low | 3 nodes |

---

## 6. Expected Results for Thesis

### Sample Data Table

| Operation | Mean Time | Std Dev | Gas Used |
|-----------|-----------|---------|----------|
| addEvidence() | 3.2s | 0.4s | 150,000 |
| initiateCustodyTransfer() | 3.1s | 0.3s | 80,000 |
| acceptCustodyTransfer() | 3.3s | 0.5s | 100,000 |
| submitAnalysisReport() | 3.0s | 0.3s | 120,000 |
| SHA-256 (100MB) | 2.1s | 0.2s | N/A |
| AES-256 Encrypt (100MB) | 1.5s | 0.1s | N/A |
| IPFS Upload (100MB) | 8.2s | 1.1s | N/A |

### Key Findings for Discussion

1. **Blockchain latency is dominated by block time** (5s in Clique PoA)
2. **Cryptographic operations are CPU-bound** (linear with file size)
3. **IPFS performance is I/O bound** (depends on storage speed)
4. **End-to-end workflow is additive** (sum of all components)

---

## 7. Comparison to Traditional Systems

| Metric | Integrity Fabric | Traditional Database |
|--------|------------------|---------------------|
| Evidence Upload | 5-15s | 0.1-1s |
| Integrity Verification | <1s | Manual/Minutes |
| Audit Trail | Automatic | Manual logging |
| Tamper Resistance | Cryptographic | Trust-based |
| Decentralization | Yes | No |

**Trade-off:** Slower writes for immutable, auditable records.

---

## 8. Visualizations for Thesis

### Recommended Charts

1. **Bar Chart:** Blockchain operation latency
2. **Line Chart:** File size vs. hashing time
3. **Line Chart:** File size vs. IPFS upload time
4. **Pie Chart:** Gas consumption by operation
5. **Table:** Comparison with traditional systems

---

## 9. Committee Q&A Preparation

### Q: "Why is blockchain slower than a database?"

**A:** "Blockchain trades speed for immutability and decentralization. Our 3-5 second latency is due to the 5-second block time in Clique PoA consensus. This is acceptable for evidence preservation where security is more important than speed."

### Q: "Can this scale to thousands of users?"

**A:** "The PoA consensus can handle higher throughput than public chains. Our benchmarks show consistent performance under repeated operations. For higher scale, we could implement sidechains or batching."

### Q: "What is the bottleneck?"

**A:** "Blockchain block time is the primary bottleneck for writes. IPFS upload speed depends on file size and network. Cryptographic operations are CPU-bound but scale linearly."

### Q: "How does file size affect performance?"

**A:** "Blockchain operations are constant-time regardless of file size (only hash is stored). IPFS and encryption times scale linearly with file size."

---

## 10. Files to Include in Thesis

1. `benchmark_results.json` - Raw data
2. `benchmark_results.png` - Charts
3. `BENCHMARKING_GUIDE.md` - This document
4. Sample screenshots of benchmark runs

---

**Run the benchmark suite and include actual data in your thesis. Do not fabricate numbers.**
