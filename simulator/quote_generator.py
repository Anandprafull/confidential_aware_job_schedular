"""
Quote Generation Utilities for POC Testing

Generates realistic Intel TDX and AMD SEV-SNP quotes for testing
the attestation validation pipeline without real hardware.

This module creates quotes with:
- Valid/invalid signatures
- Different PCR values
- Certificate chains with various states
- Anti-replay nonce handling
"""

from datetime import datetime, timedelta
from typing import Dict, Optional
import hashlib
import secrets
import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from core.attestation_crypto import (
    TEEVendor, AttestationQuote, Certificate, CertificateChain
)


class QuoteGenerator:
    """
    Generates realistic attestation quotes for testing.
    Supports both Intel TDX and AMD SEV-SNP quote formats.
    """
    
    def __init__(self):
        self.nonce_counter = 0
        self.revoked_certs = set()
    
    def generate_intel_tdx_quote(
        self,
        node_id: str,
        tampered: bool = False,
        expired_cert: bool = False,
        revoked_cert: bool = False
    ) -> AttestationQuote:
        """
        Generate a simulated Intel TDX attestation quote.
        
        Args:
            node_id: Node identifier
            tampered: If True, generate invalid signature (for testing rejection)
            expired_cert: If True, include expired certificate in chain
            revoked_cert: If True, mark certificate as revoked
            
        Returns:
            AttestationQuote ready for validation
        """
        # Generate quote body (simulated TEE measurement)
        quote_body = self._generate_quote_body(node_id, "tdx")
        
        # Generate certificate chain
        cert_chain = self._generate_cert_chain(
            vendor=TEEVendor.INTEL_TDX,
            expired=expired_cert,
            revoked=revoked_cert
        )
        
        # Generate signature
        signature = self._generate_signature(quote_body, cert_chain, tampered)
        
        # Generate PCR values (platform measurements)
        pcr_values = self._generate_tdx_pcr_values()
        
        # Generate nonce for replay prevention
        nonce = self._generate_nonce()
        
        return AttestationQuote(
            vendor=TEEVendor.INTEL_TDX,
            node_id=node_id,
            quote_body=quote_body,
            signature=signature,
            cert_chain=cert_chain,
            pcr_values=pcr_values,
            nonce=nonce,
            generated_at=datetime.now()
        )
    
    def generate_amd_sevsnp_quote(
        self,
        node_id: str,
        tampered: bool = False,
        expired_cert: bool = False,
        revoked_cert: bool = False
    ) -> AttestationQuote:
        """
        Generate a simulated AMD SEV-SNP attestation report.
        
        Args:
            node_id: Node identifier
            tampered: If True, generate invalid signature
            expired_cert: If True, include expired certificate
            revoked_cert: If True, mark certificate as revoked
            
        Returns:
            AttestationQuote ready for validation
        """
        # Generate report body (AMD's format)
        quote_body = self._generate_quote_body(node_id, "sev-snp")
        
        # Generate certificate chain (AMD uses different CAs)
        cert_chain = self._generate_cert_chain(
            vendor=TEEVendor.AMD_SEV_SNP,
            expired=expired_cert,
            revoked=revoked_cert
        )
        
        # Generate signature
        signature = self._generate_signature(quote_body, cert_chain, tampered)
        
        # Generate PCR values (AMD's register layout)
        pcr_values = self._generate_sevsnp_pcr_values()
        
        # Generate nonce
        nonce = self._generate_nonce()
        
        return AttestationQuote(
            vendor=TEEVendor.AMD_SEV_SNP,
            node_id=node_id,
            quote_body=quote_body,
            signature=signature,
            cert_chain=cert_chain,
            pcr_values=pcr_values,
            nonce=nonce,
            generated_at=datetime.now()
        )
    
    def _generate_quote_body(self, node_id: str, tee_type: str) -> bytes:
        """Generate quote body containing node attestation data"""
        data = f"{node_id}-{tee_type}-{datetime.now().isoformat()}".encode()
        # Add some cryptographic material
        data += secrets.token_bytes(32)
        return data
    
    def _generate_cert_chain(
        self,
        vendor: TEEVendor,
        expired: bool = False,
        revoked: bool = False
    ) -> CertificateChain:
        """Generate a realistic certificate chain"""
        now = datetime.now()
        
        # Define vendor-specific CA names
        if vendor == TEEVendor.INTEL_TDX:
            root_name = "Intel ECC Platform CA"
            intermediate_name = "Intel ECC Attestation CA"
            leaf_name = "Intel ECC Quote Signing"
        else:  # AMD_SEV_SNP
            root_name = "AMD Root Attestation Authority"
            intermediate_name = "AMD Intermediate Attestation Authority"
            leaf_name = "AMD Quote Signing Certificate"
        
        # Root CA certificate
        root_expiry = now + timedelta(days=365 * 10)
        if expired:
            root_expiry = now - timedelta(days=1)
        
        root_cert = Certificate(
            cert_id=f"root-{vendor.value}",
            issuer=root_name,  # Self-signed
            subject=root_name,
            public_key_hash=hashlib.sha256(b"root-pubkey").hexdigest(),
            issued_at=now - timedelta(days=365),
            expires_at=root_expiry,
            serial_number="0001",
            is_revoked=revoked if revoked else False
        )
        
        # Intermediate CA
        intermediate_cert = Certificate(
            cert_id=f"intermediate-{vendor.value}",
            issuer=root_name,  # Signed by root
            subject=intermediate_name,
            public_key_hash=hashlib.sha256(b"intermediate-pubkey").hexdigest(),
            issued_at=now - timedelta(days=180),
            expires_at=now + timedelta(days=180),
            serial_number="0002",
            is_revoked=False
        )
        
        # Leaf certificate (used to sign quotes)
        leaf_cert = Certificate(
            cert_id=f"leaf-{vendor.value}",
            issuer=intermediate_name,  # Signed by intermediate
            subject=leaf_name,
            public_key_hash=hashlib.sha256(b"leaf-pubkey").hexdigest(),
            issued_at=now - timedelta(days=30),
            expires_at=now + timedelta(days=330),
            serial_number="0003",
            is_revoked=revoked if revoked else False
        )
        
        return CertificateChain(certificates=[root_cert, intermediate_cert, leaf_cert])
    
    def _generate_signature(
        self,
        quote_body: bytes,
        cert_chain: CertificateChain,
        tampered: bool = False
    ) -> bytes:
        """
        Generate signature for quote.
        Must match the validation logic in attestation_crypto.py
        """
        if tampered:
            # Return obviously invalid signature (too short)
            return b"invalid-signature"
        
        # Use the same logic as RealAttestationValidator._compute_expected_signature
        import hmac
        combined = quote_body + cert_chain.get_leaf().public_key_hash.encode()
        signature = hmac.new(
            b"simulation-key",
            combined,
            hashlib.sha256
        ).digest()
        return signature
    
    def _generate_tdx_pcr_values(self) -> Dict[int, str]:
        """Generate Intel TDX PCR values"""
        # TDX uses 4 RTMR (Runtime Trusted Measurement Registers)
        pcr_values = {}
        for i in range(4):
            # Each PCR is a SHA-384 hash in TDX
            pcr_hash = hashlib.sha256(f"tdx-rtmr-{i}".encode()).hexdigest()
            pcr_values[i] = pcr_hash
        return pcr_values
    
    def _generate_sevsnp_pcr_values(self) -> Dict[int, str]:
        """Generate AMD SEV-SNP PCR values"""
        # SEV-SNP uses multiple measurement registers
        pcr_values = {}
        for i in range(6):
            # Each PCR is a SHA-384 hash
            pcr_hash = hashlib.sha256(f"sevsnp-mr-{i}".encode()).hexdigest()
            pcr_values[i] = pcr_hash
        return pcr_values
    
    def _generate_nonce(self) -> str:
        """Generate unique nonce for replay attack prevention"""
        self.nonce_counter += 1
        nonce = secrets.token_hex(16)  # 32-character hex string
        return f"{nonce}-{self.nonce_counter}"
    
    def revoke_certificate(self, cert_id: str):
        """Mark a certificate as revoked (for CRL simulation)"""
        self.revoked_certs.add(cert_id)


# Singleton instance for use throughout POC
_quote_generator = QuoteGenerator()


def get_quote_generator() -> QuoteGenerator:
    """Get the global quote generator instance"""
    return _quote_generator
