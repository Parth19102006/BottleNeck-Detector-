"""Tests for src/generator.py."""
import pandas as pd
import pytest

from src.generator import (
    DATA_DIR, SCENARIOS, SCENARIO_FILES, generate_scenario, generate_template, write_all,
)
from src.schema import REQUIRED_COLUMNS, load_csv, validate

KEYS = list(SCENARIOS)


def effective_capacity(df: pd.DataFrame) -> pd.Series:
    """Mini capacity calc used only to check scenarios (full engine is capacity.py)."""
    g = df.groupby("stage")
    avail = 1 - g.downtime_min.sum() / g.scheduled_min.sum()
    perf = g.apply(lambda x: min(1.0, (x.std_cycle_sec / x.actual_cycle_sec).mean()),
                   include_groups=False)
    qual = 1 - g.defects.sum() / g.units_processed.sum()
    return g.machines.mean() * g.rated_rate.mean() * avail * perf * qual


@pytest.mark.parametrize("key", KEYS)
def test_shape_and_columns(key):
    df = generate_scenario(key)
    assert list(df.columns) == REQUIRED_COLUMNS
    assert len(df) == 14 * 3 * 4
    assert df["stage"].nunique() == 4


@pytest.mark.parametrize("key", KEYS)
def test_generated_data_passes_validation(key):
    res = validate(generate_scenario(key))
    assert res.ok, res.report()
    assert res.warnings == []


@pytest.mark.parametrize("key", KEYS)
def test_same_seed_is_identical(key):
    assert generate_scenario(key, seed=1).equals(generate_scenario(key, seed=1))


def test_different_seed_differs():
    assert not generate_scenario("breakdown", seed=1).equals(generate_scenario("breakdown", seed=2))


def test_scenarios_independent_of_generation_order():
    a = generate_scenario("under_capacity")
    generate_scenario("breakdown")
    assert a.equals(generate_scenario("under_capacity"))


@pytest.mark.parametrize("key", KEYS)
def test_expected_bottleneck_has_lowest_capacity(key):
    eff = effective_capacity(generate_scenario(key))
    assert eff.idxmin() == SCENARIOS[key].expected_bottleneck
    # clear gap to the runner-up, so detection is not a coin flip
    second = eff.nsmallest(2).iloc[1]
    assert second / eff.min() > 1.10


@pytest.mark.parametrize("key", KEYS)
def test_bottleneck_behaves_like_a_bottleneck(key):
    df = generate_scenario(key)
    bn = SCENARIOS[key].expected_bottleneck
    g = df.groupby("stage")
    run = g.scheduled_min.sum() - g.downtime_min.sum()
    util = (run - g.starved_min.sum() - g.blocked_min.sum()) / run
    assert util[bn] > 0.90
    assert util[bn] == util.max()
    assert g.starved_min.sum()[bn] < 0.05 * g.scheduled_min.sum()[bn]
    # WIP in front of the bottleneck is the largest or near-largest queue
    assert g.queue_end.mean()[bn] > 200


def test_breakdown_cause_is_downtime():
    df = generate_scenario("breakdown")
    p = df[df.stage == "Painting"]
    assert p.downtime_min.sum() / p.scheduled_min.sum() > 0.15
    others = df[df.stage != "Painting"]
    assert others.downtime_min.sum() / others.scheduled_min.sum() < 0.08


def test_slow_tooling_cycle_time_creeps_up():
    df = generate_scenario("slow_tooling")
    w = df[df.stage == "Welding"].reset_index(drop=True)
    ratio = w.actual_cycle_sec / w.std_cycle_sec
    assert ratio.iloc[:6].mean() < 1.10
    assert ratio.iloc[-6:].mean() > 1.40
    assert w.downtime_min.sum() / w.scheduled_min.sum() < 0.08


def test_under_capacity_is_structural_not_a_failure():
    df = generate_scenario("under_capacity")
    p = df[df.stage == "Painting"]
    assert p.machines.iloc[0] == 1
    assert p.downtime_min.sum() / p.scheduled_min.sum() < 0.08
    assert (p.actual_cycle_sec / p.std_cycle_sec).mean() < 1.10


def test_upstream_blocked_and_downstream_starved():
    df = generate_scenario("under_capacity")
    m = df.groupby("stage").agg(starved=("starved_min", "mean"), blocked=("blocked_min", "mean"))
    assert m.loc["Welding", "blocked"] > m.loc["Painting", "blocked"]
    assert m.loc["Assembly", "starved"] > m.loc["Painting", "starved"]


def test_template_is_valid_and_small():
    t = generate_template()
    assert len(t) == 12
    assert validate(t).ok


def test_unknown_scenario_and_bad_days():
    with pytest.raises(KeyError):
        generate_scenario("nope")
    with pytest.raises(ValueError):
        generate_scenario("breakdown", days=0)


def test_write_all_roundtrip(tmp_path):
    paths = write_all(tmp_path)
    assert set(paths) == set(KEYS) | {"template"}
    for p in paths.values():
        assert load_csv(p).data is not None


@pytest.mark.parametrize("key", KEYS)
def test_committed_csv_matches_generator(key):
    """Guards against editing data/ by hand or changing the generator without regenerating."""
    committed = (DATA_DIR / SCENARIO_FILES[key]).read_text(encoding="utf-8").replace("\r\n", "\n")
    assert committed == generate_scenario(key).to_csv(index=False, lineterminator="\n")
