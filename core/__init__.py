"""
Core domain models for the Confidential-Aware Job Scheduler.

This module defines the fundamental entities:
- Node: Represents a compute node with TEE support and attestation state
- Job: Represents a workload with security requirements
- AttestationToken: Represents the security state of a node at a point in time
"""

from .node import Node, TEEType, NodeState
from .job import Job, SecurityPolicy
from .attestation import AttestationToken

__all__ = [
    "Node",
    "TEEType",
    "NodeState",
    "Job",
    "SecurityPolicy",
    "AttestationToken",
]
