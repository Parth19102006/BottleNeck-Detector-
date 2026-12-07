"""Deterministic advanced production scenarios (Phase 8.3: Scenarios A-H)."""

from __future__ import annotations

import pandas as pd


def _build_grid(shifts: int, per_stage_fn) -> pd.DataFrame:
    stages = [("Cutting", 1), ("Welding", 2), ("Painting", 3), ("Assembly", 4)]
    rows = []
    for s_idx in range(shifts):
        day = 23 + (s_idx // 3)
        shift_id = f"S{(s_idx % 3) + 1}"
        shift_date = f"2026-11-{day:02d}"
        for name, order in stages:
            base = {
                "shift_date": shift_date,
                "shift_id": shift_id,
                "stage": name,
                "stage_order": order,
                "machines": 2,
                "rated_rate": 60.0,
                "scheduled_min": 480.0,
                "downtime_min": 24.0,
                "starved_min": 0.0,
                "blocked_min": 0.0,
                "std_cycle_sec": 60.0,
                "actual_cycle_sec": 60.0,
                "units_processed": 700,
                "defects": 14,
                "queue_end": 10,
            }
            base.update(per_stage_fn(s_idx, name))
            rows.append(base)
    return pd.DataFrame(rows)


def scenario_a_simultaneous_bottlenecks() -> pd.DataFrame:
    """Scenario A: Welding and Painting have identical/near-identical effective capacity."""
    return _build_grid(
        6,
        lambda s_idx, name: (
            {
                "machines": 1,
                "rated_rate": 50.0,
                "downtime_min": 24.0,
                "units_processed": 370,
                "defects": 4,
                "queue_end": 20 + s_idx * 12,
            }
            if name in ("Welding", "Painting")
            else {"machines": 2, "rated_rate": 60.0, "units_processed": 370, "defects": 4}
        ),
    )


def scenario_b_shifting_bottleneck() -> pd.DataFrame:
    """Scenario B: Welding constrained in shifts 0-2, Painting constrained in shifts 3-5."""
    def fn(s_idx: int, name: str) -> dict:
        if s_idx < 3:
            if name == "Welding":
                return {
                    "machines": 1,
                    "rated_rate": 60.0,
                    "downtime_min": 180.0,
                    "units_processed": 280,
                    "defects": 4,
                    "queue_end": 20 + s_idx * 15,
                }
            return {"machines": 2, "rated_rate": 60.0, "units_processed": 280, "defects": 4}
        if name == "Painting":
            return {
                "machines": 1,
                "rated_rate": 50.0,
                "downtime_min": 144.0,
                "units_processed": 270,
                "defects": 4,
                "queue_end": 20 + (s_idx - 3) * 15,
            }
        return {"machines": 2, "rated_rate": 60.0, "units_processed": 270, "defects": 4}

    return _build_grid(6, fn)


def scenario_c_different_machine_speeds() -> pd.DataFrame:
    """Scenario C: Different machine counts and rated rates per stage."""
    def fn(s_idx: int, name: str) -> dict:
        if name == "Cutting":
            return {"machines": 3, "rated_rate": 40.0, "units_processed": 420, "defects": 4}  # 120 u/hr
        if name == "Welding":
            return {"machines": 4, "rated_rate": 25.0, "units_processed": 420, "defects": 4}  # 100 u/hr
        if name == "Painting":
            return {
                "machines": 1,
                "rated_rate": 55.0,
                "units_processed": 405,
                "defects": 4,
                "queue_end": 15 + s_idx * 12,
            }  # 55 u/hr
        return {"machines": 2, "rated_rate": 45.0, "units_processed": 400, "defects": 4}  # 90 u/hr

    return _build_grid(6, fn)


def scenario_d_unbalanced_line() -> pd.DataFrame:
    """Scenario D: Cutting has huge capacity (180 u/hr), Painting is constrained (50 u/hr) with blocking/starvation."""
    def fn(s_idx: int, name: str) -> dict:
        if name == "Cutting":
            return {"machines": 3, "rated_rate": 60.0, "units_processed": 450, "defects": 5}
        if name == "Welding":
            return {"machines": 2, "rated_rate": 60.0, "blocked_min": 90.0, "units_processed": 420, "defects": 5}
        if name == "Painting":
            return {
                "machines": 1,
                "rated_rate": 50.0,
                "downtime_min": 24.0,
                "units_processed": 370,
                "defects": 4,
                "queue_end": 20 + s_idx * 15,
            }
        return {"machines": 2, "rated_rate": 60.0, "starved_min": 90.0, "units_processed": 365, "defects": 4}

    return _build_grid(6, fn)


def scenario_e_demand_fluctuations() -> pd.DataFrame:
    """Scenario E: Production volume varies across shifts while line capacity stays constant."""
    def fn(s_idx: int, name: str) -> dict:
        # Low demand in early shifts, high demand in later shifts
        units = 250 if s_idx < 3 else 410
        return {
            "machines": 1 if name == "Painting" else 2,
            "rated_rate": 55.0 if name == "Painting" else 60.0,
            "units_processed": units,
            "defects": 4,
            "queue_end": 10 if s_idx < 3 else 10 + (s_idx - 2) * 10,
        }

    return _build_grid(6, fn)


def scenario_f_combined_operational_losses() -> pd.DataFrame:
    """Scenario F: Painting has downtime + quality loss; Welding has slow processing."""
    def fn(s_idx: int, name: str) -> dict:
        if name == "Welding":
            return {
                "machines": 2,
                "rated_rate": 50.0,
                "downtime_min": 12.0,
                "std_cycle_sec": 60.0,
                "actual_cycle_sec": 80.0,  # perf = 0.75 -> ~24.4 u/hr speed loss
                "units_processed": 300,
                "defects": 3,
            }
        if name == "Painting":
            return {
                "machines": 1,
                "rated_rate": 60.0,
                "downtime_min": 120.0,  # 25% downtime -> 15 u/hr downtime loss
                "units_processed": 320,
                "defects": 64,          # 20% defects -> 9 u/hr quality loss
                "queue_end": 20 + s_idx * 10,
            }
        return {"machines": 2, "rated_rate": 60.0, "units_processed": 250, "defects": 3}

    return _build_grid(6, fn)


def scenario_g_high_downtime_low_production() -> pd.DataFrame:
    """Scenario G: Extreme downtime with zero-production shifts followed by partial recovery."""
    def fn(s_idx: int, name: str) -> dict:
        if name == "Painting":
            if s_idx < 3:
                return {
                    "machines": 1,
                    "rated_rate": 60.0,
                    "downtime_min": 480.0,
                    "units_processed": 0,
                    "defects": 0,
                    "queue_end": 20 + s_idx * 20,
                }
            return {
                "machines": 1,
                "rated_rate": 60.0,
                "downtime_min": 240.0,
                "units_processed": 220,
                "defects": 4,
                "queue_end": 80 + (s_idx - 3) * 10,
            }
        return {"machines": 2, "rated_rate": 60.0, "units_processed": 150, "defects": 2}

    return _build_grid(6, fn)


def scenario_h_excess_capacity() -> pd.DataFrame:
    """Scenario H: Every stage has effective capacity well above demand (40 u/hr)."""
    return _build_grid(
        6,
        lambda s_idx, name: {
            "machines": 2,
            "rated_rate": 50.0 if name == "Painting" else 60.0,
            "downtime_min": 12.0,
            "units_processed": 320,  # 40 u/hr vs ~95+ u/hr effective capacity
            "defects": 3,
            "queue_end": 5,
        },
    )
