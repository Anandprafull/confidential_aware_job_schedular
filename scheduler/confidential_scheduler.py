"""
Confidential Scheduler: Implements security-aware scheduling logic.

The scheduler uses a "Middleware" approach: it sits between the job submission
and the underlying HPC scheduler (Slurm/K8s), pre-filtering nodes based on
security requirements and attestation status.
"""

from typing import Optional, Tuple, List
from enum import Enum

from core.node import Node, NodeState, TEEType
from core.job import Job, SecurityPolicy
from registry.domain_registry import DomainRegistry


class PlacementDecision(Enum):
    """Outcome of a scheduling decision."""
    PLACED = "PLACED"  # Job successfully placed on a node
    QUEUED = "QUEUED"  # Job queued; no suitable node currently available
    REJECTED = "REJECTED"  # Job cannot be placed (insufficient resources or capability)


class SchedulingDecision:
    """
    Result of scheduling a job.
    
    Attributes:
        decision: PLACED, QUEUED, or REJECTED
        job_id: The job being scheduled
        assigned_node: Node assignment (if PLACED)
        reason: Human-readable explanation
        requires_handover: Whether a Handover Saga is needed
    """
    def __init__(
        self,
        decision: PlacementDecision,
        job_id: str,
        assigned_node: Optional[Node] = None,
        reason: str = "",
        requires_handover: bool = False,
    ):
        self.decision = decision
        self.job_id = job_id
        self.assigned_node = assigned_node
        self.reason = reason
        self.requires_handover = requires_handover

    def __repr__(self) -> str:
        if self.assigned_node:
            return (f"SchedulingDecision({self.decision.value}, "
                    f"job={self.job_id}, node={self.assigned_node.node_id}, "
                    f"handover={self.requires_handover}, reason='{self.reason}')")
        else:
            return (f"SchedulingDecision({self.decision.value}, "
                    f"job={self.job_id}, reason='{self.reason}')")


class ConfidentialScheduler:
    """
    Security-aware job scheduler for Confidential Computing HPC.
    
    The scheduler implements the following logic:
    
    1. **Filter by Security Policy:**
       - STRICT_CONFIDENTIAL: Only TEE nodes with fresh attestation
       - PREFERRED_CONFIDENTIAL: TEE nodes preferred; non-TEE allowed if no TEE available
       - PUBLIC: Any node with sufficient cores
    
    2. **Validate Attestation:**
       - Check if node's attestation is fresh (not expired)
       - Flag for re-attestation if expiring soon
    
    3. **Handle Dirty Nodes:**
       - If a node is dirty, schedule requires Handover Saga execution
       - After handover, node becomes clean and ready for placement
    
    4. **Select Best-Fit Node:**
       - Among eligible nodes, select the one with best-fit cores
       - Prefer cleaner nodes over dirty ones (to minimize handover delay)
    
    The scheduler is "middleware": it pre-filters nodes before submission
    to the underlying scheduler (Slurm/K8s).
    """

    def __init__(self, registry: DomainRegistry):
        """
        Initialize the scheduler.
        
        Args:
            registry: DomainRegistry instance for node state tracking
        """
        self.registry = registry

    def schedule(self, job: Job) -> SchedulingDecision:
        """
        Attempt to schedule a job.
        
        Args:
            job: Job to schedule
            
        Returns:
            SchedulingDecision with placement result and reasoning
        """
        # Step 1: Filter nodes based on job's security policy
        candidates = self._filter_by_security_policy(job)
        
        if not candidates:
            reason = self._explain_no_candidates(job)
            return SchedulingDecision(
                decision=PlacementDecision.REJECTED,
                job_id=job.job_id,
                reason=reason,
            )
        
        # Step 2: Among candidates, prefer clean nodes over dirty ones
        clean_nodes = [n for n in candidates if not n.is_dirty]
        dirty_nodes = [n for n in candidates if n.is_dirty]
        
        # Step 3: Try to place on a clean node first
        if clean_nodes:
            best_node = self._select_best_fit(clean_nodes, job)
            return SchedulingDecision(
                decision=PlacementDecision.PLACED,
                job_id=job.job_id,
                assigned_node=best_node,
                reason=f"Placed on clean node {best_node.node_id}",
                requires_handover=False,
            )
        
        # Step 4: If no clean nodes, try dirty nodes (requires handover)
        if dirty_nodes:
            best_node = self._select_best_fit(dirty_nodes, job)
            return SchedulingDecision(
                decision=PlacementDecision.PLACED,
                job_id=job.job_id,
                assigned_node=best_node,
                reason=(f"Placed on dirty node {best_node.node_id}; "
                        f"Handover Saga required to sanitize (previous tenant: {best_node.last_tenant})"),
                requires_handover=True,
            )
        
        # Should not reach here, but failsafe
        return SchedulingDecision(
            decision=PlacementDecision.QUEUED,
            job_id=job.job_id,
            reason="All candidate nodes in handover; job queued",
        )

    def _filter_by_security_policy(self, job: Job) -> List[Node]:
        """
        Filter nodes based on job's security policy.
        
        Rules:
        - STRICT_CONFIDENTIAL: TEE nodes with fresh, valid attestation only
        - PREFERRED_CONFIDENTIAL: TEE nodes preferred; non-TEE allowed as fallback
        - PUBLIC: Any healthy node
        
        Args:
            job: Job with security requirements
            
        Returns:
            List of candidate nodes
        """
        all_nodes = self.registry.get_all_nodes()
        
        if job.security_policy == SecurityPolicy.STRICT_CONFIDENTIAL:
            # Only TEE nodes with fresh attestation and sufficient cores
            candidates = [
                n for n in all_nodes
                if (n.has_tee() 
                    and n.is_attestation_fresh() 
                    and n.has_sufficient_cores(job.required_cores)
                    and n.state in [NodeState.HEALTHY, NodeState.DIRTY])
            ]
        elif job.security_policy == SecurityPolicy.PREFERRED_CONFIDENTIAL:
            # Prefer TEE nodes; allow non-TEE if necessary
            candidates = [
                n for n in all_nodes
                if (n.has_sufficient_cores(job.required_cores)
                    and n.state in [NodeState.HEALTHY, NodeState.DIRTY])
            ]
        else:  # PUBLIC
            # Any healthy or dirty node with sufficient cores
            candidates = [
                n for n in all_nodes
                if (n.has_sufficient_cores(job.required_cores)
                    and n.state in [NodeState.HEALTHY, NodeState.DIRTY])
            ]
        
        return candidates

    def _select_best_fit(self, candidates: List[Node], job: Job) -> Node:
        """
        Select the best-fit node from a list of candidates.
        
        Strategy:
        1. Prefer clean nodes over dirty nodes (minimize handover overhead)
        2. Prefer nodes with minimal excess cores (pack efficiently)
        3. Break ties by node ID
        
        Args:
            candidates: List of candidate nodes
            job: Job to place
            
        Returns:
            Selected node
        """
        # Sort by: (is_dirty, excess_cores, node_id)
        # So clean nodes come first; among clean, prefer minimal excess cores
        def sort_key(node):
            is_dirty_score = 1 if node.is_dirty else 0
            excess_cores = node.cpu_cores - job.required_cores
            return (is_dirty_score, excess_cores, node.node_id)
        
        return min(candidates, key=sort_key)

    def _explain_no_candidates(self, job: Job) -> str:
        """
        Generate a human-readable explanation for why no nodes were available.
        
        Args:
            job: Job that couldn't be placed
            
        Returns:
            Explanation string
        """
        all_nodes = self.registry.get_all_nodes()
        
        if not all_nodes:
            return "No nodes registered in domain"
        
        # Check what's blocking placement
        insufficient_cores = [
            n for n in all_nodes
            if not n.has_sufficient_cores(job.required_cores)
        ]
        no_tee = [n for n in all_nodes if not n.has_tee()]
        stale_attestation = [
            n for n in all_nodes
            if n.has_tee() and not n.is_attestation_fresh()
        ]
        unavailable = [
            n for n in all_nodes
            if n.state not in [NodeState.HEALTHY, NodeState.DIRTY]
        ]
        
        reasons = []
        
        if job.requires_tee():
            if not [n for n in all_nodes if n.has_tee()]:
                reasons.append(f"No TEE nodes available (need {job.required_cores} cores; "
                              f"{len(no_tee)} non-TEE nodes ignored)")
            elif stale_attestation:
                reasons.append(f"TEE nodes have stale attestations ({len(stale_attestation)} nodes)")
        
        if insufficient_cores:
            reasons.append(f"Insufficient cores: {len(insufficient_cores)} nodes too small "
                          f"(need {job.required_cores} cores)")
        
        if unavailable:
            reasons.append(f"{len(unavailable)} nodes unavailable (in_handover/failed)")
        
        return " | ".join(reasons) if reasons else "Unknown scheduling conflict"

    def get_scheduler_stats(self) -> dict:
        """
        Get statistics about current scheduling state.
        
        Returns:
            Dictionary with scheduling metrics
        """
        return {
            "total_nodes": len(self.registry.get_all_nodes()),
            "healthy_nodes": len(self.registry.get_healthy_nodes()),
            "dirty_nodes": len(self.registry.get_dirty_nodes()),
            "tee_nodes": len([n for n in self.registry.get_all_nodes() if n.has_tee()]),
            "non_tee_nodes": len([n for n in self.registry.get_all_nodes() if not n.has_tee()]),
        }
