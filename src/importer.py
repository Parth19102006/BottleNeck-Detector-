"""Real-world CSV import, column mapping, date & unit normalization (Phase 7.2).

Converts external factory CSV exports into the canonical schema defined in
``src/schema.py`` and delegates final validation to ``src.schema.validate``.

Important notes:
- Supports automatic alias suggestions and explicit user overrides.
- Never silently maps ambiguous columns or guesses ambiguous date formats.
- Never silently replaces missing optional measurements with zero.
- Does not yet aggregate machine-level or hourly records; duplicate
  ``(shift_date, shift_id, stage)`` rows are reported clearly.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Union

import numpy as np
import pandas as pd

from src.schema import (
    MAX_ROWS,
    REQUIRED_COLUMNS,
    DataProfile,
    ValidationResult,
    validate,
)

# Canonical targets plus derivable 'good_units'
VALID_MAPPING_TARGETS: frozenset[str] = frozenset(REQUIRED_COLUMNS) | {"good_units"}

COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "shift_date": ("shift_date", "date", "work_date", "production_date", "prod_date"),
    "shift_id": ("shift_id", "shift", "shift_name", "shift_code"),
    "stage": ("stage", "workstation", "process", "station", "operation", "stage_name"),
    "stage_order": ("stage_order", "position", "order", "sequence", "step"),
    "machines": ("machines", "machine_count", "num_machines"),
    "rated_rate": ("rated_rate", "production_rate", "rated_speed", "capacity_per_hr"),
    "scheduled_min": ("scheduled_min", "planned_time", "scheduled_time", "planned_min"),
    "downtime_min": ("downtime_min", "breakdown_time", "downtime", "downtime_time"),
    "units_processed": ("units_processed", "total_production", "total_units", "output_units"),
    "good_units": ("good_units", "good_output", "good_qty"),
    "defects": ("defects", "scrap", "rejected_units", "rejects", "scrap_units"),
    "std_cycle_sec": ("std_cycle_sec", "standard_cycle", "std_cycle", "standard_cycle_time"),
    "actual_cycle_sec": ("actual_cycle_sec", "actual_cycle", "actual_cycle_time", "observed_cycle"),
    "starved_min": ("starved_min", "starvation_min", "starvation_time"),
    "blocked_min": ("blocked_min", "blocking_min", "blocking_time"),
    "queue_end": ("queue_end", "queue", "wip_end", "wip"),
}

_ALIAS_TO_TARGET: dict[str, str] = {
    alias: target
    for target, aliases in COLUMN_ALIASES.items()
    for alias in aliases
}

SUPPORTED_DATE_FORMATS = ("auto", "YYYY-MM-DD", "DD/MM/YYYY", "MM/DD/YYYY", "timestamp")
SUPPORTED_TIME_UNITS = ("minutes", "hours")
SUPPORTED_CYCLE_UNITS = ("seconds", "minutes")
SUPPORTED_RATE_UNITS = ("units_per_hour",)
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB safety limit for CSV uploads
MAX_COLUMNS = 60                     # Prevent widget/memory exhaustion on malformed CSVs


@dataclass(frozen=True)
class ImportOptions:
    """Explicit unit and date parsing configuration for external CSV imports."""

    date_format: str = "auto"
    downtime_unit: str = "minutes"
    scheduled_unit: str = "minutes"
    cycle_time_unit: str = "seconds"
    rate_unit: str = "units_per_hour"

    def __post_init__(self) -> None:
        if self.date_format not in SUPPORTED_DATE_FORMATS:
            raise ValueError(f"Unsupported date_format '{self.date_format}'.")
        if self.downtime_unit not in SUPPORTED_TIME_UNITS:
            raise ValueError(f"Unsupported downtime_unit '{self.downtime_unit}'.")
        if self.scheduled_unit not in SUPPORTED_TIME_UNITS:
            raise ValueError(f"Unsupported scheduled_unit '{self.scheduled_unit}'.")
        if self.cycle_time_unit not in SUPPORTED_CYCLE_UNITS:
            raise ValueError(f"Unsupported cycle_time_unit '{self.cycle_time_unit}'.")
        if self.rate_unit not in SUPPORTED_RATE_UNITS:
            raise ValueError(f"Unsupported rate_unit '{self.rate_unit}'.")


@dataclass(frozen=True)
class MappingSuggestion:
    """Automatic column mapping suggestion with ambiguity and unknown diagnostics."""

    suggested_mapping: dict[str, str]      # {source_col: canonical_target}
    ambiguous_targets: dict[str, list[str]]  # {canonical_target: [source_cols]}
    unmapped_columns: list[str]


@dataclass
class ImportResult:
    """Structured result of importing and normalizing an external dataset."""

    ok: bool
    data: pd.DataFrame | None = None
    profile: DataProfile | None = None
    applied_mapping: dict[str, str] = field(default_factory=dict)
    unmapped_columns: list[str] = field(default_factory=list)
    ambiguous_targets: dict[str, list[str]] = field(default_factory=dict)
    conversions_applied: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    validation_result: ValidationResult | None = None


def _normalise_header(name: object) -> str:
    return str(name).replace("\ufeff", "").strip().lower().replace(" ", "_")


def suggest_column_mapping(columns: list[str] | pd.Index) -> MappingSuggestion:
    """Suggest source-to-canonical column mappings without guessing ambiguities."""
    target_matches: dict[str, list[str]] = {}
    unmapped: list[str] = []

    for col in columns:
        norm = _normalise_header(col)
        target = _ALIAS_TO_TARGET.get(norm)
        if target is None:
            unmapped.append(str(col))
        else:
            target_matches.setdefault(target, []).append(str(col))

    suggested: dict[str, str] = {}
    ambiguous: dict[str, list[str]] = {}
    for target, src_cols in target_matches.items():
        if len(src_cols) == 1:
            suggested[src_cols[0]] = target
        else:
            ambiguous[target] = src_cols

    return MappingSuggestion(
        suggested_mapping=suggested,
        ambiguous_targets=ambiguous,
        unmapped_columns=unmapped,
    )


def _normalize_dates(
    series: pd.Series,
    date_format: str,
    errors: list[str],
    conversions: list[str],
) -> pd.Series:
    """Normalize date strings into YYYY-MM-DD, rejecting ambiguous slash dates in auto mode."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return series.dt.strftime("%Y-%m-%d")

    raw = series.astype("string").str.strip()
    non_empty = raw.dropna()
    non_empty = non_empty[non_empty != ""]
    if non_empty.empty:
        return series

    if date_format == "YYYY-MM-DD":
        parsed = pd.to_datetime(raw, format="%Y-%m-%d", errors="coerce")
        bad = parsed.isna() & raw.notna() & (raw != "")
        if bad.any():
            errors.append(f"Date parsing failed for format YYYY-MM-DD in {int(bad.sum())} row(s).")
            return series
        return parsed.dt.strftime("%Y-%m-%d")

    if date_format == "DD/MM/YYYY":
        parsed = pd.to_datetime(raw, format="%d/%m/%Y", errors="coerce")
        bad = parsed.isna() & raw.notna() & (raw != "")
        if bad.any():
            errors.append(f"Date parsing failed for format DD/MM/YYYY in {int(bad.sum())} row(s).")
            return series
        conversions.append("Parsed shift_date using DD/MM/YYYY format.")
        return parsed.dt.strftime("%Y-%m-%d")

    if date_format == "MM/DD/YYYY":
        parsed = pd.to_datetime(raw, format="%m/%d/%Y", errors="coerce")
        bad = parsed.isna() & raw.notna() & (raw != "")
        if bad.any():
            errors.append(f"Date parsing failed for format MM/DD/YYYY in {int(bad.sum())} row(s).")
            return series
        conversions.append("Parsed shift_date using MM/DD/YYYY format.")
        return parsed.dt.strftime("%Y-%m-%d")

    if date_format == "timestamp":
        parsed = pd.to_datetime(raw, errors="coerce")
        bad = parsed.isna() & raw.notna() & (raw != "")
        if bad.any():
            errors.append(f"Timestamp date parsing failed in {int(bad.sum())} row(s).")
            return series
        conversions.append("Normalized timestamp shift_date values to YYYY-MM-DD.")
        return parsed.dt.strftime("%Y-%m-%d")

    # date_format == "auto"
    iso_mask = non_empty.str.fullmatch(r"\d{4}-\d{2}-\d{2}")
    if iso_mask.all():
        return raw

    slash_mask = non_empty.str.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}")
    if slash_mask.all():
        parts = non_empty.str.split("/", expand=True).astype(int)
        first_gt_12 = bool((parts[0] > 12).any())
        second_gt_12 = bool((parts[1] > 12).any())
        if first_gt_12 and not second_gt_12:
            parsed = pd.to_datetime(raw, format="%d/%m/%Y", errors="coerce")
            conversions.append("Auto-detected DD/MM/YYYY date format.")
            return parsed.dt.strftime("%Y-%m-%d")
        if second_gt_12 and not first_gt_12:
            parsed = pd.to_datetime(raw, format="%m/%d/%Y", errors="coerce")
            conversions.append("Auto-detected MM/DD/YYYY date format.")
            return parsed.dt.strftime("%Y-%m-%d")
        errors.append(
            "Ambiguous slash-separated dates detected (could be DD/MM/YYYY or MM/DD/YYYY). "
            "Please select the intended date_format explicitly."
        )
        return series

    # Try timestamp strings (e.g. '2026-11-23 06:00:00' or ISO-8601)
    ts_mask = non_empty.str.match(r"^\d{4}-\d{2}-\d{2}[T\s]\d{2}:\d{2}")
    if ts_mask.all():
        parsed = pd.to_datetime(raw, errors="coerce")
        if parsed.notna().all():
            conversions.append("Auto-normalized timestamp shift_date values to YYYY-MM-DD.")
            return parsed.dt.strftime("%Y-%m-%d")

    errors.append(
        "Unrecognized or mixed date formats in shift_date. "
        "Select date_format explicitly (YYYY-MM-DD, DD/MM/YYYY, MM/DD/YYYY, or timestamp)."
    )
    return series


def import_production_data(
    df: pd.DataFrame,
    column_mapping: dict[str, str] | None = None,
    options: ImportOptions | None = None,
) -> ImportResult:
    """Map, normalize, and validate an external production DataFrame."""
    if not isinstance(df, pd.DataFrame):
        return ImportResult(ok=False, errors=["Input is not a DataFrame."])
    if len(df.columns) > MAX_COLUMNS:
        return ImportResult(
            ok=False,
            errors=[
                f"Too many columns ({len(df.columns)}). Maximum supported is {MAX_COLUMNS} columns."
            ],
        )

    opts = options or ImportOptions()
    suggestion = suggest_column_mapping(df.columns)
    warnings: list[str] = []
    errors: list[str] = []
    conversions: list[str] = []

    if column_mapping is None:
        if suggestion.ambiguous_targets:
            for target, srcs in suggestion.ambiguous_targets.items():
                errors.append(
                    f"Ambiguous column mapping for '{target}': {srcs}. "
                    "Please provide an explicit column_mapping."
                )
            return ImportResult(
                ok=False,
                applied_mapping=suggestion.suggested_mapping,
                unmapped_columns=suggestion.unmapped_columns,
                ambiguous_targets=suggestion.ambiguous_targets,
                errors=errors,
            )
        applied_mapping = dict(suggestion.suggested_mapping)
        unmapped_cols = list(suggestion.unmapped_columns)
    else:
        # Validate explicit user mapping
        applied_mapping = {}
        seen_targets: dict[str, str] = {}
        for src_col, target in column_mapping.items():
            if src_col not in df.columns:
                errors.append(f"Mapped source column '{src_col}' does not exist in the file.")
                continue
            if target not in VALID_MAPPING_TARGETS:
                errors.append(
                    f"Invalid mapping target '{target}' for source column '{src_col}'."
                )
                continue
            if target in seen_targets:
                errors.append(
                    f"Duplicate mapping target '{target}' from '{seen_targets[target]}' and '{src_col}'."
                )
                continue
            seen_targets[target] = src_col
            applied_mapping[src_col] = target

        unmapped_cols = [str(c) for c in df.columns if str(c) not in applied_mapping]
        if errors:
            return ImportResult(
                ok=False,
                applied_mapping=applied_mapping,
                unmapped_columns=unmapped_cols,
                errors=errors,
            )

    if unmapped_cols:
        warnings.append(f"Unmapped source column(s) ignored: {unmapped_cols}.")

    # Build normalized DataFrame with mapped columns
    work = df[list(applied_mapping.keys())].rename(columns=applied_mapping).copy()

    # Date normalization
    if "shift_date" in work.columns:
        work["shift_date"] = _normalize_dates(
            work["shift_date"], opts.date_format, errors, conversions
        )
        if errors:
            return ImportResult(
                ok=False,
                applied_mapping=applied_mapping,
                unmapped_columns=unmapped_cols,
                conversions_applied=conversions,
                warnings=warnings,
                errors=errors,
            )

    # Unit conversions (only on present numeric columns)
    if opts.downtime_unit == "hours" and "downtime_min" in work.columns:
        vals = pd.to_numeric(work["downtime_min"], errors="coerce")
        if vals.isna().any() and work["downtime_min"].notna().any():
            errors.append("Cannot convert downtime_min from hours: non-numeric values present.")
        else:
            work["downtime_min"] = vals * 60.0
            conversions.append("Converted downtime_min from hours to minutes (x60).")

    if opts.scheduled_unit == "hours" and "scheduled_min" in work.columns:
        vals = pd.to_numeric(work["scheduled_min"], errors="coerce")
        if vals.isna().any() and work["scheduled_min"].notna().any():
            errors.append("Cannot convert scheduled_min from hours: non-numeric values present.")
        else:
            work["scheduled_min"] = vals * 60.0
            conversions.append("Converted scheduled_min from hours to minutes (x60).")

    if opts.cycle_time_unit == "minutes":
        for cyc_col in ("std_cycle_sec", "actual_cycle_sec"):
            if cyc_col in work.columns:
                vals = pd.to_numeric(work[cyc_col], errors="coerce")
                if vals.isna().any() and work[cyc_col].notna().any():
                    errors.append(
                        f"Cannot convert {cyc_col} from minutes: non-numeric values present."
                    )
                else:
                    work[cyc_col] = vals * 60.0
                    conversions.append(f"Converted {cyc_col} from minutes to seconds (x60).")

    if errors:
        return ImportResult(
            ok=False,
            applied_mapping=applied_mapping,
            unmapped_columns=unmapped_cols,
            conversions_applied=conversions,
            warnings=warnings,
            errors=errors,
        )

    # Derive defects from units_processed - good_units when defects is not mapped
    if "good_units" in work.columns:
        if "defects" in work.columns:
            warnings.append(
                "Both 'defects' and 'good_units' were mapped; using explicit 'defects' column."
            )
        elif "units_processed" in work.columns:
            tot = pd.to_numeric(work["units_processed"], errors="coerce")
            good = pd.to_numeric(work["good_units"], errors="coerce")
            if tot.isna().any() or good.isna().any():
                errors.append("Cannot derive defects: non-numeric values in units_processed or good_units.")
            elif (good < 0).any():
                errors.append("good_units cannot be negative.")
            elif (good > tot).any():
                errors.append("Invalid data: good_units cannot exceed units_processed.")
            elif ((good % 1) != 0).any():
                errors.append("good_units must contain whole numbers.")
            else:
                work["defects"] = (tot - good).astype("int64")
                conversions.append("Derived defects = units_processed - good_units.")
        work = work.drop(columns=["good_units"])

    if errors:
        return ImportResult(
            ok=False,
            applied_mapping=applied_mapping,
            unmapped_columns=unmapped_cols,
            conversions_applied=conversions,
            warnings=warnings,
            errors=errors,
        )

    # Check duplicate (shift_date, shift_id, stage) before validate()
    if all(c in work.columns for c in ("shift_date", "shift_id", "stage")):
        dup = work.duplicated(subset=["shift_date", "shift_id", "stage"], keep=False)
        if dup.any():
            errors.append(
                "Multiple records map to the same (shift_date, shift_id, stage). "
                "Machine-level or hourly aggregation is not supported yet; "
                "aggregate rows per stage per shift before importing."
            )
            return ImportResult(
                ok=False,
                applied_mapping=applied_mapping,
                unmapped_columns=unmapped_cols,
                conversions_applied=conversions,
                warnings=warnings,
                errors=errors,
            )

    val_res = validate(work)
    all_warnings = warnings + list(val_res.warnings)

    if not val_res.ok:
        return ImportResult(
            ok=False,
            applied_mapping=applied_mapping,
            unmapped_columns=unmapped_cols,
            conversions_applied=conversions,
            warnings=all_warnings,
            errors=list(val_res.errors),
            validation_result=val_res,
        )

    return ImportResult(
        ok=True,
        data=val_res.data,
        profile=val_res.profile,
        applied_mapping=applied_mapping,
        unmapped_columns=unmapped_cols,
        conversions_applied=conversions,
        warnings=all_warnings,
        errors=[],
        validation_result=val_res,
    )


def import_csv(
    source: Union[str, Path, IO],
    column_mapping: dict[str, str] | None = None,
    options: ImportOptions | None = None,
) -> ImportResult:
    """Read an external CSV file and convert/validate it into canonical format."""
    try:
        df = pd.read_csv(
            source,
            dtype=str,
            skipinitialspace=True,
            encoding="utf-8-sig",
            nrows=MAX_ROWS + 1,
        )
    except FileNotFoundError:
        return ImportResult(ok=False, errors=["File not found."])
    except pd.errors.EmptyDataError:
        return ImportResult(ok=False, errors=["The file is empty."])
    except UnicodeDecodeError:
        return ImportResult(
            ok=False, errors=["The file is not valid UTF-8 text. Save it as 'CSV UTF-8'."]
        )
    except (pd.errors.ParserError, ValueError, OSError) as exc:
        return ImportResult(ok=False, errors=[f"Could not read the file as CSV: {exc}"])

    return import_production_data(df, column_mapping=column_mapping, options=options)
