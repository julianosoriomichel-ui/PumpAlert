import os, time, math, requests, pandas as pd, numpy as np, datetime as dt
import streamlit as st
from dotenv import load_dotenv
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

# Optional Reddit
try:
    import praw
    HAS_PRAW = True
except Exception:
    HAS_PRAW = False

load_dotenv()
st.set_page_config(page_title="Meme Scan (Free)", page_icon="🧪", layout="wide")
st.title("🧪 Meme Scan — Free MVP")

analyzer = SentimentIntensityAnalyzer()

# ---------- utils
def human_time(ts_utc):
    return dt.datetime.fromtimestamp(ts_utc, tz=dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

def get_price_usd(chain: str, token_address: str):
    if not chain or not token_address:
        return None, None
    url = f"https://api.dexscreener.com/latest/dex/tokens/{token_address}"
    try:
        r = requests.get(url, timeout=15)
        if r.status_code != 200:
            return None, None
        data = r.json()
        pairs = data.get("pairs") or []
        if not pairs:
            return None, None
        pairs = sorted(pairs, key=lambda p: float(p.get("volume", {}).get("h24", 0) or 0), reverse=True)
        top = pairs[0]
        price_usd = float(top.get("priceUsd")) if top.get("priceUsd") not in (None, "") else None
        dex = top.get("dexId")
        return price_usd, dex
    except Exception:
        return None, None

def get_reddit_client():
    cid = os.getenv("REDDIT_CLIENT_ID", "").strip()
    csec = os.getenv("REDDIT_CLIENT_SECRET", "").strip()
    ua = os.getenv("REDDIT_USER_AGENT", "").strip()
    if not (cid and csec and ua and HAS_PRAW):
        return None
    try:
        reddit = praw.Reddit(client_id=cid, client_secret=csec, user_agent=ua, check_for_async=False)
        return reddit
    except Exception:
        return None

def analyze_sentiment(text: str) -> float:
    try:
        return analyzer.polarity_scores(text).get("compound", 0.0)
    except Exception:
        return 0.0

def scan_reddit(reddit, subreddits, keywords, minutes=30, limit_per_sub=200):
    out = []
    if reddit is None:
        return out
    start_cut = time.time() - minutes * 60
    for sr in subreddits:
        try:
            for p in reddit.subreddit(sr).new(limit=limit_per_sub):
                if p.created_utc < start_cut:
                    continue
                text = f"{p.title}\n{p.selftext or ''}"
                tlow = text.lower()
                matched = False
                for k in keywords:
                    k = k.lower()
                    if (k in tlow) or (("$"+k) in tlow):
                        matched = True
                        break
                if not matched:
                    continue
                sent = analyze_sentiment(text)
                out.append({
                    "subreddit": sr,
                    "id": p.id,
                    "created_utc": p.created_utc,
                    "created": human_time(p.created_utc),
                    "author": str(getattr(p, "author", "")),
                    "title": p.title,
                    "score": int(getattr(p, "score", 0)),
                    "num_comments": int(getattr(p, "num_comments", 0)),
                    "url": p.url,
                    "sentiment": float(sent),
                })
        except Exception as e:
            st.info(f"Skipping r/{sr}: {e}")
    return out

def summarize_signals(rows, window_min):
    if not rows:
        return {"mentions":0, "unique_authors":0, "avg_sentiment":0.0, "weighted_sentiment":0.0, "velocity_per_min":0.0}
    df = pd.DataFrame(rows)
    n = len(df)
    uniq = df["author"].nunique()
    avg_sent = float(df["sentiment"].mean()) if n else 0.0
    w = float((df["sentiment"] * (1.0 + df["score"].clip(lower=0))).sum())
    wden = float((1.0 + df["score"].clip(lower=0)).sum())
    w_sent = w / wden if wden else 0.0
    vel = n / max(window_min, 1)
    return {"mentions":int(n), "unique_authors":int(uniq), "avg_sentiment":avg_sent, "weighted_sentiment":w_sent, "velocity_per_min":vel}

def default_keywords():
    return ["pepe","doge","wif","bonk"]

def default_subreddits():
    return ["CryptoCurrency","CryptoMoonShots","memecoins","CryptoMarkets"]

# ---------- sidebar
st.sidebar.header("Config")
st.sidebar.caption("Reddit keys are optional. App runs without them (price + paper trading only).")
chain = st.sidebar.text_input("Token chain", value=os.getenv("DEFAULT_CHAIN", "ethereum")).strip()
token_address = st.sidebar.text_input("Token contract address", value=os.getenv("DEFAULT_TOKEN_ADDRESS", "")).strip()

with st.sidebar.expander("Reddit API (optional)"):
    st.text_input("REDDIT_CLIENT_ID", value=os.getenv("REDDIT_CLIENT_ID",""), type="password")
    st.text_input("REDDIT_CLIENT_SECRET", value=os.getenv("REDDIT_CLIENT_SECRET",""), type="password")
    st.text_input("REDDIT_USER_AGENT", value=os.getenv("REDDIT_USER_AGENT",""))

kw = st.sidebar.text_input("Keywords (comma-separated)", value=", ".join(default_keywords()))
subs = st.sidebar.text_input("Subreddits (comma-separated)", value=", ".join(default_subreddits()))
minutes = st.sidebar.number_input("Lookback minutes", 5, 240, 30, step=5)

THRESH_VEL = st.sidebar.slider("Velocity threshold (posts/min)", 0.1, 5.0, 0.8, 0.1)
THRESH_SENT = st.sidebar.slider("Weighted sentiment threshold", -1.0, 1.0, 0.10, 0.05)

st.markdown("---")

# ---------- top cards
c1,c2,c3 = st.columns([1,1,2])
with c1:
    st.subheader("💲 Price (Dexscreener)")
    price, dex = get_price_usd(chain, token_address) if token_address else (None, None)
    st.metric("Price (USD)", "N/A" if price is None else f"${price:,.6f}")
    if dex: st.caption(f"DEX source: {dex}")
with c2:
    st.subheader("🎯 Signal (rules)")
    st.caption("Green if velocity > threshold AND weighted sentiment > threshold.")
with c3:
    st.subheader("About")
    st.write("Free MVP: Reddit mentions + sentiment → signal. Use paper trading. No real money here.")

# ---------- scan
reddit = get_reddit_client()
keywords = [x.strip() for x in kw.split(",") if x.strip()]
subreddits = [x.strip() for x in subs.split(",") if x.strip()]

rows = []
if st.button("🔎 Scan Reddit Now"):
    if reddit is None:
        st.warning("Reddit scanning disabled (missing credentials). Fill .env and restart for social scanning.")
    else:
        with st.spinner("Scanning Reddit …"):
            rows = scan_reddit(reddit, subreddits, keywords, minutes=minutes)
        st.success(f"Found {len(rows)} posts in last {minutes} minutes.")

if rows:
    df = pd.DataFrame(rows).sort_values("created_utc", ascending=False)
    st.dataframe(df[["created","subreddit","author","score","num_comments","sentiment","title","url"]], use_container_width=True, hide_index=True)
    feats = summarize_signals(rows, minutes)
else:
    feats = {"mentions":0, "unique_authors":0, "avg_sentiment":0.0, "weighted_sentiment":0.0, "velocity_per_min":0.0}

m1,m2,m3,m4,m5 = st.columns(5)
m1.metric("Mentions", feats["mentions"])
m2.metric("Unique authors", feats["unique_authors"])
m3.metric("Avg sentiment", f"{feats['avg_sentiment']:.3f}")
m4.metric("Weighted sentiment", f"{feats['weighted_sentiment']:.3f}")
m5.metric("Velocity/min", f"{feats['velocity_per_min']:.2f}")

signal_on = (feats["velocity_per_min"] > THRESH_VEL) and (feats["weighted_sentiment"] > THRESH_SENT)
st.markdown(f"### Signal: {'🟢 LONG' if signal_on else '⚪️ NO TRADE'}")

# ---------- paper trading
if "positions" not in st.session_state: st.session_state.positions = []
if "trades" not in st.session_state: st.session_state.trades = []

st.markdown("---")
st.subheader("📒 Paper Trading")
colA,colB,colC,colD = st.columns([1,1,1,2])
with colA:
    qty = st.number_input("Qty (token units)", 0.0, 1e15, 1_000_000.0, step=1000.0, format="%.6f")
with colB:
    enter_btn = st.button("Enter LONG (paper)")
with colC:
    exit_btn = st.button("Exit LONG (paper)")
with colD:
    st.caption("Example rule: enter only on GREEN; exit if price -5% or signal off.")

def enter_long(qty):
    price, _ = get_price_usd(chain, token_address)
    if price is None: st.error("Price unavailable."); return
    st.session_state.positions.append({"time": dt.datetime.utcnow().isoformat(), "side":"LONG", "price":price, "qty":qty})
    st.success(f"Entered LONG @ ${price:.6f} for {qty:,.0f} tokens.")

def exit_long():
    if not st.session_state.positions: st.info("No open position."); return
    price, _ = get_price_usd(chain, token_address)
    if price is None: st.error("Price unavailable."); return
    pos = st.session_state.positions.pop(0)
    pnl = (price - pos["price"]) * pos["qty"]
    ret = (price / pos["price"] - 1.0) * 100.0
    st.session_state.trades.append({
        "entry_time": pos["time"], "exit_time": dt.datetime.utcnow().isoformat(),
        "side":"LONG", "entry_price":pos["price"], "exit_price":price, "qty":pos["qty"],
        "pnl_usd":pnl, "return_pct":ret
    })
    st.success(f"Exited LONG @ ${price:.6f}. PnL: ${pnl:,.2f} ({ret:.2f}%).")

if enter_btn: enter_long(qty)
if exit_btn: exit_long()

if st.session_state.positions:
    st.write("**Open Positions**")
    st.dataframe(pd.DataFrame(st.session_state.positions), use_container_width=True, hide_index=True)

if st.session_state.trades:
    st.write("**Closed Trades**")
    hist = pd.DataFrame(st.session_state.trades)
    st.dataframe(hist, use_container_width=True, hide_index=True)
    total_pnl = hist["pnl_usd"].sum()
    winrate = (hist["pnl_usd"] > 0).mean() * 100.0
    st.metric("Total PnL (paper)", f"${total_pnl:,.2f}")
    st.metric("Win rate", f"{winrate:.1f}%")
    st.download_button("Download trade history (CSV)", hist.to_csv(index=False).encode("utf-8"), "paper_trades.csv", "text/csv")

st.markdown("---")
with st.expander("Next (still free)"):
    st.write("- Add **Telegram** reading with `telethon` for public channels you join.")
    st.write("- Add wallet tracking (script included) with a free WS RPC key.")
    st.write("- Improve scoring: velocity delta vs. last week, comment sentiment, author karma.")
