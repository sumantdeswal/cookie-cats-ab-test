"""Integration tests for the Streamlit dashboard across views and controls."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def test_streamlit_app_renders_all_views_cleanly() -> None:
    at = AppTest.from_file(str(APP_PATH), default_timeout=30)
    at.run()
    assert not at.exception
    assert len(at.title) == 1
    assert "Cookie Cats A/B test analysis" in at.title[0].value

    views = [
        "Split & integrity",
        "Tests & power",
        "Bootstrap & Bayes",
        "Sensitivity",
        "Interview notes",
        "Executive decision",
    ]
    for view in views:
        at.segmented_control(key="active_view").set_value(view).run()
        assert not at.exception, f"Exception on view '{view}': {at.exception}"


def test_streamlit_app_sidebar_filters_and_reset() -> None:
    at = AppTest.from_file(str(APP_PATH), default_timeout=30)
    at.run()
    assert not at.exception

    at.segmented_control(key="source_choice").set_value("Synthetic").run()
    assert not at.exception

    at.segmented_control(key="outlier_mode").set_value("Drop >P99.9").run()
    assert not at.exception

    at.segmented_control(key="cohort_mode").set_value("Reached 30+ (diag)").run()
    assert not at.exception
    assert len(at.warning) >= 1

    at.button(key="reset_controls").click().run()
    assert not at.exception
    assert at.segmented_control(key="outlier_mode").value == "Raw (all)"
    assert at.segmented_control(key="cohort_mode").value == "All players (ITT)"
