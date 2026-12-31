"""Shared pytest fixtures for Cookie Cats A/B test suite."""

from __future__ import annotations

import pandas as pd
import pytest

from cookie_cats_ab.data import generate_synthetic_cookie_cats


@pytest.fixture
def balanced_df() -> pd.DataFrame:
    """Balanced synthetic A/B dataset where gate_30 outperforms gate_40 on D7 retention."""
    return generate_synthetic_cookie_cats(
        n_users=12_000,
        seed=42,
        control_share=0.5,
        d1_control=0.45,
        d1_treatment=0.445,
        d7_control=0.20,
        d7_treatment=0.17,
        include_extreme_outlier=True,
    )


@pytest.fixture
def srm_failing_df() -> pd.DataFrame:
    """Heavily imbalanced dataset designed to trigger Sample Ratio Mismatch."""
    return generate_synthetic_cookie_cats(
        n_users=4_000,
        seed=7,
        control_share=0.60,
        include_extreme_outlier=False,
    )


@pytest.fixture
def positive_lift_df() -> pd.DataFrame:
    """Synthetic dataset where gate_40 significantly improves D7 retention."""
    return generate_synthetic_cookie_cats(
        n_users=12_000,
        seed=99,
        control_share=0.5,
        d1_control=0.44,
        d1_treatment=0.46,
        d7_control=0.18,
        d7_treatment=0.215,
        include_extreme_outlier=False,
    )
