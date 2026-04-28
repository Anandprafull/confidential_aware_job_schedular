"""
Tests for Real Attestation Cryptographic Validation

Tests the 5-step validation pipeline:
1. Signature verification
2. Nonce validation (replay prevention)
3. PCR verification
4. Certificate chain validation
5. Revocation checking
"""

from datetime import datetime, timedelta

from core.attestation_crypto import (
    TEEVendor,
    RealAttestationValidator,
    AttestationValidator,
    Certificate,
    CertificateChain,
    AttestationQuote,
    AttestationError,
    SignatureVerificationError,
    NonceValidationError,
    PCRVerificationError,
    CertificateChainError,
    RevocationError,
)
from simulator.quote_generator import QuoteGenerator


class TestQuoteGeneration:
    """Test realistic quote generation for both Intel TDX and AMD SEV-SNP"""
    
    def test_generate_intel_tdx_quote(self):
        """Test Intel TDX quote generation"""
        gen = QuoteGenerator()
        quote = gen.generate_intel_tdx_quote("node-tdx-001")
        
        assert quote.vendor == TEEVendor.INTEL_TDX
        assert quote.node_id == "node-tdx-001"
        assert len(quote.quote_body) > 0
        assert len(quote.signature) > 0
        assert len(quote.pcr_values) == 4  # TDX has 4 RTMRs
        assert quote.nonce is not None
    
    def test_generate_amd_sevsnp_quote(self):
        """Test AMD SEV-SNP quote generation"""
        gen = QuoteGenerator()
        quote = gen.generate_amd_sevsnp_quote("node-sev-001")
        
        assert quote.vendor == TEEVendor.AMD_SEV_SNP
        assert quote.node_id == "node-sev-001"
        assert len(quote.quote_body) > 0
        assert len(quote.pcr_values) == 6  # SEV-SNP has 6 measurement registers
    
    def test_nonce_uniqueness(self):
        """Test that nonces are unique across quotes"""
        gen = QuoteGenerator()
        quote1 = gen.generate_intel_tdx_quote("node-1")
        quote2 = gen.generate_intel_tdx_quote("node-2")
        
        assert quote1.nonce != quote2.nonce


class TestSignatureVerification:
    """Test cryptographic signature verification"""
    
    def test_valid_signature(self):
        """Test that valid signature passes verification"""
        gen = QuoteGenerator()
        quote = gen.generate_intel_tdx_quote("node-tdx-001", tampered=False)
        
        validator = RealAttestationValidator()
        result = validator.validate_quote(quote)
        
        assert result.is_valid
        assert "SIGNATURE_VERIFIED" in result.validation_steps_passed
    
    def test_tampered_signature_rejection(self):
        """Test that tampered signature is rejected"""
        gen = QuoteGenerator()
        quote = gen.generate_intel_tdx_quote("node-tdx-001", tampered=True)
        
        validator = RealAttestationValidator()
        result = validator.validate_quote(quote)
        
        assert not result.is_valid
        assert len(result.errors) > 0
        assert any("Signature" in error for error in result.errors)


class TestNonceValidation:
    """Test nonce-based replay attack prevention"""
    
    def test_first_nonce_accepted(self):
        """Test that first occurrence of nonce is accepted"""
        gen = QuoteGenerator()
        quote = gen.generate_intel_tdx_quote("node-tdx-001")
        
        validator = RealAttestationValidator()
        result = validator.validate_quote(quote)
        
        assert result.is_valid
        assert "NONCE_VALIDATED" in result.validation_steps_passed
    
    def test_replayed_nonce_rejected(self):
        """Test that replayed nonce is rejected"""
        gen = QuoteGenerator()
        quote1 = gen.generate_intel_tdx_quote("node-tdx-001")
        
        validator = RealAttestationValidator()
        result1 = validator.validate_quote(quote1)
        assert result1.is_valid
        
        # Create second quote with same nonce
        quote2 = gen.generate_intel_tdx_quote("node-tdx-002")
        quote2.nonce = quote1.nonce  # Manually set same nonce (replay attempt)
        
        result2 = validator.validate_quote(quote2)
        assert not result2.is_valid
        assert any("replay" in error.lower() for error in result2.errors)
    
    def test_stale_quote_rejected(self):
        """Test that quotes older than 5 minutes are rejected"""
        gen = QuoteGenerator()
        quote = gen.generate_intel_tdx_quote("node-tdx-001")
        
        # Manually set generated_at to 6 minutes ago
        quote.generated_at = datetime.now() - timedelta(minutes=6)
        
        validator = RealAttestationValidator()
        result = validator.validate_quote(quote)
        
        assert not result.is_valid
        assert any("old" in error.lower() for error in result.errors)


class TestPCRVerification:
    """Test PCR (Platform Configuration Register) verification"""
    
    def test_valid_pcr_values(self):
        """Test that valid PCR values are accepted"""
        gen = QuoteGenerator()
        quote = gen.generate_intel_tdx_quote("node-tdx-001")
        
        validator = RealAttestationValidator()
        result = validator.validate_quote(quote)
        
        assert "PCR_VALUES_VERIFIED" in result.validation_steps_passed
    
    def test_missing_pcr_values_rejected(self):
        """Test that quote without PCR values is rejected"""
        gen = QuoteGenerator()
        quote = gen.generate_intel_tdx_quote("node-tdx-001")
        quote.pcr_values = {}  # Remove PCR values
        
        validator = RealAttestationValidator()
        result = validator.validate_quote(quote)
        
        assert not result.is_valid
        assert any("PCR" in error for error in result.errors)


class TestCertificateChainValidation:
    """Test certificate chain validation"""
    
    def test_valid_cert_chain(self):
        """Test that valid certificate chain is accepted"""
        gen = QuoteGenerator()
        quote = gen.generate_intel_tdx_quote("node-tdx-001")
        
        validator = RealAttestationValidator()
        result = validator.validate_quote(quote)
        
        assert "CERTIFICATE_CHAIN_VERIFIED" in result.validation_steps_passed
    
    def test_expired_certificate_rejected(self):
        """Test that expired certificate in chain is rejected"""
        gen = QuoteGenerator()
        quote = gen.generate_intel_tdx_quote(
            "node-tdx-001",
            expired_cert=True
        )
        
        validator = RealAttestationValidator()
        result = validator.validate_quote(quote)
        
        assert not result.is_valid
        assert any("Certificate" in error for error in result.errors)


class TestRevocationChecking:
    """Test certificate revocation list (CRL) checking"""
    
    def test_revoked_certificate_rejected(self):
        """Test that revoked certificate is rejected"""
        gen = QuoteGenerator()
        quote = gen.generate_intel_tdx_quote(
            "node-tdx-001",
            revoked_cert=True
        )
        
        validator = RealAttestationValidator()
        result = validator.validate_quote(quote)
        
        assert not result.is_valid
        assert any("revoked" in error.lower() for error in result.errors)


class TestMultiVendorValidation:
    """Test validation across different TEE vendors"""
    
    def test_intel_tdx_validation(self):
        """Test Intel TDX quote validation"""
        gen = QuoteGenerator()
        quote = gen.generate_intel_tdx_quote("node-tdx-001")
        
        result = AttestationValidator.validate(quote)
        assert result.is_valid
        assert result.vendor == TEEVendor.INTEL_TDX
    
    def test_amd_sevsnp_validation(self):
        """Test AMD SEV-SNP quote validation"""
        gen = QuoteGenerator()
        quote = gen.generate_amd_sevsnp_quote("node-sev-001")
        
        result = AttestationValidator.validate(quote)
        assert result.is_valid
        assert result.vendor == TEEVendor.AMD_SEV_SNP


class TestValidationErrorReporting:
    """Test error reporting and diagnostics"""
    
    def test_validation_errors_captured(self):
        """Test that validation errors are properly captured"""
        gen = QuoteGenerator()
        quote = gen.generate_intel_tdx_quote("node-tdx-001", tampered=True)
        
        validator = RealAttestationValidator()
        result = validator.validate_quote(quote)
        
        assert len(result.errors) > 0
        assert result.is_valid == False
    
    def test_validation_steps_logged(self):
        """Test that successful validation steps are logged"""
        gen = QuoteGenerator()
        quote = gen.generate_intel_tdx_quote("node-tdx-001")
        
        validator = RealAttestationValidator()
        result = validator.validate_quote(quote)
        
        assert len(result.validation_steps_passed) > 0
        assert "NONCE_VALIDATED" in result.validation_steps_passed


class TestIntegrationWithAttestationToken:
    """Test integration with AttestationToken class"""
    
    def test_token_with_quote_validation(self):
        """Test AttestationToken integrates with cryptographic validation"""
        from core.attestation import AttestationToken, TEEType
        
        gen = QuoteGenerator()
        quote = gen.generate_intel_tdx_quote("node-tdx-001")
        
        # Create token with quote
        token = AttestationToken(
            token_id="token-001",
            node_id="node-tdx-001",
            tee_type=TEEType.INTEL_TDX,
            issued_at=datetime.now(),
            expires_at=datetime.now() + timedelta(minutes=5),
            quote=quote
        )
        
        # Validate quote
        assert token.validate_quote_cryptography()
        assert token.is_valid()


if __name__ == "__main__":
    # Run tests manually
    test = TestQuoteGeneration()
    test.test_generate_intel_tdx_quote()
    test.test_generate_amd_sevsnp_quote()
    print("Basic tests completed")

