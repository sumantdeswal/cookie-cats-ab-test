# Design Direction: Cookie Cats A/B Test Workbench

## Design Read
Reading this as: Product experimentation workbench for Data Scientists and Product Analysts, in an analytical editorial style (`Inter` + `JetBrains Mono`, crisp slate surfaces, dual light/dark themes, single Cobalt primary `#1D4ED8` / `#2563EB` paired with high-contrast Amber-Orange `#EA580C` / `#FB923C` for treatment comparison), dial `ENERGY 1 / RHYTHM 2 / MOTION 1`.

Dial: ENERGY 1 / RHYTHM 2 / MOTION 1

## Liveliness Dials & Levers
- **ENERGY 1 (Calm):** Analytical precision where statistical evidence and clear decision outcomes lead without marketing flare.
- **RHYTHM 2 (Balanced):** Asymmetric 2:1 primary-vs-secondary split on the executive view, alternating two-column comparisons, full-width power/posterior diagnostics, and structured tables across views.
- **MOTION 1 (Functional):** Native hover states and Apache ECharts data transitions when filters change; zero decorative loops or bounce animations.
- **One focal point per view:** The Ship/No-Ship verdict and primary 7-day retention decision card anchor the overview; each analysis view answers one explicit product or statistical question.
- **One deliberate accent:** Cobalt Blue (`#1D4ED8` light / `#2563EB` dark) drives active controls and the `gate_30` control series; `gate_40` treatment uses color-blind-distinct Amber-Orange (`#EA580C` light / `#FB923C` dark). Semantic red/green appear only on outcome verdicts and decision rubric badges.

## Reasoned Visual Decisions (R-31)
- **Palette (`.streamlit/config.toml`):** Dual `[theme.light]` and `[theme.dark]` slate-neutral surfaces keep data tables and ECharts readable in both modes while meeting contrast targets.
- **Typography:** `Inter` provides crisp UI legibility for sentence-cased analytical headings and tables; `JetBrains Mono` aligns numerical readouts and code snippets cleanly.
- **Native Components (`st.card`, `st.error`/`st.success`, `st.segmented_control`, `st.echarts_chart`):** Zero raw HTML/CSS injection ensures full theme inheritance, keyboard operability, and dark-mode parity.
- **Question-Led Charts:** Every chart card poses the decision question it answers in its title and carries a plain-text `alt` takeaway.
