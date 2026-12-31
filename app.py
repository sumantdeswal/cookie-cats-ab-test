"""Interactive Streamlit workbench for Cookie Cats A/B test analysis."""

from __future__ import annotations

import json
import sys
from io import BytesIO
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import streamlit as st

ROOT_DIR = Path(__file__).resolve().parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from cookie_cats_ab.bootstrap import bootstrap_metric_difference  # noqa: E402
from cookie_cats_ab.data import (  # noqa: E402
    CONTROL_GROUP,
    TREATMENT_GROUP,
    CohortSegment,
    DataValidationError,
    OutlierStrategy,
    apply_analysis_filters,
    generate_synthetic_cookie_cats,
    load_cookie_cats,
)
from cookie_cats_ab.decision import evaluate_ship_decision, render_markdown_report  # noqa: E402
from cookie_cats_ab.diagnostics import (  # noqa: E402
    PowerAnalysisResult,
    SRMResult,
    check_engagement_balance,
    check_srm,
    compute_mde_and_power,
    summarize_data_quality,
)
from cookie_cats_ab.stats_tests import (  # noqa: E402
    ProportionTestResult,
    bayesian_beta_binomial_ab,
    gamerounds_comparison_tests,
    run_retention_hypothesis_tests,
)

DEFAULT_DATA_PATH = ROOT_DIR / "data" / "raw" / "cookie_cats.csv"

VIEW_OPTIONS = [
    "Executive decision",
    "Split & integrity",
    "Tests & power",
    "Bootstrap & Bayes",
    "Sensitivity",
    "Interview notes",
]

OUTLIER_MAP: dict[str, OutlierStrategy] = {
    "Raw (all)": "none",
    "Drop >P99.9": "remove_p999",
    "Cap P99.9": "winsorize_999",
}

SEGMENT_MAP: dict[str, CohortSegment] = {
    "All players (ITT)": "all",
    "Reached 30+ (diag)": "reached_gate_30",
}

st.set_page_config(
    page_title="Cookie Cats A/B test analysis",
    page_icon=":material/experiment:",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_data(show_spinner=False)
def _load_default_csv(path_str: str) -> pd.DataFrame:
    return load_cookie_cats(path_str)


@st.cache_data(show_spinner=False)
def _load_uploaded_csv(file_bytes: bytes) -> pd.DataFrame:
    return load_cookie_cats(BytesIO(file_bytes))


@st.cache_data(show_spinner=False)
def _load_synthetic(n_users: int, seed: int) -> pd.DataFrame:
    return generate_synthetic_cookie_cats(n_users=n_users, seed=seed)


@st.cache_data(show_spinner="Running hypothesis tests and bootstrap resamples...")
def run_full_pipeline(
    raw_df: pd.DataFrame,
    outlier_strategy: OutlierStrategy,
    segment: CohortSegment,
    alpha: float,
    n_boot: int,
    seed: int,
) -> dict[str, Any]:
    df, filter_meta = apply_analysis_filters(
        raw_df, outlier_strategy=outlier_strategy, segment=segment
    )
    quality = summarize_data_quality(df)
    srm = check_srm(df)
    balance = check_engagement_balance(df)
    retention_tests = run_retention_hypothesis_tests(df, alpha=alpha)
    d1_test = retention_tests["retention_1"]
    d7_test = retention_tests["retention_7"]
    power_d7 = compute_mde_and_power(
        n_control=d7_test.control_n,
        n_treatment=d7_test.treatment_n,
        baseline_rate=d7_test.control_rate,
        alpha=alpha,
    )
    ci_level = 1.0 - alpha
    d1_boot = bootstrap_metric_difference(
        df, "retention_1", n_boot=n_boot, ci_level=ci_level, seed=seed
    )
    d7_boot = bootstrap_metric_difference(
        df, "retention_7", n_boot=n_boot, ci_level=ci_level, seed=seed
    )
    d7_bayes = bayesian_beta_binomial_ab(
        "retention_7",
        d7_test.control_success,
        d7_test.control_n,
        d7_test.treatment_success,
        d7_test.treatment_n,
        ci_level=ci_level,
        seed=seed,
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
    markdown_report = render_markdown_report(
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
    return {
        "df": df,
        "filter_meta": filter_meta,
        "quality": quality,
        "srm": srm,
        "balance": balance,
        "d1_test": d1_test,
        "d7_test": d7_test,
        "power_d7": power_d7,
        "d1_boot": d1_boot,
        "d7_boot": d7_boot,
        "d7_bayes": d7_bayes,
        "rounds_test": rounds_test,
        "decision": decision,
        "markdown_report": markdown_report,
    }


@st.cache_data(show_spinner="Evaluating sensitivity cohorts...")
def compute_sensitivity_table(
    raw_df: pd.DataFrame, alpha: float, n_boot: int, seed: int
) -> pd.DataFrame:
    configs: list[tuple[str, OutlierStrategy, CohortSegment]] = [
        ("All players (Intent-to-Treat, raw)", "none", "all"),
        ("Outliers removed (> P99.9 rounds)", "remove_p999", "all"),
        ("Winsorized at P99.9 rounds", "winsorize_999", "all"),
        ("Reached level 30+ (diagnostic exposed)", "none", "reached_gate_30"),
    ]
    rows: list[dict[str, Any]] = []
    for label, out_strat, seg in configs:
        sub_df, _ = apply_analysis_filters(raw_df, outlier_strategy=out_strat, segment=seg)
        tests = run_retention_hypothesis_tests(sub_df, alpha=alpha)
        d7 = tests["retention_7"]
        d1 = tests["retention_1"]
        d7_boot = bootstrap_metric_difference(
            sub_df, "retention_7", n_boot=min(n_boot, 5_000), ci_level=1.0 - alpha, seed=seed
        )
        rows.append(
            {
                "Scenario": label,
                "Users": len(sub_df),
                "D1 diff (pp)": round(d1.abs_diff * 100, 2),
                "D1 Holm p": round(d1.adjusted_p_value, 4),
                "D7 gate_30": f"{d7.control_rate:.2%}",
                "D7 gate_40": f"{d7.treatment_rate:.2%}",
                "D7 diff (pp)": round(d7.abs_diff * 100, 2),
                "D7 bootstrap CI (pp)": f"[{d7_boot.ci_low * 100:+.2f}, {d7_boot.ci_high * 100:+.2f}]",
                "D7 Holm p": round(d7.adjusted_p_value, 4),
            }
        )
    return pd.DataFrame(rows)


def _reset_controls() -> None:
    st.session_state.outlier_mode = "Raw (all)"
    st.session_state.cohort_mode = "All players (ITT)"
    st.session_state.alpha_level = 0.05
    st.session_state.n_boot = 10_000
    st.session_state.seed = 42


def _render_retention_chart(d1_test: ProportionTestResult, d7_test: ProportionTestResult) -> None:
    chart_df = pd.DataFrame(
        {
            "Metric": ["1-day retention", "7-day retention"],
            "gate_30 (control)": [d1_test.control_rate, d7_test.control_rate],
            "gate_40 (treatment)": [d1_test.treatment_rate, d7_test.treatment_rate],
        }
    )
    spec = {
        "legend": {"top": 0},
        "tooltip": {"trigger": "axis", "valueFormatter": "percent"},
        "dataset": {"source": chart_df},
        "xAxis": {"type": "category"},
        "yAxis": {"type": "value", "axisLabel": {"formatter": "percent"}},
        "grid": {"left": 48, "right": 16, "top": 40, "bottom": 28},
        "series": [
            {
                "type": "bar",
                "name": "gate_30 (control)",
                "encode": {"x": "Metric", "y": "gate_30 (control)"},
                "label": {"show": True, "position": "top", "formatter": "percent"},
            },
            {
                "type": "bar",
                "name": "gate_40 (treatment)",
                "encode": {"x": "Metric", "y": "gate_40 (treatment)"},
                "label": {"show": True, "position": "top", "formatter": "percent"},
            },
        ],
    }
    st.echarts_chart(
        spec,
        height=310,
        key="chart_retention_overview",
        alt=(
            f"Grouped bar chart comparing retention: gate_30 leads gate_40 on 7-day retention "
            f"({d7_test.control_rate:.2%} vs {d7_test.treatment_rate:.2%}) and 1-day retention "
            f"({d1_test.control_rate:.2%} vs {d1_test.treatment_rate:.2%})."
        ),
    )


def _render_srm_chart(srm: SRMResult) -> None:
    split_df = pd.DataFrame(
        {
            "Version": [CONTROL_GROUP, TREATMENT_GROUP],
            "Observed users": [srm.control_count, srm.treatment_count],
        }
    )
    expected_half = round(srm.total_count / 2.0, 1)
    spec = {
        "tooltip": {"trigger": "axis", "valueFormatter": "%,d"},
        "dataset": {"source": split_df},
        "xAxis": {"type": "category"},
        "yAxis": {"type": "value", "axisLabel": {"formatter": "compact"}},
        "grid": {"left": 56, "right": 20, "top": 32, "bottom": 28},
        "series": [
            {
                "type": "bar",
                "name": "Observed users",
                "encode": {"x": "Version", "y": "Observed users"},
                "label": {"show": True, "position": "top", "formatter": "%,d"},
                "markLine": {
                    "symbol": "none",
                    "data": [{"yAxis": expected_half, "name": "50% expected"}],
                },
            }
        ],
    }
    st.echarts_chart(
        spec,
        height=320,
        key="chart_srm_split",
        alt=(
            f"Bar chart of user counts: {srm.control_count:,} in gate_30 vs "
            f"{srm.treatment_count:,} in gate_40 against a 50/50 split (p={srm.p_value:.4f})."
        ),
    )


def _render_ecdf_chart(df: pd.DataFrame) -> None:
    p99 = int(max(45, round(float(df["sum_gamerounds"].quantile(0.99)))))
    grid_x = np.unique(np.linspace(0, p99, num=75, dtype=int))
    ctrl_vals = np.sort(df.loc[df["version"] == CONTROL_GROUP, "sum_gamerounds"].to_numpy())
    treat_vals = np.sort(df.loc[df["version"] == TREATMENT_GROUP, "sum_gamerounds"].to_numpy())

    ctrl_ecdf = np.searchsorted(ctrl_vals, grid_x, side="right") / len(ctrl_vals)
    treat_ecdf = np.searchsorted(treat_vals, grid_x, side="right") / len(treat_vals)

    ecdf_df = pd.DataFrame(
        {
            "Game rounds": grid_x.astype(int),
            "gate_30": np.round(ctrl_ecdf, 4),
            "gate_40": np.round(treat_ecdf, 4),
        }
    )
    spec = {
        "legend": {"top": 0},
        "tooltip": {"trigger": "axis", "valueFormatter": "percent"},
        "dataset": {"source": ecdf_df},
        "xAxis": {"type": "value", "name": "Game rounds", "min": 0, "max": int(p99)},
        "yAxis": {"type": "value", "min": 0, "max": 1, "axisLabel": {"formatter": "percent"}},
        "grid": {"left": 48, "right": 20, "top": 40, "bottom": 42},
        "series": [
            {
                "type": "line",
                "name": "gate_30",
                "showSymbol": False,
                "encode": {"x": "Game rounds", "y": "gate_30"},
                "markLine": {
                    "symbol": "none",
                    "data": [
                        {"xAxis": 30, "name": "Gate 30"},
                        {"xAxis": 40, "name": "Gate 40"},
                    ],
                },
            },
            {
                "type": "line",
                "name": "gate_40",
                "showSymbol": False,
                "encode": {"x": "Game rounds", "y": "gate_40"},
            },
        ],
    }
    st.echarts_chart(
        spec,
        height=320,
        key="chart_rounds_ecdf",
        alt="Empirical CDF of game rounds up to the 99th percentile showing closely aligned gate_30 and gate_40 engagement.",
    )


def _render_power_chart(power_d7: PowerAnalysisResult, observed_abs_pp: float) -> None:
    curve_df = power_d7.power_curve_df.loc[:, ["abs_lift_pp", "power"]].copy()
    curve_df["abs_lift_pp"] = curve_df["abs_lift_pp"].round(3)
    mde_pp = round(power_d7.mde_abs * 100.0, 2)
    obs_pp = round(observed_abs_pp, 2)

    spec = {
        "tooltip": {"trigger": "axis", "valueFormatter": "percent"},
        "dataset": {"source": curve_df},
        "xAxis": {"type": "value", "name": "Effect size (pp)"},
        "yAxis": {"type": "value", "min": 0, "max": 1, "axisLabel": {"formatter": "percent"}},
        "grid": {"left": 48, "right": 24, "top": 28, "bottom": 42},
        "series": [
            {
                "type": "line",
                "name": "Statistical power",
                "showSymbol": False,
                "encode": {"x": "abs_lift_pp", "y": "power"},
                "markLine": {
                    "symbol": "none",
                    "data": [
                        {"yAxis": 0.80, "name": "80% target"},
                        {"xAxis": mde_pp, "name": f"MDE ({mde_pp:.2f} pp)"},
                        {"xAxis": obs_pp, "name": f"|Observed| ({obs_pp:.2f} pp)"},
                    ],
                },
            }
        ],
    }
    st.echarts_chart(
        spec,
        height=320,
        key="chart_power_curve",
        alt=(
            f"Statistical power curve for 7-day retention showing 80% power at {mde_pp:.2f} pp MDE; "
            f"observed absolute effect ({obs_pp:.2f} pp) exceeds MDE."
        ),
    )


def _render_histogram_chart(
    samples_pp: np.ndarray,
    ci_low_pp: float,
    ci_high_pp: float,
    obs_pp: float | None,
    key: str,
    series_name: str,
    alt_text: str,
    height: int = 300,
) -> None:
    counts, edges = np.histogram(samples_pp, bins=42)
    mids = np.round((edges[:-1] + edges[1:]) / 2.0, 3)
    hist_df = pd.DataFrame({"diff_pp": mids, "count": counts.astype(int)})

    mark_lines: list[dict[str, Any]] = [{"xAxis": 0.0, "name": "Null (0 pp)"}]
    if obs_pp is not None:
        mark_lines.append({"xAxis": round(obs_pp, 3), "name": f"Observed ({obs_pp:+.2f} pp)"})

    spec = {
        "tooltip": {"trigger": "axis", "valueFormatter": "%,d"},
        "dataset": {"source": hist_df},
        "xAxis": {"type": "value", "name": "Difference (gate_40 - gate_30, pp)"},
        "yAxis": {"type": "value", "axisLabel": {"formatter": "compact"}},
        "grid": {"left": 52, "right": 20, "top": 28, "bottom": 42},
        "series": [
            {
                "type": "bar",
                "name": series_name,
                "barWidth": "88%",
                "encode": {"x": "diff_pp", "y": "count"},
                "markArea": {
                    "data": [[{"xAxis": round(ci_low_pp, 3)}, {"xAxis": round(ci_high_pp, 3)}]]
                },
                "markLine": {"symbol": "none", "data": mark_lines},
            }
        ],
    }
    st.echarts_chart(spec, height=height, key=key, alt=alt_text)


def _render_engagement_tier_chart(df: pd.DataFrame) -> None:
    bucket_df = df.copy()
    bucket_df["round_bucket"] = pd.cut(
        bucket_df["sum_gamerounds"],
        bins=[-1, 0, 9, 29, 99, int(bucket_df["sum_gamerounds"].max()) + 1],
        labels=["0 rounds", "1-9 rounds", "10-29 rounds", "30-99 rounds", "100+ rounds"],
    )
    agg = (
        bucket_df.groupby(["round_bucket", "version"], observed=False)["retention_7"]
        .mean()
        .unstack("version")
        .reset_index()
    )
    agg["round_bucket"] = agg["round_bucket"].astype(str)

    spec = {
        "legend": {"top": 0},
        "tooltip": {"trigger": "axis", "valueFormatter": "percent"},
        "dataset": {"source": agg},
        "xAxis": {"type": "category", "name": "Total game rounds played"},
        "yAxis": {"type": "value", "axisLabel": {"formatter": "percent"}},
        "grid": {"left": 48, "right": 20, "top": 40, "bottom": 42},
        "series": [
            {
                "type": "bar",
                "name": CONTROL_GROUP,
                "encode": {"x": "round_bucket", "y": CONTROL_GROUP},
                "label": {"show": True, "position": "top", "formatter": "percent"},
            },
            {
                "type": "bar",
                "name": TREATMENT_GROUP,
                "encode": {"x": "round_bucket", "y": TREATMENT_GROUP},
                "label": {"show": True, "position": "top", "formatter": "percent"},
            },
        ],
    }
    st.echarts_chart(
        spec,
        height=340,
        key="chart_engagement_tiers",
        alt="Grouped bar chart of 7-day retention across five game-round tiers comparing gate_30 and gate_40.",
    )


def _status_badge_label(status: str) -> str:
    icons = {
        "PASS": ":material/check_circle: PASS",
        "FAIL": ":material/cancel: FAIL",
        "WARN": ":material/warning: WARN",
        "INFO": ":material/info: INFO",
    }
    return icons.get(status, status)


def main() -> None:
    st.title("Cookie Cats A/B test analysis", icon=":material/experiment:", anchor=False)
    st.caption(
        "Product experiment evaluation: moving the first progression gate from level 30 (`gate_30`) to level 40 (`gate_40`)."
    )

    with st.sidebar:
        st.header("Experiment controls")
        default_exists = DEFAULT_DATA_PATH.exists()
        source_options = (
            ["Local CSV", "Upload CSV", "Synthetic"]
            if default_exists
            else ["Upload CSV", "Synthetic"]
        )
        source_choice = st.segmented_control(
            "Dataset source",
            options=source_options,
            default=source_options[0],
            required=True,
            key="source_choice",
        )

        raw_df: pd.DataFrame | None = None
        source_label = str(source_choice)

        if source_choice == "Local CSV":
            try:
                raw_df = _load_default_csv(str(DEFAULT_DATA_PATH))
                source_label = "data/raw/cookie_cats.csv"
            except (FileNotFoundError, DataValidationError, pd.errors.EmptyDataError) as exc:
                st.error(
                    f"Could not load local dataset at `{DEFAULT_DATA_PATH}`: {exc}. "
                    "Switch to Upload CSV or Synthetic mode.",
                    title="Dataset load failed",
                    icon=":material/error:",
                )
                st.stop()
        elif source_choice == "Upload CSV":
            uploaded = st.file_uploader("Upload cookie_cats.csv", type=["csv"], key="csv_upload")
            if uploaded is None:
                st.info(
                    "Upload `cookie_cats.csv` above, or switch Dataset source to Synthetic to preview.",
                    title="Waiting for CSV",
                    icon=":material/upload_file:",
                )
                st.stop()
            try:
                raw_df = _load_uploaded_csv(uploaded.getvalue())
                source_label = uploaded.name
            except (DataValidationError, pd.errors.EmptyDataError) as exc:
                st.error(
                    f"Invalid dataset schema: {exc}",
                    title="Validation error",
                    icon=":material/error:",
                )
                st.stop()
        else:
            raw_df = _load_synthetic(n_users=25_000, seed=42)
            source_label = "synthetic_demo (25,000 rows)"
            st.warning(
                "Viewing generated demo data matching the Cookie Cats schema.",
                icon=":material/science:",
            )

        outlier_label = st.segmented_control(
            "Outlier sensitivity",
            options=list(OUTLIER_MAP.keys()),
            default="Raw (all)",
            required=True,
            key="outlier_mode",
            bind="query-params",
        )
        outlier_strategy = OUTLIER_MAP[str(outlier_label)]

        segment_label = st.segmented_control(
            "Cohort scope",
            options=list(SEGMENT_MAP.keys()),
            default="All players (ITT)",
            required=True,
            key="cohort_mode",
            bind="query-params",
        )
        segment = SEGMENT_MAP[str(segment_label)]

        alpha = float(
            st.segmented_control(
                "Significance level (alpha)",
                options=[0.01, 0.05, 0.10],
                default=0.05,
                required=True,
                key="alpha_level",
                bind="query-params",
            )
        )
        n_boot = int(
            st.slider(
                "Bootstrap resamples",
                min_value=1_000,
                max_value=20_000,
                value=10_000,
                step=1_000,
                key="n_boot",
            )
        )
        seed = int(
            st.number_input(
                "Random seed", min_value=0, max_value=99_999, value=42, step=1, key="seed"
            )
        )
        st.button(
            "Reset controls",
            icon=":material/restart_alt:",
            type="tertiary",
            on_click=_reset_controls,
            key="reset_controls",
        )

    assert raw_df is not None
    with st.skeleton(height=420):
        results = run_full_pipeline(
            raw_df=raw_df,
            outlier_strategy=outlier_strategy,
            segment=segment,
            alpha=alpha,
            n_boot=n_boot,
            seed=seed,
        )

    df = results["df"]
    quality = results["quality"]
    srm = results["srm"]
    balance = results["balance"]
    d1_test = results["d1_test"]
    d7_test = results["d7_test"]
    power_d7 = results["power_d7"]
    d1_boot = results["d1_boot"]
    d7_boot = results["d7_boot"]
    d7_bayes = results["d7_bayes"]
    rounds_test = results["rounds_test"]
    decision = results["decision"]

    with st.sidebar:
        st.caption(f"Active cohort: {len(df):,} users | Source: {source_label}")

    if segment == "reached_gate_30":
        st.warning(
            "Filtering to `sum_gamerounds >= 30` conditions on a post-treatment variable. "
            "Use this only as a diagnostic check alongside the Intent-to-Treat cohort.",
            title="Diagnostic subgroup active",
            icon=":material/warning:",
        )

    active_view = st.segmented_control(
        "Analysis view",
        options=VIEW_OPTIONS,
        default="Executive decision",
        required=True,
        key="active_view",
        bind="query-params",
        label_visibility="collapsed",
        width="stretch",
    )

    if active_view == "Executive decision":
        if srm.srm_detected:
            st.warning(
                f"{decision.confidence_label}. {decision.executive_summary}",
                title=f"Verdict: {decision.verdict}",
                icon=":material/warning:",
            )
        elif decision.ship_recommended:
            st.success(
                f"{decision.confidence_label}. {decision.executive_summary}",
                title=f"Verdict: {decision.verdict}",
                icon=":material/check_circle:",
            )
        else:
            st.error(
                f"{decision.confidence_label}. {decision.executive_summary}",
                title=f"Verdict: {decision.verdict}",
                icon=":material/block:",
            )

        export_json = json.dumps(
            {
                "source": source_label,
                "filters": results["filter_meta"],
                "verdict": decision.verdict,
                "srm_p_value": srm.p_value,
                "d1_diff_pp": d1_test.abs_diff * 100,
                "d1_adjusted_p": d1_test.adjusted_p_value,
                "d7_diff_pp": d7_test.abs_diff * 100,
                "d7_adjusted_p": d7_test.adjusted_p_value,
                "d7_bootstrap_ci_pp": [d7_boot.ci_low * 100, d7_boot.ci_high * 100],
                "d7_bayesian_prob_control_beats_treat": d7_bayes.prob_control_beats_treat,
            },
            indent=2,
        )
        with st.container(horizontal=True):
            st.download_button(
                label="Download Markdown report",
                data=results["markdown_report"],
                file_name="cookie_cats_ab_report.md",
                mime="text/markdown",
                icon=":material/description:",
                key="dl_md_report",
            )
            st.download_button(
                label="Download JSON summary",
                data=export_json,
                file_name="cookie_cats_summary.json",
                mime="application/json",
                icon=":material/data_object:",
                key="dl_json_summary",
            )

        primary_col, aside_col = st.columns([2, 1])
        with primary_col.card(
            "Does moving the gate to level 40 improve 7-day retention?",
            icon=":material/analytics:",
            caption="Primary decision metric across randomized players",
        ):
            st.metric(
                "7-day retention (gate_40 vs gate_30)",
                f"{d7_test.treatment_rate:.2%}",
                delta=f"{d7_test.abs_diff * 100:+.2f} pp (gate_30: {d7_test.control_rate:.2%})",
                delta_color="normal",
                border=True,
            )
            _render_retention_chart(d1_test, d7_test)

        with aside_col:
            with st.card(
                "Supporting checks",
                icon=":material/fact_check:",
                caption="Secondary, split, and Bayesian evidence",
            ):
                srm_badge_color = "red" if srm.srm_detected else "green"
                srm_badge_icon = ":material/cancel:" if srm.srm_detected else ":material/check:"
                st.badge(
                    "SRM failed" if srm.srm_detected else "SRM check passed",
                    icon=srm_badge_icon,
                    color=srm_badge_color,
                )
                st.metric(
                    "1-day retention (secondary)",
                    f"{d1_test.treatment_rate:.2%}",
                    delta=f"{d1_test.abs_diff * 100:+.2f} pp (Holm p={d1_test.adjusted_p_value:.4f})",
                    delta_color="normal",
                    border=True,
                )
                st.metric(
                    "Group split (gate_30 / gate_40)",
                    f"{srm.control_share:.2%} / {srm.treatment_share:.2%}",
                    delta=f"Chi2 p={srm.p_value:.4f}",
                    delta_color="off",
                    border=True,
                )
                st.metric(
                    "Bayesian P(gate_30 > gate_40)",
                    f"{d7_bayes.prob_control_beats_treat:.1%}",
                    delta=f"Loss if shipped: {d7_bayes.expected_loss_ship_treat * 100:.3f} pp",
                    delta_color="off",
                    border=True,
                )

        st.subheader("Decision rubric")
        rubric_df = pd.DataFrame(
            [
                {
                    "Criterion": c.name,
                    "Status": _status_badge_label(c.status),
                    "Evidence": c.detail,
                }
                for c in decision.criteria
            ]
        )
        st.dataframe(
            rubric_df,
            width="stretch",
            hide_index=True,
            alt="Decision rubric summarizing SRM integrity, 7-day retention, 1-day retention, and game rounds guardrail.",
        )

    elif active_view == "Split & integrity":
        st.subheader("Data hygiene and randomization diagnostics")
        with st.grid(4):
            st.metric("Total users", f"{quality.total_rows:,}", border=True)
            st.metric("Duplicate user IDs", f"{quality.duplicate_users:,}", border=True)
            st.metric(
                "Zero-round installs",
                f"{quality.zero_round_users:,} ({quality.zero_round_share:.1%})",
                border=True,
            )
            st.metric("Max game rounds", f"{quality.max_gamerounds:,}", border=True)

        left_col, right_col = st.columns(2)
        with left_col.card(
            "Was the 50/50 randomization split preserved?",
            icon=":material/balance:",
            caption=f"Chi-Square={srm.chi2_stat:.3f}, p={srm.p_value:.4f} (SRM threshold alpha={srm.alpha})",
        ):
            _render_srm_chart(srm)

        with right_col.card(
            "Do variants play to different depths?",
            icon=":material/show_chart:",
            caption="Empirical CDF of game rounds capped at the 99th percentile",
        ):
            _render_ecdf_chart(df)

        st.subheader("Engagement distribution balance")
        bal_table = pd.DataFrame(
            [
                {"Group": CONTROL_GROUP, **{k: round(v, 3) for k, v in balance.control_stats.items()}},
                {"Group": TREATMENT_GROUP, **{k: round(v, 3) for k, v in balance.treatment_stats.items()}},
            ]
        )
        st.dataframe(
            bal_table,
            width="stretch",
            hide_index=True,
            alt="Quantiles and reach rates of sum_gamerounds comparing gate_30 and gate_40.",
        )
        st.caption(
            f"Kolmogorov-Smirnov: D={balance.ks_stat:.4f}, p={balance.ks_p_value:.4f} | "
            f"Mann-Whitney U: p={balance.mw_p_value:.4f} | "
            f"Reached level 30+: {balance.reached_30_control_share:.2%} (gate_30) vs "
            f"{balance.reached_30_treatment_share:.2%} (gate_40), p={balance.reached_30_p_value:.4f}."
        )

    elif active_view == "Tests & power":
        st.subheader("Frequentist hypothesis tests and Holm-Bonferroni correction")
        test_summary = pd.DataFrame(
            [
                {
                    "Metric": "retention_1 (Secondary)",
                    "gate_30 rate": f"{d1_test.control_rate:.3%}",
                    "gate_40 rate": f"{d1_test.treatment_rate:.3%}",
                    "Abs diff (pp)": f"{d1_test.abs_diff * 100:+.3f}",
                    "Rel lift": f"{d1_test.rel_lift:+.2%}",
                    "Z-stat": round(d1_test.z_stat, 3),
                    "Raw p": f"{d1_test.p_value:.5f}",
                    "Holm adj p": f"{d1_test.adjusted_p_value:.5f}",
                    "Chi2 p": f"{d1_test.chi2_p_value:.5f}",
                    "Significant": "Yes" if d1_test.significant_adjusted else "No",
                },
                {
                    "Metric": "retention_7 (Primary)",
                    "gate_30 rate": f"{d7_test.control_rate:.3%}",
                    "gate_40 rate": f"{d7_test.treatment_rate:.3%}",
                    "Abs diff (pp)": f"{d7_test.abs_diff * 100:+.3f}",
                    "Rel lift": f"{d7_test.rel_lift:+.2%}",
                    "Z-stat": round(d7_test.z_stat, 3),
                    "Raw p": f"{d7_test.p_value:.5f}",
                    "Holm adj p": f"{d7_test.adjusted_p_value:.5f}",
                    "Chi2 p": f"{d7_test.chi2_p_value:.5f}",
                    "Significant": "Yes" if d7_test.significant_adjusted else "No",
                },
            ]
        )
        st.dataframe(
            test_summary,
            width="stretch",
            hide_index=True,
            alt="Two-proportion Z-test, Chi-Square, and Holm-Bonferroni adjusted results for 1-day and 7-day retention.",
        )

        mde_col, curve_col = st.columns([1, 2])
        with mde_col:
            with st.card(
                "Minimum detectable effect",
                icon=":material/bolt:",
                caption="Two-proportion power at 80% target",
            ):
                st.metric("D7 baseline rate", f"{power_d7.baseline_rate:.2%}", border=True)
                st.metric("80% power MDE (abs)", f"{power_d7.mde_abs * 100:.2f} pp", border=True)
                st.metric("80% power MDE (rel)", f"{power_d7.mde_rel:.2%}", border=True)

        with curve_col.card(
            "Is the sample large enough to detect a practical drop?",
            icon=":material/timeline:",
            caption=f"Power curve across effect sizes (n_ctrl={power_d7.n_control:,}, n_treat={power_d7.n_treatment:,}, alpha={alpha})",
        ):
            _render_power_chart(power_d7, abs(d7_test.abs_diff) * 100.0)

        with st.card(
            "Engagement guardrail: sum_gamerounds",
            icon=":material/sports_esports:",
            caption="Non-parametric rank test alongside mean comparison",
        ):
            st.markdown(
                f"- **Welch's t-test (means):** {rounds_test.control_mean:.2f} (`gate_30`) vs "
                f"{rounds_test.treatment_mean:.2f} (`gate_40`), t={rounds_test.welch_t_stat:.3f}, "
                f"p={rounds_test.welch_p_value:.4f} (sensitive to extreme outliers).\n"
                f"- **Mann-Whitney U (rank distribution):** median {rounds_test.control_median:.0f} vs "
                f"{rounds_test.treatment_median:.0f}, p={rounds_test.mw_p_value:.4f} "
                f"(preferred for skewed game rounds)."
            )

    elif active_view == "Bootstrap & Bayes":
        st.subheader(f"Non-parametric bootstrap distributions ({n_boot:,} resamples)")
        b_left, b_right = st.columns(2)

        with b_left.card(
            "Where do 7-day retention bootstrap differences land?",
            icon=":material/bar_chart:",
            caption="Primary metric (gate_40 minus gate_30)",
        ):
            _render_histogram_chart(
                samples_pp=d7_boot.diffs * 100.0,
                ci_low_pp=d7_boot.ci_low * 100.0,
                ci_high_pp=d7_boot.ci_high * 100.0,
                obs_pp=d7_boot.observed_diff * 100.0,
                key="chart_boot_d7",
                series_name="D7 bootstrap draws",
                alt_text=(
                    f"Histogram of {n_boot:,} bootstrap differences for 7-day retention; "
                    f"CI [{d7_boot.ci_low * 100:+.2f}, {d7_boot.ci_high * 100:+.2f}] pp lies below zero."
                ),
            )
            m1, m2 = st.columns(2)
            m1.metric(
                f"{int((1 - alpha) * 100)}% bootstrap CI",
                f"[{d7_boot.ci_low * 100:+.2f}, {d7_boot.ci_high * 100:+.2f}] pp",
                border=True,
            )
            m2.metric(
                "P(gate_40 > gate_30)",
                f"{d7_boot.prob_treat_gt_control:.2%}",
                border=True,
            )

        with b_right.card(
            "Where do 1-day retention bootstrap differences land?",
            icon=":material/bar_chart:",
            caption="Secondary metric (gate_40 minus gate_30)",
        ):
            _render_histogram_chart(
                samples_pp=d1_boot.diffs * 100.0,
                ci_low_pp=d1_boot.ci_low * 100.0,
                ci_high_pp=d1_boot.ci_high * 100.0,
                obs_pp=d1_boot.observed_diff * 100.0,
                key="chart_boot_d1",
                series_name="D1 bootstrap draws",
                alt_text=(
                    f"Histogram of {n_boot:,} bootstrap differences for 1-day retention; "
                    f"CI [{d1_boot.ci_low * 100:+.2f}, {d1_boot.ci_high * 100:+.2f}] pp."
                ),
            )
            m3, m4 = st.columns(2)
            m3.metric(
                f"{int((1 - alpha) * 100)}% bootstrap CI",
                f"[{d1_boot.ci_low * 100:+.2f}, {d1_boot.ci_high * 100:+.2f}] pp",
                border=True,
            )
            m4.metric(
                "P(gate_40 > gate_30)",
                f"{d1_boot.prob_treat_gt_control:.2%}",
                border=True,
            )

        with st.card(
            "What is the Bayesian posterior probability that gate_40 wins?",
            icon=":material/query_stats:",
            caption="Beta-Binomial conjugate model with uniform Beta(1, 1) prior on 7-day retention",
        ):
            _render_histogram_chart(
                samples_pp=d7_bayes.diff_samples * 100.0,
                ci_low_pp=d7_bayes.credible_ci_low * 100.0,
                ci_high_pp=d7_bayes.credible_ci_high * 100.0,
                obs_pp=None,
                key="chart_bayes_d7",
                series_name="Posterior draws",
                alt_text=(
                    f"Bayesian posterior difference distribution for 7-day retention; "
                    f"P(gate_40 > gate_30) is {d7_bayes.prob_treat_beats_control:.2%}."
                ),
                height=280,
            )
            with st.grid(3):
                st.metric(
                    "P(gate_40 beats gate_30)",
                    f"{d7_bayes.prob_treat_beats_control:.2%}",
                    border=True,
                )
                st.metric(
                    "Expected loss if shipped",
                    f"{d7_bayes.expected_loss_ship_treat * 100:.4f} pp",
                    border=True,
                )
                st.metric(
                    "95% credible interval",
                    f"[{d7_bayes.credible_ci_low * 100:+.2f}, {d7_bayes.credible_ci_high * 100:+.2f}] pp",
                    border=True,
                )

    elif active_view == "Sensitivity":
        st.subheader("Sensitivity across outlier handling and cohort definitions")
        sens_df = compute_sensitivity_table(raw_df, alpha=alpha, n_boot=n_boot, seed=seed)
        st.dataframe(
            sens_df,
            width="stretch",
            hide_index=True,
            alt="Sensitivity comparison across raw ITT, outlier-removed, winsorized, and reached-level-30 cohorts.",
        )

        with st.card(
            "Does gate_30 hold an advantage across engagement tiers?",
            icon=":material/stacked_bar_chart:",
            caption="7-day retention grouped by total game rounds played",
        ):
            _render_engagement_tier_chart(df)

    else:
        left_notes, right_notes = st.columns([3, 2])
        with left_notes.card(
            "Interview talking points",
            icon=":material/record_voice_over:",
            caption="Concrete numbers and product intuition for DS and Analytics interviews",
        ):
            for point in decision.interview_talking_points:
                st.markdown(f"- {point}")

        with right_notes.card(
            "Caveats and follow-up experiments",
            icon=":material/science:",
            caption="Limitations and next iterations to propose",
        ):
            st.markdown("**Methodological caveats**")
            for caveat in decision.caveats:
                st.markdown(f"- {caveat}")
            st.markdown("**Recommended next tests**")
            for exp in decision.follow_up_experiments:
                st.markdown(f"- {exp}")

        report_expander = st.expander(
            "Preview full generated Markdown report",
            icon=":material/article:",
            on_change="rerun",
        )
        if report_expander.open:
            with report_expander:
                st.markdown(results["markdown_report"])


if __name__ == "__main__":
    main()
