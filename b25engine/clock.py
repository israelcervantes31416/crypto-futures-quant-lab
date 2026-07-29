"""Exchange clock for B25.

The panel is a *complete* regular 15-minute grid built with ``np.arange`` over
the whole study window, so a bar index maps bijectively onto an exchange
timestamp whether or not that bar was ever observed.  Every duration in the
engine is therefore expressed in exchange milliseconds and derived from this
module -- never from "how many bars did I happen to see".

This is the fix for the B24 defect where a position could outlive the 23-hour
hard cap because the bars that would have triggered the exit were missing from
the archive.
"""
from __future__ import annotations

M15_MS = 900_000
HOUR_MS = 3_600_000
DAY_MS = 86_400_000

#: Ordinary minimum, core band and absolute maximum holding time (Bot Intraday).
MINIMUM_ORDINARY_HOLD_MS = 1 * HOUR_MS
CORE_HORIZON_MS = (4 * HOUR_MS, 8 * HOUR_MS, 12 * HOUR_MS)
ABSOLUTE_HARD_CAP_MS = 23 * HOUR_MS

#: Perpetual funding settles every eight hours at 00:00/08:00/16:00 UTC.
FUNDING_INTERVAL_MS = 8 * HOUR_MS


def bars_for_ms(duration_ms: int) -> int:
    """Exact bar count for a duration that must be a whole number of bars."""
    if duration_ms % M15_MS:
        raise ValueError(f"duration {duration_ms} is not a whole 15m multiple")
    return duration_ms // M15_MS


HARD_CAP_BARS = bars_for_ms(ABSOLUTE_HARD_CAP_MS)  # 92
MINIMUM_HOLD_BARS = bars_for_ms(MINIMUM_ORDINARY_HOLD_MS)  # 4


def age_ms(opens, entry_index: int, index: int) -> int:
    """Exchange age of a position, independent of bar availability."""
    return int(opens[index]) - int(opens[entry_index])


def utc_day_index(timestamp_ms: int) -> int:
    """UTC calendar day, used for the daily-loss limit."""
    return int(timestamp_ms) // DAY_MS


def is_last_bar_of_utc_day(timestamp_ms: int) -> bool:
    """True on the 23:45 bar, the last decision point before rollover."""
    return (int(timestamp_ms) % DAY_MS) == (DAY_MS - M15_MS)
