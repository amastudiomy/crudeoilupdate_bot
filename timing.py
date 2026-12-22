from datetime import timedelta
from zoneinfo import ZoneInfo

from rules import LATE_CUTOFF, MAX_NEWS_AGE_HOURS, OIL_EVENTS, US_HIGH, WINDOW_START_HOUR

MYT = ZoneInfo("Asia/Kuala_Lumpur")


def in_window(moment):
    return moment.astimezone(MYT).hour >= WINDOW_START_HOUR


def rate_event(title, country, impact):
    title = title.lower()
    if any(word in title for word in OIL_EVENTS):
        return "HIGH"
    if country != "USD":
        return "DROP"
    if impact == "High" or any(word in title for word in US_HIGH):
        return "HIGH"
    return "MEDIUM" if impact == "Medium" else "DROP"


def decide_event(level, when, now):
    when, now = when.astimezone(MYT), now.astimezone(MYT)
    if level == "DROP" or when < now:
        return "DROP"
    if level == "MEDIUM" and not in_window(when):
        return "DROP"
    days_ahead = (when.date() - now.date()).days
    return {0: "TODAY", 1: "NEXT"}.get(days_ahead, "DROP")


def decide_news(level, published, now):
    now = now.astimezone(MYT)
    if level == "DROP" or now - published > timedelta(hours=MAX_NEWS_AGE_HOURS):
        return "DROP"
    if (now.hour, now.minute) >= LATE_CUTOFF:
        return "NEXT" if level == "HIGH" else "DROP"
    if level == "MEDIUM" and not in_window(now):
        return "DROP"
    return "TODAY"