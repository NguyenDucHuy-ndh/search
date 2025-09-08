# Search by Image - Web UI

A minimal Flask web interface to run your existing pipeline (preprocess -> BLIP caption -> Gemini keywords -> CLIP similarity -> Shopee/Tiki/FPTShop/Lazada scrapers).

## Quick start (Windows cmd)

```cmd
:: Activate venv if not already
venv\Scripts\activate

:: Install deps
pip install -r requirements.txt

:: (Option A) Put your Gemini key in a .env file once
copy .env.example .env
:: then open .env and set GEMINI_API_KEY=your_key

:: (Option B) Or set it in the current terminal session only
set GEMINI_API_KEY=YOUR_KEY_HERE

:: Run the web app
python app.py
```

Open http://127.0.0.1:5000 and upload a product image.

Notes:

- The first run will download models (BLIP, CLIP) so it can take a while.
- Shopee/FPTShop/Lazada scrapers use undetected-chromedriver; make sure Chrome is installed.
- If scraping fails due to website changes, the UI still shows other providers.
- `.env` is supported via python-dotenv and is ignored by git (don’t commit secrets).
