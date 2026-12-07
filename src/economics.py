"""Financial impact and ROI estimation engine for Bottleneck Doctor (Phase 6.2).

Translates Phase 6.1 ``SimulationResult`` capacity-based upper-bound throughput
gains into conservative financial impact estimates using explicit,
user-supplied ``FinancialInputs``.

Important notes:
- Financial outputs are scenario estimates contingent on simulation assumptions
  and a user-configurable ``realization_factor`` (default 0.85).
- When ``SimulationResult.estimated_upper_bound_gain`` is ``None`` (e.g., extra
  shift, workload redistribution, or starvation/blocking flow fixes), financial
  gains are marked unquantifiable rather than fabricated.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

from src.simulator import SimulationResult


@dataclass(frozen=True)
class FinancialInputs:
    """User-configurable financial parameters for ROI and payback estimation."""

    contribution_margin_per_unit: float
    operating_hours_per_year: float
    implementation_cost: float
    annual_operating_cost: float = 0.0
    realization_factor: float = 0.85

    def __post_init__(self) -> None:
        if (
            not math.isfinite(self.contribution_margin_per_unit)
            or self.contribution_margin_per_unit <= 0.0
        ):
            raise ValueError("contribution_margin_per_unit must be finite and > 0.")
        if (
            not math.isfinite(self.operating_hours_per_year)
            or self.operating_hours_per_year <= 0.0
        ):
            raise ValueError("operating_hours_per_year must be finite and > 0.")
        if not math.isfinite(self.implementation_cost) or self.implementation_cost < 0.0:
            raise ValueError("implementation_cost must be finite and >= 0.")
        if not math.isfinite(self.annual_operating_cost) or self.annual_operating_cost < 0.0:
            raise ValueError("annual_operating_cost must be finite and >= 0.")
        if (
            not math.isfinite(self.realization_factor)
            or self.realization_factor <= 0.0
            or self.realization_factor > 1.0
        ):
            raise ValueError("realization_factor must be finite and in (0, 1].")


@dataclass
class FinancialResult:
    """Structured financial impact and ROI estimate for a simulated intervention."""

    fix_id: str
    recommendation_title: str
    is_quantifiable: bool
    upper_bound_gain_units_hr: float | None
    realized_gain_units_hr: float | None
    annual_additional_units: float | None
    annual_gross_benefit: float | None
    annual_net_benefit: float | None
    implementation_cost: float
    annual_operating_cost: float
    roi_pct: float | None
    payback_months: float | None
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        """Return financial results as a plain dictionary."""
        return asdict(self)


def estimate_financial_impact(
    simulation_result: SimulationResult,
    inputs: FinancialInputs,
) -> FinancialResult:
    """Estimate annual financial benefit, ROI %, and payback period.

    Parameters
    ----------
    simulation_result:
        Output of ``src.simulator.simulate_fix``.
    inputs:
        Validated ``FinancialInputs`` provided by the user.
    """
    if simulation_result is None:
        raise ValueError("simulation_result must not be None.")
    if not isinstance(inputs, FinancialInputs):
        raise TypeError("inputs must be a FinancialInputs instance.")

    warnings: list[str] = list(simulation_result.warnings)
    ub_gain = simulation_result.estimated_upper_bound_gain

    if ub_gain is None:
        warnings.append(
            "Financial impact cannot be quantified because this intervention does not "
            "produce a quantified hourly throughput gain in the aggregate capacity model."
        )
        return FinancialResult(
            fix_id=simulation_result.fix_id,
            recommendation_title=simulation_result.recommendation_title,
            is_quantifiable=False,
            upper_bound_gain_units_hr=None,
            realized_gain_units_hr=None,
            annual_additional_units=None,
            annual_gross_benefit=None,
            annual_net_benefit=None,
            implementation_cost=inputs.implementation_cost,
            annual_operating_cost=inputs.annual_operating_cost,
            roi_pct=None,
            payback_months=None,
            warnings=warnings,
        )

    realized_gain = ub_gain * inputs.realization_factor
    annual_units = realized_gain * inputs.operating_hours_per_year
    annual_gross = annual_units * inputs.contribution_margin_per_unit
    annual_net = annual_gross - inputs.annual_operating_cost

    if inputs.implementation_cost > 0.0:
        roi_pct: float | None = (
            (annual_net - inputs.implementation_cost) / inputs.implementation_cost
        ) * 100.0
    else:
        roi_pct = None
        warnings.append("Implementation cost is $0; first-year ROI % is undefined.")

    if annual_net > 0.0:
        if inputs.implementation_cost == 0.0:
            payback_months: float | None = 0.0
        else:
            monthly_net = annual_net / 12.0
            payback_months = inputs.implementation_cost / monthly_net
    else:
        payback_months = None
        warnings.append(
            "Annual net benefit is <= $0; payback period is not achievable under these inputs."
        )

    return FinancialResult(
        fix_id=simulation_result.fix_id,
        recommendation_title=simulation_result.recommendation_title,
        is_quantifiable=True,
        upper_bound_gain_units_hr=ub_gain,
        realized_gain_units_hr=realized_gain,
        annual_additional_units=annual_units,
        annual_gross_benefit=annual_gross,
        annual_net_benefit=annual_net,
        implementation_cost=inputs.implementation_cost,
        annual_operating_cost=inputs.annual_operating_cost,
        roi_pct=roi_pct,
        payback_months=payback_months,
        warnings=warnings,
    )
