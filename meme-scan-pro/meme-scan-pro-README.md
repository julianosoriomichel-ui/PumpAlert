# Meme Scan — Free MVP (No paid APIs)

**What you get (free):**
- Reddit mentions + sentiment (optional: supply free Reddit creds)
- Live token prices via Dexscreener public API (no key)
- Paper trading ledger (no real money)
- (Optional) Whale wallet watcher using a free WebSocket RPC URL

> This is for learning. Not financial advice. If you're under 18, involve a parent/guardian for any real-money steps.

## Run locally
```bash
cd meme-scan-free
python -m venv .venv && source .venv/bin/activate
pip install -r meme-scan-pro-meme-scan-pro-requirements.txt
python -c "import nltk; nltk.download('vader_lexicon')"
cp meme-scan-promeme-scan-pro.env.example .env  # then edit .env to add Reddit creds (optional)
streamlit run meme-scan-pro-app.py
```

## Deploy free on Streamlit Community Cloud
1) Push this folder to a **public GitHub repo**.
2) Go to https://share.streamlit.io/ and add the repo.
3) Set the following environment variables in the Streamlit app settings (Secrets):
   - `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`, `REDDIT_USER_AGENT` (optional)
   - You can leave them blank to run without Reddit scanning.

## Files
- `meme-scan-pro-app.py` — Streamlit dashboard (Reddit scan + sentiment + Dexscreener price + paper trading)
- `meme-scan-pro-wallet-watch.py` — optional script to watch specific whale wallets (prints txs)
- `meme-scan-pro-meme-scan-pro-requirements.txt`, `meme-scan-promeme-scan-pro.env.example`, `meme-scan-pro-README.md`


## Daily Report (image + caption)
Generate a ready-to-post graphic + caption for social:
```bash
# from project root
source .venv/bin/activate          # if not already active
python scripts/meme-scan-pro-daily_report.py --keywords "pepe,doge,wif,bonk,shib" \  --subreddits "CryptoCurrency,CryptoMoonShots,memecoins,CryptoMarkets" \  --minutes 1440 --trades paper_trades.csv

# Outputs:
#  - daily_top3.png
#  - caption.txt
```
Upload `daily_top3.png` with the text from `caption.txt` to Instagram/Twitter/Threads.



## Quick Start (Pro build)
```bash
cd meme-scan-pro
python -m venv .venv && source .venv/bin/activate
pip install -r meme-scan-pro-requirements.txt
python -c "import nltk; nltk.download('vader_lexicon')"
cp meme-scan-pro.env.example .env
streamlit run meme-scan-pro-app.py
```
