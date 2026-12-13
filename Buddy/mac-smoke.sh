#!/bin/bash
# Buddy's smoke tests on a Mac, after build-mac.sh. Everything runs in a throwaway home folder.
#   1. the macOS layer + the buddy itself from source (tools/mac_test.py): windows, click-through, perch, peek, menu bar…
#   2. the Claude hook (the native helper): labels, folders, the Notification filter, session end
#   3. Connect to Claude: hooks go into settings.json and the written command really runs
#   4. Buddy.app: the walking buddy starts, stays up, one copy only, friends join, the panel opens
#   5. Buddy.app --uninstall takes the hooks out again
# Screenshots + logs: $SHOTS (default build/mac/shots). Exit code 1 if anything failed.
set -uo pipefail
cd "$(dirname "$0")"
HERE="$PWD"
APP="$HERE/dist-mac/Buddy.app"; EXE="$APP/Contents/MacOS/Buddy"
PYV="$HERE/.venv-mac/bin/python"
SHOTS="${SHOTS:-$HERE/build/mac/shots}"; mkdir -p "$SHOTS"
fail=0
ok() { echo "PASS  $1"; }
bad() { echo "FAIL  $1"; fail=1; }
tmo() { perl -e 'alarm shift; exec @ARGV' "$@"; }
REALHOME="$HOME"
export HOME="$(mktemp -d)/home"; mkdir -p "$HOME"
CRAB="$HOME/.claude/crab"

echo "── 1. macOS layer + buddy from source"
tmo 240 "$PYV" "$HERE/tools/mac_test.py" "$HERE" "$SHOTS" || fail=1
rm -rf "$HOME/.claude"; mkdir -p "$HOME"

echo "── 2. Claude hook"
HOOK="$(find "$APP" -name buddy-hook -type f | head -1)"
[ -x "$HOOK" ] && ok "hook inside Buddy.app ($HOOK)" || bad "hook inside Buddy.app"
S="$CRAB/sessions/t-1.json"
printf '%s' '{"session_id":"t-1","hook_event_name":"UserPromptSubmit","prompt":"<system-reminder>secret notes</system-reminder> Make a reel about café ☕ with many many words so it gets cut short","cwd":"/Users/x/projects/my-app/","tool_input":{"prompt":"not this"}}' | "$HOOK" working
"$PYV" - "$S" <<'EOF' && ok "hook: working + label + folder" || bad "hook: working + label + folder ($(cat "$S" 2>/dev/null))"
import json, sys
j = json.load(open(sys.argv[1], encoding="utf-8"))
print(j)
assert j["state"] == "working" and j["folder"] == "my-app" and j["id"] == "t-1"
assert j["label"].startswith("Make a reel about café ☕") and "secret" not in j["label"] and len(j["label"]) <= 48
EOF
printf '%s' '{"session_id":"t-1","hook_event_name":"Notification","message":"Claude finished the task"}' | "$HOOK" asking
grep -q '"state":"working"' "$S" && ok "hook: unrelated notification ignored" || bad "hook: unrelated notification ($(cat "$S"))"
printf '%s' '{"session_id":"t-1","hook_event_name":"Notification","message":"Claude needs your permission to use Bash"}' | "$HOOK" asking
grep -q '"state":"asking"' "$S" && grep -q 'Make a reel' "$S" && ok "hook: permission -> asking, label kept" || bad "hook: asking ($(cat "$S"))"
printf '%s' '{"session_id":"t-1"}' | "$HOOK" end
[ ! -f "$S" ] && ok "hook: session end removes it" || bad "hook: session end"
printf '' | "$HOOK" working; [ -f "$CRAB/sessions/unknown.json" ] && ok "hook: empty input survives" || bad "hook: empty input"
rm -rf "$HOME/.claude"; mkdir -p "$HOME"

echo "── 3. Connect to Claude"
mkdir -p "$HOME/.claude"; printf '%s' '{"model":"opus","hooks":{"Stop":[{"hooks":[{"type":"command","command":"echo mine"}]}]}}' > "$HOME/.claude/settings.json"
"$PYV" - "$HERE" "$(dirname "$HOOK")/.." <<'EOF' && ok "connect: hooks written, own settings kept, command runs" || bad "connect"
import json, os, subprocess, sys
sys.path.insert(0, sys.argv[1])
import buddy_connect as c
c.HERE = os.path.realpath(sys.argv[2])
r = c.connect(); print(r)
assert r["ok"], r
st = c.status(); print(st)
assert st["connected"], st
s = json.load(open(c.SETTINGS))
assert s["model"] == "opus" and any(h["command"] == "echo mine" for g in s["hooks"]["Stop"] for h in g["hooks"])
cmd = s["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"]; print(cmd)
subprocess.run(["/bin/sh", "-c", cmd], input=b'{"session_id":"c-1","cwd":"/tmp/proj"}', timeout=10)
assert json.load(open(os.path.join(c.HOME, "sessions", "c-1.json")))["state"] == "working"
EOF

echo "── 4. Buddy.app"
printf '%s' '{"playfulness": 3, "friends": ["frog"], "character": "crab"}' > "$CRAB/config.json"
printf '{"id":"s-ask","state":"asking","label":"Test session","folder":"demo","t":%s000}' "$(date +%s)" > "$CRAB/sessions/s-ask.json"
BUDDY_TRACE=1 "$EXE" --pet >"$SHOTS/pet.log" 2>&1 &
PET=$!
sleep 18
kill -0 $PET 2>/dev/null && ok "Buddy.app --pet starts and stays up" || bad "Buddy.app --pet ($(tail -20 "$SHOTS/pet.log"))"
screencapture -x "$SHOTS/05-app-buddy.png"
"$PYV" - "$CRAB/trace-0.json" <<'EOF' && ok "trace: window found, on a screen, session seen" || bad "trace ($(cat "$CRAB/trace-0.json" 2>/dev/null))"
import json, sys
t = json.load(open(sys.argv[1])); print(t)
assert t["window"] and t["mons"] and t["sessions"] >= 1
assert any(m[0] <= t["x"] <= m[2] for m in t["mons"])
EOF
tmo 15 "$EXE" --pet >/dev/null 2>&1; [ $? -ne 142 ] && kill -0 $PET 2>/dev/null && ok "a second copy exits, the first keeps running" || bad "single instance"
pgrep -f "Buddy --pet --friend 1" >/dev/null && ok "friend joins (Buddy --pet --friend 1)" || bad "friend joins ($(ps ax | grep -i buddy | head -5))"
"$EXE" >"$SHOTS/panel.log" 2>&1 &
PANEL=$!
sleep 15
kill -0 $PANEL 2>/dev/null && ok "panel opens and stays up" || bad "panel ($(tail -20 "$SHOTS/panel.log"))"
screencapture -x "$SHOTS/06-app-panel.png"
tmo 15 "$EXE" >/dev/null 2>&1; [ $? -ne 142 ] && ok "a second panel just brings the first forward" || bad "second panel"
kill $PANEL 2>/dev/null
ERR="$CRAB/crab-error.log"
[ ! -s "$ERR" ] && ok "Buddy.app logged no errors" || bad "errors logged: $(tail -30 "$ERR")"
kill $PET 2>/dev/null; sleep 2; pkill -f "Buddy --pet" 2>/dev/null || true

echo "── 5. uninstall"
"$PYV" - "$HERE" "$(dirname "$HOOK")/.." <<'EOF' >/dev/null
import os, sys
sys.path.insert(0, sys.argv[1]); import buddy_connect as c; c.HERE = os.path.realpath(sys.argv[2]); c.connect()
EOF
mkdir -p "$HOME/Library/LaunchAgents"; touch "$HOME/Library/LaunchAgents/com.alva.buddy.plist"
tmo 30 "$EXE" --uninstall
grep -q buddy-hook "$HOME/.claude/settings.json" && bad "uninstall left hooks" || ok "uninstall takes the hooks out"
[ ! -f "$HOME/Library/LaunchAgents/com.alva.buddy.plist" ] && ok "uninstall removes start-at-login" || bad "uninstall start-at-login"

export HOME="$REALHOME"
exit $fail
