import hashlib
import hmac
import re
import unicodedata
import urllib.parse
from datetime import datetime, timedelta, timezone


def remove_vietnamese_accents(text: str) -> str:
    """Chuyển chuỗi tiếng Việt có dấu thành không dấu để tránh lỗi encoding trên VNPAY."""
    text = text.replace("đ", "d").replace("Đ", "D")
    nfkd_form = unicodedata.normalize("NFKD", text)
    only_ascii = "".join([c for c in nfkd_form if not unicodedata.combining(c)])
    # Chỉ giữ lại chữ cái, số, khoảng trắng và dấu gạch ngang/gạch dưới
    return re.sub(r"[^a-zA-Z0-9\s\-_]", "", only_ascii).strip()


def _hmac_sha512(secret_key: str, data: str) -> str:
    """Tính chuỗi băm HMAC-SHA512 dạng hex viết thường."""
    return hmac.new(
        secret_key.encode("utf-8"),
        data.encode("utf-8"),
        hashlib.sha512
    ).hexdigest()


def build_vnpay_payment_url(
    tmn_code: str,
    hash_secret: str,
    vnp_url: str,
    return_url: str,
    txn_ref: str,
    amount_vnd: int,
    order_info: str,
    ip_addr: str = "127.0.0.1",
    order_type: str = "other",
    locale: str = "vn",
) -> str:
    """
    Khởi tạo URL thanh toán VNPAY Sandbox có đính kèm chữ ký vnp_SecureHash (HMAC-SHA512).
    """
    # VNPAY yêu cầu thời gian theo múi giờ Việt Nam (GMT+7), định dạng yyyyMMddHHmmss
    tz_vn = timezone(timedelta(hours=7))
    now_vn = datetime.now(tz_vn)
    create_date = now_vn.strftime("%Y%m%d%H%M%S")
    expire_date = (now_vn + timedelta(minutes=15)).strftime("%Y%m%d%H%M%S")

    clean_order_info = remove_vietnamese_accents(order_info) or f"Thanh toan don hang {txn_ref}"

    input_data = {
        "vnp_Version": "2.1.0",
        "vnp_Command": "pay",
        "vnp_TmnCode": tmn_code,
        "vnp_Amount": str(int(amount_vnd) * 100),  # VNPAY quy định nhân 100
        "vnp_CurrCode": "VND",
        "vnp_TxnRef": txn_ref,
        "vnp_OrderInfo": clean_order_info,
        "vnp_OrderType": order_type,
        "vnp_Locale": locale,
        "vnp_ReturnUrl": return_url,
        "vnp_IpAddr": ip_addr,
        "vnp_CreateDate": create_date,
        "vnp_ExpireDate": expire_date,
    }

    # 1. Sắp xếp tham số theo thứ tự alphabet của key
    sorted_items = sorted(input_data.items())

    # 2. Tạo chuỗi query đã URL-encode theo đúng chuẩn sample code của VNPAY
    query_parts = []
    for key, val in sorted_items:
        if val is not None and str(val) != "":
            encoded_key = urllib.parse.quote_plus(str(key))
            encoded_val = urllib.parse.quote_plus(str(val))
            query_parts.append(f"{encoded_key}={encoded_val}")

    hash_data = "&".join(query_parts)

    # 3. Ký chuỗi dữ liệu bằng HMAC-SHA512 với vnp_HashSecret
    secure_hash = _hmac_sha512(hash_secret, hash_data)

    return f"{vnp_url}?{hash_data}&vnp_SecureHash={secure_hash}"


def verify_vnpay_signature(query_params: dict, hash_secret: str) -> bool:
    """
    Xác minh chữ ký từ VNPAY (dùng cho cả Return URL và IPN).
    Trả về True nếu chữ ký hợp lệ, False nếu bị giả mạo hoặc sai lệch dữ liệu.
    """
    if not query_params:
        return False

    # Sao chép dict để không làm thay đổi dữ liệu gốc
    data = dict(query_params)
    received_hash = data.pop("vnp_SecureHash", None)
    data.pop("vnp_SecureHashType", None)  # Loại bỏ nếu có theo đúng tài liệu VNPAY

    if not received_hash:
        return False

    # Chỉ giữ lại các tham số bắt đầu bằng vnp_ và sắp xếp theo key
    vnp_items = sorted(
        (k, v) for k, v in data.items() if k.startswith("vnp_") and v is not None and str(v) != ""
    )

    hash_parts = []
    for key, val in vnp_items:
        encoded_key = urllib.parse.quote_plus(str(key))
        encoded_val = urllib.parse.quote_plus(str(val))
        hash_parts.append(f"{encoded_key}={encoded_val}")

    hash_data = "&".join(hash_parts)
    expected_hash = _hmac_sha512(hash_secret, hash_data)

    # So sánh an toàn chống timing attack
    return hmac.compare_digest(expected_hash.lower(), str(received_hash).lower())