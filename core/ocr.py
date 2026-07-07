"""Lõi OCR: ảnh scan -> bảng (pandas DataFrame) bằng Gemini Vision.

Module này KHÔNG phụ thuộc Streamlit hay bất kỳ framework UI nào,
nên có thể tái sử dụng nguyên vẹn nếu sau này chuyển sang FastAPI/React.

Các bước tăng độ chính xác OCR:
- Tiền xử lý ảnh (xoay đúng chiều theo EXIF, phóng to ảnh nhỏ, tăng tương phản).
- Yêu cầu Gemini đọc ảnh ở độ phân giải cao (media_resolution=HIGH).
- Prompt chặt chẽ, nhấn mạnh đọc chính xác từng ô, không bịa dữ liệu.
- Bóc tách JSON và chuẩn hoá bảng an toàn (không cắt mất cột khi model
  trả thiếu tiêu đề).
"""

from __future__ import annotations

import io
import json
import os
import re
import time

import pandas as pd
from google import genai
from google.genai import types
from PIL import Image, ImageOps

DEFAULT_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

# Ảnh có cạnh ngắn nhỏ hơn ngưỡng này sẽ được phóng to để chữ rõ hơn (px).
MIN_UPSCALE_DIM = 1600
# Chặn trên cạnh dài để tránh ảnh quá lớn sau khi phóng to (px).
MAX_DIM = 4000

SYSTEM_INSTRUCTION = (
    "Bạn là công cụ OCR bảng biểu chính xác cao, chuyên tài liệu tiếng Việt. "
    "Bạn đọc kỹ từng ô và CHỈ trích xuất đúng những gì nhìn thấy, tuyệt đối "
    "không suy đoán hay bịa thêm."
)

EXTRACTION_PROMPT = """Trích xuất TOÀN BỘ dữ liệu trong bảng từ ảnh, đọc kỹ từng ô một.

Yêu cầu bắt buộc:
- Đọc chính xác từng ký tự. Với tiếng Việt: giữ ĐẦY ĐỦ dấu thanh (sắc, huyền, hỏi, ngã, nặng) và dấu mũ/móc (â, ê, ô, ơ, ư, đ). Không bỏ dấu, không đoán mò.
- Với chữ số: chép chính xác từng con số cùng dấu phân cách (dấu phẩy/chấm). KHÔNG làm tròn, KHÔNG tự tính toán, KHÔNG đổi định dạng.
- Giữ nguyên số hàng và số cột đúng như trong ảnh. Mỗi phần tử của "rows" phải có số ô đúng bằng số cột trong "headers".
- Ô trống để là chuỗi rỗng "". Với ô gộp (merged cell): điền cùng một giá trị cho tất cả ô mà nó bao phủ.
- KHÔNG bịa thêm dữ liệu. KHÔNG tự thêm hàng "Tổng", ghi chú, hay cột không có trong ảnh.
- Nếu một phần chữ bị mờ/khuất không đọc chắc chắn, chỉ ghi phần đọc được, KHÔNG bịa phần còn lại.
- Nếu có nhiều bảng, gộp theo thứ tự từ trên xuống dưới; dùng chung một bộ "headers" nếu các bảng cùng cấu trúc.

Chỉ trả về DUY NHẤT một JSON đúng định dạng, không kèm giải thích:
{"headers": ["Cột 1", "Cột 2"], "rows": [["giá trị", "giá trị"], ["...", "..."]]}
"""


def _get_client(api_key: str | None = None) -> genai.Client:
    key = api_key or os.getenv("GEMINI_API_KEY")
    if not key:
        raise ValueError(
            "Chưa có GEMINI_API_KEY. Đặt trong file .env hoặc truyền tham số api_key."
        )
    return genai.Client(api_key=key)


def _preprocess_image(image_bytes: bytes, mime_type: str) -> tuple[bytes, str]:
    """Chuẩn hoá ảnh trước khi gửi cho Gemini để đọc chính xác hơn.

    - Xoay đúng chiều theo EXIF (ảnh chụp điện thoại hay bị xoay).
    - Phóng to ảnh nhỏ để chữ đủ lớn, dễ đọc.
    - Tăng tương phản nhẹ để chữ tách khỏi nền.

    Nếu xử lý lỗi (định dạng lạ...), trả lại ảnh gốc để không chặn luồng.
    """
    try:
        img = Image.open(io.BytesIO(image_bytes))
        img = ImageOps.exif_transpose(img)  # ảnh điện thoại
        img = img.convert("RGB")

        w, h = img.size
        short_side = min(w, h)
        if short_side and short_side < MIN_UPSCALE_DIM:
            scale = MIN_UPSCALE_DIM / short_side
            new_w, new_h = int(round(w * scale)), int(round(h * scale))
            long_side = max(new_w, new_h)
            if long_side > MAX_DIM:  # chặn trên
                shrink = MAX_DIM / long_side
                new_w, new_h = int(round(new_w * shrink)), int(round(new_h * shrink))
            img = img.resize((max(new_w, 1), max(new_h, 1)), Image.Resampling.LANCZOS)

        img = ImageOps.autocontrast(img, cutoff=1)

        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        return buffer.getvalue(), "image/png"
    except Exception:  # noqa: BLE001
        return image_bytes, mime_type


def _parse_json(text: str) -> dict:
    """Bóc JSON từ phản hồi, chịu được ```json ... ``` hoặc chữ thừa xung quanh."""
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            return json.loads(match.group(0))
        raise


def _to_dataframe(headers: list, rows: list) -> pd.DataFrame:
    """Dựng DataFrame an toàn: không cắt mất cột khi model trả thiếu tiêu đề.

    Số cột lấy theo max(len(headers), số ô nhiều nhất trong các hàng). Header
    thiếu được đệm thành "Cột N", hàng thiếu ô được đệm chuỗi rỗng.
    """
    norm_rows = [
        list(r) if isinstance(r, (list, tuple)) else [r] for r in (rows or [])
    ]
    headers = list(headers or [])
    max_row_len = max((len(r) for r in norm_rows), default=0)
    n_cols = max(len(headers), max_row_len)
    if n_cols == 0:
        return pd.DataFrame()

    for i in range(len(headers), n_cols):
        headers.append(f"Cột {i + 1}")
    headers = headers[:n_cols]

    fixed: list[list] = []
    for r in norm_rows:
        if len(r) < n_cols:
            r = r + [""] * (n_cols - len(r))
        else:
            r = r[:n_cols]
        fixed.append(["" if cell is None else cell for cell in r])

    return pd.DataFrame(fixed, columns=headers)


def _parse_retry_delay(message: str, default: float) -> float:
    """Đọc số giây cần chờ từ thông báo lỗi của Gemini (nếu có)."""
    match = re.search(r"retry in ([0-9.]+)s", message)
    if match:
        return float(match.group(1))
    return default


def _is_unsupported_config_error(message: str) -> bool:
    """Đoán xem lỗi có phải do một tuỳ chọn config không được hỗ trợ hay không.

    Dùng để fallback về cấu hình tối thiểu (không media_resolution) nếu model /
    tài khoản không nhận tuỳ chọn nâng cao. KHÔNG tính lỗi rate-limit (429).
    """
    msg = message.lower()
    if "429" in msg or "resource_exhausted" in msg:
        return False
    markers = (
        "invalid_argument",
        "media_resolution",
        "not supported",
        "unknown field",
        "unrecognized",
        "400",
    )
    return any(m in msg for m in markers)


def _build_config(enhanced: bool) -> types.GenerateContentConfig:
    """Cấu hình generate. enhanced=True bật media_resolution=HIGH để đọc chữ nhỏ."""
    kwargs: dict = dict(
        system_instruction=SYSTEM_INSTRUCTION,
        response_mime_type="application/json",
        temperature=0,
    )
    if enhanced:
        kwargs["media_resolution"] = types.MediaResolution.MEDIA_RESOLUTION_HIGH
    return types.GenerateContentConfig(**kwargs)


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

    proc_bytes, proc_mime = _preprocess_image(image_bytes, mime_type)
    contents = [
        types.Part.from_bytes(data=proc_bytes, mime_type=proc_mime),
        EXTRACTION_PROMPT,
    ]

    try:
        response = _generate_with_retry(
            client, model, contents, _build_config(enhanced=True)
        )
    except Exception as e:  # noqa: BLE001
        # Nếu tuỳ chọn nâng cao không được hỗ trợ, thử lại với config tối thiểu.
        if _is_unsupported_config_error(str(e)):
            response = _generate_with_retry(
                client, model, contents, _build_config(enhanced=False)
            )
        else:
            raise

    data = _parse_json(response.text)
    headers = data.get("headers") or []
    rows = data.get("rows") or []
    return _to_dataframe(headers, rows)
