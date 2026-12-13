"""Presence on macOS: NSWorkspace tells us about sleep, wake and power-off, and the screen-lock notifications
come through the distributed notification centre. Both are delivered on the main thread while Tk's event
loop runs, so the observer only drops events into a queue; the buddy reads them on every frame."""
import json, os, queue, time

import AppKit
import Foundation
import objc

from buddy_os_mac import uptime_secs        # noqa: F401  (re-exported for buddy_presence)

_EVENTS = {
    "NSWorkspaceWillPowerOffNotification": "shutdown",
    "NSWorkspaceWillSleepNotification": "sleep",
    "NSWorkspaceDidWakeNotification": "wake",
    "com.apple.screenIsLocked": "lock",
    "com.apple.screenIsUnlocked": "unlock",
}


class _Observer(Foundation.NSObject):
    def initWithPresence_(self, presence):
        self = objc.super(_Observer, self).init()
        if self is None:
            return None
        self.presence = presence
        return self

    def note_(self, note):
        ev = _EVENTS.get(str(note.name()))
        if not ev:
            return
        p = self.presence
        p.q.put(ev)
        if ev in ("shutdown", "sleep"):
            p.remember(ev)


class Presence:
    """events(): list of 'shutdown', 'sleep', 'wake', 'lock', 'unlock'.
    boot is True when the Mac started less than 15 minutes ago (the buddy started with it)."""

    def __init__(self, home):
        self.q = queue.Queue()
        self.path = os.path.join(home, "presence.json")
        self.boot = uptime_secs() < 15 * 60
        try:
            self.last = json.load(open(self.path))
        except Exception:
            self.last = {}
        self._obs = None
        try:
            self._obs = _Observer.alloc().initWithPresence_(self)
            ws = AppKit.NSWorkspace.sharedWorkspace().notificationCenter()
            for name in ("NSWorkspaceWillPowerOffNotification", "NSWorkspaceWillSleepNotification",
                         "NSWorkspaceDidWakeNotification"):
                ws.addObserver_selector_name_object_(self._obs, "note:", name, None)
            dc = Foundation.NSDistributedNotificationCenter.defaultCenter()
            for name in ("com.apple.screenIsLocked", "com.apple.screenIsUnlocked"):
                dc.addObserver_selector_name_object_(self._obs, "note:", name, None)
        except Exception:
            pass

    def remember(self, what):
        try:
            json.dump({"event": what, "t": time.time()}, open(self.path, "w"))
        except Exception:
            pass

    def events(self):
        out = []
        while True:
            try: out.append(self.q.get_nowait())
            except queue.Empty: return out
