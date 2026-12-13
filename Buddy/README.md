# Buddy

A little pixel pet that lives on your Windows taskbar. It walks, climbs your windows, hides behind them, and reacts
when you pet it, throw it or feed it. Each of its 15 characters has its own personality, and the friendship you build
makes it grow. If you use Claude Code, Buddy can also act out your sessions: it runs over when one needs you and
celebrates when one finishes. Windows only. Made by alva.

## Run it from source
Needs Python 3.10+ and: `pip install pywebview pystray pillow`

    pythonw panel.pyw        # the control panel (it starts the buddy)
    pythonw crab.pyw         # just the buddy

## Build it
    bash build.sh            # → dist/Buddy/Buddy.exe (also needs: pip install pyinstaller)

`build.sh` first compiles the three small native helpers in `helper/` with the C# compiler that ships with Windows.

## Where things are
- `buddy_pet.py` — the buddy itself: drawing, physics, throws, reactions, windows it climbs, the tray icon
- `buddy_panel.py` + `panel.html` — the control panel
- `buddy_mind.py` + `mind/` — the lines it puts together on its own, per language
- `lines/` — everything it says, in 7 languages; `traits/` — each character's personality
- `characters/` — one JSON per character (pixel art + colours). Drop in a new one and it shows up.
- `buddy_bond.py`, `buddy_achieve.py`, `buddy_diary.py`, `buddy_toys.py` — friendship, badges, diary, snacks and toys
- `buddy_connect.py` + `helper/buddy-hook.cs` — the optional Claude Code link (backs up your settings first)
- `helper/buddy-keeper.cs` — restarts the buddy if it ever crashes; `helper/gamewatch.cs` — hides it while you play

Everything it keeps (settings, friendship, diary) lives in `%USERPROFILE%\.claude\crab`. It never records what you
type, window titles or what you copy.

Change anything you like — that's the point.
