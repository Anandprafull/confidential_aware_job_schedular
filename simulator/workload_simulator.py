"""
Workload Simulator: Generates test scenarios and runs scheduling simulations.

Simulates:
- Node cluster with mixed TEE/non-TEE and attestation states
- Job workload with mixed security policies
- Scheduling decisions and handover execution
"""

from datetime import datetime, timedelta
from typing import List
import random

from core.node import Node, TEEType
from core.job import Job, SecurityPolicy
from core.attestation import AttestationToken
from registry.domain_registry import DomainRegistry
from scheduler.confidential_scheduler import ConfidentialScheduler
from saga.handover_saga import execute_handover_saga
from simulator.placement_logger import PlacementDecisionLogger


class WorkloadSimulator:
    """
    Simulates a complete scheduling scenario: nodes, jobs, and placements.
    
    The simulator:
    1. Creates a heterogeneous node cluster (varying TEE types, attestation ages)
    2. Generates a diverse job workload (varying security policies)
    3. Runs the scheduler on each job
    4. Executes handover sagas where needed
    5. Logs all decisions for analysis
    """

    def __init__(self, random_seed: int = 42):
        """
        Initialize the simulator.
        
        Args:
            random_seed: Seed for reproducible randomness
        """
        random.seed(random_seed)
        self.registry = DomainRegistry()
        self.scheduler = ConfidentialScheduler(self.registry)
        self.logger = PlacementDecisionLogger()

    def create_test_cluster(self, num_nodes: int = 5) -> None:
        """
        Create a test cluster with heterogeneous nodes.
        
        Configuration (for num_nodes=5):
        - Node 1: Intel TDX, 8 cores, fresh attestation (2 min old)
        - Node 2: Intel TDX, 4 cores, expired attestation (1 hour old)
        - Node 3: AMD SEV, 8 cores, fresh attestation (1 min old)
        - Node 4: No TEE, 16 cores, no attestation (public node)
        - Node 5: Intel TDX, 8 cores, fresh attestation but dirty (previous tenant)
        
        Args:
            num_nodes: Number of nodes to create (default 5)
        """
        now = datetime.now()
        
        # Node 1: Intel TDX, fresh attestation
        node1 = Node(
            node_id="node-tdx-001",
            tee_type=TEEType.INTEL_TDX,
            cpu_cores=8,
        )
        node1.update_attestation(
            AttestationToken(
                token_id="attest-tdx-001",
                node_id="node-tdx-001",
                tee_type=TEEType.INTEL_TDX,
                issued_at=now - timedelta(minutes=2),
                expires_at=now + timedelta(hours=1),
                valid=True,
            )
        )
        self.registry.register_node(node1)
        
        # Node 2: Intel TDX, stale attestation
        node2 = Node(
            node_id="node-tdx-002",
            tee_type=TEEType.INTEL_TDX,
            cpu_cores=4,
        )
        node2.update_attestation(
            AttestationToken(
                token_id="attest-tdx-002",
                node_id="node-tdx-002",
                tee_type=TEEType.INTEL_TDX,
                issued_at=now - timedelta(hours=1),
                expires_at=now - timedelta(minutes=1),  # Expired
                valid=False,
            )
        )
        self.registry.register_node(node2)
        
        # Node 3: AMD SEV, fresh attestation
        node3 = Node(
            node_id="node-sev-001",
            tee_type=TEEType.AMD_SEV,
            cpu_cores=8,
        )
        node3.update_attestation(
            AttestationToken(
                token_id="attest-sev-001",
                node_id="node-sev-001",
                tee_type=TEEType.AMD_SEV,
                issued_at=now - timedelta(minutes=1),
                expires_at=now + timedelta(hours=1),
                valid=True,
            )
        )
        self.registry.register_node(node3)
        
        # Node 4: No TEE, public compute node
        node4 = Node(
            node_id="node-public-001",
            tee_type=TEEType.NONE,
            cpu_cores=16,
        )
        self.registry.register_node(node4)
        
        # Node 5: Intel TDX, fresh attestation, dirty (requires handover)
        node5 = Node(
            node_id="node-tdx-003",
            tee_type=TEEType.INTEL_TDX,
            cpu_cores=8,
        )
        node5.update_attestation(
            AttestationToken(
                token_id="attest-tdx-003",
                node_id="node-tdx-003",
                tee_type=TEEType.INTEL_TDX,
                issued_at=now - timedelta(seconds=30),
                expires_at=now + timedelta(hours=1),
                valid=True,
            )
        )
        node5.mark_dirty(tenant_id="tenant-alpha")
        self.registry.register_node(node5)

    def create_job_workload(self, num_jobs: int = 12) -> List[Job]:
        """
        Create a diverse job workload.
        
        Distribution (for num_jobs=12):
        - 4 STRICT_CONFIDENTIAL jobs (4-6 cores each)
        - 4 PREFERRED_CONFIDENTIAL jobs (2-4 cores each)
        - 4 PUBLIC jobs (8-12 cores each)
        
        Args:
            num_jobs: Number of jobs to create
            
        Returns:
            List of Job objects
        """
        jobs = []
        
        # STRICT_CONFIDENTIAL jobs
        for i in range(num_jobs // 3):
            jobs.append(
                Job(
                    job_id=f"job-strict-{i+1:03d}",
                    required_cores=random.choice([4, 5, 6]),
                    security_policy=SecurityPolicy.STRICT_CONFIDENTIAL,
                    tenant_id=f"tenant-{random.choice(['alpha', 'beta', 'gamma'])}",
                )
            )
        
        # PREFERRED_CONFIDENTIAL jobs
        for i in range(num_jobs // 3):
            jobs.append(
                Job(
                    job_id=f"job-prefer-{i+1:03d}",
                    required_cores=random.choice([2, 3, 4]),
                    security_policy=SecurityPolicy.PREFERRED_CONFIDENTIAL,
                    tenant_id=f"tenant-{random.choice(['alpha', 'beta', 'gamma'])}",
                )
            )
        
        # PUBLIC jobs
        for i in range(num_jobs // 3 + num_jobs % 3):
            jobs.append(
                Job(
                    job_id=f"job-public-{i+1:03d}",
                    required_cores=random.choice([8, 10, 12]),
                    security_policy=SecurityPolicy.PUBLIC,
                    tenant_id=f"tenant-{random.choice(['alpha', 'beta', 'gamma'])}",
                )
            )
        
        return jobs

    def run_simulation(self, jobs: List[Job] = None, execute_handovers: bool = True) -> None:
        """
        Run the scheduling simulation on a job workload.
        
        Args:
            jobs: List of jobs to schedule (if None, creates default workload)
            execute_handovers: Whether to execute Handover Sagas (True) or just flag them
        """
        if jobs is None:
            jobs = self.create_job_workload()
        
        print("\n" + "=" * 120)
        print("STARTING SCHEDULING SIMULATION")
        print("=" * 120)
        print(f"\nCluster Stats:")
        stats = self.registry.get_registry_stats()
        print(f"  Total Nodes: {stats['total_nodes']}")
        print(f"  TEE Nodes: {stats['tee_nodes']}")
        print(f"  Healthy: {stats['healthy_nodes']}, Dirty: {stats['dirty_nodes']}")
        
        print(f"\nJob Workload: {len(jobs)} jobs")
        strict_count = len([j for j in jobs if j.security_policy == SecurityPolicy.STRICT_CONFIDENTIAL])
        prefer_count = len([j for j in jobs if j.security_policy == SecurityPolicy.PREFERRED_CONFIDENTIAL])
        public_count = len([j for j in jobs if j.security_policy == SecurityPolicy.PUBLIC])
        print(f"  STRICT_CONFIDENTIAL: {strict_count}")
        print(f"  PREFERRED_CONFIDENTIAL: {prefer_count}")
        print(f"  PUBLIC: {public_count}")
        
        print(f"\n{'Job ID':8s} | {'Decision':10s} | {'Node':20s} | {'Reason':60s} | {'Handover':8s}")
        print("-" * 120)
        
        for job in jobs:
            # Step 1: Schedule job
            decision = self.scheduler.schedule(job)
            self.logger.print_decision(decision)
            
            # Step 2: If placement requires handover, execute it
            handover_result = None
            if decision.requires_handover and execute_handovers:
                print()  # Blank line for readability
                handover_result = execute_handover_saga(decision.assigned_node, job)
                print()  # Blank line for readability
            
            # Step 3: If successfully placed, mark node as dirty for next jobs
            if decision.decision.name == "PLACED":
                if decision.assigned_node:
                    job.assign_to_node(decision.assigned_node)
            
            # Log the decision
            self.logger.log_decision(decision, handover_result)
        
        # Generate reports
        self.logger.print_summary()
        self.logger.print_detailed_log()

    def print_initial_state(self) -> None:
        """Print the initial state of nodes before scheduling."""
        print("\n" + "=" * 120)
        print("INITIAL CLUSTER STATE")
        print("=" * 120)
        print(f"\n{'Node ID':20s} | {'TEE Type':15s} | {'Cores':6s} | {'State':12s} | {'Attestation':20s} | {'Dirty':5s}")
        print("-" * 120)
        
        for node in self.registry.get_all_nodes():
            attest_status = (
                "FRESH" if node.is_attestation_fresh() else
                "STALE" if node.attestation_token else
                "NONE"
            )
            dirty_status = "YES" if node.is_dirty else "NO"
            print(f"{node.node_id:20s} | {node.tee_type.value:15s} | "
                  f"{node.cpu_cores:6d} | {node.state.value:12s} | {attest_status:20s} | {dirty_status:5s}")
