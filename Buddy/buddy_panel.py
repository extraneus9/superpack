"""Buddy control panel (pywebview). Opens from the Start menu, the desktop icon,
or right-click on the buddy -> Settings. Starts the buddy if it isn't running."""
import glob, json, os, subprocess, sys, time
import webview
from buddy_os import IS_MAC, NOWIN, screen_rects, instance_running, single_instance, data_dir
from buddy_os import bring_to_front as _bring_to_front

if not IS_MAC:
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
FROZEN = getattr(sys, "frozen", False)
HERE = data_dir(FROZEN)
HOME = os.path.join(os.path.expanduser("~"), ".claude", "crab")
SESS_DIR = os.path.join(HOME, "sessions")
CONFIG = os.path.join(HOME, "config.json")
COMMAND = os.path.join(HOME, "command.json")
if IS_MAC:   # macOS "start at login": a LaunchAgent that also restarts Buddy if it ever crashes
    STARTUP_LNK = os.path.join(os.path.expanduser("~"), "Library", "LaunchAgents", "com.alva.buddy.plist")
else:
    STARTUP_LNK = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup\Buddy.lnk")
PYW = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
if not os.path.exists(PYW):
    PYW = sys.executable
os.makedirs(SESS_DIR, exist_ok=True)

DEFAULTS = {
    "character": "crab", "scale": 5, "home": "all", "game_mode": "hide", "sleep_after_min": 3,
    "speed": 1.0, "alert_runs_to_cursor": True, "bubbles": True, "reactions": True, "eyes_follow": True,
    "language": "en", "playfulness": 2, "jokes": True, "updates": True, "greetings": True, "presence": True, "power_greet": True, "thoughts": True,
    "personality": "curious", "colors": {}, "windows": True,
    "sound": False, "volume": 60, "babble": True,
    "outfit": "auto", "birthday": "", "weather": False, "weather_looks": True, "city": "", "lat": "", "lon": "", "units": "C",
    "bond": True, "grow": True, "friends": [], "export_watch": True, "export_folders": [], "proc_watch": False,
}
REMINDERS = os.path.join(HOME, "reminders.json")
BOND = os.path.join(HOME, "bond.json")
_sound = None

def monitors():
    # same order as the buddy (sorted by work-area left edge == monitor left edge)
    return screen_rects()

def buddy_running():
    return instance_running("Local\\CrabBuddy")

def pet_command():
    return [sys.executable, "--pet"] if FROZEN else [PYW, os.path.join(HERE, "crab.pyw")]

def start_buddy():
    if not buddy_running():
        subprocess.Popen(pet_command(), creationflags=NOWIN, cwd=HERE)

def load_config():
    cfg = dict(DEFAULTS)
    try:
        cfg.update(json.load(open(CONFIG, encoding="utf-8")))
    except Exception:
        pass
    return cfg


class Api:
    def get_state(self):
        chars = {}
        for p in sorted(glob.glob(os.path.join(HERE, "characters", "*.json"))):
            try:
                c = json.load(open(p, encoding="utf-8"))
                c["w"] = len(c["poses"]["stand"]["rows"][0]); c["h"] = len(c["poses"]["stand"]["rows"])
                c.pop("lines", None)
                chars[os.path.splitext(os.path.basename(p))[0]] = c
            except Exception:
                pass
        langs = {}
        for p in sorted(glob.glob(os.path.join(HERE, "lines", "*.json"))):
            try:
                langs[os.path.splitext(os.path.basename(p))[0]] = json.load(open(p, encoding="utf-8")).get("language")
            except Exception:
                pass
        st = self.live()
        try:
            traits = json.load(open(os.path.join(HERE, "traits", "traits.json"), encoding="utf-8"))
        except Exception:
            traits = {}
        st.update({"config": load_config(), "characters": chars, "languages": langs, "monitors": monitors(), "traits": traits})
        return st

    def live(self):
        now = time.time()
        titles = {}
        for p in glob.glob(os.path.join(os.path.expanduser("~"), ".claude", "sessions", "*.json")):
            try:
                j = json.load(open(p, encoding="utf-8"))
                if j.get("sessionId") and j.get("name"): titles[j["sessionId"]] = j["name"]
            except Exception:
                pass
        sess = []
        for p in glob.glob(os.path.join(SESS_DIR, "*.json")):
            try:
                s = json.load(open(p, encoding="utf-8"))
            except Exception:
                continue
            age = now - s.get("t", 0) / 1000
            st = s.get("state")
            if (st == "working" and age > 1200) or (st == "asking" and age > 3 * 3600):
                st = "stale"
            if st == "done" and age > 86400:
                continue
            s["state"], s["age"] = st, age
            s["title"] = titles.get(s.get("id"), "")
            sess.append(s)
        order = {"asking": 0, "working": 1, "done": 2}
        sess.sort(key=lambda s: (order.get(s["state"], 3), s["age"]))
        counts = {k: sum(1 for s in sess if s["state"] == k) for k in ("asking", "working", "done")}
        try:
            from buddy_bond import level_of, next_level, NAMES, SIZE
            char = load_config().get("character", "crab")
            b = json.load(open(BOND, encoding="utf-8")).get(char) if os.path.exists(BOND) else None
            b = b or {"score": 0, "pets": 0, "throws": 0, "days": 0}
            lv = level_of(b.get("score", 0)); nx, need = next_level(b.get("score", 0))
            bond = dict(b, level=lv, name=NAMES[lv], size=SIZE[lv], next=nx and NAMES[nx], next_size=nx and SIZE[nx], need=round(need))
        except Exception:
            bond = None
        return {"sessions": sess[:40], "counts": counts, "running": buddy_running(), "bond": bond,
                "autostart": os.path.exists(STARTUP_LNK)}

    def set_config(self, patch):
        cfg = load_config()
        cfg.update(patch or {})
        tmp = CONFIG + ".tmp"
        json.dump(cfg, open(tmp, "w", encoding="utf-8"), indent=2)
        os.replace(tmp, CONFIG)
        return True

    def start_buddy(self):
        start_buddy(); return True

    def stop_buddy(self):
        json.dump({"cmd": "quit", "t": time.time()}, open(COMMAND, "w")); return True

    def nap(self, secs):
        start_buddy()
        json.dump({"cmd": "nap", "secs": int(secs), "t": time.time()}, open(COMMAND, "w")); return True

    # ---- sound
    def preview_sound(self, name, char=None):
        global _sound
        from buddy_sound import Sound
        if _sound is None:
            _sound = Sound(HOME)
        cfg = load_config()
        _sound.set(True, cfg.get("volume", 60), True)
        if name == "signature":
            _sound.signature(char or cfg.get("character"), force=True)
        elif name == "talk":
            _sound.talk("hello there friend, nice day", char or cfg.get("character"))
        else:
            _sound.play(name, char or cfg.get("character"), force=True)
        return True

    # ---- export watcher
    def pick_folder(self):
        try:
            r = webview.windows[0].create_file_dialog(webview.FOLDER_DIALOG)
        except Exception:
            return None
        return (r[0] if isinstance(r, (list, tuple)) and r else r) or None

    # ---- weather
    def geocode(self, city):
        from buddy_world import geocode
        try:
            return geocode(city)
        except Exception:
            return None

    def weather_now(self):
        cfg = load_config()
        if not cfg.get("weather") or cfg.get("lat") in ("", None):
            return None
        import buddy_world
        w = buddy_world.Weather(); w._fetch(cfg["lat"], cfg["lon"])
        return w.state

    # ---- connect to Claude
    def connect_status(self):
        import buddy_connect
        return buddy_connect.status()

    def connect_claude(self):
        import buddy_connect
        return buddy_connect.connect()

    def disconnect_claude(self):
        import buddy_connect
        return buddy_connect.disconnect()

    # ---- diary + badges
    def _pack(self):
        lang = load_config().get("language", "en")
        def j(path):
            try: return json.load(open(path, encoding="utf-8"))
            except Exception: return {}
        mind = j(os.path.join(HERE, "mind", lang + ".json")) or j(os.path.join(HERE, "mind", "en.json"))
        if "diary" not in mind or "ach" not in mind:
            en = j(os.path.join(HERE, "mind", "en.json")); mind.setdefault("diary", en.get("diary")); mind.setdefault("ach", en.get("ach"))
        lines = j(os.path.join(HERE, "lines", lang + ".json"))
        return mind, lines

    def _day(self, key):
        try: return json.load(open(os.path.join(HOME, "days", key + ".json"), encoding="utf-8"))
        except Exception: return None

    def diary_days(self):
        out = []
        d = os.path.join(HOME, "days")
        keys = sorted((f[:-5] for f in os.listdir(d) if f.endswith(".json")), reverse=True) if os.path.isdir(d) else []
        for k in keys[:120]:
            day = self._day(k) or {}
            out.append({"date": k, "active": day.get("active_min", 0), "pets": day.get("pets", 0), "throws": day.get("throws", 0),
                        "feeds": day.get("feeds", 0), "char": (day.get("chars") or [load_config().get("character", "crab")])[-1]})
        return out

    def diary(self, key):
        import buddy_diary
        day = self._day(key)
        if not day:
            return None
        cfg = load_config()
        char = (day.get("chars") or [cfg.get("character", "crab")])[-1]
        try:
            ch = json.load(open(os.path.join(HERE, "characters", char + ".json"), encoding="utf-8"))
            name = ch.get("name", char).split(" (")[0]
        except Exception:
            name = char
        try:
            traits = json.load(open(os.path.join(HERE, "traits", "traits.json"), encoding="utf-8")).get(char, {})
        except Exception:
            traits = {}
        pers = cfg.get("personality") if char == cfg.get("character") else traits.get("personality", "curious")
        mind, lines = self._pack()
        days = sorted(f[:-5] for f in os.listdir(os.path.join(HOME, "days")) if f.endswith(".json"))
        page = buddy_diary.write(day, name, char, pers or "curious", mind, mind.get("ach"), n=days.index(key) + 1 if key in days else 1,
                                 food_names=lines.get("food_names"))
        return dict(page, date=key, char=char, day=day)

    def achievements(self):
        import buddy_achieve
        class T: pass
        t = T()
        try: t.tot = json.load(open(os.path.join(HOME, "stats.json"), encoding="utf-8"))
        except Exception: t.tot = {}
        for k, v in (("counts", {}), ("chars", []), ("days", []), ("ach", {}), ("max_friends", 0), ("max_active", 0), ("flags", {})):
            t.tot.setdefault(k, v)
        names = self._pack()[0].get("ach") or {}
        return [dict(a, name=(names.get(a["id"]) or [a["id"], ""])[0], desc=(names.get(a["id"]) or ["", ""])[1])
                for a in buddy_achieve.progress(t)]

    # ---- bond
    def get_bond(self):
        try:
            data = json.load(open(BOND, encoding="utf-8"))
        except Exception:
            data = {}
        from buddy_bond import level_of
        for k, r in data.items():
            r["level"] = level_of(r.get("score", 0))
        return data

    def reset_bond(self, char=None):
        from buddy_bond import Bond
        Bond(HOME).reset(char)
        return True

    # ---- reminders
    def reminders(self):
        try:
            rs = json.load(open(REMINDERS, encoding="utf-8"))
        except Exception:
            rs = []
        now = time.time()
        return [dict(r, left=max(0, r["at"] - now)) for r in rs if r.get("at", 0) > now - 5]

    def add_reminder(self, mins, text):
        rs = [r for r in self.reminders()]
        for r in rs: r.pop("left", None)
        rs.append({"id": int(time.time() * 1000), "at": time.time() + float(mins) * 60, "text": (text or "")[:80], "mins": mins})
        json.dump(rs, open(REMINDERS + ".tmp", "w", encoding="utf-8")); os.replace(REMINDERS + ".tmp", REMINDERS)
        return True

    def cancel_reminder(self, rid):
        rs = [r for r in self.reminders() if r["id"] != rid]
        for r in rs: r.pop("left", None)
        json.dump(rs, open(REMINDERS + ".tmp", "w", encoding="utf-8")); os.replace(REMINDERS + ".tmp", REMINDERS)
        return True

    def show_sizes(self):
        cmd = [sys.executable, "--sizes"] if FROZEN else [PYW, os.path.join(HERE, "buddy_sizes.py")]
        subprocess.Popen(cmd, cwd=HERE, creationflags=NOWIN)
        return True

    def set_autostart(self, on):
        if IS_MAC:
            return mac_autostart(on)
        if on:
            ico = os.path.join(HERE, "assets", "buddy.ico")
            ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{lnk}');$s.TargetPath='{t}';"
                  "$s.Arguments='{a}';$s.WorkingDirectory='{d}';$s.IconLocation='{i},0';$s.Save()").format(
                lnk=STARTUP_LNK, t=pet_command()[0], a=pet_command()[1], d=HERE, i=ico)
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=NOWIN)
        else:
            try: os.remove(STARTUP_LNK)
            except Exception: pass
        return os.path.exists(STARTUP_LNK)


MAC_AGENT = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.alva.buddy</string>
  <key>ProgramArguments</key><array><string>{exe}</string><string>--pet</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>
  <key>ProcessType</key><string>Interactive</string>
</dict>
</plist>
"""


def mac_autostart(on):
    """macOS: start at login with a LaunchAgent (launchd also restarts Buddy if it ever crashes)."""
    if on:
        os.makedirs(os.path.dirname(STARTUP_LNK), exist_ok=True)
        exe = pet_command()[0] if FROZEN else sys.executable
        with open(STARTUP_LNK, "w", encoding="utf-8") as fh:
            fh.write(MAC_AGENT.format(exe=exe.replace("&", "&amp;").replace("<", "&lt;")))
    else:
        try: os.remove(STARTUP_LNK)
        except Exception: pass
    return os.path.exists(STARTUP_LNK)


def main():
    if not single_instance("Local\\BuddyPanel"):
        bring_to_front(); return
    if IS_MAC:          # the bundle starts as a menu-bar app (no Dock icon); the panel is a normal window with one
        try:
            import AppKit
            AppKit.NSApplication.sharedApplication().setActivationPolicy_(0)
        except Exception:
            pass
    start_buddy()
    page = os.path.join(HERE, "panel.html")
    if IS_MAC:     # macOS: hand the page over directly (a local web server would trigger the local-network prompt)
        src = dict(html=open(page, encoding="utf-8").read())
    else:
        src = dict(url=page)
    webview.create_window("Buddy", js_api=Api(), **src,
                          width=1180, height=820, resizable=False, background_color="#121110")
    webview.start(icon=os.path.join(HERE, "assets", "buddy.png" if IS_MAC else "buddy.ico"))


def bring_to_front():
    _bring_to_front("Buddy")


if __name__ == "__main__":
    main()
