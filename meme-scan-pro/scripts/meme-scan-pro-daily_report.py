import os, time, math, requests, pandas as pd, numpy as np, datetime as dt
from dotenv import load_dotenv
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
import matplotlib.pyplot as plt
import json
import argparse

# NOTE: This script is free-only: Reddit optional; Dexscreener for prices. Runs locally.
# Output:
#  - daily_top3.png (shareable image)
#  - caption.txt     (ready-to-post text caption)

analyzer = SentimentIntensityAnalyzer()
load_dotenv()

def human_time(ts_utc):
    return dt.datetime.fromtimestamp(ts_utc, tz=dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

def analyze_sentiment(text: str) -> float:
    try:
        return analyzer.polarity_scores(text).get("compound", 0.0)
    except Exception:
        return 0.0

def get_price_usd(token_address: str):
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

def try_import_reddit():
    try:
        import praw
        cid = os.getenv("REDDIT_CLIENT_ID","").strip()
        csec = os.getenv("REDDIT_CLIENT_SECRET","").strip()
        ua = os.getenv("REDDIT_USER_AGENT","").strip()
        if not (cid and csec and ua):
            return None
        reddit = praw.Reddit(client_id=cid, client_secret=csec, user_agent=ua, check_for_async=False)
        return reddit
    except Exception:
        return None

def scan_reddit(reddit, subreddits, keywords, minutes=24*60, limit_per_sub=500):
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
            # skip sub on errors
            continue
    return out

def summarize(rows, window_min):
    if not rows:
        return pd.DataFrame(columns=["keyword","mentions","avg_sent","w_sent"])
    df = pd.DataFrame(rows)
    # naive keyword assignment: count if keyword appears in title/body
    # create one row per (post, keyword) pair when matched
    pairs = []
    for _, r in df.iterrows():
        text = (r["title"] + " " + r.get("url","")).lower()
        for kw in KEYWORDS:
            if (kw in text) or (("$"+kw) in text):
                pairs.append({"keyword":kw, "sentiment": r["sentiment"], "score": r["score"]})
    if not pairs:
        return pd.DataFrame(columns=["keyword","mentions","avg_sent","w_sent"])
    kdf = pd.DataFrame(pairs)
    agg = kdf.groupby("keyword").agg(
        mentions=("keyword","count"),
        avg_sent=("sentiment","mean"),
        w_sent=("sentiment", lambda s: np.average(s, weights=np.ones_like(s)))  # simple; could weight by score
    ).reset_index().sort_values(["mentions","w_sent"], ascending=[False,False])
    return agg

def load_trades(trades_json):
    # trades_json: path to a paper_trades.csv or JSON; we compute total PnL
    if not trades_json or not os.path.exists(trades_json):
        return 0.0, 0.0
    if trades_json.endswith(".csv"):
        df = pd.read_csv(trades_json)
    else:
        with open(trades_json,"r") as f:
            df = pd.DataFrame(json.load(f))
    if df.empty:
        return 0.0, 0.0
    total_pnl = float(df["pnl_usd"].sum())
    winrate = float((df["pnl_usd"] > 0).mean()*100.0)
    return total_pnl, winrate

def make_image(top3_df, outfile, title):
    # Create a simple bar chart of mentions with sentiment labels
    if top3_df.empty:
        # create a placeholder image
        fig, ax = plt.subplots(figsize=(8,4.5), dpi=200)
        ax.text(0.5,0.5,"No data today", ha="center", va="center", fontsize=18)
        ax.axis("off")
        fig.tight_layout()
        fig.savefig(outfile, bbox_inches="tight")
        plt.close(fig)
        return

    labels = top3_df["keyword"].str.upper().tolist()
    mentions = top3_df["mentions"].tolist()
    sent = top3_df["w_sent"].round(3).tolist()

    fig, ax = plt.subplots(figsize=(8,4.5), dpi=200)
    bars = ax.bar(labels, mentions)
    ax.set_title(title)
    ax.set_ylabel("Mentions (24h)")
    for i, b in enumerate(bars):
        ax.text(b.get_x()+b.get_width()/2, b.get_height()+0.2, f"sent: {sent[i]:+.2f}", ha="center", va="bottom", fontsize=10)
    fig.tight_layout()
    fig.savefig(outfile, bbox_inches="tight")
    plt.close(fig)

def format_caption(date_str, top3_df, total_pnl, winrate):
    lines = []
    lines.append(f"📈 Top 3 Meme-Coin Social Spikes — {date_str}")
    if top3_df.empty:
        lines.append("No significant spikes today on our radar.")
    else:
        for _, r in top3_df.iterrows():
            lines.append(f"• {r['keyword'].upper()}: {int(r['mentions'])} mentions, weighted sentiment {r['w_sent']:+.2f}")
    lines.append("—")
    lines.append(f"Paper strategy PnL (to date): ${total_pnl:,.2f} | Win rate: {winrate:.1f}%")
    lines.append("Note: This is a paper-trading demo. Not financial advice.")
    lines.append("#crypto #memecoins #trading #onchain #defi")
    return "\n".join(lines)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--keywords", type=str, default="pepe,doge,wif,bonk,shib")
    parser.add_argument("--subreddits", type=str, default="CryptoCurrency,CryptoMoonShots,memecoins,CryptoMarkets")
    parser.add_argument("--minutes", type=int, default=24*60)  # last 24h
    parser.add_argument("--trades", type=str, default="")  # optional path to paper_trades.csv
    args = parser.parse_args()

    global KEYWORDS
    KEYWORDS = [k.strip().lower() for k in args.keywords.split(",") if k.strip()]
    SUBS = [s.strip() for s in args.subreddits.split(",") if s.strip()]

    reddit = try_import_reddit()
    posts = scan_reddit(reddit, SUBS, KEYWORDS, minutes=args.minutes)
    agg = summarize(posts, args.minutes)
    top3 = agg.head(3).copy()

    # Compute PnL from provided trades file (optional)
    total_pnl, winrate = load_trades(args.trades)

    # Output image + caption
    today = dt.datetime.utcnow().strftime("%Y-%m-%d")
    make_image(top3, "daily_top3.png", f"Top 3 Social Spikes — {today}")
    cap = format_caption(today, top3, total_pnl, winrate)
    with open("caption.txt","w") as f:
        f.write(cap)
    print("Wrote daily_top3.png and caption.txt")

if __name__ == "__main__":
    main()
