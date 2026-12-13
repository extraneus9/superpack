"""Stats: what happened each day, for the diary and the achievements.
Counts only HOW the PC is used (minutes active, which app is in front by name, pets, throws...),
never what you type, read or copy. One small file per day in ~/.claude/crab/days/, lifetime totals in stats.json."""
import json, os, time

COUNTERS = ("pets", "pokes", "throws", "hard_throws", "sick", "angry", "feeds", "fav_feeds", "fetches",
            "sessions_done", "exports", "reminders", "shakes", "screenshots", "dances")


def today_key(t=None):
    return time.strftime("%Y-%m-%d", time.localtime(t or time.time()))


class Stats:
    def __init__(self, home):
        self.dir = os.path.join(home, "days")
        self.tot_path = os.path.join(home, "stats.json")
        os.makedirs(self.dir, exist_ok=True)
        self.key = today_key()
        self.day = self._load_day(self.key)
        try:
            self.tot = json.load(open(self.tot_path, encoding="utf-8"))
        except Exception:
            self.tot = {}
        self.tot.setdefault("counts", {}); self.tot.setdefault("chars", []); self.tot.setdefault("days", [])
        self.tot.setdefault("ach", {}); self.tot.setdefault("max_friends", 0); self.tot.setdefault("max_active", 0)
        self.tot.setdefault("flags", {})
        self.dirty, self.saved, self.min_t, self.streak = False, 0, 0, 0

    # ------------------------------------------------------------ files
    def _load_day(self, key):
        try:
            d = json.load(open(os.path.join(self.dir, key + ".json"), encoding="utf-8"))
        except Exception:
            d = {}
        d.setdefault("date", key); d.setdefault("active_min", 0); d.setdefault("apps", {})
        d.setdefault("first", None); d.setdefault("last", None); d.setdefault("foods", {})
        d.setdefault("chars", []); d.setdefault("weather", []); d.setdefault("longest", 0)
        d.setdefault("late", False); d.setdefault("early", False); d.setdefault("bond", {})
        d.setdefault("ach", [])
        for c in COUNTERS:
            d.setdefault(c, 0)
        return d

    def save(self, force=False):
        if not (self.dirty and (force or time.time() - self.saved > 20)):
            return
        for path, data in ((os.path.join(self.dir, self.key + ".json"), self.day), (self.tot_path, self.tot)):
            try:
                json.dump(data, open(path + ".tmp", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                os.replace(path + ".tmp", path)
            except Exception:
                pass
        self.dirty, self.saved = False, time.time()

    def roll(self):
        """New day: save yesterday, start a fresh page."""
        k = today_key()
        if k != self.key:
            self.save(force=True)
            self.key, self.day, self.streak = k, self._load_day(k), 0

    # ------------------------------------------------------------ counting
    def inc(self, what, n=1, extra=None):
        self.roll()
        self.day[what] = self.day.get(what, 0) + n
        c = self.tot["counts"]; c[what] = c.get(what, 0) + n
        if what in ("feeds", "fav_feeds") and extra:
            self.day["foods"][extra] = self.day["foods"].get(extra, 0) + n
        self.dirty = True

    def flag(self, name):
        self.tot["flags"][name] = True; self.dirty = True

    def minute(self, now, active, app, char, weather=None, friends=0, bond=None):
        """Called every second; books one minute at a time."""
        self.roll()
        d, t = self.day, self.tot
        if char and char not in d["chars"]: d["chars"].append(char)
        if char and char not in t["chars"]: t["chars"].append(char); self.dirty = True
        if friends > t["max_friends"]: t["max_friends"] = friends; self.dirty = True
        if bond: d["bond"] = bond
        if now - self.min_t < 60:
            return
        self.min_t = now
        if weather and weather not in d["weather"]:
            d["weather"].append(weather)
        if not active:
            self.streak = 0
            return
        lt = time.localtime(now)
        hm = time.strftime("%H:%M", lt)
        d["first"] = d["first"] or hm
        d["last"] = hm
        d["active_min"] += 1
        self.streak += 1
        d["longest"] = max(d["longest"], self.streak)
        if lt.tm_hour >= 23 or lt.tm_hour < 4: d["late"] = True
        if 4 <= lt.tm_hour < 6: d["early"] = True
        if app and app != "self":
            d["apps"][app] = d["apps"].get(app, 0) + 1
        if self.key not in t["days"]:
            t["days"].append(self.key)
        t["max_active"] = max(t["max_active"], d["active_min"])
        self.dirty = True
        self.save()

    # ------------------------------------------------------------ reading
    def days(self):
        try:
            return sorted((f[:-5] for f in os.listdir(self.dir) if f.endswith(".json")), reverse=True)
        except Exception:
            return []

    def get_day(self, key):
        return self.day if key == self.key else self._load_day(key)
