# Cookie Cats A/B Test Analysis

An end-to-end, interview-ready A/B test evaluation and interactive **Streamlit** dashboard analyzing the Kaggle **Cookie Cats** mobile game experiment (`gate_30` vs. `gate_40`).

## Business Question

In **Cookie Cats**, players encounter progression gates that require waiting or making an in-app purchase before advancing. This experiment tests whether moving the first gate from **Level 30 (`gate_30`, control)** to **Level 40 (`gate_40`, treatment)** improves **1-day** and **7-day player retention**.

## What This Project Covers

1. **Experiment Integrity & Hygiene (`diagnostics.py`)**
   - Schema validation, duplicate `userid` checks, zero-round install profiling, and extreme outlier detection (`sum_gamerounds`).
   - **Sample Ratio Mismatch (SRM)** Chi-Square goodness-of-fit test ($\alpha = 0.001$).
   - Engagement distribution balance (Kolmogorov-Smirnov, Mann-Whitney U, and share reaching Level 30+).
   - **Statistical Power & Minimum Detectable Effect (MDE)** calculation and power curves.
2. **Hypothesis Testing & Multiple Testing Correction (`stats_tests.py`)**
   - Pooled two-proportion Z-test and Pearson Chi-Square test for `retention_1` and `retention_7`.
   - **Holm-Bonferroni** family-wise error correction across retention endpoints.
   - Non-parametric Mann-Whitney U and Welch's t-test for skewed `sum_gamerounds`.
   - **Bayesian Beta-Binomial** posterior probability $P(\text{gate\_40} > \text{gate\_30})$ and Expected Loss.
3. **Vectorized Bootstrap Confidence Intervals (`bootstrap.py`)**
   - Reproducible 10,000-resample percentile confidence intervals for absolute and relative retention differences.
4. **Ship / No-Ship Decision Engine (`decision.py`)**
   - Automated decision rubric, sensitivity analysis (raw vs. P99.9 outlier-filtered vs. `sum_gamerounds >= 30` diagnostic cohort), and **Interview Playbook** tab.

## Quickstart (Local)

1. Place `cookie_cats.csv` in `data/raw/cookie_cats.csv` (or upload it directly in the app sidebar).
2. Create a virtual environment and install dependencies:
   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
3. Run the Streamlit app:
   ```bash
   streamlit run app.py
   ```
4. Generate a reproducible Markdown & JSON report from the CLI:
   ```bash
   python scripts/run_analysis.py --input data/raw/cookie_cats.csv --out-dir reports
   ```
5. Run automated tests:
   ```bash
   pytest -v
   ```

## Deploy to Streamlit Community Cloud

1. Push this repository to GitHub (make sure `data/raw/cookie_cats.csv` is included if you want the live app to pre-load the dataset automatically).
2. Go to [share.streamlit.io](https://share.streamlit.io/) and click **New app**.
3. Select your GitHub repository, branch (`main`), and set **Main file path** to `app.py`.
4. Click **Deploy**: Streamlit Community Cloud automatically installs `requirements.txt` and respects `.streamlit/config.toml`.
