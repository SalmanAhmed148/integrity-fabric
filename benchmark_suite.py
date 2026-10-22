#!/usr/bin/env python3
"""
Integrity Fabric - Comprehensive Benchmarking Suite
Run this script to collect performance metrics for your FYP thesis.

Usage:
    python benchmark_suite.py --all
    python benchmark_suite.py --blockchain
    python benchmark_suite.py --ipfs
    python benchmark_suite.py --crypto
    python benchmark_suite.py --workflow
"""

import time
import json
import statistics
import argparse
import sys
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any

# Add project to path
sys.path.insert(0, str(Path(__file__).parent))

from app.backend.connector import BlockchainConnector
from app.backend.orchestrator import EvidenceOrchestrator
from app.backend.hasher import FileHasher
from app.backend import crypto_utils


class BenchmarkResult:
    """Store benchmark results."""
    
    def __init__(self, name: str):
        self.name = name
        self.measurements: List[float] = []
        self.metadata: Dict[str, Any] = {}
    
    def add(self, duration: float, **metadata):
        """Add a measurement."""
        self.measurements.append(duration)
        self.metadata.update(metadata)
    
    @property
    def count(self) -> int:
        return len(self.measurements)
    
    @property
    def min(self) -> float:
        return min(self.measurements) if self.measurements else 0
    
    @property
    def max(self) -> float:
        return max(self.measurements) if self.measurements else 0
    
    @property
    def mean(self) -> float:
        return statistics.mean(self.measurements) if self.measurements else 0
    
    @property
    def median(self) -> float:
        return statistics.median(self.measurements) if self.measurements else 0
    
    @property
    def stdev(self) -> float:
        return statistics.stdev(self.measurements) if len(self.measurements) > 1 else 0
    
    def to_dict(self) -> Dict:
        return {
            'name': self.name,
            'count': self.count,
            'min_ms': round(self.min * 1000, 2),
            'max_ms': round(self.max * 1000, 2),
            'mean_ms': round(self.mean * 1000, 2),
            'median_ms': round(self.median * 1000, 2),
            'stdev_ms': round(self.stdev * 1000, 2),
            'metadata': self.metadata
        }


class IntegrityFabricBenchmark:
    """Main benchmarking class."""
    
    def __init__(self):
        self.results: Dict[str, BenchmarkResult] = {}
        self.connector = None
        self.orchestrator = None
    
    def setup(self):
        """Initialize connections."""
        print("Setting up benchmark environment...")
        
        # Load contract address
        from dotenv import load_dotenv
        load_dotenv()
        
        contract_address = os.getenv('CONTRACT_ADDRESS')
        if not contract_address:
            raise ValueError("CONTRACT_ADDRESS not found in .env")
        
        # Initialize orchestrator
        self.orchestrator = EvidenceOrchestrator(
            contract_address=contract_address,
            blockchain_url='http://localhost:8545',
            ipfs_host='localhost',
            ipfs_port=5001
        )
        self.orchestrator.initialize_contract(contract_address)
        
        print(f"Connected to blockchain: {self.orchestrator.connector.connect()}")
        print(f"IPFS status: {self.orchestrator.storage.test_connection()}")
        print()
    
    # ==================== BLOCKCHAIN BENCHMARKS ====================
    
    def benchmark_add_evidence(self, iterations: int = 10) -> BenchmarkResult:
        """Benchmark evidence submission to blockchain."""
        result = BenchmarkResult("add_evidence")
        
        print(f"Benchmarking addEvidence() with {iterations} iterations...")
        
        for i in range(iterations):
            try:
                start = time.perf_counter()
                
                receipt = self.orchestrator.connector.add_evidence(
                    case_id=f"BENCH-CASE-{i}",
                    file_hash="a" * 64,  # Dummy hash
                    ipfs_cid=f"QmBench{i}"
                )
                
                duration = time.perf_counter() - start
                
                result.add(duration, 
                          tx_hash=receipt.transaction_hash,
                          gas_used=receipt.gas_used,
                          block_number=receipt.block_number)
                
                print(f"  Iteration {i+1}: {duration*1000:.2f}ms (gas: {receipt.gas_used})")
                
            except Exception as e:
                print(f"  Iteration {i+1}: FAILED - {e}")
        
        self.results['add_evidence'] = result
        return result
    
    def benchmark_custody_transfer(self, iterations: int = 10) -> BenchmarkResult:
        """Benchmark custody transfer operations."""
        result = BenchmarkResult("custody_transfer")
        
        print(f"Benchmarking custody transfer with {iterations} iterations...")
        
        # First, create an evidence item
        receipt = self.orchestrator.connector.add_evidence(
            case_id="BENCH-TRANSFER",
            file_hash="b" * 64,
            ipfs_cid="QmTransferTest"
        )
        evidence_id = self.orchestrator.connector.get_evidence_count()
        
        # Get a test address
        test_address = "0x71C63166Ad23Df2f20a12219E55556d950feecA0"
        
        for i in range(iterations):
            try:
                # Initiate transfer
                start = time.perf_counter()
                
                init_receipt = self.orchestrator.connector.initiate_custody_transfer(
                    evidence_id=evidence_id,
                    to_address=test_address,
                    reason=f"Benchmark transfer {i}"
                )
                
                init_duration = time.perf_counter() - start
                
                result.add(init_duration,
                          tx_hash=init_receipt.transaction_hash,
                          gas_used=init_receipt.gas_used)
                
                print(f"  Iteration {i+1}: {init_duration*1000:.2f}ms (gas: {init_receipt.gas_used})")
                
                # Cancel to reset
                self.orchestrator.connector.cancel_custody_transfer(evidence_id)
                
            except Exception as e:
                print(f"  Iteration {i+1}: FAILED - {e}")
        
        self.results['custody_transfer'] = result
        return result
    
    def benchmark_analysis_report(self, iterations: int = 5) -> BenchmarkResult:
        """Benchmark analysis report submission."""
        result = BenchmarkResult("analysis_report")
        
        print(f"Benchmarking submitAnalysisReport() with {iterations} iterations...")
        
        # Create evidence first
        self.orchestrator.connector.add_evidence(
            case_id="BENCH-ANALYSIS",
            file_hash="c" * 64,
            ipfs_cid="QmAnalysisTest"
        )
        evidence_id = self.orchestrator.connector.get_evidence_count()
        
        for i in range(iterations):
            try:
                start = time.perf_counter()
                
                receipt = self.orchestrator.connector.submit_analysis_report(
                    evidence_id=evidence_id,
                    report_cid=f"QmReport{i}",
                    findings=f"Benchmark analysis report {i}"
                )
                
                duration = time.perf_counter() - start
                
                result.add(duration,
                          tx_hash=receipt.transaction_hash,
                          gas_used=receipt.gas_used)
                
                print(f"  Iteration {i+1}: {duration*1000:.2f}ms (gas: {receipt.gas_used})")
                
            except Exception as e:
                print(f"  Iteration {i+1}: FAILED - {e}")
        
        self.results['analysis_report'] = result
        return result
    
    # ==================== CRYPTOGRAPHIC BENCHMARKS ====================
    
    def benchmark_hashing(self, file_sizes_mb: List[int] = [1, 10, 100]) -> BenchmarkResult:
        """Benchmark SHA-256 hashing performance."""
        result = BenchmarkResult("sha256_hashing")
        
        print(f"Benchmarking SHA-256 hashing...")
        
        hasher = FileHasher()
        
        for size_mb in file_sizes_mb:
            # Create test file
            test_file = Path(f"/tmp/bench_hash_{size_mb}mb.bin")
            
            print(f"  Creating {size_mb}MB test file...")
            with open(test_file, 'wb') as f:
                f.write(b'0' * (size_mb * 1024 * 1024))
            
            # Benchmark
            start = time.perf_counter()
            file_hash = hasher.calculate_hash(test_file)
            duration = time.perf_counter() - start
            
            result.add(duration,
                      file_size_mb=size_mb,
                      hash=file_hash[:16] + "...")
            
            throughput = size_mb / duration
            
            print(f"  {size_mb}MB: {duration*1000:.2f}ms ({throughput:.2f} MB/s)")
            
            # Cleanup
            test_file.unlink()
        
        self.results['sha256_hashing'] = result
        return result
    
    def benchmark_encryption(self, file_sizes_mb: List[int] = [1, 10, 100]) -> BenchmarkResult:
        """Benchmark AES-256-GCM encryption/decryption."""
        result = BenchmarkResult("aes256_encryption")
        
        print(f"Benchmarking AES-256-GCM encryption...")
        
        key = crypto_utils.load_key_from_env()
        
        for size_mb in file_sizes_mb:
            # Create test file
            test_file = Path(f"/tmp/bench_enc_{size_mb}mb.bin")
            encrypted_file = Path(f"/tmp/bench_enc_{size_mb}mb.enc")
            decrypted_file = Path(f"/tmp/bench_enc_{size_mb}mb.dec")
            
            print(f"  Creating {size_mb}MB test file...")
            with open(test_file, 'wb') as f:
                f.write(b'0' * (size_mb * 1024 * 1024))
            
            # Benchmark encryption
            start = time.perf_counter()
            crypto_utils.encrypt_file(str(test_file), str(encrypted_file), key)
            enc_duration = time.perf_counter() - start
            
            # Benchmark decryption
            start = time.perf_counter()
            crypto_utils.decrypt_file(str(encrypted_file), str(decrypted_file), key)
            dec_duration = time.perf_counter() - start
            
            result.add(enc_duration,
                      operation='encrypt',
                      file_size_mb=size_mb)
            result.add(dec_duration,
                      operation='decrypt',
                      file_size_mb=size_mb)
            
            enc_throughput = size_mb / enc_duration
            dec_throughput = size_mb / dec_duration
            
            print(f"  {size_mb}MB: Encrypt {enc_duration*1000:.2f}ms ({enc_throughput:.2f} MB/s), "
                  f"Decrypt {dec_duration*1000:.2f}ms ({dec_throughput:.2f} MB/s)")
            
            # Cleanup
            test_file.unlink()
            encrypted_file.unlink()
            decrypted_file.unlink()
        
        self.results['aes256_encryption'] = result
        return result
    
    # ==================== IPFS BENCHMARKS ====================
    
    def benchmark_ipfs_upload(self, file_sizes_mb: List[int] = [1, 10, 100]) -> BenchmarkResult:
        """Benchmark IPFS upload performance."""
        result = BenchmarkResult("ipfs_upload")
        
        print(f"Benchmarking IPFS upload...")
        
        for size_mb in file_sizes_mb:
            # Create test file
            test_file = Path(f"/tmp/bench_ipfs_{size_mb}mb.bin")
            
            print(f"  Creating {size_mb}MB test file...")
            with open(test_file, 'wb') as f:
                f.write(b'0' * (size_mb * 1024 * 1024))
            
            # Benchmark upload
            start = time.perf_counter()
            ipfs_result = self.orchestrator.storage.upload_file(str(test_file))
            duration = time.perf_counter() - start
            
            result.add(duration,
                      file_size_mb=size_mb,
                      cid=ipfs_result['cid'])
            
            throughput = size_mb / duration
            
            print(f"  {size_mb}MB: {duration*1000:.2f}ms ({throughput:.2f} MB/s) - CID: {ipfs_result['cid'][:20]}...")
            
            # Cleanup
            test_file.unlink()
        
        self.results['ipfs_upload'] = result
        return result
    
    # ==================== END-TO-END WORKFLOW ====================
    
    def benchmark_full_submission(self, iterations: int = 5) -> BenchmarkResult:
        """Benchmark complete evidence submission workflow."""
        result = BenchmarkResult("full_submission")
        
        print(f"Benchmarking complete evidence submission workflow...")
        
        for i in range(iterations):
            # Create test file
            test_file = Path(f"/tmp/bench_full_{i}.pdf")
            test_file.write_text(f"Benchmark evidence {i}")
            
            try:
                start = time.perf_counter()
                
                # Full workflow: hash → encrypt → IPFS → blockchain
                submission = self.orchestrator.submit_evidence(
                    file_path=str(test_file),
                    case_id=f"BENCH-FULL-{i}"
                )
                
                duration = time.perf_counter() - start
                
                result.add(duration,
                          evidence_id=submission.evidence_id,
                          tx_hash=submission.transaction_hash,
                          gas_used=submission.gas_used)
                
                print(f"  Iteration {i+1}: {duration*1000:.2f}ms "
                      f"(ID: {submission.evidence_id}, Gas: {submission.gas_used})")
                
            except Exception as e:
                print(f"  Iteration {i+1}: FAILED - {e}")
            
            finally:
                test_file.unlink(missing_ok=True)
        
        self.results['full_submission'] = result
        return result
    
    # ==================== REPORT GENERATION ====================
    
    def generate_report(self, output_file: str = "benchmark_results.json"):
        """Generate benchmark report."""
        
        report = {
            'timestamp': datetime.now().isoformat(),
            'system_info': {
                'python_version': sys.version,
                'platform': sys.platform
            },
            'benchmarks': {name: result.to_dict() for name, result in self.results.items()}
        }
        
        # Save JSON
        with open(output_file, 'w') as f:
            json.dump(report, f, indent=2)
        
        print(f"\n{'='*60}")
        print("BENCHMARK SUMMARY")
        print(f"{'='*60}")
        
        for name, result in self.results.items():
            print(f"\n{name}:")
            print(f"  Count: {result.count}")
            print(f"  Mean: {result.mean*1000:.2f}ms")
            print(f"  Median: {result.median*1000:.2f}ms")
            print(f"  Min: {result.min*1000:.2f}ms")
            print(f"  Max: {result.max*1000:.2f}ms")
            print(f"  StDev: {result.stdev*1000:.2f}ms")
        
        print(f"\n{'='*60}")
        print(f"Full report saved to: {output_file}")
        
        return report
    
    def generate_visualization(self):
        """Generate matplotlib visualizations."""
        try:
            import matplotlib.pyplot as plt
            
            fig, axes = plt.subplots(2, 2, figsize=(12, 10))
            fig.suptitle('Integrity Fabric Performance Benchmarks', fontsize=16)
            
            # Plot 1: Blockchain operations
            ax = axes[0, 0]
            blockchain_ops = ['add_evidence', 'custody_transfer', 'analysis_report']
            means = [self.results[op].mean * 1000 for op in blockchain_ops if op in self.results]
            labels = [op.replace('_', '\n') for op in blockchain_ops if op in self.results]
            ax.bar(labels, means, color='steelblue')
            ax.set_ylabel('Time (ms)')
            ax.set_title('Blockchain Operations')
            
            # Plot 2: Cryptographic operations (file size vs time)
            ax = axes[0, 1]
            if 'sha256_hashing' in self.results:
                # Extract file sizes and times from measurements
                hash_sizes = []
                hash_times = []
                for i, m in enumerate(self.results['sha256_hashing'].measurements):
                    size = self.results['sha256_hashing'].metadata.get('file_size_mb', [])
                    if isinstance(size, list) and i < len(size):
                        hash_sizes.append(size[i])
                    else:
                        hash_sizes.append([1, 10, 100][i % 3])  # Default sizes
                    hash_times.append(m * 1000)
                ax.plot(hash_sizes, hash_times, marker='o', label='SHA-256', color='blue')
            
            if 'aes256_encryption' in self.results:
                # Separate encrypt and decrypt
                enc_sizes = []
                enc_times = []
                dec_sizes = []
                dec_times = []
                for i, m in enumerate(self.results['aes256_encryption'].measurements):
                    op = self.results['aes256_encryption'].metadata.get('operation', '')
                    size = self.results['aes256_encryption'].metadata.get('file_size_mb', [])
                    if isinstance(size, list) and i // 2 < len(size):
                        s = size[i // 2]
                    else:
                        s = [1, 10, 100][(i // 2) % 3]
                    
                    if op == 'encrypt' or (i % 2 == 0):
                        enc_sizes.append(s)
                        enc_times.append(m * 1000)
                    else:
                        dec_sizes.append(s)
                        dec_times.append(m * 1000)
                
                if enc_sizes:
                    ax.plot(enc_sizes, enc_times, marker='s', label='AES Encrypt', color='green')
                if dec_sizes:
                    ax.plot(dec_sizes, dec_times, marker='^', label='AES Decrypt', color='orange')
            
            ax.set_xlabel('File Size (MB)')
            ax.set_ylabel('Time (ms)')
            ax.set_title('Cryptographic Operations')
            ax.legend()
            ax.grid(True, alpha=0.3)
            
            # Plot 3: IPFS operations
            ax = axes[1, 0]
            if 'ipfs_upload' in self.results:
                ipfs_sizes = []
                ipfs_times = []
                for i, m in enumerate(self.results['ipfs_upload'].measurements):
                    size = self.results['ipfs_upload'].metadata.get('file_size_mb', [])
                    if isinstance(size, list) and i < len(size):
                        ipfs_sizes.append(size[i])
                    else:
                        ipfs_sizes.append([1, 10, 100][i % 3])
                    ipfs_times.append(m * 1000)
                ax.plot(ipfs_sizes, ipfs_times, marker='s', label='Upload', color='green', linewidth=2)
            
            ax.set_xlabel('File Size (MB)')
            ax.set_ylabel('Time (ms)')
            ax.set_title('IPFS Operations')
            ax.legend()
            ax.grid(True, alpha=0.3)
            
            # Plot 4: Gas usage
            ax = axes[1, 1]
            gas_data = []
            gas_labels = []
            for op in ['add_evidence', 'custody_transfer', 'analysis_report']:
                if op in self.results:
                    # Get gas from first measurement's metadata
                    gas = self.results[op].metadata.get('gas_used', 0)
                    if gas:
                        gas_data.append(gas)
                        gas_labels.append(op.replace('_', '\n'))
            if gas_data:
                bars = ax.bar(gas_labels, gas_data, color=['steelblue', 'coral', 'green'])
                # Add value labels on bars
                for bar, val in zip(bars, gas_data):
                    ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 500,
                           f'{val:,}', ha='center', va='bottom', fontsize=9)
            ax.set_ylabel('Gas Used')
            ax.set_title('Gas Consumption by Operation')
            
            plt.tight_layout()
            plt.savefig('benchmark_results.png', dpi=300, bbox_inches='tight')
            print("Visualization saved to: benchmark_results.png")
            
        except ImportError:
            print("matplotlib not installed. Skipping visualization.")
        except Exception as e:
            print(f"Visualization error: {e}")
            print("Data is still valid in benchmark_results.json")


def main():
    parser = argparse.ArgumentParser(description='Integrity Fabric Benchmarking Suite')
    parser.add_argument('--all', action='store_true', help='Run all benchmarks')
    parser.add_argument('--blockchain', action='store_true', help='Benchmark blockchain operations')
    parser.add_argument('--ipfs', action='store_true', help='Benchmark IPFS operations')
    parser.add_argument('--crypto', action='store_true', help='Benchmark cryptographic operations')
    parser.add_argument('--workflow', action='store_true', help='Benchmark end-to-end workflows')
    parser.add_argument('--iterations', type=int, default=10, help='Number of iterations')
    parser.add_argument('--output', type=str, default='benchmark_results.json', help='Output file')
    
    args = parser.parse_args()
    
    benchmark = IntegrityFabricBenchmark()
    
    try:
        benchmark.setup()
        
        if args.all or args.blockchain:
            print("\n" + "="*60)
            print("BLOCKCHAIN BENCHMARKS")
            print("="*60)
            benchmark.benchmark_add_evidence(args.iterations)
            benchmark.benchmark_custody_transfer(args.iterations)
            benchmark.benchmark_analysis_report(5)
        
        if args.all or args.crypto:
            print("\n" + "="*60)
            print("CRYPTOGRAPHIC BENCHMARKS")
            print("="*60)
            benchmark.benchmark_hashing([1, 10, 100])
            benchmark.benchmark_encryption([1, 10, 100])
        
        if args.all or args.ipfs:
            print("\n" + "="*60)
            print("IPFS BENCHMARKS")
            print("="*60)
            benchmark.benchmark_ipfs_upload([1, 10, 100])
        
        if args.all or args.workflow:
            print("\n" + "="*60)
            print("END-TO-END WORKFLOW BENCHMARKS")
            print("="*60)
            benchmark.benchmark_full_submission(5)
        
        # Generate reports
        benchmark.generate_report(args.output)
        benchmark.generate_visualization()
        
    except Exception as e:
        print(f"Benchmark failed: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
