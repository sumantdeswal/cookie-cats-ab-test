"""Experiment integrity diagnostics: SRM, data quality, balance checks, and power/MDE."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import proportion_effectsize, proportions_ztest

from cookie_cats_ab.data import CONTROL_GROUP, TREATMENT_GROUP


@dataclass(frozen=True)
class SRMResult:
    """Results from a Sample Ratio Mismatch (SRM) Chi-Square goodness-of-fit test."""

    control_count: int
    treatment_count: int
    total_count: int
    control_share: float
    treatment_share: float
    expected_ratio: float
    chi2_stat: float
    p_value: float
    alpha: float
    srm_detected: bool


@dataclass(frozen=True)
class DataQualitySummary:
    """High-level dataset quality and outlier profile."""

    total_rows: int
    unique_users: int
    duplicate_users: int
    missing_values: int
    zero_round_users: int
    zero_round_share: float
    max_gamerounds: int
    p99_gamerounds: float
    p999_gamerounds: float
    extreme_outlier_count: int


@dataclass(frozen=True)
class EngagementBalanceResult:
    """Comparison of game-round engagement distributions across control and treatment."""

    control_stats: dict[str, float]
    treatment_stats: dict[str, float]
    ks_stat: float
    ks_p_value: float
    mw_stat: float
    mw_p_value: float
    reached_30_control_share: float
    reached_30_treatment_share: float
    reached_30_p_value: float


@dataclass(frozen=True)
class PowerAnalysisResult:
    """Minimum Detectable Effect (MDE) and power curve for retention tests."""

    baseline_rate: float
    n_control: int
    n_treatment: int
    alpha: float
    target_power: float
    cohens_h: float
    mde_abs: float
    mde_rel: float
    power_curve_df: pd.DataFrame


def check_srm(
    df: pd.DataFrame,
    expected_ratio: float = 0.5,
    alpha: float = 0.001,
) -> SRMResult:
    """Run a Chi-Square goodness-of-fit test for Sample Ratio Mismatch (SRM).

    Industry experimentation platforms typically use a strict threshold (``alpha=0.001``)
    to avoid false-positive SRM alarms while catching broken randomization early.
    """
    if not 0.0 < expected_ratio < 1.0:
        raise ValueError("expected_ratio must be strictly between 0 and 1.")

    counts = df["version"].value_counts()
    n_control = int(counts.get(CONTROL_GROUP, 0))
    n_treatment = int(counts.get(TREATMENT_GROUP, 0))
    total = n_control + n_treatment
    if total == 0:
        raise ValueError("No valid experiment rows found for SRM check.")

    expected = np.array([total * expected_ratio, total * (1.0 - expected_ratio)], dtype=np.float64)
    observed = np.array([n_control, n_treatment], dtype=np.float64)
    chi2_stat, p_value = stats.chisquare(f_obs=observed, f_exp=expected)

    return SRMResult(
        control_count=n_control,
        treatment_count=n_treatment,
        total_count=total,
        control_share=n_control / total,
        treatment_share=n_treatment / total,
        expected_ratio=expected_ratio,
        chi2_stat=float(chi2_stat),
        p_value=float(p_value),
        alpha=alpha,
        srm_detected=bool(p_value < alpha),
    )


def summarize_data_quality(df: pd.DataFrame) -> DataQualitySummary:
    """Summarize duplicates, missingness, zero-round installs, and extreme outliers."""
    total_rows = int(len(df))
    unique_users = int(df["userid"].nunique())
    duplicate_users = total_rows - unique_users
    missing_values = int(df.isna().sum().sum())
    zero_round_users = int((df["sum_gamerounds"] == 0).sum())
    p99 = float(df["sum_gamerounds"].quantile(0.99))
    p999 = float(df["sum_gamerounds"].quantile(0.999))
    extreme_outlier_count = int((df["sum_gamerounds"] > p999).sum())

    return DataQualitySummary(
        total_rows=total_rows,
        unique_users=unique_users,
        duplicate_users=duplicate_users,
        missing_values=missing_values,
        zero_round_users=zero_round_users,
        zero_round_share=zero_round_users / total_rows if total_rows else 0.0,
        max_gamerounds=int(df["sum_gamerounds"].max()),
        p99_gamerounds=p99,
        p999_gamerounds=p999,
        extreme_outlier_count=extreme_outlier_count,
    )


def _group_round_stats(series: pd.Series) -> dict[str, float]:
    return {
        "count": float(len(series)),
        "mean": float(series.mean()),
        "std": float(series.std(ddof=1)),
        "median": float(series.median()),
        "p75": float(series.quantile(0.75)),
        "p90": float(series.quantile(0.90)),
        "p99": float(series.quantile(0.99)),
        "max": float(series.max()),
        "zero_round_share": float((series == 0).mean()),
        "reached_30_share": float((series >= 30).mean()),
    }


def check_engagement_balance(df: pd.DataFrame) -> EngagementBalanceResult:
    """Compare game-round engagement distributions and gate-30 reach across variants."""
    ctrl = df.loc[df["version"] == CONTROL_GROUP, "sum_gamerounds"]
    treat = df.loc[df["version"] == TREATMENT_GROUP, "sum_gamerounds"]

    if ctrl.empty or treat.empty:
        raise ValueError("Both control and treatment groups must be non-empty.")

    ks_stat, ks_p = stats.ks_2samp(ctrl.to_numpy(), treat.to_numpy())
    mw_stat, mw_p = stats.mannwhitneyu(ctrl.to_numpy(), treat.to_numpy(), alternative="two-sided")

    ctrl_reached = int((ctrl >= 30).sum())
    treat_reached = int((treat >= 30).sum())
    if (ctrl_reached == 0 and treat_reached == 0) or (
        ctrl_reached == len(ctrl) and treat_reached == len(treat)
    ):
        reached_p = 1.0
    else:
        _, reached_p = proportions_ztest(
            count=np.array([ctrl_reached, treat_reached]),
            nobs=np.array([len(ctrl), len(treat)]),
        )

    return EngagementBalanceResult(
        control_stats=_group_round_stats(ctrl),
        treatment_stats=_group_round_stats(treat),
        ks_stat=float(ks_stat),
        ks_p_value=float(ks_p),
        mw_stat=float(mw_stat),
        mw_p_value=float(mw_p),
        reached_30_control_share=ctrl_reached / len(ctrl),
        reached_30_treatment_share=treat_reached / len(treat),
        reached_30_p_value=float(reached_p),
    )


def compute_mde_and_power(
    n_control: int,
    n_treatment: int,
    baseline_rate: float,
    alpha: float = 0.05,
    target_power: float = 0.80,
) -> PowerAnalysisResult:
    """Calculate the two-proportion Minimum Detectable Effect (MDE) and power curve."""
    if n_control <= 0 or n_treatment <= 0:
        raise ValueError("Sample sizes n_control and n_treatment must be positive.")
    if not 0.0 < baseline_rate < 1.0:
        raise ValueError("baseline_rate must be strictly between 0 and 1.")

    analysis = NormalIndPower()
    ratio = n_treatment / n_control
    cohens_h = float(
        analysis.solve_power(
            effect_size=None,
            nobs1=n_control,
            alpha=alpha,
            power=target_power,
            ratio=ratio,
            alternative="two-sided",
        )
    )

    # Invert Cohen's h = 2*arcsin(sqrt(p2)) - 2*arcsin(sqrt(p1))
    base_angle = float(np.arcsin(np.sqrt(baseline_rate)))
    target_angle = min(np.pi / 2.0, base_angle + cohens_h / 2.0)
    p_mde = float(np.sin(target_angle) ** 2)
    mde_abs = p_mde - baseline_rate
    mde_rel = mde_abs / baseline_rate

    abs_lifts = np.linspace(0.001, 0.025, 49)
    curve_rows: list[dict[str, Any]] = []
    for lift in abs_lifts:
        candidate_p = min(0.999, baseline_rate + float(lift))
        h = float(proportion_effectsize(candidate_p, baseline_rate))
        pwr = float(
            analysis.power(
                effect_size=h,
                nobs1=n_control,
                alpha=alpha,
                ratio=ratio,
                alternative="two-sided",
            )
        )
        curve_rows.append(
            {
                "abs_lift": float(lift),
                "abs_lift_pp": float(lift * 100.0),
                "rel_lift_pct": float((lift / baseline_rate) * 100.0),
                "power": pwr,
            }
        )

    return PowerAnalysisResult(
        baseline_rate=baseline_rate,
        n_control=n_control,
        n_treatment=n_treatment,
        alpha=alpha,
        target_power=target_power,
        cohens_h=cohens_h,
        mde_abs=mde_abs,
        mde_rel=mde_rel,
        power_curve_df=pd.DataFrame(curve_rows),
    )
