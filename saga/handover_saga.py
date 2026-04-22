"""
Handover Saga: Implements the state transition logic for node sanitization and re-attestation.

This is a mock implementation simulating the CTHP (Cryptographic Tenant Handover Protocol):
1. Scrub residual memory from previous tenant
2. Re-attest the node's TEE state
3. Verify attestation is valid
4. Mark node as clean for new tenant

In a real system, these steps would involve hardware-level operations and cryptographic verification.
"""

import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional
from enum import Enum

from core.node import Node
from core.job import Job
from core.attestation import AttestationToken, TEEType


class SagaState(Enum):
    """State of the Handover Saga execution."""
    PENDING = "PENDING"
    SCRUBBING = "SCRUBBING"
    RE_ATTESTING = "RE_ATTESTING"
    VERIFYING = "VERIFYING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


@dataclass
class HandoverResult:
    """Result of a handover saga execution."""
    success: bool
    node_id: str
    requesting_job_id: str
    previous_tenant_id: Optional[str]
    duration_seconds: float
    new_attestation_token: Optional[AttestationToken] = None
    failure_reason: Optional[str] = None

    def __repr__(self) -> str:
        status = "✓ SUCCESS" if self.success else f"✗ FAILED: {self.failure_reason}"
        return (f"HandoverResult(node={self.node_id}, job={self.requesting_job_id}, "
                f"{status}, duration={self.duration_seconds:.2f}s)")


class HandoverSaga:
    """
    Orchestrates the Confidential Tenant Handover Protocol (CTHP).
    
    The handover saga is triggered when a confidential job requests a node that:
    - Has been used by a previous tenant (is_dirty = True)
    - Needs memory/cache scrubbing before reuse
    
    Steps:
    1. SCRUBBING: Simulate cache/memory scrub operation (~1 second)
    2. RE_ATTESTING: Request fresh TEE attestation (~1.5 seconds)
    3. VERIFYING: Verify the new attestation is valid (~0.5 seconds)
    4. COMPLETED: Mark node as clean, ready for new tenant
    """

    # Simulated operation durations (in seconds)
    SCRUB_DURATION = 1.0
    RE_ATTEST_DURATION = 1.5
    VERIFY_DURATION = 0.5

    def execute_saga(self, node: Node, requesting_job: Job) -> HandoverResult:
        """
        Execute the Handover Saga: scrub, re-attest, verify, update state.
        
        Args:
            node: The dirty node requiring handover
            requesting_job: The job requesting placement on this node
            
        Returns:
            HandoverResult with success status, duration, and new attestation token
        """
        start_time = time.time()
        
        try:
            # Step 1: Scrub memory and caches
            previous_tenant = node.last_tenant
            self._scrub_memory(node)
            
            # Step 2: Request and receive fresh attestation
            new_token = self._re_attest_node(node)
            
            # Step 3: Verify the attestation
            if not self._verify_attestation(new_token, node):
                raise Exception("Attestation verification failed")
            
            # Step 4: Update node state
            node.update_attestation(new_token)
            node.mark_clean()
            
            duration = time.time() - start_time
            return HandoverResult(
                success=True,
                node_id=node.node_id,
                requesting_job_id=requesting_job.job_id,
                previous_tenant_id=previous_tenant,
                duration_seconds=duration,
                new_attestation_token=new_token,
            )
            
        except Exception as e:
            duration = time.time() - start_time
            node.exit_handover(success=False)
            return HandoverResult(
                success=False,
                node_id=node.node_id,
                requesting_job_id=requesting_job.job_id,
                previous_tenant_id=previous_tenant,
                duration_seconds=duration,
                failure_reason=str(e),
            )

    def _scrub_memory(self, node: Node) -> None:
        """
        Mock memory and cache scrubbing.
        
        In a real system, this would:
        - Execute cryptographic erase on memory regions
        - Flush CPU caches
        - Clear TLB entries
        - Perform verification
        
        Args:
            node: Node to scrub
        """
        node.enter_handover()
        print(f"  [SCRUB] Node {node.node_id}: Starting memory/cache scrub...")
        time.sleep(self.SCRUB_DURATION)
        print(f"  [SCRUB] Node {node.node_id}: Memory scrub completed ({self.SCRUB_DURATION}s)")

    def _re_attest_node(self, node: Node) -> AttestationToken:
        """
        Mock re-attestation of node TEE.
        
        In a real system, this would:
        - Send attestation request to TEE
        - Receive hardware-signed attestation quote
        - Include nonce from job request for freshness
        
        Args:
            node: Node to re-attest
            
        Returns:
            New AttestationToken with fresh timestamp
        """
        print(f"  [ATTEST] Node {node.node_id}: Requesting fresh TEE attestation...")
        time.sleep(self.RE_ATTEST_DURATION)
        
        issued_at = datetime.now()
        expires_at = issued_at + timedelta(hours=1)
        
        token = AttestationToken(
            token_id=f"attest-{node.node_id}-{issued_at.timestamp()}",
            node_id=node.node_id,
            tee_type=node.tee_type,
            issued_at=issued_at,
            expires_at=expires_at,
            valid=True,
        )
        print(f"  [ATTEST] Node {node.node_id}: Fresh attestation received: {token.token_id}")
        return token

    def _verify_attestation(self, token: AttestationToken, node: Node) -> bool:
        """
        Mock verification of attestation token.
        
        In a real system, this would:
        - Verify the hardware signature on the attestation quote
        - Check that the quote includes expected measurements (PCRs)
        - Verify the nonce to prevent replay attacks
        - Check against known vulnerable enclave list (if applicable)
        
        Args:
            token: The attestation token to verify
            node: The node being verified
            
        Returns:
            True if verification succeeds, False otherwise
        """
        print(f"  [VERIFY] Node {node.node_id}: Verifying attestation signature...")
        time.sleep(self.VERIFY_DURATION)
        
        # Mock verification: always succeeds for this POC
        if token.is_valid():
            print(f"  [VERIFY] Node {node.node_id}: Attestation verified ✓")
            return True
        else:
            print(f"  [VERIFY] Node {node.node_id}: Attestation INVALID ✗")
            return False


# Global saga instance (in production, would be a service)
_saga_instance = HandoverSaga()


def execute_handover_saga(node: Node, job: Job) -> HandoverResult:
    """
    Convenience function to execute the Handover Saga.
    
    Args:
        node: Dirty node requiring handover
        job: Job requesting placement
        
    Returns:
        HandoverResult with execution details
    """
    print(f"\n>>> [HANDOVER] Starting Handover Saga for Node {node.node_id} "
          f"(requesting Job {job.job_id})")
    result = _saga_instance.execute_saga(node, job)
    print(f"<<< [HANDOVER] Handover completed: {result}\n")
    return result
