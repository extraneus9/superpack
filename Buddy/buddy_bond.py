"""Bond: each character remembers how you treat it. Score -100..100, saved in ~/.claude/crab/bond.json.
Petting and attention raise it, throwing and making it angry lower it. Bad moods fade on their own."""
import json, os, time

GAIN = {"pet": 3.0, "love": 1.5, "poke": 0.4, "together": 1.0, "throw": -1.5, "hard_throw": -3.5,
        "sick": -6.0, "angry": -5.0, "caught": 0.5}
COUNT = {"pet": "pets", "poke": "pokes", "throw": "throws", "hard_throw": "throws", "sick": "sick", "angry": "angry"}
LEVELS = [(-100, "wary"), (-30, "neutral"), (20, "friendly"), (45, "close"), (75, "besties")]
ORDER = ["wary", "neutral", "friendly", "close", "besties"]
NAMES = {"wary": "Wary", "neutral": "New friend", "friendly": "Friendly", "close": "Close friend", "besties": "Besties"}
# the buddy grows as you bond: it starts Tiny and reaches Max only as besties (size range 3..6)
SIZE = {"wary": 3, "neutral": 3, "friendly": 4, "close": 5, "besties": 6}


def next_level(score):
    """(name of the next level, points still needed) or (None, 0) at the top."""
    for lo, name in LEVELS:
        if score < lo:
            return name, lo - score
    return None, 0


def level_of(score):
    lv = "wary"
    for lo, name in LEVELS:
        if score >= lo:
            lv = name
    return lv


class Bond:
    def __init__(self, home):
        self.path = os.path.join(home, "bond.json")
        try:
            self.data = json.load(open(self.path, encoding="utf-8"))
        except Exception:
            self.data = {}
        self.dirty, self.saved = False, time.time()

    def rec(self, char):
        r = self.data.setdefault(char, {})
        for k, v in (("score", 0.0), ("pets", 0), ("pokes", 0), ("throws", 0), ("sick", 0), ("angry", 0),
                     ("met", time.time()), ("days", 0), ("last_day", ""), ("t", time.time())):
            r.setdefault(k, v)
        return r

    def add(self, char, event):
        """Returns (old_level, new_level) so the buddy can react when the bond changes."""
        r = self.rec(char)
        old = level_of(r["score"])
        r["score"] = max(-100.0, min(100.0, r["score"] + GAIN.get(event, 0)))
        if event in COUNT:
            r[COUNT[event]] += 1
        self.dirty = True
        return old, level_of(r["score"])

    def tick(self, char):
        """Called about once a minute: daily 'days together' and slow mood recovery."""
        r = self.rec(char)
        now = time.time()
        hours = (now - r["t"]) / 3600
        r["t"] = now
        if r["score"] < 0:
            r["score"] = min(0.0, r["score"] + 4 * hours)          # forgives you, ~4 points an hour
        # a good friendship never fades: switch characters or leave for weeks, progress stays
        day = time.strftime("%Y-%m-%d")
        if r["last_day"] != day:
            r["last_day"] = day; r["days"] += 1
            r["score"] = min(100.0, r["score"] + GAIN["together"])
        self.dirty = True
        self.save()

    def level(self, char):
        return level_of(self.rec(char)["score"])

    def save(self, force=False):
        if self.dirty and (force or time.time() - self.saved > 10):
            tmp = self.path + ".tmp"
            json.dump(self.data, open(tmp, "w", encoding="utf-8"), indent=1)
            os.replace(tmp, self.path)
            self.dirty, self.saved = False, time.time()

    def reset(self, char=None):
        if char: self.data.pop(char, None)
        else: self.data = {}
        self.dirty = True
        self.save(force=True)
