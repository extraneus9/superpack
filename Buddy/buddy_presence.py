"""Presence: tells the buddy when Windows is shutting down, going to sleep, waking up, locking or unlocking,
and whether this is a fresh boot. A hidden window on its own thread receives the system messages;
the buddy reads them from a queue on every frame."""
import ctypes, ctypes.wintypes as W, json, os, queue, threading, time

user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
WM_QUERYENDSESSION, WM_ENDSESSION, WM_POWERBROADCAST, WM_WTSSESSION_CHANGE = 0x11, 0x16, 0x218, 0x2B1
PBT_APMSUSPEND, PBT_APMRESUMESUSPEND, PBT_APMRESUMEAUTOMATIC = 4, 7, 0x12
WTS_SESSION_LOCK, WTS_SESSION_UNLOCK = 7, 8

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
user32.DefWindowProcW.restype = LRESULT
user32.DefWindowProcW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
user32.CreateWindowExW.restype = W.HWND
user32.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID]
kernel32.GetTickCount64.restype = ctypes.c_ulonglong


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", W.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", W.HINSTANCE), ("hIcon", W.HICON), ("hCursor", W.HANDLE), ("hbrBackground", W.HBRUSH),
                ("lpszMenuName", W.LPCWSTR), ("lpszClassName", W.LPCWSTR)]


def uptime_secs():
    return kernel32.GetTickCount64() / 1000.0


class Presence:
    """events(): list of 'shutdown', 'sleep', 'wake', 'lock', 'unlock'.
    boot is True when Windows started less than 15 minutes ago (the buddy started with the PC)."""

    def __init__(self, home):
        self.q = queue.Queue()
        self.path = os.path.join(home, "presence.json")
        self.boot = uptime_secs() < 15 * 60
        try:
            self.last = json.load(open(self.path))
        except Exception:
            self.last = {}
        self._proc = WNDPROC(self._wndproc)          # keep a reference: the callback must outlive the window
        threading.Thread(target=self._run, daemon=True).start()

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

    def _wndproc(self, hwnd, msg, wp, lp):
        try:
            if msg == WM_QUERYENDSESSION:
                self.q.put("shutdown"); self.remember("shutdown")
                time.sleep(2.5)                      # give the buddy a moment on screen to wave goodbye
                return 1
            if msg == WM_POWERBROADCAST:
                if wp == PBT_APMSUSPEND:
                    self.q.put("sleep"); self.remember("sleep")
                    time.sleep(1.5)
                elif wp in (PBT_APMRESUMESUSPEND, PBT_APMRESUMEAUTOMATIC):
                    self.q.put("wake")
                return 1
            if msg == WM_WTSSESSION_CHANGE:
                if wp == WTS_SESSION_LOCK: self.q.put("lock")
                elif wp == WTS_SESSION_UNLOCK: self.q.put("unlock")
                return 0
        except Exception:
            pass
        return user32.DefWindowProcW(hwnd, msg, wp, lp)

    def _run(self):
        try:
            hinst = kernel32.GetModuleHandleW(None)
            wc = WNDCLASSW(); wc.lpfnWndProc = self._proc; wc.hInstance = hinst; wc.lpszClassName = "BuddyPresence"
            user32.RegisterClassW(ctypes.byref(wc))
            # a hidden normal top-level window (message-only windows don't get shutdown / power broadcasts)
            hwnd = user32.CreateWindowExW(0x80, "BuddyPresence", "Buddy presence", 0x80000000, 0, 0, 0, 0,
                                          None, None, hinst, None)
            try:
                ctypes.windll.wtsapi32.WTSRegisterSessionNotification(hwnd, 0)
            except Exception:
                pass
            msg = W.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg)); user32.DispatchMessageW(ctypes.byref(msg))
        except Exception:
            pass
