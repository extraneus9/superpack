"""Buddy's icon in the Windows notification area (the ^ tray next to the clock).
Left-click opens the panel; right-click has the quick actions. The menu runs on its own thread and only
queues actions; the buddy carries them out on its own loop, so nothing here touches tkinter."""
import os, queue, threading

try:
    import pystray
    from PIL import Image
except Exception:            # no tray libraries: Buddy still works, just without the icon
    pystray = None


class Tray:
    def __init__(self, buddy, here):
        self.b, self.q, self.icon = buddy, queue.Queue(), None
        if pystray is None:
            return
        img = None
        for p in (os.path.join(here, "assets", "buddy.ico"), os.path.join(here, "_internal", "assets", "buddy.ico"),
                  os.path.join(here, "assets", "buddy.png")):
            if os.path.exists(p):
                try:
                    img = Image.open(p); break
                except Exception:
                    pass
        if img is None:
            return
        do = lambda name: (lambda icon, item: self.q.put(name))
        napping = lambda item: getattr(self.b, "nap_until", 0) > __import__("time").time()
        menu = pystray.Menu(
            pystray.MenuItem("Open Buddy", do("panel"), default=True),
            pystray.MenuItem("Come here", do("come")),
            pystray.MenuItem("What's running?", do("summary")),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Sound", do("sound"), checked=lambda item: bool(getattr(self.b, "cfg", {}).get("sound"))),
            pystray.MenuItem(lambda item: "Wake up" if napping(item) else "Nap 1 hour", do("nap")),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit Buddy", do("quit")),
        )
        try:
            self.icon = pystray.Icon("Buddy", img, "Buddy", menu)
            threading.Thread(target=self.icon.run, daemon=True).start()
        except Exception:
            self.icon = None

    def title(self, text):
        if self.icon and getattr(self, "_t", None) != text:
            self._t = text
            try: self.icon.title = text[:120]
            except Exception: pass

    def actions(self):
        out = []
        while True:
            try: out.append(self.q.get_nowait())
            except queue.Empty: return out

    def stop(self):
        if self.icon:
            try: self.icon.stop()
            except Exception: pass
            self.icon = None
