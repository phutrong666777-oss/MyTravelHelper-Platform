# ✈️ MyTravelHelper — Trợ lý Du lịch Thông minh với Hugging Face & Streamlit

**MyTravelHelper** là ứng dụng web trợ lý du lịch thông minh xây dựng trên nền tảng **Streamlit** kết hợp các mô hình xử lý ngôn ngữ tự nhiên (NLP) mã nguồn mở đa ngôn ngữ từ **Hugging Face (`transformers`)**, chạy hoàn toàn cục bộ trên **CPU** (không yêu cầu GPU hay API trả phí).

Ứng dụng được thiết kế để hỗ trợ cả khách du lịch và đơn vị vận hành lữ hành tự động phân tích văn bản phi cấu trúc theo thời gian thực với hỗ trợ song ngữ **Tiếng Việt & Tiếng Anh**.

---

## 📌 Mục lục

- [Tính năng cốt lõi](#-tính-năng-cốt-lõi)
- [Kiến trúc hệ thống & Pipeline](#-kiến-trúc-hệ-thống--pipeline)
- [Mô hình AI sử dụng](#-mô-hình-ai-sử-dụng)
- [Cấu trúc dự án](#-cấu-trúc-dự-án)
- [Hướng dẫn cài đặt & Chạy cục bộ](#-hướng-dẫn-cài-đặt--chạy-cục-bộ)
- [Kịch bản kiểm thử & Triển khai](#-kịch-bản-kiểm-thử--triển-khai)

---

## ✨ Tính năng cốt lõi

1. **📊 Phân tích Cảm xúc Đánh giá & Khía cạnh (Aspect-Based Sentiment Analysis — ABSA)**
   - Xác định sắc thái tổng quát của bài đánh giá (`tích cực`, `tiêu cực`, `trung tính`).
   - Bóc tách cảm xúc độc lập cho **4 khía cạnh du lịch trọng tâm**:
     - **Giá cả** (`giá rẻ hợp lý` / `giá đắt đỏ`)
     - **Dịch vụ** (`dịch vụ tốt nhiệt tình` / `dịch vụ tệ`)
     - **Phòng ốc** (`phòng sạch sẽ tiện nghi` / `phòng bẩn chật chội`)
     - **Ẩm thực** (`đồ ăn ngon` / `đồ ăn dở`)

2. **🧭 Phân loại Ý định & Trích xuất Thực thể (Intent Classification & NER)**
   - Phân loại ý định yêu cầu của du khách vào 4 nhóm nghiệp vụ: `đặt tour du lịch`, `tìm và đặt khách sạn`, `hỏi thông tin địa điểm`, `khiếu nại dịch vụ`.
   - Trích xuất thực thể đặt tên (Named Entity Recognition): Địa điểm (`LOC`), Tên người (`PER`), Tổ chức (`ORG`), Thời gian (`DATE`).

3. **🏷️ Nhận diện Đa chủ đề (Multi-label Topic Detection)**
   - Phát hiện đồng thời nhiều chủ đề trong một đánh giá (`multi_label=True`) gồm: `ẩm thực và ăn uống`, `phòng ở và lưu trú`, `phương tiện di chuyển`, `giá cả và chi phí`, `thái độ phục vụ`.
   - Hỗ trợ thanh trượt điều chỉnh ngưỡng độ tin cậy (`threshold`) linh hoạt từ `0.3` đến `0.9`.

4. **🛡️ Kiểm soát đầu vào & Tối ưu tài nguyên CPU**
   - Kiểm tra chuỗi rỗng và giới hạn độ dài văn bản đầu vào (`MAX_CHARS = 1000`) giúp đảm bảo hiệu năng ổn định trên CPU.
   - Sử dụng `@st.cache_resource` để chỉ nạp trọng số mô hình 1 lần vào RAM trong suốt vòng đời ứng dụng.

---

## 🏗️ Kiến trúc hệ thống & Pipeline

Dự án áp dụng kiến trúc **2 tầng tách biệt** giữa giao diện người dùng (`app.py`) và lõi suy luận AI (`nlp_engine.py`):

```text
+-------------------------------------------------------------------------+
|                       NGƯỜI DÙNG (Trình duyệt Web)                      |
+------------------------------------+------------------------------------+
                                     |
                                     v
+-------------------------------------------------------------------------+
|                    TẦNG GIAO DIỆN (app.py - Streamlit)                  |
|  [1] validate_input(text): Kiểm tra rỗng & giới hạn <= 1000 ký tự       |
|  [2] Điều hướng 3 Tab chức năng:                                        |
|      - Tab 1: Đánh giá & Khía cạnh                                      |
|      - Tab 2: Ý định & Thực thể                                         |
|      - Tab 3: Nhận diện Chủ đề (kèm slider threshold: 0.3 -> 0.9)       |
+----+-------------------------------+-------------------------------+----+
     |                               |                               |
     v                               v                               v
+-------------------------------------------------------------------------+
|                 TẦNG XỬ LÝ NLP (nlp_engine.py - CPU)                    |
|  (@st.cache_resource giữ mô hình trong RAM suốt vòng đời ứng dụng)      |
|                                                                         |
|  +----------------------------------+  +-----------------------------+  |
|  | load_zero_shot_model()           |  | load_ner_model()            |  |
|  | task: zero-shot-classification   |  | task: token-classification  |  |
|  | mDeBERTa-v3-base-xnli-...-2mil7  |  | xlm-roberta-base-ner-hrl    |  |
|  +----------------+-----------------+  +--------------+--------------+  |
|                   |                                   |                 |
|    +--------------+--------------+                    |                 |
|    |              |              |                    |                 |
|    v              v              v                    v                 |
|  [ABSA]      [Intent]      [Multi-label]            [NER]               |
|  Tổng quát   4 nhóm        Topics                   LOC/PER/ORG/DATE    |
|  + 4 khía    ý định        (score >=                aggregation_strategy|
|  cạnh                      threshold)               = "simple"          |
+----+-------------------------------+-------------------------------+----+
     |                               |                               |
     v                               v                               v
+-------------------------------------------------------------------------+
|                    HIỂN THỊ KẾT QUẢ TRÊN STREAMLIT                      |
|  Tab 1: st.success + st.metric  |  Tab 2: st.info + st.table            |
|  Tab 3: Danh sách chủ đề + st.progress                                  |
+-------------------------------------------------------------------------+
```

---

## 🧠 Mô hình AI sử dụng

| Thuộc tính | `MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7` | `Davlan/xlm-roberta-base-ner-hrl` |
| :--- | :--- | :--- |
| **Kiến trúc** | `DebertaV2ForSequenceClassification` | `XLMRobertaForTokenClassification` |
| **Task (`pipeline_tag`)** | `zero-shot-classification` (suy luận NLI) | `token-classification` (`aggregation_strategy="simple"`) |
| **Vai trò** | ABSA tổng quát & 4 khía cạnh, Phân loại ý định, Nhận diện đa chủ đề | Trích xuất thực thể đặt tên (`LOC`, `PER`, `ORG`, `DATE`) |
| **Ngôn ngữ** | Đa ngôn ngữ (26 ngôn ngữ, hỗ trợ tốt Tiếng Việt & Tiếng Anh) | Đa ngôn ngữ (nền tảng `xlm-roberta-base`, hỗ trợ tốt Tiếng Việt & Tiếng Anh) |
| **Dung lượng trọng số** | ~558 MB (`model.safetensors`) | ~1.11 GB (`model.safetensors`) |

> **Ghi chú:** Trọng số mô hình (~1.7 GB trong `~/.cache/huggingface/hub`) không được đưa lên Git; thư viện `transformers` sẽ tự động tải về ở lần khởi chạy đầu tiên.

---

## 📁 Cấu trúc dự án

```text
MyTravelHelper/
├── app.py                      # Giao diện Streamlit 3 tab & kiểm tra đầu vào
├── nlp_engine.py               # Lõi suy luận NLP (Zero-Shot & NER trên CPU)
├── requirements.txt            # Danh sách thư viện (PyTorch CPU build, transformers, streamlit...)
├── MyTravelHelper_Report.ipynb # Notebook báo cáo chi tiết thiết kế, lựa chọn mô hình & kiểm thử
├── .gitignore                  # Loại trừ .venv, __pycache__, cache mô hình
└── README.md                   # Tài liệu giới thiệu & hướng dẫn sử dụng
```

---

## ⚙️ Hướng dẫn cài đặt & Chạy cục bộ

### 1. Khởi tạo môi trường ảo & cài đặt thư viện

`requirements.txt` sử dụng PyTorch bản **CPU build** (`https://download.pytorch.org/whl/cpu`) giúp cài đặt nhẹ nhàng và tương thích tốt với máy cá nhân cũng như **Streamlit Community Cloud**.

```bash
python -m venv .venv
# Windows (PowerShell/CMD):
.venv\Scripts\activate
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Chạy ứng dụng Streamlit

```bash
streamlit run app.py
```

Truy cập giao diện web tại `http://localhost:8501`.

---

## 🧪 Kịch bản kiểm thử & Triển khai

| STT | Chức năng | Đầu vào mẫu | Kết quả kỳ vọng |
| :-: | :--- | :--- | :--- |
| 1 | **Tab 1 — ABSA** | *"Khách sạn ở Đà Nẵng phòng rất sạch sẽ và đồ ăn sáng ngon, nhân viên nhiệt tình nhưng giá hơi đắt."* | Cảm xúc tổng quát `TÍCH CỰC`; Phòng ốc, Dịch vụ, Ẩm thực tích cực; Giá cả `giá đắt đỏ`. |
| 2 | **Tab 2 — Intent & NER** | *"Tôi muốn đặt tour đi Hội An và Huế cho 2 người vào tuần tới."* | Ý định `Đặt tour du lịch`; Thực thể trích xuất gồm `Hội An (LOC)` và `Huế (LOC)`. |
| 3 | **Tab 3 — Topic Detection** | *"Hải sản ở đây rất tươi ngon, xe đưa đón đúng giờ nhưng phòng khách sạn hơi nhỏ."* | Nhận diện đa chủ đề và cập nhật động khi điều chỉnh thanh trượt `threshold` (`0.3` – `0.9`). |
| 4 | **Kiểm soát đầu vào** | Chuỗi rỗng hoặc dài `> 1000` ký tự | Hiển thị cảnh báo `st.warning` / `st.error` và không gọi mô hình. |

- **Báo cáo chi tiết:** Xem [MyTravelHelper_Report.ipynb](MyTravelHelper_Report.ipynb) để biết kết quả thực nghiệm song ngữ Việt/Anh và chi tiết triển khai.
- **Triển khai trực tuyến (Streamlit Community Cloud):** https://mytravelapper-8vf3hyahek26rtw6uemmys.streamlit.app/
