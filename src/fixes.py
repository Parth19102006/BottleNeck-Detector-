"""Context-aware solution recommendation engine for Bottleneck Doctor (Phase 5).

Determines which practical manufacturing interventions are relevant to the
detected bottleneck and its diagnosed root causes, explains why each action is
suggested using observed signals, and ranks recommendations transparently.

Important notes:
- Uses explainable rule-based applicability and ranking, NOT ML or LLMs.
- Does NOT calculate throughput gains, financial ROI, cost, or next-bottleneck
  shifts (those belong to Phase 6).
- Never claims that an action will definitely improve throughput.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import pandas as pd

from src.capacity import LineCapacityResult
from src.detection import BottleneckResult
from src.rootcause import RootCauseResult, StageRootCause
from src.schema import validate

FLOW_SIGNAL_RATIO_THRESHOLD = 0.05


@dataclass(frozen=True)
class Fix:
    """Catalog entry representing one practical manufacturing intervention."""

    fix_id: str
    title: str
    category: str
    description: str
    intended_issue: str
    intended_benefit: str
    base_priority: int


@dataclass(frozen=True)
class Recommendation:
    """Evaluated and ranked recommendation for a specific diagnosis."""

    rank: int
    fix_id: str
    title: str
    category: str
    target_stage: str
    relevance_tier: str  # "Dominant Cause" | "Secondary Cause" | "Material Flow"
    relevance_score: int
    ranking_reason: str
    why_suggested: str
    supporting_signal: str
    intended_issue: str
    intended_benefit: str
    evidence_strength: str
    is_tentative: bool

    def to_dict(self) -> dict[str, object]:
        """Return recommendation fields as a plain dictionary."""
        return asdict(self)


@dataclass(frozen=True)
class ExcludedFix:
    """Catalog entry excluded because its applicability conditions were not met."""

    fix_id: str
    title: str
    category: str
    reason: str


@dataclass
class RecommendationResult:
    """Structured output of the Phase 5 recommendation engine."""

    primary_bottleneck: str
    dominant_cause: str
    secondary_causes: list[str]
    is_tentative: bool
    recommendations: list[Recommendation]
    excluded_fixes: list[ExcludedFix]
    warnings: list[str] = field(default_factory=list)

    def to_dataframe(self) -> pd.DataFrame:
        """Convert ranked recommendations into a DataFrame."""
        return pd.DataFrame([r.to_dict() for r in self.recommendations])


FIX_CATALOG: tuple[Fix, ...] = (
    # Downtime
    Fix(
        fix_id="dt_preventive_maint",
        title="Preventive Maintenance Scheduling",
        category="Downtime",
        description="Establish condition-based or interval preventive maintenance for critical wear components.",
        intended_issue="Frequent or prolonged unplanned equipment breakdowns.",
        intended_benefit="Intended to reduce unplanned downtime and stabilize machine availability.",
        base_priority=1,
    ),
    Fix(
        fix_id="dt_spare_parts",
        title="Critical Spare-Parts Planning",
        category="Downtime",
        description="Maintain minimum on-site stock of high-failure spare parts and repair kits.",
        intended_issue="Extended repair durations caused by waiting on replacement components.",
        intended_benefit="Intended to shorten mean time to repair when breakdowns occur.",
        base_priority=2,
    ),
    Fix(
        fix_id="dt_planned_breaks",
        title="Schedule Maintenance During Planned Breaks",
        category="Downtime",
        description="Shift routine inspections, lubrication, and minor servicing into non-production windows.",
        intended_issue="Planned maintenance consuming scheduled production minutes.",
        intended_benefit="Intended to preserve scheduled run time for active production.",
        base_priority=3,
    ),
    # Slow Processing
    Fix(
        fix_id="sp_tooling_replace",
        title="Tooling Inspection or Replacement",
        category="Slow Processing",
        description="Inspect worn fixtures, dies, nozzles, or welding tips and replace degraded tooling.",
        intended_issue="Gradual cycle-time degradation caused by tooling wear.",
        intended_benefit="Intended to restore cycle times toward standard operating speed.",
        base_priority=1,
    ),
    Fix(
        fix_id="sp_tooling_recal",
        title="Tooling & Equipment Recalibration",
        category="Slow Processing",
        description="Recalibrate machine feeds, speeds, and alignment tolerances against standard specifications.",
        intended_issue="Sub-optimal machine speed or drift from standard cycle time.",
        intended_benefit="Intended to recover lost processing rate without adding equipment.",
        base_priority=2,
    ),
    Fix(
        fix_id="sp_process_params",
        title="Process Parameter Optimization",
        category="Slow Processing",
        description="Review and tune machine cycle parameters, dwell times, and transfer motions.",
        intended_issue="Conservative or unoptimized cycle-time settings.",
        intended_benefit="Intended to reduce cycle-time variance and speed loss.",
        base_priority=3,
    ),
    Fix(
        fix_id="sp_operator_training",
        title="Operator Training & Standardized Work",
        category="Slow Processing",
        description="Provide targeted operator coaching on standard work sequences and changeover execution.",
        intended_issue="Inconsistent manual pacing or cycle-time variation across shifts.",
        intended_benefit="Intended to improve cycle-time consistency across shifts.",
        base_priority=4,
    ),
    # Quality Loss
    Fix(
        fix_id="ql_defect_investigation",
        title="Defect-Source Investigation & Corrective Action",
        category="Quality Loss",
        description="Conduct root-cause containment on top defect modes and implement corrective controls.",
        intended_issue="High scrap or rework reducing good-unit capacity.",
        intended_benefit="Intended to reduce defect rate and recover good-unit output.",
        base_priority=1,
    ),
    Fix(
        fix_id="ql_process_adjust",
        title="Process Parameter Adjustment for Quality",
        category="Quality Loss",
        description="Adjust temperature, pressure, curing, or alignment settings linked to rejected units.",
        intended_issue="Process drift generating defects at the bottleneck stage.",
        intended_benefit="Intended to stabilize first-pass yield at the constraint.",
        base_priority=2,
    ),
    Fix(
        fix_id="ql_pre_inspection",
        title="Pre-Bottleneck Quality Inspection",
        category="Quality Loss",
        description="Screen out defective upstream parts before they consume bottleneck machine time.",
        intended_issue="Constrained bottleneck capacity wasted on already-defective units.",
        intended_benefit="Intended to protect bottleneck capacity from non-conforming inputs.",
        base_priority=3,
    ),
    # Structural Under-Capacity
    Fix(
        fix_id="uc_add_machine",
        title="Add Machine or Parallel Workstation",
        category="Structural Under-Capacity",
        description="Expand stage rated capacity by installing an additional parallel machine or cell.",
        intended_issue="Rated stage capacity below target production demand.",
        intended_benefit="Intended to raise structural rated capacity toward demand.",
        base_priority=1,
    ),
    Fix(
        fix_id="uc_extra_shift",
        title="Increase Operating Hours or Add Shift",
        category="Structural Under-Capacity",
        description="Extend scheduled operating hours or add overtime/weekend shifts at the constrained stage.",
        intended_issue="Insufficient weekly capacity hours to meet demand.",
        intended_benefit="Intended to increase total available production hours without new capital equipment.",
        base_priority=2,
    ),
    Fix(
        fix_id="uc_redistribute",
        title="Outsource or Redistribute Process Workload",
        category="Structural Under-Capacity",
        description="Offload overflow volume to qualified external vendors or secondary internal lines.",
        intended_issue="Structural demand gap exceeding in-house rated capacity.",
        intended_benefit="Intended to relieve excess demand pressure on the constrained stage.",
        base_priority=3,
    ),
    # Starvation
    Fix(
        fix_id="st_upstream_avail",
        title="Improve Upstream Material Availability",
        category="Starvation",
        description="Address supply interruptions or upstream release delays feeding the stage.",
        intended_issue="Stage idle time caused by missing upstream work-in-process.",
        intended_benefit="Intended to reduce starvation-equivalent lost minutes.",
        base_priority=1,
    ),
    Fix(
        fix_id="st_upstream_sched",
        title="Adjust Upstream Production Scheduling",
        category="Starvation",
        description="Synchronize upstream shift schedules and batch sizes with downstream consumption.",
        intended_issue="Schedule mismatch causing intermittent upstream starvation.",
        intended_benefit="Intended to smooth material flow into the stage.",
        base_priority=2,
    ),
    Fix(
        fix_id="st_buffer_policy",
        title="Review Raw-Material & Intermediate-Buffer Policies",
        category="Starvation",
        description="Calibrate minimum safety buffers ahead of the stage to absorb upstream variability.",
        intended_issue="Insufficient WIP buffer protection against upstream micro-stops.",
        intended_benefit="Intended to cushion the stage from short upstream interruptions.",
        base_priority=3,
    ),
    # Blocking
    Fix(
        fix_id="bl_downstream_cap",
        title="Improve Downstream Stage Capacity",
        category="Blocking",
        description="Relieve downstream throughput restrictions causing finished parts to back up.",
        intended_issue="Stage blocked because the downstream stage cannot absorb output.",
        intended_benefit="Intended to reduce blocking-equivalent lost minutes.",
        base_priority=1,
    ),
    Fix(
        fix_id="bl_buffer_cap",
        title="Review Downstream Buffer Capacity",
        category="Blocking",
        description="Evaluate inter-stage buffer sizing to prevent frequent full-buffer stops.",
        intended_issue="Limited downstream buffer space triggering upstream blocking.",
        intended_benefit="Intended to decouple stage operation from short downstream pauses.",
        base_priority=2,
    ),
    Fix(
        fix_id="bl_release_sched",
        title="Adjust Production Release & Scheduling",
        category="Blocking",
        description="Pace upstream material release to match downstream consumption rate.",
        intended_issue="Over-release of WIP filling downstream buffers.",
        intended_benefit="Intended to prevent excess WIP buildup and blocking stops.",
        base_priority=3,
    ),
)


def _evidence_points(strength: str) -> int:
    if strength == "High":
        return 25
    if strength == "Medium":
        return 15
    return 5


def _category_signal_and_reason(
    category: str,
    primary: StageRootCause,
    rootcause_result: RootCauseResult,
) -> tuple[bool, str, str, str]:
    """Evaluate applicability, why_suggested, supporting_signal, and exclusion reason."""
    sched_min = primary.avg_std_cycle_sec  # unused; compute from capacity below
    _ = sched_min

    if category == "Downtime":
        active = (
            primary.dominant_cause == "Downtime"
            or "Downtime" in primary.secondary_causes
        )
        if not active:
            return (
                False,
                "",
                "",
                f"Downtime loss at {primary.stage} ({primary.downtime_loss:.2f} u/hr) is below significance.",
            )
        pct_str = (
            f"{primary.downtime_loss_pct:.1f}% of operational loss"
            if primary.downtime_loss_pct is not None
            else f"{primary.scheduled_downtime_pct:.1f}% of scheduled time"
        )
        why = f"{primary.stage} is losing {primary.downtime_loss:.2f} u/hr to downtime ({pct_str})."
        sig = (
            f"Downtime = {primary.scheduled_downtime_pct:.1f}% of scheduled time "
            f"({primary.downtime_loss:.2f} u/hr loss)."
        )
        return True, why, sig, ""

    if category == "Slow Processing":
        active = (
            primary.dominant_cause == "Slow Processing"
            or "Slow Processing" in primary.secondary_causes
        )
        if not active:
            spd_str = f"{primary.speed_loss:.2f} u/hr" if primary.speed_loss is not None else "unavailable"
            return (
                False,
                "",
                "",
                f"Speed loss at {primary.stage} ({spd_str}) is below significance or unavailable.",
            )
        why = (
            f"{primary.stage} is losing {primary.speed_loss:.2f} u/hr due to slower-than-standard "
            f"cycle times ({primary.avg_actual_cycle_sec:.2f}s vs. {primary.avg_std_cycle_sec:.2f}s)."
        )
        sig = (
            f"Speed loss = {primary.speed_loss:.2f} u/hr "
            + (
                f"({primary.speed_loss_pct:.1f}% of operational loss)."
                if primary.speed_loss_pct is not None
                else "(total operational loss share unavailable)."
            )
        )
        return True, why, sig, ""

    if category == "Quality Loss":
        active = (
            primary.dominant_cause == "Quality Loss"
            or "Quality Loss" in primary.secondary_causes
        )
        if not active:
            ql_str = f"{primary.quality_loss:.2f} u/hr" if primary.quality_loss is not None else "unavailable"
            return (
                False,
                "",
                "",
                f"Quality loss at {primary.stage} ({ql_str}) is below significance or unavailable.",
            )
        why = (
            f"{primary.stage} is losing {primary.quality_loss:.2f} u/hr to rejected units "
            f"(defect rate {primary.defect_rate_pct:.2f}%)."
        )
        sig = (
            f"Quality loss = {primary.quality_loss:.2f} u/hr "
            + (
                f"({primary.quality_loss_pct:.1f}% of operational loss)."
                if primary.quality_loss_pct is not None
                else "(total operational loss share unavailable)."
            )
        )
        return True, why, sig, ""

    if category == "Structural Under-Capacity":
        if not rootcause_result.demand_available:
            return (
                False,
                "",
                "",
                "Demand is unavailable; structural capacity expansion cannot be recommended.",
            )
        gap = primary.structural_gap_units_hr or 0.0
        if gap <= 0.0:
            return (
                False,
                "",
                "",
                f"{primary.stage} rated capacity ({primary.rated_capacity:.2f} u/hr) meets or exceeds demand.",
            )
        why = (
            f"{primary.stage} rated capacity ({primary.rated_capacity:.2f} u/hr) falls "
            f"{gap:.2f} u/hr ({primary.structural_gap_pct:.1f}%) below target demand "
            f"({rootcause_result.demand_per_hr:.2f} u/hr)."
        )
        sig = f"Structural demand gap = {gap:.2f} u/hr ({primary.structural_gap_pct:.1f}%)."
        return True, why, sig, ""

    return False, "", "", "Unknown category."


def recommend_fixes(
    df: pd.DataFrame,
    capacity_result: LineCapacityResult,
    detection_result: BottleneckResult,
    rootcause_result: RootCauseResult,
    *,
    validated: bool = False,
) -> RecommendationResult:
    """Generate and rank context-aware recommendations for the diagnosed bottleneck."""
    if not validated:
        validate(df).raise_if_invalid()
    if capacity_result is None or not capacity_result.stages:
        raise ValueError("capacity_result must contain at least one StageCapacity.")
    if detection_result is None or not detection_result.primary_bottleneck:
        raise ValueError("detection_result must specify a primary_bottleneck.")
    if rootcause_result is None or rootcause_result.primary_analysis is None:
        raise ValueError("rootcause_result must contain a primary_analysis.")

    primary = rootcause_result.primary_analysis
    stages_sorted = sorted(capacity_result.stages, key=lambda s: s.stage_order)
    primary_idx = next(
        (i for i, s in enumerate(stages_sorted) if s.stage == primary.stage),
        None,
    )
    if primary_idx is None:
        raise ValueError(f"Primary stage '{primary.stage}' not found in capacity_result.")
    cap_stage = stages_sorted[primary_idx]
    prev_stage = stages_sorted[primary_idx - 1].stage if primary_idx > 0 else None
    next_stage = (
        stages_sorted[primary_idx + 1].stage
        if primary_idx < len(stages_sorted) - 1
        else None
    )

    warnings: list[str] = list(rootcause_result.warnings)
    is_tentative = (
        not detection_result.has_sufficient_evidence
        or detection_result.confidence_label == "Low"
        or rootcause_result.evidence_strength == "Low"
    )
    if is_tentative:
        warnings.append(
            "Detection or root-cause evidence is weak or conflicting; "
            "recommendations are marked as tentative."
        )

    # If there is no significant operational loss and no structural gap, do not fabricate fixes
    has_structural_gap = (
        rootcause_result.demand_available
        and (primary.structural_gap_units_hr or 0.0) > 0.0
    )
    if rootcause_result.dominant_cause == "No Significant Loss" and not has_structural_gap:
        warnings.append(
            f"{primary.stage} shows no significant operational loss or structural capacity gap; "
            "no corrective recommendations were generated."
        )
        excluded = [
            ExcludedFix(
                fix_id=f.fix_id,
                title=f.title,
                category=f.category,
                reason="No significant operational loss or structural capacity gap detected.",
            )
            for f in FIX_CATALOG
        ]
        return RecommendationResult(
            primary_bottleneck=primary.stage,
            dominant_cause=rootcause_result.dominant_cause,
            secondary_causes=list(rootcause_result.secondary_causes),
            is_tentative=is_tentative,
            recommendations=[],
            excluded_fixes=excluded,
            warnings=warnings,
        )

    sched_min = cap_stage.total_scheduled_hours * 60.0
    starved_ratio = (
        primary.starvation_equiv_min / sched_min
        if (primary.starvation_equiv_min is not None and sched_min > 0)
        else 0.0
    )
    blocked_ratio = (
        primary.blocking_equiv_min / sched_min
        if (primary.blocking_equiv_min is not None and sched_min > 0)
        else 0.0
    )
    has_starvation = primary.starvation_equiv_min is not None and starved_ratio >= FLOW_SIGNAL_RATIO_THRESHOLD
    has_blocking = primary.blocking_equiv_min is not None and blocked_ratio >= FLOW_SIGNAL_RATIO_THRESHOLD

    candidates: list[tuple[int, Fix, str, str, str, str, str, str]] = []
    excluded: list[ExcludedFix] = []

    for fix in FIX_CATALOG:
        target_stage = primary.stage
        if fix.category in ("Starvation", "Blocking"):
            if fix.category == "Starvation":
                if not has_starvation:
                    stv_note = (
                        "starvation data is unavailable"
                        if primary.starvation_equiv_min is None
                        else f"insufficient starvation evidence ({primary.starvation_equiv_min:.1f} equiv. min)"
                    )
                    excluded.append(
                        ExcludedFix(
                            fix_id=fix.fix_id,
                            title=fix.title,
                            category=fix.category,
                            reason=f"At {primary.stage}: {stv_note}.",
                        )
                    )
                    continue
                if prev_stage is None:
                    excluded.append(
                        ExcludedFix(
                            fix_id=fix.fix_id,
                            title=fix.title,
                            category=fix.category,
                            reason=(
                                f"No upstream stage precedes {primary.stage}; "
                                "upstream/inter-stage starvation fix is not applicable."
                            ),
                        )
                    )
                    continue
                tier = "Material Flow"
                role_pts = 20
                if fix.fix_id == "st_buffer_policy":
                    target_stage = f"{prev_stage} → {primary.stage} Buffer"
                    why = (
                        f"{primary.stage} recorded {primary.starvation_equiv_min:.1f} starvation "
                        f"equivalent minutes; reviewing the {target_stage} can cushion upstream supply variability."
                    )
                else:
                    target_stage = prev_stage
                    why = (
                        f"{primary.stage} recorded {primary.starvation_equiv_min:.1f} starvation "
                        f"equivalent minutes; addressing material flow at upstream stage {prev_stage} "
                        f"can reduce input delays into {primary.stage}."
                    )
                sig = (
                    f"Starvation at {primary.stage} = {primary.starvation_equiv_min:.1f} equiv. min "
                    f"({starved_ratio * 100:.1f}% of scheduled time)."
                )
            else:
                if not has_blocking:
                    blk_note = (
                        "blocking data is unavailable"
                        if primary.blocking_equiv_min is None
                        else f"insufficient blocking evidence ({primary.blocking_equiv_min:.1f} equiv. min)"
                    )
                    excluded.append(
                        ExcludedFix(
                            fix_id=fix.fix_id,
                            title=fix.title,
                            category=fix.category,
                            reason=f"At {primary.stage}: {blk_note}.",
                        )
                    )
                    continue
                if fix.fix_id in ("bl_downstream_cap", "bl_buffer_cap") and next_stage is None:
                    excluded.append(
                        ExcludedFix(
                            fix_id=fix.fix_id,
                            title=fix.title,
                            category=fix.category,
                            reason=(
                                f"No downstream stage follows {primary.stage}; "
                                "downstream blocking fix is not applicable."
                            ),
                        )
                    )
                    continue
                if fix.fix_id == "bl_release_sched" and prev_stage is None:
                    excluded.append(
                        ExcludedFix(
                            fix_id=fix.fix_id,
                            title=fix.title,
                            category=fix.category,
                            reason=(
                                f"No upstream stage precedes {primary.stage}; "
                                "upstream release scheduling is not applicable."
                            ),
                        )
                    )
                    continue
                tier = "Material Flow"
                role_pts = 20
                if fix.fix_id == "bl_downstream_cap":
                    target_stage = next_stage  # type: ignore[assignment]
                    why = (
                        f"{primary.stage} recorded {primary.blocking_equiv_min:.1f} blocking "
                        f"equivalent minutes; relieving capacity at downstream stage {next_stage} "
                        f"can absorb output from {primary.stage}."
                    )
                elif fix.fix_id == "bl_buffer_cap":
                    target_stage = f"{primary.stage} → {next_stage} Buffer"
                    why = (
                        f"{primary.stage} recorded {primary.blocking_equiv_min:.1f} blocking "
                        f"equivalent minutes; reviewing the {target_stage} can reduce full-buffer stops."
                    )
                else:
                    target_stage = prev_stage  # type: ignore[assignment]
                    why = (
                        f"{primary.stage} recorded {primary.blocking_equiv_min:.1f} blocking "
                        f"equivalent minutes; pacing material release from upstream stage {prev_stage} "
                        f"can prevent downstream buffer saturation."
                    )
                sig = (
                    f"Blocking at {primary.stage} = {primary.blocking_equiv_min:.1f} equiv. min "
                    f"({blocked_ratio * 100:.1f}% of scheduled time)."
                )
        else:
            ok, why, sig, excl_reason = _category_signal_and_reason(
                fix.category, primary, rootcause_result
            )
            if not ok:
                excluded.append(
                    ExcludedFix(
                        fix_id=fix.fix_id,
                        title=fix.title,
                        category=fix.category,
                        reason=excl_reason,
                    )
                )
                continue
            if fix.category == rootcause_result.dominant_cause:
                tier = "Dominant Cause"
                role_pts = 60
            else:
                tier = "Secondary Cause"
                role_pts = 35

        ev_pts = _evidence_points(rootcause_result.evidence_strength)
        prio_pts = max(0, 10 - fix.base_priority)
        score = role_pts + ev_pts + prio_pts
        ranking_reason = (
            f"{tier} (+{role_pts}) + {rootcause_result.evidence_strength} evidence (+{ev_pts}) "
            f"+ catalog priority (+{prio_pts}) = {score}."
        )
        candidates.append(
            (score, fix, target_stage, tier, why, sig, ranking_reason, rootcause_result.evidence_strength)
        )

    candidates.sort(key=lambda item: (-item[0], item[1].base_priority, item[1].fix_id))

    recommendations = [
        Recommendation(
            rank=idx,
            fix_id=fix.fix_id,
            title=fix.title,
            category=fix.category,
            target_stage=target_stage,
            relevance_tier=tier,
            relevance_score=score,
            ranking_reason=ranking_reason,
            why_suggested=why,
            supporting_signal=sig,
            intended_issue=fix.intended_issue,
            intended_benefit=fix.intended_benefit,
            evidence_strength=strength,
            is_tentative=is_tentative,
        )
        for idx, (score, fix, target_stage, tier, why, sig, ranking_reason, strength) in enumerate(
            candidates, start=1
        )
    ]

    return RecommendationResult(
        primary_bottleneck=primary.stage,
        dominant_cause=rootcause_result.dominant_cause,
        secondary_causes=list(rootcause_result.secondary_causes),
        is_tentative=is_tentative,
        recommendations=recommendations,
        excluded_fixes=excluded,
        warnings=warnings,
    )
