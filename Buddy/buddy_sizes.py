"""Size lineup: puts the current buddy on your real taskbar at every size, side by side, numbered,
so you can judge them on your own screen. Click any of them (or wait 2 minutes) to close."""
import json, os, time, tkinter as tk
import buddy_pet as bp

SIZES = [(3, "Tiny"), (4, "Small"), (5, "Medium"), (6, "Max")]       # the panel's four buttons


def main():
    root = tk.Tk()                       # first: on macOS Tk must own the app object before AppKit is used
    root.withdraw()
    bp.hide_from_dock()
    cfg = bp.load_config()
    key = cfg.get("character", "crab")
    ch = bp.load_character(key, (cfg.get("colors") or {}).get(key))
    rows = ch["poses"]["stand"]["rows"]
    w, h = len(rows[0]), len(rows)
    cx, _ = bp.cursor_pos()
    mons = bp.get_monitors()
    mon = next((m for m in mons if m[0] <= cx < m[2]), max(mons, key=lambda m: m[2] - m[0]))
    L, T, R, B = mon
    cur = int(cfg.get("scale", 5))

    global SIZES
    SIZES = [(max(2, int(round(s * bp.DPI_SCALE))), n) for s, n in SIZES]   # same real size the buddy will have
    cur = max(2, int(round(cur * bp.DPI_SCALE)))
    gap, label_h = 40, 70
    total = sum(w * s for s, _ in SIZES) + gap * (len(SIZES) - 1)
    width = min(R - L - 40, total + 120)
    height = h * SIZES[-1][0] + label_h + 30
    x0 = L + (R - L - width) // 2

    root.overrideredirect(True)
    root.attributes("-topmost", True)
    bp.make_transparent(root)
    root.geometry(f"{width}x{height}+{x0}+{B - height}")
    root.deiconify()
    cv = tk.Canvas(root, width=width, height=height, bg=bp.KEY, highlightthickness=0, bd=0)
    cv.pack()
    pal = ch["palette"]

    x = (width - total) // 2
    for i, (s, name) in enumerate(SIZES):
        oy = height - h * s
        for r, row in enumerate(rows):
            for c, k in enumerate(row):
                if k != ".":
                    col = pal.get(k, pal.get("B"))
                    cv.create_rectangle(x + c * s, oy + r * s, x + (c + 1) * s, oy + (r + 1) * s, fill=col, outline=col)
        ecol = pal.get("E", bp.INK)
        for ex, ey in ch["eyes"]:
            for j in range(ch.get("eye_h", 2)):
                cv.create_rectangle(x + ex * s, oy + (ey + j) * s, x + (ex + 1) * s, oy + (ey + j + 1) * s, fill=ecol, outline=ecol)
        mid = x + w * s // 2
        now = s == cur
        bg = "#D97757" if now else "#FFFFFF"
        cv.create_rectangle(mid - 46, oy - 62, mid + 46, oy - 12, fill=bg, outline=bp.INK, width=2)
        cv.create_text(mid, oy - 46, text=str(i + 1), font=(bp.MONO, 15, "bold"), fill=bp.INK)
        cv.create_text(mid, oy - 25, text=name + (" · now" if now else ""), font=(bp.MONO, 8, "bold"), fill=bp.INK)
        x += w * s + gap

    root.bind("<Button-1>", lambda e: root.destroy())
    root.after(120000, root.destroy)
    root.mainloop()


if __name__ == "__main__":
    main()
