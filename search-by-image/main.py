from blip_caption import BLIP2Captioner
from gemini_api import get_search_plan
from clip_model import CLIPPredictor
from preprocess import crop_main_object
from web_scrapers import search_shopee, search_tiki, search_fptshop, search_lazada
import os
from dotenv import load_dotenv

def main():
    load_dotenv()
    print("🚀 HỆ THỐNG TÌM KIẾM SẢN PHẨM BẰNG ẢNH (Gemini multimodal + CLIP)")
    print("=" * 60)
    image_path = input("📷 Nhập đường dẫn ảnh sản phẩm: ").strip()

    try:
        processed_image_path = crop_main_object(image_path)
    except Exception as e:
        print(f"⚠️ Lỗi khi xử lý ảnh: {e}")
        processed_image_path = image_path

    caption = ""
    if os.getenv("USE_BLIP", "0").lower() in ("1","true","yes"):
        captioner = BLIP2Captioner()
        caption = captioner.generate_caption(processed_image_path)
        print(f"📝 Caption BLIP1: {caption}")

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("⚠️ Chưa có GEMINI_API_KEY, dừng.")
        return

    try:
        plan = get_search_plan(caption, api_key, image_path=processed_image_path)
        queries = plan["queries"][:1] if plan["queries"] else ["sản phẩm"]
        print(f"🔍 Truy vấn dùng để tìm: {queries[0]}")
    except Exception as e:
        print(f"❌ Lỗi Gemini: {e}")
        queries = ["sản phẩm"]

    clip_predictor = CLIPPredictor()

    q = queries[0]
    print(f"\n🔎 Thực thi truy vấn: '{q}'")
    search_shopee(clip_predictor, processed_image_path, q)
    search_tiki(clip_predictor, processed_image_path, q)
    search_fptshop(clip_predictor, processed_image_path, q)
    try:
        search_lazada(clip_predictor, processed_image_path, q)
    except Exception as e:
        print(f"⚠️ Lỗi tìm kiếm Lazada: {e}")

    print("\n🎉 Hoàn thành tìm kiếm!")

if __name__ == "__main__":
    main()