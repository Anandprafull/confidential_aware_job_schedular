"""
Phase 2 Validation: Advanced Scheduling Scenarios

Runs all 6 production-realistic scenarios and validates scheduler behavior.
"""

import sys
sys.path.insert(0, 'd:\\Code\\HPE\\cpp3\\pocs\\job schedular')

from datetime import datetime
from scheduler.confidential_scheduler import ConfidentialScheduler
from registry.domain_registry import DomainRegistry
from simulator.advanced_scenarios import create_all_scenarios
from simulator.scenario_reporter import ScenarioReporter


def main():
    """Run all Phase 2 scenarios"""
    print("="*80)
    print("PHASE 2: ADVANCED SCHEDULING SCENARIOS")
    print("="*80)
    print("\nTesting 6 production-realistic edge cases...\n")
    
    try:
        # Create all scenarios (each with fresh registry and scheduler)
        scenarios = []
        for i in range(6):
            registry = DomainRegistry()
            scheduler = ConfidentialScheduler(registry)
            
            # Import here to avoid circular dependency
            from simulator.advanced_scenarios import (
                AllNodesDirtyScenario,
                StarvationPreventionScenario,
                NodeFailureDuringHandoverScenario,
                AttestationOutageScenario,
                PriorityPreemptionScenario,
                MixedWorkloadFairnessScenario
            )
            
            scenario_classes = [
                AllNodesDirtyScenario,
                StarvationPreventionScenario,
                NodeFailureDuringHandoverScenario,
                AttestationOutageScenario,
                PriorityPreemptionScenario,
                MixedWorkloadFairnessScenario
            ]
            
            scenarios.append(scenario_classes[i](scheduler, registry))
        
        # Execute each scenario
        results = []
        for i, scenario in enumerate(scenarios, 1):
            print(f"[{i}/6] Running: {scenario.metrics.scenario_name}...", end="", flush=True)
            
            # Run the scenario
            metrics = scenario.run()
            
            # Verify policy was enforced
            policy_ok = scenario.verify_policy()
            
            # Mark result
            results.append(metrics)
            
            status_symbol = "✓" if metrics.status.value == "PASS" else \
                           "✗" if metrics.status.value == "FAIL" else "⚠"
            
            print(f" {status_symbol} ({metrics.placement_success_rate:.1f}% placed)")
        
        # Print summary
        print("\n")
        ScenarioReporter.print_scenario_results(results)
        
        # Determine exit code
        exit_code = ScenarioReporter.print_pass_fail_summary(results)
        
        print("\n" + "="*80)
        if exit_code == 0:
            print("✅ PHASE 2 VALIDATION PASSED!")
            print("="*80)
            print("\nPhase 2 Deliverables:")
            print("  ✓ Scenario 1: All Nodes Dirty - Queue management tested")
            print("  ✓ Scenario 2: Starvation Prevention - Fairness verified")
            print("  ✓ Scenario 3: Node Failure - Resilience checked")
            print("  ✓ Scenario 4: Attestation Outage - Fallback behavior validated")
            print("  ✓ Scenario 5: Priority Preemption - Policy tradeoffs documented")
            print("  ✓ Scenario 6: Mixed Workload - Large-scale fairness verified")
            print("\nReady for Phase 3: Performance Benchmarking")
            return 0
        else:
            print("❌ PHASE 2 VALIDATION FAILED!")
            print("="*80)
            return 1
        
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
