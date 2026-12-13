"""Outfits (seasonal or picked), weather from Open-Meteo (free, no key; only the city the user typed is sent),
and time of day. Accessories are pixel sprites drawn on top of any character."""
import datetime, json, math, os, threading, time, urllib.parse, urllib.request

# palette letters for accessory sprites
APAL = {"R": "#E5484D", "W": "#F4F1EC", "K": "#1B1B1B", "P": "#8E5BD9", "Y": "#F2C14E", "C": "#4FA3F7",
        "G": "#7BD88F", "B": "#4FA3F7", "S": "#FFFFFF", "D": "#2A2A2E", "N": "#3E4A89"}

HATS = {
    "santa": [".....WW.", "...RRWW.", "..RRRR..", ".RRRRRR.", "WWWWWWWW"],
    "witch": ["....K....", "...KKK...", "...KKK...", "..KKPKK..", "KKKKKKKKK"],
    "party": ["..Y..", "..R..", ".RCR.", ".CRC.", "RCRCR"],
    "crown": ["Y.Y.Y", "YYYYY", "YRYCY"],
    "heart": [".R.R.", "RRRRR", ".RRR.", "..R.."],
    "nightcap": ["......W", ".....N.", "...NNN.", ".NNNNN.", "WWWWWWW"],
}
OUTFITS = ["auto", "none", "santa", "witch", "party", "crown", "cap", "heart"]
OUTFIT_NAMES = {"auto": "Seasonal (auto)", "none": "None", "santa": "Santa hat", "witch": "Witch hat",
                "party": "Party hat", "crown": "Crown", "cap": "Black cap", "heart": "Heart"}


def season_outfit(today=None, birthday=""):
    d = today or datetime.date.today()
    if birthday:
        try:
            m, dd = [int(x) for x in birthday.split("-")[-2:]]
            if (d.month, d.day) == (m, dd):
                return "party", True
        except Exception:
            pass
    md = (d.month, d.day)
    if md >= (12, 31) or md <= (1, 1): return "party", False
    if d.month == 12: return "santa", False
    if (10, 15) <= md <= (10, 31): return "witch", False
    if md == (2, 14): return "heart", False
    return None, False


# ---------------------------------------------------------------- weather
WMO = {0: "clear", 1: "clear", 2: "cloud", 3: "cloud", 45: "fog", 48: "fog"}
def wmo_kind(code):
    if code in WMO: return WMO[code]
    if 51 <= code <= 67 or 80 <= code <= 82: return "rain"
    if 71 <= code <= 77 or 85 <= code <= 86: return "snow"
    if code >= 95: return "storm"
    return "cloud"


def geocode(city):
    q = urllib.parse.urlencode({"name": city, "count": 1, "format": "json"})
    with urllib.request.urlopen("https://geocoding-api.open-meteo.com/v1/search?" + q, timeout=8) as r:
        res = (json.load(r).get("results") or [None])[0]
    if not res:
        return None
    return {"name": res.get("name"), "country": res.get("country", ""), "lat": res["latitude"], "lon": res["longitude"]}


class Weather:
    def __init__(self):
        self.state, self.at, self.key, self.busy = None, 0, None, False

    def update(self, cfg):
        """Refresh at most every 30 min in a background thread. Returns the last known state or None."""
        if not cfg.get("weather") or cfg.get("lat") in (None, ""):
            self.state = None
            return None
        key = (cfg.get("lat"), cfg.get("lon"))
        if (time.time() - self.at > 1800 or key != self.key) and not self.busy:
            self.busy, self.key = True, key
            threading.Thread(target=self._fetch, args=key, daemon=True).start()
        return self.state

    def _fetch(self, lat, lon):
        try:
            q = urllib.parse.urlencode({"latitude": lat, "longitude": lon, "current": "temperature_2m,weather_code,is_day"})
            with urllib.request.urlopen("https://api.open-meteo.com/v1/forecast?" + q, timeout=10) as r:
                c = json.load(r)["current"]
            self.state = {"temp": c["temperature_2m"], "kind": wmo_kind(int(c["weather_code"])), "day": bool(c["is_day"])}
            self.at = time.time()
        except Exception:
            self.at = time.time() - 1500          # retry in ~5 min
        finally:
            self.busy = False


def time_of_day(hour=None):
    h = time.localtime().tm_hour if hour is None else hour
    if 23 <= h or h < 6: return "night"
    if h < 11: return "morning"
    if h < 18: return "day"
    return "evening"


def look(cfg, weather):
    """What to wear right now: dict(hat, glasses, scarf, umbrella, particles, sleepy, birthday)."""
    o = cfg.get("outfit", "auto")
    birthday = False
    if o == "auto":
        hat, birthday = season_outfit(birthday=cfg.get("birthday", ""))
    elif o == "none":
        hat = None
    else:
        hat = o
    tod = time_of_day()
    w = weather or {}
    temp = w.get("temp")
    if temp is not None and cfg.get("units") == "F":
        pass  # stored in C always
    out = {"hat": hat, "glasses": False, "scarf": False, "umbrella": False, "particles": None,
           "sleepy": tod == "night", "birthday": birthday, "tod": tod, "weather": w.get("kind"), "temp": temp}
    if cfg.get("weather_looks", True) and w:
        if temp is not None and temp <= 8: out["scarf"] = True
        if temp is not None and temp >= 28 and w.get("day", True) and w.get("kind") == "clear": out["glasses"] = True
        if w.get("kind") in ("rain", "storm"): out["umbrella"] = True; out["particles"] = "rain"
        if w.get("kind") == "snow": out["particles"] = "snow"; out["scarf"] = True
    if tod == "night" and not hat and cfg.get("outfit", "auto") == "auto":
        out["hat"] = "nightcap"
    return out


# ---------------------------------------------------------------- drawing
def draw(cv, rows, ox, oy, pw, ph, eyes, facing, lk, now, win_w):
    """rows: final (mirrored/flipped) sprite rows. eyes: [(col,row)] final eye cells. facing: +1 right / -1 left."""
    if not lk:
        return
    gh, gw = len(rows), len(rows[0])
    body = [(c, r) for r, row in enumerate(rows) for c, k in enumerate(row) if k != "."]
    if not body:
        return
    top = min(r for c, r in body)
    head = [c for c, r in body if r == top]
    hx0, hx1 = min(head), max(head)
    if hx1 - hx0 < 2:                              # pointy top: widen to the row below
        row2 = [c for c, r in body if r == top + 1] or head
        hx0, hx1 = min(row2), max(row2)
    cx = (hx0 + hx1 + 1) / 2

    def sprite(srows, col0, row0, flipx=False):
        for r, row in enumerate(srows):
            if flipx: row = row[::-1]
            for c, k in enumerate(row):
                if k != ".":
                    x0, y0 = ox + (col0 + c) * pw, oy + (row0 + r) * ph
                    cv.create_rectangle(x0, y0, x0 + pw, y0 + ph, fill=APAL.get(k, "#FFFFFF"), outline=APAL.get(k, "#FFFFFF"))

    def cell(c, r, col):
        x0, y0 = ox + c * pw, oy + r * ph
        cv.create_rectangle(x0, y0, x0 + pw, y0 + ph, fill=col, outline=col)

    # scarf: a band where the head meets the body, plus a tail on the back side
    if lk.get("scarf") and eyes:
        er = max(r for c, r in eyes) + 2
        er = min(er, gh - 2)
        span = [c for c, r in body if r == er]
        if span:
            for c in range(min(span), max(span) + 1):
                cell(c, er, "#E5484D" if c % 2 else "#C93A40")
            tail = min(span) if facing > 0 else max(span)
            cell(tail, er + 1, "#E5484D")
    # sunglasses over the eyes
    if lk.get("glasses") and eyes:
        er = min(r for c, r in eyes)
        c0, c1 = min(c for c, r in eyes) - 1, max(c for c, r in eyes) + 1
        for c in range(c0, c1 + 1):
            cell(c, er, "#1B1B1B")
            if any(ec == c for ec, r in eyes): cell(c, er + 1, "#1B1B1B")
        cell(c0 + 1, er, "#9AA0A6")
    # hat
    hat = lk.get("hat")
    if hat == "cap":
        w = max(5, min(9, hx1 - hx0 + 1))
        x0 = int(round(cx - w / 2))
        cap = ["." + "K" * (w - 2) + ".", "K" * w]
        sprite(cap, x0, top - 2)
        brim = range(x0 - 3, x0) if facing > 0 else range(x0 + w, x0 + w + 3)       # backwards cap: brim behind
        for c in brim: cell(c, top - 1, "#1B1B1B")
    elif hat in HATS:
        s = HATS[hat]
        sw = len(s[0])
        sprite(s, int(round(cx - sw / 2)), top - len(s) + (1 if hat in ("santa", "witch", "nightcap") else 0),
               flipx=facing < 0 and hat in ("santa", "nightcap"))
    # umbrella held over the head, slightly to the front
    if lk.get("umbrella"):
        um = ["..CCCCC..", ".CCCCCCC.", "CCCCCCCCC", "....K....", "....K....", "....K...."]
        sprite(um, int(round(cx - 4.5 + 2 * facing)), top - 7)
    # weather particles around the buddy (own window only)
    p = lk.get("particles")
    if p:
        seed = 7
        for i in range(10):
            seed = (seed * 1103515245 + 12345) & 0x7fffffff
            x = (seed % 1000) / 1000 * win_w
            speed = 60 if p == "snow" else 260
            y = ((now * speed + i * 37) % (oy + gh * ph))
            if p == "snow":
                x += math.sin(now * 2 + i) * 6
                cv.create_rectangle(x, y, x + 3, y + 3, fill="#FFFFFF", outline="#FFFFFF")
            else:
                cv.create_line(x, y, x - 2, y + 7, fill="#7FB8FF", width=2)
