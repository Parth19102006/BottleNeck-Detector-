"""Root cause analysis engine for Bottleneck Doctor (Phase 4).

Investigates WHY the detected production bottleneck (and each stage) is
constrained using capacity metrics, loss breakdowns, optional demand, and
operational flow signals.

Important notes:
- Uses explainable rule-based comparisons, NOT machine learning or LLMs.
- Demand is optional: if ``demand_per_hr`` is not supplied, structural
  under-capacity analysis is marked unavailable rather than guessed.
- Starvation and blocking equivalent minutes are treated strictly as supporting
  material-flow evidence, never as downtime or equipment failure.
- Solution recommendations, what-if simulations, and ROI calculations are
  intentionally excluded from this module (belonging to later phases).
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

import pandas as pd

from src.capacity import LineCapacityResult, StageCapacity
from src.detection import BottleneckResult
from src.schema import validate

MIN_ACTIVE_LOSS_UNITS_HR = 0.5


@dataclass(frozen=True)
class CauseContribution:
    """Capacity impact of one root-cause category in units/hour."""

    category: str
    impact_units_hr: float
    detail: str


@dataclass(frozen=True)
class StageRootCause:
    """Root-cause breakdown and supporting evidence for one production stage."""

    stage: str
    stage_order: int
    rated_capacity: float
    available_capacity: float
    effective_capacity: float | None
    dominant_cause: str
    secondary_causes: list[str]
    evidence_strength: str  # "High" | "Medium" | "Low"
    downtime_loss: float
    speed_loss: float | None
    quality_loss: float | None
    total_operational_loss: float | None
    downtime_loss_pct: float | None
    speed_loss_pct: float | None
    quality_loss_pct: float | None
    scheduled_downtime_pct: float
    avg_std_cycle_sec: float | None
    avg_actual_cycle_sec: float | None
    defect_rate_pct: float | None
    demand_per_hr: float | None
    demand_available: bool
    structural_gap_units_hr: float | None
    structural_gap_pct: float | None
    starvation_equiv_min: float | None
    blocking_equiv_min: float | None
    supporting_evidence: list[str] = field(default_factory=list)
    flow_evidence_notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        """Return stage root-cause metrics as a plain dictionary."""
        return asdict(self)


@dataclass
class RootCauseResult:
    """Structured root-cause analysis result for the production line."""

    primary_bottleneck: str
    dominant_cause: str
    secondary_causes: list[str]
    evidence_strength: str
    demand_per_hr: float | None
    demand_available: bool
    primary_analysis: StageRootCause
    stage_analyses: list[StageRootCause]
    supporting_evidence: list[str]
    warnings: list[str] = field(default_factory=list)

    def to_dataframe(self) -> pd.DataFrame:
        """Convert stage-level root-cause analyses into a DataFrame."""
        return pd.DataFrame([s.to_dict() for s in self.stage_analyses])

    def get_stage(self, stage_name: str) -> StageRootCause | None:
        """Return root-cause analysis for a stage by name (case-insensitive)."""
        target = stage_name.strip().lower()
        for stage in self.stage_analyses:
            if stage.stage.lower() == target:
                return stage
        return None


def _analyze_stage_root_cause(
    clean_df: pd.DataFrame,
    cap: StageCapacity,
    demand_per_hr: float | None,
) -> StageRootCause:
    """Compute root-cause breakdown and supporting evidence for one stage."""
    stage_rows = clean_df[clean_df["stage"] == cap.stage]
    avg_std_cycle: float | None = (
        float(stage_rows["std_cycle_sec"].mean())
        if cap.speed_loss is not None and stage_rows["std_cycle_sec"].notna().all()
        else None
    )
    avg_actual_cycle: float | None = (
        float(stage_rows["actual_cycle_sec"].mean())
        if cap.speed_loss is not None and stage_rows["actual_cycle_sec"].notna().all()
        else None
    )

    total_sched_min = cap.total_scheduled_hours * 60.0
    scheduled_downtime_pct = (
        (cap.total_downtime_min / total_sched_min) * 100.0 if total_sched_min > 0 else 0.0
    )
    defect_rate_pct: float | None = None
    if cap.total_defects is not None:
        defect_rate_pct = (
            (cap.total_defects / cap.total_units_processed) * 100.0
            if cap.total_units_processed > 0
            else 0.0
        )

    all_op_losses_available = (cap.speed_loss is not None) and (cap.quality_loss is not None)
    if all_op_losses_available:
        assert cap.speed_loss is not None and cap.quality_loss is not None
        total_op_loss: float | None = cap.downtime_loss + cap.speed_loss + cap.quality_loss
        if total_op_loss > 0.0:
            downtime_pct: float | None = (cap.downtime_loss / total_op_loss) * 100.0
            speed_pct: float | None = (cap.speed_loss / total_op_loss) * 100.0
            quality_pct: float | None = (cap.quality_loss / total_op_loss) * 100.0
        else:
            downtime_pct = 0.0
            speed_pct = 0.0
            quality_pct = 0.0
    else:
        total_op_loss = None
        downtime_pct = None
        speed_pct = None
        quality_pct = None

    demand_available = demand_per_hr is not None
    structural_gap_units_hr: float | None = None
    structural_gap_pct: float | None = None
    if demand_per_hr is not None:
        structural_gap_units_hr = max(0.0, float(demand_per_hr) - cap.rated_capacity)
        structural_gap_pct = (
            (structural_gap_units_hr / float(demand_per_hr)) * 100.0
            if demand_per_hr > 0
            else 0.0
        )

    # Collect active causes (non-mutually-exclusive)
    contributions: list[CauseContribution] = []
    if structural_gap_units_hr is not None and structural_gap_units_hr > 0.0:
        contributions.append(
            CauseContribution(
                category="Structural Under-Capacity",
                impact_units_hr=structural_gap_units_hr,
                detail=(
                    f"Rated capacity ({cap.rated_capacity:.2f} u/hr) is "
                    f"{structural_gap_units_hr:.2f} u/hr ({structural_gap_pct:.1f}%) "
                    f"below demand ({demand_per_hr:.2f} u/hr)."
                ),
            )
        )

    if cap.downtime_loss >= MIN_ACTIVE_LOSS_UNITS_HR:
        pct_note = (
            f"{downtime_pct:.1f}% of operational loss; "
            if downtime_pct is not None
            else "total operational loss share unavailable; "
        )
        contributions.append(
            CauseContribution(
                category="Downtime",
                impact_units_hr=cap.downtime_loss,
                detail=(
                    f"Downtime loss is {cap.downtime_loss:.2f} u/hr "
                    f"({pct_note}{scheduled_downtime_pct:.1f}% of scheduled time)."
                ),
            )
        )

    if cap.speed_loss is not None and cap.speed_loss >= MIN_ACTIVE_LOSS_UNITS_HR:
        spd_note = (
            f"{speed_pct:.1f}% of operational loss; "
            if speed_pct is not None
            else "total operational loss share unavailable; "
        )
        contributions.append(
            CauseContribution(
                category="Slow Processing",
                impact_units_hr=cap.speed_loss,
                detail=(
                    f"Speed loss is {cap.speed_loss:.2f} u/hr "
                    f"({spd_note}avg cycle {avg_actual_cycle:.2f}s vs. std {avg_std_cycle:.2f}s)."
                ),
            )
        )

    if cap.quality_loss is not None and cap.quality_loss >= MIN_ACTIVE_LOSS_UNITS_HR:
        ql_note = (
            f"{quality_pct:.1f}% of operational loss; "
            if quality_pct is not None
            else ""
        )
        contributions.append(
            CauseContribution(
                category="Quality Loss",
                impact_units_hr=cap.quality_loss,
                detail=(
                    f"Quality loss is {cap.quality_loss:.2f} u/hr "
                    f"({ql_note}defect rate {defect_rate_pct:.2f}%)."
                ),
            )
        )

    contributions.sort(key=lambda c: c.impact_units_hr, reverse=True)

    supporting_evidence: list[str] = []
    if not contributions:
        dominant_cause = "No Significant Loss"
        secondary_causes: list[str] = []
        evidence_strength = "Low"
        supporting_evidence.append(
            "Operational losses are negligible and no structural capacity shortage was detected."
        )
    else:
        dominant_cause = contributions[0].category
        secondary_causes = [c.category for c in contributions[1:]]
        supporting_evidence = [c.detail for c in contributions]

        total_impact = sum(c.impact_units_hr for c in contributions)
        top_share = contributions[0].impact_units_hr / total_impact if total_impact > 0 else 0.0
        runner_share = (
            contributions[1].impact_units_hr / total_impact
            if len(contributions) > 1 and total_impact > 0
            else 0.0
        )
        if top_share >= 0.60 or (top_share >= 0.45 and (top_share - runner_share) >= 0.15):
            evidence_strength = "High"
        elif top_share >= 0.35:
            evidence_strength = "Medium"
        else:
            evidence_strength = "Low"

    # Starvation and blocking as supporting material-flow evidence only
    flow_notes: list[str] = []
    if cap.starvation_loss_equiv_min is not None and cap.starvation_loss_equiv_min > 0.0:
        flow_notes.append(
            f"Starvation signal: {cap.starvation_loss_equiv_min:.1f} equivalent minutes "
            "(upstream supply restriction, not equipment downtime)."
        )
    if cap.blocking_loss_equiv_min is not None and cap.blocking_loss_equiv_min > 0.0:
        flow_notes.append(
            f"Blocking signal: {cap.blocking_loss_equiv_min:.1f} equivalent minutes "
            "(downstream buffer restriction, not equipment downtime)."
        )

    return StageRootCause(
        stage=cap.stage,
        stage_order=cap.stage_order,
        rated_capacity=cap.rated_capacity,
        available_capacity=cap.available_capacity,
        effective_capacity=cap.effective_capacity,
        dominant_cause=dominant_cause,
        secondary_causes=secondary_causes,
        evidence_strength=evidence_strength,
        downtime_loss=cap.downtime_loss,
        speed_loss=cap.speed_loss,
        quality_loss=cap.quality_loss,
        total_operational_loss=total_op_loss,
        downtime_loss_pct=downtime_pct,
        speed_loss_pct=speed_pct,
        quality_loss_pct=quality_pct,
        scheduled_downtime_pct=scheduled_downtime_pct,
        avg_std_cycle_sec=avg_std_cycle,
        avg_actual_cycle_sec=avg_actual_cycle,
        defect_rate_pct=defect_rate_pct,
        demand_per_hr=demand_per_hr,
        demand_available=demand_available,
        structural_gap_units_hr=structural_gap_units_hr,
        structural_gap_pct=structural_gap_pct,
        starvation_equiv_min=cap.starvation_loss_equiv_min,
        blocking_equiv_min=cap.blocking_loss_equiv_min,
        supporting_evidence=supporting_evidence,
        flow_evidence_notes=flow_notes,
    )


def analyze_root_cause(
    df: pd.DataFrame,
    capacity_result: LineCapacityResult,
    detection_result: BottleneckResult,
    demand_per_hr: float | None = None,
    *,
    validated: bool = False,
) -> RootCauseResult:
    """Analyze root causes for the detected bottleneck and all line stages.

    Parameters
    ----------
    df:
        Validated production DataFrame.
    capacity_result:
        ``LineCapacityResult`` from ``src.capacity.calculate_capacity``.
    detection_result:
        ``BottleneckResult`` from ``src.detection.detect_bottleneck``.
    demand_per_hr:
        Optional production demand in units/hour. When ``None``, structural
        under-capacity analysis is marked unavailable rather than guessed.
    validated:
        When ``True``, skips redundant ``validate(df)`` because ``df`` is
        already validated.
    """
    clean_df = df if validated else validate(df).raise_if_invalid()
    if capacity_result is None or not capacity_result.stages:
        raise ValueError("capacity_result must contain at least one StageCapacity.")
    if detection_result is None or not detection_result.primary_bottleneck:
        raise ValueError("detection_result must specify a primary_bottleneck.")
    if demand_per_hr is not None and (
        not math.isfinite(demand_per_hr) or demand_per_hr <= 0
    ):
        raise ValueError("demand_per_hr must be a finite positive number when provided.")

    warnings: list[str] = list(detection_result.warnings)
    if demand_per_hr is None:
        warnings.append(
            "Production demand was not provided; structural under-capacity analysis is unavailable."
        )

    stage_analyses = [
        _analyze_stage_root_cause(clean_df, cap, demand_per_hr)
        for cap in sorted(capacity_result.stages, key=lambda s: s.stage_order)
    ]

    primary_analysis = next(
        (s for s in stage_analyses if s.stage == detection_result.primary_bottleneck),
        None,
    )
    if primary_analysis is None:
        raise ValueError(
            f"Detected primary bottleneck '{detection_result.primary_bottleneck}' "
            "was not found in capacity_result."
        )

    if primary_analysis.total_operational_loss is None:
        warnings.append(
            "Total operational loss and percentage shares are unavailable because speed_loss "
            "and/or quality_loss cannot be measured from the current dataset."
        )
    supporting_evidence = list(primary_analysis.supporting_evidence)
    # Include upstream/downstream flow context from adjacent stages if present
    primary_idx = next(
        i for i, s in enumerate(stage_analyses) if s.stage == primary_analysis.stage
    )
    if primary_idx > 0 and stage_analyses[primary_idx - 1].blocking_equiv_min is not None and stage_analyses[primary_idx - 1].blocking_equiv_min > 0:
        up = stage_analyses[primary_idx - 1]
        supporting_evidence.append(
            f"Upstream stage '{up.stage}' recorded {up.blocking_equiv_min:.1f} "
            "blocking equivalent minutes."
        )
    if primary_idx < len(stage_analyses) - 1 and stage_analyses[primary_idx + 1].starvation_equiv_min is not None and stage_analyses[primary_idx + 1].starvation_equiv_min > 0:
        dn = stage_analyses[primary_idx + 1]
        supporting_evidence.append(
            f"Downstream stage '{dn.stage}' recorded {dn.starvation_equiv_min:.1f} "
            "starvation equivalent minutes."
        )

    return RootCauseResult(
        primary_bottleneck=primary_analysis.stage,
        dominant_cause=primary_analysis.dominant_cause,
        secondary_causes=list(primary_analysis.secondary_causes),
        evidence_strength=primary_analysis.evidence_strength,
        demand_per_hr=demand_per_hr,
        demand_available=demand_per_hr is not None,
        primary_analysis=primary_analysis,
        stage_analyses=stage_analyses,
        supporting_evidence=supporting_evidence,
        warnings=warnings,
    )
