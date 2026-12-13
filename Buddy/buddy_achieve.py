"""Achievements: small badges earned by spending time with the buddy. Names and descriptions live in
mind/<lang>.json under "ach"; here only the rules, the badge picture and the progress."""
import time

# id, picture (shown in the panel), how to measure progress, goal
def _c(k):
    return lambda s: s.tot["counts"].get(k, 0)

ACH = [
    ("first_pet",    "❤",  _c("pets"), 1),
    ("pets_100",     "💕", _c("pets"), 100),
    ("pets_500",     "💖", _c("pets"), 500),
    ("first_throw",  "🪂", _c("throws"), 1),
    ("throws_50",    "✈",  _c("throws"), 50),
    ("cannonball",   "💥", _c("hard_throws"), 10),
    ("first_snack",  "🍪", _c("feeds"), 1),
    ("gourmet",      "🍕", _c("feeds"), 50),
    ("favourite",    "😋", _c("fav_feeds"), 10),
    ("fetch_10",     "🎾", _c("fetches"), 10),
    ("fetch_100",    "🏆", _c("fetches"), 100),
    ("week",         "📅", lambda s: len(s.tot["days"]), 7),
    ("month",        "🗓", lambda s: len(s.tot["days"]), 30),
    ("collector",    "🎭", lambda s: len(s.tot["chars"]), 10),
    ("gang",         "👯", lambda s: s.tot["max_friends"], 3),
    ("shipped",      "🚀", _c("sessions_done"), 100),
    ("exporter",     "🎬", _c("exports"), 10),
    ("marathon",     "🏃", lambda s: s.tot["max_active"], 360),
    ("night_owl",    "🦉", lambda s: int(bool(s.tot["flags"].get("late"))), 1),
    ("early_bird",   "🐦", lambda s: int(bool(s.tot["flags"].get("early"))), 1),
    ("besties",      "🤝", lambda s: int(bool(s.tot["flags"].get("besties"))), 1),
    ("dizzy",        "😵", _c("sick"), 5),
    ("shaker",       "🌀", _c("shakes"), 20),
    ("on_time",      "⏰", _c("reminders"), 10),
    ("dancer",       "💃", _c("dances"), 20),
    ("photographer", "📸", _c("screenshots"), 25),
]
IDS = [a[0] for a in ACH]


def progress(stats):
    """[{id, icon, have, goal, done, when}] for the panel."""
    out = []
    for aid, icon, f, goal in ACH:
        try:
            have = int(f(stats))
        except Exception:
            have = 0
        out.append({"id": aid, "icon": icon, "have": min(have, goal), "goal": goal,
                    "done": aid in stats.tot["ach"], "when": stats.tot["ach"].get(aid)})
    return out


def check(stats):
    """Unlock anything newly earned. Returns the ids unlocked just now."""
    d = stats.day
    if d.get("late"): stats.tot["flags"]["late"] = True
    if d.get("early"): stats.tot["flags"]["early"] = True
    new = []
    for aid, icon, f, goal in ACH:
        if aid in stats.tot["ach"]:
            continue
        try:
            ok = f(stats) >= goal
        except Exception:
            ok = False
        if ok:
            stats.tot["ach"][aid] = time.strftime("%Y-%m-%d")
            if aid not in d["ach"]:
                d["ach"].append(aid)
            new.append(aid)
    if new:
        stats.dirty = True
        stats.save(force=True)
    return new
