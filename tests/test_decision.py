"""Tests for automated Ship / No-Ship decision logic and Markdown report generation."""

from __future__ import annotations

import pandas as pd

from cookie_cats_ab.bootstrap import bootstrap_metric_difference
from cookie_cats_ab.decision import evaluate_ship_decision, render_markdown_report
from cookie_cats_ab.diagnostics import (
    check_engagement_balance,
    check_srm,
    compute_mde_and_power,
    summarize_data_quality,
)
from cookie_cats_ab.stats_tests import (
    bayesian_beta_binomial_ab,
    gamerounds_comparison_tests,
    run_retention_hypothesis_tests,
)


def _run_decision(df: pd.DataFrame):
    srm = check_srm(df)
    tests = run_retention_hypothesis_tests(df)
    d1 = tests["retention_1"]
    d7 = tests["retention_7"]
    d1_boot = bootstrap_metric_difference(df, "retention_1", n_boot=2_000, seed=42)
    d7_boot = bootstrap_metric_difference(df, "retention_7", n_boot=2_000, seed=42)
    d7_bayes = bayesian_beta_binomial_ab(
        "retention_7",
        d7.control_success,
        d7.control_n,
        d7.treatment_success,
        d7.treatment_n,
        n_draws=10_000,
        seed=42,
    )
    rounds = gamerounds_comparison_tests(df)
    decision = evaluate_ship_decision(srm, d1, d7, d1_boot, d7_boot, d7_bayes, rounds)
    return srm, d1, d7, d1_boot, d7_boot, d7_bayes, rounds, decision


def test_decision_rejects_ship_on_srm_failure(srm_failing_df: pd.DataFrame) -> None:
    _, _, _, _, _, _, _, decision = _run_decision(srm_failing_df)
    assert not decision.ship_recommended
    assert "SRM" in decision.verdict


def test_decision_rejects_ship_when_gate_40_hurts_d7(balanced_df: pd.DataFrame) -> None:
    srm, d1, d7, d1_boot, d7_boot, d7_bayes, rounds, decision = _run_decision(balanced_df)
    assert not decision.ship_recommended
    assert "DO NOT SHIP" in decision.verdict

    md = render_markdown_report(
        quality=summarize_data_quality(balanced_df),
        srm=srm,
        balance=check_engagement_balance(balanced_df),
        power_d7=compute_mde_and_power(d7.control_n, d7.treatment_n, d7.control_rate),
        d1_test=d1,
        d7_test=d7,
        d1_boot=d1_boot,
        d7_boot=d7_boot,
        d7_bayes=d7_bayes,
        rounds_test=rounds,
        decision=decision,
    )
    assert "Cookie Cats A/B Test Analysis Report" in md
    assert "DO NOT SHIP" in md


def test_decision_recommends_ship_when_gate_40_lifts_d7(positive_lift_df: pd.DataFrame) -> None:
    _, _, _, _, _, _, _, decision = _run_decision(positive_lift_df)
    assert decision.ship_recommended
    assert "SHIP gate_40" in decision.verdict
