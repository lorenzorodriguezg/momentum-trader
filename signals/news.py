"""
Hourly news sentiment module.
Fetches headlines via yfinance, scores them with keyword matching,
and caches results to logs/news_cache.json.
"""
import json, os
from datetime import datetime, timedelta
import yfinance as yf

CACHE_FILE = os.path.join(os.path.dirname(__file__), "..", "logs", "news_cache.json")

POSITIVE = [
    "beat", "beats", "record", "surge", "surges", "raised", "raises",
    "upgrade", "upgrades", "buy", "strong", "growth", "partnership",
    "deal", "wins", "win", "profit", "expand", "rally", "breakout",
    "outperform", "top", "exceeds", "guidance raised", "buyback",
]
NEGATIVE = [
    "miss", "misses", "cut", "cuts", "downgrade", "downgrades", "sell",
    "weak", "loss", "losses", "layoff", "layoffs", "investigation",
    "recall", "warning", "decline", "declines", "below", "disappoints",
    "guidance cut", "lawsuit", "fine", "fined", "crash", "slump",
]


def _score_title(title: str) -> float:
    t = title.lower()
    pos = sum(1 for k in POSITIVE if k in t)
    neg = sum(1 for k in NEGATIVE if k in t)
    total = pos + neg
    if total == 0:
        return 0.0
    return (pos - neg) / total


def fetch_news(tickers: list[str]) -> dict[str, list[dict]]:
    """Return raw headlines per ticker (last 10 articles each)."""
    result = {}
    for ticker in tickers:
        try:
            t     = yf.Ticker(ticker)
            items = t.news or []
            headlines = []
            for item in items[:10]:
                title     = item.get("title", "")
                publisher = item.get("publisher", "")
                ts        = item.get("providerPublishTime", 0)
                if title:
                    published = datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M") if ts else ""
                    headlines.append({
                        "title":     title,
                        "publisher": publisher,
                        "published": published,
                        "score":     _score_title(title),
                    })
            result[ticker] = headlines
        except Exception:
            result[ticker] = []
    return result


def refresh_cache(tickers: list[str]) -> None:
    """Fetch news for all tickers and write to cache file."""
    news = fetch_news(tickers)
    cache = {}
    now   = datetime.now().isoformat()
    for ticker, headlines in news.items():
        avg_score = sum(h["score"] for h in headlines) / max(len(headlines), 1)
        cache[ticker] = {
            "headlines": headlines,
            "sentiment": round(avg_score, 3),
            "updated":   now,
        }
    os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
    with open(CACHE_FILE, "w") as f:
        json.dump(cache, f, indent=2)
    print(f"  [News] Cache refreshed for {len(tickers)} tickers at {now[:16]}")


def get_sentiment(ticker: str) -> float:
    """
    Return cached sentiment score for a ticker in [-1, 1].
    Returns 0.0 if cache is stale (> 2h) or missing.
    """
    try:
        with open(CACHE_FILE) as f:
            cache = json.load(f)
        entry = cache.get(ticker, {})
        if not entry:
            return 0.0
        updated = datetime.fromisoformat(entry["updated"])
        if datetime.now() - updated > timedelta(hours=2):
            return 0.0
        return float(entry.get("sentiment", 0.0))
    except Exception:
        return 0.0


def get_headlines(ticker: str, n: int = 5) -> list[dict]:
    """Return up to n recent cached headlines for a ticker."""
    try:
        with open(CACHE_FILE) as f:
            cache = json.load(f)
        return cache.get(ticker, {}).get("headlines", [])[:n]
    except Exception:
        return []


def get_all_headlines(tickers: list[str], n: int = 20) -> list[dict]:
    """Return the most recent n headlines across all tickers, newest first."""
    try:
        with open(CACHE_FILE) as f:
            cache = json.load(f)
    except Exception:
        return []

    all_items = []
    for ticker in tickers:
        for h in cache.get(ticker, {}).get("headlines", []):
            all_items.append({**h, "ticker": ticker})

    all_items.sort(key=lambda x: x.get("published", ""), reverse=True)
    return all_items[:n]
