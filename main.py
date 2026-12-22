"""What GitHub runs every 15 minutes: alerts, then digests, then a check-in."""
import os
import urllib.request
from datetime import datetime

import bot
from summarize import FOOTER
from timing import MYT, in_window, rate_event


def calendar_lines(events, now):
    upcoming, released = [], []
    for e in events:
        when = datetime.fromisoformat(e["date"]).astimezone(MYT)
        level = rate_event(e["title"], e["country"], e["impact"])
        if when.date() != now.date() or level == "DROP":
            continue
        if level == "MEDIUM" and not in_window(when):
            continue
        mark = " (IN YOUR WINDOW)" if in_window(when) else ""
        line = f"{when:%I:%M %p} {e['title']}{mark}"
        if when >= now:
            upcoming.append(line)
        elif level == "HIGH":
            released.append(line)
    return upcoming, released


def build_digest(heading, events, queue, problems, now):
    upcoming, released = calendar_lines(events, now)
    if not events:
        upcoming = ["UNKNOWN, calendar unavailable. Check forexfactory.com"]
    items = sorted(reversed(queue), key=lambda q: q["level"] != "HIGH")
    text = ""
    for count in range(min(6, len(items)), -1, -1):  # fewer items if too long
        lines = [heading, f"{now:%a %d %b %I:%M %p} MYT", "", "Still to come today:"]
        lines += upcoming or ["none listed"]
        if released:
            lines += ["", "Released since midnight (check the result):"] + released
        lines += ["", f"Held headlines: {len(items)}"]
        for q in items[:count]:
            lines += [f"• {q['title']} ({q['source']})", q["link"]]
        if len(items) > count:
            lines.append(f"Plus {len(items) - count} more in alerts_log.csv")
        if problems:
            lines += ["", "Problems today: " + ", ".join(problems)]
        lines += ["", "Ask yourself: Is my bias unchanged?", FOOTER]
        text = "\n".join(lines)
        if len(text) <= 4000:
            break
    return text


def send_digests(telegram, now):
    clock = (now.hour, now.minute)
    if clock >= (19, 30):
        name, heading = "evening", "PRE-WINDOW DIGEST"
    elif clock >= (9, 0):
        name, heading = "morning", "MORNING DIGEST. Bot alive."
    else:
        return
    state = bot.load_state()
    if state.get(name) == str(now.date()):
        return
    try:
        events = bot.load_calendar()
    except (OSError, ValueError) as error:
        print(f"Calendar failed for digest: {error}")
        events = []
    problems = [k for k, day in state["errors"].items() if day == str(now.date())]
    text = build_digest(heading, events, state["queue"], problems, now)
    if bot.send(text, telegram, False):
        state[name] = str(now.date())
        state["queue"] = []
        bot.save_state(state)
        bot.log(now, "digest", title=name)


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
