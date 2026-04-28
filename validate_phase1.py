"""
Quick validation of Phase 1: Real Attestation Crypto Module

Run this to test the attestation validation without pytest dependency.
"""

import sys
sys.path.insert(0, 'd:\\Code\\HPE\\cpp3\\pocs\\job schedular')

from datetime import datetime, timedelta
from core.attestation_crypto import (
    TEEVendor, RealAttestationValidator, AttestationValidator
)
from simulator.quote_generator import QuoteGenerator


def test_basic_quote_generation():
    """Test quote generation works"""
    print("✓ Testing Intel TDX quote generation...")
    gen = QuoteGenerator()
    quote = gen.generate_intel_tdx_quote("node-tdx-001")
    assert quote.vendor == TEEVendor.INTEL_TDX
    assert quote.node_id == "node-tdx-001"
    assert len(quote.pcr_values) == 4
    print("  ✓ Intel TDX quote generated successfully (4 PCRs)")
    
    print("✓ Testing AMD SEV-SNP quote generation...")
    quote2 = gen.generate_amd_sevsnp_quote("node-sev-001")
    assert quote2.vendor == TEEVendor.AMD_SEV_SNP
    assert len(quote2.pcr_values) == 6
    print("  ✓ AMD SEV-SNP quote generated successfully (6 PCRs)")


def test_valid_signature():
    """Test valid signature passes"""
    print("\n✓ Testing signature verification...")
    gen = QuoteGenerator()
    quote = gen.generate_intel_tdx_quote("node-tdx-001", tampered=False)
    
    validator = RealAttestationValidator()
    result = validator.validate_quote(quote)
    
    assert result.is_valid, f"Validation failed: {result.errors}"
    assert "SIGNATURE_VERIFIED" in result.validation_steps_passed
    print("  ✓ Valid signature accepted")


def test_tampered_signature():
    """Test tampered signature rejected"""
    print("✓ Testing tampered signature rejection...")
    gen = QuoteGenerator()
    quote = gen.generate_intel_tdx_quote("node-tdx-001", tampered=True)
    
    validator = RealAttestationValidator()
    result = validator.validate_quote(quote)
    
    assert not result.is_valid, "Tampered signature should be rejected!"
    assert len(result.errors) > 0
    print("  ✓ Tampered signature correctly rejected")
    print(f"    Error: {result.errors[0]}")


def test_nonce_validation():
    """Test nonce prevents replay attacks"""
    print("\n✓ Testing nonce validation (replay attack prevention)...")
    gen = QuoteGenerator()
    quote1 = gen.generate_intel_tdx_quote("node-tdx-001")
    
    validator = RealAttestationValidator()
    result1 = validator.validate_quote(quote1)
    assert result1.is_valid
    print("  ✓ First nonce accepted")
    
    # Try to replay same nonce
    quote2 = gen.generate_intel_tdx_quote("node-tdx-002")
    quote2.nonce = quote1.nonce  # Replay attack
    
    result2 = validator.validate_quote(quote2)
    assert not result2.is_valid, "Replayed nonce should be rejected!"
    print("  ✓ Replayed nonce correctly rejected (replay attack prevented)")


def test_stale_quote_rejection():
    """Test old quotes are rejected"""
    print("\n✓ Testing stale quote rejection...")
    gen = QuoteGenerator()
    quote = gen.generate_intel_tdx_quote("node-tdx-001")
    
    # Make quote 6 minutes old (past 5-min freshness window)
    quote.generated_at = datetime.now() - timedelta(minutes=6)
    
    validator = RealAttestationValidator()
    result = validator.validate_quote(quote)
    
    assert not result.is_valid, "Stale quote should be rejected!"
    print("  ✓ Quote older than 5 minutes correctly rejected")


def test_pcr_verification():
    """Test PCR values are verified"""
    print("\n✓ Testing PCR verification...")
    gen = QuoteGenerator()
    quote = gen.generate_intel_tdx_quote("node-tdx-001")
    
    validator = RealAttestationValidator()
    result = validator.validate_quote(quote)
    
    assert "PCR_VALUES_VERIFIED" in result.validation_steps_passed
    print("  ✓ PCR values verified successfully")
    print(f"    PCRs: {list(quote.pcr_values.keys())}")


def test_certificate_chain():
    """Test certificate chain validation"""
    print("\n✓ Testing certificate chain validation...")
    gen = QuoteGenerator()
    quote = gen.generate_intel_tdx_quote("node-tdx-001")
    
    validator = RealAttestationValidator()
    result = validator.validate_quote(quote)
    
    assert "CERTIFICATE_CHAIN_VERIFIED" in result.validation_steps_passed
    print("  ✓ Certificate chain validated successfully")
    print(f"    Chain depth: {len(quote.cert_chain.certificates)} certs")


def test_multi_vendor():
    """Test both vendors work"""
    print("\n✓ Testing multi-vendor support...")
    gen = QuoteGenerator()
    
    # Intel
    quote_intel = gen.generate_intel_tdx_quote("node-tdx-001")
    result_intel = AttestationValidator.validate(quote_intel)
    assert result_intel.is_valid
    assert result_intel.vendor == TEEVendor.INTEL_TDX
    print("  ✓ Intel TDX validation working")
    
    # AMD
    quote_amd = gen.generate_amd_sevsnp_quote("node-sev-001")
    result_amd = AttestationValidator.validate(quote_amd)
    assert result_amd.is_valid
    assert result_amd.vendor == TEEVendor.AMD_SEV_SNP
    print("  ✓ AMD SEV-SNP validation working")


def test_validation_pipeline():
    """Test full 5-step validation pipeline"""
    print("\n✓ Testing complete 5-step validation pipeline...")
    gen = QuoteGenerator()
    quote = gen.generate_intel_tdx_quote("node-tdx-001")
    
    validator = RealAttestationValidator()
    result = validator.validate_quote(quote)
    
    expected_steps = [
        "SIGNATURE_VERIFIED",
        "NONCE_VALIDATED",
        "PCR_VALUES_VERIFIED",
        "CERTIFICATE_CHAIN_VERIFIED",
        "REVOCATION_CHECK_PASSED"
    ]
    
    for step in expected_steps:
        assert step in result.validation_steps_passed, f"Missing step: {step}"
    
    print("  ✓ All 5 validation steps completed:")
    for i, step in enumerate(result.validation_steps_passed, 1):
        print(f"    {i}. {step}")


def main():
    """Run all validation tests"""
    print("=" * 70)
    print("PHASE 1: REAL ATTESTATION CRYPTOGRAPHIC VALIDATION")
    print("=" * 70)
    
    try:
        test_basic_quote_generation()
        test_valid_signature()
        test_tampered_signature()
        test_nonce_validation()
        test_stale_quote_rejection()
        test_pcr_verification()
        test_certificate_chain()
        test_multi_vendor()
        test_validation_pipeline()
        
        print("\n" + "=" * 70)
        print("✅ ALL PHASE 1 TESTS PASSED!")
        print("=" * 70)
        print("\nPhase 1 Deliverables:")
        print("  ✓ Real attestation quote generation (Intel TDX + AMD SEV-SNP)")
        print("  ✓ 5-step cryptographic validation pipeline")
        print("  ✓ Replay attack prevention (nonce validation)")
        print("  ✓ PCR firmware integrity checking")
        print("  ✓ Certificate chain validation")
        print("  ✓ CRL certificate revocation checking")
        print("\nReady for Phase 2: Advanced Scheduling Scenarios")
        return 0
        
    except AssertionError as e:
        print(f"\n❌ TEST FAILED: {e}")
        return 1
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
