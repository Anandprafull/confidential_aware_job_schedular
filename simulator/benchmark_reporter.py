"""
Benchmark Reporter: Format and display performance benchmark results
"""

from typing import List
from simulator.benchmarking import BenchmarkResults, LatencyMetrics, ThroughputMetrics, ScalabilityMetrics


class BenchmarkReporter:
    """Format and report benchmark results"""
    
    @staticmethod
    def print_latency_results(latency: LatencyMetrics):
        """Print latency benchmark results"""
        print("\n" + "="*80)
        print("LATENCY BENCHMARK RESULTS")
        print("="*80)
        print(f"Operation: {latency.operation}")
        print(f"Total operations: {latency.count}")
        print(f"Total time: {latency.total_time_ms:.2f} ms")
        print()
        print(f"Average latency:     {latency.avg_ms:.4f} ms")
        print(f"Min latency:         {latency.min_ms:.4f} ms")
        print(f"P50 latency:         {latency.p50_ms:.4f} ms")
        print(f"P95 latency:         {latency.p95_ms:.4f} ms")
        print(f"P99 latency:         {latency.p99_ms:.4f} ms")
        print(f"Max latency:         {latency.max_ms:.4f} ms")
        print()
    
    @staticmethod
    def print_throughput_results(throughput: ThroughputMetrics):
        """Print throughput benchmark results"""
        print("="*80)
        print("THROUGHPUT BENCHMARK RESULTS")
        print("="*80)
        print(f"Scenario: {throughput.scenario}")
        print(f"Total jobs scheduled: {throughput.total_jobs}")
        print(f"Total time: {throughput.total_seconds:.2f} seconds")
        print()
        print(f"Throughput:          {throughput.jobs_per_second:.1f} jobs/sec")
        print(f"Placement rate:      {throughput.placement_rate:.1f}%")
        print(f"Queue rate:          {throughput.queue_rate:.1f}%")
        print()
    
    @staticmethod
    def print_scalability_results(scalability_results: List[ScalabilityMetrics]):
        """Print scalability benchmark results"""
        print("="*80)
        print("SCALABILITY BENCHMARK RESULTS (Latency vs Cluster Size)")
        print("="*80)
        print()
        print("Nodes | Latency (ms) | Throughput (j/s) | Placement Rate")
        print("-" * 65)
        
        for result in scalability_results:
            print(f"{result.node_count:5d} | {result.latency_ms:12.4f} | "
                  f"{result.throughput_jobs_per_sec:16.1f} | {result.placement_rate:6.1f}%")
        
        print()
    
    @staticmethod
    def print_summary(results: List[BenchmarkResults]):
        """Print comprehensive summary"""
        print("\n" + "="*80)
        print("BENCHMARK SUMMARY")
        print("="*80)
        
        for result in results:
            print(f"\nTest: {result.test_name}")
            print(f"Timestamp: {result.timestamp.isoformat()}")
            print()
            
            if result.latency:
                print(f"  Latency (avg): {result.latency.avg_ms:.4f} ms")
                print(f"  Latency (p50): {result.latency.p50_ms:.4f} ms")
                print(f"  Latency (p95): {result.latency.p95_ms:.4f} ms")
                print(f"  Latency (p99): {result.latency.p99_ms:.4f} ms")
            
            if result.throughput:
                print(f"  Throughput: {result.throughput.jobs_per_second:.1f} jobs/sec")
                print(f"  Placement: {result.throughput.placement_rate:.1f}%")
            
            if result.scalability:
                print(f"  Scalability tested across {len(result.scalability)} cluster sizes")
                smallest = result.scalability[0]
                largest = result.scalability[-1]
                print(f"    - {smallest.node_count} nodes: {smallest.latency_ms:.4f} ms")
                print(f"    - {largest.node_count} nodes: {largest.latency_ms:.4f} ms")
                latency_increase = ((largest.latency_ms - smallest.latency_ms) / 
                                   smallest.latency_ms * 100)
                print(f"    - Latency increase: {latency_increase:.1f}%")
        
        print()
