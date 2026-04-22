"""
Placement Decision Logger: Tracks scheduling decisions and generates reports.

Logs all scheduling decisions with reasoning, handover events, and performance metrics.
Generates human-readable summaries for analysis and mentor presentation.
"""

from dataclasses import dataclass, field
from typing import List, Dict
from datetime import datetime

from scheduler.confidential_scheduler import SchedulingDecision, PlacementDecision
from saga.handover_saga import HandoverResult


@dataclass
class PlacementEvent:
    """A single placement decision event."""
    timestamp: datetime
    job_id: str
    decision: PlacementDecision
    assigned_node: str  # node_id or "None"
    reason: str
    requires_handover: bool
    handover_result: HandoverResult = None  # Populated if handover was needed


class PlacementDecisionLogger:
    """
    Logs all scheduling decisions and generates reports.
    
    Tracks:
    - Each job's placement decision (PLACED/QUEUED/REJECTED)
    - Reasoning for each decision
    - Handover events and their duration
    - Resource utilization metrics
    - Placement success rate
    """

    def __init__(self):
        """Initialize the logger."""
        self.events: List[PlacementEvent] = []
        self.handover_events: List[HandoverResult] = []

    def log_decision(
        self,
        scheduling_decision: SchedulingDecision,
        handover_result: HandoverResult = None,
    ) -> None:
        """
        Log a scheduling decision.
        
        Args:
            scheduling_decision: The SchedulingDecision to log
            handover_result: Optional HandoverResult if handover was executed
        """
        assigned_node = (
            scheduling_decision.assigned_node.node_id
            if scheduling_decision.assigned_node
            else "None"
        )
        
        event = PlacementEvent(
            timestamp=datetime.now(),
            job_id=scheduling_decision.job_id,
            decision=scheduling_decision.decision,
            assigned_node=assigned_node,
            reason=scheduling_decision.reason,
            requires_handover=scheduling_decision.requires_handover,
            handover_result=handover_result,
        )
        
        self.events.append(event)
        
        if handover_result:
            self.handover_events.append(handover_result)

    def print_decision(self, scheduling_decision: SchedulingDecision) -> None:
        """Print a scheduling decision in readable format."""
        assigned = (
            f"→ {scheduling_decision.assigned_node.node_id}"
            if scheduling_decision.assigned_node
            else "→ UNASSIGNED"
        )
        handover_marker = " [HANDOVER NEEDED]" if scheduling_decision.requires_handover else ""
        print(f"  {scheduling_decision.job_id:8s} | {scheduling_decision.decision.value:10s} "
              f"{assigned:20s} | {scheduling_decision.reason}{handover_marker}")

    def print_summary(self) -> None:
        """Print a summary report of all scheduling decisions."""
        if not self.events:
            print("No events logged")
            return
        
        print("\n" + "=" * 120)
        print("PLACEMENT DECISION SUMMARY")
        print("=" * 120)
        
        # Statistics
        total_jobs = len(self.events)
        placed = len([e for e in self.events if e.decision == PlacementDecision.PLACED])
        queued = len([e for e in self.events if e.decision == PlacementDecision.QUEUED])
        rejected = len([e for e in self.events if e.decision == PlacementDecision.REJECTED])
        handovers = len(self.handover_events)
        
        print(f"\nOverall Statistics:")
        print(f"  Total Jobs:     {total_jobs}")
        print(f"  Placed:         {placed} ({100*placed//total_jobs if total_jobs > 0 else 0}%)")
        print(f"  Queued:         {queued}")
        print(f"  Rejected:       {rejected}")
        print(f"  Handovers:      {handovers}")
        
        # Handover details
        if self.handover_events:
            print(f"\nHandover Events:")
            total_handover_time = 0
            for hov in self.handover_events:
                status = "✓" if hov.success else "✗"
                print(f"  {status} Node {hov.node_id}: Job {hov.requesting_job_id} | "
                      f"Duration: {hov.duration_seconds:.2f}s | "
                      f"Previous Tenant: {hov.previous_tenant_id}")
                if hov.success:
                    total_handover_time += hov.duration_seconds
            print(f"  Total Handover Time: {total_handover_time:.2f}s")

    def print_detailed_log(self) -> None:
        """Print detailed log of all placement decisions."""
        print("\n" + "=" * 120)
        print("DETAILED PLACEMENT LOG")
        print("=" * 120)
        print(f"\n{'Job ID':8s} | {'Decision':10s} | {'Node':20s} | {'Reason':60s} | {'Handover':8s}")
        print("-" * 120)
        
        for event in self.events:
            handover_marker = "YES" if event.requires_handover else ""
            print(f"{event.job_id:8s} | {event.decision.value:10s} | "
                  f"{event.assigned_node:20s} | {event.reason[:60]:60s} | {handover_marker:8s}")

    def get_stats(self) -> Dict[str, int]:
        """
        Get scheduling statistics.
        
        Returns:
            Dictionary with placement statistics
        """
        total = len(self.events)
        placed = len([e for e in self.events if e.decision == PlacementDecision.PLACED])
        queued = len([e for e in self.events if e.decision == PlacementDecision.QUEUED])
        rejected = len([e for e in self.events if e.decision == PlacementDecision.REJECTED])
        
        return {
            "total_jobs": total,
            "placed": placed,
            "queued": queued,
            "rejected": rejected,
            "handovers": len(self.handover_events),
            "placement_success_rate": (100 * placed / total) if total > 0 else 0,
            "total_handover_time": sum(h.duration_seconds for h in self.handover_events),
        }
