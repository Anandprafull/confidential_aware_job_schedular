"""
Confidential-Aware Job Scheduler: Main Entry Point

This script demonstrates the complete scheduling workflow:
1. Create a heterogeneous cluster of nodes (mixed TEE types, attestation states)
2. Generate a diverse job workload (mixed security policies)
3. Run the scheduler
4. Execute handover sagas where needed
5. Generate placement logs and summary reports
"""

from simulator.workload_simulator import WorkloadSimulator


def main():
    """Run the scheduling simulation."""
    print("\n" + "=" * 120)
    print("CONFIDENTIAL-AWARE JOB SCHEDULER - PROOF OF CONCEPT")
    print("=" * 120)
    
    # Initialize simulator
    simulator = WorkloadSimulator(random_seed=42)
    
    # Create test cluster: 5 nodes with mixed TEE types and attestation states
    simulator.create_test_cluster(num_nodes=5)
    
    # Print initial cluster state
    simulator.print_initial_state()
    
    # Create job workload: 12 jobs with mixed security policies
    jobs = simulator.create_job_workload(num_jobs=12)
    
    # Run scheduling simulation
    # - execute_handovers=True: Run Handover Sagas for dirty nodes
    # - execute_handovers=False: Just flag handovers without executing them
    simulator.run_simulation(jobs=jobs, execute_handovers=True)
    
    # Get final statistics
    stats = simulator.logger.get_stats()
    print("\n" + "=" * 120)
    print("FINAL STATISTICS")
    print("=" * 120)
    print(f"Placement Success Rate: {stats['placement_success_rate']:.1f}%")
    print(f"Total Handovers Executed: {stats['handovers']}")
    print(f"Total Handover Time: {stats['total_handover_time']:.2f}s")


if __name__ == "__main__":
    main()
