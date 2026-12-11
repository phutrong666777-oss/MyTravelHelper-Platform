
import os
import time
import uuid
from datetime import datetime, timezone
from typing import Optional

import firebase_admin
import requests
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from firebase_admin import auth, credentials, firestore
from pydantic import BaseModel, Field

from backend.vnpay_helper import (
    _hmac_sha512,
    build_vnpay_payment_url,
    verify_vnpay_signature,
)

# 1. Nạp biến môi trường từ file .env
load_dotenv(override=True)

VNP_TMN_CODE = os.getenv("VNP_TMN_CODE", "").strip()
VNP_HASH_SECRET = os.getenv("VNP_HASH_SECRET", "").strip()
VNP_URL = os.getenv("VNP_URL", "https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html").strip()
VNP_RETURN_URL = os.getenv("VNP_RETURN_URL", "http://localhost:8501").strip()
FIREBASE_CRED_PATH = os.getenv("FIREBASE_SERVICE_ACCOUNT_PATH", "firebase-service-account.json").strip()

# Bảng ánh xạ mã phản hồi VNPAY sang trạng thái đơn hàng & thông báo chi tiết
VNPAY_RESPONSE_MAP = {
    "00": ("paid", "Thanh toán thành công"),
    "24": ("canceled", "Khách hàng hủy giao dịch (Mã 24)"),
    "51": ("failed", "Tài khoản không đủ số dư để thực hiện giao dịch (Mã 51)"),
    "07": ("failed", "Trừ tiền thành công nhưng giao dịch bị nghi ngờ gian lận (Mã 07)"),
    "09": ("failed", "Thẻ/Tài khoản chưa đăng ký dịch vụ InternetBanking (Mã 09)"),
    "10": ("failed", "Xác thực thông tin thẻ/tài khoản không đúng quá 3 lần (Mã 10)"),
    "11": ("failed", "Đã hết hạn chờ thanh toán (Mã 11)"),
    "12": ("failed", "Thẻ/Tài khoản của khách hàng bị khóa (Mã 12)"),
    "13": ("failed", "Nhập sai mật khẩu xác thực giao dịch OTP (Mã 13)"),
    "65": ("failed", "Tài khoản đã vượt quá hạn mức giao dịch trong ngày (Mã 65)"),
    "75": ("failed", "Ngân hàng thanh toán đang bảo trì (Mã 75)"),
    "79": ("failed", "Nhập sai mật khẩu thanh toán quá số lần quy định (Mã 79)"),
}


def resolve_vnpay_outcome(response_code: str, transaction_status: str) -> tuple[str, str]:
    """Xác định trạng thái đơn hàng và mô tả lý do dựa trên mã phản hồi VNPAY."""
    if response_code == "00" and transaction_status == "00":
        return "paid", "Thanh toán thành công"
    if response_code in VNPAY_RESPONSE_MAP and response_code != "00":
        return VNPAY_RESPONSE_MAP[response_code]
    return "failed", f"Giao dịch thất bại (ResponseCode={response_code}, Status={transaction_status})"


# 2. Khởi tạo Firebase Admin SDK (chỉ khởi tạo 1 lần)
if not firebase_admin._apps:
    cred = credentials.Certificate(FIREBASE_CRED_PATH)
    firebase_admin.initialize_app(cred)

db = firestore.client()

# 3. Khởi tạo ứng dụng FastAPI
app = FastAPI(title="MyTravelHelper Payment API", version="1.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- SCHEMA DỮ LIỆU ĐẦU VÀO ---
class CreatePaymentRequest(BaseModel):
    tour_name: str = Field(..., min_length=1, max_length=200)
    amount: int = Field(..., gt=0, description="Số tiền thanh toán tính bằng VNĐ")
    return_url: Optional[str] = None


# --- DEPENDENCY XÁC THỰC FIREBASE ID TOKEN ---
def get_current_user(authorization: Optional[str] = Header(None)) -> dict:
    """Kiểm tra header Authorization: Bearer <idToken> gửi từ Streamlit."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Thiếu hoặc sai định dạng Bearer Token.")

    id_token = authorization.split("Bearer ", 1)[1].strip()
    try:
        decoded_token = auth.verify_id_token(id_token, clock_skew_seconds=10)
        return decoded_token
    except Exception as exc:
        raise HTTPException(status_code=401, detail=f"ID Token không hợp lệ hoặc đã hết hạn: {exc}")


# --- ENDPOINT 1: KIỂM TRA TRẠNG THÁI SERVER ---
@app.get("/")
def health_check():
    return {"status": "ok", "service": "MyTravelHelper FastAPI Backend"}


# --- ENDPOINT 2: TẠO ĐƠN HÀNG & VNPAY PAYMENT URL ---
@app.post("/api/payment/create")
def create_payment(
    payload: CreatePaymentRequest,
    request: Request,
    user: dict = Depends(get_current_user),
):
    if not VNP_TMN_CODE or not VNP_HASH_SECRET:
        raise HTTPException(status_code=500, detail="Chưa cấu hình VNP_TMN_CODE hoặc VNP_HASH_SECRET.")

    txn_ref = f"MTH{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}{uuid.uuid4().hex[:6].upper()}"
    user_id = user.get("uid")
    user_email = user.get("email", "")
    order_info = f"Thanh toan tour {payload.tour_name}"

    order_doc = {
        "order_id": txn_ref,
        "user_id": user_id,
        "user_email": user_email,
        "tour_name": payload.tour_name,
        "amount": payload.amount,
        "status": "pending",
        "status_message": "Đang chờ thanh toán",
        "vnp_TransactionNo": None,
        "vnp_ResponseCode": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    db.collection("orders").document(txn_ref).set(order_doc)

    forwarded_for = request.headers.get("x-forwarded-for")
    client_ip = (
        forwarded_for.split(",")[0].strip()
        if forwarded_for
        else (request.client.host if request.client else "127.0.0.1")
    )

    final_return_url = payload.return_url.strip() if payload.return_url else VNP_RETURN_URL

    payment_url = build_vnpay_payment_url(
        tmn_code=VNP_TMN_CODE,
        hash_secret=VNP_HASH_SECRET,
        vnp_url=VNP_URL,
        return_url=final_return_url,
        txn_ref=txn_ref,
        amount_vnd=payload.amount,
        order_info=order_info,
        ip_addr=client_ip,
    )

    return {
        "order_id": txn_ref,
        "amount": payload.amount,
        "status": "pending",
        "payment_url": payment_url,
    }


# --- ENDPOINT 3: NHẬN IPN TỪ VNPAY (SERVER-TO-SERVER) ---
@app.get("/api/payment/ipn")
def vnpay_ipn(request: Request):
    """
    Thứ tự kiểm tra bắt buộc:
    1. Chữ ký (97) -> 2. Mã đơn hàng (01) -> 3. Số tiền (04) -> 4. Trạng thái đơn (02) -> 5. Cập nhật DB (00)
    """
    params = dict(request.query_params)

    # 1. Kiểm tra chữ ký trước mọi thao tác khác
    if not verify_vnpay_signature(params, VNP_HASH_SECRET):
        return {"RspCode": "97", "Message": "Invalid Signature"}

    txn_ref = params.get("vnp_TxnRef", "")
    vnp_amount = int(params.get("vnp_Amount", 0)) // 100
    vnp_response_code = params.get("vnp_ResponseCode", "")
    vnp_transaction_status = params.get("vnp_TransactionStatus", "")
    vnp_transaction_no = params.get("vnp_TransactionNo", "")

    # 2. Kiểm tra đơn hàng có tồn tại trên Firestore không
    doc_ref = db.collection("orders").document(txn_ref)
    doc_snapshot = doc_ref.get()
    if not doc_snapshot.exists:
        return {"RspCode": "01", "Message": "Order not found"}

    order_data = doc_snapshot.to_dict()

    # 3. Kiểm tra đối chiếu số tiền
    if int(order_data.get("amount", 0)) != vnp_amount:
        return {"RspCode": "04", "Message": "Invalid amount"}

    # 4. Kiểm tra chống xử lý trùng lặp (Idempotency)
    if order_data.get("status") != "pending":
        return {"RspCode": "02", "Message": "Order already confirmed"}

    # 5. Phân loại kết quả theo mã phản hồi (00, 24, 51...) và cập nhật Firestore
    new_status, status_message = resolve_vnpay_outcome(vnp_response_code, vnp_transaction_status)

    doc_ref.update(
        {
            "status": new_status,
            "status_message": status_message,
            "vnp_TransactionNo": vnp_transaction_no,
            "vnp_ResponseCode": vnp_response_code,
            "vnp_TransactionStatus": vnp_transaction_status,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
    )

    return {"RspCode": "00", "Message": "Confirm Success"}


# --- ENDPOINT 4: ĐỐI SOÁT GIAO DỊCH QUA QUERYDR (KHI KHÔNG CÓ IPN CÔNG KHAI) ---
@app.post("/api/payment/querydr/{txn_ref}")
def query_vnpay_transaction(txn_ref: str, user: dict = Depends(get_current_user)):
    doc_ref = db.collection("orders").document(txn_ref)
    snap = doc_ref.get()
    if not snap.exists:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")

    order = snap.to_dict()
    if order.get("user_id") != user.get("uid"):
        raise HTTPException(status_code=403, detail="Bạn không có quyền truy vấn đơn hàng này.")

    trans_date = txn_ref[3:17] if len(txn_ref) >= 17 else datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    req_id = str(int(time.time() * 1000))
    create_date = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    ip_addr = "127.0.0.1"
    order_info = f"Kiem tra giao dich {txn_ref}"

    raw_hash = f"{req_id}|2.1.0|querydr|{VNP_TMN_CODE}|{txn_ref}|{trans_date}|{create_date}|{ip_addr}|{order_info}"
    secure_hash = _hmac_sha512(VNP_HASH_SECRET, raw_hash)

    payload = {
        "vnp_RequestId": req_id,
        "vnp_Version": "2.1.0",
        "vnp_Command": "querydr",
        "vnp_TmnCode": VNP_TMN_CODE,
        "vnp_TxnRef": txn_ref,
        "vnp_OrderInfo": order_info,
        "vnp_TransactionDate": trans_date,
        "vnp_CreateDate": create_date,
        "vnp_IpAddr": ip_addr,
        "vnp_SecureHash": secure_hash,
    }

    resp = requests.post("https://sandbox.vnpaytest.vn/merchant_webapi/api/transaction", json=payload, timeout=15)
    res_data = resp.json()

    if res_data.get("vnp_ResponseCode") == "00" and order.get("status") == "pending":
        tx_status = res_data.get("vnp_TransactionStatus", "")
        # QueryDR trả trạng thái giao dịch tại vnp_TransactionStatus ("00" thành công, "02" lỗi/hủy)
        mapped_code = "00" if tx_status == "00" else res_data.get("vnp_ResponseCode", tx_status)
        new_status, status_message = resolve_vnpay_outcome(mapped_code, tx_status)
        doc_ref.update(
            {
                "status": new_status,
                "status_message": status_message,
                "vnp_TransactionNo": res_data.get("vnp_TransactionNo", ""),
                "vnp_ResponseCode": mapped_code,
                "vnp_TransactionStatus": tx_status,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        )

    return res_data


# --- ENDPOINT 5: LẤY DANH SÁCH ĐƠN HÀNG CỦA USER ---
@app.get("/api/orders")
def list_user_orders(user: dict = Depends(get_current_user)):
    user_id = user.get("uid")
    docs = db.collection("orders").where("user_id", "==", user_id).stream()
    orders = [doc.to_dict() for doc in docs]
    orders.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return {"orders": orders}