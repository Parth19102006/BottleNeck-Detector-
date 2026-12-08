"""CSV schema and validation for Bottleneck Doctor.

The app consumes ONE table: one row per (production stage x shift).
This module is the single gatekeeper for that table. Nothing reaches the
analysis engine unless it passed ``validate`` / ``load_csv``.

Validation runs in four stages so a user sees every problem at once:

    A. Structure     - required columns exist, file is non-empty and not huge
    B. Cell level    - missing values, dates, numbers, negatives, integers
    C. Stage layout  - stage sequence, duplicates, every stage in every shift
    D. Consistency   - physically impossible combinations (e.g. defects > units)

Stage B errors stop the run before C and D, because those checks need clean,
typed values. Errors reference spreadsheet row numbers (header = row 1).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Union

import numpy as np
import pandas as pd

# --------------------------------------------------------------------------- #
# Schema definition
# --------------------------------------------------------------------------- #
MANDATORY_COLUMNS: list[str] = [
    "shift_date",       # YYYY-MM-DD
    "shift_id",         # label of the shift, e.g. S1 / Morning
    "stage",            # stage name, e.g. Painting
    "stage_order",      # position in the line, 1 = first stage
    "machines",         # machines running in this stage during the shift
    "rated_rate",       # rated units/hour PER MACHINE
    "scheduled_min",    # planned run time (minutes)
    "downtime_min",     # breakdown + maintenance minutes
    "units_processed",  # units worked on (good + defective)
]

OPTIONAL_COLUMNS: list[str] = [
    "defects",          # rejected units (optional input; quality unavailable if absent)
    "std_cycle_sec",    # standard seconds per unit (per machine)
    "actual_cycle_sec", # observed seconds per unit (per machine)
    "starved_min",      # capacity-equivalent lost min waiting for upstream input
    "blocked_min",      # capacity-equivalent lost min when downstream buffer is full
    "queue_end",        # WIP waiting in front of the stage at shift end
]

# Full canonical 15-column order (preserved for backward compatibility)
REQUIRED_COLUMNS: list[str] = [
    "shift_date",       # YYYY-MM-DD
    "shift_id",         # label of the shift, e.g. S1 / Morning
    "stage",            # stage name, e.g. Painting
    "stage_order",      # position in the line, 1 = first stage
    "machines",         # machines running in this stage during the shift
    "rated_rate",       # rated units/hour PER MACHINE
    "scheduled_min",    # planned run time (minutes)
    "downtime_min",     # breakdown + maintenance minutes
    "starved_min",      # idle, waiting for input from upstream
    "blocked_min",      # idle, downstream buffer full
    "std_cycle_sec",    # standard seconds per unit (per machine)
    "actual_cycle_sec", # observed seconds per unit (per machine)
    "units_processed",  # units worked on (good + defective)
    "defects",          # rejected units
    "queue_end",        # WIP waiting in front of the stage at shift end
]

TEXT_COLUMNS = ["shift_id", "stage"]
DATE_COLUMN = "shift_date"
NUMERIC_COLUMNS = [c for c in REQUIRED_COLUMNS if c not in TEXT_COLUMNS + [DATE_COLUMN]]
INTEGER_COLUMNS = ["stage_order", "machines", "units_processed", "defects"]
STRICTLY_POSITIVE_COLUMNS = [
    "stage_order", "machines", "rated_rate", "scheduled_min",
    "std_cycle_sec", "actual_cycle_sec",
]

# Limits (also protect the app from oversized / abusive uploads)
MAX_ROWS = 100_000
MIN_STAGES = 2
MAX_STAGES = 15
MIN_SHIFTS = 3            # a trend needs at least 3 points
RECOMMENDED_SHIFTS = 6
MAX_NAME_LENGTH = 50
MAX_SCHEDULED_MIN = 1440  # 24 h
MIN_YEAR, MAX_YEAR = 2000, 2100
TIME_TOLERANCE_MIN = 0.5      # rounding slack when adding minutes up
OVERPRODUCTION_TOLERANCE = 1.25  # allowed overshoot vs. theoretical maximum
MAX_EXAMPLES = 5


# --------------------------------------------------------------------------- #
# Result objects
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class DataProfile:
    """Describes which operational measurements are available in a validated dataset."""

    has_cycle_times: bool
    has_defects: bool
    has_starvation: bool
    has_blocking: bool
    has_queue_end: bool
    shift_count: int
    granularity: str
    available_signals: tuple[str, ...]


@dataclass
class ValidationResult:
    """Outcome of validating a table. ``data`` and ``profile`` are set only when ``ok``."""

    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    data: pd.DataFrame | None = None
    profile: DataProfile | None = None

    @property
    def ok(self) -> bool:
        return not self.errors

    def raise_if_invalid(self) -> pd.DataFrame:
        if not self.ok:
            raise DataValidationError(self)
        assert self.data is not None
        return self.data

    def report(self) -> str:
        lines: list[str] = []
        if self.errors:
            lines.append(f"{len(self.errors)} error(s):")
            lines += [f"  - {e}" for e in self.errors]
        if self.warnings:
            lines.append(f"{len(self.warnings)} warning(s):")
            lines += [f"  - {w}" for w in self.warnings]
        return "\n".join(lines) if lines else "Valid: no errors or warnings."


class DataValidationError(ValueError):
    """Raised by ``ValidationResult.raise_if_invalid``."""

    def __init__(self, result: ValidationResult):
        self.result = result
        super().__init__(result.report())


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _rows(mask: pd.Series) -> str:
    """Human-friendly row reference. Index 0 is spreadsheet row 2 (row 1 = header)."""
    idx = np.flatnonzero(np.asarray(mask, dtype=bool)) + 2
    shown = ", ".join(str(i) for i in idx[:MAX_EXAMPLES])
    extra = f" (+{len(idx) - MAX_EXAMPLES} more)" if len(idx) > MAX_EXAMPLES else ""
    return f"row {shown}{extra}" if len(idx) == 1 else f"rows {shown}{extra}"


def _normalise_column(name: object) -> str:
    return str(name).replace("\ufeff", "").strip().lower().replace(" ", "_")


# --------------------------------------------------------------------------- #
# Stage A + B: structure and cell-level checks
# --------------------------------------------------------------------------- #
def _check_cells(
    df: pd.DataFrame,
    res: ValidationResult,
    present_optional: set[str],
) -> pd.DataFrame | None:
    """Return a clean, typed copy of ``df`` or None if cell-level errors exist."""
    n_err_before = len(res.errors)
    active_cols = [c for c in REQUIRED_COLUMNS if c in MANDATORY_COLUMNS or c in present_optional]
    clean = df[active_cols].copy()

    # Blank strings count as missing
    for col in clean.columns:
        if clean[col].dtype == object or str(clean[col].dtype).startswith("str"):
            clean[col] = clean[col].astype("object").where(
                clean[col].notna(), np.nan
            )
            clean[col] = clean[col].replace(r"^\s*$", np.nan, regex=True)

    # Missing values (checked on mandatory columns and any present optional columns)
    missing = {c: clean[c].isna() for c in active_cols}
    for col, mask in missing.items():
        if mask.any():
            res.errors.append(
                f"Column '{col}' has {int(mask.sum())} missing value(s) ({_rows(mask)})."
            )

    # Dates
    m = missing[DATE_COLUMN]
    if pd.api.types.is_datetime64_any_dtype(clean[DATE_COLUMN]):
        parsed = clean[DATE_COLUMN]
    else:
        parsed = pd.to_datetime(
            clean[DATE_COLUMN].astype("string").str.strip(),
            format="%Y-%m-%d", errors="coerce",
        )
    bad = parsed.isna() & ~m
    if bad.any():
        res.errors.append(
            f"Column '{DATE_COLUMN}' has {int(bad.sum())} invalid date(s) ({_rows(bad)}). "
            "Use the format YYYY-MM-DD, e.g. 2026-11-23."
        )
    out_of_range = parsed.notna() & ~parsed.dt.year.between(MIN_YEAR, MAX_YEAR)
    if out_of_range.any():
        res.errors.append(
            f"Column '{DATE_COLUMN}' has dates outside {MIN_YEAR}-{MAX_YEAR} "
            f"({_rows(out_of_range)})."
        )
    clean[DATE_COLUMN] = parsed

    # Text columns
    for col in TEXT_COLUMNS:
        clean[col] = clean[col].astype("string").str.strip()
        too_long = clean[col].str.len() > MAX_NAME_LENGTH
        if too_long.fillna(False).any():
            res.errors.append(
                f"Column '{col}' has values longer than {MAX_NAME_LENGTH} characters "
                f"({_rows(too_long.fillna(False))})."
            )

    # Numeric columns (only those present in active_cols)
    active_numeric = [c for c in NUMERIC_COLUMNS if c in active_cols]
    for col in active_numeric:
        vals = pd.to_numeric(clean[col], errors="coerce").replace([np.inf, -np.inf], np.nan)
        not_number = vals.isna() & ~missing[col]
        if not_number.any():
            res.errors.append(
                f"Column '{col}' has {int(not_number.sum())} non-numeric value(s) "
                f"({_rows(not_number)})."
            )
        negative = vals < 0
        if negative.any():
            res.errors.append(
                f"Column '{col}' has {int(negative.sum())} negative value(s) "
                f"({_rows(negative)}). Values must not be negative."
            )
        if col in STRICTLY_POSITIVE_COLUMNS:
            zero = vals == 0
            if zero.any():
                res.errors.append(
                    f"Column '{col}' has {int(zero.sum())} zero value(s) ({_rows(zero)}). "
                    "Values must be greater than 0."
                )
        if col in INTEGER_COLUMNS:
            fractional = vals.notna() & ((vals % 1) != 0)
            if fractional.any():
                res.errors.append(
                    f"Column '{col}' must contain whole numbers "
                    f"({_rows(fractional)})."
                )
        clean[col] = vals

    if len(res.errors) > n_err_before:
        return None

    for col in INTEGER_COLUMNS:
        if col in active_cols:
            clean[col] = clean[col].astype("int64")
    for col in active_numeric:
        if col not in INTEGER_COLUMNS:
            clean[col] = clean[col].astype("float64")
    for col in OPTIONAL_COLUMNS:
        if col not in present_optional:
            clean[col] = np.nan
    clean[TEXT_COLUMNS] = clean[TEXT_COLUMNS].astype(object)
    return clean[REQUIRED_COLUMNS]


# --------------------------------------------------------------------------- #
# Stage C: stage sequence and shift completeness
# --------------------------------------------------------------------------- #
def _check_stage_layout(df: pd.DataFrame, res: ValidationResult) -> None:
    stages = sorted(df["stage"].unique())
    n_stages = len(stages)

    if n_stages < MIN_STAGES:
        res.errors.append(
            f"At least {MIN_STAGES} stages are required to find a bottleneck; "
            f"found {n_stages}."
        )
    if n_stages > MAX_STAGES:
        res.errors.append(f"At most {MAX_STAGES} stages are supported; found {n_stages}.")

    # Names that differ only by case are almost certainly a typo
    lowered: dict[str, list[str]] = {}
    for s in stages:
        lowered.setdefault(s.lower(), []).append(s)
    for variants in lowered.values():
        if len(variants) > 1:
            res.errors.append(
                f"Stage names {variants} differ only by upper/lower case. Use one spelling."
            )

    # Each stage must have exactly one stage_order, and vice versa
    orders_per_stage = df.groupby("stage")["stage_order"].unique()
    for stage, orders in orders_per_stage.items():
        if len(orders) > 1:
            res.errors.append(
                f"Stage '{stage}' has several stage_order values {sorted(orders.tolist())}. "
                "Each stage needs exactly one position in the line."
            )
    stages_per_order = df.groupby("stage_order")["stage"].unique()
    for order, names in stages_per_order.items():
        if len(names) > 1:
            res.errors.append(
                f"stage_order {order} is used by several stages {sorted(names.tolist())}. "
                "Each position must belong to one stage."
            )

    # Orders must be 1..n without gaps
    orders = sorted(df["stage_order"].unique().tolist())
    if orders != list(range(1, len(orders) + 1)):
        res.errors.append(
            f"stage_order must run 1, 2, 3, ... without gaps or repeats; found {orders}."
        )

    # No duplicate (shift, stage) rows
    dup = df.duplicated(subset=["shift_date", "shift_id", "stage"], keep=False)
    if dup.any():
        res.errors.append(
            f"Duplicate rows for the same date, shift and stage ({_rows(dup)}). "
            "Each stage must appear once per shift."
        )

    # Every stage must be present in every shift
    shift_keys = df[["shift_date", "shift_id"]].drop_duplicates()
    expected = len(stages)
    counts = df.drop_duplicates(["shift_date", "shift_id", "stage"]).groupby(
        ["shift_date", "shift_id"]
    )["stage"].nunique()
    incomplete = counts[counts < expected]
    for (day, shift), _ in list(incomplete.items())[:MAX_EXAMPLES]:
        present = set(
            df.loc[(df["shift_date"] == day) & (df["shift_id"] == shift), "stage"]
        )
        gone = sorted(set(stages) - present)
        res.errors.append(
            f"Shift {day.date()} / {shift} is missing stage(s) {gone}. "
            "Every stage needs a row in every shift."
        )
    if len(incomplete) > MAX_EXAMPLES:
        res.errors.append(f"... and {len(incomplete) - MAX_EXAMPLES} more incomplete shift(s).")

    # Enough shifts for trend analysis
    n_shifts = len(shift_keys)
    if n_shifts < MIN_SHIFTS:
        res.errors.append(
            f"Only {n_shifts} shift(s) found; at least {MIN_SHIFTS} are needed to "
            "measure queue and performance trends."
        )
    elif n_shifts < RECOMMENDED_SHIFTS:
        res.warnings.append(
            f"Only {n_shifts} shifts of data. Trend signals are more reliable with "
            f"{RECOMMENDED_SHIFTS}+ shifts."
        )

    # A stage that never produced anything breaks the quality calculation
    produced = df.groupby("stage")["units_processed"].sum()
    for stage in produced[produced == 0].index:
        res.errors.append(
            f"Stage '{stage}' has zero units_processed in every shift, so its "
            "quality and performance cannot be calculated."
        )


# --------------------------------------------------------------------------- #
# Stage D: logical consistency
# --------------------------------------------------------------------------- #
def _check_consistency(
    df: pd.DataFrame,
    res: ValidationResult,
    present_optional: set[str],
) -> None:
    too_long = df["scheduled_min"] > MAX_SCHEDULED_MIN
    if too_long.any():
        res.errors.append(
            f"scheduled_min exceeds {MAX_SCHEDULED_MIN} minutes (24 h) "
            f"({_rows(too_long)})."
        )

    down_over = df["downtime_min"] > df["scheduled_min"] + TIME_TOLERANCE_MIN
    if down_over.any():
        res.errors.append(
            f"downtime_min is larger than scheduled_min ({_rows(down_over)})."
        )

    starved_tmp = df["starved_min"] if "starved_min" in present_optional else 0.0
    blocked_tmp = df["blocked_min"] if "blocked_min" in present_optional else 0.0
    lost = df["downtime_min"] + starved_tmp + blocked_tmp
    lost_over = (lost > df["scheduled_min"] + TIME_TOLERANCE_MIN) & ~down_over
    if lost_over.any():
        res.errors.append(
            "downtime_min + starved_min + blocked_min is larger than scheduled_min "
            f"({_rows(lost_over)}). A stage cannot be idle for longer than it was scheduled."
        )

    if "defects" in present_optional:
        defects_over = df["defects"] > df["units_processed"]
        if defects_over.any():
            res.errors.append(
                f"defects is larger than units_processed ({_rows(defects_over)})."
            )

    theoretical_max = df["machines"] * df["rated_rate"] * df["scheduled_min"] / 60.0
    overproduced = df["units_processed"] > theoretical_max * OVERPRODUCTION_TOLERANCE
    if overproduced.any():
        res.errors.append(
            "units_processed is far above what the machines could produce at their "
            f"rated speed ({_rows(overproduced)}). Check units or a typo."
        )

    # Softer signals: warnings only
    if "std_cycle_sec" in present_optional and "actual_cycle_sec" in present_optional:
        ratio = df["actual_cycle_sec"] / df["std_cycle_sec"]
        odd_cycle = (ratio < 0.5) | (ratio > 5)
        if odd_cycle.any():
            res.warnings.append(
                "actual_cycle_sec is less than half or more than 5x std_cycle_sec "
                f"({_rows(odd_cycle)}). Please double-check these values."
            )
    idle_rows = df["units_processed"] == 0
    if idle_rows.any():
        res.warnings.append(
            f"units_processed is 0 in {int(idle_rows.sum())} row(s) ({_rows(idle_rows)})."
        )


def _build_data_profile(
    clean_df: pd.DataFrame,
    present_optional: set[str],
) -> DataProfile:
    """Build a DataProfile describing available signals in the validated table."""
    has_cycle = (
        "std_cycle_sec" in present_optional
        and "actual_cycle_sec" in present_optional
        and bool(clean_df["std_cycle_sec"].notna().all())
        and bool(clean_df["actual_cycle_sec"].notna().all())
    )
    has_defects = "defects" in present_optional and bool(clean_df["defects"].notna().all())
    has_starvation = "starved_min" in present_optional and bool(clean_df["starved_min"].notna().all())
    has_blocking = "blocked_min" in present_optional and bool(clean_df["blocked_min"].notna().all())
    has_queue_end = "queue_end" in present_optional and bool(clean_df["queue_end"].notna().all())

    signals: list[str] = ["capacity", "downtime", "gross_throughput"]
    if has_cycle:
        signals.append("cycle_times")
    if has_defects:
        signals.append("defects")
    if has_starvation:
        signals.append("starvation")
    if has_blocking:
        signals.append("blocking")
    if has_queue_end:
        signals.append("queue_end")

    shift_count = int(clean_df[["shift_date", "shift_id"]].drop_duplicates().shape[0])
    return DataProfile(
        has_cycle_times=has_cycle,
        has_defects=has_defects,
        has_starvation=has_starvation,
        has_blocking=has_blocking,
        has_queue_end=has_queue_end,
        shift_count=shift_count,
        granularity="stage_shift",
        available_signals=tuple(signals),
    )


def infer_profile(clean_df: pd.DataFrame) -> DataProfile:
    """Infer ``DataProfile`` from an already-validated canonical DataFrame."""
    present_optional = {
        col for col in OPTIONAL_COLUMNS if col in clean_df.columns and clean_df[col].notna().all()
    }
    return _build_data_profile(clean_df, present_optional)


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
def validate(df: pd.DataFrame) -> ValidationResult:
    """Validate a table and return a ``ValidationResult``.

    On success ``result.data`` is a clean, typed, chronologically sorted copy
    with an extra ``shift_index`` column (0 = earliest shift).
    """
    res = ValidationResult()

    if not isinstance(df, pd.DataFrame):
        res.errors.append("Input is not a table.")
        return res

    # --- Stage A: structure ------------------------------------------------ #
    work = df.copy()
    work.columns = [_normalise_column(c) for c in work.columns]
    if work.columns.duplicated().any():
        dups = sorted(set(work.columns[work.columns.duplicated()]))
        res.errors.append(f"Duplicate column name(s): {dups}.")
        return res

    missing_cols = [c for c in MANDATORY_COLUMNS if c not in work.columns]
    if missing_cols:
        res.errors.append(
            f"Missing required column(s): {missing_cols}. "
            "Download the template from the Data tab to see the expected layout."
        )
        return res

    present_optional: set[str] = set()
    missing_optional: list[str] = []
    for col in OPTIONAL_COLUMNS:
        if col not in work.columns:
            missing_optional.append(col)
            continue
        series = work[col]
        if series.dtype == object or str(series.dtype).startswith("str"):
            series = series.astype("object").where(series.notna(), np.nan)
            series = series.replace(r"^\s*$", np.nan, regex=True)
        if series.isna().all():
            # Absent or entirely blank/NaN (including revalidated canonical DataFrames)
            missing_optional.append(col)
        else:
            present_optional.add(col)

    if missing_optional:
        res.warnings.append(
            f"Optional column(s) absent and marked unavailable (not treated as zero): {missing_optional}."
        )

    extra = [c for c in work.columns if c not in REQUIRED_COLUMNS]
    if extra:
        res.warnings.append(f"Ignoring unrecognised column(s): {extra}.")

    if len(work) == 0:
        res.errors.append("The file has a header but no data rows.")
        return res
    if len(work) > MAX_ROWS:
        res.errors.append(
            f"Too many rows ({len(work):,}). The limit is {MAX_ROWS:,} rows; "
            "aggregate older shifts or upload a shorter period."
        )
        return res

    work = work.reset_index(drop=True)

    # --- Stage B: cell level ----------------------------------------------- #
    clean = _check_cells(work, res, present_optional)
    if clean is None:
        return res

    # --- Stages C and D ------------------------------------------------------ #
    _check_stage_layout(clean, res)
    _check_consistency(clean, res, present_optional)
    if res.errors:
        return res

    # --- Chronological index: by date, then by order of appearance in file --- #
    clean["_row"] = np.arange(len(clean))
    first_seen = clean.groupby(["shift_date", "shift_id"])["_row"].min().reset_index()
    first_seen = first_seen.sort_values(["shift_date", "_row"]).reset_index(drop=True)
    first_seen["shift_index"] = np.arange(len(first_seen))
    clean = clean.merge(
        first_seen[["shift_date", "shift_id", "shift_index"]],
        on=["shift_date", "shift_id"], how="left",
    )
    clean = (
        clean.drop(columns="_row")
        .sort_values(["shift_index", "stage_order"])
        .reset_index(drop=True)
    )
    res.data = clean
    res.profile = _build_data_profile(clean, present_optional)
    return res


def load_csv(source: Union[str, Path, IO]) -> ValidationResult:
    """Read a CSV from a path or file-like object (e.g. a Streamlit upload) and validate it.

    Never raises for bad user input: every problem is returned in ``result.errors``.
    """
    res = ValidationResult()
    try:
        df = pd.read_csv(
            source, dtype=str, skipinitialspace=True,
            encoding="utf-8-sig", nrows=MAX_ROWS + 1,
        )
    except FileNotFoundError:
        res.errors.append("File not found.")
        return res
    except pd.errors.EmptyDataError:
        res.errors.append("The file is empty.")
        return res
    except UnicodeDecodeError:
        res.errors.append("The file is not valid UTF-8 text. Save it as 'CSV UTF-8'.")
        return res
    except (pd.errors.ParserError, ValueError, OSError) as exc:
        res.errors.append(f"Could not read the file as CSV: {exc}")
        return res
    return validate(df)
