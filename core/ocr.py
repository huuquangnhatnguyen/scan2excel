"""Lõi OCR: ảnh scan -> bảng (pandas DataFrame) bằng Gemini Vision.

Module này KHÔNG phụ thuộc Streamlit hay bất kỳ framework UI nào,
nên có thể tái sử dụng nguyên vẹn nếu sau này chuyển sang FastAPI/React.
"""

from __future__ import annotations

import json
import os
import re
import time

import pandas as pd
from google import genai
from google.genai import types

DEFAULT_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

EXTRACTION_PROMPT = """Bạn là công cụ OCR chuyên trích xuất bảng từ ảnh scan tài liệu tiếng Việt.
Hãy đọc kỹ ảnh và trích xuất TOÀN BỘ dữ liệu trong bảng.

Yêu cầu:
- Giữ nguyên CHÍNH XÁC văn bản tiếng Việt: đầy đủ dấu thanh (sắc, huyền, hỏi, ngã, nặng) và dấu mũ (â, ê, ô, ơ, ư, đ).
- Trả về đúng cấu trúc hàng và cột như trong ảnh.
- Ô trống để là chuỗi rỗng "".
- KHÔNG bịa thêm dữ liệu không có trong ảnh.
- Nếu có nhiều bảng, gộp lại theo thứ tự từ trên xuống dưới.

Trả về DUY NHẤT một JSON theo đúng định dạng:
{"headers": ["Cột 1", "Cột 2"], "rows": [["giá trị", "giá trị"], ["...", "..."]]}
"""


def _get_client(api_key: str | None = None) -> genai.Client:
    key = api_key or os.getenv("GEMINI_API_KEY")
    if not key:
        raise ValueError(
            "Chưa có GEMINI_API_KEY. Đặt trong file .env hoặc truyền tham số api_key."
        )
    return genai.Client(api_key=key)


def _normalize_rows(rows: list, n_cols: int) -> list[list]:
    """Đảm bảo mọi hàng có đúng số cột (cắt bớt hoặc đệm chuỗi rỗng)."""
    normalized = []
    for row in rows:
        row = list(row) if isinstance(row, (list, tuple)) else [row]
        if len(row) < n_cols:
            row = row + [""] * (n_cols - len(row))
        elif len(row) > n_cols:
            row = row[:n_cols]
        normalized.append(row)
    return normalized


def _parse_retry_delay(message: str, default: float) -> float:
    """Đọc số giây cần chờ từ thông báo lỗi của Gemini (nếu có)."""
    match = re.search(r"retry in ([0-9.]+)s", message)
    if match:
        return float(match.group(1))
    return default


def _generate_with_retry(client, model, contents, config, max_retries: int = 4):
    """Gọi Gemini, tự thử lại với backoff khi gặp 429 (giới hạn tạm thời)."""
    delay = 2.0
    for attempt in range(max_retries + 1):
        try:
            return client.models.generate_content(
                model=model, contents=contents, config=config
            )
        except Exception as e:  # noqa: BLE001
            msg = str(e)
            is_rate_limited = "429" in msg or "RESOURCE_EXHAUSTED" in msg
            # limit: 0 = free tier chưa được cấp -> retry vô ích, báo lỗi luôn.
            if not is_rate_limited or "limit: 0" in msg or attempt == max_retries:
                raise
            wait = _parse_retry_delay(msg, delay)
            time.sleep(wait)
            delay *= 2  # exponential backoff


def extract_table(
    image_bytes: bytes,
    mime_type: str = "image/png",
    api_key: str | None = None,
    model: str = DEFAULT_MODEL,
) -> pd.DataFrame:
    """Nhận diện bảng trong 1 ảnh, trả về DataFrame."""
    client = _get_client(api_key)

    response = _generate_with_retry(
        client,
        model,
        contents=[
            types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
            EXTRACTION_PROMPT,
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0,
        ),
    )

    data = json.loads(response.text)
    headers = data.get("headers") or []
    rows = data.get("rows") or []

    if headers:
        rows = _normalize_rows(rows, len(headers))
        return pd.DataFrame(rows, columns=headers)
    return pd.DataFrame(rows)
