"""Fast vectorized bootstrap confidence intervals for retention and engagement metrics."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd

from cookie_cats_ab.data import CONTROL_GROUP, TREATMENT_GROUP

BootstrapStat = Literal["mean", "median"]


@dataclass(frozen=True)
class BootstrapResult:
    """Bootstrap distribution summary for treatment minus control."""

    metric: str
    stat: BootstrapStat
    n_boot: int
    ci_level: float
    observed_control: float
    observed_treatment: float
    observed_diff: float
    observed_rel_lift: float
    boot_mean_diff: float
    boot_se: float
    ci_low: float
    ci_high: float
    rel_ci_low: float
    rel_ci_high: float
    prob_treat_gt_control: float
    prob_treat_lt_control: float
    diffs: np.ndarray
    rel_lifts: np.ndarray


def bootstrap_binary_retention(
    metric: str,
    control_success: int,
    control_n: int,
    treatment_success: int,
    treatment_n: int,
    n_boot: int = 10_000,
    ci_level: float = 0.95,
    seed: int = 42,
) -> BootstrapResult:
    """Run an exact non-parametric bootstrap for binary Bernoulli retention rates.

    Sampling ``n`` indices with replacement from a binary array of ``k`` ones and
    ``n - k`` zeros produces a resample sum distributed identically to
    ``Binomial(n, k / n)``. Using vectorized binomial draws gives exact equivalence
    with near-zero memory overhead on large datasets.
    """
    if control_n <= 0 or treatment_n <= 0:
        raise ValueError("Both sample sizes must be strictly positive.")
    if n_boot <= 0:
        raise ValueError("n_boot must be positive.")

    p_ctrl = control_success / control_n
    p_treat = treatment_success / treatment_n
    obs_diff = p_treat - p_ctrl
    obs_rel = obs_diff / p_ctrl if p_ctrl > 0 else 0.0

    rng = np.random.default_rng(seed)
    boot_ctrl = rng.binomial(n=control_n, p=p_ctrl, size=n_boot) / control_n
    boot_treat = rng.binomial(n=treatment_n, p=p_treat, size=n_boot) / treatment_n

    diffs = boot_treat - boot_ctrl
    rel_lifts = np.where(boot_ctrl > 0.0, diffs / boot_ctrl, 0.0)

    tail = (1.0 - ci_level) / 2.0
    ci_low, ci_high = np.quantile(diffs, [tail, 1.0 - tail])
    rel_ci_low, rel_ci_high = np.quantile(rel_lifts, [tail, 1.0 - tail])

    return BootstrapResult(
        metric=metric,
        stat="mean",
        n_boot=n_boot,
        ci_level=ci_level,
        observed_control=p_ctrl,
        observed_treatment=p_treat,
        observed_diff=obs_diff,
        observed_rel_lift=obs_rel,
        boot_mean_diff=float(np.mean(diffs)),
        boot_se=float(np.std(diffs, ddof=1)),
        ci_low=float(ci_low),
        ci_high=float(ci_high),
        rel_ci_low=float(rel_ci_low),
        rel_ci_high=float(rel_ci_high),
        prob_treat_gt_control=float(np.mean(diffs > 0.0)),
        prob_treat_lt_control=float(np.mean(diffs < 0.0)),
        diffs=diffs,
        rel_lifts=rel_lifts,
    )


def bootstrap_metric_difference(
    df: pd.DataFrame,
    metric: str,
    stat: BootstrapStat = "mean",
    n_boot: int = 10_000,
    ci_level: float = 0.95,
    seed: int = 42,
    batch_size: int = 500,
) -> BootstrapResult:
    """Compute a chunked vectorized bootstrap CI for ``treatment - control``.

    Uses exact Bernoulli resampling when ``metric`` is boolean/binary with ``stat='mean'``,
    and memory-bounded chunked index resampling for continuous/count metrics.
    """
    ctrl_arr = df.loc[df["version"] == CONTROL_GROUP, metric].to_numpy(dtype=np.float64)
    treat_arr = df.loc[df["version"] == TREATMENT_GROUP, metric].to_numpy(dtype=np.float64)

    if len(ctrl_arr) == 0 or len(treat_arr) == 0:
        raise ValueError("Both control and treatment groups must be non-empty.")

    is_binary = bool(
        np.isin(ctrl_arr, [0.0, 1.0]).all() and np.isin(treat_arr, [0.0, 1.0]).all()
    )
    if is_binary and stat == "mean":
        return bootstrap_binary_retention(
            metric=metric,
            control_success=int(ctrl_arr.sum()),
            control_n=len(ctrl_arr),
            treatment_success=int(treat_arr.sum()),
            treatment_n=len(treat_arr),
            n_boot=n_boot,
            ci_level=ci_level,
            seed=seed,
        )

    stat_fn = np.mean if stat == "mean" else np.median
    obs_ctrl = float(stat_fn(ctrl_arr))
    obs_treat = float(stat_fn(treat_arr))
    obs_diff = obs_treat - obs_ctrl
    obs_rel = obs_diff / obs_ctrl if obs_ctrl != 0.0 else 0.0

    rng = np.random.default_rng(seed)
    boot_ctrl = np.empty(n_boot, dtype=np.float64)
    boot_treat = np.empty(n_boot, dtype=np.float64)

    for start in range(0, n_boot, batch_size):
        size = min(batch_size, n_boot - start)
        c_idx = rng.integers(0, len(ctrl_arr), size=(size, len(ctrl_arr)))
        t_idx = rng.integers(0, len(treat_arr), size=(size, len(treat_arr)))
        boot_ctrl[start : start + size] = stat_fn(ctrl_arr[c_idx], axis=1)
        boot_treat[start : start + size] = stat_fn(treat_arr[t_idx], axis=1)

    diffs = boot_treat - boot_ctrl
    rel_lifts = np.where(boot_ctrl != 0.0, diffs / boot_ctrl, 0.0)

    tail = (1.0 - ci_level) / 2.0
    ci_low, ci_high = np.quantile(diffs, [tail, 1.0 - tail])
    rel_ci_low, rel_ci_high = np.quantile(rel_lifts, [tail, 1.0 - tail])

    return BootstrapResult(
        metric=metric,
        stat=stat,
        n_boot=n_boot,
        ci_level=ci_level,
        observed_control=obs_ctrl,
        observed_treatment=obs_treat,
        observed_diff=obs_diff,
        observed_rel_lift=obs_rel,
        boot_mean_diff=float(np.mean(diffs)),
        boot_se=float(np.std(diffs, ddof=1)),
        ci_low=float(ci_low),
        ci_high=float(ci_high),
        rel_ci_low=float(rel_ci_low),
        rel_ci_high=float(rel_ci_high),
        prob_treat_gt_control=float(np.mean(diffs > 0.0)),
        prob_treat_lt_control=float(np.mean(diffs < 0.0)),
        diffs=diffs,
        rel_lifts=rel_lifts,
    )
