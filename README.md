# ✈️ MyTravelHelper — Trợ lý Du lịch AI & Thanh toán Trực tuyến VNPAY Sandbox

**MyTravelHelper** là ứng dụng web trợ lý du lịch thông minh kết hợp giữa **phân tích ngôn ngữ tự nhiên đa ngôn ngữ (AI NLP)** bằng các mô hình mã nguồn mở Hugging Face chạy trên CPU và **phân hệ đặt tour – thanh toán trực tuyến thử nghiệm** tích hợp **FastAPI**, **Firebase Authentication**, **Cloud Firestore** và cổng **VNPAY Sandbox**.

---

## 📌 Mục lục

- [Tính năng nổi bật](#-tính-năng-nổi-bật)
- [Kiến trúc tổng thể & Pipeline](#-kiến-trúc-tổng-thể--pipeline)
- [Mô hình AI NLP sử dụng](#-mô-hình-ai-nlp-sử-dụng)
- [Hệ thống Backend & Thanh toán VNPAY](#-hệ-thống-backend--thanh-toán-vnpay)
- [Cấu trúc dự án](#-cấu-trúc-dự-án)
- [Hướng dẫn cài đặt & Cấu hình môi trường](#-hướng-dẫn-cài-đặt--cấu-hình-môi-trường)
- [Hướng dẫn chạy ứng dụng](#-hướng-dẫn-chạy-ứng-dụng)
- [Kiểm thử thanh toán VNPAY Sandbox](#-kiểm-thử-thanh-toán-vnpay-sandbox)
- [Tài liệu báo cáo](#-tài-liệu-báo-cáo)

---

## ✨ Tính năng nổi bật

### 1. Phân hệ AI NLP Đa ngôn ngữ (Tiếng Việt & Tiếng Anh)
- **📊 Phân tích Cảm xúc Đánh giá & Khía cạnh (ABSA):** Xác định sắc thái tổng quát (`tích cực`, `tiêu cực`, `trung tính`) và bóc tách 4 khía cạnh du lịch: **Giá cả**, **Dịch vụ**, **Phòng ốc**, **Ẩm thực**.
- **🧭 Phân loại Ý định & Trích xuất Thực thể (Intent & NER):** Nhận diện 4 nhóm ý định (`đặt tour du lịch`, `tìm và đặt khách sạn`, `hỏi thông tin địa điểm`, `khiếu nại dịch vụ`) và trích xuất thực thể `LOC`, `PER`, `ORG`, `DATE`.
- **🏷️ Nhận diện Đa chủ đề (Multi-label Topic Detection):** Phát hiện đồng thời 5 chủ đề du lịch (`multi_label=True`) với thanh trượt `threshold` (`0.3` – `0.9`).
- **🛡️ Bảo vệ hiệu năng CPU:** Giới hạn `MAX_CHARS = 1000` ký tự và lưu cache trọng số mô hình bằng `@st.cache_resource`.

### 2. Phân hệ Đặt Tour, Xác thực & Thanh toán VNPAY Sandbox
- **🔐 Xác thực người dùng (Authentication Guard):** Đăng ký / Đăng nhập Email & Password qua **Firebase Auth REST API**; khóa tab **Đặt Tour & Thanh toán** khi chưa đăng nhập và xác thực JWT `idToken` ở mọi API bảo vệ bằng `firebase-admin`.
- **💳 Khởi tạo đơn hàng & VNPAY Payment URL:** Lưu đơn hàng `pending` lên **Cloud Firestore** (`orders/{txn_ref}`), ký URL thanh toán VNPAY `v2.1.0` bằng thuật toán `HMAC-SHA512` ở tầng Backend (không lộ `VNP_HASH_SECRET` ra Frontend).
- **🔔 Tiếp nhận IPN Server-to-Server chuẩn VNPAY:** Thực hiện quy trình xác thực 5 bước bắt buộc (**Chữ ký `97` → Mã đơn `01` → Số tiền `04` → Idempotency `02` → Cập nhật Firestore `00`**) và chỉ xác nhận `paid` khi cả `vnp_ResponseCode == "00"` và `vnp_TransactionStatus == "00"`.
- **🔍 Đối soát chủ động (`QueryDR` API) & Lịch sử đơn hàng:** Cho phép người dùng xem lịch sử đơn hàng cá nhân từ Firestore kèm giải thích 12 mã phản hồi (`VNPAY_RESPONSE_MAP`) và đối soát trực tiếp các đơn `pending` qua `QueryDR` khi chạy cục bộ không mở tunnel IPN.

---

## 🏗️ Kiến trúc tổng thể & Pipeline

### Luồng Xử lý AI NLP (`app.py` + `nlp_engine.py`)

```text
Người dùng (Tab 1 / 2 / 3)
   │
   ▼  validate_input(text) [rỗng & <= 1000 ký tự]
Tầng Giao diện (app.py - Streamlit)
   │
   ▼  @st.cache_resource (CPU inference)
Tầng Xử lý NLP (nlp_engine.py)
   ├── mDeBERTa-v3-base-xnli-multilingual-nli-2mil7  ──▶ ABSA / Intent / Multi-label Topics
   └── Davlan/xlm-roberta-base-ner-hrl               ──▶ NER (LOC, PER, ORG, DATE)
```

### Luồng Thanh toán & Đối soát (`Streamlit` ↔ `FastAPI` ↔ `Firebase` ↔ `VNPAY`)

```text
  [1] Đăng ký / Đăng nhập (Email & Password)
  +----------------------+   POST accounts:signUp / signInWithPassword   +--------------------------+
  |  Streamlit Frontend  | --------------------------------------------> |  Firebase Auth REST API  |
  |  (app.py, :8501)     | <-------------------------------------------- |  (Web API Key)           |
  +----------------------+            Trả về JWT idToken & email         +--------------------------+
            |
            | [2] POST /api/payment/create (Authorization: Bearer <idToken>)
            v
  +----------------------+   (2a) verify_id_token(idToken)               +--------------------------+
  |   FastAPI Backend    | --------------------------------------------> |  Firebase Admin SDK      |
  |  (backend/main.py,   |                                               +--------------------------+
  |   cổng :8000)        |   (2b) Ghi orders/{txn_ref} (pending)         +--------------------------+
  |  - Giữ VNP_HASH_SECRET --------------------------------------------> |  Cloud Firestore         |
  |  - HMAC-SHA512 URL   |                                               +--------------------------+
  +----------------------+                                                           ^
            |                                                                        |
            | [3] Trả về {order_id, amount, status, payment_url}                     |
            v                                                                        |
  +----------------------+   [4] Người dùng thanh toán trên Payment URL              |
  |  Trình duyệt User    | ----------------------------------------------------+     |
  +----------------------+                                                     |     |
            ^                                                                  v     |
            | [6] Return URL (Browser Redirect)                      +--------------------------+
            |     GET http://localhost:8501/?vnp_TxnRef=...          |      VNPAY Sandbox       |
            +------------------------------------------------------- +--------------------------+
                                                                               |
                                  [5] IPN (Server-to-Server GET Request)       |
                                  https://<cloudflare-tunnel>/api/payment/ipn  |
                                                                               v
                                                                     +--------------------------+
                                                                     |     FastAPI Backend      |
                                                                     |  1. Verify Hash (97)     |
                                                                     |  2. Check Order (01)     |
                                                                     |  3. Check Amount (04)    |
                                                                     |  4. Check Pending (02)   |
                                                                     |  5. Update Firestore (00)|
                                                                     +--------------------------+
                                                                               |
                                  [7] Fallback: POST /api/payment/querydr/{txn_ref}
```

---

## 🧠 Mô hình AI NLP sử dụng

| Mô hình | Task | Vai trò | Dung lượng |
| :--- | :--- | :--- | :---: |
| `MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7` | `zero-shot-classification` | Cảm xúc tổng quát & 4 khía cạnh (ABSA), Phân loại ý định, Đa chủ đề | ~558 MB |
| `Davlan/xlm-roberta-base-ner-hrl` | `token-classification` | Trích xuất thực thể (`LOC`, `PER`, `ORG`, `DATE`) | ~1.11 GB |

---

## 🔌 Hệ thống Backend & Thanh toán VNPAY

| Endpoint | Phương thức | Xác thực | Chức năng |
| :--- | :---: | :---: | :--- |
| `/` | `GET` | Không | Kiểm tra trạng thái hoạt động của FastAPI Backend (`health_check`). |
| `/api/payment/create` | `POST` | `Bearer <idToken>` | Tạo đơn `pending` trên Firestore (`orders/{txn_ref}`) và sinh URL thanh toán VNPAY có chữ ký `HMAC-SHA512`. |
| `/api/payment/ipn` | `GET` | Chữ ký VNPAY | Callback Server-to-Server từ VNPAY; kiểm tra chữ ký (`97`), đơn (`01`), số tiền (`04`), idempotency (`02`), cập nhật Firestore (`00`). |
| `/api/payment/querydr/{txn_ref}` | `POST` | `Bearer <idToken>` | Truy vấn chủ động kết quả giao dịch qua VNPAY `QueryDR` API và cập nhật Firestore nếu đơn còn `pending`. |
| `/api/orders` | `GET` | `Bearer <idToken>` | Trả về danh sách đơn hàng của đúng người dùng từ Cloud Firestore, sắp xếp mới nhất lên đầu. |

---

## 📁 Cấu trúc dự án

```text
MyTravelHelper/
├── app.py                              # Giao diện Streamlit 4 tab + Sidebar Firebase Auth + Return URL + QueryDR
├── nlp_engine.py                       # Lõi xử lý AI NLP (ABSA, Intent/NER, Topic Detection)
├── backend/
│   ├── __init__.py                     # Package marker cho module backend
│   ├── main.py                         # Máy chủ FastAPI (Auth guard, Firestore, VNPAY Create/IPN/QueryDR)
│   └── vnpay_helper.py                 # Chuẩn hóa tiếng Việt, ký & xác minh HMAC-SHA512 VNPAY
├── requirements.txt                    # Thư viện Python cho cả phân hệ AI NLP và Payment Backend
├── .env.example                        # Mẫu biến môi trường (VNPAY Sandbox, Firebase, Backend URL)
├── MyTravelHelper_Report.ipynb         # Báo cáo phần lõi AI NLP & triển khai Streamlit Cloud
├── MyTravelHelper_Payment_Report.ipynb # Báo cáo tích hợp thanh toán VNPAY Sandbox & Firebase
├── .gitignore                          # Loại trừ .env, firebase-service-account.json, .venv, cache
└── README.md                           # Tài liệu dự án
```

---

## ⚙️ Hướng dẫn cài đặt & Cấu hình môi trường

### 1. Cài đặt thư viện (Python ≥ 3.11)

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Thiết lập Firebase & VNPAY Sandbox

1. **Firebase (Spark Plan miễn phí):**
   - Bật **Authentication → Sign-in method → Email/Password** và lấy **Web API Key**.
   - Tạo **Cloud Firestore** database (collection `orders`).
   - Vào **Project Settings → Service accounts → Generate new private key**, lưu tệp tải về tại thư mục gốc với tên `firebase-service-account.json`.
2. **VNPAY Sandbox:**
   - Đăng ký tài khoản Merchant Sandbox để nhận `VNP_TMN_CODE` và `VNP_HASH_SECRET`.
3. **Tạo tệp `.env` từ mẫu `.env.example`:**

```bash
cp .env.example .env
```

Điền đầy đủ thông tin vào `.env` (tuyệt đối không commit `.env` và `firebase-service-account.json` lên Git).

---

## 🚀 Hướng dẫn chạy ứng dụng

Mở các cửa sổ terminal đã kích hoạt `.venv`:

1. **Khởi chạy FastAPI Backend (cổng `8000`):**
   ```bash
   uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
   ```

2. **(Tùy chọn khi test IPN từ Internet vào localhost) Mở Cloudflare Quick Tunnel:**
   ```bash
   cloudflared tunnel --url http://localhost:8000
   ```
   Cập nhật URL `https://<random-subdomain>.trycloudflare.com/api/payment/ipn` vào mục **IPN URL** trên cổng quản trị VNPAY Merchant Sandbox. *(Nếu không bật tunnel, vẫn có thể đối soát bằng tính năng **QueryDR API** tích hợp sẵn trong Tab 4).*

3. **Khởi chạy Streamlit Frontend (cổng `8501`):**
   ```bash
   streamlit run app.py
   ```
   Truy cập ứng dụng tại `http://localhost:8501`.

---

## 🧪 Kiểm thử thanh toán VNPAY Sandbox

Khi chuyển hướng sang cổng thanh toán VNPAY Sandbox, chọn **Thẻ nội địa và tài khoản ngân hàng → NCB** và sử dụng bộ thẻ test chính thức của VNPAY:

| Kịch bản kiểm thử | Ngân hàng | Số thẻ | Chủ thẻ | Ngày phát hành | OTP | Trạng thái Firestore kỳ vọng |
| :--- | :---: | :--- | :--- | :---: | :---: | :--- |
| **Thanh toán thành công (`00`)** | NCB | `9704198526191432198` | `NGUYEN VAN A` | `07/15` | `123456` | `✅ paid` |
| **Không đủ số dư (`51`)** | NCB | `9704195798459170488` | `NGUYEN VAN A` | `07/15` | `123456` | `❌ failed` |
| **Khách hàng hủy giao dịch (`24`)** | NCB | *(Nhấn nút Hủy trên cổng VNPAY)* | — | — | — | `⚠️ canceled` |

---

## 📄 Tài liệu báo cáo

- **Báo cáo lõi AI NLP:** [MyTravelHelper_Report.ipynb](MyTravelHelper_Report.ipynb) (Demo Streamlit Cloud: https://mytravelapper-8vf3hyahek26rtw6uemmys.streamlit.app/)
- **Báo cáo tích hợp thanh toán VNPAY Sandbox:** [MyTravelHelper_Payment_Report.ipynb](MyTravelHelper_Payment_Report.ipynb)
