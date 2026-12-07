"""Data quality and reliability reporting for Bottleneck Doctor (Phase 7.3).

Evaluates validated datasets and import results to produce a structured
DataQualityReport without silently replacing missing values with zeros.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

from src.schema import OPTIONAL_COLUMNS, DataProfile, ValidationResult


@dataclass(frozen=True)
class DataQualityReport:
    """Structured data-quality assessment for a validated production table."""

    quality_grade: str  # "High" | "Moderate" | "Limited"
    total_rows: int
    shift_count: int
    stage_count: int
    granularity: str
    completeness_pct: float
    available_signals: tuple[str, ...]
    missing_signals: tuple[str, ...]
    suspicious_findings: list[str] = field(default_factory=list)
    summary: str = ""

    def to_dict(self) -> dict[str, object]:
        """Return report fields as a plain dictionary."""
        return asdict(self)


def assess_data_quality(validation_result: ValidationResult) -> DataQualityReport:
    """Build a DataQualityReport from a successful ``ValidationResult``."""
    if not validation_result.ok or validation_result.data is None or validation_result.profile is None:
        raise ValueError("assess_data_quality requires a valid ValidationResult with data and profile.")

    df = validation_result.data
    profile: DataProfile = validation_result.profile

    signal_map = {
        "cycle_times": profile.has_cycle_times,
        "defects": profile.has_defects,
        "starvation": profile.has_starvation,
        "blocking": profile.has_blocking,
        "queue_end": profile.has_queue_end,
    }
    missing_signals = tuple(name for name, present in signal_map.items() if not present)

    # Completeness across the 15 canonical columns (9 mandatory + 6 optional)
    present_opt_count = sum(
        1 for col in OPTIONAL_COLUMNS if df[col].notna().all()
    )
    completeness_pct = ((9 + present_opt_count) / 15.0) * 100.0

    suspicious: list[str] = [
        w for w in validation_result.warnings
        if not w.startswith("Optional column(s) absent")
        and not w.startswith("Ignoring unrecognised")
    ]

    if len(missing_signals) == 0 and profile.shift_count >= 6 and not suspicious:
        grade = "High"
        summary = "All 15 canonical fields are populated with sufficient shifts for full diagnostics."
    elif len(missing_signals) <= 2 and profile.shift_count >= 3:
        grade = "Moderate"
        summary = (
            "Core capacity data is valid, but some optional signals or shift history "
            "are limited; dependent diagnostics are marked unavailable."
        )
    else:
        grade = "Limited"
        summary = (
            "Multiple optional operational signals are missing; only basic capacity "
            "and gross-throughput calculations are reliable."
        )

    return DataQualityReport(
        quality_grade=grade,
        total_rows=len(df),
        shift_count=profile.shift_count,
        stage_count=int(df["stage"].nunique()),
        granularity=profile.granularity,
        completeness_pct=completeness_pct,
        available_signals=profile.available_signals,
        missing_signals=missing_signals,
        suspicious_findings=suspicious,
        summary=summary,
    )
