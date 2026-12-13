"""Diary: the buddy writes up each day in its own voice ("my human did this and that"), from the day's stats.
Same day + same character + same language always gives the same page."""
import random

EDIT = {"Resolve", "Premiere", "After Effects", "CapCut", "Blender", "Photoshop", "Illustrator", "Lightroom", "Figma"}
CHAT = {"WhatsApp", "Discord", "Telegram", "Slack"}
CODE = {"VS Code", "Terminal", "Claude"}
MUSIC = {"Spotify"}
BROWSER = {"Chrome", "Brave", "Edge", "Firefox"}


def app_kind(a):
    return ("edit" if a in EDIT else "chat" if a in CHAT else "code" if a in CODE else "music" if a in MUSIC
            else "browser" if a in BROWSER else "other")


def dur(mins, U):
    h, m = divmod(int(mins), 60)
    if h and m: return U["hm"].replace("{h}", str(h)).replace("{m}", str(m))
    if h: return U["h"].replace("{h}", str(h))
    return U["m"].replace("{m}", str(m))


def write(day, name, char, personality, pack, ach_names=None, n=1, food_names=None):
    """Returns {"title", "paras": [[sentence, ...], ...], "sign"}."""
    D = pack.get("diary") or {}
    S, U, MOOD = D.get("s", {}), D.get("units", {"hm": "{h}h {m}min", "h": "{h}h", "m": "{m} min"}), D.get("mood", {})
    pers = personality if personality in D.get("open", {}) else "curious"
    rnd = random.Random(f"{day.get('date')}|{char}|{personality}")
    react = D.get("react", {}).get(pers, {})
    used = set()

    def say(key, **kw):
        nums = [v for v in kw.values() if isinstance(v, int)]
        if nums and nums[0] == 1:                    # "1 times" never: use the singular line, or skip it
            if not S.get(key + "_one"):
                return None
            key = key + "_one"
        opts = S.get(key) or []
        if not opts:
            return None
        t = rnd.choice(opts)
        for k, v in kw.items():
            t = t.replace("{" + k + "}", str(v))
        mood = MOOD.get(key.replace("_one", ""))
        free = [r for r in react.get(mood) or [] if r not in used]
        if mood and free and rnd.random() < 0.5:
            r = rnd.choice(free); used.add(r)
            t += " " + r
        return t

    paras = []
    act = day.get("active_min", 0)
    first = [rnd.choice(D.get("open", {}).get(pers) or [""])]
    busy = any(day.get(k) for k in ("pets", "throws", "feeds", "fetches", "sessions_done", "exports"))
    if act < 5 and not busy:
        first.append(say("rest"))
        paras.append(first)
    elif act < 5:
        paras.append(first)
    else:
        first.append(say("worked", time=dur(act, U)))
        if day.get("first") and day.get("last") and rnd.random() < 0.8:
            first.append(say("times", first=day["first"], last=day["last"]))
        apps = sorted((day.get("apps") or {}).items(), key=lambda kv: -kv[1])
        apps = [(a, m) for a, m in apps if a and a not in ("self", "Explorer")]
        if apps and apps[0][1] >= 5:
            a, m = apps[0]
            first.append(say("app_" + app_kind(a), app=a, app_time=dur(m, U)))
            if len(apps) > 1 and apps[1][1] >= 10:
                first.append(say("app2", app2=apps[1][0]))
        paras.append(first)
    # how they treated me
    second = []
    pets, throws = day.get("pets", 0), day.get("throws", 0)
    if act >= 5 or pets or throws:
        second.append(say("pets_many" if pets >= 10 else "pets_few" if pets else "pets_none", pets=pets))
    if throws:
        second.append(say("throws", throws=throws))
        if day.get("hard_throws", 0) >= 2: second.append(say("hard_throws", hard=day["hard_throws"]))
    if day.get("sick"): second.append(say("sick"))
    foods = day.get("foods") or {}
    if day.get("feeds"):
        names = food_names or pack.get("food_names") or {}
        top = max(foods.items(), key=lambda kv: kv[1])[0] if foods else ""
        if day.get("fav_feeds"):
            fv = day.get("fav_food") or top
            second.append(say("fav", fav=names.get(fv, fv)))
        second.append(say("feeds", feeds=day["feeds"], food=names.get(top, top)))
    if day.get("fetches"): second.append(say("fetch", fetches=day["fetches"]))
    if [s for s in second if s]: paras.append(second)
    # the rest of the day
    third = []
    if day.get("sessions_done"): third.append(say("sessions", sessions=day["sessions_done"]))
    if day.get("exports"): third.append(say("exports", exports=day["exports"]))
    for aid in (day.get("ach") or [])[:2]:
        third.append(say("ach", ach=(ach_names or {}).get(aid, [aid])[0]))
    if day.get("longest", 0) >= 120: third.append(say("long", longest=dur(day["longest"], U)))
    w = [x for x in (day.get("weather") or []) if x in ("rain", "snow", "clear", "storm")]
    if w and rnd.random() < 0.7: third.append(say("weather_" + w[0]))
    if day.get("late"): third.append(say("late"))
    elif day.get("early"): third.append(say("early"))
    third.append(rnd.choice(D.get("close", {}).get(pers) or [""]))
    paras.append(third)
    title = rnd.choice(D.get("title") or ["Dear diary,"]).replace("{n}", str(n))
    return {"title": title, "paras": [[s for s in p if s] for p in paras if any(p)],
            "sign": (D.get("sign") or "— {name}").replace("{name}", name)}
