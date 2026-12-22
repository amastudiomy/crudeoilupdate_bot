import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

from rules import BLOCK, EVENTS, PLACES, PRODUCERS

MYT = ZoneInfo("Asia/Kuala_Lumpur")
QUERY = ('("crude oil" OR OPEC OR "Strait of Hormuz" OR "Red Sea" '
         'OR "oil refinery" OR "oil pipeline") when:6h')
URL = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
    {"q": QUERY, "hl": "en-US", "gl": "US", "ceid": "US:en"})


def found(words, text):
    return any(re.search(rf"\b{re.escape(word)}\b", text) for word in words)


def rate(title):
    text = title.lower()
    if found(BLOCK, text):
        return "DROP"
    place = found(PLACES, text)
    if found(EVENTS, text) and (place or found(PRODUCERS, text)):
        return "HIGH"
    return "MEDIUM" if place else "DROP"


def fetch():
    request = urllib.request.Request(URL, headers={"User-Agent": "mcl-news-filter/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        root = ET.fromstring(response.read())
    items = []
    for item in root.iter("item"):
        # Google adds " - Source name" to each title, so cut that off.
        title = (item.findtext("title") or "").rsplit(" - ", 1)[0].strip()
        when = parsedate_to_datetime(item.findtext("pubDate")).astimezone(MYT)
        items.append((when, item.findtext("source") or "unknown", title))
    return sorted(items, reverse=True)


if __name__ == "__main__":
    items = fetch()
    rated = [(rate(title), when, source, title) for when, source, title in items]
    print(f"Checked {len(items)} headlines")
    for level in ("HIGH", "MEDIUM"):
        matches = [r for r in rated if r[0] == level]
        print(f"\n=== {level}: {len(matches)} found, newest 10 shown ===")
        for _, when, source, title in matches[:10]:
            print(f"{when:%a %d %b %I:%M %p} MYT | {source} | {title}")