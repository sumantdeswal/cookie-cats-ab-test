"""Frequentist, non-parametric, multiple-testing, and Bayesian A/B hypothesis tests."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import proportions_ztest

from cookie_cats_ab.data import CONTROL_GROUP, TREATMENT_GROUP


@dataclass(frozen=True)
class ProportionTestResult:
    """Frequentist hypothesis test results for a binary retention metric."""

    metric: str
    control_n: int
    control_success: int
    control_rate: float
    treatment_n: int
    treatment_success: int
    treatment_rate: float
    abs_diff: float
    rel_lift: float
    z_stat: float
    p_value: float
    adjusted_p_value: float
    ci_low: float
    ci_high: float
    chi2_stat: float
    chi2_p_value: float
    alpha: float
    significant_raw: bool
    significant_adjusted: bool


@dataclass(frozen=True)
class GameRoundsTestResult:
    """Parametric and non-parametric comparisons of continuous/count game rounds."""

    control_mean: float
    treatment_mean: float
    control_median: float
    treatment_median: float
    mean_diff: float
    welch_t_stat: float
    welch_p_value: float
    mw_u_stat: float
    mw_p_value: float


@dataclass(frozen=True)
class BayesianABResult:
    """Bayesian Beta-Binomial posterior evaluation for binary retention."""

    metric: str
    control_alpha: float
    control_beta: float
    treatment_alpha: float
    treatment_beta: float
    prob_treat_beats_control: float
    prob_control_beats_treat: float
    expected_loss_ship_treat: float
    expected_loss_keep_control: float
    credible_diff_mean: float
    credible_ci_low: float
    credible_ci_high: float
    diff_samples: np.ndarray


def two_proportion_z_test(
    metric: str,
    control_success: int,
    control_n: int,
    treatment_success: int,
    treatment_n: int,
    alpha: float = 0.05,
) -> ProportionTestResult:
    """Run a two-sided pooled Z-test and Pearson Chi-Square test for two proportions.

    Note: ``abs_diff`` and ``rel_lift`` are defined as ``treatment - control``
    (i.e. ``gate_40 - gate_30``), so negative values mean ``gate_40`` performed worse.
    """
    if control_n <= 0 or treatment_n <= 0:
        raise ValueError("Both sample sizes must be strictly positive.")

    p_ctrl = control_success / control_n
    p_treat = treatment_success / treatment_n
    abs_diff = p_treat - p_ctrl
    rel_lift = abs_diff / p_ctrl if p_ctrl > 0 else 0.0

    # Order [treatment, control] so Z-stat sign matches (treatment - control)
    z_stat, p_val = proportions_ztest(
        count=np.array([treatment_success, control_success]),
        nobs=np.array([treatment_n, control_n]),
        alternative="two-sided",
    )

    # Unpooled Wald confidence interval for the difference (p_treat - p_ctrl)
    se_unpooled = float(
        np.sqrt(p_ctrl * (1.0 - p_ctrl) / control_n + p_treat * (1.0 - p_treat) / treatment_n)
    )
    z_crit = float(stats.norm.ppf(1.0 - alpha / 2.0))
    ci_low = abs_diff - z_crit * se_unpooled
    ci_high = abs_diff + z_crit * se_unpooled

    contingency = np.array(
        [
            [treatment_success, treatment_n - treatment_success],
            [control_success, control_n - control_success],
        ]
    )
    chi2_stat, chi2_p, _, _ = stats.chi2_contingency(contingency, correction=False)

    return ProportionTestResult(
        metric=metric,
        control_n=control_n,
        control_success=control_success,
        control_rate=p_ctrl,
        treatment_n=treatment_n,
        treatment_success=treatment_success,
        treatment_rate=p_treat,
        abs_diff=abs_diff,
        rel_lift=rel_lift,
        z_stat=float(z_stat),
        p_value=float(p_val),
        adjusted_p_value=float(p_val),
        ci_low=float(ci_low),
        ci_high=float(ci_high),
        chi2_stat=float(chi2_stat),
        chi2_p_value=float(chi2_p),
        alpha=alpha,
        significant_raw=bool(p_val < alpha),
        significant_adjusted=bool(p_val < alpha),
    )


def run_retention_hypothesis_tests(
    df: pd.DataFrame,
    alpha: float = 0.05,
    correction_method: str = "holm",
) -> dict[str, ProportionTestResult]:
    """Run hypothesis tests for retention_1 and retention_7 with multiplicity correction."""
    ctrl_df = df.loc[df["version"] == CONTROL_GROUP]
    treat_df = df.loc[df["version"] == TREATMENT_GROUP]

    metrics = ("retention_1", "retention_7")
    raw_results: list[ProportionTestResult] = []
    for metric in metrics:
        res = two_proportion_z_test(
            metric=metric,
            control_success=int(ctrl_df[metric].sum()),
            control_n=len(ctrl_df),
            treatment_success=int(treat_df[metric].sum()),
            treatment_n=len(treat_df),
            alpha=alpha,
        )
        raw_results.append(res)

    p_values = [r.p_value for r in raw_results]
    reject, adj_p, _, _ = multipletests(p_values, alpha=alpha, method=correction_method)

    corrected: dict[str, ProportionTestResult] = {}
    for res, is_rej, adj in zip(raw_results, reject, adj_p, strict=True):
        corrected[res.metric] = ProportionTestResult(
            metric=res.metric,
            control_n=res.control_n,
            control_success=res.control_success,
            control_rate=res.control_rate,
            treatment_n=res.treatment_n,
            treatment_success=res.treatment_success,
            treatment_rate=res.treatment_rate,
            abs_diff=res.abs_diff,
            rel_lift=res.rel_lift,
            z_stat=res.z_stat,
            p_value=res.p_value,
            adjusted_p_value=float(adj),
            ci_low=res.ci_low,
            ci_high=res.ci_high,
            chi2_stat=res.chi2_stat,
            chi2_p_value=res.chi2_p_value,
            alpha=alpha,
            significant_raw=res.significant_raw,
            significant_adjusted=bool(is_rej),
        )
    return corrected


def gamerounds_comparison_tests(df: pd.DataFrame) -> GameRoundsTestResult:
    """Compare ``sum_gamerounds`` across variants using Welch's t-test and Mann-Whitney U."""
    ctrl = df.loc[df["version"] == CONTROL_GROUP, "sum_gamerounds"].to_numpy(dtype=np.float64)
    treat = df.loc[df["version"] == TREATMENT_GROUP, "sum_gamerounds"].to_numpy(dtype=np.float64)

    t_stat, t_p = stats.ttest_ind(treat, ctrl, equal_var=False)
    u_stat, u_p = stats.mannwhitneyu(treat, ctrl, alternative="two-sided")

    ctrl_mean = float(np.mean(ctrl))
    treat_mean = float(np.mean(treat))

    return GameRoundsTestResult(
        control_mean=ctrl_mean,
        treatment_mean=treat_mean,
        control_median=float(np.median(ctrl)),
        treatment_median=float(np.median(treat)),
        mean_diff=treat_mean - ctrl_mean,
        welch_t_stat=float(t_stat),
        welch_p_value=float(t_p),
        mw_u_stat=float(u_stat),
        mw_p_value=float(u_p),
    )


def bayesian_beta_binomial_ab(
    metric: str,
    control_success: int,
    control_n: int,
    treatment_success: int,
    treatment_n: int,
    prior_alpha: float = 1.0,
    prior_beta: float = 1.0,
    n_draws: int = 100_000,
    ci_level: float = 0.95,
    seed: int = 42,
) -> BayesianABResult:
    """Evaluate posterior probability of superiority and expected loss via Beta-Binomial conjugate."""
    if control_n <= 0 or treatment_n <= 0:
        raise ValueError("Sample sizes must be positive.")

    ctrl_a = prior_alpha + control_success
    ctrl_b = prior_beta + (control_n - control_success)
    treat_a = prior_alpha + treatment_success
    treat_b = prior_beta + (treatment_n - treatment_success)

    rng = np.random.default_rng(seed)
    ctrl_samples = rng.beta(ctrl_a, ctrl_b, size=n_draws)
    treat_samples = rng.beta(treat_a, treat_b, size=n_draws)
    diff_samples = treat_samples - ctrl_samples

    alpha_tail = (1.0 - ci_level) / 2.0
    ci_low, ci_high = np.quantile(diff_samples, [alpha_tail, 1.0 - alpha_tail])

    return BayesianABResult(
        metric=metric,
        control_alpha=float(ctrl_a),
        control_beta=float(ctrl_b),
        treatment_alpha=float(treat_a),
        treatment_beta=float(treat_b),
        prob_treat_beats_control=float(np.mean(diff_samples > 0.0)),
        prob_control_beats_treat=float(np.mean(diff_samples < 0.0)),
        expected_loss_ship_treat=float(np.mean(np.maximum(ctrl_samples - treat_samples, 0.0))),
        expected_loss_keep_control=float(np.mean(np.maximum(treat_samples - ctrl_samples, 0.0))),
        credible_diff_mean=float(np.mean(diff_samples)),
        credible_ci_low=float(ci_low),
        credible_ci_high=float(ci_high),
        diff_samples=diff_samples,
    )
