"""Synthetic production-line data generator.

We have no real factory data, so this module simulates one. It is NOT a random
number dump: it runs a minute-by-minute flow simulation of a serial line

    Cutting -> Welding -> Painting -> Assembly

with finite buffers between stages. Because the numbers come from a physical
model, the columns are consistent with each other:

* a stage whose upstream is slow is *starved* (idle, no input),
* a stage whose downstream is slow is *blocked* (buffer full),
* WIP (``queue_end``) piles up in front of the real bottleneck,
* units, defects and downtime obey the rules checked by ``schema.validate``.

Three scenarios inject one known problem each (see ``SCENARIOS``). Generation
is fully deterministic for a given seed.

Run ``python -m src.generator`` to (re)write the CSV files in ``data/``.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from src.schema import REQUIRED_COLUMNS, validate

# --------------------------------------------------------------------------- #
# Global simulation settings
# --------------------------------------------------------------------------- #
SEED = 42
START_DATE = date(2026, 11, 23)   # a Monday; 14 days -> 6 Dec 2026
DAYS = 14
SHIFTS_PER_DAY = 3
SHIFT_MIN = 480                   # 8-hour shifts
SHIFT_LABELS = ("S1", "S2", "S3")

DEMAND_PER_HR = 80.0              # raw material released to the line (units/hr)
BUFFER_CAPACITY = 600.0           # max WIP in front of each stage after the first
RAW_STAGING_CAPACITY = 300.0      # raw-material staging in front of stage 1

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


# --------------------------------------------------------------------------- #
# Scenario definitions
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class StageConfig:
    name: str
    order: int
    machines: int
    rated_rate: float                  # units/hr per machine
    base_performance: float = 0.97     # std_cycle / actual_cycle when healthy
    base_defect_rate: float = 0.02
    micro_stops_per_shift: float = 2.0  # average number of short stops (6-20 min)


@dataclass(frozen=True)
class Scenario:
    key: str
    title: str
    description: str
    expected_bottleneck: str
    expected_cause: str                    # what the root-cause module should say
    stages: tuple[StageConfig, ...]
    demand_per_hr: float = DEMAND_PER_HR
    # Injected problem 1: long breakdowns on one stage
    breakdown_stage: str | None = None
    breakdown_prob: float = 0.0            # chance per shift
    breakdown_minutes: tuple[int, int] = (90, 240)
    # Injected problem 2: cycle time creeping up on one stage
    slowdown_stage: str | None = None
    slowdown_final: float = 0.0            # extra cycle time at the last shift (0.6 = +60%)
    slowdown_defect_boost: float = 0.0     # extra defect rate at the last shift


def _line(painting_machines: int, painting_rate: float) -> tuple[StageConfig, ...]:
    return (
        StageConfig("Cutting", 1, machines=2, rated_rate=55, base_defect_rate=0.010),
        StageConfig("Welding", 2, machines=3, rated_rate=35, base_defect_rate=0.020),
        StageConfig("Painting", 3, machines=painting_machines, rated_rate=painting_rate,
                    base_defect_rate=0.025),
        StageConfig("Assembly", 4, machines=2, rated_rate=46, base_defect_rate=0.015),
    )


SCENARIOS: dict[str, Scenario] = {
    "breakdown": Scenario(
        key="breakdown",
        title="Painting breakdowns",
        description=(
            "Painting suffers frequent long breakdowns (oven / conveyor stoppages). "
            "Every other stage is healthy."
        ),
        expected_bottleneck="Painting",
        expected_cause="downtime",
        stages=_line(painting_machines=2, painting_rate=48),
        breakdown_stage="Painting",
        breakdown_prob=0.55,
    ),
    "slow_tooling": Scenario(
        key="slow_tooling",
        title="Welding tool wear",
        description=(
            "Welding cycle time creeps up by ~60% over two weeks as tips and "
            "fixtures wear. Downtime is normal; the machines are simply getting slower."
        ),
        expected_bottleneck="Welding",
        expected_cause="slow processing",
        stages=_line(painting_machines=2, painting_rate=48),
        slowdown_stage="Welding",
        slowdown_final=0.60,
        slowdown_defect_boost=0.015,
    ),
    "under_capacity": Scenario(
        key="under_capacity",
        title="Painting under-capacity",
        description=(
            "Painting has a single, healthy machine. Nothing is broken; there is "
            "simply not enough painting capacity for the demand."
        ),
        expected_bottleneck="Painting",
        expected_cause="structural",
        stages=_line(painting_machines=1, painting_rate=62),
    ),
}

SCENARIO_FILES = {
    "breakdown": "sample_breakdown.csv",
    "slow_tooling": "sample_slow_tooling.csv",
    "under_capacity": "sample_under_capacity.csv",
}
TEMPLATE_FILE = "template.csv"


# --------------------------------------------------------------------------- #
# Simulation internals
# --------------------------------------------------------------------------- #
def _stops_mask(rng: np.random.Generator, n_events: int, lo: int, hi: int) -> np.ndarray:
    """Boolean per-minute mask with ``n_events`` stoppages of ``lo..hi`` minutes."""
    mask = np.zeros(SHIFT_MIN, dtype=bool)
    for _ in range(n_events):
        length = int(rng.integers(lo, hi + 1))
        start = int(rng.integers(0, SHIFT_MIN - length + 1))
        mask[start:start + length] = True
    return mask


def _shift_parameters(
    rng: np.random.Generator, scn: Scenario, shift_idx: int, n_shifts: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Draw this shift's performance, defect rate and downtime mask for every stage."""
    n = len(scn.stages)
    perf = np.empty(n)
    defect_rate = np.empty(n)
    down = np.zeros((n, SHIFT_MIN), dtype=bool)
    progress = shift_idx / max(n_shifts - 1, 1)  # 0 -> 1 across the dataset

    for i, st in enumerate(scn.stages):
        p = st.base_performance + rng.normal(0, 0.012)
        d = st.base_defect_rate + rng.normal(0, 0.004)

        if st.name == scn.slowdown_stage:
            slow = max(0.0, scn.slowdown_final * progress + rng.normal(0, 0.02))
            p = p / (1.0 + slow)
            d += scn.slowdown_defect_boost * progress

        perf[i] = float(np.clip(p, 0.30, 1.0))
        defect_rate[i] = float(np.clip(d, 0.002, 0.30))

        mask = _stops_mask(rng, int(rng.poisson(st.micro_stops_per_shift)), 6, 20)
        if st.name == scn.breakdown_stage and rng.random() < scn.breakdown_prob:
            mask |= _stops_mask(rng, 1, *scn.breakdown_minutes)
        down[i] = mask

    return perf, defect_rate, down


def _simulate_shift(
    scn: Scenario,
    perf: np.ndarray,
    defect_rate: np.ndarray,
    down: np.ndarray,
    queues: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Run one shift minute by minute. Mutates ``queues`` (carried between shifts).

    Stages are processed from last to first each minute so that room freed
    downstream can be used immediately (pull behaviour).
    Returns (units processed, starved minutes, blocked minutes) per stage.
    """
    n = len(scn.stages)
    rate = np.array([st.machines * st.rated_rate / 60.0 for st in scn.stages]) * perf
    release = scn.demand_per_hr / 60.0

    processed = np.zeros(n)
    starved = np.zeros(n)
    blocked = np.zeros(n)

    for minute in range(SHIFT_MIN):
        queues[0] = min(RAW_STAGING_CAPACITY, queues[0] + release)
        for i in range(n - 1, -1, -1):
            if down[i, minute]:
                continue
            potential = rate[i]
            if i < n - 1:
                room = max(0.0, (BUFFER_CAPACITY - queues[i + 1]) / (1.0 - defect_rate[i]))
            else:
                room = np.inf
            done = min(potential, queues[i], room)
            if done < potential:
                lost = 1.0 - done / potential
                if queues[i] <= room:
                    starved[i] += lost      # input-limited
                else:
                    blocked[i] += lost      # output-limited
            queues[i] -= done
            processed[i] += done
            if i < n - 1:
                queues[i + 1] += done * (1.0 - defect_rate[i])

    return processed, starved, blocked


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
def generate_scenario(
    key: str,
    seed: int = SEED,
    days: int = DAYS,
    start_date: date = START_DATE,
) -> pd.DataFrame:
    """Generate one scenario as a DataFrame in the app's CSV schema.

    Deterministic: the same ``(key, seed, days, start_date)`` always returns the
    same table, independent of which other scenarios were generated before.
    """
    if key not in SCENARIOS:
        raise KeyError(f"Unknown scenario '{key}'. Choose from {sorted(SCENARIOS)}.")
    if days < 1:
        raise ValueError("days must be at least 1")

    scn = SCENARIOS[key]
    scenario_index = list(SCENARIOS).index(key)
    rng = np.random.default_rng([seed, scenario_index])

    n_shifts = days * SHIFTS_PER_DAY
    n = len(scn.stages)
    queues = np.zeros(n)
    queues[0] = RAW_STAGING_CAPACITY / 2.0

    rows: list[dict] = []
    for s in range(n_shifts):
        day, k = divmod(s, SHIFTS_PER_DAY)
        shift_date = (start_date + timedelta(days=day)).isoformat()

        perf, defect_rate, down = _shift_parameters(rng, scn, s, n_shifts)
        processed, starved, blocked = _simulate_shift(scn, perf, defect_rate, down, queues)

        for i, st in enumerate(scn.stages):
            units = int(round(processed[i]))
            std_cycle = round(3600.0 / st.rated_rate, 2)
            rows.append({
                "shift_date": shift_date,
                "shift_id": SHIFT_LABELS[k],
                "stage": st.name,
                "stage_order": st.order,
                "machines": st.machines,
                "rated_rate": st.rated_rate,
                "scheduled_min": SHIFT_MIN,
                "downtime_min": int(down[i].sum()),
                "starved_min": round(float(starved[i]), 1),
                "blocked_min": round(float(blocked[i]), 1),
                "std_cycle_sec": std_cycle,
                "actual_cycle_sec": round(std_cycle / perf[i], 2),
                "units_processed": units,
                "defects": int(rng.binomial(units, defect_rate[i])),
                "queue_end": int(round(queues[i])),
            })

    return pd.DataFrame(rows, columns=REQUIRED_COLUMNS)


def generate_template() -> pd.DataFrame:
    """One day (3 shifts x 4 stages) of example data that passes validation."""
    return generate_scenario("under_capacity", seed=7, days=1)


def write_all(out_dir: Path = DATA_DIR, seed: int = SEED) -> dict[str, Path]:
    """Generate, validate and write the three scenario CSVs plus the template.

    Raises ``DataValidationError`` if anything generated fails validation.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path] = {}

    for key, filename in SCENARIO_FILES.items():
        df = generate_scenario(key, seed=seed)
        validate(df).raise_if_invalid()
        path = out_dir / filename
        df.to_csv(path, index=False)
        written[key] = path

    template = generate_template()
    validate(template).raise_if_invalid()
    path = out_dir / TEMPLATE_FILE
    template.to_csv(path, index=False)
    written["template"] = path
    return written


def _main() -> None:
    parser = argparse.ArgumentParser(description="Generate Bottleneck Doctor sample data.")
    parser.add_argument("--seed", type=int, default=SEED, help="random seed (default 42)")
    parser.add_argument("--out", type=Path, default=DATA_DIR, help="output directory")
    args = parser.parse_args()

    for key, path in write_all(args.out, args.seed).items():
        rows = len(pd.read_csv(path))
        print(f"wrote {path}  ({rows} rows, validation passed)")


if __name__ == "__main__":
    _main()
