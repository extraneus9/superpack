"""Friends: up to 3 extra buddies, each its own small process (Buddy.exe --pet --friend N).
They share where they are through tiny files in ~/.claude/crab/friends/ and use them to greet each other,
bump into each other and play tag. The main buddy (id 0) starts/stops them and owns sessions, games and naps."""
import json, math, os, random, subprocess, sys, time, ctypes

kernel32 = ctypes.windll.kernel32
GHOSTS = {"blinky", "pinky", "inky", "clyde", "phantom", "ghost"}
CHOMPERS = {"pacman", "munch"}            # ghosts always chase a chomper


def mutex_name(fid):
    return "Local\\CrabBuddy" if fid == 0 else f"Local\\CrabBuddy-friend{fid}"


def running(fid):
    h = kernel32.OpenMutexW(0x00100000, False, mutex_name(fid))
    if h:
        kernel32.CloseHandle(h)
        return True
    return False


class Friends:
    def __init__(self, buddy, home, here, frozen):
        self.b, self.here, self.frozen = buddy, here, frozen
        self.dir = os.path.join(home, "friends")
        os.makedirs(self.dir, exist_ok=True)
        self.others, self.read_t, self.write_t, self.manage_t = {}, 0, 0, 0
        self.cd = {}                   # cooldowns per (kind, other)
        self.next_game = time.time() + random.uniform(60, 150)
        self.tag = None                # {"mode": "chase"|"flee", "other": id, "until": t}
        self.procs = {}

    # ------------------------------------------------------------ sharing positions
    def write(self, now):
        b = self.b
        if now - self.write_t < 0.2:
            return
        self.write_t = now
        rec = {"id": b.fid, "x": b.x, "feet": b.feet(), "w": b.char["w"] * b.S, "char": b.char_key, "t": now,
               "mon": b.mon_at(b.x)[0], "busy": bool(b.react), "hidden": b.hidden}
        if b.fid == 0:
            rec.update(game=b.game, game_mon=b.game_mon, nap_until=b.nap_until)
        p = os.path.join(self.dir, f"pos-{b.fid}.json")
        try:
            json.dump(rec, open(p + ".tmp", "w")); os.replace(p + ".tmp", p)
        except Exception:
            pass

    def read(self, now):
        if now - self.read_t < 0.2:
            return
        self.read_t = now
        out = {}
        for i in range(4):
            if i == self.b.fid:
                continue
            try:
                r = json.load(open(os.path.join(self.dir, f"pos-{i}.json")))
                if now - r["t"] < 2.5:
                    out[i] = r
            except Exception:
                pass
        self.others = out

    def send(self, to, kind, **kw):
        p = os.path.join(self.dir, f"ev-{to}-{int(time.time() * 1000)}-{random.randint(0, 999)}.json")
        try:
            json.dump(dict(kw, kind=kind, frm=self.b.fid, t=time.time()), open(p, "w"))
        except Exception:
            pass

    def inbox(self):
        now = time.time()
        if now - getattr(self, "inbox_t", 0) < 0.25:
            return []
        self.inbox_t = now
        pre = f"ev-{self.b.fid}-"
        evs = []
        for f in os.listdir(self.dir):
            if f.startswith(pre):
                p = os.path.join(self.dir, f)
                try:
                    evs.append(json.load(open(p)))
                except Exception:
                    pass
                try: os.remove(p)
                except Exception: pass
        return [e for e in evs if time.time() - e.get("t", 0) < 5]

    # ------------------------------------------------------------ main buddy: start / stop friends
    def manage(self, now):
        b = self.b
        import buddy_pet
        if b.fid != 0 or not buddy_pet.OWNER or now - self.manage_t < 4:
            return
        self.manage_t = now
        want = (b.cfg.get("friends") or [])[:3]
        for slot in (1, 2, 3):
            if slot <= len(want) and not running(slot):
                p = self.procs.get(slot)
                if p and p.poll() is None:
                    continue
                if self.frozen:
                    cmd = [sys.executable, "--pet", "--friend", str(slot)]
                else:
                    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
                    cmd = [pyw if os.path.exists(pyw) else sys.executable, os.path.join(self.here, "buddy_main.py"),
                           "--pet", "--friend", str(slot)]
                try:
                    self.procs[slot] = subprocess.Popen(cmd, cwd=self.here, creationflags=0x08000000)
                except Exception:
                    pass

    # ------------------------------------------------------------ friend: follow the main buddy's world
    def follow_main(self):
        """Friends take game / nap / existence from the main buddy. Returns False if the friend should quit."""
        b = self.b
        if not running(0):
            return False
        try:                                   # read the list fresh: removed friends leave at once
            want = json.load(open(os.path.join(os.path.dirname(self.dir), "config.json"), encoding="utf-8")).get("friends") or []
        except Exception:
            return False
        if b.fid > len(want) or want[b.fid - 1] != b.char_key:
            return False
        m = self.others.get(0)
        if m:
            b.game = bool(m.get("game"))
            b.game_mon = tuple(m["game_mon"]) if m.get("game_mon") else None
            b.nap_until = m.get("nap_until", 0)
        return True

    def main_x(self):
        m = self.others.get(0)
        return m["x"] if m else None

    # ------------------------------------------------------------ playing together
    def tick(self, now):
        b = self.b
        self.write(now)
        self.read(now)
        for e in self.inbox():
            self.receive(e, now)
        if self.tag and now > self.tag["until"]:
            self.tag = None
        if (b.hidden or b.game or b.dragging or b.falling or b.mood in ("sleep", "alert", "gamewait")
                or not b.cfg.get("reactions", True)):
            return
        mon = b.mon_at(b.x)[0]
        near = {i: r for i, r in self.others.items() if r.get("mon") == mon and not r.get("hidden")}
        if not near:
            return
        my_w = b.char["w"] * b.S
        pl = int(b.cfg.get("playfulness", 2))
        for i, r in near.items():
            d = abs(r["x"] - b.x)
            reach = (my_w + r["w"]) / 2
            side = 1 if r["x"] >= b.x else -1
            crossed = self.tag and self.tag.get("side") not in (None, side)     # ran through each other between updates
            if self.tag and self.tag["other"] == i:
                self.tag["side"] = side
            if self.tag and self.tag["mode"] == "chase" and self.tag["other"] == i and (d < reach + 6 or crossed):
                self.send(i, "caught")
                self.tag = None
                b.set_react("nailed", 1.6, b.line("tag"))
                if b.yoff == 0: b.yoff, b.vy = 0.1, 8
                b.bond_event("caught")
                continue
            if b.react or self.tag:
                continue
            # bump: walking into each other
            if d < reach * 0.8 and self.ready(("bump", i), now, 40) and abs(b.target - b.x) > 2:
                away = 1 if b.x >= r["x"] else -1
                b.set_react("bonk", 1.0, b.line("bump") if random.random() < 0.5 else None)
                b.vx, b.vy, b.yoff, b.falling, b.throw_power = 4 * away, 4, 0.1, True, 0
                self.send(i, "bumped", away=-away)
                continue
            # greet: the lower id says hi first
            if d < reach * 2.5 and b.fid < i and self.ready(("hi", i), now, 150):
                b.set_react("wave", 2.2, b.line("friend_hi"))
                b.last_face = 1 if r["x"] > b.x else -1
                self.send(i, "hi")
                continue
        # start a game of tag every few minutes (lowest id decides)
        if pl >= 2 and now > self.next_game and not self.tag and not b.react:
            gap = (60, 150) if pl >= 3 else (150, 330)
            self.next_game = now + random.uniform(*gap)
            ids = [i for i in near if i > b.fid]
            if ids and b.fid == min([b.fid] + list(near)):
                other = random.choice(ids)
                me_chase = True
                oc = near[other]["char"]
                if b.char_key in CHOMPERS and oc in GHOSTS: me_chase = False      # ghosts chase chompers
                elif b.char_key in GHOSTS and oc in CHOMPERS: me_chase = True
                else: me_chase = random.random() < 0.5
                dur = random.uniform(6, 9)
                if me_chase:
                    self.start_tag("chase", other, dur)
                    self.send(other, "flee", dur=dur)
                else:
                    self.start_tag("flee", other, dur)
                    self.send(other, "chase", dur=dur)

    def ready(self, key, now, secs):
        if now < self.cd.get(key, 0):
            return False
        self.cd[key] = now + secs
        return True

    def start_tag(self, mode, other, dur):
        self.tag = {"mode": mode, "other": other, "until": time.time() + dur}
        self.b.set_react("say", 1.2, self.b.line("tag_start" if mode == "chase" else "tag_run"))

    def receive(self, e, now):
        b = self.b
        k = e.get("kind")
        if k == "hi":
            b.set_react("wave", 2.0, b.line("friend_hi_back"))
            r = self.others.get(e["frm"])
            if r: b.last_face = 1 if r["x"] > b.x else -1
        elif k == "bumped":
            b.set_react("bonk", 1.0, None)
            b.vx, b.vy, b.yoff, b.falling, b.throw_power = 4 * e.get("away", 1), 4, 0.1, True, 0
        elif k in ("chase", "flee"):
            if not (b.hidden or b.game or b.dragging or b.mood in ("sleep", "alert")):
                self.start_tag(k, e["frm"], e.get("dur", 7))
        elif k == "caught":
            self.tag = None
            b.set_react("annoyed", 1.6, b.line("tagged"))
        elif k == "thrown_near":
            b.set_react("startle", 1.2, b.line("friend_startle"))
            if b.yoff == 0: b.yoff, b.vy = 0.1, 6

    def target(self, now):
        """During tag: where to run. Returns (target_x, speed) or None."""
        if not self.tag:
            return None
        r = self.others.get(self.tag["other"])
        b = self.b
        if not r or r.get("mon") != b.mon_at(b.x)[0]:
            self.tag = None
            return None
        m = b.mon_at(b.x)
        mg = b.margin() + 10
        if self.tag["mode"] == "chase":
            return r["x"], 9.0
        away = 1 if b.x >= r["x"] else -1
        tx = b.x + away * 260
        if not (m[0] + mg < tx < m[2] - mg):          # cornered: dash past them
            tx = r["x"] - away * 300
        return min(max(tx, m[0] + mg), m[2] - mg), 7.0

    def landed_near(self):
        """Tell a friend we just crash-landed next to them."""
        b = self.b
        for i, r in self.others.items():
            if r.get("mon") == b.mon_at(b.x)[0] and abs(r["x"] - b.x) < (b.char["w"] * b.S + r["w"]):
                self.send(i, "thrown_near")
