"""What GitHub runs every 15 minutes: alerts, then the 4 PM summary, then a check-in."""
import os
import urllib.request
from datetime import datetime, timedelta

import bot
from filter_news import rate
from summarize import impact_arrows
from timing import MYT, in_window, rate_event


SUMMARY_FROM = (16, 0)  # sent at the first run after 4 PM MYT


def tonight(events, now):
    """Releases still to come today, one line per time."""
    slots = {}
    for e in sorted(events, key=lambda e: datetime.fromisoformat(e["date"])):
        when = datetime.fromisoformat(e["date"]).astimezone(MYT)
        level = rate_event(e["title"], e["country"], e["impact"])
        if when.date() != now.date() or when < now or level == "DROP":
            continue
        if level == "MEDIUM" and not in_window(when):
            continue
        name = e["title"].replace(" m/m", "").replace(" q/q", "").replace(" y/y", "")
        slots.setdefault(f"{when:%I:%M %p}".lstrip("0"), []).append(name)
    return [f"{clock}  {' + '.join(names)}" for clock, names in slots.items()]


def top_news(seen, now):
    """Up to 3 stories from the last 24 hours, HIGH first, then newest."""
    recent = [s for s in seen
              if now - datetime.fromisoformat(s["time"]) <= timedelta(hours=24)]
    recent.sort(key=lambda s: datetime.fromisoformat(s["time"]), reverse=True)
    rated = [(rate(s["title"]), s["title"]) for s in recent]
    return [title for wanted in ("HIGH", "MEDIUM")
            for level, title in rated if level == wanted][:3]


def build_digest(events, news, arrows, problems, now):
    if events:
        releases = tonight(events, now) or ["No major releases listed"]
    else:
        releases = ["UNKNOWN, check forexfactory.com"]
    lines = [f"TODAY ✅ {now:%a %d %b}, " + f"{now:%I:%M %p}".lstrip("0"), "",
             "Tonight:"] + releases + ["", "Top 3 news:"]
    lines += [f"{i}. {title} {arrow}"
              for i, (title, arrow) in enumerate(zip(news, arrows), 1)] or ["Nothing major in 24 hours"]
    if news:
        lines += ["", "Arrows: AI guess per story, not the market price. ↔️ unclear, ❔ no answer."]
    if problems:
        lines += ["", "⚠️ Bot problem today: " + ", ".join(problems)]
    return "\n".join(lines)


def send_digests(telegram, now):
    if (now.hour, now.minute) < SUMMARY_FROM:
        return
    state = bot.load_state()
    if state.get("summary") == str(now.date()):
        return
    try:
        events = bot.load_calendar()
    except (OSError, ValueError) as error:
        print(f"Calendar failed for summary: {error}")
        events = []
    problems = [k for k, day in state["errors"].items() if day == str(now.date())]
    news = top_news(state["seen"], now)
    arrows = impact_arrows(news, os.environ.get("GEMINI_API_KEY", "").strip())
    if bot.send(build_digest(events, news, arrows, problems, now), telegram, False):
        state["summary"] = str(now.date())
        state["queue"] = []
        bot.save_state(state)
        bot.log(now, "digest", title="summary")
        for title, arrow in zip(news, arrows):  # kept so the guesses can be scored
            bot.log(now, "arrow", level=arrow, title=title)


def ping_monitor():
    url = os.environ.get("HEALTHCHECK_URL", "").strip()
    if not url:
        print("No HEALTHCHECK_URL set")
        return
    try:
        urllib.request.urlopen(url, timeout=10)
    except (OSError, ValueError) as error:
        print(f"Monitor ping failed: {error}")


if __name__ == "__main__":
    telegram = (os.environ.get("TELEGRAM_TOKEN", "").strip(),
                os.environ.get("TELEGRAM_CHAT_ID", "").strip())
    if not all(telegram):
        raise SystemExit("Missing Telegram secrets")
    now = datetime.now(MYT)
    bot.run(telegram, os.environ.get("GEMINI_API_KEY", "").strip(), False, now)
    send_digests(telegram, now)
    ping_monitor()
