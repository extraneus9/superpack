# superpack

Free, open-source apps made by alva — built by hand for my own creative work, and shared with anyone who wants them.
No accounts, no ads, nothing sent anywhere. Every app starts clean and is made to be bent to the way you work.

One installer puts them on your computer: pick all of them or only the ones you want.

**New apps are added all the time.** Watch or star this repo to see each one as it lands.

## The apps

| App | What it does | Runs on |
|---|---|---|
| [**the player**](./the%20player) | Plays every video and audio format. | Windows · Mac |
| [**Foldernator**](./Foldernator) | A file explorer with status colours and themes. | Windows · Mac |
| [**The Prompterinator**](./The%20Prompterinator) | A teleprompter that follows your voice. | Windows · Mac |
| [**No More Writing**](./No%20More%20Writing) | Talk instead of typing. | Windows · Mac |
| [**bloom**](./bloom) | Your notifications, redesigned, with your sound. | Windows |
| [**FrameHUD**](./FrameHUD) | Your FPS and PC stats over any game. | Windows |
| [**DepthMotion**](./DepthMotion) | Real footage in, pure motion out. | Windows |
| [**Sentinel**](./Sentinel) | A free antivirus that catches and quarantines real malware. | Windows |
| [**Buddy**](./Buddy) | A little pixel pet that lives on your taskbar. | Windows · Mac |

### the player
A modern video and audio player that opens anything — MP4, MKV, MOV, AVI, FLAC, WAV and more — in a blink.

- Three looks to choose from: Glass, Edit Bay and alva.
- A home page with your recent videos, downloads and files as a moving showreel. Turn each row on or off.
- Autoplay on or off: files open playing, or paused until you press play.
- Window motion: instant, smooth or cinematic.
- Stays ready in the background, so files open almost instantly.
- File details for any file — streams, colour, HDR, chapters — one click to copy.
- Keyboard shortcuts for everything.

> Can become your video & audio player in Windows.
>
> On Mac: Opens any video or audio file from Finder: right-click › Open With › the player.

**Runs on:** Windows · Mac · **Code:** [`the player/`](./the%20player) — its README explains how to run and build it.

### Foldernator
A file explorer for Windows that does what Explorer does — and looks the way you want.

- Status colours on folders, so you see where every project stands at a glance.
- Themes, including a real see-through Liquid Glass — or build your own.
- Choose your folder and icon styles.
- Fluidity: no motion, smooth or liquid.
- Media details for any video or audio file (Ctrl+I).
- Your Quick access pins, Home and This PC, just like Windows.

> Folder colours show in Windows' own Explorer too.
>
> On Mac: Works alongside Finder: same files, same Trash, same tags.

**Runs on:** Windows · Mac · **Code:** [`Foldernator/`](./Foldernator) — its README explains how to run and build it.

### The Prompterinator
A teleprompter that scrolls as you speak. It listens on your PC — nothing goes online.

- Voice follow keeps your place while you talk. Or set a speed and go.
- Mirror the text for a glass prompter, or send it to a second screen.
- Fonts, sizes, colours, margins and the reading band — all adjustable.
- Give every speaker their own colour.
- Countdown, on-screen clock and cues for whoever is reading.
- Opens Word, PDF and Excel scripts.
- Save your setups as templates.

> Voice downloads its speech model (about 460 MB) the first time you turn it on.

**Runs on:** Windows · Mac · **Code:** [`The Prompterinator/`](./The%20Prompterinator) — its README explains how to run and build it.

### No More Writing
Press a key, speak, and your words are typed for you — in any app. It all runs on your PC; nothing is sent anywhere.

- Pick your own shortcut (Ctrl+Alt+W to start).
- It tidies what you said: punctuation, line breaks and lists.
- Speed or accuracy — five levels, from instant to most precise.
- Teach it your words: names, brands and your own expressions.
- Style the recording overlay: theme, colour, size and where it sits.
- Choose your microphone; auto level means you never have to shout.
- Works in several languages.

> Downloads its AI models while it installs (about 5 GB). Fastest with an NVIDIA graphics card.
>
> On Mac: Downloads its AI models while it installs (about 5 GB). Runs on your Mac's own chip; asks once for Microphone and Accessibility.

**Runs on:** Windows · Mac · **Code:** [`No More Writing/`](./No%20More%20Writing) — its README explains how to run and build it.

### bloom
Every notification on your PC arrives in bloom's own style: the icon appears first, the message slides out, and your sound plays.

- 8 designs to choose from, from a glowing pill to an arrow-tipped ribbon.
- Colours: each app's own brand colours, 5 presets, or any colour you pick.
- App icons your way: shape, background and logo size.
- Your own sound: drop any audio file on the window; volume up to 150%.
- Where it appears and how long it stays (or the same as Windows).
- Long messages: grow to fit, or only the essentials.
- One switch hides Windows' own popup for every app, and turning it off puts it all back.

> Windows only. Runs quietly next to the clock.

**Runs on:** Windows · **Code:** [`bloom/`](./bloom) — its README explains how to run and build it.

### FrameHUD
A small overlay that shows how your game is really running: frames per second, frame time and your PC's vitals, right on top of the game.

- FPS, frame time and 1% lows for DirectX, OpenGL and Vulkan games.
- GPU use, temperature, VRAM, power and clock; CPU and RAM.
- Ping to the game's own server, found automatically.
- Pick which stats show, their labels and their order.
- Your font, colours, opacity and outline; one row or a list.
- Any corner of any monitor, or drag it where you want.
- Hotkeys: Ctrl+Shift+F10 show/hide, F11 move, F12 settings.

> Windows only. Counting frames needs admin: tick Start with Windows and it never asks again. GPU stats need an NVIDIA graphics card.

**Runs on:** Windows · **Code:** [`FrameHUD/`](./FrameHUD) — its README explains how to run and build it.

### DepthMotion
Turns any clip into motion references for AI video: the bodies, timing and camera of a real scene, without its faces, clothes or set — so Seedance, Kling or a depth ControlNet moves like the real thing.

- Clay pass: a grey clay render, made for Seedance 2.5's blockout (white model) reference.
- People in colour: it follows each person, even ones who walk in later, and you pick their colours.
- New location: the same motion in a new Blender set (ruins, studio or street), through the clip's own camera.
- Depth for Kling, Wan VACE and ControlNets, plus normal maps and 16-bit frames for Blender or Resolve.
- Trim to the action, and isolate the subjects so only their motion is copied.
- A library of your scenes, with Foldernator's status colours.
- Light on your PC: it runs beside your open apps and pauses if your PC needs memory. Nothing is uploaded.

> Windows only. Needs an NVIDIA graphics card; downloads its AI engine once (about 3 GB). New location needs Blender (free). Best quality is for non-commercial use; Fast is free for any use.

**Runs on:** Windows · **Code:** [`DepthMotion/`](./DepthMotion) — its README explains how to run and build it.

### Sentinel
A lightweight antivirus that scans files and folders, watches for threats as they land, and moves anything dangerous into quarantine — on by default, nothing uploaded unless you ask.

- Scan any file or folder, or drop something in and let it check on the spot.
- Real-time guard: watches a folder and catches threats the moment they appear.
- Catches and quarantines on its own — the threat is moved out of reach, not just flagged.
- Safe Install: run an installer under close watch, so anything it tries is caught live.
- Optional online check: paste your own free VirusTotal key to compare against 70+ engines.
- Optional deep rules: fetches a large community threat-rule pack on demand.
- Light on your PC: a plain Python engine, no account, no telemetry, nothing sent out.

> Windows only. The online check is optional and needs your own free VirusTotal key. It never replaces Windows Security — run it alongside.

**Runs on:** Windows · **Code:** [`Sentinel/`](./Sentinel) — its README explains how to run and build it.

### Buddy
A pixel companion that walks along your taskbar, climbs your windows and reacts to you: pet it, throw it, feed it. If you use Claude Code, it also acts out your sessions, running over when one needs you.

- 15 characters, each with its own personality, voice and way of moving, in any colour you pick.
- Pet it, drag it, throw it: it bounces off your screen edges and lands on your windows.
- A friendship that grows: it starts tiny and grows as your bond does, and each character keeps its own.
- Snacks, a ball to play fetch with, 26 badges and a diary it writes about your day.
- Claude Code sessions: it runs to you when one needs you and celebrates when one finishes (one click to connect, one to undo).
- Talks in 7 languages, with jokes and thoughts of its own; choose how playful it is.
- Stays out of the way: hides when a game is open, and uses very little of your PC.

> Windows and Mac. Starts when you sign in; one switch in its panel turns that off. On a Mac it lives in the menu bar. The Claude Code part is optional: without it, Buddy is simply a pet.

**Runs on:** Windows · Mac · **Code:** [`Buddy/`](./Buddy) — its README explains how to run and build it.

## What else is in here
- [`installer/`](./installer) — the superpack setup window (the screen where you pick your apps), for Windows and Mac.
- [`mac/`](./mac) and [`.github/`](./.github) — how the Mac versions are built, on GitHub's own Macs.

## Licence
MIT — use it, learn from it, change it, build your own version. See [LICENSE](./LICENSE).
