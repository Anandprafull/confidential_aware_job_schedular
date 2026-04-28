"""
Scenario Reporter: Formats and displays scenario results

Generates human-readable reports of scenario execution with metrics,
statistics, and pass/fail status for each scenario.
"""

from typing import List, Dict
from simulator.advanced_scenarios import ScenarioMetrics, ScenarioStatus


class ScenarioReporter:
    """
    Formats and displays scenario results in a human-readable table.
    """
    
    @staticmethod
    def print_scenario_results(metrics_list: List[ScenarioMetrics]) -> None:
        """
        Print all scenario results in a formatted table.
        
        Args:
            metrics_list: List of ScenarioMetrics from executed scenarios
        """
        print("\n" + "="*120)
        print("ADVANCED SCHEDULING SCENARIOS - RESULTS SUMMARY")
        print("="*120)
        
        # Header
        header = (
            f"{'Scenario':<30} | "
            f"{'Status':<8} | "
            f"{'Placed':<8} | "
            f"{'Queued':<8} | "
            f"{'Success%':<10} | "
            f"{'Handovers':<10} | "
            f"{'Avg HO Time':<12}"
        )
        print(header)
        print("-" * 120)
        
        # Results rows
        for metrics in metrics_list:
            status_symbol = "✓ PASS" if metrics.status == ScenarioStatus.PASS else \
                           "✗ FAIL" if metrics.status == ScenarioStatus.FAIL else \
                           "⚠ PARTIAL"
            
            avg_handover = (metrics.total_handover_time / max(1, metrics.handovers_triggered)) \
                          if metrics.handovers_triggered > 0 else 0.0
            
            row = (
                f"{metrics.scenario_name:<30} | "
                f"{status_symbol:<8} | "
                f"{metrics.jobs_placed:<8} | "
                f"{metrics.jobs_queued:<8} | "
                f"{metrics.placement_success_rate:>8.1f}% | "
                f"{metrics.handovers_triggered:<10} | "
                f"{avg_handover:>10.2f}s"
            )
            print(row)
        
        print("="*120)
        
        # Summary statistics
        total_scenarios = len(metrics_list)
        passed = len([m for m in metrics_list if m.status == ScenarioStatus.PASS])
        failed = len([m for m in metrics_list if m.status == ScenarioStatus.FAIL])
        partial = len([m for m in metrics_list if m.status == ScenarioStatus.PARTIAL])
        
        total_jobs = sum(m.total_jobs for m in metrics_list)
        total_placed = sum(m.jobs_placed for m in metrics_list)
        total_queued = sum(m.jobs_queued for m in metrics_list)
        total_handovers = sum(m.handovers_triggered for m in metrics_list)
        
        print(f"\nSCENARIO SUMMARY:")
        print(f"  Total scenarios: {total_scenarios}")
        print(f"  ✓ Passed:  {passed}")
        print(f"  ✗ Failed:  {failed}")
        print(f"  ⚠ Partial: {partial}")
        print(f"\nOVERALL STATISTICS:")
        print(f"  Total jobs submitted: {total_jobs}")
        print(f"  Total jobs placed:    {total_placed} ({100*total_placed/max(1,total_jobs):.1f}%)")
        print(f"  Total jobs queued:    {total_queued}")
        print(f"  Total handovers:      {total_handovers}")
        
        # Detailed notes
        print(f"\nDETAILED NOTES:")
        for metrics in metrics_list:
            if metrics.notes:
                print(f"  {metrics.scenario_name}:")
                print(f"    → {metrics.notes}")
        
        print("\n" + "="*120)
    
    @staticmethod
    def print_detailed_scenario_report(metrics: ScenarioMetrics) -> None:
        """
        Print detailed report for a single scenario.
        
        Args:
            metrics: ScenarioMetrics from a single scenario
        """
        print(f"\n{'='*80}")
        print(f"SCENARIO: {metrics.scenario_name}")
        print(f"{'='*80}")
        print(f"\nStatus: {metrics.status.value}")
        print(f"\nJob Statistics:")
        print(f"  Total submitted: {metrics.total_jobs}")
        print(f"  Placed:          {metrics.jobs_placed}")
        print(f"  Queued:          {metrics.jobs_queued}")
        print(f"  Rejected:        {metrics.jobs_rejected}")
        print(f"  Success rate:    {metrics.placement_success_rate:.1f}%")
        
        print(f"\nHandover Statistics:")
        print(f"  Handovers triggered: {metrics.handovers_triggered}")
        print(f"  Total handover time: {metrics.total_handover_time:.2f}s")
        if metrics.handovers_triggered > 0:
            avg_ho = metrics.total_handover_time / metrics.handovers_triggered
            print(f"  Avg per handover:    {avg_ho:.2f}s")
        
        print(f"\nQueueing Statistics:")
        print(f"  Avg queue time: {metrics.avg_queue_time:.3f}s")
        print(f"  Min queue time: {metrics.min_queue_time:.3f}s")
        print(f"  Max queue time: {metrics.max_queue_time:.3f}s")
        
        print(f"\nNotes:")
        print(f"  {metrics.notes}")
        print(f"{'='*80}\n")
    
    @staticmethod
    def export_csv(metrics_list: List[ScenarioMetrics], filepath: str) -> None:
        """
        Export results to CSV file for analysis.
        
        Args:
            metrics_list: List of ScenarioMetrics
            filepath: Path to output CSV file
        """
        import csv
        
        with open(filepath, 'w', newline='') as f:
            writer = csv.writer(f)
            
            # Header
            writer.writerow([
                "Scenario",
                "Status",
                "Total Jobs",
                "Placed",
                "Queued",
                "Rejected",
                "Success Rate %",
                "Handovers",
                "Total Handover Time (s)",
                "Avg Queue Time (s)",
                "Min Queue Time (s)",
                "Max Queue Time (s)",
                "Notes"
            ])
            
            # Data rows
            for metrics in metrics_list:
                writer.writerow([
                    metrics.scenario_name,
                    metrics.status.value,
                    metrics.total_jobs,
                    metrics.jobs_placed,
                    metrics.jobs_queued,
                    metrics.jobs_rejected,
                    f"{metrics.placement_success_rate:.1f}",
                    metrics.handovers_triggered,
                    f"{metrics.total_handover_time:.2f}",
                    f"{metrics.avg_queue_time:.3f}",
                    f"{metrics.min_queue_time:.3f}",
                    f"{metrics.max_queue_time:.3f}",
                    metrics.notes
                ])
        
        print(f"\n✓ Results exported to {filepath}")
    
    @staticmethod
    def print_pass_fail_summary(metrics_list: List[ScenarioMetrics]) -> int:
        """
        Print a simple pass/fail summary.
        Returns exit code: 0 if all pass, 1 if any fail.
        
        Args:
            metrics_list: List of ScenarioMetrics
            
        Returns:
            0 if all scenarios passed, 1 otherwise
        """
        all_pass = all(m.status == ScenarioStatus.PASS for m in metrics_list)
        
        if all_pass:
            print("\n✅ ALL SCENARIOS PASSED!")
            return 0
        else:
            failed = [m for m in metrics_list if m.status == ScenarioStatus.FAIL]
            print(f"\n❌ {len(failed)} SCENARIO(S) FAILED:")
            for m in failed:
                print(f"  - {m.scenario_name}: {m.notes}")
            return 1
