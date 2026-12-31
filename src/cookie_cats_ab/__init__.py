"""Cookie Cats A/B Test Analysis package."""

from cookie_cats_ab.bootstrap import (
    BootstrapResult,
    bootstrap_binary_retention,
    bootstrap_metric_difference,
)
from cookie_cats_ab.data import (
    CONTROL_GROUP,
    TREATMENT_GROUP,
    DataValidationError,
    apply_analysis_filters,
    generate_synthetic_cookie_cats,
    load_cookie_cats,
)
from cookie_cats_ab.decision import (
    DecisionCriterion,
    DecisionReport,
    evaluate_ship_decision,
    render_markdown_report,
)
from cookie_cats_ab.diagnostics import (
    DataQualitySummary,
    EngagementBalanceResult,
    PowerAnalysisResult,
    SRMResult,
    check_engagement_balance,
    check_srm,
    compute_mde_and_power,
    summarize_data_quality,
)
from cookie_cats_ab.stats_tests import (
    BayesianABResult,
    GameRoundsTestResult,
    ProportionTestResult,
    bayesian_beta_binomial_ab,
    gamerounds_comparison_tests,
    run_retention_hypothesis_tests,
    two_proportion_z_test,
)

__all__ = [
    "CONTROL_GROUP",
    "TREATMENT_GROUP",
    "DataValidationError",
    "load_cookie_cats",
    "apply_analysis_filters",
    "generate_synthetic_cookie_cats",
    "SRMResult",
    "DataQualitySummary",
    "EngagementBalanceResult",
    "PowerAnalysisResult",
    "check_srm",
    "summarize_data_quality",
    "check_engagement_balance",
    "compute_mde_and_power",
    "ProportionTestResult",
    "GameRoundsTestResult",
    "BayesianABResult",
    "two_proportion_z_test",
    "run_retention_hypothesis_tests",
    "gamerounds_comparison_tests",
    "bayesian_beta_binomial_ab",
    "BootstrapResult",
    "bootstrap_binary_retention",
    "bootstrap_metric_difference",
    "DecisionCriterion",
    "DecisionReport",
    "evaluate_ship_decision",
    "render_markdown_report",
]
