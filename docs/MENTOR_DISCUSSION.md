# Mentor Discussion Guide: Confidential-Aware Job Scheduler

**Purpose:** Key questions and talking points for mentor meeting  
**Duration:** 30-45 minutes  
**Agenda:** Architectural decisions, trade-offs, and future directions

---

## Opening: 2 minutes

**Framing Statement:**
> "We've built a POC for a 'security-literate' job scheduler that goes beyond the standard approach. Instead of just checking CPU/RAM availability, we add a security layer: we match jobs to nodes based on their TEE hardware, validate that the node's security state is fresh, and when a node transitions between tenants, we execute a cryptographic sanitization ritual (Handover Saga) to prove no data leakage. Today, I want to walk through the design and get your feedback on the architectural choices."

---

## Section 1: Core Architecture (5 min)

### Question 1.1: Is the Middleware Approach Right?

**Context:**
- We chose a "Scheduler Middleware" approach (pre-filter nodes above Slurm/K8s)
- Alternative: Native Slurm SPANK plugin or custom K8s scheduler

**Questions for Mentor:**
1. For a production deployment, would you recommend staying with the middleware approach, or should we move to a native plugin (SPANK for Slurm)?
2. What are the trade-offs you see? (Performance vs. implementation complexity?)
3. In your experience, have you seen organizations use middleware schedulers successfully, or is the native approach more common?

**Why We're Asking:**
- Middleware is easier to prototype but may have limitations at scale
- Mentor likely has production experience; can advise on scalability

**Our Position (if probed):**
- POC validates that the scheduling *logic* is sound
- Production can migrate to SPANK/K8s custom scheduler
- Middleware is valuable for heterogeneous clusters (mix of Slurm and K8s)

---

## Section 2: Sanitization Strategy (8 min)

### Question 2.1: Lazy vs. Eager Sanitization - Which Wins?

**Context:**

We're using **Lazy Sanitization** in the POC:
- Node is scrubbed only when a new confidential job needs it
- Pros: Saves power; only sanitize when necessary
- Cons: Job faces 3-5s handover delay before placement

Alternative: **Eager Sanitization:**
- All TEE nodes pre-scrubbed at regular intervals (e.g., every 10 minutes)
- Pros: No job-level latency; consistent, predictable performance
- Cons: Wasted power if nodes are idle; wear on hardware

**Questions for Mentor:**
1. In your view, which is better for a real HPC environment? Why?
2. What would you measure to decide between them? (Power cost? Job latency? Tenant satisfaction?)
3. Have you seen this trade-off in other systems (e.g., cache coherency, cache line eviction)?

**Why We're Asking:**
- This is a business/operational decision, not just technical
- Mentor likely has experience choosing between preemptive vs. on-demand approaches

**Our Position (if probed):**
- Lazy: Better for high job arrival rates (frequent handovers amortize cost)
- Eager: Better for steady-state clusters (pre-scrubbing is "free" idle time)
- Recommendation: Start with Lazy; monitor handover frequency; switch to Eager if > 20% of jobs trigger handover

---

## Section 3: Preemption & Fairness (8 min)

### Question 3.1: Should We Preempt PUBLIC Jobs for STRICT Jobs?

**Context:**

Our POC uses **Conservative Preemption Policy:**
- Never kill a PUBLIC job to make room for a STRICT job
- STRICT jobs might queue if all TEE nodes are occupied by PUBLIC jobs
- Pros: Fair; predictable for PUBLIC job owners
- Cons: STRICT jobs might starve; unfair to confidential workloads

Alternative: **Aggressive Preemption:**
- If a STRICT job arrives and all TEE nodes have PUBLIC jobs, preempt one
- Pros: Prioritizes sensitive workloads; reduces STRICT job latency
- Cons: Unfair to PUBLIC jobs; potential thrashing; need preemption checkpoints

**Questions for Mentor:**
1. How would you handle this tension in a production cluster?
2. What's your philosophy: fairness across all tenants, or prioritize based on security level?
3. Have you dealt with preemption before? What were the operational challenges?

**Why We're Asking:**
- This affects SLA (Service Level Agreements) for different job types
- Mentor has likely made this decision for other distributed systems

**Our Position (if probed):**
- Conservative is safer for initial rollout; gather feedback
- Add a "preemption budget": allow preemption only if PUBLIC job has run for > 10 min
- Monitor: track how often STRICT jobs are queued vs. preempted; adjust policy based on data

---

## Section 4: Attestation Freshness (5 min)

### Question 4.1: What Freshness Threshold Is Right?

**Context:**

We chose **5 minutes** as the attestation freshness threshold:
- After 5 min, the node must re-attest before accepting a STRICT job
- Rationale: Balance security (frequent proof) and performance (not too frequent)

**Questions for Mentor:**
1. Is 5 minutes reasonable? Too conservative? Too relaxed?
2. How would you decide this threshold in a real environment?
3. Should the threshold be tunable per job (e.g., regulatory jobs require 1 min)?

**Why We're Asking:**
- Freshness affects both security and scheduling latency
- Mentor likely knows what's standard in their organization

**Our Position (if probed):**
- 5 min is reasonable as a starting point
- Real-world factors: attestation latency (~1-2 sec), re-key overhead, regulatory requirements
- Suggest making it configurable; start at 5 min; adjust based on operational experience

---

## Section 5: Scalability & Limitations (7 min)

### Question 5.1: How Far Can This Go?

**Context:**

Our POC simulates 3-5 nodes, 12 jobs. In a real cluster:
- Slurm clusters: 100-10,000+ nodes
- K8s clusters: 1000s of nodes
- Our middleware approach processes each job sequentially (O(n) node filtering)

**Questions for Mentor:**
1. Do you think this approach scales to your cluster size?
2. At what cluster size would you switch to a native scheduler plugin?
3. What bottlenecks would you predict (attestation latency? registry queries? handover queueing)?

**Why We're Asking:**
- Scalability is critical for production
- Mentor likely knows the target cluster size

**Our Position (if probed):**
- Current design scales to ~1000 nodes comfortably
- Beyond 1000 nodes: consider batching (schedule jobs in groups) or caching attestation results
- For 10,000+ nodes: native SPANK plugin needed (lower latency, tighter integration)

---

## Section 6: Multi-Cloud & Heterogeneity (5 min)

### Question 6.1: What If Nodes Have Different TEE Types?

**Context:**

Our design supports both Intel TDX and AMD SEV-SNP nodes:
- Some nodes have TDX, some have SEV, some have neither
- Jobs can specify "any TEE" or "specific TEE" (TDX-only, SEV-only)
- POC only implements "any TEE" matching

**Questions for Mentor:**
1. In a heterogeneous cluster, how do you manage job-to-TEE affinity?
2. Should we expose TEE type to users in the job spec, or hide it?
3. What if a job is tied to a specific TEE type (e.g., SGX attestation in legacy code)?

**Why We're Asking:**
- Heterogeneity is common (multi-vendor, multi-generation hardware)
- Mentor likely has experience managing hardware diversity

**Our Position (if probed):**
- Expose TEE type as optional constraint; default to "any TEE"
- Add a migration system: when retiring a TEE type (e.g., old SGX), pre-schedule jobs to new type
- For now, POC treats all TEEs equally; this can be refined based on usage patterns

---

## Section 7: Regulatory & Compliance (5 min)

### Question 7.1: How Do We Audit This?

**Context:**

Our scheduler logs every placement decision with reasoning. For a regulatory audit:
- "Job X ran on Node Y because it required STRICT_CONFIDENTIAL and Node Y had fresh TDX attestation"
- But: auditors might want deeper proof (signed attestation report, not just a flag)

**Questions for Mentor:**
1. What compliance requirements exist for your domain? (HIPAA, PCI-DSS, SOC2, etc.)
2. Would a placement log be sufficient, or do auditors want cryptographic evidence?
3. How would you export this data for compliance audits?

**Why We're Asking:**
- Compliance drives architectural decisions in regulated industries
- Mentor likely knows the compliance landscape

**Our Position (if probed):**
- Start with detailed placement logs
- For strong compliance: embed attestation tokens in job records
- Future: integrate with a blockchain or ledger (Azure Confidential Ledger) for immutable audit trail

---

## Section 8: Future Directions (5 min)

### Question 8.1: What Should We Build Next?

**Context:**

Once this POC is validated, potential extensions:
1. **Security Analytics:** Dashboard showing placement patterns, handover frequency, anomalies
2. **Job Security Labels:** Jobs specify security level; scheduler auto-tuning thresholds
3. **Cost Optimization:** Model handover cost vs. latency; optimize for $ or performance
4. **Multi-Cloud:** Schedule across on-prem cluster + cloud TEE nodes (e.g., Azure CVM)
5. **Confidentiality Contracts:** Smart contracts defining who can co-locate on same node

**Questions for Mentor:**
1. Which of these excites you most?
2. Are there other features you'd prioritize?
3. What would make this "production-ready" in your eyes?

**Why We're Asking:**
- Mentor's input guides the research direction
- Ensures we're building what's actually needed

---

## Closing: 2 min

**Summary Statement:**
> "We've focused on the core scheduling logic and the security-aware filtering. We've tried to make decisions that balance security with performance. What we want from you is: (1) Does the overall approach make sense? (2) Which trade-off decisions would you change? (3) What would make this production-ready?"

**Thank you for your time and feedback!**

---

## Appendix: Quick Reference

### Key Metrics from POC

| Metric | Value |
|--------|-------|
| Nodes in test cluster | 5 |
| Jobs in test workload | 12 |
| Handover duration | 3 seconds |
| Handover success rate | 100% (in POC) |
| Placement success rate | 83% (8/12 jobs placed; 4 queued due to insufficient TEE nodes) |
| Average scheduling latency | ~10-50ms (filtering + best-fit) |

### POC Components

- `core/`: Domain models (Node, Job, AttestationToken)
- `saga/`: Handover saga with scrub + re-attest + verify
- `registry/`: Domain Registry for node inventory
- `scheduler/`: Core scheduling algorithm
- `simulator/`: Test scenario generator and placement logger

### Running the POC

```bash
python main.py
```

This will:
1. Create a test cluster (5 nodes with mixed TEE, attestation states)
2. Generate a diverse workload (12 jobs with mixed security policies)
3. Run the scheduler on each job
4. Execute handover sagas where needed
5. Print a detailed placement log and summary report

---

**Generated:** April 2026  
**For Mentor Discussion:** [Schedule 30-45 min meeting]
