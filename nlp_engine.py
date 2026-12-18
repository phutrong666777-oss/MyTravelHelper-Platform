import streamlit as st
from transformers import pipeline

# 1. Nạp mô hình Zero-Shot đa ngôn ngữ (chỉ nạp 1 lần vào RAM)
@st.cache_resource(show_spinner="Đang tải mô hình phân tích ngôn ngữ...")
def load_zero_shot_model():
    return pipeline(
        task="zero-shot-classification",
        model="MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7",
        device="cpu"
    )

# 2. Nạp mô hình NER đa ngôn ngữ (chỉ nạp 1 lần vào RAM)
@st.cache_resource(show_spinner="Đang tải mô hình nhận diện thực thể...")
def load_ner_model():
    return pipeline(
        task="token-classification",
        model="Davlan/xlm-roberta-base-ner-hrl",
        aggregation_strategy="simple",
        device="cpu"
    )

def analyze_review_and_aspects(text: str):
    """Phân tích cảm xúc tổng quát và cảm xúc theo 4 khía cạnh du lịch."""
    zs_clf = load_zero_shot_model()
    
    # Cảm xúc tổng quát
    overall = zs_clf(text, candidate_labels=["tích cực", "tiêu cực", "trung tính"])
    
    # Cảm xúc theo khía cạnh
    aspects = {
        "Giá cả": ["giá rẻ hợp lý", "giá đắt đỏ"],
        "Dịch vụ": ["dịch vụ tốt nhiệt tình", "dịch vụ tệ"],
        "Phòng ốc": ["phòng sạch sẽ tiện nghi", "phòng bẩn chật chội"],
        "Ẩm thực": ["đồ ăn ngon", "đồ ăn dở"]
    }
    
    aspect_results = {}
    for aspect_name, labels in aspects.items():
        res = zs_clf(text, candidate_labels=labels)
        aspect_results[aspect_name] = {
            "label": res["labels"][0],
            "score": round(res["scores"][0] * 100, 1)
        }
        
    return {
        "overall_label": overall["labels"][0],
        "overall_score": round(overall["scores"][0] * 100, 1),
        "aspects": aspect_results
    }

def analyze_intent_and_entities(text: str):
    """Phân loại ý định người dùng và trích xuất thực thể (địa điểm, tổ chức, tên...)."""
    zs_clf = load_zero_shot_model()
    ner_ext = load_ner_model()
    
    # Phân loại ý định
    intent_labels = [
        "đặt tour du lịch", 
        "tìm và đặt khách sạn", 
        "hỏi thông tin địa điểm", 
        "khiếu nại dịch vụ"
    ]
    intent_res = zs_clf(text, candidate_labels=intent_labels)
    
    # Trích xuất thực thể
    raw_entities = ner_ext(text)
    entities = [
        {
            "word": ent["word"],
            "type": ent["entity_group"],
            "score": round(ent["score"] * 100, 1)
        }
        for ent in raw_entities
    ]
    
    return {
        "intent": intent_res["labels"][0],
        "intent_score": round(intent_res["scores"][0] * 100, 1),
        "entities": entities
    }

def detect_topics(text: str, threshold: float = 0.5):
    """Nhận diện đa chủ đề được nhắc đến trong bài đánh giá."""
    zs_clf = load_zero_shot_model()
    topic_labels = [
        "ẩm thực và ăn uống", 
        "phòng ở và lưu trú", 
        "phương tiện di chuyển", 
        "giá cả và chi phí",
        "thái độ phục vụ"
    ]
    res = zs_clf(text, candidate_labels=topic_labels, multi_label=True)
    
    detected = []
    for label, score in zip(res["labels"], res["scores"]):
        if score >= threshold:
            detected.append({
                "topic": label,
                "score": round(score * 100, 1)
            })
    return detected