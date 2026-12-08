"""Capacity calculation engine for Bottleneck Doctor (Phase 2 + P7.4 partial-signal support).

Computes stage-level theoretical capacity, OEE-style efficiency factors
(Availability, Performance, Quality), shift-weighted effective capacity,
gross and good throughput, good-throughput utilization, and production loss
breakdown from validated shift-level data.

Important semantic notes:
- ``starved_min`` and ``blocked_min`` in the input data represent
  *capacity-equivalent lost minutes* from the P1 flow model, not necessarily
  elapsed wall-clock idle minutes. They are aggregated separately as
  ``starvation_loss_equiv_min`` and ``blocking_loss_equiv_min`` and are NEVER
  included in Availability or Downtime Loss.
- When optional columns (cycle times, defects, starvation, blocking, queue_end)
  are absent in ``DataProfile``, their dependent metrics are marked ``None``
  (unavailable) rather than silently treated as zero or 100%.
- Demand is intentionally NOT hardcoded or used here; structural capacity vs.
  demand analysis belongs to later phases.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from src.schema import DataProfile, infer_profile, validate


@dataclass(frozen=True)
class StageCapacity:
    """Aggregated capacity and operational metrics for a single production stage."""

    stage: str
    stage_order: int
    shift_count: int
    machines: float
    rated_rate: float
    rated_capacity: float
    availability: float
    available_capacity: float
    performance: float | None
    quality: float | None
    effective_capacity: float | None
    effective_capacity_measured: bool
    gross_throughput: float
    good_throughput: float | None
    utilization: float | None
    total_scheduled_hours: float
    total_units_processed: int
    total_defects: int | None
    good_units: int | None
    avg_production_per_shift: float
    downtime_loss: float
    speed_loss: float | None
    quality_loss: float | None
    total_loss: float | None
    total_downtime_min: float
    starvation_loss_equiv_min: float | None
    blocking_loss_equiv_min: float | None
    avg_queue_end: float | None

    def to_dict(self) -> dict[str, object]:
        """Return metrics as a plain dictionary."""
        return asdict(self)


@dataclass
class LineCapacityResult:
    """Structured capacity calculation output for all stages in a production line."""

    stages: list[StageCapacity]
    shift_count: int
    total_scheduled_hours: float
    warnings: list[str] = field(default_factory=list)
    profile: DataProfile | None = None

    def to_dataframe(self) -> pd.DataFrame:
        """Convert stage-level metrics into a DataFrame ordered by stage_order."""
        return pd.DataFrame([s.to_dict() for s in self.stages])

    def get_stage(self, stage_name: str) -> StageCapacity | None:
        """Return metrics for a stage by name (case-insensitive), or None."""
        target = stage_name.strip().lower()
        for stage in self.stages:
            if stage.stage.lower() == target:
                return stage
        return None


def _compute_stage_capacity(
    stage_df: pd.DataFrame,
    profile: DataProfile,
    warnings: list[str],
) -> StageCapacity:
    """Compute aggregated capacity metrics for one production stage."""
    stage_name = str(stage_df["stage"].iloc[0])
    stage_order = int(stage_df["stage_order"].iloc[0])
    shift_count = len(stage_df)

    scheduled_min = stage_df["scheduled_min"].astype(float)
    scheduled_hours = scheduled_min / 60.0
    total_scheduled_min = float(scheduled_min.sum())
    total_scheduled_hours = total_scheduled_min / 60.0

    downtime_min = stage_df["downtime_min"].astype(float)
    total_downtime_min = float(downtime_min.sum())

    machines_series = stage_df["machines"].astype(float)
    rate_series = stage_df["rated_rate"].astype(float)

    if machines_series.nunique() == 1:
        machines = float(machines_series.iloc[0])
    else:
        machines = float((machines_series * scheduled_min).sum() / total_scheduled_min)
        warnings.append(
            f"Stage '{stage_name}' has varying machine counts across shifts; "
            f"using scheduled-minutes-weighted average ({machines:.2f})."
        )

    if rate_series.nunique() == 1:
        rated_rate = float(rate_series.iloc[0])
    else:
        rated_rate = float((rate_series * scheduled_min).sum() / total_scheduled_min)
        warnings.append(
            f"Stage '{stage_name}' has varying rated_rate across shifts; "
            f"using scheduled-minutes-weighted average ({rated_rate:.2f} units/hr)."
        )

    shift_rated_cap = machines_series * rate_series
    shift_avail = ((scheduled_min - downtime_min) / scheduled_min).clip(0.0, 1.0)

    if profile.has_cycle_times:
        shift_perf = (stage_df["std_cycle_sec"] / stage_df["actual_cycle_sec"]).clip(upper=1.0)
    else:
        shift_perf = pd.Series(1.0, index=stage_df.index, dtype=float)

    units_series = stage_df["units_processed"].astype(float)
    if profile.has_defects:
        defects_series = stage_df["defects"].astype(float)
        shift_qual = pd.Series(
            np.where(units_series > 0.0, (units_series - defects_series) / units_series, 1.0),
            index=stage_df.index,
            dtype=float,
        )
    else:
        shift_qual = pd.Series(1.0, index=stage_df.index, dtype=float)

    shift_eff_cap = shift_rated_cap * shift_avail * shift_perf * shift_qual
    shift_avail_cap = shift_rated_cap * shift_avail
    shift_downtime_loss = shift_rated_cap * (1.0 - shift_avail)
    shift_speed_loss = shift_rated_cap * shift_avail * (1.0 - shift_perf)
    shift_quality_loss = shift_rated_cap * shift_avail * shift_perf * (1.0 - shift_qual)

    rated_capacity = float((shift_rated_cap * scheduled_hours).sum() / total_scheduled_hours)
    available_capacity = float((shift_avail_cap * scheduled_hours).sum() / total_scheduled_hours)
    downtime_loss = float((shift_downtime_loss * scheduled_hours).sum() / total_scheduled_hours)
    speed_loss: float | None = (
        float((shift_speed_loss * scheduled_hours).sum() / total_scheduled_hours)
        if profile.has_cycle_times
        else None
    )
    quality_loss: float | None = (
        float((shift_quality_loss * scheduled_hours).sum() / total_scheduled_hours)
        if (profile.has_defects and profile.has_cycle_times)
        else None
    )

    effective_capacity_measured = profile.has_cycle_times and profile.has_defects
    if effective_capacity_measured:
        effective_capacity: float | None = float(
            (shift_eff_cap * scheduled_hours).sum() / total_scheduled_hours
        )
        total_loss: float | None = rated_capacity - effective_capacity
    else:
        effective_capacity = None
        total_loss = None

    availability = float(
        max(0.0, min(1.0, (total_scheduled_min - total_downtime_min) / total_scheduled_min))
    )

    performance: float | None = None
    if profile.has_cycle_times:
        theoretical_shift_cap = shift_rated_cap * scheduled_hours
        total_theoretical_cap = float(theoretical_shift_cap.sum())
        if total_theoretical_cap > 0.0:
            performance = float((theoretical_shift_cap * shift_perf).sum() / total_theoretical_cap)
        else:
            performance = 0.0

    total_units = int(stage_df["units_processed"].sum())
    gross_throughput = float(total_units / total_scheduled_hours)
    avg_production_per_shift = float(total_units / shift_count)

    total_defects: int | None = None
    good_units: int | None = None
    quality: float | None = None
    good_throughput: float | None = None

    if profile.has_defects:
        total_defects = int(stage_df["defects"].sum())
        good_units = total_units - total_defects
        if total_units > 0:
            quality = float(good_units / total_units)
        else:
            quality = 1.0
            warnings.append(
                f"Stage '{stage_name}' processed 0 total units; quality defaulted to 1.0."
            )
        good_throughput = float(good_units / total_scheduled_hours)

    utilization: float | None = None
    if effective_capacity is not None and good_throughput is not None:
        if effective_capacity > 0.0:
            utilization = float((good_throughput / effective_capacity) * 100.0)
            if utilization > 100.0:
                warnings.append(
                    f"Stage '{stage_name}' utilization is {utilization:.1f}% (>100%), "
                    "which may reflect cycle-time or aggregation differences."
                )
        else:
            utilization = 0.0
            if total_units > 0:
                warnings.append(
                    f"Stage '{stage_name}' has zero effective capacity despite processing "
                    f"{total_units} units; utilization set to 0.0%."
                )

    starvation_loss_equiv_min = (
        float(stage_df["starved_min"].sum()) if profile.has_starvation else None
    )
    blocking_loss_equiv_min = (
        float(stage_df["blocked_min"].sum()) if profile.has_blocking else None
    )
    avg_queue_end = (
        float(stage_df["queue_end"].mean()) if profile.has_queue_end else None
    )

    return StageCapacity(
        stage=stage_name,
        stage_order=stage_order,
        shift_count=shift_count,
        machines=machines,
        rated_rate=rated_rate,
        rated_capacity=rated_capacity,
        availability=availability,
        available_capacity=available_capacity,
        performance=performance,
        quality=quality,
        effective_capacity=effective_capacity,
        effective_capacity_measured=effective_capacity_measured,
        gross_throughput=gross_throughput,
        good_throughput=good_throughput,
        utilization=utilization,
        total_scheduled_hours=total_scheduled_hours,
        total_units_processed=total_units,
        total_defects=total_defects,
        good_units=good_units,
        avg_production_per_shift=avg_production_per_shift,
        downtime_loss=downtime_loss,
        speed_loss=speed_loss,
        quality_loss=quality_loss,
        total_loss=total_loss,
        total_downtime_min=total_downtime_min,
        starvation_loss_equiv_min=starvation_loss_equiv_min,
        blocking_loss_equiv_min=blocking_loss_equiv_min,
        avg_queue_end=avg_queue_end,
    )


def calculate_capacity(
    df: pd.DataFrame,
    *,
    validated: bool = False,
    profile: DataProfile | None = None,
) -> LineCapacityResult:
    """Validate production data and compute capacity metrics for each stage."""
    if validated:
        clean_df = df
        resolved_profile = profile or infer_profile(clean_df)
    else:
        val_res = validate(df)
        clean_df = val_res.raise_if_invalid()
        assert val_res.profile is not None
        resolved_profile = val_res.profile
    profile = resolved_profile

    warnings: list[str] = []
    if not profile.has_cycle_times:
        warnings.append(
            "Cycle-time columns are unavailable; Performance, Speed Loss, and Quality Loss "
            "(which depends on Performance) are marked unavailable."
        )
    if not profile.has_defects:
        warnings.append(
            "Defects column is unavailable; Quality, Good Throughput, and Quality Loss are marked unavailable."
        )
    if not (profile.has_cycle_times and profile.has_defects):
        warnings.append(
            "Full Effective Capacity, Utilization, and Total Loss are unavailable without both "
            "cycle-time and defect measurements; Available Capacity (Rated x Availability) is "
            "provided as a partial capacity reference."
        )

    stage_groups = sorted(
        clean_df.groupby("stage_order", sort=True),
        key=lambda item: int(item[0]),
    )
    stages = [_compute_stage_capacity(group, profile, warnings) for _, group in stage_groups]

    shift_count = int(clean_df[["shift_date", "shift_id"]].drop_duplicates().shape[0])
    total_scheduled_hours = float(
        clean_df.groupby(["shift_date", "shift_id"])["scheduled_min"].mean().sum() / 60.0
    )

    return LineCapacityResult(
        stages=stages,
        shift_count=shift_count,
        total_scheduled_hours=total_scheduled_hours,
        warnings=warnings,
        profile=profile,
    )
