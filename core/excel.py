"""Lõi xử lý Excel: gộp nhiều DataFrame và xuất ra file .xlsx (bytes)."""

from __future__ import annotations

from io import BytesIO

import pandas as pd


def merge_dataframes(
    dfs: list[pd.DataFrame],
    add_source: bool = False,
    sources: list[str] | None = None,
) -> pd.DataFrame:
    """Gộp nhiều bảng vào 1 DataFrame duy nhất (union cột, an toàn khi lệch cột)."""
    frames: list[pd.DataFrame] = []
    for i, df in enumerate(dfs):
        d = df.copy()
        if add_source and sources is not None and i < len(sources):
            d.insert(0, "Nguồn", sources[i])
        frames.append(d)
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def dataframe_to_excel_bytes(df: pd.DataFrame, sheet_name: str = "Data") -> bytes:
    """Chuyển DataFrame thành nội dung file .xlsx (bytes) để tải về."""
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name=sheet_name)
    return buffer.getvalue()
