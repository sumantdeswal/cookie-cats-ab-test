"""Reproducible CLI runner for the Cookie Cats A/B test analysis."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from cookie_cats_ab.bootstrap import bootstrap_metric_difference  # noqa: E402
from cookie_cats_ab.data import (  # noqa: E402
    apply_analysis_filters,
    generate_synthetic_cookie_cats,
    load_cookie_cats,
)
from cookie_cats_ab.decision import evaluate_ship_decision, render_markdown_report  # noqa: E402
from cookie_cats_ab.diagnostics import (  # noqa: E402
    check_engagement_balance,
    check_srm,
    compute_mde_and_power,
    summarize_data_quality,
)
from cookie_cats_ab.stats_tests import (  # noqa: E402
    bayesian_beta_binomial_ab,
    gamerounds_comparison_tests,
    run_retention_hypothesis_tests,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Cookie Cats A/B test analysis.")
    parser.add_argument(
        "--input",
        type=Path,
        default=ROOT_DIR / "data" / "raw" / "cookie_cats.csv",
        help="Path to cookie_cats.csv",
    )
    parser.add_argument(
        "--synthetic",
        action="store_true",
        help="Run with synthetic demo data instead of reading --input CSV.",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=ROOT_DIR / "reports",
        help="Directory to write ab_test_report.md and summary_metrics.json.",
    )
    parser.add_argument(
        "--outlier-strategy",
        choices=["none", "remove_p999", "winsorize_999"],
        default="none",
        help="Outlier sensitivity mode.",
    )
    parser.add_argument(
        "--segment",
        choices=["all", "reached_gate_30"],
        default="all",
        help="Cohort segment to evaluate.",
    )
    parser.add_argument("--alpha", type=float, default=0.05, help="Significance level.")
    parser.add_argument("--n-boot", type=int, default=10_000, help="Bootstrap resamples.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.synthetic:
        raw_df = generate_synthetic_cookie_cats(n_users=25_000, seed=args.seed)
        source_label = "synthetic_demo"
    else:
        raw_df = load_cookie_cats(args.input)
        source_label = str(args.input)

    df, filter_meta = apply_analysis_filters(
        raw_df,
        outlier_strategy=args.outlier_strategy,
        segment=args.segment,
    )

    quality = summarize_data_quality(df)
    srm = check_srm(df)
    balance = check_engagement_balance(df)
    retention_tests = run_retention_hypothesis_tests(df, alpha=args.alpha)
    d1_test = retention_tests["retention_1"]
    d7_test = retention_tests["retention_7"]

    power_d7 = compute_mde_and_power(
        n_control=d7_test.control_n,
        n_treatment=d7_test.treatment_n,
        baseline_rate=d7_test.control_rate,
        alpha=args.alpha,
    )
    d1_boot = bootstrap_metric_difference(
        df, "retention_1", n_boot=args.n_boot, ci_level=1.0 - args.alpha, seed=args.seed
    )
    d7_boot = bootstrap_metric_difference(
        df, "retention_7", n_boot=args.n_boot, ci_level=1.0 - args.alpha, seed=args.seed
    )
    d7_bayes = bayesian_beta_binomial_ab(
        metric="retention_7",
        control_success=d7_test.control_success,
        control_n=d7_test.control_n,
        treatment_success=d7_test.treatment_success,
        treatment_n=d7_test.treatment_n,
        ci_level=1.0 - args.alpha,
        seed=args.seed,
    )
    rounds_test = gamerounds_comparison_tests(df)

    decision = evaluate_ship_decision(
        srm=srm,
        d1_test=d1_test,
        d7_test=d7_test,
        d1_boot=d1_boot,
        d7_boot=d7_boot,
        d7_bayes=d7_bayes,
        rounds_test=rounds_test,
    )

    args.out_dir.mkdir(parents=True, exist_ok=True)
    report_md = render_markdown_report(
        quality=quality,
        srm=srm,
        balance=balance,
        power_d7=power_d7,
        d1_test=d1_test,
        d7_test=d7_test,
        d1_boot=d1_boot,
        d7_boot=d7_boot,
        d7_bayes=d7_bayes,
        rounds_test=rounds_test,
        decision=decision,
    )
    report_path = args.out_dir / "ab_test_report.md"
    report_path.write_text(report_md, encoding="utf-8")

    summary_payload: dict[str, Any] = {
        "source": source_label,
        "filters": filter_meta,
        "verdict": decision.verdict,
        "ship_recommended": decision.ship_recommended,
        "confidence_label": decision.confidence_label,
        "srm": {
            "control_count": srm.control_count,
            "treatment_count": srm.treatment_count,
            "chi2_stat": srm.chi2_stat,
            "p_value": srm.p_value,
            "srm_detected": srm.srm_detected,
        },
        "retention_1": {
            "control_rate": d1_test.control_rate,
            "treatment_rate": d1_test.treatment_rate,
            "abs_diff": d1_test.abs_diff,
            "rel_lift": d1_test.rel_lift,
            "p_value": d1_test.p_value,
            "adjusted_p_value": d1_test.adjusted_p_value,
            "bootstrap_ci": [d1_boot.ci_low, d1_boot.ci_high],
        },
        "retention_7": {
            "control_rate": d7_test.control_rate,
            "treatment_rate": d7_test.treatment_rate,
            "abs_diff": d7_test.abs_diff,
            "rel_lift": d7_test.rel_lift,
            "p_value": d7_test.p_value,
            "adjusted_p_value": d7_test.adjusted_p_value,
            "bootstrap_ci": [d7_boot.ci_low, d7_boot.ci_high],
            "bayesian_prob_treat_beats_control": d7_bayes.prob_treat_beats_control,
            "bayesian_expected_loss_ship_treat": d7_bayes.expected_loss_ship_treat,
        },
        "power_d7": {
            "mde_abs": power_d7.mde_abs,
            "mde_rel": power_d7.mde_rel,
        },
    }
    json_path = args.out_dir / "summary_metrics.json"
    json_path.write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")

    print(f"Verdict: {decision.verdict}")
    print(f"Wrote report: {report_path}")
    print(f"Wrote metrics: {json_path}")


if __name__ == "__main__":
    main()
