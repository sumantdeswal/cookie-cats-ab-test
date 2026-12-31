"""Tests for frequentist, multiplicity-corrected, and Bayesian hypothesis tests."""

from __future__ import annotations

import numpy as np
import pandas as pd

from cookie_cats_ab.stats_tests import (
    bayesian_beta_binomial_ab,
    gamerounds_comparison_tests,
    run_retention_hypothesis_tests,
    two_proportion_z_test,
)


def test_two_proportion_z_test_exact_properties() -> None:
    res = two_proportion_z_test(
        metric="retention_7",
        control_success=2_000,
        control_n=10_000,
        treatment_success=1_800,
        treatment_n=10_000,
        alpha=0.05,
    )
    assert np.isclose(res.control_rate, 0.20)
    assert np.isclose(res.treatment_rate, 0.18)
    assert np.isclose(res.abs_diff, -0.02)
    assert res.z_stat < 0.0
    assert res.p_value < 0.001
    assert np.isclose(res.z_stat**2, res.chi2_stat, rtol=1e-4)
    assert res.ci_low < res.abs_diff < res.ci_high < 0.0


def test_holm_bonferroni_adjustment(balanced_df: pd.DataFrame) -> None:
    results = run_retention_hypothesis_tests(balanced_df, alpha=0.05, correction_method="holm")
    assert set(results.keys()) == {"retention_1", "retention_7"}
    for res in results.values():
        assert res.adjusted_p_value >= res.p_value
    assert results["retention_7"].significant_adjusted
    assert results["retention_7"].abs_diff < 0.0


def test_bayesian_and_gamerounds_tests(balanced_df: pd.DataFrame) -> None:
    tests = run_retention_hypothesis_tests(balanced_df)
    d7 = tests["retention_7"]
    bayes = bayesian_beta_binomial_ab(
        metric="retention_7",
        control_success=d7.control_success,
        control_n=d7.control_n,
        treatment_success=d7.treatment_success,
        treatment_n=d7.treatment_n,
        n_draws=20_000,
        seed=42,
    )
    assert np.isclose(bayes.prob_treat_beats_control + bayes.prob_control_beats_treat, 1.0, atol=1e-3)
    assert bayes.prob_control_beats_treat > 0.95
    assert bayes.expected_loss_ship_treat > bayes.expected_loss_keep_control

    rounds = gamerounds_comparison_tests(balanced_df)
    assert rounds.control_median >= 0.0
    assert 0.0 <= rounds.mw_p_value <= 1.0
    assert 0.0 <= rounds.welch_p_value <= 1.0
