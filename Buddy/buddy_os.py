"""Picks Buddy's OS layer: buddy_os_win.py on Windows, buddy_os_mac.py on macOS (same function names)."""
import sys

if sys.platform == "win32":
    from buddy_os_win import *                      # noqa: F401,F403
else:
    from buddy_os_mac import *                      # noqa: F401,F403


def data_dir(frozen):
    """Where Buddy's characters, lines, assets and panel live once it's built."""
    import os
    if not frozen:
        return os.path.dirname(os.path.abspath(__file__))
    if sys.platform == "darwin":                    # inside Buddy.app the data sits in Contents/Resources
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(sys.executable)
