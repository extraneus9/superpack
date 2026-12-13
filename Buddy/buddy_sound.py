"""Buddy sounds: tiny pixel blips synthesized in code (no audio files, nothing to license).
Each character has a signature sound and a babble pitch. Volume is baked into cached WAVs."""
import math, os, random, struct, threading, time, wave, hashlib

try:
    import winsound
except Exception:          # not Windows
    winsound = None
import subprocess, sys
AFPLAY = sys.platform == "darwin" and os.path.exists("/usr/bin/afplay")    # macOS plays the same WAVs with afplay

SR = 22050
SIG = {"crab": "click", "ghost": "woo", "cat": "meow", "frog": "ribbit", "robot": "beep", "slime": "blorp",
       "duck": "quack", "octopus": "blub", "mushroom": "pop", "dino": "rawr", "penguin": "squeak", "camera": "shutter",
       "bunny": "squeak", "munch": "chomp", "pacman": "chomp", "phantom": "woo", "blinky": "woo", "pinky": "woo",
       "inky": "woo", "clyde": "woo"}
PITCH = {"crab": 1.0, "ghost": 1.3, "cat": 1.2, "frog": 0.8, "robot": 0.9, "slime": 0.7, "duck": 1.1, "octopus": 1.0,
         "mushroom": 1.4, "dino": 0.6, "penguin": 1.25, "camera": 1.0, "bunny": 1.5, "munch": 1.1, "pacman": 1.15,
         "phantom": 1.2, "blinky": 0.95, "pinky": 1.35, "inky": 1.15, "clyde": 0.85}
# reaction kind -> sound
REACT = {"poke": "pop", "boing": "boing", "flip": "boing", "dodge": "whoosh", "spin": "whoosh", "faint": "dizzy",
         "giggle": "squeak", "blush": "squeak", "hide": "squeak", "bonk": "thud", "love": "hearts", "pet": "hearts",
         "annoyed": "sulk", "angry": "angry", "sulk": "sulk", "land": "thud", "wall": "thud", "ceil": "thud",
         "fly": "whoosh", "dizzy": "dizzy", "sick": "sick", "nailed": "tada", "faceplant": "thud", "copy": "click",
         "cheese": "shutter", "shout": "alert", "startle": "squeak", "mimic": "typing", "trip": "thud",
         "wobble": "squeak"}
NAMES = ["pop", "click", "boing", "thud", "whoosh", "squeak", "hearts", "alert", "done", "tada", "angry", "chomp",
         "quack", "beep", "ribbit", "rawr", "meow", "shutter", "woo", "blorp", "blub", "sick", "dizzy", "sulk",
         "typing", "reminder"]


# ---------------------------------------------------------------- synthesis
def _env(n, i, attack=0.004, decay=None):
    t = i / SR
    a = min(1.0, t / attack) if attack else 1.0
    if decay:
        a *= math.exp(-t / decay)
    tail = min(1.0, (n - i) / (SR * 0.006))          # no click at the end
    return a * tail


def _sweep(f0, f1, dur, shape="sine", decay=None, vib=0.0, vibf=0.0, sq=0.0):
    n = int(SR * dur); out = []; ph = 0.0
    for i in range(n):
        k = i / max(1, n - 1)
        f = f0 + (f1 - f0) * k
        if vib: f *= 1 + vib * math.sin(2 * math.pi * vibf * i / SR)
        ph += 2 * math.pi * f / SR
        s = math.sin(ph)
        if shape == "square" or sq:
            q = 1.0 if s >= 0 else -1.0
            s = q if shape == "square" else (1 - sq) * s + sq * q
        out.append(s * _env(n, i, decay=decay))
    return out


def _noise(dur, decay=0.05, smooth=1):
    n = int(SR * dur); out = []; prev = 0.0
    for i in range(n):
        v = random.uniform(-1, 1)
        prev = prev + (v - prev) / smooth
        out.append(prev * _env(n, i, decay=decay))
    return out


def _gap(dur):
    return [0.0] * int(SR * dur)


def _mix(a, b, wb=0.5):
    n = max(len(a), len(b))
    a = a + [0.0] * (n - len(a)); b = b + [0.0] * (n - len(b))
    return [x * (1 - wb) + y * wb for x, y in zip(a, b)]


def _notes(freqs, each, last=None, shape="sine", sq=0.25):
    out = []
    for i, f in enumerate(freqs):
        d = last if (last and i == len(freqs) - 1) else each
        out += _sweep(f, f, d, shape, decay=d * 0.6, sq=sq)
    return out


def synth(name, p=1.0):
    if name == "pop": return _sweep(900 * p, 380 * p, 0.07, decay=0.04)
    if name == "click": return _mix(_noise(0.03, 0.006), _sweep(2200 * p, 1800 * p, 0.03, decay=0.01), 0.5)
    if name == "boing": return _sweep(220 * p, 760 * p, 0.17, vib=0.08, vibf=28, sq=0.2)
    if name == "thud": return _mix(_sweep(130, 55, 0.12, decay=0.05), _noise(0.05, 0.015, 4), 0.3)
    if name == "whoosh": return [s * math.sin(math.pi * i / (SR * 0.26)) for i, s in enumerate(_noise(0.26, None, 6))]
    if name == "squeak": return _sweep(1250 * p, 1850 * p, 0.08, decay=0.06)
    if name == "hearts": return _notes([1047 * p, 1319 * p, 1568 * p], 0.06, 0.14)
    if name == "alert": return _notes([880, 660, 880, 660], 0.09, sq=0.4)
    if name == "done": return _notes([784, 1047, 1319], 0.08, 0.28)
    if name == "tada": return _notes([523, 659, 784, 1047], 0.06, 0.25)
    if name == "angry": return [s * (0.6 + 0.4 * math.sin(2 * math.pi * 18 * i / SR)) for i, s in enumerate(_sweep(115, 95, 0.22, "square"))]
    if name == "chomp": return _sweep(300 * p, 520 * p, 0.06, sq=0.6) + _sweep(520 * p, 300 * p, 0.06, sq=0.6)
    if name == "quack": return _mix(_sweep(620 * p, 380 * p, 0.14, sq=0.7, decay=0.12), _noise(0.14, 0.08, 3), 0.25)
    if name == "beep": return _sweep(1000 * p, 1000 * p, 0.07, "square") + _gap(0.03) + _sweep(1320 * p, 1320 * p, 0.07, "square")
    if name == "ribbit": return [s * (0.5 + 0.5 * math.sin(2 * math.pi * 42 * i / SR)) for i, s in enumerate(_sweep(260 * p, 220 * p, 0.2, sq=0.5))]
    if name == "rawr": return _mix(_sweep(160 * p, 85 * p, 0.32, sq=0.5, vib=0.06, vibf=30), _noise(0.32, 0.2, 3), 0.35)
    if name == "meow": return _sweep(620 * p, 880 * p, 0.12, vib=0.02, vibf=7) + _sweep(880 * p, 520 * p, 0.18, vib=0.02, vibf=7, decay=0.15)
    if name == "shutter": return _noise(0.025, 0.006) + _gap(0.05) + _noise(0.035, 0.01)
    if name == "woo": return _sweep(360 * p, 520 * p, 0.25, vib=0.04, vibf=6) + _sweep(520 * p, 340 * p, 0.3, vib=0.04, vibf=6, decay=0.2)
    if name == "blorp": return _sweep(320 * p, 140 * p, 0.2, vib=0.15, vibf=22)
    if name == "blub": return _sweep(480 * p, 900 * p, 0.07, decay=0.05) + _gap(0.03) + _sweep(520 * p, 980 * p, 0.07, decay=0.05)
    if name == "sick": return _sweep(420, 190, 0.42, vib=0.1, vibf=9, sq=0.2)
    if name == "dizzy": return [math.sin(2 * math.pi * (520 + 200 * math.sin(2 * math.pi * 8 * i / SR)) * i / SR) * _env(int(SR * .5), i, decay=0.35) for i in range(int(SR * 0.5))]
    if name == "sulk": return _sweep(210 * p, 150 * p, 0.16, sq=0.4, decay=0.1)
    if name == "typing": return (_noise(0.02, 0.004) + _gap(0.06)) * 3
    if name == "reminder": return _notes([988, 1319, 988, 1319], 0.1, 0.25)
    return _sweep(600, 600, 0.05)


def babble(text, p=1.0, seed=None):
    """Gibberish 'talking' with the character's pitch: one blip per few letters, capped."""
    rnd = random.Random(seed if seed is not None else text)
    n = max(2, min(10, len(text) // 3))
    out = []
    for _ in range(n):
        f = 380 * p * rnd.uniform(0.85, 1.25)
        out += _sweep(f, f * rnd.uniform(0.92, 1.08), 0.045, sq=0.35, decay=0.035) + _gap(0.018)
    return out


# ---------------------------------------------------------------- player
class Sound:
    def __init__(self, home):
        self.dir = os.path.join(home, "sfx")
        os.makedirs(self.dir, exist_ok=True)
        self.enabled, self.volume, self.babble_on = False, 60, True
        self.last = 0.0
        self.lock = threading.Lock()

    def set(self, enabled, volume, babble_on):
        self.enabled, self.volume, self.babble_on = bool(enabled), max(0, min(100, int(volume))), bool(babble_on)

    def _file(self, key, make):
        vol = int(round(self.volume / 10.0)) * 10
        path = os.path.join(self.dir, f"{key}_v{vol}.wav")
        if not os.path.exists(path):
            samples = make()
            g = (vol / 100.0) ** 1.6 * 0.55                     # perceptual-ish curve, never full scale
            tmp = path + ".tmp"
            with wave.open(tmp, "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
                w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, s * g)) * 32767)) for s in samples))
            os.replace(tmp, path)
        return path

    def _play(self, key, make, force=False):
        if not (winsound or AFPLAY) or (not self.enabled and not force) or self.volume <= 0:
            return
        now = time.time()
        if now - self.last < 0.12 and not force:
            return
        self.last = now

        def go():
            try:
                with self.lock:
                    f = self._file(key, make)
                if winsound:
                    winsound.PlaySound(f, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
                else:
                    self.stop()                    # one sound at a time, like winsound
                    self.proc = subprocess.Popen(["/usr/bin/afplay", f], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass
        threading.Thread(target=go, daemon=True).start()

    def play(self, name, char=None, force=False):
        p = PITCH.get(char, 1.0) if name in ("pop", "squeak", "boing", "chomp", "quack", "beep", "ribbit", "rawr",
                                              "meow", "woo", "blorp", "blub", "sulk", "click") else 1.0
        self._play(f"{name}_{int(p * 100)}", lambda: synth(name, p), force)

    def signature(self, char, force=False):
        self.play(SIG.get(char, "pop"), char, force)

    def talk(self, text, char=None):
        if not self.babble_on or not text:
            return
        p = PITCH.get(char, 1.0)
        h = hashlib.md5(text.encode("utf-8")).hexdigest()[:8]
        self._play(f"bab_{int(p * 100)}_{h}", lambda: babble(text, p))

    def stop(self):
        if winsound:
            try: winsound.PlaySound(None, 0)
            except Exception: pass
        p = getattr(self, "proc", None)
        if p and p.poll() is None:
            try: p.terminate()
            except Exception: pass

    def clear_cache(self):
        for f in os.listdir(self.dir):
            if f.startswith("bab_"):
                try: os.remove(os.path.join(self.dir, f))
                except Exception: pass
