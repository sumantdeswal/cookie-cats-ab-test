"""Tests for data loading, schema validation, and sensitivity filtering."""

from __future__ import annotations

from io import StringIO

import pandas as pd
import pytest

from cookie_cats_ab.data import (
    DataValidationError,
    apply_analysis_filters,
    load_cookie_cats,
)


def test_load_cookie_cats_validates_and_coerces_types() -> None:
    csv_text = (
        "userid,version,sum_gamerounds,retention_1,retention_7\n"
        "1,gate_30,10,True,False\n"
        "2,gate_40,45,0,1\n"
        "3,gate_30,0,false,true\n"
    )
    df = load_cookie_cats(StringIO(csv_text))
    assert len(df) == 3
    assert df["retention_1"].dtype == bool
    assert df["retention_7"].dtype == bool
    assert df["retention_1"].tolist() == [True, False, False]
    assert df["retention_7"].tolist() == [False, True, True]


def test_load_cookie_cats_rejects_bad_columns_and_versions() -> None:
    missing_col_csv = "userid,version,sum_gamerounds,retention_1\n1,gate_30,5,True\n"
    with pytest.raises(DataValidationError, match="Missing required columns"):
        load_cookie_cats(StringIO(missing_col_csv))

    bad_version_csv = (
        "userid,version,sum_gamerounds,retention_1,retention_7\n"
        "1,gate_50,10,True,False\n"
    )
    with pytest.raises(DataValidationError, match="Unexpected experiment versions"):
        load_cookie_cats(StringIO(bad_version_csv))

    neg_rounds_csv = (
        "userid,version,sum_gamerounds,retention_1,retention_7\n"
        "1,gate_30,-2,True,False\n"
    )
    with pytest.raises(DataValidationError, match="negative values"):
        load_cookie_cats(StringIO(neg_rounds_csv))


def test_apply_analysis_filters_outlier_and_segment(balanced_df: pd.DataFrame) -> None:
    max_raw = int(balanced_df["sum_gamerounds"].max())
    assert max_raw == 49_854

    removed_df, meta_removed = apply_analysis_filters(balanced_df, outlier_strategy="remove_p999")
    assert len(removed_df) < len(balanced_df)
    assert int(removed_df["sum_gamerounds"].max()) <= meta_removed["p999_cutoff"]

    wins_df, meta_wins = apply_analysis_filters(balanced_df, outlier_strategy="winsorize_999")
    assert len(wins_df) == len(balanced_df)
    assert int(wins_df["sum_gamerounds"].max()) == int(round(meta_wins["p999_cutoff"]))

    seg_df, _ = apply_analysis_filters(balanced_df, segment="reached_gate_30")
    assert (seg_df["sum_gamerounds"] >= 30).all()
