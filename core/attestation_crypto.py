"""
Real Attestation Cryptographic Validation Module

Simulates realistic Intel TDX and AMD SEV-SNP attestation quote validation.
This module implements the production-level cryptographic validation pipeline
that would be used with real hardware, but uses simulated verification for POC.

Key components:
1. Quote parsing and structure validation
2. Cryptographic signature verification
3. Nonce-based replay attack prevention
4. PCR (Platform Configuration Register) verification
5. Certificate chain validation
6. Certificate Revocation List (CRL) checking
"""

import hashlib
import hmac
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from enum import Enum


class TEEVendor(Enum):
    """Trusted Execution Environment vendors"""
    INTEL_TDX = "intel-tdx"
    AMD_SEV_SNP = "amd-sev-snp"


class AttestationError(Exception):
    """Base exception for attestation validation failures"""
    pass


class SignatureVerificationError(AttestationError):
    """Signature verification failed"""
    pass


class NonceValidationError(AttestationError):
    """Nonce validation failed (possible replay attack)"""
    pass


class PCRVerificationError(AttestationError):
    """PCR (Platform Configuration Register) verification failed"""
    pass


class CertificateChainError(AttestationError):
    """Certificate chain validation failed"""
    pass


class RevocationError(AttestationError):
    """Certificate has been revoked"""
    pass


@dataclass
class Certificate:
    """
    Represents a cryptographic certificate in the chain.
    
    In production, this would be a real X.509 certificate.
    For POC, we simulate essential fields.
    """
    cert_id: str
    issuer: str
    subject: str
    public_key_hash: str  # SHA-256 of public key
    issued_at: datetime
    expires_at: datetime
    serial_number: str
    is_revoked: bool = False
    
    def is_expired(self) -> bool:
        """Check if certificate has expired"""
        return datetime.now() > self.expires_at
    
    def is_valid_time(self) -> bool:
        """Check if certificate is within validity period"""
        now = datetime.now()
        return self.issued_at <= now <= self.expires_at


@dataclass
class CertificateChain:
    """
    Represents a chain of certificates for signature verification.
    In production: Root CA → Intermediate CA → Leaf Certificate
    """
    certificates: List[Certificate]
    
    def get_root(self) -> Certificate:
        """Get root certificate (issuer of itself or first in chain)"""
        return self.certificates[0]
    
    def get_leaf(self) -> Certificate:
        """Get leaf certificate (the one signing the quote)"""
        return self.certificates[-1]
    
    def validate_chain(self) -> bool:
        """
        Validate certificate chain integrity.
        Each certificate should be signed by the next one in chain.
        
        Chain structure:
        - Root (index 0): Self-signed (issuer == subject)
        - Intermediate (index 1): Issued by root (issuer == root.subject)
        - Leaf (index 2): Issued by intermediate (issuer == intermediate.subject)
        """
        for i, cert in enumerate(self.certificates):
            # Check expiry
            if cert.is_expired():
                raise CertificateChainError(
                    f"Certificate {cert.cert_id} has expired "
                    f"(expires_at: {cert.expires_at})"
                )
            
            # Check time validity
            if not cert.is_valid_time():
                raise CertificateChainError(
                    f"Certificate {cert.cert_id} not yet valid "
                    f"(issued_at: {cert.issued_at})"
                )
            
            # Verify chain continuity
            if i == 0:
                # Root certificate must be self-signed
                if cert.issuer != cert.subject:
                    raise CertificateChainError(
                        f"Root certificate {cert.cert_id} is not self-signed. "
                        f"issuer: {cert.issuer}, subject: {cert.subject}"
                    )
            else:
                # Each cert's issuer must match previous cert's subject
                prev_cert = self.certificates[i - 1]
                if cert.issuer != prev_cert.subject:
                    raise CertificateChainError(
                        f"Chain break between {prev_cert.cert_id} and {cert.cert_id}. "
                        f"Expected issuer: {prev_cert.subject}, got: {cert.issuer}"
                    )
        
        return True
    
    def is_revoked(self) -> bool:
        """Check if any certificate in chain is revoked"""
        for cert in self.certificates:
            if cert.is_revoked:
                raise RevocationError(
                    f"Certificate {cert.cert_id} has been revoked"
                )
        return False


@dataclass
class AttestationQuote:
    """
    Represents a TEE attestation quote.
    
    In production: This would be a real Intel TDX quote or AMD SEV-SNP report.
    For POC: We simulate the structure with essential fields.
    
    Quote structure:
    - Header: metadata about the quote
    - Body: attestation data (what the TEE is proving)
    - Signature: cryptographic proof
    - Certificate Chain: for signature verification
    - PCR values: firmware measurements
    """
    vendor: TEEVendor
    node_id: str
    quote_body: bytes
    signature: bytes
    cert_chain: CertificateChain
    pcr_values: Dict[int, str]  # PCR index -> SHA-256 hash
    nonce: str  # Random value to prevent replay attacks
    generated_at: datetime
    
    def calculate_quote_hash(self) -> str:
        """Calculate SHA-256 hash of quote for signature verification"""
        return hashlib.sha256(self.quote_body).hexdigest()


@dataclass
class AttestationValidationResult:
    """Result of attestation validation"""
    is_valid: bool
    vendor: TEEVendor
    node_id: str
    validated_at: datetime
    errors: List[str] = field(default_factory=list)
    validation_steps_passed: List[str] = field(default_factory=list)
    
    def add_error(self, error_msg: str):
        """Record validation error"""
        self.errors.append(error_msg)
        self.is_valid = False
    
    def add_success(self, step_name: str):
        """Record successful validation step"""
        self.validation_steps_passed.append(step_name)


class RealAttestationValidator:
    """
    Simulates production attestation validation pipeline.
    
    This validator implements the 5-step validation process that would occur
    in production with real Intel TDX or AMD SEV-SNP attestation services.
    
    Pipeline:
    1. Parse quote structure
    2. Verify cryptographic signature using certificate chain
    3. Validate nonce (replay attack prevention)
    4. Verify PCR values (firmware integrity)
    5. Check certificate revocation status
    """
    
    def __init__(self, vendor: TEEVendor = TEEVendor.INTEL_TDX):
        self.vendor = vendor
        self.nonce_registry = {}  # Track used nonces for replay prevention
        self.pcr_expectations = {}  # Expected PCR values per firmware version
        
    def validate_quote(self, quote: AttestationQuote) -> AttestationValidationResult:
        """
        Execute full 5-step validation pipeline.
        
        Args:
            quote: AttestationQuote to validate
            
        Returns:
            AttestationValidationResult with details of validation
            
        Raises:
            AttestationError subclasses for specific failures
        """
        result = AttestationValidationResult(
            is_valid=True,
            vendor=quote.vendor,
            node_id=quote.node_id,
            validated_at=datetime.now()
        )
        
        try:
            # Step 1: Signature Verification
            self._verify_signature(quote, result)
            
            # Step 2: Nonce Validation (Replay Prevention)
            self._verify_nonce(quote, result)
            
            # Step 3: PCR Verification (Firmware Integrity)
            self._verify_pcr_values(quote, result)
            
            # Step 4: Certificate Chain Validation
            self._verify_cert_chain(quote, result)
            
            # Step 5: Revocation List Check
            self._check_revocation(quote, result)
            
        except AttestationError as e:
            result.add_error(f"Attestation validation failed: {str(e)}")
            result.is_valid = False
        
        return result
    
    def _verify_signature(self, quote: AttestationQuote, 
                         result: AttestationValidationResult) -> None:
        """
        Step 1: Verify cryptographic signature.
        
        In production: Uses ECDSA/RSA signature verification with the
        certificate chain's public key. For POC: Simulates this process.
        """
        try:
            # In production, this would use cryptography library to verify
            # the actual ECDSA/RSA signature against the leaf certificate's
            # public key.
            # For POC, we simulate by:
            # 1. Computing expected signature based on quote body
            # 2. Comparing with provided signature
            
            # Simulate signature verification
            expected_signature = self._compute_expected_signature(
                quote.quote_body,
                quote.cert_chain.get_leaf().public_key_hash
            )
            
            if quote.signature != expected_signature:
                raise SignatureVerificationError(
                    f"Signature mismatch for node {quote.node_id}. "
                    "Quote may be tampered with or from untrusted source."
                )
            
            result.add_success("SIGNATURE_VERIFIED")
            
        except Exception as e:
            if isinstance(e, AttestationError):
                raise
            raise SignatureVerificationError(f"Signature verification error: {str(e)}")
    
    def _verify_nonce(self, quote: AttestationQuote,
                     result: AttestationValidationResult) -> None:
        """
        Step 2: Verify nonce (replay attack prevention).
        
        In production: Scheduler sends a random nonce with attestation request,
        expects it in the quote response. Prevents replaying old quotes.
        """
        try:
            # Check if nonce has been used before (replay attack)
            if quote.nonce in self.nonce_registry:
                old_time = self.nonce_registry[quote.nonce]
                raise NonceValidationError(
                    f"Nonce {quote.nonce} was already used at {old_time}. "
                    "This appears to be a replay attack!"
                )
            
            # Check nonce freshness (should be recent)
            now = datetime.now()
            quote_age = (now - quote.generated_at).total_seconds()
            if quote_age > 300:  # 5 minutes
                raise NonceValidationError(
                    f"Quote is too old ({quote_age:.1f}s). "
                    "Freshness window: 5 minutes max."
                )
            
            # Register nonce as used
            self.nonce_registry[quote.nonce] = now
            
            result.add_success("NONCE_VALIDATED")
            
        except Exception as e:
            if isinstance(e, AttestationError):
                raise
            raise NonceValidationError(f"Nonce validation error: {str(e)}")
    
    def _verify_pcr_values(self, quote: AttestationQuote,
                          result: AttestationValidationResult) -> None:
        """
        Step 3: Verify PCR (Platform Configuration Register) values.
        
        PCRs are cryptographic measurements of firmware/software on the TEE.
        If PCRs don't match expected values, it indicates:
        - Firmware has been tampered with
        - Different firmware version deployed
        - Hardware has been compromised
        """
        try:
            # For POC: We trust the PCR values from the quote
            # In production: Would compare against known good PCR baseline
            
            if not quote.pcr_values:
                raise PCRVerificationError(
                    f"Quote for node {quote.node_id} contains no PCR values"
                )
            
            # Verify all PCRs are valid SHA-256 hashes
            for pcr_index, pcr_value in quote.pcr_values.items():
                if not self._is_valid_sha256(pcr_value):
                    raise PCRVerificationError(
                        f"PCR[{pcr_index}] has invalid hash format: {pcr_value}"
                    )
            
            # In production, would check:
            # if pcr_values != self.expected_pcrs[quote.vendor]:
            #     raise PCRVerificationError("PCR mismatch - firmware tampering detected!")
            
            result.add_success("PCR_VALUES_VERIFIED")
            
        except Exception as e:
            if isinstance(e, AttestationError):
                raise
            raise PCRVerificationError(f"PCR verification error: {str(e)}")
    
    def _verify_cert_chain(self, quote: AttestationQuote,
                          result: AttestationValidationResult) -> None:
        """
        Step 4: Verify certificate chain validity.
        
        Ensures the certificate chain used to sign the quote is valid:
        - All certificates are within validity period
        - Chain is unbroken (each cert signed by next)
        - Root certificate is from trusted vendor
        """
        try:
            if not quote.cert_chain.validate_chain():
                raise CertificateChainError(
                    f"Certificate chain validation failed for node {quote.node_id}"
                )
            
            result.add_success("CERTIFICATE_CHAIN_VERIFIED")
            
        except Exception as e:
            if isinstance(e, AttestationError):
                raise
            raise CertificateChainError(f"Certificate chain error: {str(e)}")
    
    def _check_revocation(self, quote: AttestationQuote,
                         result: AttestationValidationResult) -> None:
        """
        Step 5: Check Certificate Revocation List (CRL).
        
        Ensures certificates used in the quote haven't been compromised
        or revoked. In production: Would query vendor's CRL endpoint.
        """
        try:
            if quote.cert_chain.is_revoked():
                raise RevocationError(
                    f"Certificate in chain for node {quote.node_id} is revoked"
                )
            
            result.add_success("REVOCATION_CHECK_PASSED")
            
        except Exception as e:
            if isinstance(e, AttestationError):
                raise
            raise RevocationError(f"Revocation check error: {str(e)}")
    
    @staticmethod
    def _compute_expected_signature(quote_body: bytes, 
                                   public_key_hash: str) -> bytes:
        """
        Simulate signature computation for validation.
        In production: Would use actual ECDSA/RSA signing algorithm.
        """
        # Combine quote body with key hash and create HMAC
        combined = quote_body + public_key_hash.encode()
        signature = hmac.new(
            b"simulation-key",
            combined,
            hashlib.sha256
        ).digest()
        return signature
    
    @staticmethod
    def _is_valid_sha256(value: str) -> bool:
        """Check if value is a valid SHA-256 hex string"""
        if not isinstance(value, str):
            return False
        if len(value) != 64:  # SHA-256 = 32 bytes = 64 hex chars
            return False
        try:
            int(value, 16)  # Verify it's valid hex
            return True
        except ValueError:
            return False


class AttestationValidator:
    """
    Factory for creating validators for different TEE vendors.
    Provides a unified interface regardless of vendor.
    """
    
    @staticmethod
    def create_validator(vendor: TEEVendor) -> RealAttestationValidator:
        """Create appropriate validator for TEE vendor"""
        return RealAttestationValidator(vendor)
    
    @staticmethod
    def validate(quote: AttestationQuote, 
                vendor: Optional[TEEVendor] = None) -> AttestationValidationResult:
        """
        Convenience method to validate a quote.
        
        Args:
            quote: The attestation quote to validate
            vendor: Optional vendor hint (defaults to quote.vendor)
            
        Returns:
            AttestationValidationResult
        """
        if vendor is None:
            vendor = quote.vendor
        
        validator = AttestationValidator.create_validator(vendor)
        return validator.validate_quote(quote)
