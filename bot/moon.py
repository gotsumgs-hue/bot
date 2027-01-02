"""The Moon rules from @hedgeorsink's video, exactly as shown: one fixed position per lunar phase.

He picked them by trying every combination on Nasdaq futures, and his point is that this proves
nothing: 56% of made-up calendars did as well. So the bot records them and doesn't trust them."""
from .clock import et

MONTH, NEW_MOON = 29.530588853 * 86400, 947182440          # new moon of 6 January 2000, 18:14 UTC
# phase, direction, hours in US Eastern time (weekdays)
RULES = [("New moon", "up", 15), ("Waxing crescent", "down", 9.5), ("First quarter", "down", 15), ("Waxing gibbous", "down", 9.5),
         ("Full moon", "up", 9.5), ("Waning gibbous", "down", 9.5), ("Last quarter", "up", 9.5), ("Waning crescent", "up", 9.5)]


def phase(now, shift_days=0):
    return int(((now - shift_days * 86400 - NEW_MOON) / MONTH % 1) * 8 + 0.5) % 8


def moon(now, shift_days=0):
    """(phase name, "up" / "down", or None outside the rule's hours)."""
    name, side, opens = RULES[phase(now, shift_days)]
    t = et(now)
    return name, side if t.weekday() < 5 and opens <= t.hour + t.minute / 60 < 16 else None
