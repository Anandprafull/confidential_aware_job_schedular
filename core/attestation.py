"""
Attestation Token: Represents cryptographic proof of node security state.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Optional


class TEEType(Enum):
    """Trusted Execution Environment types."""
    INTEL_TDX = "Intel_TDX"
    AMD_SEV = "AMD_SEV"
    NONE = "None"


@dataclass
class AttestationToken:
    """
    Represents a cryptographic attestation of a node's security state.
    
    In a real system, this would be a hardware-signed quote proving:
    - The node's TEE is operational
    - Memory is isolated
    - No unauthorized modifications have occurred
    
    Attributes:
        token_id: Unique identifier for this attestation token
        node_id: The node this token attests to
        tee_type: The TEE technology in use (Intel TDX, AMD SEV, None)
        issued_at: Timestamp when the attestation was generated
        expires_at: Timestamp when the attestation becomes invalid
        valid: Whether this token is cryptographically valid
    """
    token_id: str
    node_id: str
    tee_type: TEEType
    issued_at: datetime
    expires_at: datetime
    valid: bool = True

    def is_valid(self) -> bool:
        """
        Check if the attestation token is currently valid (not expired and cryptographically sound).
        
        Returns:
            True if token is valid and not expired, False otherwise
        """
        if not self.valid:
            return False
        return datetime.now() < self.expires_at

    def time_to_expiry(self) -> timedelta:
        """
        Calculate time remaining until token expiry.
        
        Returns:
            timedelta object; negative if already expired
        """
        return self.expires_at - datetime.now()

    def is_expiring_soon(self, threshold_minutes: int = 1) -> bool:
        """
        Check if token is expiring within the given threshold.
        
        Args:
            threshold_minutes: Minutes before expiry to consider as "soon"
            
        Returns:
            True if token will expire within threshold_minutes
        """
        time_left = self.time_to_expiry()
        return timedelta(0) <= time_left < timedelta(minutes=threshold_minutes)

    def __repr__(self) -> str:
        status = "VALID" if self.is_valid() else "EXPIRED"
        return (f"AttestationToken(token_id={self.token_id}, node_id={self.node_id}, "
                f"tee_type={self.tee_type.value}, status={status})")
