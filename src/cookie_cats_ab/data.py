"""Data loading, schema validation, filtering, and synthetic fixture generation."""

from __future__ import annotations

from pathlib import Path
from typing import IO, Any, Literal

import numpy as np
import pandas as pd

CONTROL_GROUP = "gate_30"
TREATMENT_GROUP = "gate_40"
EXPECTED_COLUMNS = ("userid", "version", "sum_gamerounds", "retention_1", "retention_7")

OutlierStrategy = Literal["none", "remove_p999", "winsorize_999"]
CohortSegment = Literal["all", "reached_gate_30"]


class DataValidationError(ValueError):
    """Raised when the Cookie Cats dataset fails schema or integrity validation."""


def _coerce_bool_series(series: pd.Series, column_name: str) -> pd.Series:
    """Convert boolean, 0/1 numeric, or 'true'/'false' string values into clean bools."""
    if series.isna().any():
        raise DataValidationError(f"Column '{column_name}' contains missing values.")

    if pd.api.types.is_bool_dtype(series):
        return series.astype(bool)

    if pd.api.types.is_numeric_dtype(series):
        unique_vals = set(series.unique().tolist())
        if not unique_vals.issubset({0, 1}):
            raise DataValidationError(
                f"Numeric column '{column_name}' must contain only 0/1, found {sorted(unique_vals)}."
            )
        return series.astype(int).astype(bool)

    normalized = series.astype(str).str.strip().str.lower()
    mapping = {"true": True, "false": False, "1": True, "0": False}
    invalid = set(normalized.unique().tolist()) - set(mapping.keys())
    if invalid:
        raise DataValidationError(
            f"Column '{column_name}' contains unrecognized boolean values: {sorted(invalid)}."
        )
    return normalized.map(mapping).astype(bool)


def load_cookie_cats(source: str | Path | IO[bytes] | IO[str]) -> pd.DataFrame:
    """Load and validate the Cookie Cats A/B test dataset.

    Parameters
    ----------
    source:
        Filesystem path or file-like stream pointing to ``cookie_cats.csv``.

    Returns
    -------
    pd.DataFrame
        Validated DataFrame with standardized dtypes.
    """
    if isinstance(source, (str, Path)):
        path = Path(source)
        if not path.exists():
            raise FileNotFoundError(f"Dataset file not found: {path}")
        df = pd.read_csv(path)
    else:
        df = pd.read_csv(source)

    if df.empty:
        raise DataValidationError("Dataset is empty.")

    missing_cols = [col for col in EXPECTED_COLUMNS if col not in df.columns]
    if missing_cols:
        raise DataValidationError(f"Missing required columns: {missing_cols}")

    df = df.loc[:, list(EXPECTED_COLUMNS)].copy()

    if df["userid"].isna().any() or df["version"].isna().any():
        raise DataValidationError("Columns 'userid' and 'version' must not contain missing values.")

    df["userid"] = pd.to_numeric(df["userid"], errors="raise").astype("int64")
    df["version"] = df["version"].astype(str).str.strip()

    unexpected_versions = set(df["version"].unique().tolist()) - {CONTROL_GROUP, TREATMENT_GROUP}
    if unexpected_versions:
        raise DataValidationError(
            f"Unexpected experiment versions found: {sorted(unexpected_versions)}. "
            f"Expected only {[CONTROL_GROUP, TREATMENT_GROUP]}."
        )

    df["sum_gamerounds"] = pd.to_numeric(df["sum_gamerounds"], errors="coerce")
    if df["sum_gamerounds"].isna().any():
        raise DataValidationError("Column 'sum_gamerounds' contains non-numeric or missing values.")
    if (df["sum_gamerounds"] < 0).any():
        raise DataValidationError("Column 'sum_gamerounds' contains negative values.")
    df["sum_gamerounds"] = df["sum_gamerounds"].astype("int64")

    df["retention_1"] = _coerce_bool_series(df["retention_1"], "retention_1")
    df["retention_7"] = _coerce_bool_series(df["retention_7"], "retention_7")

    return df


def apply_analysis_filters(
    df: pd.DataFrame,
    outlier_strategy: OutlierStrategy = "none",
    segment: CohortSegment = "all",
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Apply optional outlier handling and cohort segmentation for sensitivity checks.

    Parameters
    ----------
    df:
        Validated Cookie Cats DataFrame.
    outlier_strategy:
        ``'none'`` keeps all rows, ``'remove_p999'`` excludes rows above the 99.9th
        percentile of ``sum_gamerounds``, and ``'winsorize_999'`` caps ``sum_gamerounds``
        at the 99.9th percentile.
    segment:
        ``'all'`` runs Intent-to-Treat across all randomized players; ``'reached_gate_30'``
        restricts to players with ``sum_gamerounds >= 30`` as a diagnostic exposure check.
    """
    if outlier_strategy not in {"none", "remove_p999", "winsorize_999"}:
        raise ValueError(f"Unsupported outlier_strategy: {outlier_strategy}")
    if segment not in {"all", "reached_gate_30"}:
        raise ValueError(f"Unsupported segment: {segment}")

    filtered = df.copy()
    initial_rows = len(filtered)
    p999_cutoff = float(filtered["sum_gamerounds"].quantile(0.999))
    outliers_affected = int((filtered["sum_gamerounds"] > p999_cutoff).sum())

    if outlier_strategy == "remove_p999":
        filtered = filtered.loc[filtered["sum_gamerounds"] <= p999_cutoff].copy()
    elif outlier_strategy == "winsorize_999":
        filtered["sum_gamerounds"] = filtered["sum_gamerounds"].clip(upper=int(round(p999_cutoff)))

    rows_after_outlier = len(filtered)

    if segment == "reached_gate_30":
        filtered = filtered.loc[filtered["sum_gamerounds"] >= 30].copy()

    metadata: dict[str, Any] = {
        "initial_rows": initial_rows,
        "rows_after_outlier": rows_after_outlier,
        "final_rows": len(filtered),
        "p999_cutoff": p999_cutoff,
        "outliers_affected": outliers_affected,
        "outlier_strategy": outlier_strategy,
        "segment": segment,
    }
    return filtered, metadata


def generate_synthetic_cookie_cats(
    n_users: int = 20_000,
    seed: int = 42,
    control_share: float = 0.5,
    d1_control: float = 0.448,
    d1_treatment: float = 0.442,
    d7_control: float = 0.190,
    d7_treatment: float = 0.182,
    include_extreme_outlier: bool = True,
) -> pd.DataFrame:
    """Generate a realistic synthetic dataset matching the Cookie Cats schema.

    Useful for deterministic unit tests and offline demo fallback before downloading
    ``cookie_cats.csv`` from Kaggle.
    """
    rng = np.random.default_rng(seed)
    versions = rng.choice(
        [CONTROL_GROUP, TREATMENT_GROUP],
        size=n_users,
        p=[control_share, 1.0 - control_share],
    )
    userids = np.arange(1000, 1000 + n_users, dtype=np.int64)

    # Right-skewed game rounds approximating mobile-game session counts
    gamerounds = np.floor(rng.pareto(a=1.6, size=n_users) * 18.0).astype(np.int64)
    zero_mask = rng.random(n_users) < 0.044
    gamerounds[zero_mask] = 0

    if include_extreme_outlier and n_users > 10:
        control_indices = np.flatnonzero(versions == CONTROL_GROUP)
        if len(control_indices) > 0:
            gamerounds[control_indices[0]] = 49_854

    is_treat = versions == TREATMENT_GROUP
    p_d1 = np.where(is_treat, d1_treatment, d1_control)
    p_d7 = np.where(is_treat, d7_treatment, d7_control)

    # Correlate retention modestly with rounds played while matching target group rates
    round_boost = np.tanh(gamerounds / 80.0) - np.mean(np.tanh(gamerounds / 80.0))
    p_d1_adj = np.clip(p_d1 + 0.15 * round_boost, 0.01, 0.99)
    p_d7_adj = np.clip(p_d7 + 0.12 * round_boost, 0.01, 0.99)

    retention_1 = rng.random(n_users) < p_d1_adj
    retention_7 = rng.random(n_users) < p_d7_adj

    return pd.DataFrame(
        {
            "userid": userids,
            "version": versions,
            "sum_gamerounds": gamerounds,
            "retention_1": retention_1,
            "retention_7": retention_7,
        }
    )
