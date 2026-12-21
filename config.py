from dotenv import load_dotenv
import os

load_dotenv()

# --- Universe ---
WATCHLIST = [
    # AI & Chips
    "NVDA", "AMD", "AVGO", "TSM", "MU", "MRVL",
    # Big Tech
    "MSFT", "GOOGL", "META", "AMZN", "AAPL",
    # AI Software & Cloud
    "CRM", "PLTR", "ARM", "ORCL",
    # Infrastructure & AI Apps
    "ASML", "ANET", "APP",
    # EV & Mobility
    "TSLA", "UBER",
    # Energy
    "XOM", "CVX", "COP",
    # Financials
    "JPM", "GS", "V",
    # Healthcare & Biotech
    "LLY", "UNH", "ISRG",
    # Commodities (ETFs)
    "GLD", "SLV", "USO", "GDX",
]

SECTOR_ETF = "QQQ"   # Default sector filter

# Per-ticker sector ETF — stocks not listed here use QQQ
SECTOR_MAP = {
    "XOM": "XLE", "CVX": "XLE", "COP": "XLE", "USO": "XLE",
    "JPM": "XLF", "GS": "XLF", "V": "XLF",
    "LLY": "XLV", "UNH": "XLV", "ISRG": "XLV",
    "GLD": "GLD", "SLV": "GLD", "GDX": "GLD",
}

# --- Trend & momentum ---
SMA_PERIOD    = 50
EMA_PERIOD    = 20
RSI_PERIOD    = 14
MACD_FAST     = 12
MACD_SLOW     = 26
MACD_SIGNAL   = 9
ATR_PERIOD    = 14

# --- Signal thresholds (more aggressive) ---
RSI_ENTRY_LOW  = 50   # Raised 45→50: more pullbacks qualify
RSI_EXIT       = 68
MACD_LOOKBACK  = 7    # Raised 5→7: more crossovers caught

# --- Sector filter ---
SECTOR_EMA_PERIOD       = 20
EMA_BUY_TOLERANCE       = 1.00   # Stock must be at or above EMA20 (strict)
EMA_SELL_THRESHOLD      = 0.97   # Only sell on EMA break if price > 3% below EMA20
RSI_ENTRY_MAX           = 62     # Don't open new buys when RSI is already this high (exit is 68)
MAX_EXTENSION          = 1.10   # Don't buy when price is >10% above EMA20 (chasing)
EMA_STABILITY_DAYS      = 3      # macd_recovering: stock must be above EMA in 2 of last 3 days
MACD_RECOVERING_SIZE_MULT = 0.90 # 90% position size when sector is macd_recovering

# --- Bounce recovery ---
BOUNCE_RSI_FLOOR  = 30
BOUNCE_RSI_RECOV  = 35   # Back to 35 (less strict)
BOUNCE_MIN_GAIN   = 0.05 # Lowered 7%→5%: catch bounces earlier
BOUNCE_SIZE_MULT  = 0.50 # Back to 50%

# --- Deep correction mode (much harder to trigger) ---
DEEP_CORRECTION_RSI_THRESHOLD = 30    # Lowered 38→30: allow trading in mild pullbacks
TRAILING_STOP_PCT_TIGHT       = 0.035

# --- Risk management (more aggressive) ---
STOP_LOSS_PCT     = 0.07
TRAILING_STOP_PCT = 0.05
RISK_PER_TRADE    = 0.015  # Raised 1%→1.5% per trade
MAX_POSITION_PCT  = 0.20   # Raised 15%→20% max per position

# --- Position sizing ---
MAX_POSITIONS = 15     # Raised 10→15
CAPITAL       = 100000.0

# --- Alpaca ---
ALPACA_API_KEY  = os.getenv("ALPACA_API_KEY")
ALPACA_SECRET   = os.getenv("ALPACA_SECRET_KEY")
ALPACA_BASE_URL = os.getenv("ALPACA_BASE_URL", "https://paper-api.alpaca.markets")
