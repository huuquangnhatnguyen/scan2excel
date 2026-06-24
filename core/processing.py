"""Lõi xử lý dữ liệu bằng pandas: lọc theo keyword, sắp xếp, đếm occurrence.

Đây là nơi mở rộng các tính năng phân tích trong tương lai.
"""

from __future__ import annotations

import pandas as pd


def filter_by_keyword(
    df: pd.DataFrame, keyword: str, column: str | None = None
) -> pd.DataFrame:
    """Lọc các hàng chứa keyword (không phân biệt hoa thường).

    column=None nghĩa là tìm trên toàn bộ các cột.
    """
    if not keyword:
        return df
    if column and column in df.columns:
        mask = df[column].astype(str).str.contains(keyword, case=False, na=False)
    else:
        mask = df.apply(
            lambda row: row.astype(str)
            .str.contains(keyword, case=False, na=False)
            .any(),
            axis=1,
        )
    return df[mask]


def sort_by_column(
    df: pd.DataFrame, column: str, ascending: bool = True
) -> pd.DataFrame:
    """Sắp xếp theo 1 cột (ổn định)."""
    if column and column in df.columns:
        return df.sort_values(by=column, ascending=ascending, kind="stable")
    return df


def count_occurrence(
    df: pd.DataFrame, keyword: str, column: str | None = None
) -> int:
    """Đếm số HÀNG chứa keyword."""
    if not keyword:
        return 0
    if column and column in df.columns:
        return int(
            df[column].astype(str).str.contains(keyword, case=False, na=False).sum()
        )
    return int(
        df.apply(
            lambda row: row.astype(str)
            .str.contains(keyword, case=False, na=False)
            .any(),
            axis=1,
        ).sum()
    )


def value_counts(df: pd.DataFrame, column: str) -> pd.Series:
    """Thống kê tần suất từng giá trị trong 1 cột."""
    if column and column in df.columns:
        return df[column].astype(str).value_counts()
    return pd.Series(dtype="int64")
