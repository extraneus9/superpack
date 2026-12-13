"""Buddy's Windows layer: everything that talks to Windows itself (monitors, windows, cursor, idle time,
clipboard counter, z-order, single instance). buddy_os_mac.py has the same functions for macOS."""
import ctypes, ctypes.wintypes as W, os

IS_WIN, IS_MAC = True, False
KEY = "#FF00FE"                       # the colour Windows makes see-through on the buddy's windows
MONO = "Consolas"
NOWIN = 0x08000000                     # CREATE_NO_WINDOW for child processes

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

class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", W.UINT), ("dwTime", W.DWORD)]

def user_idle_secs():
    li = LASTINPUTINFO(); li.cbSize = ctypes.sizeof(LASTINPUTINFO)
    user32.GetLastInputInfo(ctypes.byref(li))
    return (kernel32.GetTickCount() - li.dwTime) / 1000.0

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

def foreground_exe():
    """(hwnd, lowercase program name or None) of the active window. Only the program name is read, never its title."""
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
    return h, exe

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


# ---------------------------------------------------------------- window plumbing used by the buddy
def caps_on():
    return bool(user32.GetKeyState(0x14) & 1)

def make_transparent(win):
    win.attributes("-transparentcolor", KEY)
    win.configure(bg=KEY)

def prep_window(root, title=None):
    """The buddy's own window: never takes focus, no taskbar button. Returns its handle."""
    h = user32.GetParent(root.winfo_id()) or root.winfo_id()
    ex = user32.GetWindowLongW(h, -20)
    user32.SetWindowLongW(h, -20, ex | 0x08000000 | 0x00000080)  # NOACTIVATE | TOOLWINDOW
    return h

def z_top(h):
    user32.SetWindowPos(h, W.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)

def z_behind(h, other):
    user32.SetWindowPos(h, W.HWND(-2), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
    user32.SetWindowPos(h, W.HWND(other), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)

def move_win(h, x, y):
    """NOSIZE|NOZORDER|NOACTIVATE|NOSENDCHANGING|DEFERERASE|ASYNCWINDOWPOS: move without waiting."""
    user32.SetWindowPos(h, 0, x, y, 0, 0, 0x0001 | 0x0004 | 0x0010 | 0x0400 | 0x2000 | 0x4000)
    return True

def own_windows(h):
    return {h, user32.FindWindowW(None, "Buddy")}

def hide_from_dock():
    pass                                 # Windows: the buddy's window is already a tool window

def click_through(h, solid):
    pass                                 # Windows already lets clicks through the see-through colour

def screen_rects():
    """Whole monitors (not just the work area), as dicts, left to right."""
    out = []
    def cb(hm, d, r, l):
        mi = MONITORINFO(); mi.cbSize = ctypes.sizeof(MONITORINFO)
        user32.GetMonitorInfoW(hm, ctypes.byref(mi))
        m = mi.rcMonitor
        out.append({"l": m.l, "t": m.t, "r": m.r, "bottom": m.b})
        return 1
    user32.EnumDisplayMonitors(None, None, MonitorEnumProc(cb), 0)
    return sorted(out, key=lambda m: (m["l"], m["t"]))

_held = []
def single_instance(name):
    """True if this process now owns `name` (kept for the life of the process)."""
    m = kernel32.CreateMutexW(None, False, name)
    if kernel32.GetLastError() == 183:
        return False
    _held.append(m)
    return True

def instance_running(name):
    h = kernel32.OpenMutexW(0x00100000, False, name)
    if h:
        kernel32.CloseHandle(h)
        return True
    return False

def bring_to_front(title):
    h = user32.FindWindowW(None, title)
    if h:
        user32.ShowWindow(h, 9); user32.SetForegroundWindow(h)
