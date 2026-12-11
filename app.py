import streamlit as st
from nlp_engine import (
    analyze_review_and_aspects,
    analyze_intent_and_entities,
    detect_topics
)

# Cấu hình trang web
st.set_page_config(
    page_title="MyTravelHelper - Trợ lý Du lịch AI",
    page_icon="✈️",
    layout="centered"
)

st.title("✈️ MyTravelHelper")
st.markdown("Ứng dụng phân tích đánh giá và hỗ trợ yêu cầu du lịch đa ngôn ngữ (Anh / Việt).")

# Hàm kiểm tra tính hợp lệ của văn bản nhập vào
MAX_CHARS = 1000
def validate_input(text: str) -> bool:
    if not text or not text.strip():
        st.warning("⚠️ Vui lòng nhập nội dung văn bản trước khi phân tích.")
        return False
    if len(text) > MAX_CHARS:
        st.error(f"⚠️ Văn bản quá dài ({len(text)} ký tự). Vui lòng giới hạn dưới {MAX_CHARS} ký tự để đảm bảo tốc độ xử lý trên CPU.")
        return False
    return True

# Chia giao diện thành 3 Tab chức năng
tab1, tab2, tab3 = st.tabs([
    "📊 Đánh giá & Khía cạnh", 
    "🧭 Ý định & Thực thể", 
    "🏷️ Nhận diện Chủ đề"
])

# --- TAB 1: PHÂN TÍCH CẢM XÚC & KHÍA CẠNH ---
with tab1:
    st.subheader("Phân tích cảm xúc đánh giá chuyến đi")
    review_input = st.text_area(
        "Nhập đánh giá về khách sạn, tour hoặc nhà hàng:",
        value="Khách sạn ở Đà Nẵng phòng rất sạch sẽ và đồ ăn sáng ngon, nhân viên nhiệt tình nhưng giá hơi đắt.",
        height=120,
        key="input_tab1"
    )
    
    if st.button("Phân tích cảm xúc", type="primary", key="btn_tab1"):
        if validate_input(review_input):
            with st.spinner("Mô hình đang phân tích cảm xúc tổng quát và từng khía cạnh..."):
                result = analyze_review_and_aspects(review_input)
            
            st.success(f"**Cảm xúc tổng quát:** {result['overall_label'].upper()} (Độ tin cậy: {result['overall_score']}%)")
            
            st.markdown("#### Chi tiết theo từng khía cạnh:")
            cols = st.columns(2)
            for idx, (aspect, info) in enumerate(result["aspects"].items()):
                with cols[idx % 2]:
                    st.metric(
                        label=aspect,
                        value=info["label"],
                        delta=f"{info['score']}% tin cậy",
                        delta_color="off"
                    )

# --- TAB 2: PHÂN LOẠI Ý ĐỊNH & TRÍCH XUẤT THỰC THỂ ---
with tab2:
    st.subheader("Phân tích yêu cầu của khách du lịch")
    request_input = st.text_area(
        "Nhập câu yêu cầu hoặc câu hỏi của bạn:",
        value="Tôi muốn đặt tour đi Hội An và Huế cho 2 người vào tuần tới.",
        height=100,
        key="input_tab2"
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
        key="input_tab3"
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
                    st.progress(int(item['score']))
            else:
                st.warning("Không có chủ đề nào vượt qua ngưỡng tin cậy đã chọn.")