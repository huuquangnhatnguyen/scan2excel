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

with st.expander("ℹ️ Hướng dẫn sử dụng & giới hạn (bấm để xem)", expanded=False):
    st.markdown(
        """
**App này dùng để làm gì?**
Biến ảnh chụp/scan các bảng (sheet Excel đã in) thành file Excel `.xlsx`, đọc tốt **tiếng Việt có dấu** nhờ AI của Google (Gemini). Sau khi trích xuất, bạn có thể **lọc theo từ khoá, sắp xếp, đếm số lần xuất hiện** ngay trên app.

**Cách dùng (4 bước):**
1. **Chọn ảnh** — tab *Tải ảnh có sẵn* để chọn ảnh từ máy/thư viện, hoặc tab *Chụp trực tiếp* để chụp ngay bằng camera.
2. Bấm **🚀 Trích xuất** và chờ AI đọc bảng (vài giây mỗi ảnh).
3. Xem kết quả ở phần *Kết quả*: dùng tab **Dữ liệu** để lọc/sắp xếp, tab **Đếm occurrence** để thống kê.
4. Bấm **⬇️ Tải Excel** để lưu file về máy.

> 📱 **Chụp từ bản giấy?** Hãy mở chính link app này **trên điện thoại** — bạn chụp hoặc chọn ảnh trực tiếp, không cần chuyển ảnh sang máy tính.

> Nhiều ảnh sẽ được **gộp chung vào một bảng**. Tích *"Thêm cột Nguồn"* ở thanh bên nếu muốn biết mỗi hàng đến từ ảnh nào.

**Giới hạn cần biết:**
- 🎯 **Độ chính xác phụ thuộc chất lượng ảnh.** Ảnh **rõ nét, thẳng, đủ sáng** cho kết quả tốt nhất. Ảnh mờ, nghiêng, bị loá hoặc chữ viết tay có thể bị đọc sai.
- ✅ **Luôn kiểm tra lại** số liệu quan trọng trước khi dùng — AI có thể nhầm, nhất là với chữ số, ô gộp, hoặc bảng phức tạp nhiều tầng tiêu đề.
- 📐 Bảng có **cấu trúc rõ ràng (hàng/cột)** sẽ chính xác hơn bảng bố cục lộn xộn.
- 🔒 **Quyền riêng tư:** app không lưu ảnh hay dữ liệu vào ổ đĩa; mọi thứ mất khi tải lại trang. Tuy nhiên ảnh có được **gửi tới máy chủ Gemini (Google)** để nhận dạng, nên đừng tải lên tài liệu tối mật.
- 🌐 Cần có **mạng internet** để hoạt động (vì gọi AI trên cloud).
        """
    )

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

    st.divider()
    if st.button("🗑️ Xóa dữ liệu khỏi phiên"):
        st.session_state.df = None
        st.session_state.captured = []
        st.rerun()
    st.caption(
        "🔒 Ảnh chỉ được xử lý trong bộ nhớ tạm và gửi tới Gemini để nhận dạng. "
        "App **không** lưu ảnh hay kết quả vào ổ đĩa — dữ liệu sẽ mất khi bạn tải lại trang "
        "hoặc bấm nút xóa ở trên."
    )

# ----- Khởi tạo state -----
if "df" not in st.session_state:
    st.session_state.df = None
if "captured" not in st.session_state:
    st.session_state.captured = []  # danh sách (tên, bytes) ảnh chụp trực tiếp

# ----- Nguồn ảnh: tải lên HOẶC chụp trực tiếp -----
st.markdown("#### 1. Chọn ảnh bảng cần đọc")
tab_upload, tab_camera = st.tabs(["📁 Tải ảnh có sẵn", "📷 Chụp trực tiếp"])

with tab_upload:
    uploaded = st.file_uploader(
        "Chọn một hoặc nhiều ảnh (PNG/JPG). Trên điện thoại có thể chọn từ thư viện ảnh.",
        type=["png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
    )

with tab_camera:
    st.info(
        "📱 **Mẹo:** mở chính link app này **trên điện thoại** để chụp thẳng bản giấy — "
        "không cần chuyển ảnh sang máy tính."
    )
    st.caption(
        "Để ảnh đẹp: đặt tờ giấy phẳng, đủ sáng, không bị bóng/loá, "
        "chụp thẳng góc (không nghiêng) và lấp đầy khung hình."
    )
    shot = st.camera_input("Chụp ảnh bảng")
    if shot is not None and st.button("➕ Thêm ảnh vừa chụp"):
        idx = len(st.session_state.captured) + 1
        st.session_state.captured.append((f"camera_{idx}.jpg", shot.getvalue()))
        st.success(f"Đã thêm. Tổng cộng {len(st.session_state.captured)} ảnh đã chụp.")
    if st.session_state.captured:
        st.write(f"📸 Đang có **{len(st.session_state.captured)}** ảnh chụp chờ xử lý.")
        if st.button("Xoá các ảnh đã chụp"):
            st.session_state.captured = []
            st.rerun()

# Gom tất cả ảnh từ 2 nguồn lại: list (tên, bytes, mime)
images: list[tuple[str, bytes, str]] = []
if uploaded:
    for f in uploaded:
        images.append((f.name, f.getvalue(), f.type or "image/png"))
for name, data in st.session_state.captured:
    images.append((name, data, "image/jpeg"))

# ----- Trích xuất -----
st.markdown("#### 2. Trích xuất sang Excel")
if images:
    st.caption(f"Sẵn sàng xử lý **{len(images)}** ảnh.")
if st.button("🚀 Trích xuất", type="primary", disabled=not images):
    if not api_key:
        st.error("Vui lòng nhập Gemini API Key ở thanh bên trái.")
    else:
        dfs, sources = [], []
        progress = st.progress(0, text="Đang xử lý...")
        for i, (name, data, mime) in enumerate(images):
            try:
                df = extract_table(
                    data, mime_type=mime, api_key=api_key, model=model
                )
                dfs.append(df)
                sources.append(name)
            except Exception as e:  # noqa: BLE001
                st.error(f"Lỗi với ảnh '{name}': {e}")
            progress.progress((i + 1) / len(images), text=f"Đã xử lý {i + 1}/{len(images)}")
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
if df is None:
    st.info("👆 Tải ảnh lên rồi bấm **Trích xuất** để bắt đầu. Xem mục *Hướng dẫn* phía trên nếu cần.")
elif not df.empty:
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
