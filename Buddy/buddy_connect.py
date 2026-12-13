"""Connect Buddy to Claude Code: adds Buddy's hook to ~/.claude/settings.json (with a backup first),
or removes it again. Touches only Buddy's own entries; everything else in the file stays as it is."""
import json, os, shlex, shutil, stat, sys, time
from buddy_os import data_dir

FROZEN = getattr(sys, "frozen", False)
HERE = data_dir(FROZEN)
MAC = sys.platform == "darwin"
CLAUDE = os.path.join(os.path.expanduser("~"), ".claude")
SETTINGS = os.path.join(CLAUDE, "settings.json")
HOME = os.path.join(CLAUDE, "crab")
HOOK_NAME = "buddy-hook" if MAC else "buddy-hook.exe"     # macOS: a small native program built from helper/buddy-hook.c
HOOK_DST = os.path.join(HOME, HOOK_NAME)
MARKS = ("buddy-hook", "crab-hook")          # our entries (crab-hook = the old Node version)

EVENTS = [("UserPromptSubmit", None, "working"), ("PostToolUse", "*", "working"),
          ("PreToolUse", "AskUserQuestion|ExitPlanMode", "asking"), ("Notification", None, "asking"),
          ("Stop", None, "done"), ("SessionEnd", None, "end")]


def _hook_src():
    for p in (os.path.join(HERE, "assets", HOOK_NAME), os.path.join(HERE, "_internal", "assets", HOOK_NAME)):
        if os.path.exists(p):
            return p
    return None


def _cmd_path():
    """A path every shell runs as-is (bash, cmd, PowerShell): no quotes needed, so no spaces."""
    if MAC:
        return shlex.quote(HOOK_DST)
    import ctypes
    d = HOME
    if " " in d:                                       # shorten the folders only; the file name stays readable
        buf = ctypes.create_unicode_buffer(520)
        if ctypes.windll.kernel32.GetShortPathNameW(d, buf, 520):
            d = buf.value
    return (d.rstrip("\\/") + "/buddy-hook.exe").replace("\\", "/")


def _ours(h):
    return any(m in str(h.get("command", "")) for m in MARKS)


def _load():
    if not os.path.exists(SETTINGS):
        return {}
    with open(SETTINGS, encoding="utf-8") as fh:
        txt = fh.read()
    return json.loads(txt) if txt.strip() else {}


def _strip(data):
    hooks = data.get("hooks") or {}
    for ev in list(hooks):
        groups = []
        for g in hooks[ev] or []:
            hs = [h for h in g.get("hooks", []) if not _ours(h)]
            if hs:
                groups.append(dict(g, hooks=hs))
        if groups:
            hooks[ev] = groups
        else:
            del hooks[ev]
    if "hooks" in data:
        if hooks: data["hooks"] = hooks
        else: del data["hooks"]
    return data


def _save(data):
    tmp = SETTINGS + ".buddy-tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
    os.replace(tmp, SETTINGS)


def _backup():
    if os.path.exists(SETTINGS):
        os.makedirs(HOME, exist_ok=True)
        dst = os.path.join(HOME, "settings-backup-" + time.strftime("%Y%m%d-%H%M%S") + ".json")
        shutil.copy2(SETTINGS, dst)
        return dst
    return None


def status():
    out = {"claude": os.path.isdir(CLAUDE), "connected": False, "old": False, "error": None}
    try:
        data = _load()
    except Exception:
        out["error"] = "unreadable"
        return out
    cmds = [h.get("command", "") for gs in (data.get("hooks") or {}).values() for g in gs or [] for h in g.get("hooks", [])]
    have = {ev for ev, gs in (data.get("hooks") or {}).items() for g in gs or [] for h in g.get("hooks", []) if "buddy-hook" in h.get("command", "")}
    out["connected"] = have >= {e[0] for e in EVENTS} and os.path.exists(HOOK_DST)
    out["old"] = any("crab-hook" in c for c in cmds)
    return out


def connect():
    src = _hook_src()
    if not src:
        return {"ok": False, "why": "missing"}
    try:
        data = _load()
    except Exception:
        return {"ok": False, "why": "unreadable"}       # never overwrite a settings file we can't read
    os.makedirs(HOME, exist_ok=True)
    os.makedirs(CLAUDE, exist_ok=True)
    try:
        shutil.copy2(src, HOOK_DST)
        if MAC:
            os.chmod(HOOK_DST, os.stat(HOOK_DST).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    except Exception:
        if not os.path.exists(HOOK_DST):
            return {"ok": False, "why": "copy"}
    backup = _backup()
    data = _strip(data)
    hooks = data.setdefault("hooks", {})
    cmd = _cmd_path()
    for ev, matcher, state in EVENTS:
        g = {"hooks": [{"type": "command", "command": f"{cmd} {state}", "timeout": 5}]}
        if matcher:
            g = {"matcher": matcher, **g}
        hooks.setdefault(ev, []).append(g)
    _save(data)
    return {"ok": True, "backup": backup}


def disconnect():
    try:
        data = _load()
    except Exception:
        return {"ok": False, "why": "unreadable"}
    backup = _backup()
    _save(_strip(data))
    return {"ok": True, "backup": backup}
