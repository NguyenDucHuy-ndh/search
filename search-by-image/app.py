import os
import time
import inspect
from typing import List, Dict, Any
from dotenv import load_dotenv

from flask import (
    Flask, render_template, request,
    redirect, url_for, send_from_directory, jsonify
)
from werkzeug.utils import secure_filename

from clip_model import CLIPPredictor
from preprocess import crop_main_object
from web_scrapers import (
    search_shopee,
    search_tiki,
    search_fptshop,
    search_lazada,
    MAX_ITEMS as SCRAPER_MAX_ITEMS
)

# Thêm import Gemini / BLIP
from gemini_api import get_search_plan
try:
    from blip_caption import BLIP2Captioner
except Exception:
    BLIP2Captioner = None

# Shared driver (nếu có)
try:
    from web_scrapers import build_uc_options
    import undetected_chromedriver as uc
    HAVE_SHARED_DRIVER = True
except Exception:
    HAVE_SHARED_DRIVER = False

load_dotenv()

UPLOAD_FOLDER = os.path.join(os.getcwd(), "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

MAX_ITEMS_PER_SITE = int(os.getenv("MAX_ITEMS_PER_SITE", str(SCRAPER_MAX_ITEMS)))
HEADLESS = os.getenv("HEADLESS", "0").lower() in ("1", "true", "yes")
USE_BLIP = os.getenv("USE_BLIP", "0").lower() in ("1", "true", "yes")
# Cờ bật sinh từ khóa Gemini (mặc định dùng nếu có key)
USE_GEMINI = os.getenv("USE_GEMINI", "1").lower() in ("1", "true", "yes")

SORT_FIELDS = {"similarity", "price_asc", "price_desc", "rating_desc", "rating_asc"}

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

clip_predictor: CLIPPredictor | None = None

def _save_upload(f) -> str:
    fn = secure_filename(f.filename)
    path = os.path.join(UPLOAD_FOLDER, fn)
    f.save(path)
    return path

def _extract_price_value(price_str: str) -> int:
    digits = ''.join(ch for ch in (price_str or "") if ch.isdigit())
    return int(digits) if digits else -1

def build_results(info_list, images, query_image_path) -> List[Dict[str, Any]]:
    if not info_list or not images:
        return []
    sims = clip_predictor.compute_similarity(query_image_path, images)
    out = []
    for (info, score) in zip(info_list, sims):
        if len(info) >= 5:
            name, price_str, link, img_url, rating_val = info[:5]
        else:
            name, price_str, link, img_url = info[:4]
            rating_val = None
        try:
            rating_float = float(rating_val) if rating_val is not None else None
        except:
            rating_float = None
        out.append({
            "name": name,
            "price": price_str,
            "price_value": _extract_price_value(price_str),
            "rating": rating_float,
            "rating_value": rating_float if rating_float is not None else -1.0,
            "link": link,
            "img_url": img_url,
            "score": float(score)
        })
    return out

def sort_results(results: List[Dict[str, Any]], sort_by: str):
    if sort_by == 'price_asc':
        results.sort(key=lambda r: (r['price_value'] if r['price_value'] >= 0 else 10**12, -r['score']))
    elif sort_by == 'price_desc':
        results.sort(key=lambda r: (-(r['price_value']) if r['price_value'] >= 0 else -1, -r['score']))
    elif sort_by == 'rating_desc':
        results.sort(key=lambda r: (-(r['rating_value']) if r['rating_value'] >= 0 else -1, -r['score']))
    elif sort_by == 'rating_asc':
        results.sort(key=lambda r: ((r['rating_value']) if r['rating_value'] >= 0 else 10.0, -r['score']))
    else:
        results.sort(key=lambda r: r['score'], reverse=True)

def call_scraper(func, *base_args, driver=None, max_items=None):
    sig = inspect.signature(func)
    kwargs = {"return_data": True}
    if "driver" in sig.parameters and driver is not None:
        kwargs["driver"] = driver
    if "max_items" in sig.parameters and max_items is not None:
        kwargs["max_items"] = max_items
    return func(*base_args, **kwargs)

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)

@app.route('/search', methods=['POST'])
def search():
    global clip_predictor
    if clip_predictor is None:
        clip_predictor = CLIPPredictor()

    if 'image' not in request.files:
        return redirect(url_for('index'))
    file = request.files['image']
    if not file.filename:
        return redirect(url_for('index'))

    original_path = _save_upload(file)
    try:
        processed_path = crop_main_object(original_path) or original_path
    except Exception:
        processed_path = original_path

    # 1. Caption (tuỳ chọn)
    caption = ""
    if USE_BLIP and BLIP2Captioner is not None:
        try:
            captioner = BLIP2Captioner()
            caption = captioner.generate_caption(processed_path)
        except Exception as e:
            print("BLIP lỗi:", e)

    # 2. Sinh truy vấn bằng Gemini (nếu có key & bật)
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    generated_queries = []
    if USE_GEMINI and api_key:
        try:
            plan = get_search_plan(caption, api_key, image_path=processed_path)
            generated_queries = plan.get("queries") or []
        except Exception as e:
            print("Gemini lỗi:", e)

    # 3. Quyết định search_term:
    #    - Nếu form có input 'keyword' (không có trong index.html hiện tại) và user nhập thì ưu tiên
    #    - Nếu không: dùng query đầu Gemini, fallback caption, cuối cùng "sản phẩm"
    user_kw = request.form.get('keyword', '').strip()
    if user_kw:
        search_term = user_kw
    elif generated_queries:
        search_term = generated_queries[0]
    elif caption:
        search_term = caption.split(",")[0][:40]
    else:
        search_term = "sản phẩm"

    sort_by = request.form.get('sort_by', 'similarity')
    if sort_by not in SORT_FIELDS:
        sort_by = 'similarity'

    providers = []

    shared_driver = None
    if HAVE_SHARED_DRIVER:
        try:
            opts = build_uc_options()
            shared_driver = uc.Chrome(options=opts)
            try:
                shared_driver.execute_script("Object.defineProperty(navigator,'webdriver',{get:()=>undefined})")
            except:
                pass
        except Exception as e:
            print("⚠️ Không khởi tạo được shared driver:", e)
            shared_driver = None

    start_total = time.time()

    # Shopee
    t0 = time.time()
    try:
        sh_info, sh_imgs = call_scraper(
            search_shopee, clip_predictor, processed_path, search_term,
            driver=shared_driver, max_items=MAX_ITEMS_PER_SITE
        )
        sh_res = build_results(sh_info, sh_imgs, processed_path)
        sort_results(sh_res, sort_by)
        providers.append({"name": "Shopee", "results": sh_res})
    except Exception as e:
        print("Shopee error:", e)
        providers.append({"name": "Shopee", "results": []})
    print(f"⏱ Shopee: {time.time()-t0:.2f}s")

    # FPTShop
    t0 = time.time()
    try:
        fp_info, fp_imgs = call_scraper(
            search_fptshop, clip_predictor, processed_path, search_term,
            driver=shared_driver, max_items=MAX_ITEMS_PER_SITE
        )
        fp_res = build_results(fp_info, fp_imgs, processed_path)
        sort_results(fp_res, sort_by)
        providers.append({"name": "FPTShop", "results": fp_res})
    except Exception as e:
        print("FPTShop error:", e)
        providers.append({"name": "FPTShop", "results": []})
    print(f"⏱ FPTShop: {time.time()-t0:.2f}s")

    # Lazada
    t0 = time.time()
    try:
        lz_info, lz_imgs = call_scraper(
            search_lazada, clip_predictor, processed_path, search_term,
            driver=shared_driver, max_items=MAX_ITEMS_PER_SITE
        )
        lz_res = build_results(lz_info, lz_imgs, processed_path)
        sort_results(lz_res, sort_by)
        providers.append({"name": "Lazada", "results": lz_res})
    except Exception as e:
        print("Lazada error:", e)
        providers.append({"name": "Lazada", "results": []})
    print(f"⏱ Lazada: {time.time()-t0:.2f}s")

    # Tiki
    t0 = time.time()
    try:
        tk_info, tk_imgs = call_scraper(
            search_tiki, clip_predictor, processed_path, search_term,
            max_items=MAX_ITEMS_PER_SITE
        )
        tk_res = build_results(tk_info, tk_imgs, processed_path)
        sort_results(tk_res, sort_by)
        providers.append({"name": "Tiki", "results": tk_res})
    except Exception as e:
        print("Tiki error:", e)
        providers.append({"name": "Tiki", "results": []})
    print(f"⏱ Tiki: {time.time()-t0:.2f}s")

    total_time = time.time() - start_total
    print(f"=== Tổng thời gian: {total_time:.2f}s ===")

    if shared_driver:
        try: shared_driver.quit()
        except: pass

    return render_template(
        'results.html',
        processed_filename=os.path.basename(processed_path),
        search_term=search_term,
        sort_by=sort_by,
        providers=providers,
        initial_limit=MAX_ITEMS_PER_SITE,
        caption=caption or "",
        keywords=", ".join(generated_queries) if generated_queries else ""
    )

@app.route('/api/ping')
def api_ping():
    return jsonify({"status": "ok"})

if __name__ == '__main__':
    app.run(debug=True)
