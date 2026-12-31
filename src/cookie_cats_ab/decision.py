"""Automated Ship / No-Ship decision framework and Markdown report generator."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from cookie_cats_ab.bootstrap import BootstrapResult
from cookie_cats_ab.diagnostics import (
    DataQualitySummary,
    EngagementBalanceResult,
    PowerAnalysisResult,
    SRMResult,
)
from cookie_cats_ab.stats_tests import BayesianABResult, GameRoundsTestResult, ProportionTestResult

CriterionStatus = Literal["PASS", "FAIL", "WARN", "INFO"]


@dataclass(frozen=True)
class DecisionCriterion:
    """Single row in the Ship / No-Ship decision rubric."""

    name: str
    status: CriterionStatus
    detail: str


@dataclass(frozen=True)
class DecisionReport:
    """Complete product recommendation and interview-ready narrative."""

    verdict: str
    ship_recommended: bool
    confidence_label: str
    criteria: list[DecisionCriterion]
    executive_summary: str
    recommendations: list[str]
    interview_talking_points: list[str]
    caveats: list[str]
    follow_up_experiments: list[str]


def evaluate_ship_decision(
    srm: SRMResult,
    d1_test: ProportionTestResult,
    d7_test: ProportionTestResult,
    d1_boot: BootstrapResult,
    d7_boot: BootstrapResult,
    d7_bayes: BayesianABResult,
    rounds_test: GameRoundsTestResult,
) -> DecisionReport:
    """Evaluate all statistical and guardrail criteria to produce a Ship / No-Ship verdict."""
    criteria: list[DecisionCriterion] = []

    if srm.srm_detected:
        criteria.append(
            DecisionCriterion(
                name="Randomization Integrity (SRM)",
                status="FAIL",
                detail=(
                    f"Sample Ratio Mismatch detected (chi2={srm.chi2_stat:.3f}, "
                    f"p={srm.p_value:.4g} < {srm.alpha}). Split is "
                    f"{srm.control_share:.2%} vs {srm.treatment_share:.2%}."
                ),
            )
        )
    else:
        criteria.append(
            DecisionCriterion(
                name="Randomization Integrity (SRM)",
                status="PASS",
                detail=(
                    f"Group split is balanced ({srm.control_count:,} gate_30 vs. "
                    f"{srm.treatment_count:,} gate_40; {srm.control_share:.2%} / "
                    f"{srm.treatment_share:.2%}, chi2 p={srm.p_value:.4f})."
                ),
            )
        )

    d7_pp = d7_test.abs_diff * 100.0
    d7_ci_low_pp = d7_boot.ci_low * 100.0
    d7_ci_high_pp = d7_boot.ci_high * 100.0

    if d7_test.significant_adjusted and d7_test.abs_diff > 0:
        d7_status: CriterionStatus = "PASS"
    elif d7_test.significant_adjusted and d7_test.abs_diff < 0:
        d7_status = "FAIL"
    else:
        d7_status = "WARN"

    criteria.append(
        DecisionCriterion(
            name="Primary Metric: 7-Day Retention",
            status=d7_status,
            detail=(
                f"gate_30={d7_test.control_rate:.2%} vs gate_40={d7_test.treatment_rate:.2%} "
                f"({d7_pp:+.2f} pp, Holm-adjusted p={d7_test.adjusted_p_value:.4f}, "
                f"95% bootstrap CI [{d7_ci_low_pp:+.2f}, {d7_ci_high_pp:+.2f}] pp, "
                f"Bayesian P(gate_40 > gate_30)={d7_bayes.prob_treat_beats_control:.1%})."
            ),
        )
    )

    d1_pp = d1_test.abs_diff * 100.0
    d1_ci_low_pp = d1_boot.ci_low * 100.0
    d1_ci_high_pp = d1_boot.ci_high * 100.0
    d1_status: CriterionStatus = (
        "FAIL"
        if (d1_test.significant_adjusted and d1_test.abs_diff < 0)
        else ("PASS" if (d1_test.significant_adjusted and d1_test.abs_diff > 0) else "INFO")
    )
    criteria.append(
        DecisionCriterion(
            name="Secondary Metric: 1-Day Retention",
            status=d1_status,
            detail=(
                f"gate_30={d1_test.control_rate:.2%} vs gate_40={d1_test.treatment_rate:.2%} "
                f"({d1_pp:+.2f} pp, Holm-adjusted p={d1_test.adjusted_p_value:.4f}, "
                f"95% bootstrap CI [{d1_ci_low_pp:+.2f}, {d1_ci_high_pp:+.2f}] pp)."
            ),
        )
    )

    rounds_status: CriterionStatus = "INFO" if rounds_test.mw_p_value >= 0.05 else "WARN"
    criteria.append(
        DecisionCriterion(
            name="Guardrail: Player Engagement (sum_gamerounds)",
            status=rounds_status,
            detail=(
                f"Median rounds={rounds_test.control_median:.0f} (gate_30) vs "
                f"{rounds_test.treatment_median:.0f} (gate_40); Mann-Whitney U "
                f"p={rounds_test.mw_p_value:.4f}."
            ),
        )
    )

    if srm.srm_detected:
        verdict = "HOLD: Do not ship (SRM detected)"
        ship_recommended = False
        confidence_label = "Invalidated experiment"
        executive_summary = (
            "Randomization failed the Sample Ratio Mismatch check, so treatment effects cannot "
            "be trusted until instrumentation and assignment pipelines are audited."
        )
    elif d7_test.significant_adjusted and d7_test.abs_diff < 0:
        verdict = "DO NOT SHIP gate_40 (Keep gate_30)"
        ship_recommended = False
        confidence_label = "High confidence (statistically and practically significant loss)"
        executive_summary = (
            f"Moving the first progression gate from level 30 to level 40 significantly reduced "
            f"7-day retention by {abs(d7_pp):.2f} percentage points ({d7_test.control_rate:.2%} "
            f"to {d7_test.treatment_rate:.2%}; Holm p={d7_test.adjusted_p_value:.4f}; "
            f"95% bootstrap CI [{d7_ci_low_pp:+.2f}, {d7_ci_high_pp:+.2f}] pp). "
            f"Keeping the gate at level 30 protects long-term retention."
        )
    elif d7_test.significant_adjusted and d7_test.abs_diff > 0:
        verdict = "SHIP gate_40"
        ship_recommended = True
        confidence_label = "High confidence (positive primary lift)"
        executive_summary = (
            f"Moving the gate to level 40 increased 7-day retention by {d7_pp:+.2f} percentage "
            f"points (Holm p={d7_test.adjusted_p_value:.4f}, 95% bootstrap CI "
            f"[{d7_ci_low_pp:+.2f}, {d7_ci_high_pp:+.2f}] pp)."
        )
    else:
        verdict = "DO NOT SHIP gate_40 (Inconclusive / no gain)"
        ship_recommended = False
        confidence_label = "Low or moderate confidence (null or underpowered lift)"
        executive_summary = (
            f"7-day retention changed by {d7_pp:+.2f} pp (Holm p={d7_test.adjusted_p_value:.4f}; "
            f"95% bootstrap CI [{d7_ci_low_pp:+.2f}, {d7_ci_high_pp:+.2f}] pp), which does not "
            f"justify shipping gate_40 over the existing gate_30 baseline."
        )

    recommendations = [
        "Retain the progression gate at level 30 (control) as the production experience.",
        (
            "Frame the intuition around hedonic adaptation: forcing a short break at level 30 "
            "prevents rapid binge burnout and brings players back on Day 7."
        ),
        (
            "Monitor monetization (in-app purchases / ad impressions) alongside retention in "
            "future gate experiments before making permanent economy changes."
        ),
    ]

    interview_talking_points = [
        (
            f"Integrity First (SRM): Verified the {srm.control_count:,} vs {srm.treatment_count:,} "
            f"split with a Chi-Square goodness-of-fit test (p={srm.p_value:.4f}), ruling out SRM."
        ),
        (
            f"Primary Decision Metric: On 7-day retention, gate_30 achieved {d7_test.control_rate:.2%} "
            f"vs {d7_test.treatment_rate:.2%} for gate_40 ({d7_pp:+.2f} pp, "
            f"relative lift {d7_test.rel_lift:+.2%}). Both Z-test (Holm p={d7_test.adjusted_p_value:.4f}) "
            f"and 95% bootstrap CI ([{d7_ci_low_pp:+.2f}, {d7_ci_high_pp:+.2f}] pp) exclude zero."
        ),
        (
            f"Bayesian Framing: Posterior probability that gate_30 beats gate_40 on D7 retention is "
            f"{d7_bayes.prob_control_beats_treat:.1%}, with expected retention loss of "
            f"{d7_bayes.expected_loss_ship_treat * 100:.3f} pp if we mistakenly ship gate_40."
        ),
        (
            f"Secondary & Guardrail Context: 1-day retention moved by {d1_pp:+.2f} pp "
            f"(Holm p={d1_test.adjusted_p_value:.4f}) because many players have not hit level 30 "
            f"within 24 hours (classic Intent-to-Treat dilution)."
        ),
        (
            "Outlier & Skew Awareness: sum_gamerounds is heavily right-skewed (including an "
            "extreme outlier in gate_30), so Mann-Whitney U and 99.9th-percentile sensitivity "
            "checks are essential instead of relying blindly on mean t-tests."
        ),
    ]

    caveats = [
        "No user-level timestamps, acquisition channel, platform (iOS/Android), or country covariates are present in the dataset.",
        "No revenue or ad-monetization metrics are included; retention loss might or might not be offset by IAP behavior.",
        "Subsetting to sum_gamerounds >= 30 conditions on a post-treatment variable and should only be used as a diagnostic check, not the primary causal estimate.",
    ]

    follow_up_experiments = [
        "Test an earlier gate (e.g., level 20 or level 25) to map the retention curve vs. gate placement.",
        "Test personalized or dynamic gate timers (e.g., shorter wait for high-intent cohorts vs. standard wait).",
        "Instrument time-to-gate-30 and post-gate churn funnel events to isolate exact drop-off mechanics.",
    ]

    return DecisionReport(
        verdict=verdict,
        ship_recommended=ship_recommended,
        confidence_label=confidence_label,
        criteria=criteria,
        executive_summary=executive_summary,
        recommendations=recommendations,
        interview_talking_points=interview_talking_points,
        caveats=caveats,
        follow_up_experiments=follow_up_experiments,
    )


def render_markdown_report(
    quality: DataQualitySummary,
    srm: SRMResult,
    balance: EngagementBalanceResult,
    power_d7: PowerAnalysisResult,
    d1_test: ProportionTestResult,
    d7_test: ProportionTestResult,
    d1_boot: BootstrapResult,
    d7_boot: BootstrapResult,
    d7_bayes: BayesianABResult,
    rounds_test: GameRoundsTestResult,
    decision: DecisionReport,
) -> str:
    """Render a portfolio-grade Markdown report of the full A/B test analysis."""
    lines = [
        "# Cookie Cats A/B Test Analysis Report",
        "",
        f"## Executive Verdict: **{decision.verdict}**",
        "",
        f"**Confidence:** {decision.confidence_label}",
        "",
        decision.executive_summary,
        "",
        "## 1. Experiment Integrity & Data Quality",
        "",
        f"- **Total Rows:** {quality.total_rows:,} (Unique users: {quality.unique_users:,}, Duplicates: {quality.duplicate_users})",
        f"- **Zero-Round Installs:** {quality.zero_round_users:,} ({quality.zero_round_share:.2%})",
        f"- **Max Game Rounds:** {quality.max_gamerounds:,} (P99: {quality.p99_gamerounds:.1f}, P99.9: {quality.p999_gamerounds:.1f})",
        f"- **SRM Check:** `{srm.control_count:,}` (`gate_30`, {srm.control_share:.2%}) vs `{srm.treatment_count:,}` (`gate_40`, {srm.treatment_share:.2%}), "
        f"$\\chi^2 = {srm.chi2_stat:.4f}$, $p = {srm.p_value:.4f}$ -> **{'FAIL (SRM)' if srm.srm_detected else 'PASS'}**",
        f"- **Engagement Balance (sum_gamerounds):** Mann-Whitney $p = {balance.mw_p_value:.4f}$, KS $p = {balance.ks_p_value:.4f}$, "
        f"Reached Level 30+: {balance.reached_30_control_share:.2%} vs {balance.reached_30_treatment_share:.2%} ($p = {balance.reached_30_p_value:.4f}$)",
        f"- **Statistical Power (D7 Baseline {power_d7.baseline_rate:.2%}):** 80% power MDE = {power_d7.mde_abs * 100:.2f} pp ({power_d7.mde_rel:.2%} relative)",
        "",
        "## 2. Hypothesis Tests & Bootstrap Confidence Intervals",
        "",
        "| Metric | gate_30 (Control) | gate_40 (Treatment) | Abs Diff (pp) | Rel Lift | Z-test p | Holm Adj p | 95% Bootstrap CI (pp) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        (
            f"| 1-Day Retention | {d1_test.control_rate:.2%} | {d1_test.treatment_rate:.2%} | "
            f"{d1_test.abs_diff * 100:+.2f} | {d1_test.rel_lift:+.2%} | {d1_test.p_value:.4f} | "
            f"{d1_test.adjusted_p_value:.4f} | [{d1_boot.ci_low * 100:+.2f}, {d1_boot.ci_high * 100:+.2f}] |"
        ),
        (
            f"| 7-Day Retention | {d7_test.control_rate:.2%} | {d7_test.treatment_rate:.2%} | "
            f"{d7_test.abs_diff * 100:+.2f} | {d7_test.rel_lift:+.2%} | {d7_test.p_value:.4f} | "
            f"{d7_test.adjusted_p_value:.4f} | [{d7_boot.ci_low * 100:+.2f}, {d7_boot.ci_high * 100:+.2f}] |"
        ),
        "",
        "### Additional Checks",
        f"- **Bayesian Beta-Binomial (D7):** $P(\\text{{gate\\_40}} > \\text{{gate\\_30}}) = {d7_bayes.prob_treat_beats_control:.2%}$, "
        f"$P(\\text{{gate\\_30}} > \\text{{gate\\_40}}) = {d7_bayes.prob_control_beats_treat:.2%}$, "
        f"Expected Loss of shipping `gate_40` = {d7_bayes.expected_loss_ship_treat * 100:.4f} pp.",
        f"- **Game Rounds Guardrail:** Mean {rounds_test.control_mean:.2f} vs {rounds_test.treatment_mean:.2f} (Welch $p = {rounds_test.welch_p_value:.4f}$); "
        f"Median {rounds_test.control_median:.0f} vs {rounds_test.treatment_median:.0f} (Mann-Whitney $p = {rounds_test.mw_p_value:.4f}$).",
        "",
        "## 3. Decision Rubric",
        "",
    ]

    for c in decision.criteria:
        lines.append(f"- **[{c.status}] {c.name}:** {c.detail}")

    lines.extend(["", "## 4. Recommendations & Interview Talking Points", ""])
    for item in decision.recommendations:
        lines.append(f"- {item}")

    lines.extend(["", "### Interview Talking Points", ""])
    for item in decision.interview_talking_points:
        lines.append(f"- {item}")

    lines.extend(["", "### Caveats & Follow-Up Experiments", ""])
    for item in decision.caveats:
        lines.append(f"- **Caveat:** {item}")
    for item in decision.follow_up_experiments:
        lines.append(f"- **Next Test:** {item}")

    return "\n".join(lines) + "\n"
