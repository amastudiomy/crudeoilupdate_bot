# Words that tune the filter. Lower case only. Keep the quotes and commas.
BLOCK = [
    "oil prices", "price target", "forecast", "outlook", "analysis", "opinion", "explained",
    "what it means", "soars", "surge", "surges", "jumps", "rallies", "plunges", "slumps",
    "falls", "drops", "gains", "climbs", "bullish", "bearish", "buy", "sell",
    "year in review", "surplus expected", "lift crude oil", "lifts crude oil",
    "nifty", "sensex", "stock market", "stock markets", "shares", "futures", "import bill",
]
PLACES = [
    "hormuz", "red sea", "oil tanker", "oil tankers", "refinery", "refineries", "pipeline",
    "oilfield", "oil field", "oil fields", "oil terminal", "export terminal", "opec",
]
PRODUCERS = ["iran", "iranian", "iraq", "saudi", "russia", "russian", "kuwait", "uae", "libya", "venezuela"]
EVENTS = [
    "attack", "attacks", "attacked", "strike", "strikes", "struck", "hit", "hits", "missile",
    "blockade", "closes", "closed", "closure", "seizes", "seized", "outage", "fire",
    "explosion", "shuts", "shutdown", "halts", "halted", "sanctions", "ceasefire",
    "output cut", "force majeure",
]

# Scheduled events. Oil events count from any country; US events only if USD.
OIL_EVENTS = ["crude oil inventories", "api weekly", "opec"]
US_HIGH = ["cpi", "core pce", "non-farm", "federal funds rate",
           "fomc statement", "fomc press conference", "fomc meeting minutes"]

WINDOW_START_HOUR = 20     # 8 PM MYT; the window ends at midnight
LATE_CUTOFF = (23, 30)     # news seen after this waits for the morning
MAX_NEWS_AGE_HOURS = 6
