"""
Attestation Token: Represents cryptographic proof of node security state.

This module provides both simple token-based attestation (for POC) and
realistic cryptographic validation (production simulation).
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from attestation_crypto import AttestationQuote, AttestationValidationResult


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
        quote: (Optional) Underlying AttestationQuote for crypto validation
        validation_result: (Optional) Result of cryptographic validation
    """
    token_id: str
    node_id: str
    tee_type: TEEType
    issued_at: datetime
    expires_at: datetime
    valid: bool = True
    quote: Optional['AttestationQuote'] = None
    validation_result: Optional['AttestationValidationResult'] = None

    def is_valid(self) -> bool:
        """
        Check if the attestation token is currently valid (not expired and cryptographically sound).
        
        Validation checks:
        1. Token not expired
        2. Token marked as valid flag
        3. If quote present: cryptographic signature valid
        4. If quote present: nonce valid (replay prevention)
        5. If quote present: PCR values verified
        6. If quote present: certificate chain valid
        7. If quote present: certificates not revoked
        
        Returns:
            True if all validation checks pass, False otherwise
        """
        # Basic validity flag
        if not self.valid:
            return False
        
        # Check expiry
        if datetime.now() >= self.expires_at:
            return False
        
        # If quote present, perform cryptographic validation
        if self.quote is not None:
            if self.validation_result is None:
                # Quote present but not validated yet
                return False
            return self.validation_result.is_valid
        
        # No quote = simple attestation (still valid if not expired)
        return True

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

    def validate_quote_cryptography(self) -> bool:
        """
        Perform cryptographic validation of the underlying quote.
        
        This is called during attestation to simulate production-level
        cryptographic verification (signature, nonce, PCR, cert chain, CRL).
        
        Returns:
            True if quote passes all cryptographic checks
            
        Raises:
            ImportError: If attestation_crypto module not available
        """
        if self.quote is None:
            return True  # No quote = nothing to validate
        
        try:
            from attestation_crypto import AttestationValidator
            validator = AttestationValidator()
            self.validation_result = validator.validate(self.quote)
            self.valid = self.validation_result.is_valid
            return self.valid
        except ImportError:
            raise ImportError(
                "attestation_crypto module not available. "
                "Ensure attestation_crypto.py is in core/ directory."
            )

    def __repr__(self) -> str:
        status = "VALID" if self.is_valid() else "EXPIRED"
        return (f"AttestationToken(token_id={self.token_id}, node_id={self.node_id}, "
                f"tee_type={self.tee_type.value}, status={status})")
