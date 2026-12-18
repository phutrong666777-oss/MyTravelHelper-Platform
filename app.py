
import os
import requests
import streamlit as st
from dotenv import load_dotenv
from nlp_engine import (
    analyze_review_and_aspects,
    analyze_intent_and_entities,
    detect_topics,
)

# Nạp biến môi trường từ .env (ưu tiên ghi đè giá trị cũ nếu sửa file .env)
load_dotenv(override=True)


def get_config(key: str, default: str = "") -> str:
    val = os.getenv(key)
    if val:
        return val.strip()
    try:
        if key in st.secrets:
            return str(st.secrets[key]).strip()
    except Exception:
        pass
    return default


FIREBASE_WEB_API_KEY = get_config("FIREBASE_WEB_API_KEY")
BACKEND_URL = get_config("BACKEND_URL", "http://localhost:8000")
VNP_RETURN_URL = get_config("VNP_RETURN_URL", "http://localhost:8501")

# Cấu hình trang web
st.set_page_config(
    page_title="MyTravelHelper - Trợ lý Du lịch AI",
    page_icon="✈️",
    layout="centered",
)

# Khởi tạo trạng thái đăng nhập trong session_state
if "user_email" not in st.session_state:
    st.session_state["user_email"] = None
if "id_token" not in st.session_state:
    st.session_state["id_token"] = None


# --- HÀM GỌI FIREBASE AUTH REST API (KHÔNG DÙNG PYREBASE) ---
def firebase_auth_request(endpoint: str, email: str, password: str) -> dict:
    if not FIREBASE_WEB_API_KEY:
        raise ValueError("Chưa cấu hình FIREBASE_WEB_API_KEY.")
    url = f"https://identitytoolkit.googleapis.com/v1/accounts:{endpoint}?key={FIREBASE_WEB_API_KEY}"
    payload = {"email": email, "password": password, "returnSecureToken": True}
    resp = requests.post(url, json=payload, timeout=15)
    data = resp.json()
    if resp.status_code != 200:
        err_msg = data.get("error", {}).get("message", "Lỗi xác thực Firebase")
        raise ValueError(err_msg)
    return data


# --- HIỂN THỊ KẾT QUẢ KHI VNPAY REDIRECT VỀ RETURN URL ---
query_params = st.query_params
if "vnp_ResponseCode" in query_params:
    rsp_code = query_params.get("vnp_ResponseCode", "")
    txn_ref = query_params.get("vnp_TxnRef", "")
    amount_raw = query_params.get("vnp_Amount", "0")
    amount_vnd = int(amount_raw) // 100 if str(amount_raw).isdigit() else 0

    st.subheader("🧾 Kết quả giao dịch từ cổng thanh toán VNPAY")
    if rsp_code == "00":
        st.success(
            f"✅ Thanh toán thành công cho mã đơn **{txn_ref}** — Số tiền: **{amount_vnd:,} VNĐ**."
        )
    elif rsp_code == "24":
        st.warning(f"⚠️ Giao dịch cho đơn **{txn_ref}** đã bị hủy bởi người dùng (Mã lỗi: 24).")
    elif rsp_code == "51":
        st.error(f"❌ Thanh toán thất bại cho đơn **{txn_ref}**: Tài khoản không đủ số dư (Mã lỗi: 51).")
    else:
        st.error(f"❌ Giao dịch cho đơn **{txn_ref}** không thành công (Mã phản hồi VNPAY: {rsp_code}).")

    if st.button("Đóng thông báo kết quả"):
        st.query_params.clear()
        st.rerun()
    st.divider()


# --- SIDEBAR: ĐĂNG KÝ / ĐĂNG NHẬP FIREBASE ---
with st.sidebar:
    st.header("🔐 Tài khoản người dùng")
    if st.session_state["user_email"]:
        st.success(f"Đã đăng nhập:\n**{st.session_state['user_email']}**")
        if st.button("Đăng xuất", use_container_width=True):
            st.session_state["user_email"] = None
            st.session_state["id_token"] = None
            st.rerun()
    else:
        auth_mode = st.radio("Chọn thao tác:", ["Đăng nhập", "Đăng ký tài khoản"], horizontal=True)
        email_input = st.text_input("Email:", placeholder="example@gmail.com")
        pass_input = st.text_input("Mật khẩu (tối thiểu 6 ký tự):", type="password")

        if st.button(auth_mode, type="primary", use_container_width=True):
            if not email_input or not pass_input:
                st.warning("Vui lòng nhập đầy đủ Email và Mật khẩu.")
            else:
                try:
                    action = "signInWithPassword" if auth_mode == "Đăng nhập" else "signUp"
                    auth_data = firebase_auth_request(action, email_input.strip(), pass_input)
                    st.session_state["user_email"] = auth_data.get("email")
                    st.session_state["id_token"] = auth_data.get("idToken")
                    st.success(f"{auth_mode} thành công!")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Thất bại: {exc}")


# --- TIÊU ĐỀ CHÍNH ---
st.title("✈️ MyTravelHelper")
st.markdown("Ứng dụng phân tích đánh giá, hỗ trợ yêu cầu du lịch đa ngôn ngữ và đặt tour trực tuyến.")

MAX_CHARS = 1000


def validate_input(text: str) -> bool:
    if not text or not text.strip():
        st.warning("⚠️ Vui lòng nhập nội dung văn bản trước khi phân tích.")
        return False
    if len(text) > MAX_CHARS:
        st.error(
            f"⚠️ Văn bản quá dài ({len(text)} ký tự). Vui lòng giới hạn dưới {MAX_CHARS} ký tự để đảm bảo tốc độ xử lý trên CPU."
        )
        return False
    return True


# Chia giao diện thành 4 Tab chức năng
tab1, tab2, tab3, tab4 = st.tabs([
    "📊 Đánh giá & Khía cạnh",
    "🧭 Ý định & Thực thể",
    "🏷️ Nhận diện Chủ đề",
    "💳 Đặt Tour & Thanh toán",
])

# --- TAB 1: PHÂN TÍCH CẢM XÚC & KHÍA CẠNH ---
with tab1:
    st.subheader("Phân tích cảm xúc đánh giá chuyến đi")
    review_input = st.text_area(
        "Nhập đánh giá về khách sạn, tour hoặc nhà hàng:",
        value="Khách sạn ở Đà Nẵng phòng rất sạch sẽ và đồ ăn sáng ngon, nhân viên nhiệt tình nhưng giá hơi đắt.",
        height=120,
        key="input_tab1",
    )

    if st.button("Phân tích cảm xúc", type="primary", key="btn_tab1"):
        if validate_input(review_input):
            with st.spinner("Mô hình đang phân tích cảm xúc tổng quát và từng khía cạnh..."):
                result = analyze_review_and_aspects(review_input)

            st.success(
                f"**Cảm xúc tổng quát:** {result['overall_label'].upper()} (Độ tin cậy: {result['overall_score']}%)"
            )

            st.markdown("#### Chi tiết theo từng khía cạnh:")
            cols = st.columns(2)
            for idx, (aspect, info) in enumerate(result["aspects"].items()):
                with cols[idx % 2]:
                    st.metric(
                        label=aspect,
                        value=info["label"],
                        delta=f"{info['score']}% tin cậy",
                        delta_color="off",
                    )

# --- TAB 2: PHÂN LOẠI Ý ĐỊNH & TRÍCH XUẤT THỰC THỂ ---
with tab2:
    st.subheader("Phân tích yêu cầu của khách du lịch")
    request_input = st.text_area(
        "Nhập câu yêu cầu hoặc câu hỏi của bạn:",
        value="Tôi muốn đặt tour đi Hội An và Huế cho 2 người vào tuần tới.",
        height=100,
        key="input_tab2",
    )

    if st.button("Phân tích yêu cầu", type="primary", key="btn_tab2"):
        if validate_input(request_input):
            with st.spinner("Đang nhận diện ý định và trích xuất địa điểm/tổ chức..."):
                res = analyze_intent_and_entities(request_input)

            st.info(f"🎯 **Ý định chính:** {res['intent'].capitalize()} ({res['intent_score']}%)")

            st.markdown("#### Các thực thể trích xuất được:")
            if res["entities"]:
                st.table(res["entities"])
            else:
                st.write("Không tìm thấy thực thể nổi bật nào (Địa điểm, Tên riêng, Tổ chức) trong câu.")

# --- TAB 3: NHẬN DIỆN CHỦ ĐỀ ---
with tab3:
    st.subheader("Phát hiện các chủ đề được nhắc đến")
    topic_input = st.text_area(
        "Nhập đoạn đánh giá tổng hợp:",
        value="Hải sản ở đây rất tươi ngon, xe đưa đón đúng giờ nhưng phòng khách sạn hơi nhỏ.",
        height=120,
        key="input_tab3",
    )
    threshold = st.slider("Ngưỡng độ tin cậy tối thiểu:", min_value=0.3, max_value=0.9, value=0.5, step=0.05)

    if st.button("Phát hiện chủ đề", type="primary", key="btn_tab3"):
        if validate_input(topic_input):
            with st.spinner("Đang quét các chủ đề trong đoạn văn..."):
                topics = detect_topics(topic_input, threshold=threshold)

            if topics:
                st.markdown("#### Các chủ đề xuất hiện:")
                for item in topics:
                    st.write(f"- **{item['topic'].capitalize()}**: {item['score']}%")
                    st.progress(int(item["score"]))
            else:
                st.warning("Không có chủ đề nào vượt qua ngưỡng tin cậy đã chọn.")

# --- TAB 4: ĐẶT TOUR & THANH TOÁN VNPAY SANDBOX ---
with tab4:
    st.subheader("Đặt gói tour du lịch & Thanh toán trực tuyến")

    # Kiểm soát quyền truy cập: Bắt buộc đăng nhập mới được dùng trang thanh toán
    if not st.session_state["id_token"]:
        st.warning("🔒 Vui lòng **Đăng nhập** (hoặc Đăng ký) ở thanh menu bên trái để truy cập tính năng đặt tour và thanh toán.")
    else:
        tours = {
            "Tour Đà Nẵng - Hội An (3N2Đ)": 2500000,
            "Tour Cố đô Huế - Lăng Cô (2N1Đ)": 1700000,
            "Tour Phú Quốc Trọn Gói (4N3Đ)": 4200000,
            "Gói Trải Nghiệm Khám Phá Nhanh (Test 10.000đ)": 10000,
        }

        selected_tour = st.selectbox("Chọn gói dịch vụ du lịch:", list(tours.keys()))
        quantity = st.number_input("Số lượng hành khách:", min_value=1, max_value=10, value=1, step=1)
        total_amount = tours[selected_tour] * int(quantity)

        st.info(f"💰 **Tổng tiền thanh toán:** {total_amount:,} VNĐ")

        if st.button("Tạo đơn hàng & Lấy link thanh toán VNPAY", type="primary"):
            headers = {"Authorization": f"Bearer {st.session_state['id_token']}"}
            body = {
                "tour_name": f"{selected_tour} (x{quantity})",
                "amount": total_amount,
                "return_url": VNP_RETURN_URL,
            }
            try:
                with st.spinner("Đang khởi tạo đơn hàng trên Firestore và ký URL VNPAY..."):
                    resp = requests.post(
                        f"{BACKEND_URL}/api/payment/create",
                        json=body,
                        headers=headers,
                        timeout=15,
                    )
                if resp.status_code == 200:
                    data = resp.json()
                    st.success(f"Đã tạo đơn hàng **{data['order_id']}** (Trạng thái: `pending`).")
                    st.link_button(
                        "👉 Chuyển sang cổng thanh toán VNPAY Sandbox",
                        url=data["payment_url"],
                        type="primary",
                    )
                else:
                    st.error(f"Lỗi từ Backend ({resp.status_code}): {resp.text}")
            except Exception as exc:
                st.error(f"Không thể kết nối tới FastAPI Backend ({BACKEND_URL}): {exc}")

        st.divider()
        st.markdown("#### 📋 Lịch sử đơn hàng của bạn (Cloud Firestore)")

        # Nạp danh sách đơn hàng từ Backend
        headers = {"Authorization": f"Bearer {st.session_state['id_token']}"}
        orders = []
        try:
            resp = requests.get(f"{BACKEND_URL}/api/orders", headers=headers, timeout=15)
            if resp.status_code == 200:
                orders = resp.json().get("orders", [])
            else:
                st.error(f"Không tải được danh sách đơn hàng: {resp.text}")
        except Exception as exc:
            st.error(f"Lỗi kết nối Backend: {exc}")

        if st.button("🔄 Làm mới danh sách đơn hàng"):
            st.rerun()

        if orders:
            status_badges = {
                "paid": "✅ paid",
                "pending": "⏳ pending",
                "canceled": "⚠️ canceled",
                "failed": "❌ failed",
            }
            st.table([
                {
                    "Mã đơn (TxnRef)": o.get("order_id"),
                    "Dịch vụ": o.get("tour_name"),
                    "Số tiền (VNĐ)": f"{o.get('amount', 0):,}",
                    "Trạng thái": status_badges.get(o.get("status"), o.get("status")),
                    "Chi tiết": o.get("status_message") or "-",
                    "Mã GD VNPAY": o.get("vnp_TransactionNo") or "-",
                }
                for o in orders
            ])

            # Khu vực đối soát QueryDR cho các đơn đang ở trạng thái pending (khi không dùng IPN công khai)
            pending_orders = [o.get("order_id") for o in orders if o.get("status") == "pending"]
            if pending_orders:
                st.markdown("##### 🔍 Đối soát giao dịch chờ xử lý (QueryDR API)")
                selected_pending = st.selectbox(
                    "Chọn mã đơn đang pending để truy vấn kết quả thực tế từ VNPAY:",
                    pending_orders,
                )
                if st.button("Đối soát & Cập nhật trạng thái đơn này"):
                    try:
                        with st.spinner("Đang gửi yêu cầu QueryDR sang máy chủ VNPAY..."):
                            q_resp = requests.post(
                                f"{BACKEND_URL}/api/payment/querydr/{selected_pending}",
                                headers=headers,
                                timeout=15,
                            )
                        if q_resp.status_code == 200:
                            q_data = q_resp.json()
                            st.info(f"Phản hồi từ VNPAY QueryDR: `{q_data}`")
                            st.rerun()
                        else:
                            st.error(f"Lỗi đối soát ({q_resp.status_code}): {q_resp.text}")
                    except Exception as exc:
                        st.error(f"Lỗi kết nối QueryDR: {exc}")
        else:
            st.write("Bạn chưa có đơn hàng nào.")