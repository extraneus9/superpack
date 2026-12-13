"""Crab Buddy v2 — a pixel buddy that lives on top of your taskbar, walks across your monitors
and acts out what your Claude sessions are doing (fed by crab-hook.js through Claude hooks).

Sessions:  working -> busy scuttle + typing · asking -> runs to your cursor, jumps, red bubble
           done -> celebration hop · nothing -> wanders, falls asleep
Touch:     click = poke (spam it and it gets angry) · double-click = session list
           hover still on it = shy, then waves · rub the cursor back and forth = petting
           drag = pick up · drag + let go fast = throw · eyes follow your cursor
Right-click: Settings (character, size, home monitor, game mode, ...) · nap · quit
Games:     hides, or waits quietly on another monitor (Settings).
Characters: drop a JSON in characters/ (see crab.json).
"""
import ctypes, ctypes.wintypes as W, glob, json, math, os, random, subprocess, sys, threading, time
import tkinter as tk
from buddy_sound import Sound, REACT as SOUND_REACT
import buddy_world as world
from buddy_bond import Bond, SIZE as BOND_SIZE, ORDER as BOND_ORDER
from buddy_watch import ExportWatch
from buddy_presence import Presence
from buddy_mind import Mind
from buddy_stats import Stats
from buddy_tray import Tray
import buddy_achieve as achieve
import buddy_toys as toys
from buddy_friends import Friends, mutex_name

user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
ctypes.windll.winmm.timeBeginPeriod(1)
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    user32.SetProcessDPIAware()

try:   # display scaling (100% = 1.0, 150% laptop = 1.5): sizes are picked at 100% and scaled to match
    DPI_SCALE = max(1.0, user32.GetDpiForSystem() / 96)
except Exception:
    DPI_SCALE = 1.0

FROZEN = getattr(sys, "frozen", False)
HERE = os.path.dirname(sys.executable) if FROZEN else os.path.dirname(os.path.abspath(__file__))
CHAR_DIR = os.path.join(HERE, "characters")
HOME = os.path.join(os.path.expanduser("~"), ".claude", "crab")
SESS_DIR = os.path.join(HOME, "sessions")
CONFIG = os.path.join(HOME, "config.json")
GAMEWATCH = next((g for g in (os.path.join(HERE, "assets", "gamewatch.exe"),
                  os.path.join(HERE, "_internal", "assets", "gamewatch.exe")) if os.path.exists(g)), "")
os.makedirs(SESS_DIR, exist_ok=True)

KEY, INK, RED, GREEN = "#FF00FE", "#1B1B1B", "#E5484D", "#7BD88F"
FONT = ("Consolas", 10, "bold")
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
SIZE_MIN, SIZE_MAX = 3, 6            # smallest..biggest size the buddy can have
OWNER = False
LINES_DIR = os.path.join(HERE, "lines")
ANTIC_GAP = {0: None, 1: (300, 600), 2: (90, 240), 3: (30, 90)}   # seconds between spontaneous antics
STILL = ("dizzy", "angry", "pet", "shy", "wave", "land", "startle", "say", "joke", "dance", "yawn", "look", "sing", "trip",
         "giggle", "blush", "faint", "hide", "bonk", "love", "annoyed", "sulk", "wobble", "spin", "mimic", "cheese",
         "nailed", "faceplant", "sick", "copy", "shout", "remind", "eat")

# click reactions: weight per personality
CLICK = {
    "curious": dict(squish=3, boing=2, giggle=2, blush=1, flip=1, spin=2, faint=1, hide=1, bonk=1, dodge=2, love=2),
    "shy":     dict(squish=2, boing=0, giggle=2, blush=5, flip=0, spin=0, faint=1, hide=5, bonk=1, dodge=3, love=2),
    "lazy":    dict(squish=4, boing=0, giggle=1, blush=1, flip=0, spin=0, faint=3, hide=1, bonk=3, dodge=0, love=2),
    "hyper":   dict(squish=2, boing=4, giggle=2, blush=0, flip=4, spin=4, faint=1, hide=0, bonk=1, dodge=3, love=1),
    "chatty":  dict(squish=3, boing=1, giggle=3, blush=2, flip=1, spin=1, faint=2, hide=1, bonk=2, dodge=1, love=3),
}
SPEAK = {"chatty": 1.0, "curious": 0.7, "hyper": 0.6, "lazy": 0.5, "shy": 0.4}
# how likely each personality reacts to what you are doing on screen
NOTICE = {
    "curious": dict(typing=.5, typing_long=.8, shake=.6, rush=.5, app=.7, newwin=.8, copy=.4, shot=.8, caps=.8, late=1, morning=1),
    "shy":     dict(typing=.3, typing_long=.5, shake=.5, rush=.9, app=.2, newwin=.4, copy=.2, shot=.4, caps=.5, late=1, morning=1),
    "lazy":    dict(typing=.2, typing_long=.4, shake=.3, rush=.2, app=.25, newwin=.2, copy=.15, shot=.3, caps=.3, late=1, morning=.6),
    "hyper":   dict(typing=.8, typing_long=1, shake=.9, rush=.7, app=.7, newwin=.7, copy=.6, shot=.9, caps=1, late=1, morning=1),
    "chatty":  dict(typing=.6, typing_long=.9, shake=.7, rush=.4, app=.9, newwin=.7, copy=.7, shot=.9, caps=1, late=1, morning=1),
}
NOTICE_GAP = {1: 90, 2: 35, 3: 12}                       # seconds between noticing things, by playfulness
NOTICE_PERS = {"lazy": 2.0, "shy": 1.4, "chatty": 0.7, "hyper": 0.6}
NOTICE_CD = dict(typing=120, typing_long=600, shake=60, rush=20, app=90, newwin=60, copy=120, shot=60, caps=300,
                 late=3 * 3600, morning=20 * 3600)
APPS = {"chrome": "Chrome", "brave": "Brave", "msedge": "Edge", "firefox": "Firefox", "resolve": "Resolve",
        "code": "VS Code", "explorer": "Explorer", "spotify": "Spotify", "discord": "Discord", "photoshop": "Photoshop",
        "afterfx": "After Effects", "adobe premiere pro": "Premiere", "blender": "Blender", "capcut": "CapCut",
        "claude": "Claude", "whatsapp": "WhatsApp", "slack": "Slack", "notion": "Notion", "figma": "Figma",
        "obs64": "OBS", "telegram": "Telegram", "winword": "Word", "excel": "Excel", "powerpnt": "PowerPoint",
        "windowsterminal": "Terminal", "steam": "Steam", "illustrator": "Illustrator", "lightroom": "Lightroom"}
EDIT_APPS = {"Resolve", "Premiere", "After Effects", "CapCut", "Blender", "Photoshop", "Illustrator", "Lightroom", "Figma"}
CHAT_APPS = {"WhatsApp", "Discord", "Telegram", "Slack"}
GREEN_SICK = "#8BC34A"
BLUSH = "#FF8FB1"

# folder names too generic to call a session by (plus the user's own home folder name)
GENERIC_FOLDERS = {"DOCUMENTOS", "DOCUMENTS", "ONEDRIVE", "DESKTOP", "ESCRITORIO", "PROJECTS", "CODE", "SRC", "REPOS",
                   os.path.basename(os.path.expanduser("~")).upper(), ""}
SPANISH = set("que el la los las de del y en un una unos para con por es lo me te se mi mis tu como pero ya esto eso esta "
              "este al su muy más mas hacer quiero puedes vamos hay son está estan están todo todos bien sí aquí ahí "
              "cuando donde porque también tambien sabes perfecto entonces nada algo otra otro".split())

def looks_english(text):
    t = text.lower()
    if any(c in t for c in "áéíóúñ¿¡ü"):
        return False
    words = [w.strip(".,!?:;\"'()") for w in t.split()]
    words = [w for w in words if w]
    if not words:
        return False
    es = sum(1 for w in words if w in SPANISH)
    return es == 0 or es / len(words) < 0.2

def session_titles():
    """Titles the Claude app gives each session (~/.claude/sessions/<pid>.json)."""
    out = {}
    d = os.path.join(os.path.expanduser("~"), ".claude", "sessions")
    try:
        for f in os.listdir(d):
            if f.endswith(".json"):
                try:
                    j = json.load(open(os.path.join(d, f), encoding="utf-8"))
                    if j.get("sessionId") and j.get("name"):
                        out[j["sessionId"]] = j["name"]
                except Exception:
                    pass
    except Exception:
        pass
    return out

def load_lines(lang):
    try:
        return json.load(open(os.path.join(LINES_DIR, lang + ".json"), encoding="utf-8"))
    except Exception:
        try: return json.load(open(os.path.join(LINES_DIR, "en.json"), encoding="utf-8"))
        except Exception: return {}

def list_languages():
    out = {}
    for p in sorted(glob.glob(os.path.join(LINES_DIR, "*.json"))):
        try: out[os.path.splitext(os.path.basename(p))[0]] = json.load(open(p, encoding="utf-8")).get("language", p)
        except Exception: pass
    return out

class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", W.UINT), ("dwTime", W.DWORD)]

def user_idle_secs():
    li = LASTINPUTINFO(); li.cbSize = ctypes.sizeof(LASTINPUTINFO)
    user32.GetLastInputInfo(ctypes.byref(li))
    return (kernel32.GetTickCount() - li.dwTime) / 1000.0


def load_config():
    cfg = dict(DEFAULTS)
    try:
        cfg.update(json.load(open(CONFIG, encoding="utf-8")))
    except Exception:
        pass
    return cfg

def save_config(cfg):
    json.dump(cfg, open(CONFIG, "w", encoding="utf-8"), indent=2)

def list_characters():
    out = {}
    for p in sorted(glob.glob(os.path.join(CHAR_DIR, "*.json"))):
        try:
            out[os.path.splitext(os.path.basename(p))[0]] = json.load(open(p, encoding="utf-8")).get("name", p)
        except Exception:
            pass
    return out

def load_character(key, color=None):
    try:
        c = json.load(open(os.path.join(CHAR_DIR, key + ".json"), encoding="utf-8"))
    except Exception:
        c = json.load(open(os.path.join(CHAR_DIR, "crab.json"), encoding="utf-8"))
    if color:
        c["palette"]["B"] = color
    try:
        c["traits"] = json.load(open(os.path.join(HERE, "traits", "traits.json"), encoding="utf-8")).get(key, {})
    except Exception:
        c["traits"] = {}
    c["w"] = len(c["poses"]["stand"]["rows"][0])
    c["h"] = len(c["poses"]["stand"]["rows"])
    return c

# ---------------------------------------------------------------- other windows (perch on / hide behind)
EnumWindowsProc = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
for _f, _a in (("IsWindowVisible", [W.HWND]), ("IsIconic", [W.HWND]), ("IsZoomed", [W.HWND]), ("IsWindow", [W.HWND]),
               ("GetWindowTextLengthW", [W.HWND]), ("GetClassNameW", [W.HWND, W.LPWSTR, ctypes.c_int]),
               ("GetWindowLongW", [W.HWND, ctypes.c_int])):
    getattr(user32, _f).argtypes = _a
user32.SetWindowPos.argtypes = [W.HWND, W.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.UINT]
_dwm = ctypes.windll.dwmapi
SKIP_CLASSES = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW", "Windows.UI.Core.CoreWindow", "TkTopLevel"}

def win_rect(h):
    r = RECT()
    if _dwm.DwmGetWindowAttribute(W.HWND(h), 9, ctypes.byref(r), ctypes.sizeof(r)) != 0:   # visible frame, no shadow
        user32.GetWindowRect(W.HWND(h), ctypes.byref(r))
    return (r.l, r.t, r.r, r.b)

def win_ok(h):
    if not h or not user32.IsWindow(h) or not user32.IsWindowVisible(h) or user32.IsIconic(h) or user32.IsZoomed(h):
        return False
    c = ctypes.c_int(0)
    _dwm.DwmGetWindowAttribute(W.HWND(h), 14, ctypes.byref(c), 4)        # cloaked (other virtual desktop etc.)
    return c.value == 0

def top_windows(own):
    """Normal app windows, front to back."""
    out = []
    def cb(h, l):
        if h in own or not win_ok(h) or user32.GetWindowTextLengthW(h) == 0:
            return True
        if user32.GetWindowLongW(h, -20) & 0x80:                           # tool window
            return True
        buf = ctypes.create_unicode_buffer(64); user32.GetClassNameW(h, buf, 64)
        if buf.value in SKIP_CLASSES:
            return True
        L, T, Rr, B = win_rect(h)
        if Rr - L >= 320 and B - T >= 160:
            out.append((h, (L, T, Rr, B)))
        return True
    user32.EnumWindows(EnumWindowsProc(cb), 0)
    return out

# personality -> which antics it likes (weights) + how it moves
PERSONALITIES = {
    "curious": dict(look=3, perch=5, peek=2, chase=3, sing=1, dance=1, joke=2, wave=1, yawn=1, trip=1, zoomies=1, explore=3),
    "shy":     dict(look=3, perch=2, peek=7, chase=0, sing=1, dance=0, joke=1, wave=2, yawn=1, trip=0, zoomies=0, explore=1),
    "lazy":    dict(look=1, perch=3, peek=1, chase=0, sing=1, dance=0, joke=1, wave=1, yawn=5, trip=1, zoomies=0, nap=5),
    "hyper":   dict(look=1, perch=3, peek=1, chase=4, sing=2, dance=4, joke=1, wave=1, yawn=0, trip=3, zoomies=5, explore=3),
    "chatty":  dict(look=1, perch=2, peek=1, chase=1, sing=3, dance=1, joke=6, wave=2, yawn=1, trip=1, zoomies=0, status=4),
}
PERS_SPEED = {"lazy": 0.7, "hyper": 1.4}
THINK_W = {"chatty": 9, "curious": 6, "hyper": 5, "shy": 3, "lazy": 4}     # how often each personality thinks out loud
CODE_APPS = {"VS Code", "Terminal", "Claude"}
MUSIC_APPS = {"Spotify"}
BROWSERS = {"Chrome", "Brave", "Edge", "Firefox"}
PERS_SLEEP = {"lazy": 0.5, "hyper": 2.0, "curious": 1.3}
GENTLE = {"look", "yawn", "perch", "peek", "nap", "wave", "explore", "status"}

FALLBACK = {"walk_a": "stand", "walk_b": "stand", "type_a": "stand", "type_b": "stand", "wave_a": "arms_up",
            "wave_b": "stand", "dangle_a": "arms_up", "dangle_b": "arms_up", "arms_up": "stand", "sit": "stand"}

# ---------------------------------------------------------------- win32 helpers
class RECT(ctypes.Structure):
    _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long), ("r", ctypes.c_long), ("b", ctypes.c_long)]
class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", W.DWORD), ("rcMonitor", RECT), ("rcWork", RECT), ("dwFlags", W.DWORD)]
MonitorEnumProc = ctypes.WINFUNCTYPE(ctypes.c_int, W.HMONITOR, W.HDC, ctypes.POINTER(RECT), W.LPARAM)
user32.MonitorFromWindow.restype = W.HMONITOR
user32.GetForegroundWindow.restype = W.HWND

def _work(hmon):
    mi = MONITORINFO(); mi.cbSize = ctypes.sizeof(MONITORINFO)
    user32.GetMonitorInfoW(hmon, ctypes.byref(mi))
    w = mi.rcWork
    return (w.l, w.t, w.r, w.b)

def get_monitors():
    out = []
    user32.EnumDisplayMonitors(None, None, MonitorEnumProc(lambda h, d, r, l: out.append(_work(h)) or 1), 0)
    return sorted(out) or [(0, 0, 1920, 1040)]

def foreground_monitor():
    h = user32.GetForegroundWindow()
    return _work(user32.MonitorFromWindow(h, 2)) if h else None

kernel32.OpenProcess.restype = W.HANDLE
kernel32.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
kernel32.CloseHandle.argtypes = [W.HANDLE]
kernel32.QueryFullProcessImageNameW.argtypes = [W.HANDLE, W.DWORD, W.LPWSTR, ctypes.POINTER(W.DWORD)]
user32.GetForegroundWindow.restype = W.HWND
user32.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]

def foreground_app():
    """(hwnd, friendly name or None) of the active window. Only the program name is read, never its title."""
    h = user32.GetForegroundWindow()
    if not h:
        return None, None
    pid = W.DWORD(0)
    user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
    hp = kernel32.OpenProcess(0x1000, False, pid.value)
    if not hp:
        return h, None
    try:
        buf = ctypes.create_unicode_buffer(520); n = W.DWORD(520)
        if not kernel32.QueryFullProcessImageNameW(hp, 0, buf, ctypes.byref(n)):
            return h, None
        exe = os.path.splitext(os.path.basename(buf.value))[0].lower()
    finally:
        kernel32.CloseHandle(hp)
    if exe == "buddy":
        return h, "self"
    return h, APPS.get(exe)

def clipboard_state():
    """(sequence number, is_image) - the content itself is never read."""
    seq = user32.GetClipboardSequenceNumber()
    img = bool(user32.IsClipboardFormatAvailable(2) or user32.IsClipboardFormatAvailable(8))
    return seq, img

def input_tick():
    li = LASTINPUTINFO(); li.cbSize = ctypes.sizeof(LASTINPUTINFO)
    user32.GetLastInputInfo(ctypes.byref(li))
    return li.dwTime

def cursor_pos():
    p = W.POINT(); user32.GetCursorPos(ctypes.byref(p)); return p.x, p.y


def fg_fullscreen():
    """True when the window in front fills its whole monitor (a movie, a video call, a presentation)."""
    try:
        h = user32.GetForegroundWindow()
        if not h or h == user32.GetShellWindow() or h == user32.GetDesktopWindow():
            return False
        r = W.RECT(); user32.GetWindowRect(h, ctypes.byref(r))
        mon = user32.MonitorFromWindow(h, 2)
        class MI(ctypes.Structure):
            _fields_ = [("cbSize", W.DWORD), ("rcMonitor", W.RECT), ("rcWork", W.RECT), ("dwFlags", W.DWORD)]
        mi = MI(); mi.cbSize = ctypes.sizeof(MI)
        user32.GetMonitorInfoW(mon, ctypes.byref(mi))
        m = mi.rcMonitor
        cls = ctypes.create_unicode_buffer(64); user32.GetClassNameW(h, cls, 64)
        if cls.value in ("WorkerW", "Progman"):
            return False
        return r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom
    except Exception:
        return False


# ---------------------------------------------------------------- the buddy
class Buddy:
    def __init__(self, fid=0):
        self.fid = fid
        self.sound, self.bond, self.weather = Sound(HOME), Bond(HOME), world.Weather()
        self.watch = ExportWatch() if fid == 0 else None
        self.presence = Presence(HOME) if fid == 0 else None
        self.mind, self.work_start = Mind(HERE), time.time()
        self.stats = Stats(HOME) if fid == 0 else None
        self.tray = Tray(self, HERE) if self.fid == 0 else None      # icon in the Windows tray
        self.items, self.carry, self.fetch_home = [], None, None
        self.idle_stage, self.power_t, self.greeted_boot, self.t0 = 0, {}, False, time.time()
        self.friends = Friends(self, HOME, HERE, FROZEN)
        self.look, self.look_t, self.stay, self.bond_t, self.remind_t, self.last_weather = None, 0, False, 0, 0, None
        self.said_today = {}
        self.cfg = self.load_cfg()
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-transparentcolor", KEY)
        self.root.configure(bg=KEY)
        self.cv = tk.Canvas(self.root, bg=KEY, highlightthickness=0, bd=0)
        self.cv.pack()
        self.hwnd = None
        self.apply_config(first=True)

        self.mons = get_monitors()
        m = max(self.mons, key=lambda m: (m[2] - m[0]) * (m[3] - m[1]))
        self.x = (m[0] + m[2]) / 2
        if fid:                                      # friends appear next to the main buddy
            try:
                mx = json.load(open(os.path.join(HOME, "friends", "pos-0.json")))["x"]
                self.x = mx + 140 * fid * random.choice((1, -1))
            except Exception:
                self.x += 150 * fid
        self.yoff = self.vy = self.vx = 0.0
        self.target, self.pause_until = self.x, time.time() + 2
        self.step, self.facing = 0.0, 0
        self.mood = "idle"
        self.last_activity = time.time()
        self.sessions, self.seen_done, self.first_scan = [], {}, True
        self.celebrate_until, self.celebrate_label = 0, ""
        self.info_until = 0
        self.dragging = self.drag_moved = self.falling = False
        self.drag_hist = []
        self.game, self.game_mon, self.nap_until, self.hidden = False, None, 0, False
        self.react = None                # dict(kind, start, until, text)
        self.pokes = []
        self.hover_t, self.hover_stage = 0.0, 0
        self.flips, self.last_cx, self.last_dir = [], None, 0
        self.flee_until = 0
        self.last_scan = self.last_top = self.last_mons = self.last_fg = 0
        self.last_tick = time.time()
        self.last_sig = None
        self.cursor = cursor_pos()
        self.titles, self.last_face, self.throw_power = {}, 1, 0.0
        self.surface, self.plan, self.pending = None, None, None
        self.plan_secs, self.plan_nap = 30, False
        self.skip_release, self.throws, self.win_cache, self.win_cache_t, self.prev_fy = False, [], [], 0, None
        self.cur_hist, self.notice_next, self.notice_cd, self.typing_last = [], 0, {}, None
        self.sense_t, self.sense_slow_t, self.last_in, self.typing_since, self.typing_ticks = 0, 0, None, None, 0
        self.fg_app, self.fg_since, self.fg_said, self.known_wins = None, 0, None, None
        self.clip, self.caps = clipboard_state(), bool(user32.GetKeyState(0x14) & 1)
        self.events = []
        self.prev_states, self.say_q, self.nagged = {}, [], {}
        self.next_antic = time.time() + 60
        self.away, self.away_done = False, 0
        self.cfg_mtime = os.path.getmtime(CONFIG) if os.path.exists(CONFIG) else 0
        self.notes = False

        self.place()
        self.root.update()
        self.hwnd = user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
        ex = user32.GetWindowLongW(self.hwnd, -20)
        user32.SetWindowLongW(self.hwnd, -20, ex | 0x08000000 | 0x00000080)  # NOACTIVATE | TOOLWINDOW

        self.cv.bind("<ButtonPress-1>", self.on_press)
        self.cv.bind("<B1-Motion>", self.on_drag)
        self.cv.bind("<ButtonRelease-1>", self.on_release)
        self.cv.bind("<Double-Button-1>", lambda e: self.toggle_info())
        self.cv.bind("<Button-3>", lambda e: self.menu.tk_popup(e.x_root, e.y_root))
        self.menu = tk.Menu(self.root, tearoff=0, postcommand=self.build_menu)
        self.build_menu()
        self.settings_win = None

        if self.fid == 0:
            self.start_gamewatch()
        else:
            self.gw = None
        self.tick()

    # ---------- config / character
    def load_cfg(self):
        cfg = load_config()
        if self.fid:
            fr = cfg.get("friends") or []
            if self.fid <= len(fr):
                cfg["character"] = fr[self.fid - 1]
                try:
                    t = json.load(open(os.path.join(HERE, "traits", "traits.json"), encoding="utf-8")).get(fr[self.fid - 1], {})
                    cfg["personality"] = t.get("personality", cfg["personality"])
                except Exception:
                    pass
            cfg["updates"] = cfg["greetings"] = False
        return cfg

    def apply_config(self, first=False):
        prev = getattr(self, "char_key", None)
        if prev and prev != self.cfg["character"]:
            self.bond.save(force=True)                  # keep the old friend's progress safe before switching
        self.char_key = self.cfg["character"]
        self.char = load_character(self.cfg["character"], (self.cfg.get("colors") or {}).get(self.cfg["character"]))
        self.lines = load_lines(self.cfg.get("language", "en"))
        self.sound.set(self.cfg.get("sound"), self.cfg.get("volume", 60), self.cfg.get("babble", True))
        if self.watch: self.watch.configure(self.cfg)
        self.look_t = 0
        if prev and prev != self.char_key and self.voice().get("hello"):
            self.say(self.voice()["hello"], prio=True)
        # size: never smaller than 3 px per pixel, never taller than ~1/10 of the smallest screen
        try:
            short = min(m[3] - m[1] for m in get_monitors())
        except Exception:
            short = 1080
        cap = max(2, int(short * 0.10 // max(1, self.char["h"])))           # in real screen pixels
        want = int(self.cfg["scale"])
        if self.cfg.get("grow", True) and self.cfg.get("bond", True):
            want = min(want, BOND_SIZE.get(self.bond.level(self.cfg["character"]), SIZE_MIN))   # size grows with the bond
        base = max(SIZE_MIN, min(want, SIZE_MAX))
        self.S = max(2, min(int(round(base * DPI_SCALE)), cap))      # same look on a 150% laptop as on a 100% monitor
        pad = int(DPI_SCALE * 160)
        self.win_w = max(int(440 * DPI_SCALE), self.char["w"] * self.S + pad)
        self.win_h = self.char["h"] * self.S + int(170 * DPI_SCALE)
        self.cv.config(width=self.win_w, height=self.win_h)
        self.root.geometry(f"{self.win_w}x{self.win_h}")
        self._placed = None
        self.last_sig = None
        if not first:
            self.place()

    # ---------- game guard
    def start_gamewatch(self):
        self.gw = None
        if not os.path.exists(GAMEWATCH):
            return
        try:
            self.gw = subprocess.Popen([GAMEWATCH], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=subprocess.DEVNULL, creationflags=0x08000000, text=True)
        except Exception:
            return
        def read():
            for line in self.gw.stdout:
                if line.startswith("game "):
                    self.game = line.split()[1] == "1"
        threading.Thread(target=read, daemon=True).start()

    # ---------- sessions
    def scan(self, now):
        if now - getattr(self, "titles_at", 0) > 8:
            self.titles, self.titles_at = session_titles(), now
        sess = []
        for f in os.listdir(SESS_DIR):
            if not f.endswith(".json"):
                continue
            p = os.path.join(SESS_DIR, f)
            try:
                s = json.load(open(p, encoding="utf-8"))
            except Exception:
                continue
            age = now - s.get("t", 0) / 1000
            if age > 86400 * 2:
                try: os.remove(p)
                except Exception: pass
                continue
            st = s.get("state")
            if (st == "working" and age > 1200) or (st == "asking" and age > 3 * 3600):
                st = "stale"
            s["state"], s["age"] = st, age
            s["title"] = self.titles.get(s.get("id"), "")
            sess.append(s)
            if st == "done" and s["t"] > self.seen_done.get(s["id"], 0):
                if not self.first_scan and age < 30:
                    self.celebrate_until = now + 4.5
                    self.celebrate_label = self.short(s)
                    if self.stats: self.stats.inc("sessions_done")
                self.seen_done[s["id"]] = s["t"]
        if not self.first_scan and self.cfg.get("updates", True):
            for s in sess:
                prev, st = self.prev_states.get(s["id"]), s["state"]
                if prev is None and st == "working" and s["age"] < 10:
                    if self.cfg["playfulness"] >= 2: self.say(self.fmt("started", name=self.short(s)))
                elif prev and prev != st:
                    if st == "done" and s["age"] < 30:
                        if self.away: self.away_done += 1
                        else: self.say(self.fmt("done", name=self.short(s)))
                    elif st == "asking": self.say(self.fmt("asking", name=self.short(s)), prio=True)
                if st == "asking":
                    m = int(s["age"] // 60)
                    if m >= 10 and m // 10 > self.nagged.get(s["id"], 0):
                        self.nagged[s["id"]] = m // 10
                        self.say(self.fmt("waiting", name=self.short(s), m=m))
        self.prev_states = {s["id"]: s["state"] for s in sess}
        self.first_scan = False
        sess.sort(key=lambda s: ({"asking": 0, "working": 1, "done": 2}.get(s["state"], 3), s["age"]))
        self.sessions = sess

    def count(self, st):
        if self.fid:
            return 0
        return sum(1 for s in self.sessions if s["state"] == st)

    # ---------- monitors
    def allowed(self):
        mons = self.mons
        home = str(self.cfg.get("home", "all"))
        if home != "all":
            try: i = int(home) - 1
            except ValueError: i = -1
            if 0 <= i < len(mons):              # a home screen that was unplugged falls back to all screens
                mons = [mons[i]]
        if self.game and self.cfg["game_mode"] == "other_monitor" and self.game_mon:
            mons = [m for m in mons if m != self.game_mon] or [m for m in self.mons if m != self.game_mon]
        return mons or self.mons                    # never empty (one screen with a game on it)

    def mon_at(self, x, pool=None):
        pool = pool or self.mons
        for m in pool:
            if m[0] <= x < m[2]:
                return m
        return min(pool, key=lambda m: min(abs(x - m[0]), abs(x - m[2])))

    def ground(self):
        if self.surface:
            T = self.surface["rect"][1]
            return T if self.surface["kind"] == "perch" else T + self.surface["sink"]
        return self.mon_at(self.x)[3]

    def floor(self):
        return self.mon_at(self.x)[3]

    def feet(self):
        return self.ground() - self.yoff

    def leave_surface(self, fall=True, jump=0.0):
        """Step off a window: keep the same spot on screen, then gravity takes over."""
        if not self.surface:
            return
        was_peek = self.surface["kind"] == "peek"
        fy = self.feet()
        self.surface = None
        self.yoff = max(0.0, self.floor() - fy) if fall else 0.0
        self.vy = jump
        if self.yoff > 0 or jump:
            self.yoff = max(self.yoff, 0.1); self.falling = True
        self.target = self.x
        if was_peek:
            user32.SetWindowPos(self.hwnd, W.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)

    def update_surface(self, now):
        s = self.surface
        if not s:
            return
        if not win_ok(s["hwnd"]):                     # window closed / minimised / maximised -> fall
            self.leave_surface(); return
        rect = win_rect(s["hwnd"])
        L, T, Rr, B = rect
        top_mon = self.mon_at((L + Rr) / 2)
        if s["kind"] == "perch" and (T - self.char["h"] * self.S < top_mon[1] or Rr - L < 200):
            self.leave_surface(); return
        if rect != s["rect"]:                          # window moved: ride along
            self.x += ((L + Rr) / 2) - ((s["rect"][0] + s["rect"][2]) / 2) if (Rr - L) == (s["rect"][2] - s["rect"][0]) else 0
            s["rect"] = rect
        m = self.margin() + 6
        self.x = min(max(self.x, L + m), Rr - m)
        self.target = min(max(self.target, L + m), Rr - m)
        if s["kind"] == "peek":
            goal = s["goal"]
            s["sink"] += max(-6, min(6, goal - s["sink"]))
            if now - s.get("zat", 0) > 0.5:            # stay tucked right behind that window
                s["zat"] = now
                user32.SetWindowPos(self.hwnd, W.HWND(-2), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
                user32.SetWindowPos(self.hwnd, W.HWND(s["hwnd"]), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
            cx, cy = self.cursor
            if s["goal"] > 0 and (abs(cx - self.x) < 140 and abs(cy - T) < 120):
                self.pop_out(now)
            elif now > s["until"] and s["goal"] > 0:
                s["goal"] = self.char["h"] * self.S          # duck back down...
            elif s["goal"] >= self.char["h"] * self.S and s["sink"] >= s["goal"] - 1 and now > s["until"]:
                self.surface = None; self.yoff = 0              # ...and reappear on the taskbar
                user32.SetWindowPos(self.hwnd, W.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
                self.x = self.target
        elif now > s["until"] and not self.react:          # done up here: hop off
            edge = 1 if random.random() < 0.5 else -1
            self.leave_surface(jump=7)
            self.vx = 4 * edge
        self.place()

    def pop_out(self, now):
        """Caught peeking: jump up onto the window it was hiding behind."""
        s = self.surface
        user32.SetWindowPos(self.hwnd, W.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
        s["kind"], s["until"] = "perch", now + random.uniform(15, 35)
        self.yoff, self.vy = 0.1, 9
        self.set_react("say", 1.6, self.line("boo"))

    def pick_window(self, need_room):
        own = {self.hwnd, user32.FindWindowW(None, "Buddy")}
        allowed = self.allowed()
        hs = self.char["h"] * self.S
        out = []
        for h, (L, T, Rr, B) in top_windows(own)[:6]:
            m = self.mon_at((L + Rr) / 2)
            if m not in allowed or not (m[0] <= L + 60 and Rr - 60 <= m[2] + 400):
                continue
            if T - hs - need_room < m[1]:
                continue
            out.append((h, (L, T, Rr, B)))
        return random.choice(out[:3]) if out else None

    def margin(self):
        return self.char["w"] * self.S / 2 + 10

    def place(self):
        gx = int(self.x - self.win_w / 2)
        gy = int(self.ground() - self.win_h - self.yoff)
        if (gx, gy) == getattr(self, "_placed", None):   # nothing moved: skip the window call
            return
        self._placed = (gx, gy)
        if self.hwnd:   # NOSIZE|NOZORDER|NOACTIVATE|NOSENDCHANGING|DEFERERASE|ASYNCWINDOWPOS: move without waiting
            user32.SetWindowPos(self.hwnd, 0, gx, gy, 0, 0, 0x0001 | 0x0004 | 0x0010 | 0x0400 | 0x2000 | 0x4000)
        else:
            self.root.geometry(f"{self.win_w}x{self.win_h}+{gx}+{gy}")

    def path_ok(self, a, b):
        allowed = self.allowed()
        lo, hi = min(a, b), max(a, b)
        return all(m in allowed for m in self.mons if m[0] < hi and m[2] > lo)

    def go_to(self, tx):
        if self.path_ok(self.x, tx):
            self.target = tx
        else:  # can't walk through a forbidden monitor -> pop over
            self.x = self.target = tx
            self.yoff, self.vy = 0.1, 6
            self.place()

    def pick_target(self, far_chance):
        if self.surface:
            L, T, Rr, B = self.surface["rect"]
            mg = self.margin() + 10
            if Rr - L > 2 * mg:
                self.target = random.uniform(L + mg, Rr - mg)
            return
        allowed = self.allowed()
        cur = self.mon_at(self.x, allowed)
        m = random.choice([k for k in allowed if k != cur]) if len(allowed) > 1 and random.random() < far_chance else cur
        mg = self.margin() + 40
        self.go_to(random.uniform(m[0] + mg, m[2] - mg))

    # ---------- reactions
    def set_react(self, kind, secs, text=None):
        now = time.time()
        if (self.react and self.react["kind"] == "remind" and now < self.react["until"]
                and kind != "remind" and not self.dragging):
            return                                      # a reminder stays up until you click it
        self.react = {"kind": kind, "start": now, "until": now + secs, "text": text}
        if kind == "dance" and getattr(self, "stats", None): self.stats.inc("dances")
        if not (self.game or self.hidden):
            snd = SOUND_REACT.get(kind)
            if snd:
                self.sound.play(snd, self.char_key)
            elif text:
                self.sound.talk(text, self.char_key)

    def bond_event(self, ev):
        if self.stats:
            k = {"pet": "pets", "poke": "pokes", "throw": "throws", "sick": "sick", "angry": "angry"}.get(ev)
            if k: self.stats.inc(k)
            if ev == "hard_throw": self.stats.inc("throws"); self.stats.inc("hard_throws")
        if not self.cfg.get("bond", True):
            return
        old, new = self.bond.add(self.char_key, ev)
        if old != new:
            up = BOND_ORDER.index(new) > BOND_ORDER.index(old)
            grew = self.cfg.get("grow", True) and BOND_SIZE[new] != BOND_SIZE[old]
            if grew:
                self.apply_config()                         # new size
            self.say_now(self.line(("grew" if up else "shrank") if grew else ("bond_up" if up else "bond_down")))
            if grew and up and self.yoff == 0:
                self.yoff, self.vy = 0.1, 9

    def bond_level(self):
        return self.bond.level(self.char_key) if self.cfg.get("bond", True) else "neutral"

    def voice(self):
        v = self.char.get("traits", {}).get("voice", {})
        return v.get(self.cfg.get("language", "en")) or v.get("en") or {}

    def line(self, kind):
        opts = self.lines.get(kind) or self.char.get("lines", {}).get(kind) or [""]
        return random.choice(opts).replace("{w}", str(self.count("working")))

    def fmt(self, kind, **kw):
        t = self.line(kind)
        for k, v in kw.items():
            t = t.replace("{" + k + "}", str(v))
        return t

    def say(self, text, prio=False):
        if self.fid:
            return
        if text and text not in [q for q in self.say_q]:
            (self.say_q.insert(0, text) if prio else self.say_q.append(text))
            del self.say_q[6:]

    def short(self, s):
        """Name a session in the buddy's language. Titles/prompts written in another language are never spoken."""
        import re
        generic = self.lines.get("a_session", "a session")
        cands = [s.get("title") or "", re.sub(r"<[^>]*>[^<]*(</[^>]*>)?", " ", s.get("label") or "").strip()]
        lang = self.cfg.get("language", "en")
        n = next((c for c in cands if c and (lang != "en" or looks_english(c))), "")
        if not n:
            f = s.get("folder") or ""
            n = f if f and f.upper() not in GENERIC_FOLDERS else generic
        return self.trim(n, 30)

    @staticmethod
    def trim(n, limit):
        """Shorten on a word boundary, never mid-word (unless it is one giant word)."""
        n = " ".join(n.split())
        if len(n) <= limit:
            return n
        cut = max(n.rfind(c, 0, limit) for c in " -_:/")
        return (n[:cut] if cut >= limit // 2 else n[:limit - 1]).rstrip(" -_:/") + "…"

    def poke(self):
        now = time.time()
        self.last_activity = now
        if self.mood == "sleep":
            self.mood = "idle"
            self.set_react("startle", 1.6, self.line("startle"))
            self.yoff, self.vy = 0.1, 10
            return
        r = self.react["kind"] if self.react else None
        if r in ("angry", "sulk"):                          # still upset: poking keeps it sulking, on the spot
            self.set_react("sulk", 4, self.line("sulk"))
            return
        if self.surface and self.surface["kind"] == "perch":  # first click wobbles, second knocks it off
            if r == "wobble":
                self.leave_surface(fall=True)
                self.throw_power = 0
                self.set_react("fly", 2, self.line("whoa"))
            else:
                self.set_react("wobble", 1.6, self.line("whoa"))
            return
        if r == "remind":                                   # click dismisses a reminder
            self.react = None
            return
        self.pokes = [t for t in self.pokes if now - t < 3] + [now]
        n = len(self.pokes)
        self.bond_event("poke")
        if n >= 5:
            self.pokes = []
            self.set_react("angry", 2.2, self.line("angry"))
            self.bond_event("angry")
            self.run_away()
            return
        if n == 4:
            self.set_react("annoyed", 1.6, self.line("annoyed"))
            if self.yoff == 0: self.yoff, self.vy = 0.1, 4
            return
        walking = self.yoff == 0 and abs(self.target - self.x) > 2 and now >= self.pause_until
        if walking and random.random() < 0.35:
            self.set_react("trip", 1.6, self.line("ow")); return
        pers = self.cfg.get("personality", "curious")
        wts = dict(CLICK.get(pers, CLICK["curious"]))
        lv = self.bond_level()
        if lv in ("friendly", "close"): wts["love"] += 3
        elif lv == "besties": wts["love"] += 5; wts["giggle"] += 2
        elif lv == "wary": wts.update(love=0, dodge=wts["dodge"] + 4, hide=wts["hide"] + 3)
        if int(self.cfg.get("playfulness", 2)) == 0:
            wts.update(flip=0, spin=0, boing=0)
        k = random.choice([k for k, w in wts.items() for _ in range(w)])
        talk = random.random() < SPEAK.get(pers, 0.6)
        busy = self.count("working") and random.random() < 0.5
        if k == "squish":
            self.set_react("poke", 1.6, self.line("poke_busy" if busy else "poke") if talk else None)
            if self.yoff == 0: self.yoff, self.vy = 0.1, 5
        elif k == "boing":
            self.set_react("boing", 1.4, self.line("boing") if talk else None); self.yoff, self.vy = 0.1, 12
        elif k == "flip":
            self.set_react("flip", 1.3, self.line("flip") if talk else None); self.yoff, self.vy = 0.1, 13
        elif k == "dodge":
            d = 1 if self.cursor[0] < self.x else -1
            self.set_react("dodge", 1.0, self.line("dodge") if talk else None)
            self.yoff, self.vy, self.vx, self.falling, self.throw_power = 0.1, 7, 7 * d, True, 0
            self.last_face = d
        elif k == "spin":
            self.set_react("spin", 1.1, self.line("spin") if talk else None)
        elif k == "faint":
            self.set_react("faint", 2.4, self.line("faint"))
        elif k == "love":
            self.set_react("love", 2.4, self.line("pet") if talk else None)
            self.bond_event("love")
        else:   # giggle, blush, hide, bonk
            self.set_react(k, {"giggle": 1.6, "blush": 2.4, "hide": 1.8, "bonk": 1.4}[k], self.line(k) if (talk or k == "blush") else None)

    def say_now(self, text):
        """Short line that rides along with whatever animation is playing."""
        if text and self.react:
            self.react["text"] = text
            self.react["until"] = max(self.react["until"], time.time() + 1.4)
        elif text:
            self.set_react("say", 1.6, text)

    def landed(self, impact):
        p = self.throw_power
        sick = len([t for t in self.throws if time.time() - t < 40]) >= 3
        if p > 12:
            self.friends.landed_near()
        if p > 12 and sick:
            self.throws = []
            self.set_react("sick", 2.8, self.line("sick"))
            self.bond_event("sick")
        elif p > 22:
            self.set_react("dizzy", 2.4, self.line("dizzy"))
        elif p > 12:
            roll = random.random()
            if roll < 0.4:
                self.set_react("nailed", 1.8, self.line("nailed"))
            elif roll < 0.65:
                self.set_react("faceplant", 1.6, None)
            else:
                self.set_react("land", 0.45, self.line("again") if random.random() < 0.5 else None)
        elif impact > 3:
            self.set_react("land", 0.45)

    def catch_window(self, f):
        """Thrown onto a window: land on its top edge instead of falling through it."""
        now = time.time()
        if now - self.win_cache_t > 0.4:
            self.win_cache_t = now
            self.win_cache = top_windows({self.hwnd, user32.FindWindowW(None, "Buddy")})[:8]
        fy = self.floor() - self.yoff
        prev = self.prev_fy
        self.prev_fy = fy
        if prev is None:
            return
        allowed = self.allowed()
        for h, (L, T, Rr, B) in self.win_cache:
            m = self.mon_at((L + Rr) / 2)
            if m not in allowed or T - self.char["h"] * self.S < m[1]:
                continue
            if prev <= T <= fy + 1 and L + self.margin() < self.x < Rr - self.margin():
                self.surface = {"hwnd": h, "kind": "perch", "rect": win_rect(h), "sink": 0,
                                "until": now + random.uniform(20, 50), "nap": False}
                self.yoff, self.vy, self.vx = 0.0, 0.0, 0.0
                self.falling = False
                self.throw_power = 0
                self.set_react("nailed", 1.8, self.line("nice_throw"))
                self.place()
                return

    def sense(self, now):
        """Watches HOW you use the PC (never what you type or copy) and queues things to notice."""
        cx, cy = self.cursor
        self.cur_hist = [h for h in self.cur_hist if now - h[0] < 1.2] + [(now, cx, cy)]
        if now - self.sense_t < 0.3:
            return
        self.sense_t = now
        ev = self.events
        # mouse shake: many big direction flips in a second
        xs = [h[1] for h in self.cur_hist]
        flips, last_d = 0, 0
        for a, b in zip(xs, xs[1:]):
            if abs(b - a) > 25:
                d = 1 if b > a else -1
                if last_d and d != last_d: flips += 1
                last_d = d
        if flips >= 5: ev.append("shake")
        # cursor rushing at the buddy
        if len(self.cur_hist) > 3:
            t0, x0, y0 = self.cur_hist[-4]
            dist0, dist1 = math.hypot(x0 - self.x, y0 - self.feet()), math.hypot(cx - self.x, cy - self.feet())
            if dist1 < 160 and dist0 - dist1 > 250 and now - t0 < 0.3: ev.append("rush")
        # typing: input keeps happening while the cursor stays still (key contents are never read)
        tick = input_tick()
        moved = len(self.cur_hist) > 1 and math.hypot(cx - self.cur_hist[0][1], cy - self.cur_hist[0][2]) > 4
        if tick != self.last_in and not moved:
            self.typing_ticks += 1
            if self.typing_since is None: self.typing_since = now
        elif moved or now - (self.typing_last or now) > 3:
            self.typing_since, self.typing_ticks = None, 0
        if tick != self.last_in: self.typing_last = now
        self.last_in = tick
        if self.typing_since and self.typing_ticks >= 8:
            span = now - self.typing_since
            if span > 60: ev.append("typing_long")
            elif span > 5: ev.append("typing")
        if now - self.sense_slow_t < 1.0:
            return self.notice(now)
        self.sense_slow_t = now
        h, app = foreground_app()
        if app != self.fg_app:
            self.fg_app, self.fg_since = app, now
        elif app and app != "self" and app != self.fg_said and now - self.fg_since > 1.5:
            self.fg_said = app
            ev.append(("app", app))
        wins = {w for w, _ in top_windows({self.hwnd})}
        if self.known_wins is not None and wins - self.known_wins:
            ev.append("newwin")
        self.known_wins = wins
        clip = clipboard_state()
        if clip[0] != self.clip[0]:
            ev.append("shot" if clip[1] else "copy")
        self.clip = clip
        caps = bool(user32.GetKeyState(0x14) & 1)
        if caps and not self.caps: ev.append("caps")
        self.caps = caps
        hr = time.localtime().tm_hour
        if user_idle_secs() < 5:
            if 1 <= hr < 5: ev.append("late")
            elif 6 <= hr < 11: ev.append("morning")
        self.notice(now)

    def notice(self, now):
        """Picks at most one thing to react to, depending on personality + playfulness."""
        evs, self.events = self.events, []
        pl = int(self.cfg.get("playfulness", 2))
        if (not evs or pl == 0 or not self.cfg["reactions"] or self.game or self.hidden or self.dragging or self.falling
                or self.surface and self.surface["kind"] == "peek" or self.mood in ("sleep", "alert", "gamewait")):
            return
        if self.react and self.react["kind"] not in ("look",):
            return
        if self.mon_at(self.cursor[0]) != self.mon_at(self.x):      # only when you are on its screen
            return
        if now < self.notice_next:
            return
        pers = self.cfg.get("personality", "curious")
        chance = NOTICE.get(pers, NOTICE["curious"])
        for e in evs:
            kind, arg = (e if isinstance(e, tuple) else (e, None))
            key = kind + (":" + arg if arg else "")
            if now < self.notice_cd.get(kind, 0) or now < self.notice_cd.get(key, 0):
                continue
            self.notice_cd[kind] = now + NOTICE_CD[kind]
            if arg: self.notice_cd[key] = now + 600
            if random.random() > chance.get(kind, 0.5):
                continue
            self.notice_next = now + NOTICE_GAP.get(pl, 35) * NOTICE_PERS.get(pers, 1) * random.uniform(0.7, 1.3)
            self.react_to(kind, arg, pers)
            return

    def react_to(self, kind, arg, pers):
        talk = random.random() < SPEAK.get(pers, 0.6) or kind in ("caps", "late", "morning", "app")
        L = lambda k: self.line(k) if talk else None
        if kind == "typing":
            self.set_react("mimic", 3.5, L("typing"))
        elif kind == "typing_long":
            self.set_react("dance", 3.2, self.line("typing_long"))
        elif kind == "shake":
            if self.stats: self.stats.inc("shakes")
            self.set_react("dizzy", 2.2, L("shake"))
        elif kind == "rush":
            if pers == "shy" or self.bond_level() == "wary": self.set_react("hide", 1.6, None)
            else:
                self.set_react("startle", 1.2, None)
                if self.yoff == 0: self.yoff, self.vy = 0.1, 7
        elif kind == "app":
            k = "app_edit" if arg in EDIT_APPS else ("app_chat" if arg in CHAT_APPS else "app")
            self.set_react("look", 2.8, self.line(k).replace("{app}", arg))
        elif kind == "newwin":
            self.set_react("startle" if pers == "shy" else "look", 2.2, L("newwin"))
        elif kind == "copy":
            self.set_react("copy", 1.6, L("copy"))
        elif kind == "shot":
            if self.stats: self.stats.inc("screenshots")
            self.set_react("cheese", 2.2, self.line("shot"))
        elif kind == "caps":
            self.set_react("shout", 2.2, self.line("caps"))
        elif kind == "late":
            self.set_react("yawn", 3.0, self.line("late"))
        elif kind == "morning":
            self.set_react("wave", 3.0, self.line("morning"))

    def world_tick(self, now):
        """Once a second: exports, reminders, weather/outfits, bond bookkeeping."""
        if self.stats:
            w = getattr(self.weather, "state", None) or {}
            lv = self.bond_level()
            if lv == "besties": self.stats.flag("besties")
            self.stats.minute(now, user_idle_secs() < 60, self.fg_app, self.char_key, w.get("kind"),
                              len(self.cfg.get("friends") or []), {self.char_key: lv})
            for aid in achieve.check(self.stats):
                self.unlocked(aid)
            if getattr(self, "diary_key", None) is None:
                self.diary_key = self.stats.key
            elif self.diary_key != self.stats.key:          # a new day: yesterday's page is written
                old = self.stats.get_day(self.diary_key)
                self.diary_key = self.stats.key
                if old.get("active_min", 0) >= 5 and self.cfg.get("greetings", True):
                    self.say(self.line("diary_ready"))
        if self.watch:
            for kind, name in self.watch.pop():
                t = self.trim(name, 28)
                self.say(self.fmt("export_done" if kind == "export" else "proc_done", name=t), prio=True)
                self.celebrate_until, self.celebrate_label = now + 4.5, t
                if not (self.game or self.hidden): self.sound.play("done")
                if self.stats and kind == "export": self.stats.inc("exports")
        if self.fid == 0 and now - self.remind_t > 1:
            self.remind_t = now
            due = [r for r in load_reminders() if r["at"] <= now]
            if due and not self.game and not self.hidden:
                save_reminders([r for r in load_reminders() if r["at"] > now])
                r = due[0]
                self.fire_reminder(r.get("text") or "")
        if now - self.look_t > 30:
            self.look_t = now
            w = self.weather.update(self.cfg)
            self.look = world.look(self.cfg, w)
            kind = w and w.get("kind")
            if w and kind != self.last_weather and self.last_weather is not None:
                key = {"rain": "rain", "storm": "rain", "snow": "snow"}.get(kind)
                if key: self.say(self.line(key))
            self.last_weather = kind if w else None
            if w and w.get("temp") is not None:
                day = time.strftime("%Y-%m-%d")
                for key, cond in (("cold", w["temp"] <= 3), ("hot", w["temp"] >= 30)):
                    if cond and self.said_today.get(key) != day:
                        self.said_today[key] = day; self.say(self.line(key))
            if self.look.get("birthday") and self.said_today.get("bday") != time.strftime("%Y-%m-%d"):
                self.said_today["bday"] = time.strftime("%Y-%m-%d")
                self.say(self.line("birthday"), prio=True)
        if now - self.bond_t > 60:
            self.bond_t = now
            if self.cfg.get("bond", True):
                before = self.bond.level(self.char_key)
                self.bond.tick(self.char_key)
                if BOND_SIZE[self.bond.level(self.char_key)] != BOND_SIZE[before]:
                    self.apply_config()

    def fire_reminder(self, text):
        self.say_q = [q for q in self.say_q]
        m = self.mon_at(self.cursor[0])
        if m in self.allowed() and not self.surface:
            mg = self.margin() + 60
            self.go_to(min(max(self.cursor[0], m[0] + mg), m[2] - mg))
        self.set_react("remind", 20, "! " + (text or self.line("reminder")))
        if self.stats: self.stats.inc("reminders")
        self.sound.play("reminder", force=False)
        if self.yoff == 0: self.yoff, self.vy = 0.1, 9

    def summary(self):
        a, w, d = self.count("asking"), self.count("working"), self.count("done")
        if not (a or w or d):
            return self.line("summary_none")
        t = self.fmt("summary", a=a, w=w, d=d)
        names = [self.short(s) for s in self.sessions if s["state"] == "asking"][:2]
        return t + (": " + ", ".join(names) if names else "")

    def run_away(self):
        """Angry: storm off a little way from the cursor, but always stay on this screen."""
        m = self.mon_at(self.x)
        d = 1 if self.x >= self.cursor[0] else -1
        mg = self.margin() + 20
        tx = self.x + d * random.uniform(220, 420)
        if not (m[0] + mg < tx < m[2] - mg):
            tx = self.x - d * random.uniform(220, 420)
        self.target = min(max(tx, m[0] + mg), m[2] - mg)
        self.flee_until = time.time() + 2.2

    def after_react(self, kind):
        """Chains: angry -> sulk (back turned) -> forgives. faint/faceplant -> 'I'm ok'."""
        if kind == "angry":
            self.set_react("sulk", 4, self.line("sulk"))
        elif kind == "sulk":
            self.set_react("say", 2, self.line("forgive"))
        elif kind in ("faint", "faceplant"):
            self.set_react("say", 1.8, self.line("im_ok"))
            if self.yoff == 0: self.yoff, self.vy = 0.1, 6

    def watch_cursor(self, now, dt):
        """stare / pet detection from the cursor position (no clicks needed)."""
        cx, cy = cursor_pos()
        self.cursor = (cx, cy)
        if not self.cfg["reactions"] or self.dragging or self.mood == "gamewait":
            self.hover_t = 0; return
        w, h = self.char["w"] * self.S, self.char["h"] * self.S
        feet = self.ground() - self.yoff
        near = abs(cx - self.x) < w / 2 + 12 and feet - h - 12 < cy < feet + 4
        if not near:
            self.hover_t, self.hover_stage, self.flips, self.last_cx = 0, 0, [], None
            return
        if self.last_cx is not None and abs(cx - self.last_cx) > 3:
            d = 1 if cx > self.last_cx else -1
            if self.last_dir and d != self.last_dir:
                self.flips = [t for t in self.flips if now - t < 1.5] + [now]
            self.last_dir = d
            self.hover_t = 0
        else:
            self.hover_t += dt
        self.last_cx = cx
        if len(self.flips) >= 4:
            self.flips = []
            self.last_activity = now
            self.set_react("pet", 2.6, self.line("pet"))
            self.bond_event("pet")
        elif self.hover_t > (1.5 if self.cfg.get("personality") == "shy" else 3) and self.hover_stage == 0:
            self.hover_stage = 1
            self.set_react("shy", 3.5, self.line("shy"))
        elif self.hover_t > 8 and self.hover_stage == 1:
            self.hover_stage = 2
            self.set_react("wave", 3.0, self.line("wave"))

    # ---------- mouse
    def on_press(self, e):
        if self.surface and self.surface["kind"] == "peek":
            self.pop_out(time.time())
            self.skip_release, self.dragging, self.drag_moved = True, False, False
            return
        if self.react and self.react["kind"] == "remind":
            self.react = None                           # grabbing it also dismisses a reminder
        self.leave_surface(fall=True)
        self.falling = False
        self.dragging, self.drag_moved = True, False
        self.press_xy = (e.x_root, e.y_root)
        self.grab_dx = e.x_root - self.x
        self.grab_dy = e.y_root - (self.ground() - self.yoff)
        self.drag_hist = []

    def on_drag(self, e):
        if abs(e.x_root - self.press_xy[0]) + abs(e.y_root - self.press_xy[1]) > 5:
            self.drag_moved = True
        if self.drag_moved:
            self.x = e.x_root - self.grab_dx
            self.yoff = max(0, self.ground() - (e.y_root - self.grab_dy))
            t = time.time()
            self.drag_hist = [h for h in self.drag_hist if t - h[0] < 0.15] + [(t, e.x_root, e.y_root)]
            self.place()

    def on_release(self, e):
        if self.skip_release:
            self.skip_release = False
            return
        self.dragging = False
        self.last_activity = time.time()
        if not self.drag_moved:
            if self.cfg["reactions"]:
                self.poke()
            return
        self.falling = True
        self.vy = self.vx = 0
        t = time.time()
        h = [p for p in self.drag_hist if t - p[0] < 0.09]       # only the flick right before letting go
        if len(h) >= 2 and h[-1][0] - h[0][0] > 0.008:
            dt = h[-1][0] - h[0][0]
            self.vx = max(-70, min(70, (h[-1][1] - h[0][1]) / dt * 0.033))
            self.vy = max(-30, min(40, -(h[-1][2] - h[0][2]) / dt * 0.033))
        self.throw_power = math.hypot(self.vx, self.vy)
        if self.vx: self.last_face = 1 if self.vx > 0 else -1
        self.react = None
        if self.throw_power > 12 and self.cfg["reactions"]:
            self.throws = [t for t in self.throws if time.time() - t < 40] + [time.time()]
            self.bond_event("hard_throw" if self.throw_power > 22 else "throw")
            if random.random() < 0.7:
                self.set_react("fly", 4, self.line("wheee"))
        self.prev_fy = None
        self.target = self.x

    def toggle_info(self):
        self.info_until = 0 if self.info_until > time.time() else time.time() + 8

    def nap(self, secs):
        self.nap_until = time.time() + secs

    def tray_action(self, act):
        if act == "panel": self.open_panel()
        elif act == "come": self.nap_until = 0; self.come_here()
        elif act == "summary": self.nap_until = 0; self.set_react("say", 5, self.summary())
        elif act == "sound": self.toggle_sound()
        elif act == "nap": self.nap(0 if self.nap_until > time.time() else 3600)
        elif act == "quit": self.quit()

    def quit(self):
        try: self.tray and self.tray.stop()
        except Exception: pass
        try: self.gw and self.gw.stdin.close()
        except Exception: pass
        try: self.bond.save(force=True)
        except Exception: pass
        try:
            self.stats and self.stats.save(force=True); self.clear_items()
        except Exception: pass
        self.root.destroy()

    # ---------- brain
    def decide(self, now):
        asking, working = self.count("asking"), self.count("working")
        if asking or working:
            self.last_activity = now
        if self.game:
            self.mood = "gamewait"
            return
        if asking:
            self.mood = "alert"
            cx, _ = self.cursor
            if self.surface and self.cfg["alert_runs_to_cursor"]:
                self.leave_surface(jump=8)
            if self.cfg["alert_runs_to_cursor"] and not self.surface:
                m = self.mon_at(cx)
                if m in self.allowed():
                    mg = self.margin() + 60
                    tx = min(max(cx, m[0] + mg), m[2] - mg)
                    if abs(tx - self.target) > 40 or abs(tx - self.x) > 40:
                        self.go_to(tx)
        elif now < self.celebrate_until:
            self.mood = "happy"
        elif working:
            self.mood = "busy"
        elif now - self.last_activity > self.cfg["sleep_after_min"] * 60 * PERS_SLEEP.get(self.cfg.get("personality"), 1) * (0.5 if self.look and self.look.get("sleepy") else 1):
            self.mood = "sleep"
        else:
            self.mood = "idle"

    def physics(self, now, f):
        if self.dragging:
            return True
        moving = False
        if self.plan and not self.surface and self.yoff == 0 and abs(self.target - self.x) < 6 and not self.falling:
            h = self.plan["hwnd"]
            if win_ok(h):
                L, T, Rr, B = win_rect(h)
                H = self.floor() - T
                if 30 < H < 1150 and L + self.margin() < self.x < Rr - self.margin():
                    self.vy, self.yoff, self.pending = math.sqrt(2 * 1.1 * (H + 40)), 0.1, h
                    self.set_react("say", 1.2, self.line("hup"))
            self.plan = None
        if self.falling or self.yoff > 0:
            self.vy -= 1.1 * f
            self.yoff += self.vy * f
            if self.pending and self.vy < 0 and not self.surface:
                h = self.pending
                if win_ok(h):
                    L, T, Rr, B = win_rect(h)
                    fy = self.floor() - self.yoff
                    if fy <= T and L + self.margin() * 0.5 < self.x < Rr - self.margin() * 0.5:
                        self.surface = {"hwnd": h, "kind": "perch", "rect": (L, T, Rr, B), "sink": 0,
                                        "until": time.time() + self.plan_secs, "nap": self.plan_nap}
                        self.yoff, self.pending = T - fy, None
                else:
                    self.pending = None
            if self.falling and not self.surface and not self.pending and self.vy < 0 and self.cfg.get("windows", True):
                self.catch_window(f)
            ceil = self.ground() - self.mon_at(self.x)[1] - self.char["h"] * self.S      # top of the screen
            if self.pending: ceil = 10 ** 6
            if self.yoff > ceil and self.vy > 0:
                self.yoff, self.vy = ceil, -self.vy * 0.4
                if self.falling and self.cfg["reactions"]:
                    self.set_react("ceil", 0.25)
                    if random.random() < 0.4: self.say_now(self.line("bonk_ceil"))
            if self.yoff <= 0:
                impact = -self.vy
                self.yoff = 0
                self.pending = None
                if self.falling and impact > 6:
                    self.vy, self.yoff = impact * 0.45, 0.1                            # bounce
                    if self.cfg["reactions"]: self.set_react("land", 0.3)
                else:
                    self.vy = 0
                    if self.falling and self.cfg["reactions"]:
                        self.landed(impact)
                    self.falling = False
                    self.throw_power = 0
            moving = True
        if abs(self.vx) > 0.2:
            self.x += self.vx * f
            self.vx *= (0.99 if self.yoff > 0 else 0.82) ** f
            allowed = self.allowed()
            lo = min(m[0] for m in allowed) + self.margin()
            hi = max(m[2] for m in allowed) - self.margin()
            if self.x < lo or self.x > hi:
                self.x = min(max(self.x, lo), hi)
                if abs(self.vx) > 6 and self.cfg["reactions"]:
                    self.set_react("wall", 0.25)
                    if abs(self.vx) > 18 and random.random() < 0.5: self.say_now(self.line("bonk_wall"))
                self.vx = -self.vx * 0.6
                self.last_face = 1 if self.vx > 0 else -1
            self.target = self.x
            moving = True
        else:
            self.vx = 0
        if self.falling:
            return moving
        r = self.react["kind"] if self.react else None
        ft = self.friends.target(now) if not self.falling and self.yoff == 0 or self.friends.tag else None
        tag_speed = None
        if ft and self.mood not in ("alert", "gamewait", "sleep"):
            self.target, tag_speed = ft
        if r in STILL and not tag_speed and not (r in ("angry",) and now < self.flee_until):
            if r == "angry" and self.yoff == 0 and int(now * 4) % 2:
                self.yoff, self.vy = 0.1, 4                         # stomping
            if r == "dance" and self.yoff == 0 and int(now * 3) % 2:
                self.yoff, self.vy = 0.1, 6
            if r == "remind" and self.yoff == 0 and int(now * 2) % 3 == 0:
                self.yoff, self.vy = 0.1, 7
            return moving
        if r == "chase":
            cx = self.cursor[0]
            if self.mon_at(cx) in self.allowed(): self.target = cx
            if abs(self.target - self.x) < 12:
                self.set_react("say", 1.8, self.line("gotcha")); self.yoff, self.vy = 0.1, 7

        if tag_speed:
            speed = tag_speed * self.cfg["speed"]
        elif r == "chase":
            speed = 7
        elif now < self.flee_until and self.mood not in ("alert", "gamewait"):
            if abs(self.target - self.x) < 20:
                if self.react and self.react["kind"] in ("angry", "sulk"):
                    self.flee_until = 0
                else:
                    self.pick_target(0.0)
            speed = 10
        else:
            speed = {"alert": 9, "busy": 3.2, "idle": 1.4}.get(self.mood, 0) * self.cfg["speed"] * PERS_SPEED.get(self.cfg.get("personality"), 1) * self.char.get("traits", {}).get("speed", 1)
            if self.plan and self.mood in ("idle", "busy"):
                speed = max(speed, 3.4 * self.cfg["speed"])
            if self.surface and self.surface["kind"] == "peek":
                speed = 0
        speed *= f
        d = self.target - self.x
        if speed and abs(d) > speed and now >= self.pause_until:
            self.x += speed if d > 0 else -speed
            self.facing = self.last_face = 1 if d > 0 else -1
            self.step += speed / 6
            moving = True
            if self.char.get("traits", {}).get("move") == "hop" and self.yoff == 0 and not self.surface:
                self.yoff, self.vy = 0.1, 4.5
        elif self.mood in ("idle", "busy") and now >= self.pause_until and not self.plan and not self.stay:
            self.facing = 0
            lo, hi = (1, 3) if self.mood == "busy" else (3, 10)
            self.pause_until = now + random.uniform(lo, hi)
            self.pick_target(0.35 if self.mood == "busy" else 0.15)
        if self.yoff == 0 and (self.mood == "happy" or (self.mood == "alert" and abs(d) <= max(speed, 1))):
            self.yoff, self.vy = 0.1, (9 if self.mood == "alert" else 7)
            moving = True
        return moving

    # ---------- drawing
    def wrap(self, text, maxw):
        """Wrap on whole words by real pixel width. CJK text (no spaces) may break between characters."""
        import tkinter.font as tkf
        if not hasattr(self, "_font"):
            self._font = tkf.Font(family=FONT[0], size=FONT[1], weight=FONT[2])
        m = self._font.measure
        def cjk(c): return "\u2e80" <= c <= "\u9fff" or "\uac00" <= c <= "\ud7af" or "\uff00" <= c <= "\uffef"
        toks = []
        for w in text.split(" "):
            if any(cjk(c) for c in w):
                toks += list(w)
                toks.append(None)                      # marks a real space after this word
            else:
                toks += [w, None]
        lines, cur = [], ""
        prev_space = False
        for t in toks:
            if t is None:
                prev_space = True; continue
            sep = " " if (prev_space and cur) else ""
            prev_space = False
            if m(cur + sep + t) <= maxw or not cur:
                cur = cur + sep + t
            else:
                lines.append(cur); cur = t
            while m(cur) > maxw and len(cur) > 1:      # one giant word: only case where a word is split
                k = len(cur)
                while k > 1 and m(cur[:k] + "-") > maxw: k -= 1
                lines.append(cur[:k] + "-"); cur = cur[k:]
        if cur: lines.append(cur)
        return lines or [""]

    def bubble(self, lines, fg, bg, bottom):
        cx = self.win_w / 2
        maxw = self.win_w - 40
        if len(lines) == 1:
            lines = self.wrap(lines[0], maxw)
        tid = self.cv.create_text(cx, bottom, text="\n".join(lines), fill=fg, font=FONT, anchor="s", justify="left")
        x0, y0, x1, y1 = self.cv.bbox(tid)
        x0, y0, x1, y1 = x0 - 8, y0 - 5, x1 + 8, y1 + 5
        self.cv.create_rectangle(x0, y0, x1, y1, fill=bg, outline=INK, width=2)
        self.cv.create_polygon(cx - 6, y1, cx + 6, y1, cx, y1 + 7, fill=bg, outline=INK, width=2)
        self.cv.create_rectangle(cx - 5, y1 - 2, cx + 5, y1 + 1, fill=bg, outline=bg)
        self.cv.tag_raise(tid)

    def pose_rows(self, name):
        poses = self.char["poses"]
        while name not in poses:
            name = FALLBACK.get(name, "stand")
        return poses[name]

    def render(self, now):
        r = self.react["kind"] if self.react else None
        rt = (now - self.react["start"]) if self.react else 0
        walking = (not self.dragging and self.yoff == 0 and abs(self.target - self.x) > 2
                   and now >= self.pause_until and r not in ("angry", "pet", "shy", "wave"))
        ph = int(self.step) % 2
        pose, eyes, tint, sx, sy = "stand", "open", None, 1.0, 1.0
        look_dx, look_dy = self.facing, 0

        if self.dragging and self.drag_moved:
            pose, eyes = ("dangle_a" if int(now * 8) % 2 else "dangle_b"), "wide"
        elif self.falling and self.yoff > 0 and r not in ("land", "ceil", "wall"):
            pose, eyes = ("dangle_a" if int(now * 12) % 2 else "dangle_b"), "wide"
        elif r == "dizzy":
            pose, eyes = "stand", ("closed" if int(now * 6) % 2 else "wide")
        elif r == "sick":
            pose, eyes, tint = "sit", ("closed" if int(now * 3) % 2 else "open"), GREEN_SICK
        elif r in ("boing", "fly"):
            pose, eyes = ("arms_up" if int(now * 8) % 2 else "dangle_a"), "wide"
        elif r == "flip":
            pose, eyes = "arms_up", "happy"
        elif r == "giggle":
            pose, eyes = ("arms_up" if int(now * 10) % 2 else "stand"), "happy"
        elif r == "blush":
            pose, eyes = "sit", "happy"
        elif r in ("faint", "faceplant"):
            pose, eyes = "stand", "closed"
        elif r == "hide":
            pose, eyes = "sit", "wide"
        elif r == "bonk":
            pose, eyes = "stand", "closed"
        elif r in ("love", "cheese", "nailed", "copy"):
            pose, eyes = ("arms_up" if (r != "love" or int(now * 6) % 2) else "stand"), "happy"
        elif r == "annoyed":
            pose, eyes, tint = "stand", "open", "#E8835A" if self.char["palette"]["B"] != "#E8835A" else None
        elif r == "sulk":
            pose, eyes = "sit", "closed"
        elif r == "wobble":
            pose, eyes = ("arms_up" if int(now * 7) % 2 else "stand"), "wide"
        elif r == "spin":
            pose = "arms_up"
        elif r == "mimic":
            pose = "type_a" if int(now * 9) % 2 else "type_b"
        elif r == "shout":
            pose, eyes = "arms_up", "wide"
        elif r == "remind":
            pose, eyes = ("wave_a" if int(now * 4) % 2 else "arms_up"), "wide"
        elif r == "dodge":
            pose, eyes = "arms_up", "wide"
        elif r == "angry":
            pose, eyes, tint = "arms_up", "open", RED
        elif r == "pet":
            pose, eyes = ("arms_up" if int(now * 6) % 2 else "stand"), "happy"
        elif r == "eat":
            pose, eyes = ("sit" if int(now * 7) % 2 else "stand"), "happy"
        elif r == "shy":
            pose = "sit"
        elif r == "wave":
            pose = "wave_a" if int(now * 4) % 2 else "wave_b"
        elif r == "startle":
            pose, eyes = "arms_up", "wide"
        elif r == "dance":
            pose, eyes = ("arms_up" if int(now * 5) % 2 else "wave_a"), "happy"
        elif r == "yawn":
            pose, eyes = "arms_up", "closed"
        elif r == "sing":
            pose, eyes = ("type_a" if int(now * 3) % 2 else "type_b"), "happy"
        elif r == "trip":
            pose, eyes = "sit", "closed"
        elif r == "look":
            pass
        elif r in ("say", "joke"):
            pose = "stand"
        elif r == "chase":
            pose, eyes = ("walk_a" if ph else "walk_b"), "wide"
        elif walking:
            pose = "walk_a" if ph else "walk_b"
        elif self.mood == "alert":
            pose, eyes = "arms_up", "wide"
        elif self.mood == "happy":
            pose, eyes = ("arms_up" if int(now * 6) % 2 else "stand"), "happy"
        elif self.mood == "busy":
            pose = "type_a" if int(now * 7) % 2 else "type_b"
        elif self.mood in ("sleep",) or (self.surface and self.surface.get("nap") and not walking):
            pose, eyes = "sit", "closed"
        elif self.mood == "gamewait":
            pose = "sit"
        if r == "trip" and rt < 0.45:
            r_sq = "land"
        else:
            r_sq = r
        if r_sq in ("wall", "ceil"):
            k = math.sin(math.pi * min(rt / 0.25, 1))
            sx, sy = (1 - 0.3 * k, 1 + 0.2 * k) if r_sq == "wall" else (1 + 0.2 * k, 1 - 0.3 * k)
            eyes = "closed"
        if r_sq in ("poke", "land"):
            k = math.sin(math.pi * min(rt / (0.35 if r_sq == "poke" else 0.45), 1))
            sx, sy = 1 + 0.25 * k, 1 - 0.35 * k
            if r == "poke":
                eyes = "closed" if rt < 0.3 else "open"

        flip = jitter = 0
        move = self.char.get("traits", {}).get("move")
        hover = 0
        if move == "float" and not self.dragging and r not in ("faint", "faceplant", "sulk"):
            hover = self.S * (1.2 + math.sin(now * 3))
        if walking and not r:
            if move == "waddle": jitter = round((1 if ph else -1) * self.S * 0.35)
            elif move in ("stomp", "march"): sy = 0.93 if ph else 1.0
            elif move == "slide": pose, sx, sy = "stand", 1.08, 0.94
            elif move == "wiggle": sx = 1.05 if ph else 0.95
        blush = r in ("blush", "love") or (r == "hide" and self.cfg.get("personality") == "shy")
        if r == "flip" and self.yoff > 0 and rt < 0.75:
            flip = 1
        if r in ("faint", "faceplant"):
            flip = 1
            k = math.sin(math.pi * min(rt / 0.3, 1))
            sx, sy = 1 + 0.15 * k, 1 - 0.2 * k
        if r in ("giggle", "wobble", "shout", "annoyed"):
            jitter = round(math.sin(now * 40) * self.S * 0.4)
        if r == "spin":
            sx = max(0.15, abs(math.cos(rt * 14)))
        if r == "hide":
            sx, sy = 1.15, 0.55
        if r == "bonk":
            k = math.sin(math.pi * min(rt / 0.4, 1))
            sx, sy = 1 + 0.3 * k, 1 - 0.4 * k

        if r == "look":
            look_dx = -1 if math.sin(rt * 3) < 0 else 1
        elif r in ("sulk", "blush"):
            look_dx = -1 if self.cursor[0] > self.x else 1
        elif r == "dizzy":
            look_dx = -1 if math.sin(rt * 9) < 0 else 1
        elif self.cfg["eyes_follow"] and eyes in ("open", "wide") and not self.dragging:
            cx, cy = self.cursor
            dist = math.hypot(cx - self.x, cy - self.ground())
            if dist < 900:
                look_dx = max(-1, min(1, round((cx - self.x) / 120)))
                look_dy = -1 if cy < self.ground() - self.yoff - self.char["h"] * self.S - 60 else 0
        if self.friends.tag and walking:
            eyes = "wide"
        if eyes == "open" and self.look and self.look.get("sleepy") and int(now * 10) % 19 == 0:
            eyes = "closed"
        if eyes == "open" and self.mood not in ("sleep",) and int(now * 10) % 53 == 0:
            eyes = "closed"

        info = now < self.info_until
        zz = int(now * 2) % 3 if self.mood == "sleep" else -1
        hearts = int(rt * 5) if r in ("pet", "sing", "love") else -1
        mirror = self.char.get("faces") == "right" and self.last_face < 0
        if r == "spin" and math.cos(rt * 14) < 0:
            mirror = not mirror
        if r == "sulk":   # back turned on you
            mirror = self.char.get("faces") == "right" and self.cursor[0] > self.x
        lk = self.look if (self.look and not flip and r not in ("faint", "faceplant")) else None
        lk_sig = (lk.get("hat"), lk.get("glasses"), lk.get("scarf"), lk.get("umbrella"),
                  int(now * 12) if lk.get("particles") else 0) if lk else None
        sig = (lk_sig, mirror, pose, eyes, tint, round(sx, 2), round(sy, 2), look_dx, look_dy, self.mood, info, zz, hearts, flip, jitter, blush, round(hover),
               self.react and self.react.get("text"),
               r, self.count("asking"), self.count("working"), len(self.sessions))
        if sig == self.last_sig:
            return
        self.last_sig = sig

        cv, S, ch = self.cv, self.S, self.char
        cv.delete("all")
        p = self.pose_rows(pose)
        rows, edy = p["rows"], p.get("eye_dy", 0)
        if mirror:
            rows = [row[::-1] for row in rows]
        if flip:
            rows = rows[::-1]
        pw, phh = S * sx, S * sy
        gw, gh = ch["w"], ch["h"]
        ox = self.win_w / 2 - gw * pw / 2 + jitter
        oy = self.win_h - gh * phh - hover
        pal = ch["palette"]
        def px(c, rr, col):
            x0, y0 = ox + c * pw, oy + rr * phh
            cv.create_rectangle(x0, y0, x0 + pw, y0 + phh, fill=col, outline=col)
        for rr, row in enumerate(rows):                  # one rectangle per run of same-coloured pixels
            c, n = 0, len(row)
            while c < n:
                k = row[c]
                if k == ".":
                    c += 1; continue
                col = tint if (tint and k == "B") else pal.get(k, pal["B"])
                e = c + 1
                while e < n and row[e] != "." and (tint if (tint and row[e] == "B") else pal.get(row[e], pal["B"])) == col:
                    e += 1
                x0, y0 = ox + c * pw, oy + rr * phh
                cv.create_rectangle(x0, y0, x0 + (e - c) * pw, y0 + phh, fill=col, outline=col)
                c = e
        eh, ecol = ch.get("eye_h", 2), pal.get("E", INK)
        eye_cells = []
        for ex, ey in ch["eyes"]:
            if mirror:
                ex = ch["w"] - 1 - ex
            ex, ey = ex + look_dx, ey + edy + look_dy
            cells = {"open": range(eh), "wide": range(-1, eh), "closed": [eh - 1], "happy": [0]}[eyes]
            for i in cells:
                px(ex, (gh - 1 - (ey + i)) if flip else ey + i, ecol)
            eye_cells.append((ex, ey))
            if blush:
                bx, by = ex + (-1 if ex < gw / 2 else 1), ey + eh
                if flip: by = gh - 1 - by
                if 0 <= by < gh and 0 <= bx < gw and rows[by][bx] != ".":
                    px(bx, by, BLUSH)

        if lk:
            try:
                world.draw(cv, rows, ox, oy, pw, phh, eye_cells, -1 if mirror else 1, lk, now, self.win_w)
            except Exception:
                pass
        top = oy - 12 - (4 * S if lk and lk.get("hat") else 0) - (6 * S if lk and lk.get("umbrella") else 0)
        a, w = self.count("asking"), self.count("working")
        text = self.react["text"] if (self.react and self.react.get("text")) else None
        if info:
            icon = {"asking": "!", "working": "*", "done": "v", "stale": "-"}
            st = self.lines.get("states") or {}
            rows_ = [f"{icon.get(s['state'], '-')} {self.trim(st.get(s['state'], s['state']), 9):<9} {self.trim(self.short(s), 26)}"
                     for s in self.sessions[:7]] or [self.lines.get("b_none", "no Claude sessions yet")]
            self.bubble(rows_, "#FFFFFF", INK, top)
        elif self.mood == "gamewait":
            if a:
                self.bubble([f"! {a}"], "#FFFFFF", RED, top)
        elif text:
            bg = RED if r in ("angry", "remind") else ("#FFD1E8" if r == "pet" else ("#FFF4C2" if r == "joke" else "#FFFFFF"))
            self.bubble([text], INK if r not in ("angry", "remind") else "#FFFFFF", bg, top)
        elif self.mood == "alert":
            self.bubble([self.fmt("b_need1" if a == 1 else "b_need", n=a)], "#FFFFFF", RED, top)
        elif self.mood == "happy" and self.cfg["bubbles"]:
            self.bubble([self.fmt("b_done", name=self.celebrate_label)], INK, GREEN, top)
        elif self.mood == "busy" and self.cfg["bubbles"]:
            self.bubble([self.fmt("b_working", n=w)], "#FFFFFF", INK, top)
        if self.mood == "sleep" and not info:
            for i in range(zz + 1):
                cv.create_text(self.win_w / 2 + gw * S / 2 + i * 10, oy - 6 - i * 12, text="z", fill="#9AA0A6",
                               font=("Consolas", 10 + i * 2, "bold"))
        if r == "sing":
            for i in range(2):
                yy = oy - 10 - ((hearts * 6 + i * 22) % 50)
                cv.create_text(self.win_w / 2 + gw * S / 2 + i * 14, yy, text="\u266a", fill=INK, font=("Segoe UI Symbol", 13, "bold"))
        if r in ("pet", "love"):
            for i in range(3):
                yy = oy - 10 - ((hearts * 6 + i * 14) % 50)
                cv.create_text(self.win_w / 2 - 25 + i * 25, yy, text="♥", fill="#FF5FA2",
                               font=("Segoe UI Symbol", 12, "bold"))

    def check_cmd(self):
        cmdf = os.path.join(HOME, "command.json")
        if os.path.exists(cmdf):
            try:
                c = json.load(open(cmdf)); os.remove(cmdf)
                if c.get("cmd") == "quit": self.quit(); return True
                if c.get("cmd") == "nap": self.nap(c.get("secs", 3600))
            except Exception:
                pass

    # ---------- life: speech queue, antics, welcome back, live config
    def life(self, now):
        if now - getattr(self, "last_cfgchk", 0) > 1:
            self.last_cfgchk = now
            try:
                mt = os.path.getmtime(CONFIG)
                if mt != self.cfg_mtime:
                    self.cfg_mtime = mt
                    self.cfg = self.load_cfg(); self.apply_config()
            except Exception:
                pass
            idle = user_idle_secs()
            self.presence_tick(now, idle)
            if idle > 600 and not self.away:
                self.away, self.away_done = True, 0
            elif idle < 2 and self.away:
                self.away = False
                self.work_start = now
                if self.cfg.get("greetings", True) and not self.game:
                    n = self.away_done
                    lv = self.bond_level()
                    self.say(self.fmt("welcome_done", n=n) if n else self.line("missed_you" if lv in ("friendly", "close", "besties") else "welcome"), prio=True)
        if self.game or self.dragging or self.falling or self.mood == "sleep":
            return
        busy_react = self.react and self.react["kind"] not in ("look",)
        if self.say_q and not busy_react and self.mood != "alert":
            txt = self.say_q.pop(0)
            self.set_react("say", 3.2 + len(txt) / 25, txt)
            if self.yoff == 0: self.yoff, self.vy = 0.1, 5
            return
        gap = ANTIC_GAP.get(int(self.cfg.get("playfulness", 2)))
        if not gap:
            self.next_antic = now + 60; return
        if now < self.next_antic or self.react or self.mood not in ("idle", "busy"):
            return
        self.next_antic = now + random.uniform(*gap)
        pl = int(self.cfg["playfulness"])
        wts = dict(PERSONALITIES.get(self.cfg.get("personality", "curious"), PERSONALITIES["curious"]))
        if pl == 1:
            wts = {k: v for k, v in wts.items() if k in GENTLE}
        if pl < 3:
            wts["zoomies"] = 0
        else:
            wts["zoomies"] = wts.get("zoomies", 0) + 2
        if self.voice().get("quips"):
            wts["quip"] = 2
        if self.cfg.get("thoughts", True) and not self.fid:
            wts["think"] = THINK_W.get(self.cfg.get("personality", "curious"), 5) + (2 if pl >= 3 else 0)
        lv = self.bond_level()
        if lv == "besties": wts["chase"] = wts.get("chase", 0) + 3
        elif lv == "wary": wts["chase"] = 0
        if self.look and self.look.get("sleepy"): wts["yawn"] = wts.get("yawn", 0) + 3
        if self.stay:
            for k in ("perch", "peek", "nap", "explore", "chase", "zoomies"): wts[k] = 0
        if not self.cfg.get("jokes", True):
            wts["joke"] = 0
        if not (self.mood == "busy" and self.cfg.get("updates", True) and self.count("working")):
            wts["status"] = 0
        if not self.cfg.get("windows", True) or self.surface:
            for k in ("perch", "peek", "nap", "explore"):
                wts[k] = 0
        kinds = [k for k, w in wts.items() for _ in range(w)]
        if not kinds:
            return
        k = random.choice(kinds)
        if k in ("perch", "nap", "explore", "peek"):
            if self.window_antic(k, now):
                return
            k = "look"
        if k == "quip":
            self.set_react("say", 3.2, random.choice(self.voice()["quips"])); return
        if k == "think":
            lines = self.mind.think(self.mind_ctx(now))
            if lines:
                self.set_react("say", 3.0 + len(lines[0]) / 22, lines[0])
                for extra in lines[1:]:
                    self.say(extra)
            return
        if k == "joke":
            self.set_react("joke", 7, random.choice(self.lines.get("jokes") or ["..."]))
        elif k == "status":
            self.set_react("say", 3.5, self.line("poke_busy"))
        elif k == "zoomies":
            self.set_react("say", 1.5, self.line("zoomies")); self.flee_until = now + 5
        elif k == "chase":
            self.set_react("chase", 6, None)
        elif k == "trip":
            self.set_react("trip", 1.6, self.line("ow"))
        elif k == "wave":
            self.set_react("wave", 2.5, self.line("wave"))
        else:
            self.set_react(k, {"look": 2.5, "yawn": 2.2, "sing": 3.5, "dance": 3.2}[k],
                           None if k in ("dance",) else self.line(k))

    def window_antic(self, k, now):
        lazy = self.cfg.get("personality") == "lazy"
        if k == "peek":
            pick = self.pick_window(need_room=40)
            if not pick:
                return False
            h, (L, T, Rr, B) = pick
            hs, S = self.char["h"] * self.S, self.S
            eyes_bottom = max(ey for ex, ey in self.char["eyes"]) + self.char.get("eye_h", 2) + 1
            self.x = self.target = random.uniform(L + self.margin() + 20, Rr - self.margin() - 20)
            self.surface = {"hwnd": h, "kind": "peek", "rect": (L, T, Rr, B), "sink": hs,
                            "goal": hs - min(self.char["h"], eyes_bottom) * S, "until": now + random.uniform(12, 30)}
            self.yoff, self.vy, self.vx = 0, 0, 0
            user32.SetWindowPos(self.hwnd, W.HWND(-2), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
            user32.SetWindowPos(self.hwnd, W.HWND(h), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
            self.place()
            return True
        pick = self.pick_window(need_room=10)
        if not pick:
            return False
        h, (L, T, Rr, B) = pick
        mg = self.margin() + 30
        if Rr - L < 2 * mg or not self.path_ok(self.x, (L + Rr) / 2):
            return False
        self.plan = {"hwnd": h}
        self.plan_nap = k == "nap"
        self.plan_secs = random.uniform(60, 140) if (lazy or k == "nap") else random.uniform(20, 60)
        self.go_to(random.uniform(L + mg, Rr - mg))
        self.pause_until = 0
        return True

    # ---------- settings window
    def build_menu(self):
        m = self.menu
        m.delete(0, "end")
        m.add_command(label="Settings…", command=self.open_panel)
        if self.fid == 0:
            m.add_command(label="What's running?", command=lambda: self.set_react("say", 5, self.summary()))
            m.add_command(label="Show sessions", command=self.toggle_info)
            rm = tk.Menu(m, tearoff=0)
            for label, mins in (("In 5 minutes", 5), ("In 10 minutes", 10), ("In 30 minutes", 30), ("In 1 hour", 60)):
                rm.add_command(label=label, command=lambda mins=mins: add_reminder(mins, ""))
            rm.add_command(label="Custom…", command=self.reminder_dialog)
            pend = load_reminders()
            if pend:
                rm.add_separator()
                rm.add_command(label=f"Cancel all ({len(pend)})", command=lambda: save_reminders([]))
            m.add_cascade(label="Remind me", menu=rm)
        m.add_separator()
        m.add_command(label="Come here", command=self.come_here)
        m.add_command(label="Wander freely" if self.stay else "Stay here", command=self.toggle_stay)
        m.add_command(label="Dance!", command=lambda: self.set_react("dance", 4, None))
        if self.fid == 0:
            fm = tk.Menu(m, tearoff=0)
            fav = toys.FAVOURITE.get(self.char_key)
            for food in ([fav] if fav else []) + [x for x in toys.FOODS if x != fav]:
                fm.add_command(label=self.food_name(food) + ("  ★" if food == fav else ""), command=lambda food=food: self.drop_item(food))
            m.add_cascade(label="Give a snack", menu=fm)
            m.add_command(label="Throw the ball", command=lambda: self.drop_item("ball"))
            if self.items:
                m.add_command(label="Put toys away", command=self.clear_items)
        if self.fid == 0:
            cm = tk.Menu(m, tearoff=0)
            self._char_var = tk.StringVar(master=self.root, value=self.char_key)
            for k, name in sorted(list_characters().items(), key=lambda kv: kv[1].lower()):
                cm.add_radiobutton(label=name, command=lambda k=k: self.pick_character(k),
                                   variable=self._char_var, value=k)
            m.add_cascade(label="Character", menu=cm)
            m.add_command(label=("Sound: on" if self.cfg.get("sound") else "Sound: off"), command=self.toggle_sound)
            m.add_separator()
            m.add_command(label="Nap 15 min", command=lambda: self.nap(900))
            m.add_command(label="Nap 1 hour", command=lambda: self.nap(3600))
            m.add_separator()
            m.add_command(label="Quit", command=self.quit)
        else:
            m.add_separator()
            m.add_command(label="Send this friend home", command=self.leave_friends)

    # ------------------------------------------------ snacks and the ball
    def food_name(self, k):
        return (self.lines.get("food_names") or {}).get(k) or k.capitalize()

    def drop_item(self, kind):
        if self.game:
            return
        if kind == "ball":
            for it in [i for i in self.items if i.kind == "ball"]:
                it.destroy(); self.items.remove(it)
        cx, cy = cursor_pos()
        m = self.mon_at(cx)
        y = min(cy, m[3] - 80)
        px = max(2, self.S - 1)
        it = toys.Item(self.root, kind, cx, y, px)
        it.vx = random.uniform(-3, 3)
        self.items.append(it)
        del self.items[:-4]

    def clear_items(self):
        for it in self.items: it.destroy()
        self.items, self.carry, self.fetch_home = [], None, None

    def toys_tick(self, now, f):
        if not self.items:
            return
        if self.game or self.hidden:
            self.clear_items(); return
        left, right = min(m[0] for m in self.mons), max(m[2] for m in self.mons)
        for it in list(self.items):
            if it is self.carry:
                it.x, it.y = self.x, self.feet() - self.char["h"] * self.S - 2
                it.place()
                continue
            it.step(f, self.mon_at(it.x)[3], left, right)
            if it.kind == "ball" and now - it.touched > 240:            # forgotten ball: tidy up
                it.destroy(); self.items.remove(it)
        if self.dragging or self.falling or self.surface or self.mood == "sleep":
            return
        # carrying the ball back to you
        if self.carry:
            if abs(self.target - self.x) < 8:
                ball, self.carry = self.carry, None
                ball.vy, ball.vx = -9, self.facing * 2
                ball.touched = now
                self.set_react("nailed", 1.8, self.line("fetch_back"))
                if self.stats: self.stats.inc("fetches")
                self.bond_event("caught")
                if self.cfg.get("bond", True): self.bond.add(self.char_key, "love")
            return
        if self.react and self.react["kind"] == "eat":
            return
        reach = self.char["w"] * self.S / 2 + 6
        for it in self.items:
            if it.dragging or not it.landed or self.mon_at(it.x) not in self.allowed():
                continue
            if abs(it.x - self.x) < reach:
                if it.kind == "ball":
                    self.carry = it
                    cx = cursor_pos()[0]; m = self.mon_at(self.x)
                    mg = self.margin() + 30
                    home = min(max(cx, m[0] + mg), m[2] - mg)
                    if abs(home - self.x) < 120:                       # run off a bit so there is a fetch
                        home = min(max(self.x + random.choice((-1, 1)) * 260, m[0] + mg), m[2] - mg)
                    self.go_to(home)
                    self.say_now(self.line("fetch_go"))
                else:
                    self.eat(it)
                return
            if abs(self.target - it.x) > 6:
                self.stay = False
                self.go_to(it.x)
                self.pause_until = 0
            return

    def eat(self, it):
        fav = toys.FAVOURITE.get(self.char_key) == it.kind
        it.destroy(); self.items.remove(it)
        self.target = self.x
        self.set_react("eat", 2.2, self.line("eat_fav" if fav else "eat"))
        self.sound.play("chomp" if self.char_key in ("pacman", "munch") else "pop", self.char_key)
        if self.stats:
            self.stats.inc("feeds", extra=it.kind)
            if fav: self.stats.inc("fav_feeds", extra=None); self.stats.day["fav_food"] = it.kind
        self.bond_event("love")
        if fav: self.bond_event("love")

    def unlocked(self, aid):
        names = (self.mind.pack(self.cfg.get("language", "en")).get("ach") or {}).get(aid) or [aid]
        self.say(self.fmt("ach_unlocked", name=names[0]), prio=True)
        self.celebrate_until, self.celebrate_label = time.time() + 4, names[0]
        if not (self.game or self.hidden): self.sound.play("tada", force=False)

    def patch_config(self, patch):
        cfg = load_config(); cfg.update(patch)
        json.dump(cfg, open(CONFIG + ".tmp", "w", encoding="utf-8"), indent=2); os.replace(CONFIG + ".tmp", CONFIG)

    def pick_character(self, k):
        try:
            pers = json.load(open(os.path.join(HERE, "traits", "traits.json"), encoding="utf-8")).get(k, {}).get("personality")
        except Exception:
            pers = None
        self.patch_config({"character": k, **({"personality": pers} if pers else {})})

    def toggle_sound(self):
        on = not self.cfg.get("sound")
        self.patch_config({"sound": on})
        if on:
            self.sound.set(True, self.cfg.get("volume", 60), self.cfg.get("babble", True))
            self.sound.signature(self.char_key, force=True)

    def toggle_stay(self):
        self.stay = not self.stay
        self.target = self.x
        self.set_react("say", 1.6, self.line("stay" if self.stay else "wander"))

    # ------------------------------------------------ presence: are you there? power on / off / sleep / lock
    def presence_tick(self, now, idle):
        if self.fid:
            return
        # 1) fresh boot: buddy started with Windows -> good morning
        if not self.greeted_boot and now - self.t0 > 4:
            self.greeted_boot = True
            if self.presence and self.presence.boot and self.cfg.get("power_greet", True) and not self.game:
                h = time.localtime().tm_hour
                part = "boot_morning" if 5 <= h < 12 else "boot_afternoon" if h < 18 else "boot_evening" if h < 23 else "boot_night"
                back = self.presence.last.get("event") == "shutdown" and time.time() - self.presence.last.get("t", 0) < 3 * 86400
                self.say(self.line(part), prio=True)
                if back: self.say(self.line("boot_back"))
                self.set_react("wave", 2.2, None)
                self.sound.play("tada", force=False)
        # 2) power and session events from Windows
        for ev in (self.presence.events() if self.presence else []):
            if now - self.power_t.get(ev, 0) < 30:       # Windows sends some of these twice
                continue
            self.power_t[ev] = now
            self.power_event(ev, now)
        # 3) you stopped touching the PC: hello? ... where are you?
        if not self.cfg.get("presence", True) or self.game or self.away or self.mood == "sleep":
            if idle < 2: self.idle_stage = 0
            return
        if idle < 2:
            if self.idle_stage >= 1 and self.cfg.get("greetings", True):
                self.say_now(self.line("presence_there"))           # "there you are!"
            self.idle_stage = 0
            return
        if fg_fullscreen():                       # watching a movie or on a call: don't nag
            return
        pers = self.cfg.get("personality", "curious")
        first = {"shy": 150, "lazy": 240, "hyper": 60, "chatty": 75}.get(pers, 100)
        if self.idle_stage == 0 and idle > first:
            self.idle_stage = 1
            self.set_react("look", 2.6, self.line("presence_hello"))
        elif self.idle_stage == 1 and idle > first + 150:
            self.idle_stage = 2
            m = self.mon_at(self.cursor[0])
            if m in self.allowed() and not self.surface and not self.stay:
                self.go_to((m[0] + m[2]) // 2)                         # walks to the middle to look for you
            self.set_react("say", 3.2, self.line("presence_where"))
            self.sound.play("squeak", self.char_key, force=False)
        elif self.idle_stage == 2 and idle > first + 330:
            self.idle_stage = 3
            self.set_react("say", 3.0, self.line("presence_still"))

    def mind_ctx(self, now):
        """Everything the buddy can notice, for its thoughts. Only app names, never window titles or text."""
        app = self.fg_app if self.fg_app not in (None, "self") else None
        kind = ("edit" if app in EDIT_APPS else "chat" if app in CHAT_APPS else "code" if app in CODE_APPS
                else "music" if app in MUSIC_APPS else "browser" if app in BROWSERS else "other" if app else None)
        if kind == "other" and random.random() < 0.7: kind = None
        w = getattr(self.weather, "state", None) or {}
        b = self.bond.rec(self.char_key) if self.cfg.get("bond", True) else {}
        lt = time.localtime()
        return dict(lang=self.cfg.get("language", "en"), char=self.char_key, personality=self.cfg.get("personality", "curious"),
                    hour=lt.tm_hour, weekday=lt.tm_wday, app_kind=kind, app=app or "",
                    weather=w.get("kind") if w else None, n=self.count("working"), sessions_known=bool(self.sessions),
                    hours=int((now - self.work_start) / 3600), bond_on=self.cfg.get("bond", True), level=self.bond_level(),
                    days=int(b.get("days", 0)), pets=int(b.get("pets", 0)), throws=int(b.get("throws", 0)),
                    quips=self.voice().get("quips") or [], tic=self.voice().get("hello", ""))

    def power_event(self, ev, now):
        talk = self.cfg.get("power_greet", True) and not self.game
        if ev == "shutdown":
            if talk:
                self.say_q = []
                self.set_react("wave", 4, self.line("shutdown_bye"))
                self.sound.play("done", self.char_key, force=False)
            self.bond.save(force=True)
            if self.stats: self.stats.save(force=True)
        elif ev == "sleep":
            if talk:
                self.say_q = []
                self.set_react("say", 3, self.line("sleep_bye"))
            self.bond.save(force=True)
            self.last_activity = 0                 # curl up and sleep with the PC
        elif ev == "wake":
            self.last_activity = now; self.idle_stage = 0; self.away = False; self.work_start = now
            if talk:
                self.say(self.line("wake_hi"), prio=True)
                if self.yoff == 0: self.yoff, self.vy = 0.1, 7
        elif ev == "lock":
            if talk and self.cfg.get("greetings", True):
                self.set_react("wave", 2.5, self.line("lock_bye"))
        elif ev == "unlock":
            self.idle_stage = 0
            if talk and self.cfg.get("greetings", True) and not self.away:
                self.say(self.line("unlock_hi"), prio=True)

    def come_here(self):
        self.stay = False
        m = self.mon_at(self.cursor[0])
        if self.surface: self.leave_surface(jump=6)
        if m in self.allowed():
            mg = self.margin() + 40
            self.go_to(min(max(self.cursor[0], m[0] + mg), m[2] - mg))
        self.set_react("say", 1.4, self.line("come_here"))
        self.pause_until = 0

    def leave_friends(self):
        fr = list(load_config().get("friends") or [])
        if self.fid <= len(fr):
            fr.pop(self.fid - 1)
        self.patch_config({"friends": fr})

    def reminder_dialog(self):
        w = tk.Toplevel(self.root)
        w.title("Remind me"); w.attributes("-topmost", True); w.resizable(False, False)
        w.configure(bg="#1B1A18", padx=16, pady=14)
        lab = dict(bg="#1B1A18", fg="#EDE9E3", font=("Segoe UI", 10))
        tk.Label(w, text="What should I remind you about?", **lab).grid(row=0, column=0, columnspan=3, sticky="w")
        e = tk.Entry(w, width=34, font=("Segoe UI", 10)); e.grid(row=1, column=0, columnspan=3, pady=(4, 10), sticky="we")
        tk.Label(w, text="In", **lab).grid(row=2, column=0, sticky="w")
        mins = tk.Spinbox(w, from_=1, to=600, width=5, font=("Segoe UI", 10)); mins.delete(0, "end"); mins.insert(0, "15")
        mins.grid(row=2, column=1, sticky="w")
        tk.Label(w, text="minutes", **lab).grid(row=2, column=2, sticky="w")
        def ok(*_):
            try: n = max(1, int(mins.get()))
            except Exception: n = 15
            add_reminder(n, e.get().strip()[:80]); w.destroy()
        tk.Button(w, text="Remind me", command=ok, bg="#D97757", fg="#141210", relief="flat", padx=12).grid(row=3, column=0, columnspan=3, pady=(12, 0), sticky="we")
        e.bind("<Return>", ok); w.bind("<Escape>", lambda *_: w.destroy())
        w.update_idletasks()
        w.geometry(f"+{int(self.x - w.winfo_width() / 2)}+{int(self.feet() - 260)}")
        e.focus_force()

    def open_panel(self):
        if FROZEN:
            subprocess.Popen([sys.executable], creationflags=0x08000000, cwd=HERE)
            return
        pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        subprocess.Popen([pyw if os.path.exists(pyw) else sys.executable, os.path.join(HERE, "panel.pyw")],
                         creationflags=0x08000000, cwd=HERE)

    def open_settings(self):
        if self.settings_win and self.settings_win.winfo_exists():
            self.settings_win.lift(); return
        win = tk.Toplevel(self.root)
        self.settings_win = win
        win.title("Crab Buddy — Settings")
        win.configure(bg="#161616", padx=22, pady=18)
        win.attributes("-topmost", True)
        win.resizable(False, False)
        st = {"bg": "#161616", "fg": "#EDEDED", "font": ("Segoe UI", 10)}
        hd = {"bg": "#161616", "fg": "#D97757", "font": ("Segoe UI", 9, "bold")}
        chars = list_characters()
        mons = self.mons
        mon_labels = ["All monitors"] + [f"Monitor {i + 1}  ({m[2] - m[0]}px wide, {'left' if i == 0 else 'right' if i == len(mons) - 1 else 'middle'})"
                                          for i, m in enumerate(mons)]
        game_labels = {"hide": "Hide completely", "other_monitor": "Wait for me on another monitor"}
        v_char = tk.StringVar(value=chars.get(self.cfg["character"], "Crab"))
        home = str(self.cfg["home"])
        v_home = tk.StringVar(value=mon_labels[0] if home == "all" else mon_labels[min(int(home), len(mons))])
        v_game = tk.StringVar(value=game_labels[self.cfg["game_mode"]])
        v_scale = tk.IntVar(value=self.cfg["scale"])
        v_sleep = tk.IntVar(value=self.cfg["sleep_after_min"])
        v_speed = tk.DoubleVar(value=self.cfg["speed"])
        bools = {k: tk.BooleanVar(value=self.cfg[k]) for k in ("alert_runs_to_cursor", "bubbles", "reactions", "eyes_follow")}

        row = [0]
        def label(text, style=st):
            tk.Label(win, text=text, anchor="w", **style).grid(row=row[0], column=0, columnspan=2, sticky="w", pady=(10, 2))
            row[0] += 1
        def option(var, values):
            om = tk.OptionMenu(win, var, *values)
            om.config(bg="#262626", fg="#EDEDED", activebackground="#333", highlightthickness=0, relief="flat", width=34, anchor="w")
            om["menu"].config(bg="#262626", fg="#EDEDED")
            om.grid(row=row[0], column=0, columnspan=2, sticky="w"); row[0] += 1
        def slider(var, lo, hi, res=1):
            tk.Scale(win, variable=var, from_=lo, to=hi, resolution=res, orient="horizontal", length=300,
                     bg="#161616", fg="#EDEDED", troughcolor="#262626", highlightthickness=0).grid(row=row[0], column=0, columnspan=2, sticky="w")
            row[0] += 1

        label("CHARACTER", hd); option(v_char, list(chars.values()))
        label("SIZE", hd); slider(v_scale, 3, 10)
        label("WHERE IT LIVES", hd); option(v_home, mon_labels)
        label("WHEN A GAME IS OPEN", hd); option(v_game, list(game_labels.values()))
        label("FALL ASLEEP AFTER (MINUTES IDLE)", hd); slider(v_sleep, 1, 30)
        label("WALK SPEED", hd); slider(v_speed, 0.5, 2.5, 0.1)
        label("BEHAVIOUR", hd)
        for k, text in (("alert_runs_to_cursor", "Run to my cursor when a session needs me"),
                        ("bubbles", "Show status bubbles (working / done)"),
                        ("reactions", "React to pokes, staring and petting"),
                        ("eyes_follow", "Eyes follow my cursor")):
            tk.Checkbutton(win, text=text, variable=bools[k], selectcolor="#262626", activebackground="#161616",
                           activeforeground="#EDEDED", **st).grid(row=row[0], column=0, columnspan=2, sticky="w")
            row[0] += 1

        def save():
            inv = {v: k for k, v in chars.items()}
            self.cfg.update({
                "character": inv.get(v_char.get(), "crab"),
                "scale": int(v_scale.get()),
                "home": "all" if v_home.get() == mon_labels[0] else str(mon_labels.index(v_home.get())),
                "game_mode": {v: k for k, v in game_labels.items()}[v_game.get()],
                "sleep_after_min": int(v_sleep.get()),
                "speed": round(float(v_speed.get()), 1),
                **{k: bool(v.get()) for k, v in bools.items()},
            })
            save_config(self.cfg)
            self.apply_config()
            self.last_activity = time.time()
            self.set_react("startle", 1.2, "new me!")
            win.destroy()
        bar = tk.Frame(win, bg="#161616"); bar.grid(row=row[0], column=0, columnspan=2, sticky="e", pady=(16, 0))
        tk.Button(bar, text="Cancel", command=win.destroy, bg="#262626", fg="#EDEDED", relief="flat", padx=14).pack(side="left", padx=6)
        tk.Button(bar, text="Save", command=save, bg="#D97757", fg="#161616", relief="flat", padx=18,
                  font=("Segoe UI", 10, "bold")).pack(side="left")
        win.update_idletasks()
        cx, cy = cursor_pos()
        win.geometry(f"+{max(0, cx - win.winfo_width() // 2)}+{max(0, cy - win.winfo_height() - 40)}")

    # ---------- loop
    def tick(self):
        now = time.time()
        dt = min(now - self.last_tick, 0.2)
        self.last_tick = now
        f = min(max(dt / 0.033, 0.3), 4)
        try:
            if now - self.last_mons > 30:
                self.mons, self.last_mons = get_monitors(), now
            if now - self.last_scan > 1:
                self.scan(now); self.last_scan = now
            if self.game and now - self.last_fg > 1:
                self.last_fg = now
                fm = foreground_monitor()
                if fm in self.mons:
                    self.game_mon = fm
            if now - getattr(self, "last_cmd", 0) > 1:
                self.last_cmd = now
                if self.check_cmd(): return
                if self.fid and not self.friends.follow_main():
                    self.quit(); return
                self.world_tick(now)
                if self.tray:
                    a, w = self.count("asking"), self.count("working")
                    self.tray.title("Buddy" + (f" · {a} need you" if a else "") + (f" · {w} working" if w else ""))
            if self.tray:
                for act in self.tray.actions():
                    self.tray_action(act)
                    if act == "quit": return            # the window is gone: stop this frame here
            self.friends.manage(now)
            self.friends.tick(now)
            can_wait = self.cfg["game_mode"] == "other_monitor" and any(m != self.game_mon for m in self.mons)
            want_hidden = (self.game and not can_wait) or now < self.nap_until
            if want_hidden != self.hidden:
                self.hidden = want_hidden
                self.root.withdraw() if want_hidden else self.root.deiconify()
            if self.hidden:
                self.root.after(400, self.tick); return
            # never stand on a monitor we're not allowed on (game screen / home setting)
            if self.game and self.surface:
                self.leave_surface(fall=False)
            off_screen = not any(m[0] <= self.x < m[2] for m in self.mons)       # its screen was unplugged
            if not self.dragging and not self.surface and (off_screen or self.mon_at(self.x) not in self.allowed()):
                m = max(self.allowed(), key=lambda m: m[2] - m[0])
                self.x = self.target = (m[0] + m[2]) / 2
                self.place()
            self.watch_cursor(now, dt)
            if self.surface and not self.dragging:
                self.update_surface(now)
            if self.react and now > self.react["until"]:
                done_kind = self.react["kind"]
                self.react = None
                self.after_react(done_kind)
            self.sense(now)
            self.life(now)
            if not self.dragging and not self.falling:
                self.decide(now)
            moving = self.physics(now, f)
            if moving:
                self.place()
            if self.fid == 0:
                self.toys_tick(now, f)
            self.render(now)
            if now - self.last_top > 3 and not (self.surface and self.surface["kind"] == "peek"):
                user32.SetWindowPos(self.hwnd, W.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
                self.last_top = now
            # frame budget: smooth while something moves, near-idle otherwise (keeps CPU low)
            if self.dragging:
                delay = 16
            elif self.falling or self.items or self.carry:
                delay = 25                       # thrown / toys: keep the arc smooth
            elif self.yoff > 0:
                delay = 33                       # little hops
            elif moving or self.react:
                delay = 40                       # walking: 25 fps is plenty for pixel art
            elif self.mood in ("alert", "happy", "busy"):
                delay = 66
            else:
                delay = 120
        except Exception as ex:
            import traceback
            try:
                with open(os.path.join(HOME, "crab-error.log"), "a") as fh:
                    fh.write(f"{time.ctime()} {traceback.format_exc()}\n")
            except Exception:
                pass                                    # never let logging stop the loop
            delay = 500
        self.root.after(delay, self.tick)

    def run(self):
        self.root.mainloop()


def load_reminders():
    try:
        return [r for r in json.load(open(REMINDERS, encoding="utf-8")) if "at" in r]
    except Exception:
        return []


def save_reminders(rs):
    json.dump(rs, open(REMINDERS + ".tmp", "w", encoding="utf-8")); os.replace(REMINDERS + ".tmp", REMINDERS)


def add_reminder(minutes, text):
    rs = load_reminders()
    rs.append({"id": int(time.time() * 1000), "at": time.time() + minutes * 60, "text": text, "mins": minutes})
    save_reminders(rs)


def main():
    fid = 0
    if "--friend" in sys.argv:
        try: fid = max(1, min(3, int(sys.argv[sys.argv.index("--friend") + 1])))
        except Exception: return
    m = kernel32.CreateMutexW(None, False, mutex_name(fid))
    if kernel32.GetLastError() == 183:
        return
    global OWNER
    OWNER = True                     # only the real, single-instance buddy may start friend processes
    Buddy(fid).run()


if __name__ == "__main__":
    main()
