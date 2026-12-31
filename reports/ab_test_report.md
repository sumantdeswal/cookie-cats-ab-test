# Cookie Cats A/B Test Analysis Report

## Executive Verdict: **DO NOT SHIP gate_40 (Keep gate_30)**

**Confidence:** High confidence (statistically and practically significant loss)

Moving the first progression gate from level 30 to level 40 significantly reduced 7-day retention by 0.82 percentage points (19.02% to 18.20%; Holm p=0.0031; 95% bootstrap CI [-1.34, -0.31] pp). Keeping the gate at level 30 protects long-term retention.

## 1. Experiment Integrity & Data Quality

- **Total Rows:** 90,189 (Unique users: 90,189, Duplicates: 0)
- **Zero-Round Installs:** 3,994 (4.43%)
- **Max Game Rounds:** 49,854 (P99: 493.0, P99.9: 1073.6)
- **SRM Check:** `44,700` (`gate_30`, 49.56%) vs `45,489` (`gate_40`, 50.44%), $\chi^2 = 6.9024$, $p = 0.0086$ -> **PASS**
- **Engagement Balance (sum_gamerounds):** Mann-Whitney $p = 0.0502$, KS $p = 0.0171$, Reached Level 30+: 37.26% vs 36.52% ($p = 0.0211$)
- **Statistical Power (D7 Baseline 19.02%):** 80% power MDE = 0.74 pp (3.88% relative)

## 2. Hypothesis Tests & Bootstrap Confidence Intervals

| Metric | gate_30 (Control) | gate_40 (Treatment) | Abs Diff (pp) | Rel Lift | Z-test p | Holm Adj p | 95% Bootstrap CI (pp) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1-Day Retention | 44.82% | 44.23% | -0.59 | -1.32% | 0.0744 | 0.0744 | [-1.25, +0.06] |
| 7-Day Retention | 19.02% | 18.20% | -0.82 | -4.31% | 0.0016 | 0.0031 | [-1.34, -0.31] |

### Additional Checks
- **Bayesian Beta-Binomial (D7):** $P(\text{gate\_40} > \text{gate\_30}) = 0.10%$, $P(\text{gate\_30} > \text{gate\_40}) = 99.90%$, Expected Loss of shipping `gate_40` = 0.8217 pp.
- **Game Rounds Guardrail:** Mean 52.46 vs 51.30 (Welch $p = 0.3759$); Median 17 vs 16 (Mann-Whitney $p = 0.0502$).

## 3. Decision Rubric

- **[PASS] Randomization Integrity (SRM):** Group split is balanced (44,700 gate_30 vs. 45,489 gate_40; 49.56% / 50.44%, chi2 p=0.0086).
- **[FAIL] Primary Metric: 7-Day Retention:** gate_30=19.02% vs gate_40=18.20% (-0.82 pp, Holm-adjusted p=0.0031, 95% bootstrap CI [-1.34, -0.31] pp, Bayesian P(gate_40 > gate_30)=0.1%).
- **[INFO] Secondary Metric: 1-Day Retention:** gate_30=44.82% vs gate_40=44.23% (-0.59 pp, Holm-adjusted p=0.0744, 95% bootstrap CI [-1.25, +0.06] pp).
- **[INFO] Guardrail: Player Engagement (sum_gamerounds):** Median rounds=17 (gate_30) vs 16 (gate_40); Mann-Whitney U p=0.0502.

## 4. Recommendations & Interview Talking Points

- Retain the progression gate at level 30 (control) as the production experience.
- Frame the intuition around hedonic adaptation: forcing a short break at level 30 prevents rapid binge burnout and brings players back on Day 7.
- Monitor monetization (in-app purchases / ad impressions) alongside retention in future gate experiments before making permanent economy changes.

### Interview Talking Points

- Integrity First (SRM): Verified the 44,700 vs 45,489 split with a Chi-Square goodness-of-fit test (p=0.0086), ruling out SRM.
- Primary Decision Metric: On 7-day retention, gate_30 achieved 19.02% vs 18.20% for gate_40 (-0.82 pp, relative lift -4.31%). Both Z-test (Holm p=0.0031) and 95% bootstrap CI ([-1.34, -0.31] pp) exclude zero.
- Bayesian Framing: Posterior probability that gate_30 beats gate_40 on D7 retention is 99.9%, with expected retention loss of 0.822 pp if we mistakenly ship gate_40.
- Secondary & Guardrail Context: 1-day retention moved by -0.59 pp (Holm p=0.0744) because many players have not hit level 30 within 24 hours (classic Intent-to-Treat dilution).
- Outlier & Skew Awareness: sum_gamerounds is heavily right-skewed (including an extreme outlier in gate_30), so Mann-Whitney U and 99.9th-percentile sensitivity checks are essential instead of relying blindly on mean t-tests.

### Caveats & Follow-Up Experiments

- **Caveat:** No user-level timestamps, acquisition channel, platform (iOS/Android), or country covariates are present in the dataset.
- **Caveat:** No revenue or ad-monetization metrics are included; retention loss might or might not be offset by IAP behavior.
- **Caveat:** Subsetting to sum_gamerounds >= 30 conditions on a post-treatment variable and should only be used as a diagnostic check, not the primary causal estimate.
- **Next Test:** Test an earlier gate (e.g., level 20 or level 25) to map the retention curve vs. gate placement.
- **Next Test:** Test personalized or dynamic gate timers (e.g., shorter wait for high-intent cohorts vs. standard wait).
- **Next Test:** Instrument time-to-gate-30 and post-gate churn funnel events to isolate exact drop-off mechanics.
