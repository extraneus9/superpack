"""Export watcher: tells you when a render/export lands in a folder you chose (Resolve, Premiere, CapCut,
Blender, ffmpeg, anything that writes a file), and optionally when a command-line render process ends.
Only file names and sizes are looked at, never file contents."""
import os, subprocess, sys, threading, time

EXTS = {".mp4", ".mov", ".mxf", ".mkv", ".avi", ".webm", ".m4v", ".wav", ".mp3", ".aac", ".m4a", ".flac",
        ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".exr", ".psd", ".gif", ".blend", ".pdf", ".zip"}
SKIP = (".tmp", ".part", ".crdownload", "~")
PROCS = {"ffmpeg.exe": "ffmpeg", "handbrakecli.exe": "HandBrake", "ffmpeg": "ffmpeg", "handbrakecli": "HandBrake"}


if sys.platform == "win32":
    import ctypes, ctypes.wintypes as W

    class _PE(ctypes.Structure):
        _fields_ = [("dwSize", W.DWORD), ("cntUsage", W.DWORD), ("th32ProcessID", W.DWORD),
                    ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", W.DWORD), ("cntThreads", W.DWORD),
                    ("th32ParentProcessID", W.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", W.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]


    def processes():
        k = ctypes.windll.kernel32
        k.CreateToolhelp32Snapshot.restype = W.HANDLE
        k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [W.HANDLE, ctypes.POINTER(_PE)]
        k.CloseHandle.argtypes = [W.HANDLE]
        snap = k.CreateToolhelp32Snapshot(2, 0)
        out = {}
        if not snap or snap == W.HANDLE(-1).value:
            return out
        try:
            e = _PE(); e.dwSize = ctypes.sizeof(_PE)
            ok = k.Process32FirstW(snap, ctypes.byref(e))
            while ok:
                n = e.szExeFile.lower()
                if n in PROCS:
                    out[e.th32ProcessID] = n
                ok = k.Process32NextW(snap, ctypes.byref(e))
        finally:
            k.CloseHandle(snap)
        return out
else:
    def processes():
        """macOS: pid -> program name for the renders we watch (from ps; names only)."""
        out = {}
        try:
            r = subprocess.run(["ps", "-axo", "pid=,comm="], capture_output=True, text=True, timeout=5)
            for line in r.stdout.splitlines():
                pid, _, comm = line.strip().partition(" ")
                n = os.path.basename(comm.strip()).lower()
                if n in PROCS and pid.isdigit():
                    out[int(pid)] = n
        except Exception:
            pass
        return out


class ExportWatch:
    def __init__(self):
        self.events, self.lock = [], threading.Lock()
        self.folders, self.procs_on, self.on = [], False, True
        self.seen = {}            # path -> (size, first_seen, stable_count, announced)
        self.running = {}         # pid -> (name, started)
        self.started = time.time()
        threading.Thread(target=self._loop, daemon=True).start()

    def configure(self, cfg):
        self.on = bool(cfg.get("export_watch", True))
        self.folders = [f for f in (cfg.get("export_folders") or []) if isinstance(f, str)]
        self.procs_on = bool(cfg.get("proc_watch", False))

    def pop(self):
        with self.lock:
            ev, self.events = self.events, []
        return ev

    def _emit(self, kind, name):
        with self.lock:
            self.events.append((kind, name))

    def _scan_folder(self, folder, now):
        try:
            entries = list(os.scandir(folder))
        except Exception:
            return
        subs = [e for e in entries if e.is_dir(follow_symlinks=False)][:40]
        for sub in subs:                                   # one level deep (Resolve/Premiere often make a subfolder)
            try: entries += list(os.scandir(sub.path))
            except Exception: pass
        for e in entries:
            try:
                if not e.is_file(follow_symlinks=False): continue
                name = e.name.lower()
                if name.endswith(SKIP) or os.path.splitext(name)[1] not in EXTS: continue
                st = e.stat()
            except Exception:
                continue
            if st.st_mtime < self.started - 5:            # only files written since Buddy started
                continue
            rec = self.seen.get(e.path)
            if rec is None:
                self.seen[e.path] = [st.st_size, now, 0, False]
                continue
            if rec[3]:
                if st.st_size != rec[0]:                  # overwritten by a new export: announce again later
                    self.seen[e.path] = [st.st_size, now, 0, False]
                continue
            if st.st_size == rec[0] and st.st_size > 0:
                rec[2] += 1
            else:
                rec[0], rec[2] = st.st_size, 0
            if rec[2] >= 2 and self._unlocked(e.path):    # same size for ~6 s and not held open by the writer
                rec[3] = True
                self._emit("export", e.name)

    @staticmethod
    def _unlocked(path):
        try:
            with open(path, "ab"):
                return True
        except Exception:
            return False

    def _loop(self):
        while True:
            now = time.time()
            try:
                if self.on:
                    for f in self.folders:
                        if os.path.isdir(f):
                            self._scan_folder(f, now)
                if self.procs_on:
                    cur = processes()
                    for pid, n in cur.items():
                        self.running.setdefault(pid, (n, now))
                    for pid in list(self.running):
                        if pid not in cur:
                            n, t0 = self.running.pop(pid)
                            if now - t0 > 45:                       # ignore quick little commands
                                self._emit("proc", PROCS[n])
                else:
                    self.running = {}
                if len(self.seen) > 5000:
                    self.seen = {k: v for k, v in self.seen.items() if not v[3]}
            except Exception:
                pass
            time.sleep(3)
