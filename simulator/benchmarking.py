"""
Phase 3: Performance Benchmarking

Comprehensive performance analysis of the confidential scheduler:
- Latency benchmarking (P50, P95, P99, Max)
- Throughput measurement (jobs/sec)
- Scalability testing (latency vs node count)
- Resource usage tracking
"""

import sys
sys.path.insert(0, 'd:\\Code\\HPE\\cpp3\\pocs\\job schedular')

import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import List, Dict
import statistics

from core.node import Node
from core.job import Job, SecurityPolicy
from core.attestation import AttestationToken, TEEType
from scheduler.confidential_scheduler import ConfidentialScheduler
from registry.domain_registry import DomainRegistry


@dataclass
class LatencyMetrics:
    """Latency measurements for scheduling operations"""
    operation: str
    count: int = 0
    total_time_ms: float = 0.0
    measurements: List[float] = field(default_factory=list)
    
    @property
    def avg_ms(self) -> float:
        """Average latency in milliseconds"""
        return self.total_time_ms / max(1, self.count)
    
    @property
    def min_ms(self) -> float:
        """Minimum latency"""
        return min(self.measurements) if self.measurements else 0.0
    
    @property
    def max_ms(self) -> float:
        """Maximum latency"""
        return max(self.measurements) if self.measurements else 0.0
    
    @property
    def p50_ms(self) -> float:
        """50th percentile (median)"""
        if len(self.measurements) < 2:
            return self.avg_ms
        return statistics.median(self.measurements)
    
    @property
    def p95_ms(self) -> float:
        """95th percentile"""
        if len(self.measurements) < 20:
            return self.max_ms
        sorted_m = sorted(self.measurements)
        idx = int(len(sorted_m) * 0.95)
        return sorted_m[idx]
    
    @property
    def p99_ms(self) -> float:
        """99th percentile"""
        if len(self.measurements) < 100:
            return self.max_ms
        sorted_m = sorted(self.measurements)
        idx = int(len(sorted_m) * 0.99)
        return sorted_m[idx]


@dataclass
class ThroughputMetrics:
    """Throughput measurements (jobs scheduled per second)"""
    scenario: str
    total_jobs: int = 0
    total_seconds: float = 0.0
    jobs_per_second: float = 0.0
    placement_rate: float = 0.0
    queue_rate: float = 0.0


@dataclass
class ScalabilityMetrics:
    """Scalability test results"""
    node_count: int = 0
    latency_ms: float = 0.0
    throughput_jobs_per_sec: float = 0.0
    placement_rate: float = 0.0


@dataclass
class BenchmarkResults:
    """Complete benchmark results"""
    test_name: str
    timestamp: datetime = field(default_factory=datetime.now)
    latency: LatencyMetrics = None
    throughput: ThroughputMetrics = None
    scalability: List[ScalabilityMetrics] = field(default_factory=list)
    
    def to_dict(self) -> Dict:
        """Convert to dictionary for reporting"""
        return {
            "test": self.test_name,
            "timestamp": self.timestamp.isoformat(),
            "latency_avg_ms": self.latency.avg_ms if self.latency else 0,
            "latency_p50_ms": self.latency.p50_ms if self.latency else 0,
            "latency_p95_ms": self.latency.p95_ms if self.latency else 0,
            "latency_p99_ms": self.latency.p99_ms if self.latency else 0,
            "latency_max_ms": self.latency.max_ms if self.latency else 0,
            "throughput_jobs_per_sec": self.throughput.jobs_per_second if self.throughput else 0,
            "placement_rate": self.throughput.placement_rate if self.throughput else 0,
        }


class PerformanceBenchmark:
    """
    Comprehensive performance benchmarking suite.
    
    Tests:
    1. Latency Benchmark - Single-threaded scheduling latency
    2. Throughput Benchmark - Jobs scheduled per second
    3. Scalability Benchmark - Latency vs cluster size (5-10-20-50 nodes)
    """
    
    def __init__(self, max_nodes: int = 50):
        """Initialize benchmark suite"""
        self.max_nodes = max_nodes
        self.results: List[BenchmarkResults] = []
    
    def _create_fresh_cluster(self, num_nodes: int) -> tuple:
        """Create fresh registry, scheduler, and cluster"""
        registry = DomainRegistry()
        scheduler = ConfidentialScheduler(registry)
        
        nodes = []
        for i in range(num_nodes):
            tee_type = TEEType.INTEL_TDX if i % 2 == 0 else TEEType.AMD_SEV
            node = Node(
                node_id=f"bench-node-{i}",
                tee_type=tee_type,
                cpu_cores=8,
                is_dirty=False,
                last_tenant=None
            )
            nodes.append(node)
            
            # Register with fresh attestation
            registry.register_node(node)
            token = AttestationToken(
                token_id=f"token-{i}",
                node_id=node.node_id,
                tee_type=tee_type,
                issued_at=datetime.now(),
                expires_at=datetime.now() + timedelta(minutes=30),
                valid=True
            )
            registry.update_attestation(node.node_id, token)
        
        return registry, scheduler, nodes
    
    def benchmark_latency(self, num_jobs: int = 1000) -> LatencyMetrics:
        """
        Benchmark: Single scheduling operation latency
        
        Measure how long it takes to schedule individual jobs.
        """
        print(f"\n[LATENCY] Benchmarking with {num_jobs} scheduling operations...")
        
        registry, scheduler, nodes = self._create_fresh_cluster(20)
        
        latency_metrics = LatencyMetrics(operation="schedule_job")
        
        for i in range(num_jobs):
            # Create a job
            job = Job(
                job_id=f"latency-job-{i}",
                required_cores=4,
                security_policy=SecurityPolicy.STRICT_CONFIDENTIAL,
                tenant_id="bench-tenant"
            )
            
            # Measure scheduling latency
            start_time = time.perf_counter()
            decision = scheduler.schedule(job)
            end_time = time.perf_counter()
            
            elapsed_ms = (end_time - start_time) * 1000
            latency_metrics.count += 1
            latency_metrics.total_time_ms += elapsed_ms
            latency_metrics.measurements.append(elapsed_ms)
            
            # Progress indicator
            if (i + 1) % 200 == 0:
                print(f"  Completed {i + 1}/{num_jobs} operations")
        
        print(f"  ✓ Latency benchmark complete")
        print(f"    - Average: {latency_metrics.avg_ms:.3f} ms")
        print(f"    - P50: {latency_metrics.p50_ms:.3f} ms")
        print(f"    - P95: {latency_metrics.p95_ms:.3f} ms")
        print(f"    - P99: {latency_metrics.p99_ms:.3f} ms")
        print(f"    - Max: {latency_metrics.max_ms:.3f} ms")
        
        return latency_metrics
    
    def benchmark_throughput(self, num_jobs: int = 5000) -> ThroughputMetrics:
        """
        Benchmark: Jobs scheduled per second
        
        Measure how many jobs can be scheduled in a fixed time period.
        """
        print(f"\n[THROUGHPUT] Benchmarking with {num_jobs} jobs...")
        
        registry, scheduler, nodes = self._create_fresh_cluster(20)
        
        # Schedule all jobs and measure time
        start_time = time.perf_counter()
        
        placed = 0
        queued = 0
        
        for i in range(num_jobs):
            # Create a job with mixed policies
            policy = [
                SecurityPolicy.STRICT_CONFIDENTIAL,
                SecurityPolicy.PREFERRED_CONFIDENTIAL,
                SecurityPolicy.PUBLIC
            ][i % 3]
            
            job = Job(
                job_id=f"throughput-job-{i}",
                required_cores=4,
                security_policy=policy,
                tenant_id=f"bench-tenant-{i % 10}"
            )
            
            decision = scheduler.schedule(job)
            if decision.decision.value == "PLACED":
                placed += 1
            else:
                queued += 1
            
            # Progress indicator
            if (i + 1) % 1000 == 0:
                print(f"  Scheduled {i + 1}/{num_jobs} jobs")
        
        end_time = time.perf_counter()
        elapsed_seconds = end_time - start_time
        jobs_per_second = num_jobs / elapsed_seconds
        placement_rate = (placed / num_jobs) * 100 if num_jobs > 0 else 0
        
        throughput_metrics = ThroughputMetrics(
            scenario="throughput_test",
            total_jobs=num_jobs,
            total_seconds=elapsed_seconds,
            jobs_per_second=jobs_per_second,
            placement_rate=placement_rate,
            queue_rate=((num_jobs - placed) / num_jobs) * 100 if num_jobs > 0 else 0
        )
        
        print(f"  ✓ Throughput benchmark complete")
        print(f"    - Total time: {elapsed_seconds:.2f} seconds")
        print(f"    - Jobs/sec: {jobs_per_second:.1f}")
        print(f"    - Placement rate: {placement_rate:.1f}%")
        print(f"    - Placed: {placed}/{num_jobs}")
        
        return throughput_metrics
    
    def benchmark_scalability(self) -> List[ScalabilityMetrics]:
        """
        Benchmark: Latency vs cluster size
        
        Test how scheduling latency changes as cluster grows.
        Sizes: 5, 10, 20, 50 nodes
        """
        print(f"\n[SCALABILITY] Testing latency across different cluster sizes...")
        
        scalability_results = []
        test_sizes = [5, 10, 20, 50]
        jobs_per_test = 500
        
        for cluster_size in test_sizes:
            print(f"\n  Testing with {cluster_size} nodes...")
            
            registry, scheduler, nodes = self._create_fresh_cluster(cluster_size)
            
            latencies = []
            placed = 0
            
            for i in range(jobs_per_test):
                job = Job(
                    job_id=f"scale-job-{cluster_size}-{i}",
                    required_cores=4,
                    security_policy=SecurityPolicy.STRICT_CONFIDENTIAL,
                    tenant_id="scale-bench"
                )
                
                start = time.perf_counter()
                decision = scheduler.schedule(job)
                end = time.perf_counter()
                
                latencies.append((end - start) * 1000)
                if decision.decision.value == "PLACED":
                    placed += 1
            
            avg_latency_ms = statistics.mean(latencies)
            placement_rate = (placed / jobs_per_test) * 100
            throughput = 1000 / avg_latency_ms if avg_latency_ms > 0 else 0
            
            result = ScalabilityMetrics(
                node_count=cluster_size,
                latency_ms=avg_latency_ms,
                throughput_jobs_per_sec=throughput,
                placement_rate=placement_rate
            )
            
            scalability_results.append(result)
            
            print(f"    - Avg latency: {avg_latency_ms:.3f} ms")
            print(f"    - Throughput: {throughput:.1f} jobs/sec")
            print(f"    - Placement rate: {placement_rate:.1f}%")
        
        return scalability_results
    
    def run_all(self) -> List[BenchmarkResults]:
        """Run all benchmarks"""
        print("="*80)
        print("PHASE 3: PERFORMANCE BENCHMARKING")
        print("="*80)
        
        # Benchmark 1: Latency
        latency_result = self.benchmark_latency(1000)
        
        # Benchmark 2: Throughput
        throughput_result = self.benchmark_throughput(5000)
        
        # Benchmark 3: Scalability
        scalability_results = self.benchmark_scalability()
        
        # Compile results
        results = [
            BenchmarkResults(
                test_name="Latency Benchmark",
                latency=latency_result,
                throughput=throughput_result,
                scalability=scalability_results
            )
        ]
        
        self.results = results
        return results
