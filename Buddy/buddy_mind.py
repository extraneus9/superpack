"""Mind: makes up the buddy's thoughts. Mixes templates with random pieces, reads what's going on
(time, day, weather, the app in front, sessions, your bond, how long you've worked) and colours the line
with the character's own voice and personality. Remembers what it said so it doesn't repeat itself."""
import json, os, random, re, time

GROUP = {"crab": "sea", "octopus": "sea",
         "ghost": "ghost", "phantom": "ghost", "blinky": "ghost", "pinky": "ghost", "inky": "ghost", "clyde": "ghost",
         "pacman": "arcade", "munch": "arcade",
         "cat": "animal", "frog": "animal", "duck": "animal", "penguin": "animal", "bunny": "animal", "dino": "animal",
         "robot": "machine", "camera": "machine", "mushroom": "plant", "slime": "blob"}

# how much each personality likes each kind of thought
TASTE = {
    "curious": {"muse": 4, "question": 5, "fact": 3, "self": 2, "compliment": 1, "scene": 2, "context": 4, "memory": 1, "quip": 2},
    "chatty":  {"muse": 4, "question": 3, "fact": 4, "self": 3, "compliment": 2, "scene": 4, "context": 4, "memory": 2, "quip": 3},
    "shy":     {"muse": 3, "question": 1, "fact": 1, "self": 2, "compliment": 3, "scene": 1, "context": 2, "memory": 2, "quip": 2},
    "lazy":    {"muse": 4, "question": 1, "fact": 2, "self": 2, "compliment": 1, "scene": 2, "context": 3, "memory": 1, "quip": 3},
    "hyper":   {"muse": 3, "question": 3, "fact": 2, "self": 2, "compliment": 2, "scene": 4, "context": 3, "memory": 1, "quip": 3},
}
DAYS = {"en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]}
SLOT = re.compile(r"\{(\w+?)(\d?)\}")


class Mind:
    def __init__(self, here):
        self.here, self.packs, self.recent, self.last_kind = here, {}, [], None

    def pack(self, lang):
        if lang not in self.packs:
            p = None
            for l in (lang, "en"):
                try:
                    p = json.load(open(os.path.join(self.here, "mind", l + ".json"), encoding="utf-8")); break
                except Exception:
                    continue
            self.packs[lang] = p or {"slots": {}, "groups": {}, "mods": {}, "t": {}}
        return self.packs[lang]

    # ---------------------------------------------------------------- filling a template
    def fill(self, tpl, P, ctx):
        used = {}
        grp = P.get("groups", {}).get(GROUP.get(ctx.get("char"), "animal"), {})
        def pick(name, n):
            key = name + n
            if key in used:
                return used[key]
            if name in ctx and not isinstance(ctx[name], (list, dict)):
                v = ctx[name]
            elif name == "me":
                v = grp.get("me", "")
            elif name in ("like", "fear"):
                v = random.choice(grp.get(name + "s") or [""])
            elif name == "pct":
                v = random.choice([63, 72, 87, 91, 99, 100, 110])
            else:
                opts = list(P.get("slots", {}).get(name) or [""])
                taken = [used.get(name + k) for k in ("", "1", "2", "3")]
                opts = [o for o in opts if o not in taken] or opts
                v = random.choice(opts)
            used[key] = v
            return str(v)
        return SLOT.sub(lambda m: pick(m.group(1), m.group(2)), tpl)

    # ---------------------------------------------------------------- choosing what to think about
    def options(self, P, ctx):
        """(kind, [templates]) pairs that make sense right now."""
        T, out = P.get("t", {}), []
        for k in ("muse", "question", "fact", "self", "compliment"):
            out.append((k, T.get(k, [])))
        out.append(("scene", T.get("scene", [])))
        ctxl = []
        h = ctx.get("hour", 12)
        tod = "morning" if 5 <= h < 12 else "day" if h < 18 else "evening" if h < 23 else "night"
        ctxl += T.get("time", {}).get(tod, [])
        wd = ctx.get("weekday", 2)
        wk = "mon" if wd == 0 else "fri" if wd == 4 else "weekend" if wd >= 5 else "mid"
        ctxl += T.get("weekday", {}).get(wk, [])
        if ctx.get("app_kind"):
            ctxl += T.get("app", {}).get(ctx["app_kind"], []) * 2
        if ctx.get("weather"):
            ctxl += T.get("weather", {}).get(ctx["weather"], [])
        if ctx.get("n", 0) > 0:
            ctxl += T.get("sessions", {}).get("busy", [])
        elif ctx.get("sessions_known"):
            ctxl += T.get("sessions", {}).get("idle", [])
        if ctx.get("hours", 0) >= 2:
            ctxl += T.get("long_work", []) * 2
        out.append(("context", ctxl))
        mem = []
        if ctx.get("bond_on"):
            mem += T.get("bond", {}).get(ctx.get("level", "neutral"), [])
            if ctx.get("days", 0) >= 2: mem += [t for t in T.get("memory", []) if "{days}" in t]
            if ctx.get("pets", 0) >= 5: mem += [t for t in T.get("memory", []) if "{pets}" in t]
            if ctx.get("throws", 0) >= 5: mem += [t for t in T.get("memory", []) if "{throws}" in t]
        out.append(("memory", mem))
        out.append(("quip", list(ctx.get("quips") or [])))
        return [(k, v) for k, v in out if v]

    def think(self, ctx):
        """One thought, or a short scene: returns a list of 1-2 lines to say."""
        P = self.pack(ctx.get("lang", "en"))
        if ctx.get("lang") != "en":
            ctx = dict(ctx, day=(P.get("days") or DAYS["en"])[ctx.get("weekday", 0)])
        else:
            ctx = dict(ctx, day=DAYS["en"][ctx.get("weekday", 0)])
        opts = self.options(P, ctx)
        if not opts:
            return []
        taste = TASTE.get(ctx.get("personality"), TASTE["curious"])
        for _ in range(14):
            w = [taste.get(k, 1) * (0.25 if k == self.last_kind else 1) for k, _ in opts]
            kind, pool = random.choices(opts, weights=w)[0]
            tpl = random.choice(pool)
            lines = [self.fill(x, P, ctx) for x in (tpl if isinstance(tpl, list) else [tpl])]
            if lines[0] in self.recent:
                continue
            if kind not in ("scene", "quip", "fact"):
                lines[0] = self.flavour(lines[0], P, ctx)
            self.recent = (self.recent + [lines[0]])[-80:]
            self.last_kind = kind
            return lines
        return []

    def flavour(self, text, P, ctx):
        """The character's own sound and the personality's way of talking, now and then."""
        m = P.get("mods", {}).get(ctx.get("personality"), {})
        r = random.random()
        if r < 0.35 and m:
            pre, post = random.choice(m.get("pre") or [""]), random.choice(m.get("post") or [""])
            if text.endswith(("?", "!", ".", "？", "！", "。")) and post.strip()[:1] in ("?", "!", ".", "？", "！", "。"):
                post = ""
            if text.endswith(("?", "？")):
                post = ""                      # never tack "just saying" onto a question
            if len(pre + text + post) <= 62:          # the bubble stays one or two tidy rows
                text = pre + text + post
            if ctx.get("personality") == "hyper" and random.random() < 0.3:
                text = text.upper()
        elif r < 0.5 and ctx.get("tic"):
            text = (ctx["tic"].rstrip(".") + " " + text) if random.random() < 0.5 else (text + " " + ctx["tic"])
        return text
