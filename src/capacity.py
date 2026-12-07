"""Capacity calculation engine for Bottleneck Doctor (Phase 2).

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
- Demand is intentionally NOT hardcoded or used here; structural capacity vs.
  demand analysis belongs to later phases.
- Bottleneck identification, root-cause diagnosis, recommendations, and what-if
  simulations are intentionally excluded from this module.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from src.schema import validate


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
    performance: float
    quality: float
    effective_capacity: float
    gross_throughput: float
    good_throughput: float
    utilization: float
    total_scheduled_hours: float
    total_units_processed: int
    total_defects: int
    good_units: int
    avg_production_per_shift: float
    downtime_loss: float
    speed_loss: float
    quality_loss: float
    total_loss: float
    total_downtime_min: float
    starvation_loss_equiv_min: float
    blocking_loss_equiv_min: float
    avg_queue_end: float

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

    # Machines and rated rate: use direct value if consistent across shifts,
    # otherwise use a scheduled-minutes-weighted average and record a warning.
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

    # Shift-level A, P, Q, rated capacity, effective capacity, and losses
    shift_rated_cap = machines_series * rate_series
    shift_avail = ((scheduled_min - downtime_min) / scheduled_min).clip(0.0, 1.0)
    shift_perf = (stage_df["std_cycle_sec"] / stage_df["actual_cycle_sec"]).clip(upper=1.0)

    units_series = stage_df["units_processed"].astype(float)
    defects_series = stage_df["defects"].astype(float)
    shift_qual = pd.Series(
        np.where(units_series > 0.0, (units_series - defects_series) / units_series, 1.0),
        index=stage_df.index,
        dtype=float,
    )

    shift_eff_cap = shift_rated_cap * shift_avail * shift_perf * shift_qual
    shift_downtime_loss = shift_rated_cap * (1.0 - shift_avail)
    shift_speed_loss = shift_rated_cap * shift_avail * (1.0 - shift_perf)
    shift_quality_loss = shift_rated_cap * shift_avail * shift_perf * (1.0 - shift_qual)

    # Period-level weighted capacity and loss metrics (weighted by shift scheduled hours)
    rated_capacity = float((shift_rated_cap * scheduled_hours).sum() / total_scheduled_hours)
    effective_capacity = float((shift_eff_cap * scheduled_hours).sum() / total_scheduled_hours)
    downtime_loss = float((shift_downtime_loss * scheduled_hours).sum() / total_scheduled_hours)
    speed_loss = float((shift_speed_loss * scheduled_hours).sum() / total_scheduled_hours)
    quality_loss = float((shift_quality_loss * scheduled_hours).sum() / total_scheduled_hours)
    total_loss = rated_capacity - effective_capacity

    # Period-level summary A, P, Q factors
    availability = float(max(0.0, min(1.0, (total_scheduled_min - total_downtime_min) / total_scheduled_min)))

    theoretical_shift_cap = shift_rated_cap * scheduled_hours
    total_theoretical_cap = float(theoretical_shift_cap.sum())
    if total_theoretical_cap > 0.0:
        performance = float((theoretical_shift_cap * shift_perf).sum() / total_theoretical_cap)
    else:
        performance = 0.0

    total_units = int(stage_df["units_processed"].sum())
    total_defects = int(stage_df["defects"].sum())
    good_units = total_units - total_defects
    if total_units > 0:
        quality = float(good_units / total_units)
    else:
        quality = 1.0
        warnings.append(
            f"Stage '{stage_name}' processed 0 total units; quality defaulted to 1.0."
        )

    # Throughput and Utilization (Utilization uses Good Throughput to match Effective Capacity)
    gross_throughput = float(total_units / total_scheduled_hours)
    good_throughput = float(good_units / total_scheduled_hours)
    avg_production_per_shift = float(total_units / shift_count)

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

    # Starvation & Blocking (capacity-equivalent lost minutes, aggregated separately)
    starvation_loss_equiv_min = float(stage_df["starved_min"].sum())
    blocking_loss_equiv_min = float(stage_df["blocked_min"].sum())
    avg_queue_end = float(stage_df["queue_end"].mean())

    return StageCapacity(
        stage=stage_name,
        stage_order=stage_order,
        shift_count=shift_count,
        machines=machines,
        rated_rate=rated_rate,
        rated_capacity=rated_capacity,
        availability=availability,
        performance=performance,
        quality=quality,
        effective_capacity=effective_capacity,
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


def calculate_capacity(df: pd.DataFrame) -> LineCapacityResult:
    """Validate production data and compute capacity metrics for each stage.

    Parameters
    ----------
    df:
        Production DataFrame matching the Phase 1 schema. Validation is
        delegated to ``src.schema.validate``; invalid data raises
        ``DataValidationError``.
    """
    clean_df = validate(df).raise_if_invalid()
    warnings: list[str] = []

    stage_groups = sorted(
        clean_df.groupby("stage_order", sort=True),
        key=lambda item: int(item[0]),
    )
    stages = [_compute_stage_capacity(group, warnings) for _, group in stage_groups]

    shift_count = int(clean_df[["shift_date", "shift_id"]].drop_duplicates().shape[0])
    total_scheduled_hours = float(
        clean_df.groupby(["shift_date", "shift_id"])["scheduled_min"].mean().sum() / 60.0
    )

    return LineCapacityResult(
        stages=stages,
        shift_count=shift_count,
        total_scheduled_hours=total_scheduled_hours,
        warnings=warnings,
    )
