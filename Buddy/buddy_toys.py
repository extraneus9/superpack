"""Toys: snacks and a ball you drop on screen. Each one is its own tiny see-through window with
gravity; you can grab and throw it. The buddy runs over to eat the snack or fetch the ball."""
import math, random, time
import tkinter as tk

KEY = "#FF00FE"
# 8x8 pixel sprites: letters map to the palette, '.' is see-through
SPRITES = {
    "cookie": (["..BBBB..", ".BBDBBB.", "BBBBBDBB", "BDBBBBBB", "BBBBDBBB", "BBDBBBDB", ".BBBBBB.", "..BBBB.."],
               {"B": "#C98A4B", "D": "#5A3420"}),
    "fish":   (["........", "......K.", ".BBBB.KK", "BBWBBBK.", "BBBBBBKK", ".BBBB.K.", "........", "........"],
               {"B": "#4FA3F7", "K": "#2F6FB8", "W": "#FFFFFF"}),
    "cherry": (["....G...", "...GG...", "..G..G..", ".G....G.", "RR...RR.", "RRR.RRR.", "RRR.RRR.", ".R...R.."],
               {"G": "#3E8E41", "R": "#E5484D"}),
    "carrot": (["..G.G...", "...GG...", "..OOOO..", "..OOOO..", "...OO...", "...OO...", "....O...", "........"],
               {"G": "#5DBB63", "O": "#F28C28"}),
    "pizza":  (["YYYYYYYY", ".YRYYRY.", ".YYYYYY.", "..YRYY..", "..YYYY..", "...YR...", "...YY...", "........"],
               {"Y": "#F2C14E", "R": "#D2453C"}),
    "battery": (["...WW...", "..GGGG..", "..GLLG..", "..GGGG..", "..GLLG..", "..GGGG..", "..GGGG..", "........"],
                {"W": "#D9D9D9", "G": "#4CAF50", "L": "#C8F7C5"}),
    "donut":  (["..PPPP..", ".PSPPSP.", "PPP..PPP", "PS....PP", "PP....SP", "PPP..PPP", ".PPSPPP.", "..PPPP.."],
               {"P": "#F48FB1", "S": "#FFFFFF"}),
    "ball":   (["..RRRR..", ".RRWWRR.", "RRWRRRRR", "RRRRRRRR", "WWWWWWWW", "RRRRRRRR", ".RRRRRR.", "..RRRR.."],
               {"R": "#E5484D", "W": "#FFFFFF"}),
}
FOODS = ["cookie", "fish", "cherry", "carrot", "pizza", "battery", "donut"]
FAVOURITE = {"crab": "fish", "octopus": "fish", "cat": "fish", "penguin": "fish", "duck": "cookie", "bunny": "carrot",
             "frog": "donut", "dino": "pizza", "robot": "battery", "camera": "battery", "mushroom": "donut",
             "slime": "donut", "ghost": "cookie", "phantom": "cherry", "pacman": "cherry", "munch": "cherry",
             "blinky": "cherry", "pinky": "cherry", "inky": "cherry", "clyde": "cherry"}


class Item:
    def __init__(self, root, kind, x, y, px):
        self.kind, self.px, self.size = kind, px, 8 * px
        self.x, self.y, self.vx, self.vy = float(x), float(y), random.uniform(-2, 2), 0.0
        self.dragging, self.carried, self.landed, self.born, self.touched = False, False, False, time.time(), time.time()
        self.hist = []
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.attributes("-transparentcolor", KEY)
        self.win.configure(bg=KEY)
        self.cv = tk.Canvas(self.win, width=self.size, height=self.size, bg=KEY, highlightthickness=0, bd=0, cursor="hand2")
        self.cv.pack()
        rows, pal = SPRITES[kind]
        for j, row in enumerate(rows):
            for i, ch in enumerate(row):
                if ch in pal:
                    self.cv.create_rectangle(i * px, j * px, (i + 1) * px, (j + 1) * px, fill=pal[ch], width=0)
        self.cv.bind("<ButtonPress-1>", self.press)
        self.cv.bind("<B1-Motion>", self.drag)
        self.cv.bind("<ButtonRelease-1>", self.release)
        self.place()

    def place(self):
        try:
            self.win.geometry(f"{self.size}x{self.size}+{int(self.x - self.size / 2)}+{int(self.y - self.size)}")
        except Exception:
            pass

    # you can pick it up and throw it too
    def press(self, e):
        self.dragging, self.carried, self.landed, self.hist = True, False, False, []
        self.touched = time.time()

    def drag(self, e):
        self.x, self.y = e.x_root, e.y_root + self.size / 2
        t = time.time()
        self.hist = [h for h in self.hist if t - h[0] < 0.12] + [(t, e.x_root, e.y_root)]
        self.place()

    def release(self, e):
        self.dragging = False
        h, t = self.hist, time.time()
        if len(h) >= 2 and h[-1][0] - h[0][0] > 0.008:
            dt = h[-1][0] - h[0][0]
            self.vx = max(-60, min(60, (h[-1][1] - h[0][1]) / dt * 0.033))
            self.vy = max(-40, min(40, (h[-1][2] - h[0][2]) / dt * 0.033))
        self.touched = t

    def step(self, f, floor, left, right):
        if self.dragging or self.carried:
            return
        bounce = 0.55 if self.kind == "ball" else 0.25
        self.vy += 1.1 * f
        self.x += self.vx * f
        self.y += self.vy * f
        if self.y >= floor:
            self.y = floor
            if abs(self.vy) > 3:
                self.vy = -self.vy * bounce
            else:
                self.vy = 0
            self.vx *= 0.85 if self.kind == "ball" else 0.6
            if abs(self.vx) < 0.15: self.vx = 0
        else:
            if self.kind == "ball":
                self.vx *= 0.995
        half = self.size / 2
        if self.x < left + half: self.x, self.vx = left + half, abs(self.vx) * bounce
        if self.x > right - half: self.x, self.vx = right - half, -abs(self.vx) * bounce
        self.landed = self.y >= floor - 1 and self.vy == 0 and abs(self.vx) < 1.5
        self.place()

    def destroy(self):
        try:
            self.win.destroy()
        except Exception:
            pass
