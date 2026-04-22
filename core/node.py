"""
Node: Represents a compute node in the HPC cluster.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional, List
from enum import Enum

from .attestation import TEEType, AttestationToken


class NodeState(Enum):
    """Lifecycle state of a node."""
    HEALTHY = "HEALTHY"
    DIRTY = "DIRTY"  # Previously used by another tenant; requires sanitization
    IN_HANDOVER = "IN_HANDOVER"  # Currently undergoing memory scrub + re-attestation
    UNAVAILABLE = "UNAVAILABLE"  # Failed attestation or maintenance


@dataclass
class Node:
    """
    Represents a compute node in an HPC cluster with Confidential Computing support.
    
    A node is characterized by:
    - Hardware TEE capability (Intel TDX, AMD SEV, or None)
    - CPU resources
    - Attestation state (fresh vs. stale)
    - Dirty flag (indicates residual tenant data from previous job)
    
    Attributes:
        node_id: Unique identifier for the node
        tee_type: TEE technology supported (Intel TDX, AMD SEV, or None)
        cpu_cores: Number of CPU cores available
        is_dirty: Whether the node contains residual data from a previous tenant
        last_tenant: Identifier of the last tenant to use this node (for audit)
        attestation_token: Current attestation token (if valid)
        state: Current state (HEALTHY, DIRTY, IN_HANDOVER, UNAVAILABLE)
        created_at: When the node was registered
    """
    node_id: str
    tee_type: TEEType
    cpu_cores: int
    attestation_token: Optional[AttestationToken] = None
    is_dirty: bool = False
    last_tenant: Optional[str] = None
    state: NodeState = field(default=NodeState.HEALTHY)
    created_at: datetime = field(default_factory=datetime.now)

    def is_attestation_fresh(self, freshness_threshold_minutes: int = 5) -> bool:
        """
        Check if the node's attestation is fresh (issued recently).
        
        Args:
            freshness_threshold_minutes: Maximum age in minutes to be considered fresh
            
        Returns:
            True if attestation exists, is valid, and is fresh
        """
        if self.attestation_token is None:
            return False
        
        if not self.attestation_token.is_valid():
            return False
        
        age = datetime.now() - self.attestation_token.issued_at
        return age < timedelta(minutes=freshness_threshold_minutes)

    def mark_dirty(self, tenant_id: str) -> None:
        """
        Mark the node as dirty (contains residual data from a tenant).
        
        Args:
            tenant_id: Identifier of the tenant that just used this node
        """
        self.is_dirty = True
        self.last_tenant = tenant_id
        self.state = NodeState.DIRTY

    def mark_clean(self) -> None:
        """
        Mark the node as clean (ready for new tenants; handover complete).
        """
        self.is_dirty = False
        self.state = NodeState.HEALTHY

    def enter_handover(self) -> None:
        """
        Transition node to IN_HANDOVER state (sanitization in progress).
        """
        self.state = NodeState.IN_HANDOVER

    def exit_handover(self, success: bool) -> None:
        """
        Transition node out of IN_HANDOVER state.
        
        Args:
            success: Whether the handover completed successfully
        """
        if success:
            self.mark_clean()
        else:
            self.state = NodeState.UNAVAILABLE

    def can_accept_job(self) -> bool:
        """
        Determine if the node can accept a new job.
        
        A node can accept a job if:
        - It is in HEALTHY state
        - Its attestation is fresh
        - It is not dirty
        
        Returns:
            True if the node can accept a job
        """
        return (
            self.state == NodeState.HEALTHY
            and self.is_attestation_fresh()
            and not self.is_dirty
        )

    def has_tee(self) -> bool:
        """Check if the node has any TEE support."""
        return self.tee_type != TEEType.NONE

    def has_sufficient_cores(self, required_cores: int) -> bool:
        """
        Check if the node has sufficient CPU cores for a job.
        
        Args:
            required_cores: Number of cores required by the job
            
        Returns:
            True if node has at least required_cores available
        """
        return self.cpu_cores >= required_cores

    def update_attestation(self, token: AttestationToken) -> None:
        """
        Update the node's attestation token (e.g., after re-attestation).
        
        Args:
            token: New attestation token
        """
        self.attestation_token = token

    def __repr__(self) -> str:
        tee = self.tee_type.value
        status = "DIRTY" if self.is_dirty else "CLEAN"
        attest_status = "FRESH" if self.is_attestation_fresh() else "STALE"
        return (f"Node(id={self.node_id}, tee={tee}, cores={self.cpu_cores}, "
                f"status={status}, attest={attest_status})")
