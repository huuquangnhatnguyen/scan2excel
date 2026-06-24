"""Giao diện Streamlit (lớp vỏ mỏng) — chỉ gọi vào core/.

Chạy:  streamlit run app.py
"""

import os

import streamlit as st
from dotenv import load_dotenv

from core import processing
from core.excel import dataframe_to_excel_bytes, merge_dataframes
from core.ocr import extract_table

load_dotenv()


def get_secret(name: str, default: str | None = None) -> str | None:
    """Lấy cấu hình: ưu tiên biến môi trường / .env, rồi tới Streamlit Secrets."""
    value = os.getenv(name)
    if value:
        return value
    try:
        return st.secrets[name]
    except Exception:  # noqa: BLE001
        return default


st.set_page_config(
    page_title="Scan2Excel — OCR bảng tiếng Việt",
    page_icon="📄",
    layout="wide",
)

st.title("📄 Scan2Excel")
st.caption("Chuyển ảnh scan bảng (tiếng Việt) thành file Excel — kèm lọc, sắp xếp, đếm.")

# ----- Sidebar: cấu hình -----
api_key = get_secret("GEMINI_API_KEY")
default_model = get_secret("GEMINI_MODEL", "gemini-2.5-flash")
model_options = ["gemini-2.5-flash", "gemini-2.5-pro"]
with st.sidebar:
    st.header("⚙️ Cấu hình")
    if not api_key:
        api_key = st.text_input(
            "Gemini API Key",
            type="password",
            help="Lấy miễn phí tại aistudio.google.com/app/apikey",
        )
    model = st.selectbox(
        "Model",
        model_options,
        index=model_options.index(default_model) if default_model in model_options else 0,
    )
    add_source = st.checkbox("Thêm cột 'Nguồn' (tên file ảnh)", value=False)

# ----- Upload -----
uploaded = st.file_uploader(
    "Tải lên ảnh scan (PNG/JPG, có thể chọn nhiều ảnh)",
    type=["png", "jpg", "jpeg", "webp"],
    accept_multiple_files=True,
)

if "df" not in st.session_state:
    st.session_state.df = None

if st.button("🚀 Trích xuất", type="primary", disabled=not uploaded):
    if not api_key:
        st.error("Vui lòng nhập Gemini API Key ở thanh bên trái.")
    else:
        dfs, sources = [], []
        progress = st.progress(0, text="Đang xử lý...")
        for i, file in enumerate(uploaded):
            try:
                df = extract_table(
                    file.getvalue(),
                    mime_type=file.type or "image/png",
                    api_key=api_key,
                    model=model,
                )
                dfs.append(df)
                sources.append(file.name)
            except Exception as e:  # noqa: BLE001
                st.error(f"Lỗi với ảnh '{file.name}': {e}")
            progress.progress((i + 1) / len(uploaded), text=f"Đã xử lý {i + 1}/{len(uploaded)}")
        progress.empty()
        if dfs:
            st.session_state.df = merge_dataframes(
                dfs, add_source=add_source, sources=sources
            )
            st.success(
                f"Hoàn tất! Tổng {len(st.session_state.df)} hàng từ {len(dfs)} ảnh."
            )

# ----- Kết quả + xử lý -----
df = st.session_state.df
if df is not None and not df.empty:
    st.subheader("Kết quả")
    tab1, tab2 = st.tabs(["📋 Dữ liệu · Lọc · Sắp xếp", "🔢 Đếm occurrence"])

    with tab1:
        c1, c2 = st.columns(2)
        with c1:
            kw = st.text_input("🔍 Lọc theo keyword")
            kw_col = st.selectbox("Lọc trong cột", ["(Tất cả cột)"] + list(df.columns))
        with c2:
            sort_col = st.selectbox("Sắp xếp theo cột", ["(Không)"] + list(df.columns))
            ascending = (
                st.radio("Thứ tự", ["Tăng dần", "Giảm dần"], horizontal=True)
                == "Tăng dần"
            )

        view = df.copy()
        view = processing.filter_by_keyword(
            view, kw, None if kw_col == "(Tất cả cột)" else kw_col
        )
        if sort_col != "(Không)":
            view = processing.sort_by_column(view, sort_col, ascending)

        st.caption(f"Hiển thị {len(view)} / {len(df)} hàng")
        st.dataframe(view, use_container_width=True)

        st.download_button(
            "⬇️ Tải Excel (kết quả đang xem)",
            data=dataframe_to_excel_bytes(view),
            file_name="ket_qua.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    with tab2:
        cc1, cc2 = st.columns(2)
        with cc1:
            st.markdown("**Đếm số hàng chứa keyword**")
            ckw = st.text_input("Keyword cần đếm")
            ccol = st.selectbox(
                "Trong cột", ["(Tất cả cột)"] + list(df.columns), key="count_col"
            )
            if ckw:
                st.metric(
                    "Số hàng khớp",
                    processing.count_occurrence(
                        df, ckw, None if ccol == "(Tất cả cột)" else ccol
                    ),
                )
        with cc2:
            st.markdown("**Tần suất giá trị theo cột**")
            vcol = st.selectbox("Chọn cột", list(df.columns), key="vc_col")
            if vcol:
                counts = (
                    processing.value_counts(df, vcol)
                    .rename_axis(vcol)
                    .reset_index(name="Số lần")
                )
                st.dataframe(counts, use_container_width=True)
