"""Bottleneck detection engine for Bottleneck Doctor (Phase 3).

Identifies the most likely production-line bottleneck using capacity metrics
from ``src/capacity.py`` and chronological operational evidence from the
validated production DataFrame.

Important notes:
- This module uses explainable operational rules, NOT a trained ML model.
- ``queue_end`` represents WIP waiting *before* a stage at shift end.
- Confidence scores (0-100) are heuristic indicators, not calibrated
  statistical probabilities.
- Root-cause diagnosis, solution recommendations, and what-if simulations are
  intentionally excluded from this module (belonging to later phases).
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from src.capacity import LineCapacityResult, StageCapacity
from src.schema import infer_profile, validate

# Operational evidence thresholds
HIGH_UTILIZATION_PCT = 90.0
MODERATE_UTILIZATION_PCT = 80.0
UPSTREAM_BLOCKED_RATIO_THRESHOLD = 0.05
DOWNSTREAM_STARVED_RATIO_THRESHOLD = 0.05
VICTIM_STARVED_RATIO_THRESHOLD = 0.10
SECONDARY_CONSTRAINT_TOLERANCE = 0.10
NEAR_TIE_CAPACITY_PCT = 3.0

# Queue trend significance thresholds
MIN_TREND_SHIFTS = 3
MIN_TREND_SLOPE = 0.5
MIN_TREND_TOTAL_CHANGE = 5.0
MIN_TREND_CORRELATION = 0.30


@dataclass(frozen=True)
class QueueTrend:
    """Linear trend summary for chronological ``queue_end`` before a stage."""

    direction: str  # "increasing" | "decreasing" | "stable"
    slope: float
    correlation: float
    total_change: float
    is_significant: bool


@dataclass(frozen=True)
class StageDetection:
    """Stage-level detection metrics, queue trend, and operational evidence."""

    stage: str
    stage_order: int
    effective_capacity: float | None
    available_capacity: float
    good_throughput: float | None
    utilization: float | None
    utilization_evidence: str  # "strong" | "moderate" | "weak" | "unavailable"
    total_starvation_equiv_min: float | None
    total_blocking_equiv_min: float | None
    avg_queue_end: float | None
    queue_trend_direction: str
    queue_trend_slope: float | None
    queue_trend_significant: bool
    has_upstream_blocking: bool
    has_downstream_starvation: bool
    is_possible_victim: bool
    victim_reason: str | None
    score: int
    evidence_notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        """Return detection metrics as a plain dictionary."""
        return asdict(self)


@dataclass(frozen=True)
class SecondaryConstraint:
    """Stage whose effective capacity is within 10% of the primary bottleneck."""

    stage: str
    stage_order: int
    effective_capacity: float
    pct_above_primary: float
    utilization: float


@dataclass
class BottleneckResult:
    """Structured bottleneck detection output for the production line."""

    primary_bottleneck: str | None
    effective_capacity: float | None
    utilization: float | None
    confidence_score: int
    confidence_label: str  # "High" | "Medium" | "Low"
    has_sufficient_evidence: bool
    supporting_evidence: list[str]
    selection_reasons: list[str]
    possible_victim_stages: list[StageDetection]
    secondary_constraints: list[SecondaryConstraint]
    stage_results: list[StageDetection]
    warnings: list[str] = field(default_factory=list)
    finding_tier: str = "Insufficient Evidence"  # "Confirmed" | "Likely" | "Insufficient Evidence"
    capacity_basis: str = "Effective Capacity"  # "Effective Capacity" | "Available Capacity (Partial)"

    def to_dataframe(self) -> pd.DataFrame:
        """Convert stage-level detection results into a DataFrame."""
        return pd.DataFrame([s.to_dict() for s in self.stage_results])

    def get_stage(self, stage_name: str) -> StageDetection | None:
        """Return detection details for a stage by name (case-insensitive)."""
        target = stage_name.strip().lower()
        for stage in self.stage_results:
            if stage.stage.lower() == target:
                return stage
        return None


def _natural_shift_key(shift_id: object) -> tuple[tuple[int, int | str], ...]:
    """Build a natural sort key so 'Shift 2' precedes 'Shift 10' and 'S1' < 'S2' < 'S3'."""
    tokens = re.split(r"(\d+)", str(shift_id).strip())
    return tuple(
        (0, int(tok)) if tok.isdigit() else (1, tok.lower())
        for tok in tokens
        if tok
    )


def _sort_stage_chronologically(stage_rows: pd.DataFrame) -> pd.DataFrame:
    """Sort a single stage's rows chronologically by shift_date and natural shift_id."""
    ordered = stage_rows.copy()
    ordered["_shift_sort_key"] = ordered["shift_id"].map(_natural_shift_key)
    ordered = ordered.sort_values(["shift_date", "_shift_sort_key"], kind="mergesort")
    return ordered.drop(columns=["_shift_sort_key"])


def _analyze_queue_trend(queue_values: np.ndarray) -> QueueTrend:
    """Compute chronological linear trend of ``queue_end`` before a stage."""
    n = len(queue_values)
    if n < MIN_TREND_SHIFTS:
        return QueueTrend(
            direction="stable",
            slope=0.0,
            correlation=0.0,
            total_change=0.0,
            is_significant=False,
        )

    x = np.arange(n, dtype=float)
    y = np.asarray(queue_values, dtype=float)

    if np.std(y) == 0.0:
        return QueueTrend(
            direction="stable",
            slope=0.0,
            correlation=0.0,
            total_change=0.0,
            is_significant=False,
        )

    slope = float(np.polyfit(x, y, 1)[0])
    corr_matrix = np.corrcoef(x, y)
    correlation = float(corr_matrix[0, 1]) if not np.isnan(corr_matrix[0, 1]) else 0.0
    total_change = slope * float(n - 1)

    is_significant = (
        abs(slope) >= MIN_TREND_SLOPE
        and abs(total_change) >= MIN_TREND_TOTAL_CHANGE
        and abs(correlation) >= MIN_TREND_CORRELATION
    )

    if is_significant and slope > 0:
        direction = "increasing"
    elif is_significant and slope < 0:
        direction = "decreasing"
    else:
        direction = "stable"

    return QueueTrend(
        direction=direction,
        slope=slope,
        correlation=correlation,
        total_change=total_change,
        is_significant=is_significant,
    )


def _utilization_evidence_level(utilization: float | None) -> str:
    """Classify utilization into strong, moderate, weak, or unavailable."""
    if utilization is None:
        return "unavailable"
    if utilization >= HIGH_UTILIZATION_PCT:
        return "strong"
    if utilization >= MODERATE_UTILIZATION_PCT:
        return "moderate"
    return "weak"


def _confidence_label(score: int) -> str:
    """Map numeric heuristic confidence score (0-100) to High/Medium/Low."""
    if score >= 75:
        return "High"
    if score >= 50:
        return "Medium"
    return "Low"


def detect_bottleneck(
    df: pd.DataFrame,
    capacity_result: LineCapacityResult,
    *,
    validated: bool = False,
) -> BottleneckResult:
    """Identify the most likely bottleneck using capacity and operational evidence.

    Parameters
    ----------
    df:
        Validated production DataFrame (one row per stage per shift).
    capacity_result:
        ``LineCapacityResult`` produced by ``src.capacity.calculate_capacity``.
    validated:
        When ``True``, skips redundant ``validate(df)`` because the caller has
        already validated ``df``.
    """
    if validated:
        clean_df = df
    else:
        val_res = validate(df)
        clean_df = val_res.raise_if_invalid()
        profile = val_res.profile

    if capacity_result is None or not capacity_result.stages:
        raise ValueError("capacity_result must contain at least one StageCapacity.")

    if validated:
        profile = capacity_result.profile or infer_profile(clean_df)

    has_queue_data = profile.has_queue_end if profile else True
    has_starvation_data = profile.has_starvation if profile else True
    has_blocking_data = profile.has_blocking if profile else True

    stages_sorted: list[StageCapacity] = sorted(
        capacity_result.stages,
        key=lambda s: s.stage_order,
    )
    all_eff_measured = all(s.effective_capacity is not None for s in stages_sorted)
    capacity_basis = "Effective Capacity" if all_eff_measured else "Available Capacity (Partial)"
    cap_values = [
        (s.effective_capacity if (all_eff_measured and s.effective_capacity is not None) else s.available_capacity)
        for s in stages_sorted
    ]
    lowest_cap = min(cap_values)

    stage_results: list[StageDetection] = []
    warnings: list[str] = list(capacity_result.warnings)
    if not all_eff_measured:
        warnings.append(
            "Bottleneck detection is using partial Available Capacity (Rated x Availability) "
            "because full Effective Capacity is unavailable without cycle-time and defect data."
        )
    if not has_queue_data:
        warnings.append("queue_end is unavailable; WIP queue-trend evidence cannot be evaluated.")
    if not has_starvation_data:
        warnings.append("starved_min is unavailable; starvation and victim-stage evidence cannot be evaluated.")
    if not has_blocking_data:
        warnings.append("blocked_min is unavailable; upstream blocking evidence cannot be evaluated.")

    for idx, cap in enumerate(stages_sorted):
        stage_rows = _sort_stage_chronologically(clean_df[clean_df["stage"] == cap.stage])
        if has_queue_data:
            trend = _analyze_queue_trend(stage_rows["queue_end"].to_numpy(dtype=float))
            trend_dir = trend.direction
            trend_slope: float | None = trend.slope
            trend_sig = trend.is_significant
            trend_corr = trend.correlation
        else:
            trend_dir = "unavailable"
            trend_slope = None
            trend_sig = False
            trend_corr = 0.0

        util_level = _utilization_evidence_level(cap.utilization)

        # Upstream blocking at immediately preceding stage
        has_upstream_blocking = False
        if idx > 0 and has_blocking_data:
            upstream = stages_sorted[idx - 1]
            upstream_sched_min = upstream.total_scheduled_hours * 60.0
            if upstream_sched_min > 0 and upstream.blocking_loss_equiv_min is not None:
                upstream_blocked_ratio = upstream.blocking_loss_equiv_min / upstream_sched_min
                has_upstream_blocking = upstream_blocked_ratio >= UPSTREAM_BLOCKED_RATIO_THRESHOLD

        # Downstream starvation at immediately following stage
        has_downstream_starvation = False
        if idx < len(stages_sorted) - 1 and has_starvation_data:
            downstream = stages_sorted[idx + 1]
            downstream_sched_min = downstream.total_scheduled_hours * 60.0
            if downstream_sched_min > 0 and downstream.starvation_loss_equiv_min is not None:
                downstream_starved_ratio = (
                    downstream.starvation_loss_equiv_min / downstream_sched_min
                )
                has_downstream_starvation = (
                    downstream_starved_ratio >= DOWNSTREAM_STARVED_RATIO_THRESHOLD
                )

        # Victim-stage check: high own starvation + weak constraint evidence
        own_sched_min = cap.total_scheduled_hours * 60.0
        own_starved_ratio = (
            (cap.starvation_loss_equiv_min / own_sched_min)
            if (has_starvation_data and cap.starvation_loss_equiv_min is not None and own_sched_min > 0)
            else 0.0
        )
        has_growing_queue = trend_sig and trend_dir == "increasing"
        is_possible_victim = (
            has_starvation_data
            and own_starved_ratio >= VICTIM_STARVED_RATIO_THRESHOLD
            and util_level == "weak"
            and not has_growing_queue
        )
        victim_reason = None
        if is_possible_victim:
            victim_reason = (
                f"High starvation ({cap.starvation_loss_equiv_min:.1f} equiv. min, "
                f"{own_starved_ratio * 100:.1f}% of scheduled time) with weak utilization "
                f"({cap.utilization:.1f}%) and no growing upstream queue; likely constrained "
                "by upstream supply rather than internal capacity."
            )

        # Additive heuristic score (0-100)
        score = 0
        evidence_notes: list[str] = []
        stage_cap_val = (
            cap.effective_capacity
            if (all_eff_measured and cap.effective_capacity is not None)
            else cap.available_capacity
        )

        if stage_cap_val == lowest_cap:
            score += 40 if all_eff_measured else 25
            cap_label = "effective capacity" if all_eff_measured else "available capacity (partial)"
            evidence_notes.append(
                f"Lowest {cap_label} in line ({stage_cap_val:.2f} u/hr)."
            )

        if util_level == "strong" and cap.utilization is not None:
            score += 20
            evidence_notes.append(f"High utilization ({cap.utilization:.1f}% >= 90%).")
        elif util_level == "moderate" and cap.utilization is not None:
            score += 10
            evidence_notes.append(f"Moderate utilization ({cap.utilization:.1f}% in 80-90%).")

        if has_growing_queue and trend_slope is not None:
            score += 20
            evidence_notes.append(
                f"Growing WIP queue before stage (+{trend_slope:.2f} units/shift, r={trend_corr:.2f})."
            )

        if has_upstream_blocking and stages_sorted[idx - 1].blocking_loss_equiv_min is not None:
            score += 10
            evidence_notes.append(
                f"Upstream stage '{stages_sorted[idx - 1].stage}' shows blocking "
                f"({stages_sorted[idx - 1].blocking_loss_equiv_min:.1f} equiv. min)."
            )

        if has_downstream_starvation and stages_sorted[idx + 1].starvation_loss_equiv_min is not None:
            score += 10
            evidence_notes.append(
                f"Downstream stage '{stages_sorted[idx + 1].stage}' shows starvation "
                f"({stages_sorted[idx + 1].starvation_loss_equiv_min:.1f} equiv. min)."
            )

        stage_results.append(
            StageDetection(
                stage=cap.stage,
                stage_order=cap.stage_order,
                effective_capacity=cap.effective_capacity,
                available_capacity=cap.available_capacity,
                good_throughput=cap.good_throughput,
                utilization=cap.utilization,
                utilization_evidence=util_level,
                total_starvation_equiv_min=cap.starvation_loss_equiv_min,
                total_blocking_equiv_min=cap.blocking_loss_equiv_min,
                avg_queue_end=cap.avg_queue_end,
                queue_trend_direction=trend_dir,
                queue_trend_slope=trend_slope,
                queue_trend_significant=trend_sig,
                has_upstream_blocking=has_upstream_blocking,
                has_downstream_starvation=has_downstream_starvation,
                is_possible_victim=is_possible_victim,
                victim_reason=victim_reason,
                score=score,
                evidence_notes=evidence_notes,
            )
        )

    possible_victims = [s for s in stage_results if s.is_possible_victim]

    # Candidate selection: start from lowest capacity, but downgrade
    # a victim stage if a non-victim stage has stronger operational constraint evidence.
    def _cap_key(s: StageDetection) -> float:
        return (
            s.effective_capacity
            if (all_eff_measured and s.effective_capacity is not None)
            else s.available_capacity
        )

    by_capacity = sorted(stage_results, key=lambda s: (_cap_key(s), -s.score))
    initial_candidate = by_capacity[0]
    selected = initial_candidate
    selection_reasons: list[str] = []

    if initial_candidate.is_possible_victim:
        non_victims = [s for s in stage_results if not s.is_possible_victim]
        strong_non_victims = [
            s
            for s in non_victims
            if s.score >= 30
            or (s.utilization is not None and s.utilization >= MODERATE_UTILIZATION_PCT)
        ]
        if strong_non_victims:
            selected = sorted(
                strong_non_victims,
                key=lambda s: (-s.score, _cap_key(s)),
            )[0]
            util_str = f"{selected.utilization:.1f}%" if selected.utilization is not None else "unavailable"
            selection_reasons.append(
                f"'{initial_candidate.stage}' had the lowest capacity "
                f"({_cap_key(initial_candidate):.2f} u/hr) but was flagged as a "
                "possible victim stage due to high starvation and weak utilization."
            )
            selection_reasons.append(
                f"Selected '{selected.stage}' instead based on stronger operational "
                f"constraint evidence (score {selected.score}/100, utilization {util_str})."
            )
            warnings.append(
                f"Lowest-capacity stage '{initial_candidate.stage}' was downgraded as a "
                f"possible victim stage in favor of '{selected.stage}'."
            )
        else:
            selection_reasons.append(
                f"'{initial_candidate.stage}' has the lowest capacity "
                f"({_cap_key(initial_candidate):.2f} u/hr) but is flagged as a "
                "possible victim stage, and no other stage shows strong constraint evidence."
            )
            warnings.append(
                "Insufficient or conflicting evidence: the lowest-capacity stage appears "
                "starved without a clearly constrained alternative stage."
            )
    else:
        cap_desc = "effective capacity" if all_eff_measured else "available capacity (partial)"
        selection_reasons.append(
            f"'{selected.stage}' has the lowest {cap_desc} in the line "
            f"({_cap_key(selected):.2f} u/hr)."
        )
        if selected.evidence_notes:
            selection_reasons.extend(selected.evidence_notes[1:])

    # Evaluate whether evidence is sufficient for a confident call
    non_capacity_evidence = selected.score - (
        (40 if all_eff_measured else 25) if _cap_key(selected) == lowest_cap else 0
    )
    has_sufficient_evidence = (
        all_eff_measured
        and not selected.is_possible_victim
        and selected.score >= 50
        and non_capacity_evidence >= 10
    )
    if not has_sufficient_evidence and not any("Insufficient" in w for w in warnings):
        warnings.append(
            f"Limited confidence for '{selected.stage}' (score {selected.score}/100): "
            "operational evidence is incomplete or weak."
        )

    # Secondary constraints: non-victim stages within 10% of primary capacity
    selected_cap_val = _cap_key(selected)
    cap_threshold = selected_cap_val * (1.0 + SECONDARY_CONSTRAINT_TOLERANCE)
    secondary_constraints: list[SecondaryConstraint] = []
    if all_eff_measured:
        for s in sorted(stage_results, key=_cap_key):
            if s.stage == selected.stage or s.is_possible_victim:
                continue
            s_cap = _cap_key(s)
            if selected_cap_val > 0 and selected_cap_val <= s_cap <= cap_threshold:
                pct_above = (s_cap - selected_cap_val) / selected_cap_val * 100.0
                secondary_constraints.append(
                    SecondaryConstraint(
                        stage=s.stage,
                        stage_order=s.stage_order,
                        effective_capacity=s_cap,
                        pct_above_primary=pct_above,
                        utilization=s.utilization if s.utilization is not None else 0.0,
                    )
                )

    near_ties = [sc.stage for sc in secondary_constraints if sc.pct_above_primary <= NEAR_TIE_CAPACITY_PCT]
    if near_ties:
        warnings.append(
            f"Near-tie capacity detected: '{selected.stage}' and {near_ties} are within "
            f"{NEAR_TIE_CAPACITY_PCT:.0f}% effective capacity; finding downgraded from Confirmed to Likely."
        )

    if not all_eff_measured:
        finding_tier = "Insufficient Evidence" if selected.score < 50 else "Likely"
    elif not has_sufficient_evidence:
        finding_tier = "Insufficient Evidence"
    elif near_ties:
        finding_tier = "Likely"
    elif selected.score >= 75:
        finding_tier = "Confirmed"
    else:
        finding_tier = "Likely"

    return BottleneckResult(
        primary_bottleneck=selected.stage,
        effective_capacity=selected.effective_capacity,
        utilization=selected.utilization,
        confidence_score=selected.score,
        confidence_label=_confidence_label(selected.score),
        has_sufficient_evidence=has_sufficient_evidence,
        supporting_evidence=list(selected.evidence_notes),
        selection_reasons=selection_reasons,
        possible_victim_stages=possible_victims,
        secondary_constraints=secondary_constraints,
        stage_results=stage_results,
        warnings=warnings,
        finding_tier=finding_tier,
        capacity_basis=capacity_basis,
    )
