# 📄 Scan2Excel

Chuyển ảnh scan các bảng (sheet Excel đã in) sang file Excel `.xlsx`, độ chính xác cao với **tiếng Việt** nhờ Gemini Vision. Kèm tính năng **lọc theo keyword, sắp xếp, đếm occurrence** ngay trong app.

## Kiến trúc

```
scan2excel/
├── core/                  # Lõi Python thuần (KHÔNG dính UI) — tái dùng được sau này
│   ├── ocr.py             # Gemini Vision: ảnh -> bảng (DataFrame)
│   ├── excel.py           # gộp bảng + xuất .xlsx
│   └── processing.py      # lọc / sắp xếp / đếm (pandas)
├── app.py                 # Giao diện Streamlit (lớp vỏ mỏng, chỉ gọi core/)
├── requirements.txt
├── .env                   # GEMINI_API_KEY (tự tạo từ .env.example)
└── README.md
```

> Khi cần lên sản phẩm thật: chỉ cần viết `api.py` (FastAPI) import nguyên `core/`, rồi gắn React/Next — **không phải viết lại logic**.

## Cài đặt & chạy

### 1. Lấy Gemini API key (miễn phí)
- Vào https://aistudio.google.com/app/apikey → **Create API key** → copy key dạng `AIza...`

### 2. Tạo môi trường ảo & cài thư viện

**Windows (PowerShell):**
```powershell
cd $HOME\Projects\scan2excel
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**macOS/Linux:**
```bash
cd ~/Projects/scan2excel
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Cấu hình API key
Tạo file `.env` (copy từ `.env.example`) và dán key của bạn vào:
```
GEMINI_API_KEY=AIza...
GEMINI_MODEL=gemini-2.5-flash
```
> Nếu không tạo `.env`, bạn vẫn có thể nhập key trực tiếp trong giao diện app.

### 4. Chạy app
```bash
streamlit run app.py
```
Mở trình duyệt tại địa chỉ Streamlit hiển thị (mặc định http://localhost:8501).

## Deploy miễn phí (Streamlit Community Cloud)
1. Đẩy code lên GitHub (đừng commit file `.env`).
2. Vào https://share.streamlit.io → New app → chọn repo → file chính `app.py`.
3. Trong **Settings → Secrets**, thêm:
   ```
   GEMINI_API_KEY = "AIza..."
   ```
4. Deploy. App sẽ có link public để gửi cho người dùng.

## Chi phí
- **API Gemini 2.5 Flash**: ~$0.001/ảnh (pay-as-you-go). Rất rẻ: 1.000 ảnh ≈ vài chục nghìn đồng.
- **Hosting**: Streamlit Community Cloud miễn phí.
