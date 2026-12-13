"""Buddy's macOS layer: the same functions as buddy_os_win.py, built on AppKit and Quartz (pyobjc).
Coordinates are global points with the origin at the top-left of the main screen (what Tk and Quartz use);
NSScreen's bottom-left frames are flipped on the way in. Nothing here needs a privacy permission:
window bounds and owner names, idle time, the clipboard's change counter and the front app's name are all
readable without Screen Recording or Accessibility access. Window titles and clipboard contents are never read."""
import fcntl, os, re, time

import AppKit
import Quartz

IS_WIN, IS_MAC = False, True
KEY = "systemTransparent"             # Tk on macOS: a truly see-through background
MONO = "Menlo"
NOWIN = 0
DPI_SCALE = 1.0                        # Tk, NSScreen and Quartz all work in points already
user32 = kernel32 = None

_PID = os.getpid()
_ANY_INPUT = getattr(Quartz, "kCGAnyInputEventType", 0xFFFFFFFF)
_SKIP_OWNERS = {"Dock", "Window Server", "SystemUIServer", "Control Center", "Notification Center", "Spotlight",
                "Buddy", "WindowManager", "loginwindow", "Screenshot"}


# ---------------------------------------------------------------- screens
def _main_height():
    try:
        return Quartz.CGDisplayBounds(Quartz.CGMainDisplayID()).size.height
    except Exception:
        return 900


def _flip(r):
    """NSRect (origin bottom-left of the main screen) -> (l, t, r, b) with the origin top-left."""
    H = _main_height()
    x, y, w, h = r.origin.x, r.origin.y, r.size.width, r.size.height
    return (int(x), int(H - (y + h)), int(x + w), int(H - y))


def _screens():
    """[(full frame, work area)] for every screen, both as (l, t, r, b)."""
    try:
        return [(_flip(s.frame()), _flip(s.visibleFrame())) for s in AppKit.NSScreen.screens()]
    except Exception:
        return []


def get_monitors():
    """Work areas (screen minus menu bar and Dock), left to right. The buddy walks on their bottom edge."""
    return sorted(w for f, w in _screens()) or [(0, 25, 1440, 875)]


def screen_rects():
    """Whole screens as dicts, left to right. Quartz only, so it is safe off the main thread (the panel)."""
    out = []
    try:
        err, ids, n = Quartz.CGGetActiveDisplayList(16, None, None)
        for d in list(ids or [])[:n]:
            b = Quartz.CGDisplayBounds(d)
            out.append({"l": int(b.origin.x), "t": int(b.origin.y),
                        "r": int(b.origin.x + b.size.width), "bottom": int(b.origin.y + b.size.height)})
    except Exception:
        pass
    return sorted(out, key=lambda m: (m["l"], m["t"])) or [{"l": 0, "t": 0, "r": 1440, "bottom": 900}]


def _work_at(x, y):
    for f, w in _screens():
        if f[0] <= x < f[2] and f[1] <= y < f[3]:
            return w
    return None


def _is_full(L, T, R, B):
    return any(L <= f[0] and T <= f[1] and R >= f[2] and B >= f[3] for f, w in _screens())


# ---------------------------------------------------------------- input
def cursor_pos():
    p = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
    return int(p.x), int(p.y)


def user_idle_secs():
    try:
        return float(Quartz.CGEventSourceSecondsSinceLastEventType(
            Quartz.kCGEventSourceStateCombinedSessionState, _ANY_INPUT))
    except Exception:
        return 0.0


_last_in = [0.0, 0]
def input_tick():
    """A number that changes whenever there is new keyboard or mouse input (like Windows' last-input tick)."""
    t = time.time() - user_idle_secs()
    if abs(t - _last_in[0]) > 0.03:
        _last_in[0] = t
        _last_in[1] += 1
    return _last_in[1]


def caps_on():
    try:
        return bool(Quartz.CGEventSourceFlagsState(Quartz.kCGEventSourceStateHIDSystemState)
                    & Quartz.kCGEventFlagMaskAlphaShift)
    except Exception:
        return False


_clip = [None, False]
def clipboard_state():
    """(change counter, is_image) - the content itself is never read."""
    try:
        pb = AppKit.NSPasteboard.generalPasteboard()
        n = int(pb.changeCount())
        if n != _clip[0]:
            types = [str(t) for t in (pb.types() or [])]
            _clip[0], _clip[1] = n, any(t in ("public.png", "public.tiff", "public.jpeg") for t in types)
        return _clip[0], _clip[1]
    except Exception:
        return 0, False


# ---------------------------------------------------------------- other apps' windows
def _wins():
    try:
        opts = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
        return Quartz.CGWindowListCopyWindowInfo(opts, Quartz.kCGNullWindowID) or []
    except Exception:
        return []


def _rect(w):
    b = w.get(Quartz.kCGWindowBounds) or {}
    x, y = float(b.get("X", 0)), float(b.get("Y", 0))
    return (int(x), int(y), int(x + float(b.get("Width", 0))), int(y + float(b.get("Height", 0))))


def _info(h):
    try:
        r = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionIncludingWindow, int(h))
        return r[0] if r and len(r) else None
    except Exception:
        return None


def win_rect(h):
    w = _info(h)
    return _rect(w) if w else (0, 0, 0, 0)


def win_ok(h):
    """Still open, on this desktop, not minimised and not full screen."""
    w = _info(h)
    if not w or not bool(w.get(Quartz.kCGWindowIsOnscreen, False)):
        return False
    return not _is_full(*_rect(w))


def top_windows(own):
    """Normal app windows, front to back: (window number, (l, t, r, b))."""
    out = []
    for w in _wins():
        if int(w.get(Quartz.kCGWindowLayer, 1)) != 0 or int(w.get(Quartz.kCGWindowOwnerPID, 0)) == _PID:
            continue
        if float(w.get(Quartz.kCGWindowAlpha, 1.0)) < 0.1 or str(w.get(Quartz.kCGWindowOwnerName, "")) in _SKIP_OWNERS:
            continue
        L, T, R, B = _rect(w)
        if R - L >= 320 and B - T >= 160 and not _is_full(L, T, R, B):
            out.append((int(w[Quartz.kCGWindowNumber]), (L, T, R, B)))
    return out


def _front_app():
    try:
        return AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
    except Exception:
        return None


def _front_window():
    app = _front_app()
    if not app:
        return None
    pid = int(app.processIdentifier())
    for w in _wins():
        if int(w.get(Quartz.kCGWindowOwnerPID, 0)) == pid and int(w.get(Quartz.kCGWindowLayer, 1)) == 0:
            return _rect(w)
    return None


def foreground_exe():
    """(pid, lowercase app name without a trailing year, e.g. 'adobe premiere pro') - never a window title."""
    app = _front_app()
    if not app:
        return None, None
    pid = int(app.processIdentifier())
    name = str(app.localizedName() or "").lower().strip()
    if pid == _PID or name == "buddy":
        return pid, "buddy"
    return pid, re.sub(r"\s+(cc\s+)?20\d\d$", "", name)


def foreground_monitor():
    r = _front_window()
    return _work_at((r[0] + r[2]) / 2, (r[1] + r[3]) / 2) if r else None


def fg_fullscreen():
    """True when the front app's window fills a whole screen (a movie, a video call, a presentation)."""
    r = _front_window()
    return bool(r) and _is_full(*r)


# ---------------------------------------------------------------- the buddy's own windows
def make_transparent(win):
    win.attributes("-transparent", True)
    win.configure(bg=KEY)


def prep_window(root, title=None):
    """Finds the buddy's NSWindow: on every desktop, no shadow, floating above normal windows. Returns it."""
    title = title or "Buddy pet"
    try:
        root.title(title)
        root.update_idletasks()
        for w in AppKit.NSApplication.sharedApplication().windows():
            if str(w.title()) == title:
                w.setCollectionBehavior_(1 | 16 | 64)      # all Spaces · stationary · not in the window cycle
                w.setHasShadow_(False)
                w.setLevel_(3)                             # floating
                return w
    except Exception:
        pass
    return None


def z_top(h):
    if h is None:
        return
    try:
        if h.level() != 3:
            h.setLevel_(3)
        h.orderFrontRegardless()
    except Exception:
        pass


def z_behind(h, other):
    """Tuck the buddy just behind another app's window (it peeks over its top edge)."""
    if h is None:
        return
    try:
        h.setLevel_(0)
        h.orderWindow_relativeTo_(-1, int(other))           # NSWindowBelow
    except Exception:
        pass


def move_win(h, x, y):
    return False                                            # Tk's own geometry() moves it on macOS


def own_windows(h):
    return {h}


def hide_from_dock():
    """An accessory app: no Dock icon, no app menu (the menu-bar icon is its handle)."""
    try:
        AppKit.NSApplication.sharedApplication().setActivationPolicy_(1)
    except Exception:
        pass


_through = {}
def click_through(h, solid):
    """macOS would catch clicks on the see-through parts of the window too: let them pass unless the
    cursor is over the buddy itself."""
    if h is None or _through.get(id(h)) == solid:
        return
    try:
        h.setIgnoresMouseEvents_(not solid)
        _through[id(h)] = solid
    except Exception:
        pass


# ---------------------------------------------------------------- one copy at a time
_LOCKS = os.path.join(os.path.expanduser("~"), ".claude", "crab", "locks")
_held = {}


def _lock_path(name):
    return os.path.join(_LOCKS, re.sub(r"[^\w-]", "_", name) + ".lock")


def single_instance(name):
    """True if this process now owns `name` (an flock held for the life of the process)."""
    os.makedirs(_LOCKS, exist_ok=True)
    fd = os.open(_lock_path(name), os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return False
    os.ftruncate(fd, 0)
    os.write(fd, str(os.getpid()).encode())
    _held[name] = fd
    return True


def instance_running(name):
    if name in _held:
        return True
    p = _lock_path(name)
    if not os.path.exists(p):
        return False
    try:
        fd = os.open(p, os.O_RDWR)
    except OSError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(fd, fcntl.LOCK_UN)
        return False
    except OSError:
        return True
    finally:
        os.close(fd)


def bring_to_front(title, lock="Local\\BuddyPanel"):
    """Activates the copy of Buddy that holds `lock` (the panel), by its process id."""
    try:
        pid = int(open(_lock_path(lock)).read().strip())
        app = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
        if app:
            app.activateWithOptions_(2)                         # NSApplicationActivateIgnoringOtherApps
    except Exception:
        pass


def uptime_secs():
    try:
        import subprocess
        out = subprocess.run(["sysctl", "-n", "kern.boottime"], capture_output=True, text=True, timeout=3).stdout
        return time.time() - int(re.search(r"sec = (\d+)", out).group(1))
    except Exception:
        return 1e9
