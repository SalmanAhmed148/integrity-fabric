#!/usr/bin/env python3
"""
Integrity Fabric - Large File Benchmarking Suite
Tests system performance with CCTV-sized files (1GB+).

Usage:
    python benchmark_large_files.py --all
    python benchmark_large_files.py --sizes 500 1000 2000
    python benchmark_large_files.py --quick
"""

import time
import json
import statistics
import argparse
import sys
import os
import psutil
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Tuple

sys.path.insert(0, str(Path(__file__).parent))

from app.backend.hasher import FileHasher
from app.backend import crypto_utils
from app.backend.orchestrator import EvidenceOrchestrator


class LargeFileBenchmark:
    """Benchmark system with large CCTV-sized files."""
    
    def __init__(self):
        self.results = {}
        self.orchestrator = None
    
    def setup(self):
        """Initialize connections."""
        print("Setting up large file benchmark...")
        
        from dotenv import load_dotenv
        load_dotenv()
        
        contract_address = os.getenv('CONTRACT_ADDRESS')
        if not contract_address:
            raise ValueError("CONTRACT_ADDRESS not found in .env")
        
        self.orchestrator = EvidenceOrchestrator(
            contract_address=contract_address,
            blockchain_url='http://localhost:8545',
            ipfs_host='localhost',
            ipfs_port=5001
        )
        self.orchestrator.initialize_contract(contract_address)
        
        print(f"Connected: {self.orchestrator.connector.connect()}")
        print(f"IPFS: {self.orchestrator.storage.test_connection()}")
        
        # Check disk space
        disk = psutil.disk_usage('/tmp')
        free_gb = disk.free / (1024**3)
        print(f"Available disk space: {free_gb:.2f} GB")
        print()
    
    def create_test_file(self, size_mb: int, path: Path) -> Tuple[Path, float]:
        """Create a test file of specified size."""
        print(f"  Creating {size_mb}MB test file...")
        
        start = time.time()
        
        # Write in chunks to avoid memory issues
        chunk_size = 10 * 1024 * 1024  # 10MB chunks
        chunks_needed = (size_mb * 1024 * 1024) // chunk_size
        
        with open(path, 'wb') as f:
            for i in range(chunks_needed):
                f.write(os.urandom(chunk_size))
                if i % 10 == 0:
                    print(f"    Progress: {i}/{chunks_needed} chunks", end='\r')
        
        creation_time = time.time() - start
        print(f"    Created in {creation_time:.2f}s")
        
        return path, creation_time
    
    def benchmark_hashing_large(self, sizes_mb: List[int]) -> Dict:
        """Benchmark SHA-256 with large files."""
        results = {
            'operation': 'SHA-256 Hashing',
            'measurements': []
        }
        
        print("\n" + "="*60)
        print("LARGE FILE HASHING BENCHMARK")
        print("="*60)
        
        hasher = FileHasher()
        
        for size_mb in sizes_mb:
            test_file = Path(f"/tmp/bench_large_hash_{size_mb}mb.bin")
            
            try:
                # Create file
                self.create_test_file(size_mb, test_file)
                
                # Get memory before
                mem_before = psutil.virtual_memory().used / (1024**3)
                
                # Benchmark hashing
                print(f"  Hashing {size_mb}MB file...")
                start = time.perf_counter()
                file_hash = hasher.calculate_hash(test_file)
                duration = time.perf_counter() - start
                
                # Get memory after
                mem_after = psutil.virtual_memory().used / (1024**3)
                
                throughput = size_mb / duration / 1024  # GB/s
                
                measurement = {
                    'file_size_mb': size_mb,
                    'duration_ms': duration * 1000,
                    'duration_s': duration,
                    'throughput_mb_s': size_mb / duration,
                    'throughput_gb_s': throughput,
                    'memory_used_gb': mem_after - mem_before,
                    'hash_preview': file_hash[:32] + "..."
                }
                
                results['measurements'].append(measurement)
                
                print(f"    Time: {duration:.2f}s ({duration*1000:.0f}ms)")
                print(f"    Throughput: {size_mb/duration:.2f} MB/s ({throughput:.2f} GB/s)")
                print(f"    Memory delta: {mem_after - mem_before:.2f} GB")
                
            finally:
                test_file.unlink(missing_ok=True)
        
        self.results['hashing'] = results
        return results
    
    def benchmark_encryption_large(self, sizes_mb: List[int]) -> Dict:
        """Benchmark AES-256 with large files."""
        results = {
            'operation': 'AES-256-GCM Encryption',
            'measurements': []
        }
        
        print("\n" + "="*60)
        print("LARGE FILE ENCRYPTION BENCHMARK")
        print("="*60)
        
        key = crypto_utils.load_key_from_env()
        
        for size_mb in sizes_mb:
            test_file = Path(f"/tmp/bench_large_enc_{size_mb}mb.bin")
            encrypted_file = Path(f"/tmp/bench_large_enc_{size_mb}mb.enc")
            decrypted_file = Path(f"/tmp/bench_large_enc_{size_mb}mb.dec")
            
            try:
                # Create file
                self.create_test_file(size_mb, test_file)
                
                # Benchmark encryption
                print(f"  Encrypting {size_mb}MB file...")
                start = time.perf_counter()
                crypto_utils.encrypt_file(str(test_file), str(encrypted_file), key)
                enc_duration = time.perf_counter() - start
                
                # Benchmark decryption
                print(f"  Decrypting {size_mb}MB file...")
                start = time.perf_counter()
                crypto_utils.decrypt_file(str(encrypted_file), str(decrypted_file), key)
                dec_duration = time.perf_counter() - start
                
                enc_throughput = size_mb / enc_duration
                dec_throughput = size_mb / dec_duration
                
                measurement = {
                    'file_size_mb': size_mb,
                    'encrypt_duration_s': enc_duration,
                    'decrypt_duration_s': dec_duration,
                    'encrypt_throughput_mb_s': enc_throughput,
                    'decrypt_throughput_mb_s': dec_throughput,
                    'encrypted_size_mb': encrypted_file.stat().st_size / (1024*1024)
                }
                
                results['measurements'].append(measurement)
                
                print(f"    Encrypt: {enc_duration:.2f}s ({enc_throughput:.2f} MB/s)")
                print(f"    Decrypt: {dec_duration:.2f}s ({dec_throughput:.2f} MB/s)")
                
            finally:
                test_file.unlink(missing_ok=True)
                encrypted_file.unlink(missing_ok=True)
                decrypted_file.unlink(missing_ok=True)
        
        self.results['encryption'] = results
        return results
    
    def benchmark_ipfs_large(self, sizes_mb: List[int]) -> Dict:
        """Benchmark IPFS with large files."""
        results = {
            'operation': 'IPFS Upload/Download',
            'measurements': []
        }
        
        print("\n" + "="*60)
        print("LARGE FILE IPFS BENCHMARK")
        print("="*60)
        
        # Increase timeout for large files
        original_timeout = self.orchestrator.storage.timeout
        self.orchestrator.storage.timeout = 300  # 5 minutes for large files
        
        for size_mb in sizes_mb:
            test_file = Path(f"/tmp/bench_large_ipfs_{size_mb}mb.bin")
            download_file = Path(f"/tmp/bench_large_ipfs_{size_mb}mb.download")
            
            try:
                # Create file
                self.create_test_file(size_mb, test_file)
                
                # Benchmark upload with retry
                print(f"  Uploading {size_mb}MB to IPFS...")
                max_retries = 3
                for attempt in range(max_retries):
                    try:
                        start = time.perf_counter()
                        upload_result = self.orchestrator.storage.upload_file(str(test_file))
                        upload_duration = time.perf_counter() - start
                        break
                    except Exception as e:
                        if attempt < max_retries - 1:
                            print(f"    Retry {attempt + 1}/{max_retries}...")
                            time.sleep(5)
                        else:
                            raise
                
                cid = upload_result['cid']
                upload_throughput = size_mb / upload_duration
                
                # Benchmark download
                print(f"  Downloading {size_mb}MB from IPFS...")
                start = time.perf_counter()
                self.orchestrator.storage.download_file(cid, str(download_file))
                download_duration = time.perf_counter() - start
                
                download_throughput = size_mb / download_duration
                
                # Verify integrity
                hasher = FileHasher()
                original_hash = hasher.calculate_hash(test_file)
                downloaded_hash = hasher.calculate_hash(download_file)
                integrity_verified = original_hash == downloaded_hash
                
                measurement = {
                    'file_size_mb': size_mb,
                    'cid': cid,
                    'upload_duration_s': upload_duration,
                    'download_duration_s': download_duration,
                    'upload_throughput_mb_s': upload_throughput,
                    'download_throughput_mb_s': download_throughput,
                    'integrity_verified': integrity_verified
                }
                
                results['measurements'].append(measurement)
                
                print(f"    Upload: {upload_duration:.2f}s ({upload_throughput:.2f} MB/s)")
                print(f"    Download: {download_duration:.2f}s ({download_throughput:.2f} MB/s)")
                print(f"    Integrity: {'✓ VERIFIED' if integrity_verified else '✗ FAILED'}")
                
            except Exception as e:
                print(f"    FAILED: {e}")
                measurement = {
                    'file_size_mb': size_mb,
                    'error': str(e)
                }
                results['measurements'].append(measurement)
                
            finally:
                test_file.unlink(missing_ok=True)
                download_file.unlink(missing_ok=True)
        
        # Restore original timeout
        self.orchestrator.storage.timeout = original_timeout
        
        self.results['ipfs'] = results
        return results
    
    def benchmark_full_pipeline_large(self, size_mb: int) -> Dict:
        """Benchmark complete evidence submission with large file."""
        results = {
            'operation': 'Full Evidence Pipeline',
            'file_size_mb': size_mb,
            'stages': {}
        }
        
        print("\n" + "="*60)
        print(f"FULL PIPELINE BENCHMARK - {size_mb}MB FILE")
        print("="*60)
        
        test_file = Path(f"/tmp/bench_full_large_{size_mb}mb.mp4")
        
        try:
            # Create CCTV-like file
            self.create_test_file(size_mb, test_file)
            
            # Stage 1: Hashing
            print("\n  Stage 1: SHA-256 Hashing")
            start = time.perf_counter()
            hasher = FileHasher()
            file_hash = hasher.calculate_hash(test_file)
            hash_time = time.perf_counter() - start
            results['stages']['hashing'] = {
                'duration_s': hash_time,
                'throughput_mb_s': size_mb / hash_time
            }
            print(f"    Time: {hash_time:.2f}s")
            
            # Stage 2: Encryption
            print("\n  Stage 2: AES-256 Encryption")
            encrypted_file = Path(str(test_file) + ".enc")
            start = time.perf_counter()
            key = crypto_utils.load_key_from_env()
            crypto_utils.encrypt_file(str(test_file), str(encrypted_file), key)
            enc_time = time.perf_counter() - start
            results['stages']['encryption'] = {
                'duration_s': enc_time,
                'throughput_mb_s': size_mb / enc_time
            }
            print(f"    Time: {enc_time:.2f}s")
            
            # Stage 3: IPFS Upload
            print("\n  Stage 3: IPFS Upload")
            start = time.perf_counter()
            ipfs_result = self.orchestrator.storage.upload_file(str(encrypted_file))
            ipfs_time = time.perf_counter() - start
            results['stages']['ipfs_upload'] = {
                'duration_s': ipfs_time,
                'throughput_mb_s': size_mb / ipfs_time,
                'cid': ipfs_result['cid']
            }
            print(f"    Time: {ipfs_time:.2f}s")
            print(f"    CID: {ipfs_result['cid'][:30]}...")
            
            # Stage 4: Blockchain
            print("\n  Stage 4: Blockchain Recording")
            start = time.perf_counter()
            receipt = self.orchestrator.connector.add_evidence(
                case_id=f"BENCH-LARGE-{size_mb}MB",
                file_hash=file_hash,
                ipfs_cid=ipfs_result['cid']
            )
            blockchain_time = time.perf_counter() - start
            results['stages']['blockchain'] = {
                'duration_s': blockchain_time,
                'gas_used': receipt.gas_used,
                'tx_hash': receipt.transaction_hash
            }
            print(f"    Time: {blockchain_time:.2f}s")
            print(f"    Gas: {receipt.gas_used}")
            
            # Total
            total_time = hash_time + enc_time + ipfs_time + blockchain_time
            results['total_duration_s'] = total_time
            results['total_throughput_mb_s'] = size_mb / total_time
            
            print(f"\n  TOTAL PIPELINE TIME: {total_time:.2f}s")
            print(f"  OVERALL THROUGHPUT: {size_mb/total_time:.2f} MB/s")
            
        finally:
            test_file.unlink(missing_ok=True)
            if encrypted_file.exists():
                encrypted_file.unlink()
        
        self.results['full_pipeline'] = results
        return results
    
    def generate_report(self, output_file: str = "benchmark_large_results.json"):
        """Generate comprehensive report."""
        
        report = {
            'timestamp': datetime.now().isoformat(),
            'system_info': {
                'cpu_count': psutil.cpu_count(),
                'memory_gb': psutil.virtual_memory().total / (1024**3),
                'python_version': sys.version,
                'platform': sys.platform
            },
            'benchmarks': self.results
        }
        
        with open(output_file, 'w') as f:
            json.dump(report, f, indent=2)
        
        # Print summary
        print("\n" + "="*60)
        print("LARGE FILE BENCHMARK SUMMARY")
        print("="*60)
        
        for category, data in self.results.items():
            print(f"\n{category.upper()}:")
            if 'measurements' in data:
                for m in data['measurements']:
                    size = m.get('file_size_mb', 'N/A')
                    print(f"  {size}MB:", end=' ')
                    if 'duration_s' in m:
                        print(f"{m['duration_s']:.2f}s", end=' ')
                    if 'throughput_mb_s' in m:
                        print(f"({m['throughput_mb_s']:.2f} MB/s)", end=' ')
                    print()
            elif 'stages' in data:
                print(f"  Total: {data['total_duration_s']:.2f}s")
                print(f"  Throughput: {data['total_throughput_mb_s']:.2f} MB/s")
        
        print(f"\n{'='*60}")
        print(f"Full report saved to: {output_file}")
        
        return report
    
    def generate_visualization(self):
        """Generate visualization for large file benchmarks."""
        try:
            import matplotlib.pyplot as plt
            
            fig, axes = plt.subplots(2, 2, figsize=(14, 10))
            fig.suptitle('Integrity Fabric - Large File Performance (CCTV Scale)', fontsize=16)
            
            # Plot 1: Hashing throughput vs file size
            ax = axes[0, 0]
            if 'hashing' in self.results:
                sizes = [m['file_size_mb'] for m in self.results['hashing']['measurements']]
                throughputs = [m['throughput_mb_s'] for m in self.results['hashing']['measurements']]
                ax.plot(sizes, throughputs, marker='o', linewidth=2, markersize=8)
                ax.set_xlabel('File Size (MB)')
                ax.set_ylabel('Throughput (MB/s)')
                ax.set_title('SHA-256 Hashing Performance')
                ax.grid(True, alpha=0.3)
            
            # Plot 2: Encryption throughput
            ax = axes[0, 1]
            if 'encryption' in self.results:
                sizes = [m['file_size_mb'] for m in self.results['encryption']['measurements']]
                enc_tp = [m['encrypt_throughput_mb_s'] for m in self.results['encryption']['measurements']]
                dec_tp = [m['decrypt_throughput_mb_s'] for m in self.results['encryption']['measurements']]
                ax.plot(sizes, enc_tp, marker='s', label='Encrypt', linewidth=2)
                ax.plot(sizes, dec_tp, marker='^', label='Decrypt', linewidth=2)
                ax.set_xlabel('File Size (MB)')
                ax.set_ylabel('Throughput (MB/s)')
                ax.set_title('AES-256-GCM Performance')
                ax.legend()
                ax.grid(True, alpha=0.3)
            
            # Plot 3: IPFS throughput
            ax = axes[1, 0]
            if 'ipfs' in self.results:
                sizes = [m['file_size_mb'] for m in self.results['ipfs']['measurements']]
                up_tp = [m['upload_throughput_mb_s'] for m in self.results['ipfs']['measurements']]
                down_tp = [m['download_throughput_mb_s'] for m in self.results['ipfs']['measurements']]
                ax.plot(sizes, up_tp, marker='o', label='Upload', linewidth=2)
                ax.plot(sizes, down_tp, marker='s', label='Download', linewidth=2)
                ax.set_xlabel('File Size (MB)')
                ax.set_ylabel('Throughput (MB/s)')
                ax.set_title('IPFS Performance')
                ax.legend()
                ax.grid(True, alpha=0.3)
            
            # Plot 4: Full pipeline breakdown
            ax = axes[1, 1]
            if 'full_pipeline' in self.results:
                stages = self.results['full_pipeline']['stages']
                stage_names = list(stages.keys())
                stage_times = [stages[s]['duration_s'] for s in stage_names]
                colors = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728']
                ax.bar(stage_names, stage_times, color=colors)
                ax.set_ylabel('Time (seconds)')
                ax.set_title(f"Pipeline Breakdown ({self.results['full_pipeline']['file_size_mb']}MB file)")
                ax.tick_params(axis='x', rotation=45)
            
            plt.tight_layout()
            plt.savefig('benchmark_large_results.png', dpi=300, bbox_inches='tight')
            print("Visualization saved to: benchmark_large_results.png")
            
        except ImportError:
            print("matplotlib not installed. Skipping visualization.")


def main():
    parser = argparse.ArgumentParser(description='Large File Benchmarking for CCTV-scale evidence')
    parser.add_argument('--all', action='store_true', help='Run all benchmarks')
    parser.add_argument('--sizes', type=int, nargs='+', default=[500, 1000, 2000],
                       help='File sizes in MB (default: 500 1000 2000)')
    parser.add_argument('--quick', action='store_true', help='Quick test with 100MB and 500MB')
    parser.add_argument('--pipeline', type=int, help='Test full pipeline with specific size (MB)')
    parser.add_argument('--output', type=str, default='benchmark_large_results.json')
    
    args = parser.parse_args()
    
    if args.quick:
        args.sizes = [100, 500]
    
    benchmark = LargeFileBenchmark()
    
    try:
        benchmark.setup()
        
        # Check available disk space
        disk = psutil.disk_usage('/tmp')
        needed_gb = max(args.sizes) * 3 / 1024  # 3x for original + encrypted + download
        available_gb = disk.free / (1024**3)
        
        if needed_gb > available_gb:
            print(f"WARNING: Need ~{needed_gb:.1f}GB but only {available_gb:.1f}GB available")
            print("Reducing test sizes...")
            args.sizes = [s for s in args.sizes if s * 3 / 1024 < available_gb]
        
        if args.all or args.pipeline:
            # Full pipeline test
            pipeline_size = args.pipeline or min(args.sizes)
            benchmark.benchmark_full_pipeline_large(pipeline_size)
        
        if args.all or not args.pipeline:
            # Individual component benchmarks
            benchmark.benchmark_hashing_large(args.sizes)
            benchmark.benchmark_encryption_large(args.sizes[:2])  # Limit encryption to 2 sizes
            benchmark.benchmark_ipfs_large(args.sizes)
        
        benchmark.generate_report(args.output)
        benchmark.generate_visualization()
        
    except Exception as e:
        print(f"Benchmark failed: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
