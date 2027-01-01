"""US Eastern time without needing the tzdata package (Windows Python ships none)."""
from datetime import datetime, timedelta, timezone


def _nth_sunday(year, month, n):
    d = datetime(year, month, 1)
    return d + timedelta(days=(6 - d.weekday()) % 7 + 7 * (n - 1))


def et(ts):
    u = datetime.fromtimestamp(ts, timezone.utc).replace(tzinfo=None)
    dst_start = _nth_sunday(u.year, 3, 2) + timedelta(hours=7)   # 2am EST
    dst_end = _nth_sunday(u.year, 11, 1) + timedelta(hours=6)    # 2am EDT
    return u - timedelta(hours=4 if dst_start <= u < dst_end else 5)


def et_day(ts):
    return et(ts).strftime("%Y-%m-%d")


def session(ts):
    """Session labels from the guide; 4-7 PM ET is logged separately on purpose."""
    t = et(ts)
    if t.weekday() >= 5:
        return "Weekend"
    h = t.hour + t.minute / 60
    if 9.5 <= h < 16:
        return "US stock hours"
    if 16 <= h < 19:
        return "4-7 PM ET"
    return "Evening" if h >= 19 else "Overnight / pre-market"
