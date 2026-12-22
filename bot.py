import csv
import json
import os
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

from filter_news import URL as NEWS_URL, rate
from summarize import format_alert, summarize
from timing import MYT, decide_news, in_window, rate_event

HERE = Path(__file__).parent
STATE = HERE / "state.json"
LOG = HERE / "alerts_log.csv"
CACHE = HERE / "calendar_cache.json"
CALENDAR_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"

MAX_PER_DAY = 5
MAX_BEFORE_WINDOW = 2  # keeps at least 3 slots for your window

SMALL_WORDS = {"a", "an", "the", "in", "on", "at", "of", "to", "for", "and", "as", "with",
               "from", "by", "is", "are", "us", "says", "after", "amid", "over", "new"}
ALIASES = {"iranian": "iran", "russian": "russia", "iraqi": "iraq", "strike": "hit",
           "struck": "hit", "attack": "hit", "denie": "deny"}
LOCATIONS = {"iran", "iraq", "kuwait", "saudi", "russia", "libya", "qatar", "uae",
             "venezuela", "hormuz", "red", "yemen", "israel", "oman"}
# If only one headline has such a word, the story has changed.
CHANGE_WORDS = {"reopen", "lift", "resume", "ceasefire", "deal", "end", "reject", "deny"}


def key_words(title):
    words = set()
    for word in re.findall(r"[a-z]+", title.lower()):
        if word in SMALL_WORDS:
            continue
        if len(word) > 3 and word.endswith("s"):
            word = word[:-1]
        words.add(ALIASES.get(word, word))
    return words


def same_story(a, b):
    x, y = key_words(a), key_words(b)
    if not x or not y:
        return False
    if (x ^ y) & CHANGE_WORDS:
        return False
    if (x - y) & LOCATIONS and (y - x) & LOCATIONS:
        return False
    return len(x & y) / min(len(x), len(y)) >= 0.6


def download(url):
    request = urllib.request.Request(url, headers={"User-Agent": "mcl-news-filter/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def fetch_news():
    items = []
    for item in ET.fromstring(download(NEWS_URL)).iter("item"):
        try:
            published = parsedate_to_datetime(item.findtext("pubDate"))
        except (TypeError, ValueError):
            continue
        items.append({"title": (item.findtext("title") or "").rsplit(" - ", 1)[0].strip(),
                      "published": published,
                      "source": item.findtext("source") or "unknown",
                      "link": item.findtext("link") or ""})
    if not items:
        raise ValueError("the news feed returned no items")
    return items


def load_calendar():
    if not CACHE.exists() or time.time() - CACHE.stat().st_mtime > 3600:
        events = json.loads(download(CALENDAR_URL))
        CACHE.write_text(json.dumps(events), encoding="utf-8")
    return json.loads(CACHE.read_text(encoding="utf-8"))


def window_events(events, day):
    if not events:
        return ["UNKNOWN, calendar unavailable"]
    lines = []
    for e in events:
        when = datetime.fromisoformat(e["date"]).astimezone(MYT)
        if (when.date() == day and in_window(when)
                and rate_event(e["title"], e["country"], e["impact"]) != "DROP"):
            lines.append(f"{when:%I:%M %p} {e['title']}")
    return lines


def load_state():
    state = {"seen": [], "queue": [], "day": "", "sent": 0, "errors": {}}
    if STATE.exists():
        state.update(json.loads(STATE.read_text(encoding="utf-8")))
    return state


def save_state(state):
    temp = STATE.with_suffix(".tmp")
    temp.write_text(json.dumps(state, indent=1), encoding="utf-8")
    temp.replace(STATE)


def log(now, action, level="", title="", source="", link=""):
    new_file = not LOG.exists()
    with LOG.open("a", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        if new_file:
            writer.writerow(["time_myt", "action", "level", "title", "source", "link"])
        writer.writerow([f"{now:%Y-%m-%d %H:%M}", action, level, title, source, link])


def send(text, telegram, dry_run, quiet=False):
    if dry_run:
        print("\n----- WOULD SEND -----\n" + text)
        return True
    token, chat_id = telegram
    body = {"chat_id": chat_id, "text": text[:4000], "disable_notification": quiet}
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=20):
            return True
    except OSError as error:
        print(f"Telegram send failed: {error}")
        return False


def report_problem(name, error, state, now, telegram, dry_run):
    """One message per problem per day, so it is never silent and never spam."""
    print(f"PROBLEM ({name}): {error}")
    if not dry_run:
        log(now, "error", title=f"{name}: {error}")
    if state["errors"].get(name) != str(now.date()):
        if send(f"MCL bot problem ({name}): {error}\nCheck this source yourself.",
                telegram, dry_run):
            state["errors"][name] = str(now.date())


def run(telegram, gemini_key, dry_run, now=None):
    now = now or datetime.now(MYT)
    state = load_state()
    if state["day"] != str(now.date()):
        state["day"], state["sent"] = str(now.date()), 0
    oldest = now - timedelta(hours=48)
    state["seen"] = [s for s in state["seen"] if datetime.fromisoformat(s["time"]) > oldest]

    events, news = [], []
    try:
        events = load_calendar()
    except (OSError, ValueError) as error:
        report_problem("calendar", error, state, now, telegram, dry_run)
    try:
        news = fetch_news()
    except (OSError, ValueError, ET.ParseError) as error:
        report_problem("news", error, state, now, telegram, dry_run)

    picked = []
    for item in news:
        level = rate(item["title"])
        tag = decide_news(level, item["published"], now)
        if tag != "DROP":
            picked.append((tag, level, item))
    picked.sort(key=lambda p: (p[1] != "HIGH", -p[2]["published"].timestamp()))

    sent = queued = 0
    for tag, level, item in picked:
        title = item["title"]
        if any(same_story(title, s["title"]) for s in state["seen"]):
            continue
        limit = MAX_PER_DAY if in_window(now) else MAX_BEFORE_WINDOW
        if tag == "TODAY" and state["sent"] < limit:
            bullets, note = summarize(title, gemini_key)
            if note.startswith("AI failed"):
                report_problem("AI", note, state, now, telegram, dry_run)
            text = format_alert(title, item["source"], item["link"], item["published"], tag,
                                level, bullets, note, window_events(events, now.date()))
            if not send(text, telegram, dry_run, quiet=now.hour < 9):
                continue  # not marked as seen, so the next run tries again
            state["sent"] += 1
            sent += 1
            action = "sent"
        else:
            state["queue"].append({"title": title, "source": item["source"],
                                   "link": item["link"], "level": level})
            queued += 1
            action = "queued"
        state["seen"].append({"title": title, "time": now.isoformat()})
        if not dry_run:
            log(now, action, level, title, item["source"], item["link"])

    state["queue"] = state["queue"][-30:]
    if not dry_run:
        save_state(state)
    print(f"Checked {len(news)} headlines: {sent} sent, {queued} queued")
    return sent, queued


def secret(name, prompt):
    value = os.environ.get(name, "").strip()
    if not value and sys.stdin.isatty():
        value = input(prompt).strip()
    return value


if __name__ == "__main__":
    dry = "--dry-run" in sys.argv
    telegram = ("", "")
    if not dry:
        telegram = (secret("TELEGRAM_TOKEN", "Telegram token: "),
                    secret("TELEGRAM_CHAT_ID", "Chat ID: "))
        if not all(telegram):
            raise SystemExit("Missing Telegram token or chat ID")
    run(telegram, secret("GEMINI_API_KEY", "Gemini key (Enter to skip): "), dry)