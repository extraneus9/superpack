"""Presence: tells the buddy when the computer shuts down, sleeps, wakes, locks or unlocks, and whether this
is a fresh boot. Windows: buddy_presence_win.py (a hidden window gets the system messages).
macOS: buddy_presence_mac.py (NSWorkspace notifications)."""
import sys

if sys.platform == "win32":
    from buddy_presence_win import Presence, uptime_secs      # noqa: F401
else:
    from buddy_presence_mac import Presence, uptime_secs      # noqa: F401
