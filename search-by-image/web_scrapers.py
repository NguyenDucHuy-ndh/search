import os, re, time, base64, requests
from io import BytesIO
from urllib.parse import quote
from PIL import Image
import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from dotenv import load_dotenv

load_dotenv()
MAX_ITEMS = int(os.getenv("MAX_ITEMS_PER_SITE", "15"))
SCROLL_ROUNDS_DEFAULT = int(os.getenv("SCROLL_ROUNDS", "1"))
HEADLESS = os.getenv("HEADLESS", "0").lower() in ("1","true","yes")

def build_uc_options():
    opt = uc.ChromeOptions()
    if HEADLESS:
        opt.add_argument("--headless=new")
        opt.add_argument("--window-size=1920,1080")
    else:
        opt.add_argument("--start-maximized")
    # (SỬA) Không chặn ảnh nữa để Lazada có src thật
    prefs = {
        "profile.default_content_setting_values.notifications": 2,
    }
    opt.add_experimental_option("prefs", prefs)
    opt.add_argument("--no-sandbox")
    opt.add_argument("--disable-dev-shm-usage")
    opt.add_argument("--disable-popup-blocking")
    opt.add_argument("--disable-blink-features=AutomationControlled")
    opt.add_argument("--disable-extensions")
    opt.add_argument("--disable-infobars")
    opt.add_argument("--lang=vi-VN")
    opt.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
    return opt

def download_image_from_url(url: str):
    try:
        if not url: return None
        if url.startswith("data:image"):
            header,b64data = url.split(",",1)
            if ";base64" in header:
                return Image.open(BytesIO(base64.b64decode(b64data))).convert("RGB")
            return None
        headers={"User-Agent":"Mozilla/5.0"}
        r=requests.get(url,headers=headers,timeout=12)
        r.raise_for_status()
        return Image.open(BytesIO(r.content)).convert("RGB")
    except Exception:
        return None

def _format_price_str(text: str) -> str:
    if not text: return "Liên hệ"
    if "₫" in text: return text.strip()
    digits = re.sub(r"[^\d]","", text)
    if digits:
        try: return f"{int(digits):,}₫"
        except: pass
    return text.strip() or "Liên hệ"

def _extract_shopee_rating(item):
    try:
        divs=item.find_elements(By.CSS_SELECTOR,"div.text-shopee-black87")
        for d in divs:
            t=(d.text or "").strip()
            if re.fullmatch(r"\d+(?:[.,]\d+)?", t):
                v=float(t.replace(",","."))
                if 0 < v <=5: return v
    except: pass
    try:
        labs=item.find_elements(By.XPATH,".//*[@aria-label]")
        for el in labs:
            aria=(el.get_attribute("aria-label") or "")
            m=re.search(r"(\d+(?:[.,]\d+)?)", aria)
            if m and ("out of 5" in aria or "trên 5" in aria):
                v=float(m.group(1).replace(",","."))
                if 0< v <=5: return v
    except: pass
    return None

def _extract_lazada_rating(item):
    try:
        labs=item.find_elements(By.XPATH,".//*[@aria-label]")
        for el in labs:
            aria=(el.get_attribute("aria-label") or "")
            if "out of 5" in aria or "trên 5" in aria:
                m=re.search(r"(\d+(?:[.,]\d+)?)", aria)
                if m:
                    v=float(m.group(1).replace(",","."))
                    if 0<v<=5: return v
    except: pass
    try:
        icons=item.find_elements(By.CSS_SELECTOR,"div.mdmmT._32vUv i, i")
        full=half=0
        for ic in icons:
            cls=ic.get_attribute("class") or ""
            if "Dy1nx" in cls: full+=1
            elif "JhD+v" in cls: half+=1
        if full or half:
            v=full+0.5*half
            if 0<v<=5: return v
    except: pass
    return None

# (THÊM) Lấy URL ảnh từ nhiều thuộc tính lazy-load
def _pick_img_src(img_el):
    attrs = [
        "src",
        "data-src",
        "data-ks-lazyload",
        "data-lazy",
        "data-original",
        "data-actualsrc",
    ]
    for a in attrs:
        val = img_el.get_attribute(a) or ""
        if not val: 
            continue
        if val.startswith("data:image") and len(val) < 500:
            continue   # bỏ placeholder tiny
        return val
    return ""

def _quick_scroll(driver, rounds):
    for _ in range(rounds):
        driver.execute_script("window.scrollBy(0,1400);")
        time.sleep(0.7)

# ---------------- Shopee ----------------
def search_shopee(clip_predictor, image_path, keyword, return_data=False, driver=None, scroll_rounds=None, max_items=None):
    max_items = max_items or MAX_ITEMS
    scroll_rounds = scroll_rounds if scroll_rounds is not None else SCROLL_ROUNDS_DEFAULT
    created_local = False
    info_list=[]; images=[]
    try:
        if driver is None:
            driver = uc.Chrome(options=build_uc_options())
            driver.execute_script("Object.defineProperty(navigator,'webdriver',{get:()=>undefined})")
            created_local = True
        driver.get(f"https://shopee.vn/search?keyword={quote(keyword)}")
        time.sleep(2.3)
        _quick_scroll(driver, scroll_rounds)
        items = driver.find_elements(By.CSS_SELECTOR,"li.shopee-search-item-result__item, li.shopee-search-item-result_item")
        for idx,it in enumerate(items[:max_items],1):
            try:
                link = it.find_element(By.TAG_NAME,"a").get_attribute("href")
                try: name = it.find_element(By.CSS_SELECTOR,"div.line-clamp-2").text.strip()
                except: name = f"Shopee {idx}"
                price=None
                for sp in it.find_elements(By.CSS_SELECTOR,"span"):
                    t=(sp.text or "").strip()
                    if "₫" in t: price=t; break
                price=_format_price_str(price or "")
                rating=_extract_shopee_rating(it)
                img_url=""
                try:
                    img_el=it.find_element(By.CSS_SELECTOR,"img")
                    img_url=_pick_img_src(img_el)
                except: pass
                if not img_url: continue
                if img_url.startswith("//"): img_url="https:"+img_url
                img=download_image_from_url(img_url)
                if img:
                    images.append(img)
                    info_list.append((name,price,link,img_url,rating))
            except: continue
    finally:
        if created_local:
            try: driver.quit()
            except: pass
    if return_data: return info_list, images

# ---------------- Tiki (API) ----------------
def search_tiki(clip_predictor, image_path, keyword, return_data=False, max_items=None):
    max_items = max_items or MAX_ITEMS
    info_list=[]; images=[]
    try:
        r=requests.get("https://tiki.vn/api/v2/products",
                       params={"q":keyword,"limit":max_items,"page":1},
                       headers={"User-Agent":"Mozilla/5.0"}, timeout=15)
        r.raise_for_status()
        products=(r.json().get("data") or [])[:max_items]
        for i,p in enumerate(products,1):
            name=p.get("name") or f"Tiki {i}"
            link="https://tiki.vn/"+(p.get("url_path") or p.get("url_key") or "")
            img_url=p.get("thumbnail_url") or ""
            price_val=p.get("price") or p.get("final_price") or p.get("price_min") or 0
            price=_format_price_str(str(price_val))
            rating=p.get("rating_average")
            img=download_image_from_url(img_url)
            if img:
                images.append(img)
                info_list.append((name,price,link,img_url,rating))
    except Exception as e:
        print("❌ Tiki lỗi:", e)
    if return_data: return info_list, images

# ---------------- FPTShop ----------------
def search_fptshop(clip_predictor, image_path, keyword, return_data=False, driver=None, scroll_rounds=None, max_items=None):
    max_items = max_items or MAX_ITEMS
    scroll_rounds = scroll_rounds if scroll_rounds is not None else SCROLL_ROUNDS_DEFAULT
    created_local=False
    info_list=[]; images=[]; seen=set()
    try:
        if driver is None:
            driver = uc.Chrome(options=build_uc_options())
            driver.execute_script("Object.defineProperty(navigator,'webdriver',{get:()=>undefined})")
            created_local=True
        driver.get(f"https://fptshop.com.vn/tim-kiem?s={quote(keyword)}")
        time.sleep(2.8)
        _quick_scroll(driver, scroll_rounds)
        items=driver.find_elements(By.CSS_SELECTOR,"div.fs-ic-product")
        for idx,it in enumerate(items[:max_items],1):
            try:
                link=it.find_element(By.CSS_SELECTOR,"a").get_attribute("href")
                if not link or link in seen: continue
                seen.add(link)
                try: name=it.find_element(By.CSS_SELECTOR,"h3.fs-ic-name").text.strip()
                except: name=f"FPTShop {idx}"
                try: raw=it.find_element(By.CSS_SELECTOR,"span.price").text.strip()
                except: raw=""
                price=_format_price_str(raw)
                rating=None
                img_url=""
                try:
                    img_el=it.find_element(By.CSS_SELECTOR,"img")
                    img_url=_pick_img_src(img_el)
                except: pass
                if not img_url: continue
                if img_url.startswith("//"): img_url="https:"+img_url
                img=download_image_from_url(img_url)
                if img:
                    images.append(img)
                    info_list.append((name,price,link,img_url,rating))
            except: continue
    finally:
        if created_local:
            try: driver.quit()
            except: pass
    if return_data: return info_list, images

# ---------------- Lazada ----------------
def search_lazada(clip_predictor, image_path, keyword, return_data=False, driver=None, scroll_rounds=None, max_items=None):
    max_items = max_items or MAX_ITEMS
    scroll_rounds = scroll_rounds if scroll_rounds is not None else SCROLL_ROUNDS_DEFAULT
    created_local=False
    info_list=[]; images=[]; seen=set()
    try:
        if driver is None:
            driver=uc.Chrome(options=build_uc_options())
            driver.execute_script("Object.defineProperty(navigator,'webdriver',{get:()=>undefined})")
            created_local=True
        driver.get(f"https://www.lazada.vn/catalog/?q={quote(keyword)}")
        time.sleep(3)
        _quick_scroll(driver, scroll_rounds+1)  # thêm 1 vòng cho lazy load
        items=driver.find_elements(By.CSS_SELECTOR,"div.Bm3ON[data-qa-locator='product-item']")
        for idx,it in enumerate(items[:max_items],1):
            try:
                # scroll vào giữa viewport để ép load ảnh
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", it)
                time.sleep(0.05)
                a=it.find_element(By.CSS_SELECTOR,"a")
                link=a.get_attribute("href") or ""
                if link.startswith("//"): link="https:"+link
                if not link or link in seen: continue
                seen.add(link)
                try:
                    name_el=it.find_element(By.CSS_SELECTOR,"div.RfADt a")
                    name=(name_el.get_attribute("title") or name_el.text or "").strip()
                except: name=f"Lazada {idx}"
                price_raw=""
                try:
                    price_raw=it.find_element(By.CSS_SELECTOR,"span.ooOxS").text.strip()
                except:
                    for sp in it.find_elements(By.CSS_SELECTOR,"span"):
                        t=(sp.text or "").strip()
                        if "₫" in t: price_raw=t; break
                price=_format_price_str(price_raw)
                rating=_extract_lazada_rating(it)
                img_url=""
                try:
                    img_el=it.find_element(By.CSS_SELECTOR,"img")
                    img_url=_pick_img_src(img_el)
                except: pass
                if not img_url: 
                    continue
                if img_url.startswith("//"): img_url="https:"+img_url
                img=download_image_from_url(img_url)
                if img:
                    images.append(img)
                    info_list.append((name,price,link,img_url,rating))
            except: continue
    finally:
        if created_local:
            try: driver.quit()
            except: pass
    if return_data: return info_list, images
