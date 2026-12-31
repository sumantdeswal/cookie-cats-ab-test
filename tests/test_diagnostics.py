"""Tests for SRM diagnostics, data quality profiling, balance, and MDE/power."""

from __future__ import annotations

import pandas as pd

from cookie_cats_ab.diagnostics import (
    check_engagement_balance,
    check_srm,
    compute_mde_and_power,
    summarize_data_quality,
)


def test_srm_passes_for_balanced_split(balanced_df: pd.DataFrame) -> None:
    srm = check_srm(balanced_df, expected_ratio=0.5, alpha=0.001)
    assert srm.total_count == len(balanced_df)
    assert not srm.srm_detected
    assert srm.p_value > 0.001


def test_srm_detects_imbalanced_split(srm_failing_df: pd.DataFrame) -> None:
    srm = check_srm(srm_failing_df, expected_ratio=0.5, alpha=0.001)
    assert srm.srm_detected
    assert srm.p_value < 0.001


def test_data_quality_and_engagement_balance(balanced_df: pd.DataFrame) -> None:
    quality = summarize_data_quality(balanced_df)
    assert quality.total_rows == len(balanced_df)
    assert quality.duplicate_users == 0
    assert quality.max_gamerounds == 49_854
    assert quality.zero_round_users > 0

    balance = check_engagement_balance(balanced_df)
    assert 0.0 <= balance.ks_p_value <= 1.0
    assert 0.0 <= balance.mw_p_value <= 1.0
    assert 0.0 < balance.reached_30_control_share < 1.0


def test_mde_decreases_as_sample_size_increases() -> None:
    small = compute_mde_and_power(n_control=5_000, n_treatment=5_000, baseline_rate=0.19)
    large = compute_mde_and_power(n_control=45_000, n_treatment=45_000, baseline_rate=0.19)
    assert small.mde_abs > large.mde_abs > 0.0
    assert not large.power_curve_df.empty
    assert (large.power_curve_df["power"] >= 0.0).all()
    assert (large.power_curve_df["power"] <= 1.0).all()
