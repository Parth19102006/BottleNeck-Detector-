"""What-if simulation engine for Bottleneck Doctor (Phase 6.1).

Applies an explicit, configurable intervention assumption to a recommended fix,
recalculates stage-level and line-wide capacities using ``src/capacity.py``,
re-runs bottleneck detection using ``src/detection.py``, and distinguishes
the mathematical capacity constraint from the diagnosed bottleneck.

Important notes:
- Strictly simulation logic: NO ROI, revenue, cost, or payback calculations.
- Does NOT modify the input DataFrame.
- Preserves historical observed throughput separately from simulated effective
  capacity and capacity-based upper-bound throughput estimates.
- Does NOT claim that a capacity gain automatically translates into an
  identical real-world production gain.
- Starvation and blocking reductions modify ``starved_min`` / ``blocked_min``
  only and are NEVER treated as availability or downtime improvements.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from src.capacity import LineCapacityResult, calculate_capacity
from src.detection import BottleneckResult, detect_bottleneck
from src.fixes import Recommendation
from src.schema import validate


@dataclass(frozen=True)
class SimulationAssumption:
    """Explicit, configurable assumption for simulating one intervention."""

    fix_id: str
    parameter_name: str
    value: float
    unit: str
    description: str


@dataclass(frozen=True)
class StageSimulation:
    """Before-and-after capacity and historical throughput context for one stage."""

    stage: str
    stage_order: int
    original_effective_capacity: float | None
    simulated_effective_capacity: float | None
    capacity_change: float | None
    original_available_capacity: float
    simulated_available_capacity: float
    historical_good_throughput: float | None
    original_utilization: float | None

    def to_dict(self) -> dict[str, object]:
        """Return stage simulation metrics as a plain dictionary."""
        return asdict(self)


@dataclass
class SimulationResult:
    """Structured output of a Phase 6.1 what-if simulation."""

    recommendation_title: str
    fix_id: str
    target_stage: str
    assumption: SimulationAssumption
    original_line_capacity: float | None
    simulated_line_capacity: float | None
    capacity_gain_units_hr: float | None
    original_available_capacity: float
    simulated_available_capacity: float
    historical_line_good_throughput: float | None
    demand_per_hr: float | None
    estimated_upper_bound_throughput: float | None
    estimated_upper_bound_gain: float | None
    estimated_pct_improvement: float | None
    original_capacity_constraint: str
    simulated_capacity_constraint: str
    capacity_constraint_shifted: bool
    original_diagnosed_bottleneck: str
    simulated_diagnosed_bottleneck: str
    diagnosed_bottleneck_shifted: bool
    secondary_constraints_after: list[str]
    stage_simulations: list[StageSimulation]
    warnings: list[str] = field(default_factory=list)

    def to_dataframe(self) -> pd.DataFrame:
        """Convert stage-level simulation comparisons into a DataFrame."""
        return pd.DataFrame([s.to_dict() for s in self.stage_simulations])


DEFAULT_ASSUMPTIONS: dict[str, SimulationAssumption] = {
    # Downtime
    "dt_preventive_maint": SimulationAssumption(
        fix_id="dt_preventive_maint",
        parameter_name="downtime_reduction_pct",
        value=40.0,
        unit="%",
        description="Assumed 40% reduction in downtime minutes at the target stage.",
    ),
    "dt_spare_parts": SimulationAssumption(
        fix_id="dt_spare_parts",
        parameter_name="downtime_reduction_pct",
        value=25.0,
        unit="%",
        description="Assumed 25% reduction in downtime minutes via faster spare-parts availability.",
    ),
    "dt_planned_breaks": SimulationAssumption(
        fix_id="dt_planned_breaks",
        parameter_name="downtime_reduction_pct",
        value=20.0,
        unit="%",
        description="Assumed 20% reduction in scheduled-time downtime by shifting maintenance to breaks.",
    ),
    # Slow Processing
    "sp_tooling_replace": SimulationAssumption(
        fix_id="sp_tooling_replace",
        parameter_name="cycle_time_reduction_pct",
        value=20.0,
        unit="%",
        description="Assumed 20% reduction in actual cycle time via tooling replacement.",
    ),
    "sp_tooling_recal": SimulationAssumption(
        fix_id="sp_tooling_recal",
        parameter_name="cycle_time_reduction_pct",
        value=12.0,
        unit="%",
        description="Assumed 12% reduction in actual cycle time via recalibration.",
    ),
    "sp_process_params": SimulationAssumption(
        fix_id="sp_process_params",
        parameter_name="cycle_time_reduction_pct",
        value=10.0,
        unit="%",
        description="Assumed 10% reduction in actual cycle time via parameter optimization.",
    ),
    "sp_operator_training": SimulationAssumption(
        fix_id="sp_operator_training",
        parameter_name="cycle_time_reduction_pct",
        value=8.0,
        unit="%",
        description="Assumed 8% reduction in actual cycle time via standardized work training.",
    ),
    # Quality Loss
    "ql_defect_investigation": SimulationAssumption(
        fix_id="ql_defect_investigation",
        parameter_name="defect_reduction_pct",
        value=50.0,
        unit="%",
        description="Assumed 50% reduction in rejected units at the target stage.",
    ),
    "ql_process_adjust": SimulationAssumption(
        fix_id="ql_process_adjust",
        parameter_name="defect_reduction_pct",
        value=35.0,
        unit="%",
        description="Assumed 35% reduction in rejected units via process parameter adjustment.",
    ),
    "ql_pre_inspection": SimulationAssumption(
        fix_id="ql_pre_inspection",
        parameter_name="pre_inspection_defect_reduction_pct",
        value=50.0,
        unit="%",
        description="Assumed 50% reduction in defects screened before the bottleneck without increasing physical processing rate.",
    ),
    # Structural Under-Capacity
    "uc_add_machine": SimulationAssumption(
        fix_id="uc_add_machine",
        parameter_name="additional_machines",
        value=1.0,
        unit="machines",
        description="Assumed addition of 1 parallel machine at the target stage.",
    ),
    "uc_extra_shift": SimulationAssumption(
        fix_id="uc_extra_shift",
        parameter_name="extra_scheduled_min_pct",
        value=25.0,
        unit="%",
        description="Assumed 25% increase in scheduled operating hours (increases available time, not hourly rate).",
    ),
    "uc_redistribute": SimulationAssumption(
        fix_id="uc_redistribute",
        parameter_name="workload_relief_pct",
        value=20.0,
        unit="%",
        description="Assumed 20% external workload offloading (not quantitatively modeled as faster internal machines).",
    ),
    # Starvation & Blocking
    "st_upstream_avail": SimulationAssumption(
        fix_id="st_upstream_avail",
        parameter_name="starvation_reduction_pct",
        value=40.0,
        unit="%",
        description="Assumed 40% reduction in starvation-equivalent lost minutes.",
    ),
    "st_upstream_sched": SimulationAssumption(
        fix_id="st_upstream_sched",
        parameter_name="starvation_reduction_pct",
        value=30.0,
        unit="%",
        description="Assumed 30% reduction in starvation-equivalent lost minutes via scheduling.",
    ),
    "st_buffer_policy": SimulationAssumption(
        fix_id="st_buffer_policy",
        parameter_name="starvation_reduction_pct",
        value=25.0,
        unit="%",
        description="Assumed 25% reduction in starvation-equivalent lost minutes via buffer policy.",
    ),
    "bl_downstream_cap": SimulationAssumption(
        fix_id="bl_downstream_cap",
        parameter_name="blocking_reduction_pct",
        value=40.0,
        unit="%",
        description="Assumed 40% reduction in blocking-equivalent lost minutes.",
    ),
    "bl_buffer_cap": SimulationAssumption(
        fix_id="bl_buffer_cap",
        parameter_name="blocking_reduction_pct",
        value=30.0,
        unit="%",
        description="Assumed 30% reduction in blocking-equivalent lost minutes via buffer expansion.",
    ),
    "bl_release_sched": SimulationAssumption(
        fix_id="bl_release_sched",
        parameter_name="blocking_reduction_pct",
        value=25.0,
        unit="%",
        description="Assumed 25% reduction in blocking-equivalent lost minutes via release pacing.",
    ),
}


def get_default_assumption(fix_id: str) -> SimulationAssumption:
    """Return the default ``SimulationAssumption`` for a catalog ``fix_id``."""
    if fix_id not in DEFAULT_ASSUMPTIONS:
        raise ValueError(f"No default simulation assumption registered for fix_id '{fix_id}'.")
    return DEFAULT_ASSUMPTIONS[fix_id]


def _validate_assumption(
    recommendation: Recommendation,
    assumption: SimulationAssumption,
) -> None:
    """Validate compatibility with the recommendation and physical bounds."""
    if assumption.fix_id != recommendation.fix_id:
        raise ValueError(
            f"Assumption fix_id '{assumption.fix_id}' does not match "
            f"recommendation fix_id '{recommendation.fix_id}'."
        )

    expected = DEFAULT_ASSUMPTIONS.get(recommendation.fix_id)
    if expected is not None and assumption.parameter_name != expected.parameter_name:
        raise ValueError(
            f"Assumption parameter '{assumption.parameter_name}' is incompatible with "
            f"'{recommendation.fix_id}' (expected '{expected.parameter_name}')."
        )

    val = assumption.value
    if not math.isfinite(val):
        raise ValueError("Simulation assumption value must be finite.")

    param = assumption.parameter_name
    if param in (
        "downtime_reduction_pct",
        "defect_reduction_pct",
        "pre_inspection_defect_reduction_pct",
        "starvation_reduction_pct",
        "blocking_reduction_pct",
    ):
        if val < 0.0 or val > 100.0:
            raise ValueError(f"{param} must be between 0 and 100 (got {val}).")
    elif param in ("cycle_time_reduction_pct", "workload_relief_pct"):
        if val < 0.0 or val >= 100.0:
            raise ValueError(f"{param} must be >= 0 and < 100 (got {val}).")
    elif param == "additional_machines":
        if val < 0.0 or not float(val).is_integer():
            raise ValueError(f"additional_machines must be a non-negative integer (got {val}).")
    elif param == "extra_scheduled_min_pct":
        if val < 0.0:
            raise ValueError(f"extra_scheduled_min_pct must be >= 0 (got {val}).")
    else:
        raise ValueError(f"Unsupported simulation parameter '{param}'.")


def _apply_intervention(
    sim_df: pd.DataFrame,
    stage_name: str,
    bottleneck_stage: str,
    assumption: SimulationAssumption,
    warnings: list[str],
) -> bool:
    """Apply the assumption to ``sim_df``; return True if upper-bound hourly output is supported."""
    param = assumption.parameter_name
    val = assumption.value

    if param in ("starvation_reduction_pct", "blocking_reduction_pct"):
        mask = sim_df["stage"] == bottleneck_stage
        col = "starved_min" if param == "starvation_reduction_pct" else "blocked_min"
        if not sim_df.loc[mask, col].isna().all():
            sim_df.loc[mask, col] = (sim_df.loc[mask, col] * (1.0 - val / 100.0)).clip(lower=0.0)
        warnings.append(
            f"Reducing {col} on '{bottleneck_stage}' may improve material flow, but its "
            "throughput benefit cannot be quantified using the current aggregate capacity model "
            "(does not alter machine availability or physical effective capacity); "
            "upper-bound throughput estimate is unavailable."
        )
        return False

    if param == "extra_scheduled_min_pct":
        warnings.append(
            "Adding operating hours increases total available production time rather than "
            "the hourly capacity rate (units/hr). Extending one stage's schedule alone does "
            "not establish line-wide total output gains; upper-bound throughput estimate is unavailable."
        )
        return False

    if param == "workload_relief_pct":
        warnings.append(
            "Outsourcing or workload redistribution transfers volume outside the internal stage "
            "rather than increasing internal machine speed. It is not quantitatively modeled "
            "in the current internal-stage schema; upper-bound throughput estimate is unavailable."
        )
        return False

    mask = sim_df["stage"] == stage_name
    if not mask.any():
        raise ValueError(f"Target stage '{stage_name}' not found in production DataFrame.")

    if param == "downtime_reduction_pct":
        sim_df.loc[mask, "downtime_min"] = (
            sim_df.loc[mask, "downtime_min"] * (1.0 - val / 100.0)
        ).clip(lower=0.0)

    if param == "cycle_time_reduction_pct":
        if sim_df.loc[mask, "actual_cycle_sec"].isna().all():
            warnings.append(
                f"actual_cycle_sec is unavailable for '{stage_name}'; cycle-time simulation skipped."
            )
            return False
        sim_df.loc[mask, "actual_cycle_sec"] = (
            sim_df.loc[mask, "actual_cycle_sec"] * (1.0 - val / 100.0)
        ).clip(lower=0.1)

    elif param in ("defect_reduction_pct", "pre_inspection_defect_reduction_pct"):
        if sim_df.loc[mask, "defects"].isna().all():
            warnings.append(
                f"defects is unavailable for '{stage_name}'; quality simulation skipped."
            )
            return False
        new_defects = np.rint(sim_df.loc[mask, "defects"] * (1.0 - val / 100.0)).astype(int)
        sim_df.loc[mask, "defects"] = np.clip(
            new_defects, 0, sim_df.loc[mask, "units_processed"].astype(int)
        )
        if param == "pre_inspection_defect_reduction_pct":
            warnings.append(
                "Pre-bottleneck inspection reduces defects reaching/exiting the stage "
                "without increasing physical machine processing rate."
            )

    elif param == "additional_machines":
        sim_df.loc[mask, "machines"] = sim_df.loc[mask, "machines"].astype(int) + int(val)

    return True


def simulate_fix(
    df: pd.DataFrame,
    capacity_result: LineCapacityResult,
    detection_result: BottleneckResult,
    recommendation: Recommendation,
    assumption: SimulationAssumption | None = None,
    demand_per_hr: float | None = None,
    *,
    validated: bool = False,
) -> SimulationResult:
    """Simulate applying a Phase 5 recommendation and recalculate line capacity.

    Parameters
    ----------
    df:
        Original validated production DataFrame (never mutated).
    capacity_result:
        Baseline ``LineCapacityResult`` from ``src/capacity.py``.
    detection_result:
        Baseline ``BottleneckResult`` from ``src/detection.py``.
    recommendation:
        Selected ``Recommendation`` from ``src/fixes.py``.
    assumption:
        Optional custom ``SimulationAssumption``; defaults to
        ``DEFAULT_ASSUMPTIONS[recommendation.fix_id]``.
    demand_per_hr:
        Optional production demand (units/hr) used to cap capacity-based
        upper-bound throughput estimates.
    validated:
        When ``True``, skips redundant ``validate(df)`` on entry.
    """
    clean_df = df if validated else validate(df).raise_if_invalid()
    if capacity_result is None or not capacity_result.stages:
        raise ValueError("capacity_result must contain at least one StageCapacity.")
    if detection_result is None or not detection_result.primary_bottleneck:
        raise ValueError("detection_result must specify a primary_bottleneck.")
    if demand_per_hr is not None and (
        not math.isfinite(demand_per_hr) or demand_per_hr <= 0.0
    ):
        raise ValueError("demand_per_hr must be a finite positive number when provided.")

    chosen_assumption = assumption or get_default_assumption(recommendation.fix_id)
    _validate_assumption(recommendation, chosen_assumption)

    sim_df = clean_df.copy(deep=True)
    warnings: list[str] = []

    target_for_edit = recommendation.target_stage
    if target_for_edit not in set(clean_df["stage"].astype(str)):
        target_for_edit = detection_result.primary_bottleneck

    hourly_estimate_supported = _apply_intervention(
        sim_df,
        stage_name=target_for_edit,
        bottleneck_stage=detection_result.primary_bottleneck,
        assumption=chosen_assumption,
        warnings=warnings,
    )

    sim_cap = calculate_capacity(sim_df, validated=True, profile=capacity_result.profile)
    sim_det = detect_bottleneck(sim_df, sim_cap, validated=True)

    orig_stages = sorted(capacity_result.stages, key=lambda s: s.stage_order)
    sim_stages = sorted(sim_cap.stages, key=lambda s: s.stage_order)

    orig_avail_constraint = min(orig_stages, key=lambda s: s.available_capacity)
    sim_avail_constraint = min(sim_stages, key=lambda s: s.available_capacity)
    orig_avail_cap = orig_avail_constraint.available_capacity
    sim_avail_cap = sim_avail_constraint.available_capacity

    all_eff_measured = all(
        o.effective_capacity is not None and s.effective_capacity is not None
        for o, s in zip(orig_stages, sim_stages)
    )

    historical_good_tp = orig_stages[-1].good_throughput
    est_ub_tp: float | None = None
    est_ub_gain: float | None = None
    est_pct_imp: float | None = None

    if all_eff_measured:
        orig_constraint_stage = min(orig_stages, key=lambda s: s.effective_capacity or 0.0)
        sim_constraint_stage = min(sim_stages, key=lambda s: s.effective_capacity or 0.0)
        orig_line_cap: float | None = orig_constraint_stage.effective_capacity
        sim_line_cap: float | None = sim_constraint_stage.effective_capacity
        assert orig_line_cap is not None and sim_line_cap is not None
        capacity_gain: float | None = sim_line_cap - orig_line_cap

        if hourly_estimate_supported:
            if demand_per_hr is not None:
                orig_achievable = min(orig_line_cap, demand_per_hr)
                est_ub_tp = min(sim_line_cap, demand_per_hr)
                est_ub_gain = est_ub_tp - orig_achievable
                est_pct_imp = (
                    (est_ub_gain / orig_achievable) * 100.0 if orig_achievable > 0.0 else 0.0
                )
                if sim_line_cap > demand_per_hr:
                    warnings.append(
                        f"Simulated line capacity ({sim_line_cap:.2f} u/hr) exceeds demand "
                        f"({demand_per_hr:.2f} u/hr); upper-bound throughput estimate is capped by demand."
                    )
            else:
                est_ub_tp = sim_line_cap
                est_ub_gain = capacity_gain
                est_pct_imp = (
                    (capacity_gain / orig_line_cap) * 100.0 if orig_line_cap > 0.0 else 0.0
                )
                warnings.append(
                    "Demand was not supplied; upper-bound throughput reflects capacity alone "
                    "and does not guarantee market demand or downstream consumption."
                )

            if capacity_gain == 0.0 and not any("flow idle signals" in w for w in warnings):
                warnings.append(
                    "Line capacity did not increase (improving a non-bottleneck stage or a "
                    "zero-impact assumption does not raise serial line capacity)."
                )
            elif capacity_gain < 0.0:
                warnings.append(
                    f"Simulated line capacity decreased by {abs(capacity_gain):.2f} u/hr."
                )
    else:
        orig_constraint_stage = orig_avail_constraint
        sim_constraint_stage = sim_avail_constraint
        orig_line_cap = None
        sim_line_cap = None
        capacity_gain = None
        warnings.append(
            "Full effective capacity is unavailable because cycle-time or defect data is missing; "
            "quantified throughput and financial estimates are unavailable."
        )

    orig_diag_bn = detection_result.primary_bottleneck
    sim_diag_bn = sim_det.primary_bottleneck or orig_diag_bn

    stage_simulations = [
        StageSimulation(
            stage=o.stage,
            stage_order=o.stage_order,
            original_effective_capacity=o.effective_capacity,
            simulated_effective_capacity=s.effective_capacity,
            capacity_change=(
                (s.effective_capacity - o.effective_capacity)
                if (o.effective_capacity is not None and s.effective_capacity is not None)
                else None
            ),
            original_available_capacity=o.available_capacity,
            simulated_available_capacity=s.available_capacity,
            historical_good_throughput=o.good_throughput,
            original_utilization=o.utilization,
        )
        for o, s in zip(orig_stages, sim_stages)
    ]

    sec_after = [sc.stage for sc in sim_det.secondary_constraints]

    return SimulationResult(
        recommendation_title=recommendation.title,
        fix_id=recommendation.fix_id,
        target_stage=recommendation.target_stage,
        assumption=chosen_assumption,
        original_line_capacity=orig_line_cap,
        simulated_line_capacity=sim_line_cap,
        capacity_gain_units_hr=capacity_gain,
        original_available_capacity=orig_avail_cap,
        simulated_available_capacity=sim_avail_cap,
        historical_line_good_throughput=historical_good_tp,
        demand_per_hr=demand_per_hr,
        estimated_upper_bound_throughput=est_ub_tp,
        estimated_upper_bound_gain=est_ub_gain,
        estimated_pct_improvement=est_pct_imp,
        original_capacity_constraint=orig_constraint_stage.stage,
        simulated_capacity_constraint=sim_constraint_stage.stage,
        capacity_constraint_shifted=sim_constraint_stage.stage != orig_constraint_stage.stage,
        original_diagnosed_bottleneck=orig_diag_bn,
        simulated_diagnosed_bottleneck=sim_diag_bn,
        diagnosed_bottleneck_shifted=sim_diag_bn != orig_diag_bn,
        secondary_constraints_after=sec_after,
        stage_simulations=stage_simulations,
        warnings=warnings,
    )
