"""Buddy's live test on a real Mac (run by mac-smoke.sh with the build venv's Python, HOME pointing at a test folder).
Exercises the macOS layer from source: screens, cursor, idle, clipboard counter, the front app, other apps'
windows, the buddy's own window (transparent, click-through, perch on / hide behind a window), the menu-bar icon,
presence notifications and sound. Prints PASS/FAIL lines and takes screenshots into argv[2]."""
import json, os, subprocess, sys, time

HERE, SHOTS = sys.argv[1], sys.argv[2]
sys.path.insert(0, HERE)
os.chdir(HERE)
os.makedirs(SHOTS, exist_ok=True)
fails = []


def ok(name, cond, info=""):
    print(("PASS  " if cond else "FAIL  ") + name + (f"  ({info})" if info else ""), flush=True)
    if not cond:
        fails.append(name)


def shot(name):
    subprocess.run(["screencapture", "-x", os.path.join(SHOTS, name + ".png")], timeout=20)


import Quartz
import AppKit
import buddy_os as o
import buddy_pet as bp

ok("macOS layer loaded", o.IS_MAC and not o.IS_WIN)
b = bp.Buddy(0)                     # first: Tk must create the app object before AppKit is touched


def pump(sec):
    end = time.time() + sec
    while time.time() < end:
        b.root.update()
        time.sleep(0.015)


pump(2)
mons = o.get_monitors()
ok("work areas found", bool(mons) and all(r > l and b > t for l, t, r, b in mons), str(mons))
ok("whole screens found", bool(o.screen_rects()), str(o.screen_rects()))
Quartz.CGWarpMouseCursorPosition((300, 300))
time.sleep(0.3)
c = o.cursor_pos()
ok("cursor position", abs(c[0] - 300) <= 2 and abs(c[1] - 300) <= 2, str(c))
ok("idle seconds", o.user_idle_secs() >= 0, str(o.user_idle_secs()))
t1 = o.input_tick(); t2 = o.input_tick()
ok("input tick steady without input", t1 == t2, f"{t1} {t2}")
ok("caps lock readable", o.caps_on() in (True, False))
n0 = o.clipboard_state()[0]
AppKit.NSPasteboard.generalPasteboard().clearContents()
AppKit.NSPasteboard.generalPasteboard().setString_forType_("buddy", AppKit.NSPasteboardTypeString)
n1, img = o.clipboard_state()
ok("clipboard change counter moves (content never read)", n1 != n0 and not img, f"{n0} -> {n1}")
ok("uptime", 0 < o.uptime_secs() < 10 ** 8, str(int(o.uptime_secs())))
ok("single instance lock", o.single_instance("Local\\Test") and o.instance_running("Local\\Test"))
ok("free name not running", not o.instance_running("Local\\Nobody"))

# a real window to climb on: another app's plain window, low enough on screen to stand on and hide behind
L0, T0, R0, B0 = mons[0]
geo = f"{min(900, R0 - L0 - 200)}x400+{L0 + 100}+{T0 + 260}"
other = subprocess.Popen([sys.executable, "-c",
    "import tkinter as tk; r = tk.Tk(); r.title('Test window'); r.geometry('%s'); r.configure(bg='#3060a0'); "
    "r.after(1500, lambda: (r.lift(), r.focus_force())); r.after(240000, r.destroy); r.mainloop()" % geo])
time.sleep(5)
wins = o.top_windows(set())
ok("other apps' windows listed", bool(wins), str(wins[:3]))
pid, name = o.foreground_exe()
ok("front app name", bool(name), f"{pid} {name}")

pump(3)
ok("buddy window found (NSWindow)", b.hwnd is not None, repr(b.hwnd))
if b.hwnd is not None:
    ok("buddy floats above windows", int(b.hwnd.level()) >= 3, str(b.hwnd.level()))
    ok("buddy on every desktop", int(b.hwnd.collectionBehavior()) & 1 == 1, str(b.hwnd.collectionBehavior()))
ok("menu-bar icon", getattr(b.tray, "item", None) is not None)
ok("presence watching sleep/lock", getattr(b.presence, "_obs", None) is not None)
shot("01-buddy-on-dock")

# click-through: only the buddy's body catches clicks
Quartz.CGWarpMouseCursorPosition((int(b.x), int(b.feet() - b.char["h"] * b.S / 2)))
pump(0.6)
solid = not b.hwnd.ignoresMouseEvents() if b.hwnd is not None else False
Quartz.CGWarpMouseCursorPosition((int(b.x) + 400, int(b.feet()) - 300))
pump(0.6)
through = b.hwnd.ignoresMouseEvents() if b.hwnd is not None else False
ok("clicks land on the buddy, pass through around it", solid and through, f"on body solid={solid}, beside through={through}")

# perch on the Finder window
wins = o.top_windows(o.own_windows(b.hwnd))
if wins:
    h, rect = wins[0]
    L, T, R, B = rect
    ok("window still ok + rect", o.win_ok(h) and o.win_rect(h) == rect, f"{o.win_rect(h)} vs {rect}")
    b.x = b.target = (L + R) / 2
    b.surface = {"hwnd": h, "kind": "perch", "rect": rect, "until": time.time() + 30, "sink": 0, "goal": 0}
    b.yoff, b.vy, b.falling = 0, 0, False
    b.place()
    pump(2)
    ok("perched on the window's top edge", b.surface is not None and abs(b.feet() - T) <= 3, f"feet {b.feet()} top {T}")
    shot("02-perched-on-window")
    b.surface = None
    b.yoff = 0
    pump(1)
    b.cfg["windows"] = True
    went = b.window_antic("peek", time.time())
    pump(2)
    peek = bool(went) and (b.surface or {}).get("kind") == "peek"
    ok("hides behind the window (peek)", peek, f"went={went} surface={(b.surface or {}).get('kind')}")
    if b.hwnd is not None and peek:
        ok("tucked to normal window level", int(b.hwnd.level()) == 0, str(b.hwnd.level()))
    shot("03-peeking-behind-window")
    if peek:
        b.pop_out(time.time())
        pump(1)
        ok("pops out on top again", b.hwnd is None or int(b.hwnd.level()) >= 3)
else:
    ok("perch test (no window to climb)", False)

# presence: a lock notification reaches the queue
from buddy_presence import Presence
p2 = Presence(os.path.join(os.path.expanduser("~"), ".claude", "crab"))
Foundation = __import__("Foundation")
Foundation.NSDistributedNotificationCenter.defaultCenter().postNotificationName_object_userInfo_deliverImmediately_(
    "com.apple.screenIsLocked", None, None, True)
pump(2)
ev = p2.events()
ok("lock notification arrives", "lock" in ev, str(ev))

# sound through afplay
b.sound.enabled = True
b.sound.volume = 20
b.sound.play("pop", "crab", force=True)
pump(1.5)
proc = getattr(b.sound, "proc", None)
ok("sound plays with afplay", proc is not None, str(proc and proc.args))

# reactions + text bubble render
b.set_react("say", 3, "hi from the Mac!")
pump(1.5)
shot("04-speech-bubble")
log = os.path.join(bp.HOME, "crab-error.log")
err = open(log).read() if os.path.exists(log) else ""
ok("no errors logged", not err.strip(), err[-800:])
b.quit()
other.terminate()
print(f"{'ALL PASSED' if not fails else 'FAILED: ' + ', '.join(fails)}")
sys.exit(1 if fails else 0)
