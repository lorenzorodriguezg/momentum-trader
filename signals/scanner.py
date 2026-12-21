import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta

from signals.indicators import add_indicators
from signals.news import get_sentiment
from config import (
    WATCHLIST, SECTOR_ETF, SECTOR_MAP,
    SMA_PERIOD, EMA_PERIOD, RSI_PERIOD,
    MACD_FAST, MACD_SLOW, MACD_SIGNAL, MACD_LOOKBACK,
    ATR_PERIOD, RSI_ENTRY_LOW, RSI_EXIT,
    SECTOR_EMA_PERIOD,
    BOUNCE_RSI_FLOOR, BOUNCE_RSI_RECOV, BOUNCE_MIN_GAIN,
    DEEP_CORRECTION_RSI_THRESHOLD,
    EMA_BUY_TOLERANCE, MACD_RECOVERING_SIZE_MULT, EMA_SELL_THRESHOLD, EMA_STABILITY_DAYS,
    RSI_ENTRY_MAX, MAX_EXTENSION,
)


def fetch(ticker: str, days: int = 200) -> pd.DataFrame:
    end   = datetime.today().strftime("%Y-%m-%d")
    start = (datetime.today() - timedelta(days=days)).strftime("%Y-%m-%d")
    df    = yf.download(ticker, start=start, end=end, auto_adjust=True, progress=False)
    if df.empty:
        return df
    df.columns = [c[0] if isinstance(c, tuple) else c for c in df.columns]
    return df


def _get_sector_status(etf: str, _cache: dict = {}) -> str:
    """
    Returns sector health for a given ETF ticker.
    Results are cached per run to avoid re-fetching the same ETF.

    States:
      healthy          — ETF above EMA20
      macd_recovering  — ETF below EMA20 but MACD bullish + RSI > 40 (gradual recovery)
      recovering       — ETF below EMA20, MACD bearish, but bounced >=3.5% in 2 days
      weak             — ETF below EMA20, MACD bearish, not bouncing
      deep_correction  — ETF below EMA20 AND ETF RSI < DEEP_CORRECTION_RSI_THRESHOLD
    """
    if etf in _cache:
        return _cache[etf]

    df = fetch(etf)
    if df.empty:
        _cache[etf] = "healthy"
        return "healthy"

    df = add_indicators(df, sma_period=SMA_PERIOD, ema_period=SECTOR_EMA_PERIOD,
                        rsi_period=RSI_PERIOD,
                        macd_fast=MACD_FAST, macd_slow=MACD_SLOW, macd_signal=MACD_SIGNAL)
    last      = df.iloc[-1]
    price     = float(last["Close"])
    ema       = float(last["ema"])
    rsi       = float(last["rsi"])
    macd_bull = float(last["macd"]) > float(last["macd_signal"])

    if price > ema:
        status = "healthy"
    elif rsi < DEEP_CORRECTION_RSI_THRESHOLD:
        status = "deep_correction"
    elif macd_bull and rsi > 40:
        # Sector MACD turned positive despite being below EMA — gradual recovery
        status = "macd_recovering"
    elif len(df) >= 3:
        two_day_gain = (price - float(df["Close"].iloc[-3])) / float(df["Close"].iloc[-3])
        status = "recovering" if two_day_gain >= 0.035 else "weak"
    else:
        status = "weak"

    print(f"  [Sector {etf}] {status} — RSI={rsi:.1f}  price/EMA={price/ema:.3f}  MACD={'Bull' if macd_bull else 'Bear'}")
    _cache[etf] = status
    return status


def _sector_status() -> str:
    """Legacy single-sector status (uses default SECTOR_ETF=QQQ). Kept for run_trader."""
    return _get_sector_status.__wrapped__(SECTOR_ETF) if hasattr(_get_sector_status, "__wrapped__")            else _get_sector_status(SECTOR_ETF, {})


def _macd_bullish_crossover(df: pd.DataFrame, lookback: int = MACD_LOOKBACK) -> bool:
    recent = df.iloc[-lookback:]
    for i in range(1, len(recent)):
        if (recent["macd"].iloc[i-1] <= recent["macd_signal"].iloc[i-1] and
                recent["macd"].iloc[i]    >  recent["macd_signal"].iloc[i]):
            return True
    return False


def _macd_bearish_crossover(df: pd.DataFrame, lookback: int = MACD_LOOKBACK) -> bool:
    recent = df.iloc[-lookback:]
    for i in range(1, len(recent)):
        if (recent["macd"].iloc[i-1] >= recent["macd_signal"].iloc[i-1] and
                recent["macd"].iloc[i]    <  recent["macd_signal"].iloc[i]):
            return True
    return False


def _is_bounce_recovery(df: pd.DataFrame) -> bool:
    if len(df) < 5:
        return False
    rsi_min5 = float(df["rsi"].iloc[-5:].min())
    rsi_now  = float(df["rsi"].iloc[-1])
    if rsi_min5 > BOUNCE_RSI_FLOOR or rsi_now < BOUNCE_RSI_RECOV:
        return False
    price_now    = float(df["Close"].iloc[-1])
    price_2d     = float(df["Close"].iloc[-3])
    two_day_gain = (price_now - price_2d) / price_2d
    return two_day_gain >= BOUNCE_MIN_GAIN


def _news_size_mult(ticker: str) -> float:
    """
    Adjust position size based on news sentiment.
      sentiment > +0.3  → 1.1x (10% larger)
      neutral           → 1.0x
      sentiment < -0.3  → 0.7x (30% smaller, negative headlines)
    """
    s = get_sentiment(ticker)
    if s > 0.3:
        return 1.1
    if s < -0.3:
        return 0.7
    return 1.0



def _ema_stable_above(df: pd.DataFrame, days: int = EMA_STABILITY_DAYS) -> bool:
    """
    True when the stock has shown sustained strength above EMA20.
    Stocks >3% above EMA are considered stable (momentum confirmed).
    For stocks closer to EMA, require above EMA in 2 of last 3 sessions.
    """
    last  = df.iloc[-1]
    price = float(last["Close"])
    ema   = float(last["ema"])
    if price > ema * 1.03:
        return True
    recent = df.iloc[-days:]
    above = sum(1 for i in range(len(recent))
                if float(recent["Close"].iloc[i]) > float(recent["ema"].iloc[i]))
    return above >= max(1, days - 1)


def scan(watchlist: list[str] = WATCHLIST) -> dict:
    """
    Returns {"buy": [...], "sell": [...], "bounce": [...], "sector": str,
             "news_mult": {ticker: float}}

    Per-sector filtering: each ticker is checked against its own sector ETF
    (from SECTOR_MAP), defaulting to QQQ. This allows financials/healthcare
    to trade even when QQQ is weak.

    Buy conditions (sector healthy):
      1. Price above EMA20
      2. RSI dipped <= RSI_ENTRY_LOW in last 15 days
      3. MACD bullish crossover within last MACD_LOOKBACK days
      4. RSI < RSI_EXIT

    Bounce conditions (sector recovering/weak):
      1. RSI crashed < BOUNCE_RSI_FLOOR in last 5 days
      2. RSI recovered above BOUNCE_RSI_RECOV
      3. 2-day gain >= BOUNCE_MIN_GAIN
      4. RSI < RSI_EXIT

    Sell conditions (always):
      1. RSI >= RSI_EXIT
      2. MACD bearish crossover
      3. Price below EMA20
    """
    # Clear per-run sector cache
    _get_sector_status.__defaults__[0].clear() if _get_sector_status.__defaults__ else None

    # Fresh sector cache for this scan run
    sector_cache = {}

    buys, sells, bounces = [], [], []
    ext = {}
    news_mult = {}
    min_bars  = SMA_PERIOD + MACD_SLOW + MACD_SIGNAL + 5

    for ticker in watchlist:
        df = fetch(ticker)
        if df.empty or len(df) < min_bars:
            continue

        df = add_indicators(
            df,
            sma_period=SMA_PERIOD, ema_period=EMA_PERIOD,
            rsi_period=RSI_PERIOD,
            macd_fast=MACD_FAST, macd_slow=MACD_SLOW, macd_signal=MACD_SIGNAL,
            atr_period=ATR_PERIOD,
        )

        today = df.iloc[-1]
        price = float(today["Close"])
        rsi   = float(today["rsi"])

        # --- Sell signals (always) ---
        rsi_overbought     = rsi >= RSI_EXIT
        macd_currently_bear = float(today["macd"]) < float(today["macd_signal"])
        # Only sell on MACD if crossover was recent AND MACD is still bearish now
        # (prevents selling stocks that crossed bearish then quickly recovered)
        macd_bearish       = _macd_bearish_crossover(df) and macd_currently_bear
        # Only sell on EMA break if price is meaningfully below (not a 0.1% dip)
        ema_break          = price < float(today["ema"]) * EMA_SELL_THRESHOLD

        if rsi_overbought or macd_bearish or ema_break:
            sells.append(ticker)
            continue

        # Entry gate stricter than exit: avoid buying extended or near-exit-RSI names
        not_overbought = rsi < RSI_ENTRY_MAX and price <= float(today["ema"]) * MAX_EXTENSION

        # Per-ticker sector status
        etf    = SECTOR_MAP.get(ticker, SECTOR_ETF)
        sector = _get_sector_status(etf, sector_cache)

        if sector == "deep_correction":
            continue

        # --- Standard buy (sector healthy or macd_recovering/recovering) ---
        near_or_above_ema  = price >= float(today["ema"]) * EMA_BUY_TOLERANCE
        rsi_dipped         = float(df["rsi"].iloc[-15:].min()) <= RSI_ENTRY_LOW
        # Use current MACD state (consistent with how bearish sell works)
        # Require macd > signal AND macd > 0 in recovering sectors (above zero line = real momentum)
        macd_currently_bull = float(today["macd"]) > float(today["macd_signal"])
        macd_above_zero     = float(today["macd"]) > 0

        if sector == "healthy":
            if near_or_above_ema and rsi_dipped and macd_currently_bull and not_overbought:
                news_mult[ticker] = _news_size_mult(ticker)
                buys.append(ticker); ext[ticker] = price / float(today["ema"])

        elif sector in ("macd_recovering", "recovering"):
            # Stock must be stably above EMA and MACD currently bullish
            # (macd_above_zero removed: early-recovery stocks can have rising MACD below zero)
            if near_or_above_ema and rsi_dipped and macd_currently_bull                     and not_overbought and _ema_stable_above(df):
                news_mult[ticker] = _news_size_mult(ticker) * MACD_RECOVERING_SIZE_MULT
                buys.append(ticker); ext[ticker] = price / float(today["ema"])
            # Also check for oversold bounce
            elif not_overbought and _is_bounce_recovery(df):
                news_mult[ticker] = _news_size_mult(ticker)
                bounces.append(ticker)

        # --- Bounce only (sector weak) ---
        elif sector == "weak":
            if not_overbought and _is_bounce_recovery(df):
                news_mult[ticker] = _news_size_mult(ticker)
                bounces.append(ticker)

    # Overall sector for display (use QQQ)
    qqq_sector = _get_sector_status(SECTOR_ETF, sector_cache)

    buys.sort(key=lambda t: ext.get(t, 9))
    return {
        "buy":      buys,
        "sell":     sells,
        "bounce":   bounces,
        "sector":   qqq_sector,
        "news_mult": news_mult,
    }


if __name__ == "__main__":
    results = scan()
    print("QQQ SECTOR:     ", results["sector"])
    print("BUY signals:    ", results["buy"])
    print("BOUNCE signals: ", results["bounce"])
    print("SELL signals:   ", results["sell"])
    if results["news_mult"]:
        print("NEWS MULT:      ", results["news_mult"])
