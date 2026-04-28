"""
Phase 3 Validation: Performance Benchmarking

Runs comprehensive performance benchmarks:
- Latency benchmark (P50, P95, P99, Max)
- Throughput benchmark (jobs/sec)
- Scalability benchmark (latency vs cluster size)
"""

import sys
sys.path.insert(0, 'd:\\Code\\HPE\\cpp3\\pocs\\job schedular')

from simulator.benchmarking import PerformanceBenchmark
from simulator.benchmark_reporter import BenchmarkReporter


def main():
    """Run all Phase 3 benchmarks"""
    print("="*80)
    print("PHASE 3: PERFORMANCE BENCHMARKING VALIDATION")
    print("="*80)
    print("\nInitializing benchmarking suite...")
    print("This will take approximately 2-3 minutes...\n")
    
    try:
        # Create benchmark suite
        benchmark = PerformanceBenchmark(max_nodes=50)
        
        # Run all benchmarks
        results = benchmark.run_all()
        
        # Print results
        print("\n" + "="*80)
        print("BENCHMARK RESULTS")
        print("="*80)
        
        for result in results:
            if result.latency:
                BenchmarkReporter.print_latency_results(result.latency)
            
            if result.throughput:
                BenchmarkReporter.print_throughput_results(result.throughput)
            
            if result.scalability:
                BenchmarkReporter.print_scalability_results(result.scalability)
        
        # Summary
        BenchmarkReporter.print_summary(results)
        
        print("="*80)
        print("✓ PHASE 3 BENCHMARKING COMPLETE!")
        print("="*80)
        print("\nKey Findings:")
        
        if results and results[0].latency:
            lat = results[0].latency
            print(f"  - Average scheduling latency: {lat.avg_ms:.4f} ms")
            print(f"  - P99 scheduling latency: {lat.p99_ms:.4f} ms")
        
        if results and results[0].throughput:
            thr = results[0].throughput
            print(f"  - Scheduler throughput: {thr.jobs_per_second:.1f} jobs/sec")
            print(f"  - Job placement rate: {thr.placement_rate:.1f}%")
        
        if results and results[0].scalability:
            scale = results[0].scalability
            if len(scale) >= 2:
                ratio = scale[-1].latency_ms / scale[0].latency_ms
                print(f"  - Scalability: {scale[-1].node_count} nodes = {ratio:.1f}x latency increase")
        
        print("\n" + "="*80)
        print("✅ ALL PHASES COMPLETE!")
        print("="*80)
        print("\nDeliverables:")
        print("  ✅ Phase 1: Real Attestation Cryptographic Validation")
        print("  ✅ Phase 2: Advanced Scheduling Scenarios")
        print("  ✅ Phase 3: Performance Benchmarking")
        print("\nReady for mentor presentation!")
        print("="*80)
        
        return 0
    
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit(main())
