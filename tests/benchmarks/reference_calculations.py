"""Independent reference implementation of manufacturing capacity & loss formulas.

IMPORTANT: This module intentionally does NOT import any code from ``src/``.
Every metric is computed directly from first-principles manufacturing formulas
for independent verification of Bottleneck Doctor.

Formulas & Units
----------------
For each shift k of a stage:
- scheduled_hours_k = scheduled_min_k / 60.0                          [hours]
- rated_capacity_k  = machines_k * rated_rate_k                       [units/hr]
- theoretical_cap_k = rated_capacity_k * scheduled_hours_k            [units]
- availability_k    = (scheduled_min_k - downtime_min_k) / scheduled_min_k  [0..1]
- performance_k     = min(std_cycle_sec_k / actual_cycle_sec_k, 1.0)  [0..1]
- quality_k         = (units_processed_k - defects_k) / units_processed_k   [0..1]
- effective_cap_k   = rated_capacity_k * availability_k * performance_k * quality_k [units/hr]
- downtime_loss_k   = rated_capacity_k * (1 - availability_k)         [units/hr]
- speed_loss_k      = rated_capacity_k * availability_k * (1 - performance_k) [units/hr]
- quality_loss_k    = rated_capacity_k * availability_k * performance_k * (1 - quality_k) [units/hr]

Period aggregation across shifts k = 1..M:
- rated_capacity    = sum(rated_capacity_k * scheduled_hours_k) / sum(scheduled_hours_k)
- availability      = (sum(scheduled_min_k) - sum(downtime_min_k)) / sum(scheduled_min_k)
- performance       = sum(theoretical_cap_k * performance_k) / sum(theoretical_cap_k)
- quality           = (sum(units_processed_k) - sum(defects_k)) / sum(units_processed_k)
- effective_capacity = sum(effective_cap_k * scheduled_hours_k) / sum(scheduled_hours_k)
- gross_throughput  = sum(units_processed_k) / sum(scheduled_hours_k) [units/hr]
- good_throughput   = sum(units_processed_k - defects_k) / sum(scheduled_hours_k) [units/hr]
- utilization       = (good_throughput / effective_capacity) * 100.0  [%]
- downtime_loss     = sum(downtime_loss_k * scheduled_hours_k) / sum(scheduled_hours_k)
- speed_loss        = sum(speed_loss_k * scheduled_hours_k) / sum(scheduled_hours_k)
- quality_loss      = sum(quality_loss_k * scheduled_hours_k) / sum(scheduled_hours_k)
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class ReferenceStageMetrics:
    """Independently calculated stage metrics for benchmark comparison."""

    stage: str
    rated_capacity: float
    availability: float
    performance: float | None
    quality: float | None
    effective_capacity: float | None
    gross_throughput: float
    good_throughput: float | None
    utilization: float | None
    downtime_loss: float
    speed_loss: float | None
    quality_loss: float | None


def compute_reference_stage_metrics(
    rows: list[dict],
    stage_name: str,
    *,
    has_cycle_times: bool = True,
    has_defects: bool = True,
) -> ReferenceStageMetrics:
    """Compute independent reference metrics for one stage from raw shift rows."""
    stage_rows = [r for r in rows if r["stage"] == stage_name]
    if not stage_rows:
        raise ValueError(f"No rows found for stage '{stage_name}'.")

    total_sched_min = sum(float(r["scheduled_min"]) for r in stage_rows)
    total_sched_hr = total_sched_min / 60.0
    total_down_min = sum(float(r["downtime_min"]) for r in stage_rows)
    total_units = sum(int(r["units_processed"]) for r in stage_rows)

    weighted_rated_sum = 0.0
    weighted_eff_sum = 0.0
    weighted_down_loss_sum = 0.0
    weighted_speed_loss_sum = 0.0
    weighted_qual_loss_sum = 0.0
    weighted_perf_num = 0.0
    weighted_perf_den = 0.0

    for r in stage_rows:
        sched_min = float(r["scheduled_min"])
        sched_hr = sched_min / 60.0
        rated_cap = float(r["machines"]) * float(r["rated_rate"])
        theo_units = rated_cap * sched_hr
        avail = max(0.0, min(1.0, (sched_min - float(r["downtime_min"])) / sched_min))

        if has_cycle_times:
            perf = min(float(r["std_cycle_sec"]) / float(r["actual_cycle_sec"]), 1.0)
        else:
            perf = 1.0

        units = int(r["units_processed"])
        if has_defects:
            defects = int(r["defects"])
            qual = (units - defects) / units if units > 0 else 1.0
        else:
            qual = 1.0

        weighted_rated_sum += rated_cap * sched_hr
        weighted_down_loss_sum += rated_cap * (1.0 - avail) * sched_hr
        weighted_speed_loss_sum += rated_cap * avail * (1.0 - perf) * sched_hr
        weighted_qual_loss_sum += rated_cap * avail * perf * (1.0 - qual) * sched_hr
        weighted_eff_sum += (rated_cap * avail * perf * qual) * sched_hr

        if has_cycle_times:
            weighted_perf_num += theo_units * perf
            weighted_perf_den += theo_units

    rated_capacity = weighted_rated_sum / total_sched_hr
    availability = (total_sched_min - total_down_min) / total_sched_min
    downtime_loss = weighted_down_loss_sum / total_sched_hr
    gross_throughput = total_units / total_sched_hr

    performance = (weighted_perf_num / weighted_perf_den) if has_cycle_times else None
    speed_loss = (weighted_speed_loss_sum / total_sched_hr) if has_cycle_times else None

    if has_defects:
        total_defects = sum(int(r["defects"]) for r in stage_rows)
        good_units = total_units - total_defects
        quality: float | None = (good_units / total_units) if total_units > 0 else 1.0
        good_throughput: float | None = good_units / total_sched_hr
    else:
        quality = None
        good_throughput = None

    if has_cycle_times and has_defects:
        effective_capacity: float | None = weighted_eff_sum / total_sched_hr
        quality_loss: float | None = weighted_qual_loss_sum / total_sched_hr
        utilization: float | None = (
            (good_throughput / effective_capacity) * 100.0
            if (effective_capacity > 0 and good_throughput is not None)
            else 0.0
        )
    else:
        effective_capacity = None
        quality_loss = None
        utilization = None

    return ReferenceStageMetrics(
        stage=stage_name,
        rated_capacity=rated_capacity,
        availability=availability,
        performance=performance,
        quality=quality,
        effective_capacity=effective_capacity,
        gross_throughput=gross_throughput,
        good_throughput=good_throughput,
        utilization=utilization,
        downtime_loss=downtime_loss,
        speed_loss=speed_loss,
        quality_loss=quality_loss,
    )


def compute_reference_line(
    df: pd.DataFrame,
    *,
    has_cycle_times: bool = True,
    has_defects: bool = True,
) -> dict[str, ReferenceStageMetrics]:
    """Compute independent reference metrics for every stage in ``df``."""
    rows = df.to_dict(orient="records")
    stages = list(dict.fromkeys(r["stage"] for r in rows))
    return {
        stage: compute_reference_stage_metrics(
            rows,
            stage,
            has_cycle_times=has_cycle_times,
            has_defects=has_defects,
        )
        for stage in stages
    }
