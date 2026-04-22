Read [](file:///d%3A/Code/HPE/cpp3/pocs/job%20schedular/main.py)

Read [](file:///d%3A/Code/HPE/cpp3/pocs/job%20schedular/scheduler/confidential_scheduler.py#50-50), lines 50 to 150

Read [](file:///d%3A/Code/HPE/cpp3/pocs/job%20schedular/core/attestation.py)

Read [](file:///d%3A/Code/HPE/cpp3/pocs/job%20schedular/scheduler/confidential_scheduler.py#140-140), lines 140 to 180

Read [](file:///d%3A/Code/HPE/cpp3/pocs/job%20schedular/core/job.py#60-60), lines 60 to 120

Read [](file:///d%3A/Code/HPE/cpp3/pocs/job%20schedular/core/node.py#60-60), lines 60 to 100

Read [](file:///d%3A/Code/HPE/cpp3/pocs/job%20schedular/saga/handover_saga.py#60-60), lines 60 to 150

Now I'll provide a detailed technical explanation of how the POC executes, the underlying technologies, and the rule-based decision logic.

---

# Deep Technical Dive: Execution Flow, Rules, & Underlying Tech

## **1. EXECUTION FLOW (Step-by-Step)**

### **Phase 0: Initialization**

```python
# main.py line 18-22
simulator = WorkloadSimulator(random_seed=42)
simulator.create_test_cluster(num_nodes=5)
simulator.print_initial_state()
```

**What happens:**
1. **Python instantiates `WorkloadSimulator` class**
   - Sets `random.seed(42)` for reproducible randomness
   - Creates empty `DomainRegistry()` (empty node dict)
   - Creates empty `ConfidentialScheduler(registry)` (link to registry)
   - Creates empty `PlacementDecisionLogger()` (empty event list)

2. **`create_test_cluster()` is called**
   - Loops 5 times, creating 5 `Node` objects
   - Each Node gets:
     - Unique `node_id` (e.g., "node-tdx-001")
     - `tee_type` from enum (INTEL_TDX, AMD_SEV, or NONE)
     - `cpu_cores` (8, 4, 16, etc.)
     - Optional `attestation_token` (AttestationToken object with timestamps)
     - `is_dirty` flag (boolean)
     - `state` from NodeState enum (HEALTHY, DIRTY, IN_HANDOVER, UNAVAILABLE)
   
   - Registers each node in `registry._nodes` dictionary:
     ```python
     self._nodes[node.node_id] = node  # Dict lookup by ID
     ```

3. **`print_initial_state()` reads registry and prints table**
   - Calls `registry.get_all_nodes()` → returns list from `self._nodes.values()`
   - For each node, calls:
     - `node.is_attestation_fresh()` → checks attestation age < 5 min
     - `node.is_dirty` → boolean flag
     - `node.state.value` → string representation of state

---

### **Phase 1: Job Workload Generation**

```python
# main.py line 28
jobs = simulator.create_job_workload(num_jobs=12)
```

**What happens:**

```python
# workload_simulator.py - creates 3 groups of jobs:

# Group 1: STRICT_CONFIDENTIAL (4 jobs)
for i in range(4):
    Job(
        job_id=f"job-strict-{i+1:03d}",      # "job-strict-001"
        required_cores=random.choice([4, 5, 6]),  # e.g., 4
        security_policy=SecurityPolicy.STRICT_CONFIDENTIAL,
        tenant_id=random.choice(['alpha', 'beta', 'gamma']),  # e.g., 'alpha'
    )

# Group 2: PREFERRED_CONFIDENTIAL (4 jobs)
for i in range(4):
    Job(
        job_id=f"job-prefer-{i+1:03d}",
        required_cores=random.choice([2, 3, 4]),
        security_policy=SecurityPolicy.PREFERRED_CONFIDENTIAL,
        tenant_id=...
    )

# Group 3: PUBLIC (4 jobs)
for i in range(4):
    Job(
        job_id=f"job-public-{i+1:03d}",
        required_cores=random.choice([8, 10, 12]),
        security_policy=SecurityPolicy.PUBLIC,
        tenant_id=...
    )
```

**Result:** List of 12 `Job` objects with mixed policies and core requirements.

---

### **Phase 2: Main Scheduling Loop**

```python
# main.py line 32-33
simulator.run_simulation(jobs=jobs, execute_handovers=True)
```

**What happens (in workload_simulator.py):**

```python
for job in jobs:  # Loop through 12 jobs sequentially
    
    # STEP A: Call scheduler for this job
    decision = self.scheduler.schedule(job)
    
    # STEP B: If handover needed AND execute_handovers=True, run it
    handover_result = None
    if decision.requires_handover and execute_handovers:
        handover_result = execute_handover_saga(decision.assigned_node, job)
    
    # STEP C: If successfully placed, mark node as used
    if decision.decision.name == "PLACED":
        if decision.assigned_node:
            job.assign_to_node(decision.assigned_node)
    
    # STEP D: Log the decision
    self.logger.log_decision(decision, handover_result)
```

---

## **2. CORE SCHEDULING LOGIC (Rule-Based Decision Engine)**

### **The `ConfidentialScheduler.schedule()` Algorithm**

This is the **heart of the system**. Here's the exact decision tree:

```python
def schedule(self, job: Job) -> SchedulingDecision:
    
    # ==================== RULE 1: FILTER BY SECURITY POLICY ====================
    candidates = self._filter_by_security_policy(job)
    
    if not candidates:
        # No nodes match security requirements
        return SchedulingDecision(REJECTED, reason="No suitable nodes")
    
    # ==================== RULE 2: SEPARATE CLEAN vs. DIRTY ====================
    clean_nodes = [n for n in candidates if not n.is_dirty]
    dirty_nodes = [n for n in candidates if n.is_dirty]
    
    # ==================== RULE 3: PREFER CLEAN NODES ====================
    if clean_nodes:
        best_node = self._select_best_fit(clean_nodes, job)
        return SchedulingDecision(
            PLACED, 
            assigned_node=best_node,
            requires_handover=False  # ← No handover needed!
        )
    
    # ==================== RULE 4: FALLBACK TO DIRTY NODES ====================
    if dirty_nodes:
        best_node = self._select_best_fit(dirty_nodes, job)
        return SchedulingDecision(
            PLACED,
            assigned_node=best_node,
            requires_handover=True  # ← Handover WILL be needed!
        )
    
    # ==================== RULE 5: FAILSAFE (shouldn't reach) ====================
    return SchedulingDecision(QUEUED, reason="All nodes in handover")
```

---

### **RULE 1: Security Policy Filtering**

This is where the **security intelligence** lives. Different filters apply based on job type:

#### **STRICT_CONFIDENTIAL Filter:**
```python
if job.security_policy == SecurityPolicy.STRICT_CONFIDENTIAL:
    candidates = [
        n for n in all_nodes
        if (n.has_tee()                          # ← Must have TEE
            and n.is_attestation_fresh()         # ← Must have FRESH attestation
            and n.has_sufficient_cores(...)      # ← Must have cores
            and n.state in [HEALTHY, DIRTY])     # ← Not failed or in-handover
    ]
```

**Conditions checked (all must be TRUE):**

1. **`n.has_tee()`** → `n.tee_type != TEEType.NONE`
   - Filters OUT: node-public-001 (no TEE)
   - Keeps: node-tdx-001, node-tdx-002, node-sev-001, node-tdx-003

2. **`n.is_attestation_fresh()`** (default: < 5 min old)
   ```python
   def is_attestation_fresh(self, freshness_threshold_minutes=5):
       if self.attestation_token is None:
           return False
       if not self.attestation_token.is_valid():
           return False
       age = datetime.now() - self.attestation_token.issued_at
       return age < timedelta(minutes=5)  # ← CORE RULE
   ```
   - **Filters OUT:** node-tdx-002 (1 hour old attestation; violates < 5 min rule)
   - **Keeps:** node-tdx-001 (2 min old), node-sev-001 (1 min old), node-tdx-003 (30 sec old)

3. **`n.has_sufficient_cores(job.required_cores)`**
   ```python
   def has_sufficient_cores(self, required_cores):
       return self.cpu_cores >= required_cores
   ```
   - Example: job-strict-001 needs 4 cores
   - All 8-core and 4-core nodes pass; only nodes with < 4 cores filtered OUT

4. **`n.state in [NodeState.HEALTHY, NodeState.DIRTY]`**
   - **Filters OUT:** Nodes in UNAVAILABLE or IN_HANDOVER states
   - **Allows:** HEALTHY (normal) and DIRTY (can use but needs handover)

#### **PREFERRED_CONFIDENTIAL Filter:**
```python
elif job.security_policy == SecurityPolicy.PREFERRED_CONFIDENTIAL:
    candidates = [
        n for n in all_nodes
        if (n.has_tee()                          # ← Preferred but not required
            and n.has_sufficient_cores(...)
            and n.state in [HEALTHY, DIRTY])
    ]
    # NOTE: NO attestation_fresh() check!
```

**Key difference:** No attestation freshness check. Accepts even STALE attestations.

#### **PUBLIC Filter:**
```python
else:  # PUBLIC
    candidates = [
        n for n in all_nodes
        if (n.has_sufficient_cores(...)          # ← Only core requirement
            and n.state in [HEALTHY, DIRTY])
    ]
    # NOTE: No TEE requirement; no attestation check
```

---

### **RULE 2 & 3: Clean vs. Dirty Node Preference**

After filtering by security policy, the scheduler splits into clean and dirty:

```python
clean_nodes = [n for n in candidates if not n.is_dirty]
dirty_nodes = [n for n in candidates if n.is_dirty]

if clean_nodes:
    # USE CLEAN NODE → No handover delay
    best_node = self._select_best_fit(clean_nodes, job)
    return SchedulingDecision(PLACED, assigned_node=best_node, requires_handover=False)
else:
    # FALLBACK TO DIRTY → Requires 3-second handover
    best_node = self._select_best_fit(dirty_nodes, job)
    return SchedulingDecision(PLACED, assigned_node=best_node, requires_handover=True)
```

**Logic:** Avoid handover overhead if possible. Only use dirty nodes when necessary.

---

### **RULE 4: Best-Fit Node Selection**

When multiple candidate nodes exist, which one is chosen?

```python
def _select_best_fit(self, candidates: List[Node], job: Job) -> Node:
    """
    Priority (sorted ascending):
    1. is_dirty score (0=clean, 1=dirty) → prefer clean
    2. excess_cores (lower=better packing) → prefer minimal waste
    3. node_id (alphabetical) → deterministic tie-breaker
    """
    def sort_key(node):
        is_dirty_score = 1 if node.is_dirty else 0
        excess_cores = node.cpu_cores - job.required_cores
        return (is_dirty_score, excess_cores, node.node_id)
    
    return min(candidates, key=sort_key)  # ← Returns node with lowest sort_key
```

**Example:**
- Job needs 4 cores
- Candidates: [node-tdx-001 (8 cores, clean), node-sev-001 (8 cores, clean), node-public-001 (16 cores, clean)]

| Node | is_dirty | excess_cores | sort_key | Winner? |
|------|----------|--------------|----------|---------|
| node-tdx-001 | 0 | 4 | (0, 4, "node-tdx-001") | ✓ |
| node-sev-001 | 0 | 4 | (0, 4, "node-sev-001") | Tie broken by ID |
| node-public-001 | 0 | 12 | (0, 12, "node-public-001") | No |

**Result:** node-tdx-001 (alphabetically first among equally-good options)

---

## **3. UNDERLYING TECHNOLOGIES**

### **A. Python Data Structures**

#### **Enums** (Type-safe categorization)
```python
class TEEType(Enum):
    INTEL_TDX = "Intel_TDX"
    AMD_SEV = "AMD_SEV"
    NONE = "None"

class NodeState(Enum):
    HEALTHY = "HEALTHY"
    DIRTY = "DIRTY"
    IN_HANDOVER = "IN_HANDOVER"
    UNAVAILABLE = "UNAVAILABLE"

class SecurityPolicy(Enum):
    STRICT_CONFIDENTIAL = "STRICT_CONFIDENTIAL"
    PREFERRED_CONFIDENTIAL = "PREFERRED_CONFIDENTIAL"
    PUBLIC = "PUBLIC"
```

**Why?** Prevent invalid values; enable pattern matching; readable code.

#### **Dataclasses** (Structured data with automatic methods)
```python
@dataclass
class AttestationToken:
    token_id: str
    node_id: str
    tee_type: TEEType
    issued_at: datetime
    expires_at: datetime
    valid: bool = True
    # ↓ Automatically generates __init__, __repr__, __eq__, etc.
```

**Why?** Cleaner than manual `__init__`; built-in comparison; type hints.

#### **Dictionary Registry** (Fast O(1) lookups)
```python
# In DomainRegistry:
self._nodes: Dict[str, Node] = {}

# Lookup any node instantly:
node = self._nodes.get("node-tdx-001")  # O(1) time complexity
```

**Why?** Instant node lookups; scales to 10,000s of nodes.

#### **List Comprehensions** (Functional filtering)
```python
clean_nodes = [n for n in candidates if not n.is_dirty]
# vs. imperative loop:
# clean_nodes = []
# for n in candidates:
#     if not n.is_dirty:
#         clean_nodes.append(n)
```

**Why?** More concise; declarative intent; Pythonic.

---

### **B. Time-Based Validation**

#### **Attestation Freshness Check:**
```python
from datetime import datetime, timedelta

def is_attestation_fresh(self, freshness_threshold_minutes=5):
    if self.attestation_token is None:
        return False
    
    # Compare: NOW vs. EXPIRY TIME
    if not self.attestation_token.is_valid():
        return False
    
    # Compare: AGE vs. THRESHOLD
    age = datetime.now() - self.attestation_token.issued_at
    #      ↑ Current time     ↑ When token was created
    
    return age < timedelta(minutes=5)
    #      ↑ Age must be less than 5 minutes
```

**Underlying mechanism:**
- `datetime.now()`: Returns current system time (UTC)
- Subtraction of datetimes: Returns `timedelta` object
- `timedelta(minutes=5)`: Represents 5 minutes as a duration
- Comparison: `timedelta < timedelta` (e.g., 2 min < 5 min → True)

**Real-world analogy:** 
- issued_at = 2:00 PM
- Now = 2:02 PM (2 minutes passed)
- Freshness threshold = 5 minutes
- 2 min < 5 min → FRESH ✓

---

### **C. State Machine Transitions**

Nodes transition through states:

```python
# Node lifecycle:
HEALTHY (initial)
  ↓
# When a job completes:
mark_dirty(tenant_id="alpha")  # Node now has residual data from Tenant Alpha
  ↓
DIRTY (requires sanitization)
  ↓
# When next job needs the node:
enter_handover()  # Node is being sanitized
  ↓
IN_HANDOVER (3 seconds of scrub/attest/verify)
  ↓
mark_clean()  # Handover complete; residual data gone
  ↓
HEALTHY (ready for next tenant)
```

```python
# Code:
node.state = NodeState.HEALTHY         # Initial
node.mark_dirty("tenant-alpha")        # Sets: state=DIRTY, is_dirty=True
node.enter_handover()                  # Sets: state=IN_HANDOVER
node.exit_handover(success=True)       # Calls mark_clean()
node.mark_clean()                      # Sets: state=HEALTHY, is_dirty=False
```

---

## **4. HANDOVER SAGA EXECUTION (The Security Protocol)**

### **Step-by-Step Execution with Timing:**

```
Timer: 0.00s - START
│
├─ [SCRUB] node.enter_handover() → state = IN_HANDOVER
│  └─ time.sleep(1.0) → Mock hardware scrub operation
│     Timer: 1.00s
│
├─ [ATTEST] Create fresh AttestationToken
│  ├─ new_token = AttestationToken(
│  │      token_id="attest-tdx-003-1713866400.0",
│  │      node_id="node-tdx-003",
│  │      tee_type=INTEL_TDX,
│  │      issued_at=datetime.now(),
│  │      expires_at=datetime.now() + timedelta(hours=1),
│  │      valid=True
│  │  )
│  └─ time.sleep(1.5) → Mock TEE re-attestation
│     Timer: 2.50s
│
├─ [VERIFY] Check new_token.is_valid()
│  └─ time.sleep(0.5) → Mock signature verification
│     Timer: 3.00s
│
├─ [UPDATE] node.update_attestation(new_token)
│  └─ Sets: node.attestation_token = new_token
│
└─ [FINALIZE] node.mark_clean()
   └─ Sets: is_dirty = False, state = HEALTHY
```

**Total duration:** 3.00 seconds

---

### **Timing Breakdown (Why 3 seconds?):**

| Step | Duration | Real-world operation |
|------|----------|----------------------|
| **SCRUB** | 1.0s | Cryptographic memory erase; flush CPU caches; verify |
| **ATTEST** | 1.5s | Send request to TEE; receive hardware-signed quote; include nonce |
| **VERIFY** | 0.5s | Check cryptographic signature; verify PCR values; anti-replay check |
| **TOTAL** | 3.0s | Overhead for secure tenant transition |

---

## **5. DECISION TREE WITH REAL EXAMPLE**

Let's trace `job-strict-002` through the full pipeline:

```
INPUT: job-strict-002
  - required_cores: 5
  - security_policy: STRICT_CONFIDENTIAL
  - tenant_id: "tenant-beta"

STEP 1: _filter_by_security_policy(job-strict-002)
  FOR EACH node in registry:
  
    node-tdx-001:
      ✓ has_tee() = True (INTEL_TDX)
      ✓ is_attestation_fresh() = True (2 min old < 5 min threshold)
      ✓ has_sufficient_cores(5) = True (8 >= 5)
      ✓ state in [HEALTHY, DIRTY] = True (HEALTHY)
      → PASS ✓
    
    node-tdx-002:
      ✓ has_tee() = True (INTEL_TDX)
      ✗ is_attestation_fresh() = False (1 hour old > 5 min threshold)
      → FAIL ✗ (filtered out here)
    
    node-sev-001:
      ✓ has_tee() = True (AMD_SEV)
      ✓ is_attestation_fresh() = True (1 min old < 5 min threshold)
      ✓ has_sufficient_cores(5) = True (8 >= 5)
      ✓ state in [HEALTHY, DIRTY] = True (HEALTHY)
      → PASS ✓
    
    node-public-001:
      ✗ has_tee() = False (NONE)
      → FAIL ✗ (filtered out here)
    
    node-tdx-003:
      ✓ has_tee() = True (INTEL_TDX)
      ✓ is_attestation_fresh() = True (30 sec old < 5 min threshold)
      ✓ has_sufficient_cores(5) = True (8 >= 5)
      ✓ state in [HEALTHY, DIRTY] = True (DIRTY) ← Included even though dirty!
      → PASS ✓

  CANDIDATES: [node-tdx-001, node-sev-001, node-tdx-003]

STEP 2: Separate clean vs. dirty
  clean_nodes = [node-tdx-001, node-sev-001]
  dirty_nodes = [node-tdx-003]

STEP 3: Prefer clean nodes
  Has clean nodes? YES
  → Use clean_nodes list

STEP 4: Select best-fit from [node-tdx-001, node-sev-001]
  node-tdx-001:
    is_dirty_score = 0 (clean)
    excess_cores = 8 - 5 = 3
    sort_key = (0, 3, "node-tdx-001")
  
  node-sev-001:
    is_dirty_score = 0 (clean)
    excess_cores = 8 - 5 = 3
    sort_key = (0, 3, "node-sev-001")
  
  min(sort_keys) = (0, 3, "node-tdx-001")
  → Best node: node-tdx-001

OUTPUT: SchedulingDecision(
  decision=PLACED,
  job_id="job-strict-002",
  assigned_node=node-tdx-001,
  reason="Placed on clean node node-tdx-001",
  requires_handover=False
)

ACTION: Log decision; place job on node-tdx-001; NO handover needed
```

---

## **6. DATA FLOW DIAGRAM**

```
┌─────────────────────────────────────────────────────────────────────────────┐
│ Input: Job with security_policy                                             │
└────────────────────────┬────────────────────────────────────────────────────┘
                         │
                         ▼
        ┌────────────────────────────────┐
        │ RULE 1: Security Filter         │
        │ Check: TEE? Fresh Attest? Cores?│
        │ Output: Candidate nodes list    │
        └────────────────┬────────────────┘
                         │
                         ▼
        ┌────────────────────────────────┐
        │ RULE 2: Split Clean/Dirty       │
        │ Filter on is_dirty flag         │
        └────────────┬───────────┬────────┘
                     │           │
        ┌────────────▼┐   ┌──────▼─────────────┐
        │ Clean nodes │   │ Dirty nodes        │
        │ (no delay)  │   │ (requires handover)│
        └────────────┬┘   └──────┬─────────────┘
                     │           │
                     ▼           ▼
        ┌────────────────────────────────┐
        │ RULE 3: Prefer Clean?          │
        │ if clean_nodes:                │
        │   use clean_nodes              │
        │ else:                          │
        │   use dirty_nodes (handover)   │
        └────────────┬───────────────────┘
                     │
                     ▼
        ┌────────────────────────────────┐
        │ RULE 4: Best-Fit Selection     │
        │ Sort by: dirty, cores, ID      │
        │ Output: Single best node       │
        └────────────┬───────────────────┘
                     │
                     ▼
        ┌────────────────────────────────┐
        │ Decision: PLACED               │
        │ Returns: SchedulingDecision    │
        │ with assigned_node and         │
        │ requires_handover flag         │
        └────────────┬───────────────────┘
                     │
                     ▼
        ┌────────────────────────────────┐
        │ If requires_handover:          │
        │   Execute 3-step Saga:         │
        │   1. Scrub (1.0s)              │
        │   2. Re-attest (1.5s)          │
        │   3. Verify (0.5s)             │
        └────────────┬───────────────────┘
                     │
                     ▼
        ┌────────────────────────────────┐
        │ Output: Job placed on node     │
        │ (with or without handover)     │
        └────────────────────────────────┘
```

---

## **7. SUMMARY TABLE: Rules & Logic**

| Component | Technology | Rule | Logic |
|-----------|-----------|------|-------|
| **Filtering** | List comprehension + Enum matching | Security Policy Match | 3 different filters (STRICT/PREFERRED/PUBLIC) |
| **Attestation** | datetime + timedelta comparison | Freshness < 5 min | `age < timedelta(minutes=5)` |
| **Node State** | Python State Machine (Enum) | State transitions | HEALTHY ↔ DIRTY ↔ IN_HANDOVER ↔ UNAVAILABLE |
| **Best-Fit** | Sorting + `min()` function | Multi-criteria optimization | (is_dirty, excess_cores, node_id) |
| **Handover** | `time.sleep()` mock + Sequential steps | Security Protocol | Scrub → Attest → Verify (3 sec total) |
| **Registry** | Dict data structure | O(1) node lookups | `nodes_dict[node_id]` |
| **Logging** | Dataclass + List | Audit trail | Append all decisions to `events` list |

---

This is what makes the POC production-quality: **every decision is rule-based, traceable, and grounded in concrete security and performance logic.** 🚀