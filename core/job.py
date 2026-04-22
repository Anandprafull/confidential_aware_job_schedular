"""
Job: Represents a workload submitted to the scheduler.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional

from .node import Node, TEEType


class SecurityPolicy(Enum):
    """Security requirements for a job."""
    STRICT_CONFIDENTIAL = "STRICT_CONFIDENTIAL"
    """Job contains highly sensitive data; must run on a TEE node with fresh attestation."""
    
    PREFERRED_CONFIDENTIAL = "PREFERRED_CONFIDENTIAL"
    """Job prefers TEE but can run on non-TEE nodes (with lower priority)."""
    
    PUBLIC = "PUBLIC"
    """No confidentiality requirement; can run on any available node."""


@dataclass
class Job:
    """
    Represents a workload/job submitted to the scheduler.
    
    A job specifies:
    - Computational requirements (CPU cores)
    - Security requirements (must it run on a TEE? How strict?)
    - Current assignment state
    
    Attributes:
        job_id: Unique identifier for the job
        required_cores: Minimum CPU cores needed
        security_policy: Security requirement (STRICT_CONFIDENTIAL, PREFERRED_CONFIDENTIAL, PUBLIC)
        tenant_id: Identifier of the tenant submitting this job (for audit/isolation)
        assigned_node: The node this job was scheduled to (initially None)
        created_at: When the job was submitted
        scheduled_at: When the job was scheduled (initially None)
    """
    job_id: str
    required_cores: int
    security_policy: SecurityPolicy
    tenant_id: str
    assigned_node: Optional[Node] = None
    created_at: datetime = field(default_factory=datetime.now)
    scheduled_at: Optional[datetime] = None

    def get_security_level(self) -> int:
        """
        Return a numeric security level (higher = more strict).
        
        Returns:
            3 for STRICT_CONFIDENTIAL, 2 for PREFERRED_CONFIDENTIAL, 1 for PUBLIC
        """
        level_map = {
            SecurityPolicy.STRICT_CONFIDENTIAL: 3,
            SecurityPolicy.PREFERRED_CONFIDENTIAL: 2,
            SecurityPolicy.PUBLIC: 1,
        }
        return level_map[self.security_policy]

    def requires_tee(self) -> bool:
        """
        Determine if this job requires a TEE node.
        
        Returns:
            True for STRICT_CONFIDENTIAL, False otherwise
        """
        return self.security_policy == SecurityPolicy.STRICT_CONFIDENTIAL

    def can_run_on(self, node: Node) -> bool:
        """
        Determine if this job can be placed on a given node.
        
        Placement rules:
        - Job must have sufficient cores available
        - If STRICT_CONFIDENTIAL: node must have TEE and fresh attestation
        - If PREFERRED_CONFIDENTIAL: node must have TEE (fresh attestation preferred)
        - If PUBLIC: any node with sufficient cores works
        
        Args:
            node: The candidate node
            
        Returns:
            True if the job can be placed on this node
        """
        # Check core availability
        if not node.has_sufficient_cores(self.required_cores):
            return False
        
        # Check security requirements
        if self.security_policy == SecurityPolicy.STRICT_CONFIDENTIAL:
            return node.has_tee() and node.is_attestation_fresh()
        elif self.security_policy == SecurityPolicy.PREFERRED_CONFIDENTIAL:
            return node.has_tee()
        else:  # PUBLIC
            return True

    def assign_to_node(self, node: Node) -> None:
        """
        Assign this job to a node and record scheduling time.
        
        Args:
            node: The node to assign to
        """
        self.assigned_node = node
        self.scheduled_at = datetime.now()

    def is_assigned(self) -> bool:
        """Check if the job has been assigned to a node."""
        return self.assigned_node is not None

    def waiting_time_seconds(self) -> float:
        """
        Calculate the time this job spent waiting for scheduling.
        
        Returns:
            Seconds between job creation and scheduling (0 if not yet scheduled)
        """
        if self.scheduled_at is None:
            return (datetime.now() - self.created_at).total_seconds()
        return (self.scheduled_at - self.created_at).total_seconds()

    def __repr__(self) -> str:
        policy = self.security_policy.value
        assigned = f"→{self.assigned_node.node_id}" if self.assigned_node else "→UNASSIGNED"
        return f"Job(id={self.job_id}, cores={self.required_cores}, policy={policy}, {assigned})"
