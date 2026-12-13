"""Buddy's icon in the macOS menu bar: the same menu as the Windows tray (Open Buddy, Come here, What's running?,
Sound, Nap, Quit). It lives on the main thread with Tk's event loop; menu clicks only queue an action and the
buddy carries it out on its own loop, exactly like the Windows tray."""
import os, queue, time

import AppKit
import Foundation
import objc


class _Target(Foundation.NSObject):
    def initWithTray_(self, tray):
        self = objc.super(_Target, self).init()
        if self is None:
            return None
        self.tray = tray
        return self

    def act_(self, item):
        self.tray.q.put(str(item.representedObject()))

    def menuNeedsUpdate_(self, menu):
        self.tray.refresh()


class Tray:
    def __init__(self, buddy, here):
        self.b, self.q, self.item = buddy, queue.Queue(), None
        try:
            self.target = _Target.alloc().initWithTray_(self)
            self.item = AppKit.NSStatusBar.systemStatusBar().statusItemWithLength_(-1)   # variable length
            img = None
            for p in (os.path.join(here, "assets", "buddy.png"), os.path.join(here, "_internal", "assets", "buddy.png")):
                if os.path.exists(p):
                    img = AppKit.NSImage.alloc().initWithContentsOfFile_(p)
                    break
            btn = self.item.button()
            if img is not None:
                img.setSize_(Foundation.NSMakeSize(18, 18))
                btn.setImage_(img)
            else:
                btn.setTitle_("Buddy")
            btn.setToolTip_("Buddy")
            self.menu = AppKit.NSMenu.alloc().init()
            self.menu.setAutoenablesItems_(False)
            self.menu.setDelegate_(self.target)
            self.entries = {}
            for spec in (("Open Buddy", "panel"), ("Come here", "come"), ("What's running?", "summary"), None,
                         ("Sound", "sound"), ("Nap 1 hour", "nap"), None, ("Quit Buddy", "quit")):
                if spec is None:
                    self.menu.addItem_(AppKit.NSMenuItem.separatorItem())
                    continue
                mi = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(spec[0], "act:", "")
                mi.setTarget_(self.target)
                mi.setRepresentedObject_(spec[1])
                self.menu.addItem_(mi)
                self.entries[spec[1]] = mi
            self.item.setMenu_(self.menu)
        except Exception:
            self.item = None

    def refresh(self):
        """Called just before the menu opens: tick Sound, and Nap becomes Wake up while napping."""
        try:
            self.entries["sound"].setState_(1 if (getattr(self.b, "cfg", {}) or {}).get("sound") else 0)
            napping = getattr(self.b, "nap_until", 0) > time.time()
            self.entries["nap"].setTitle_("Wake up" if napping else "Nap 1 hour")
        except Exception:
            pass

    def title(self, text):
        if self.item and getattr(self, "_t", None) != text:
            self._t = text
            try: self.item.button().setToolTip_(text[:120])
            except Exception: pass

    def actions(self):
        out = []
        while True:
            try: out.append(self.q.get_nowait())
            except queue.Empty: return out

    def stop(self):
        if self.item:
            try: AppKit.NSStatusBar.systemStatusBar().removeStatusItem_(self.item)
            except Exception: pass
            self.item = None
