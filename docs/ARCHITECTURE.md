# Confidential-Aware Job Scheduler: Architecture Document

**Version:** 1.0  
**Date:** April 2026  
**Purpose:** Design document and conceptual overview for Confidential Computing HPC Scheduling

---

## Executive Summary

This document describes a **Scheduler Middleware** approach to make HPC job schedulers "security-literate." Unlike standard schedulers (Slurm, Kubernetes) that only consider CPU/RAM availability, this scheduler adds security-aware placement logic:

- **TEE Capability Matching:** Jobs requiring TEE (Trusted Execution Environment) are only placed on nodes with appropriate hardware (Intel TDX, AMD SEV-SNP).
- **Attestation Validation:** Before placement, cryptographic attestation tokens are verified to prove the node's security state is fresh and valid.
- **Confidential Tenant Handover:** When a node transitions between tenants, a sanitization protocol (Handover Saga) scrubs residual data and proves the isolation is maintained.
- **Multi-Security Policy Support:** Jobs specify security requirements (STRICT_CONFIDENTIAL, PREFERRED_CONFIDENTIAL, or PUBLIC), and the scheduler respects them.

---

## 1. Architecture Overview

### 1.1 System Components

```
┌─────────────────────────────────────────────────────────────────┐
│  Job Submission Interface                                       │
│  (User/API submits Job with SecurityPolicy)                     │
└────────────────────────┬────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────────┐
│  Confidential Scheduler (Middleware)                            │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │ 1. Filter by Security Policy                            │   │
│  │ 2. Validate Attestation (Fresh? Valid?)                 │   │
│  │ 3. Check for Dirty Nodes (Residual Tenant Data?)        │   │
│  │ 4. Select Best-Fit Node                                 │   │
│  └─────────────────────────────────────────────────────────┘   │
└──────────────┬───────────────────────────┬──────────────────────┘
               │                           │
               ▼                           ▼
┌──────────────────────────┐   ┌───────────────────────────┐
│  Domain Registry         │   │  Handover Saga            │
│  (Node Inventory,        │   │  (Memory Scrub +          │
│   Attestation State)     │   │   Re-Attest + Verify)     │
└──────────────────────────┘   └───────────────────────────┘
               │                           │
               └───────────────┬───────────┘
                               ▼
┌─────────────────────────────────────────────────────────────────┐
│  Standard Scheduler (Slurm/Kubernetes)                          │
│  (Places job on validated node)                                 │
└─────────────────────────────────────────────────────────────────┘
```

### 1.2 Data Model

#### Node State
```
Node {
  node_id: str
  tee_type: INTEL_TDX | AMD_SEV | NONE
  cpu_cores: int
  attestation_token: AttestationToken (with issue/expiry timestamps)
  is_dirty: bool (residual tenant data present?)
  last_tenant: str (audit trail)
  state: HEALTHY | DIRTY | IN_HANDOVER | UNAVAILABLE
}
```

#### Job Security Policy
```
Job {
  job_id: str
  required_cores: int
  security_policy: STRICT_CONFIDENTIAL | PREFERRED_CONFIDENTIAL | PUBLIC
  tenant_id: str
  assigned_node: Node (after scheduling)
}
```

#### Attestation Token
```
AttestationToken {
  token_id: str
  node_id: str
  tee_type: INTEL_TDX | AMD_SEV
  issued_at: datetime
  expires_at: datetime
  valid: bool (cryptographically verified?)
}
```

---

## 2. Implementation Approaches: Comparison

| Feature | **Scheduler Middleware (POC)** | **Native Plugin (Slurm SPANK)** | **Custom Scheduler (K8s)** |
|---------|--------------------------------|--------------------------------|---------------------------|
| **Integration** | Pre-filters nodes above Slurm | Slurm plugin hook | Custom K8s scheduler |
| **Performance** | ~100ms per job (filter + attest check) | ~10ms (native) | ~500ms (API calls) |
| **Implementation Effort** | Low (Python, ~500 LOC) | High (C, deep Slurm knowledge) | Medium (Go, K8s SDK) |
| **Production Readiness** | POC/Prototype | Production | Production |
| **Debugging** | Easy (Python debugging tools) | Hard (C debugging, kernel traces) | Medium (K8s event logs) |
| **Scalability** | Up to 1000s of nodes | Up to 10000s of nodes | Up to 10000s of nodes |
| **Vendor Agnostic** | Yes (works with any scheduler) | Slurm-only | K8s-only |
| **Best For** | **Prototype, proof-of-concept** | **Large HPC clusters** | **Cloud-native workloads** |

**For this POC, we chose the Scheduler Middleware approach because:**
- Faster to prototype and demonstrate core logic
- Easy to debug and iterate with mentor feedback
- Clear separation between scheduling logic and infrastructure
- Can be extended to a Slurm SPANK plugin later

---

## 3. Scheduling Algorithm

### 3.1 Placement Decision Flow

```
┌─────────────────────────────────────────┐
│ Job Arrives: schedule(job)              │
└────────────────┬────────────────────────┘
                 │
                 ▼
        ┌────────────────┐
        │ Filter Nodes   │
        │ by Security    │
        │ Policy         │
        └────────┬───────┘
                 │
         ┌───────┴────────┬────────────┐
         │ STRICT?        │ PREFERRED? │ PUBLIC?
         │                │            │
         ▼                ▼            ▼
    Only TEE       TEE preferred  Any available
    Fresh attest   (TEE || non)    with cores
         │                │            │
         └───────────────┬┴────────────┘
                         │
                         ▼
         ┌───────────────────────────────┐
         │ No candidates?                │
         │ → REJECTED                    │
         └───────────────┬───────────────┘
                         │ Candidates exist
                         ▼
       ┌─────────────────────────────────┐
       │ Split: Clean vs. Dirty nodes    │
       └────────┬──────────────┬─────────┘
                │              │
                ▼ Clean nodes  ▼ Dirty nodes
          ┌──────────────┐  ┌──────────────┐
          │ Place on     │  │ Place on     │
          │ clean node   │  │ dirty node   │
          │ (no handover)│  │ (requires    │
          │ → PLACED     │  │  handover)   │
          │              │  │ → PLACED     │
          └──────────────┘  │   (flag)     │
                            └──────────────┘
                 │
                 ▼
       ┌──────────────────────────┐
       │ Return SchedulingDecision│
       │ (node, reason, handover?)│
       └──────────────────────────┘
```

### 3.2 Placement Rules by Security Policy

#### STRICT_CONFIDENTIAL
- **Node Requirements:**
  - Must have a TEE (Intel TDX or AMD SEV)
  - Attestation must be fresh (< 5 minutes old)
  - Must have sufficient cores
  - May be dirty (handover will be executed)
- **Rationale:** Highly sensitive jobs cannot run on non-isolated hardware.

#### PREFERRED_CONFIDENTIAL
- **Node Requirements:**
  - May have a TEE (preferred) or non-TEE (fallback)
  - Must have sufficient cores
  - May be dirty (handover will be executed)
- **Rationale:** Jobs prefer isolation but can tolerate non-TEE if necessary.

#### PUBLIC
- **Node Requirements:**
  - Any node with sufficient cores
  - TEE or non-TEE, clean or dirty
  - No attestation requirement
- **Rationale:** Public workloads have no special security needs.

### 3.3 Best-Fit Selection

When multiple nodes are eligible, the scheduler selects the best-fit using this priority:

1. **Cleanliness:** Prefer clean nodes over dirty nodes (minimizes handover delay)
2. **Core Efficiency:** Among nodes of same cleanliness, prefer minimal excess cores (packing efficiency)
3. **Tie-breaker:** Node ID (alphabetical)

**Example:**
- Node A: 8 cores, clean
- Node B: 8 cores, dirty
- Job requires 4 cores

→ **Selection:** Node A (clean, no handover overhead)

---

## 4. Confidential Tenant Handover Protocol (CTHP)

### 4.1 Why Handover?

When a job from Tenant B runs on a node previously used by Tenant A:

**Without Handover (Unsafe):**
- Tenant A's data may remain in CPU caches, DRAM, or TLB
- Tenant B could extract Tenant A's secrets via side-channel attacks
- Violates zero-remanence principle

**With Handover (Secure):**
- Cryptographic erase of memory and caches
- Fresh attestation to prove isolation is intact
- Cryptographic verification of state transition

### 4.2 Handover Saga Steps

```
┌──────────────────────────────────────────────────────────────┐
│ Dirty Node Detected                                          │
│ (Node has residual data from previous tenant)                │
└────────────────────────────┬─────────────────────────────────┘
                             │
                             ▼
       ┌─────────────────────────────────────────┐
       │ STEP 1: Scrub Memory & Caches           │
       │ - Flush CPU L1/L2/L3 caches             │
       │ - Cryptographic erase of DRAM regions   │
       │ - Flush TLB (Translation Lookaside)     │
       │ Duration: ~1 second                     │
       └────────────────┬────────────────────────┘
                        │
                        ▼
       ┌────────────────────────────────────────┐
       │ STEP 2: Re-Attest TEE                  │
       │ - Request fresh attestation from TEE   │
       │ - TEE signs proof of clean state       │
       │ - Include nonce from requesting job    │
       │ Duration: ~1.5 seconds                 │
       └────────────────┬────────────────────────┘
                        │
                        ▼
       ┌────────────────────────────────────────┐
       │ STEP 3: Verify Attestation             │
       │ - Check cryptographic signature        │
       │ - Verify nonce (prevent replay)        │
       │ - Check against PCR values             │
       │ Duration: ~0.5 seconds                 │
       └────────────────┬────────────────────────┘
                        │
                        ▼
       ┌────────────────────────────────────────┐
       │ STEP 4: Mark Node Clean                │
       │ - Update attestation token in registry │
       │ - Set is_dirty = False                 │
       │ - Ready for new tenant                 │
       └────────────────────────────────────────┘
        
Total Duration: ~3 seconds per handover
```

**In POC:** Implemented with simulated delays (1s + 1.5s + 0.5s = 3s) to demonstrate the concept without actual hardware operations.

---

## 5. Benefits & Cons

### Benefits

#### ✅ Hardware-Rooted Trust
- **What:** Nodes prove their isolation state via cryptographic attestation, not just OS trust.
- **Impact:** Eliminates hypervisor/OS compromise as a single point of failure.
- **Example:** Even if the node's Linux kernel is compromised, the TEE remains isolated.

#### ✅ Compliance & Audit Trail
- **What:** Every job placement decision is logged with security reasoning.
- **Impact:** Regulatory audits (HIPAA, SOC2, etc.) can verify secure placement.
- **Example:** Prove that financial data ran only on TDX-enabled nodes with fresh attestation.

#### ✅ Policy Granularity
- **What:** Different jobs can specify different security levels (STRICT vs. PREFERRED vs. PUBLIC).
- **Impact:** Optimizes resource usage; strict jobs get dedicated resources; public jobs fill gaps.
- **Example:** Run sensitive ML training on TDX nodes; use non-TEE for data preprocessing.

#### ✅ Zero-Remanence Guarantee
- **What:** Handover saga cryptographically proves no data leakage between tenants.
- **Impact:** Tenants can be co-located on same hardware with confidence.
- **Example:** Bank A and Bank B can share a cluster without data leakage risk.

### Cons

#### ❌ Scheduling Latency
- **What:** Attestation validation + handover saga add 3-5 seconds per job.
- **Impact:** Longer job startup time; not suitable for microsecond-scale tasks.
- **Mitigation:** Eager sanitization (pre-scrub all TEE nodes periodically) can reduce handover overhead.

#### ❌ Resource Fragmentation
- **What:** If all TEE nodes are dirty, a STRICT job must wait while handover runs.
- **Impact:** Some idle time between tenant transitions.
- **Mitigation:** Oversubscribe TEE nodes; pre-allocate clean nodes for incoming tenants.

#### ❌ Operational Complexity
- **What:** Requires a maintained "Source of Truth" (Domain Registry) for node state.
- **Impact:** Registry must stay synchronized with actual node state.
- **Mitigation:** Implement reconciliation: periodically re-attest all nodes; flag divergences.

#### ❌ Hardware Dependency
- **What:** Requires TEE hardware (Intel TDX or AMD SEV); not available on all clusters.
- **Impact:** Scheduling logic is more complex to support both TEE and non-TEE nodes.
- **Mitigation:** Graceful degradation: jobs can still run on non-TEE if no TEE available.

---

## 6. Comparison: Standard vs. Confidential-Aware Scheduler

| Metric | **Standard Scheduler** | **Confidential-Aware** |
|--------|-------|--------|
| **Primary Decision Metric** | CPU/RAM/GPU availability | Trustworthiness + Resources |
| **Node Selection Algorithm** | First-fit or best-fit (performance) | First-fit + security filtering + attestation + handover |
| **Isolation Model** | OS-based (cgroups, namespaces) | Hardware-based (TEE enclaves) |
| **Tenant Separation** | Namespace isolation | Cryptographic isolation |
| **Handover Logic** | None (immediate node reuse) | Memory scrub + re-attest + verify |
| **Attestation** | None | Cryptographic proof of TEE state |
| **Multi-Tenancy Safety** | Software-defined; admin trust required | Hardware-verified; cryptographic proof |
| **Placement Latency** | <100ms | 3-5s (with handover) |
| **Audit Trail** | System logs | Placement log + attestation log |

---

## 7. Integration Path: From Middleware to Production

### Phase 1: Scheduler Middleware (This POC) ✅
- Pre-filters nodes for standard Slurm/K8s
- Pure Python; easy to iterate
- Demonstrates core logic

### Phase 2: Slurm SPANK Plugin (Future)
```c
// Pseudo-code: How middleware logic maps to SPANK
slurm_spank_init() {
  // Initialize ConfidentialScheduler & DomainRegistry
  // Load node attestation state
}

slurm_job_filtering_happens_here() {
  // Call ConfidentialScheduler.schedule(job)
  // Filter node list returned to Slurm
  // Trigger HandoverSaga if needed
}
```

### Phase 3: Custom K8s Scheduler (Future)
```yaml
# Pseudo-code: How middleware logic maps to K8s
apiVersion: scheduling.k8s.io/v1
kind: Scheduler
metadata:
  name: confidential-aware-scheduler
spec:
  filterPlugins:
    - name: "security-filter"  # Calls ConfidentialScheduler filter logic
    - name: "attestation-validator"  # Validates node attestation
  preFilterPlugins:
    - name: "handover-executor"  # Triggers HandoverSaga if needed
```

---

## 8. Key Design Decisions

### Decision 1: Lazy vs. Eager Sanitization

**Lazy Sanitization (POC Choice):**
- Node is scrubbed only when a new confidential job needs it
- Pros: Saves power; reduces unnecessary operations
- Cons: Higher latency for first job after tenant switch; possible starvation

**Eager Sanitization (Future Alternative):**
- All TEE nodes are pre-scrubbed at fixed intervals (e.g., every 10 min)
- Pros: No scheduling latency; consistent performance
- Cons: Wasted power/operations if nodes are idle; wear on hardware

**Recommendation:** Start with Lazy (POC); move to Eager if latency becomes critical.

### Decision 2: Preemption Policy

**Conservative (POC Choice):**
- Never preempt a running PUBLIC job for a STRICT job
- Pros: Predictable; fair scheduling
- Cons: STRICT jobs might starve if PUBLIC jobs consume all TEE nodes

**Aggressive (Future Alternative):**
- Preempt PUBLIC jobs if a STRICT job arrives and all TEE nodes are full
- Pros: Prioritizes sensitive workloads; reduces latency
- Cons: Unfair to PUBLIC job owners; potential thrashing

**Recommendation:** Start with Conservative; gather feedback before enabling preemption.

### Decision 3: Attestation Freshness Threshold

**Current POC:** 5 minutes
- Rationale: Balance between security (frequent re-attest) and performance (not too frequent)

**Alternatives:**
- 1 minute: More secure; higher overhead
- 60 minutes: Cheaper; weaker security guarantee

**Recommendation:** Start at 5 min; adjust based on operational experience.

---

## 9. Suggested Extensions (Future Work)

1. **Multi-Cloud Scheduling:** Extend to schedule across multiple clusters (on-prem + cloud)
2. **Confidentiality Levels:** Add nuanced policies (e.g., "MEDIUM_CONFIDENTIAL" with 15-min attest freshness)
3. **Batch Job Optimization:** Group jobs by tenant to reduce handover frequency
4. **Predictive Preemption:** Predict which PUBLIC jobs to preempt before a STRICT job arrives
5. **Cost Optimization:** Model cost of handover vs. cost of scheduling latency; optimize for cost
6. **Security Analytics:** Generate dashboards showing placement patterns, handover frequency, etc.

---

## 10. References

- **Intel TDX:** https://www.intel.com/content/dam/develop/external/us/en/documents/tdx-white-paper-v4.pdf
- **AMD SEV:** https://developer.amd.com/wp-content/resources/SEV-SNP-strengthening-vm-isolation-with-integrity-protection-and-more.pdf
- **Slurm SPANK:** https://slurm.schedmd.com/spank.html
- **Remote Attestation:** https://en.wikipedia.org/wiki/Trusted_Execution_Environment#Remote_Attestation

---

**Document Status:** DRAFT  
**Next Review:** After mentor feedback session
