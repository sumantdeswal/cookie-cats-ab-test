"""Tests for bootstrap confidence intervals."""

from __future__ import annotations

import numpy as np
import pandas as pd

from cookie_cats_ab.bootstrap import bootstrap_binary_retention, bootstrap_metric_difference


def test_bootstrap_binary_is_reproducible_and_centered() -> None:
    res1 = bootstrap_binary_retention(
        metric="retention_7",
        control_success=1_900,
        control_n=10_000,
        treatment_success=1_750,
        treatment_n=10_000,
        n_boot=4_000,
        seed=123,
    )
    res2 = bootstrap_binary_retention(
        metric="retention_7",
        control_success=1_900,
        control_n=10_000,
        treatment_success=1_750,
        treatment_n=10_000,
        n_boot=4_000,
        seed=123,
    )
    assert np.allclose(res1.diffs, res2.diffs)
    assert res1.ci_low < res1.observed_diff < res1.ci_high < 0.0
    assert np.isclose(res1.boot_mean_diff, res1.observed_diff, atol=1e-3)


def test_bootstrap_metric_difference_continuous_median(balanced_df: pd.DataFrame) -> None:
    res = bootstrap_metric_difference(
        balanced_df,
        metric="sum_gamerounds",
        stat="median",
        n_boot=500,
        ci_level=0.95,
        seed=42,
        batch_size=250,
    )
    assert len(res.diffs) == 500
    assert res.ci_low <= res.observed_diff <= res.ci_high
