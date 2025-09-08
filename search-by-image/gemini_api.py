import os
import google.generativeai as genai
import json, mimetypes, re
from typing import Optional, Dict, Any, List

# Cố định 1 truy vấn
NUM_QUERIES = 1

SYSTEM_PROMPT = (
    "Bạn là trợ lý tạo từ khóa tìm kiếm sản phẩm cho sàn TMĐT.\n"
    "- Nhìn ảnh (đính kèm) và mô tả phụ (caption có thể trống).\n"
    "- Suy luận loại sản phẩm, thương hiệu, model (nếu thấy), màu/chất liệu/đặc điểm.\n"
    "- Trả về JSON một dòng:\n"
    '{ "queries": ["q1"], "attributes": {"category":"", "brand":"", "model":"", "color":"", "material":"", "features":[""]} }\n'
    "- Tạo tối đa 1 query, mỗi query ~≤8 từ, tiếng Việt tự nhiên, đủ đặc trưng để tìm chính xác trên Shopee/Lazada."
)

def _parts(caption: str, image_path: Optional[str]):
    parts: List[Dict[str, Any]] = [{"text": f"{SYSTEM_PROMPT}\nMô tả phụ (caption): {caption}"}]
    if image_path:
        try:
            mime = mimetypes.guess_type(image_path)[0] or "image/jpeg"
            with open(image_path, "rb") as f:
                parts.append({"inline_data": {"mime_type": mime, "data": f.read()}})
        except Exception:
            pass
    return parts

def get_search_plan(caption: str, api_key: str, image_path: Optional[str] = None) -> Dict[str, Any]:
    genai.configure(api_key=api_key)
    parts = _parts(caption, image_path)
    last_err = None
    for name in ("gemini-2.0-flash", "gemini-1.5-pro", "gemini-pro"):
        try:
            model = genai.GenerativeModel(name)
            resp = model.generate_content(parts, request_options={"timeout": 60})
            text = (resp.text or "").strip()
            if text.startswith("```"):
                text = re.sub(r"^```(?:json|JSON)?\s*|\s*```$", "", text, flags=re.S)
            data = json.loads(text)
            queries = [q.strip() for q in (data.get("queries") or []) if isinstance(q, str) and q.strip()]
            attrs = data.get("attributes") or {}
            return {"queries": queries[:NUM_QUERIES], "attributes": attrs}
        except Exception as e:
            last_err = e
            continue
    raise Exception(f"Không thể lấy query từ Gemini: {last_err}")

# Tương thích cũ: trả ra 1 từ khóa
def get_keywords_from_gemini(caption: str, api_key: str, image_path: Optional[str] = None) -> str:
    try:
        plan = get_search_plan(caption, api_key, image_path=image_path)
        return plan["queries"][0] if plan["queries"] else caption
    except Exception:
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel("gemini-2.0-flash")
        resp = model.generate_content(f"Đây là mô tả sản phẩm: {caption}\nHãy trả 1 từ khóa ngắn gọn.")
        return (resp.text or caption).strip()

def extract_search_term_from_gemini_text(text: str, fallback: str) -> str:
    s = (text or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json|JSON)?\s*|\s*```$", "", s, flags=re.S)
    try:
        data = json.loads(s)
        if isinstance(data, dict):
            for k in ("search_query","keyword","query","term"):
                if data.get(k):
                    return str(data[k]).strip()[:100]
    except Exception:
        pass
    for line in s.splitlines():
        line = line.strip().lstrip("-•*").strip()
        if line:
            return line[:100]
    return fallback[:100]