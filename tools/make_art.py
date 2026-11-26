#!/usr/bin/env python3
"""Generate the README artwork in docs/ (logo, banner, animated demo, key map).

    python3 tools/make_art.py      # then optionally: rsvg-convert docs/logo.svg -o docs/logo.png
"""
import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs")
FONT = "Fira Sans, Inter, Segoe UI, Helvetica Neue, Arial, sans-serif"
BLUE, BLUE2, INK, CARD, LINE, MUTED = "#3daee9", "#1d99f3", "#0f141b", "#1b2430", "#2c3a4b", "#9fb3c8"

ARROW = "M0 0 L0 148 L36 114 L62 172 L90 160 L64 103 L112 103 Z"  # classic pointer, tip at (0,0)


def icon(x=0, y=0, size=512):
    s = size / 512
    return f"""<g transform="translate({x} {y}) scale({s})">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#223041"/><stop offset="1" stop-color="{INK}"/></linearGradient>
    <linearGradient id="cap" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3a4e66"/><stop offset="1" stop-color="#26354a"/></linearGradient>
    <linearGradient id="trail" x1="0" y1="1" x2="1" y2="0"><stop offset="0" stop-color="{BLUE}" stop-opacity="0"/><stop offset="1" stop-color="{BLUE}"/></linearGradient>
  </defs>
  <rect width="512" height="512" rx="116" fill="url(#bg)"/>
  <rect x="78" y="86" width="356" height="356" rx="74" fill="#121a24"/>
  <rect x="78" y="70" width="356" height="350" rx="74" fill="url(#cap)" stroke="#4b6380" stroke-width="4"/>
  <rect x="112" y="98" width="288" height="270" rx="52" fill="#425a76" opacity=".55"/>
  <path d="M150 336 C 190 300, 214 262, 236 214" fill="none" stroke="url(#trail)" stroke-width="16" stroke-linecap="round" stroke-dasharray="2 30"/>
  <circle cx="246" cy="196" r="58" fill="{BLUE}" opacity=".16"/>
  <g transform="translate(250 150) rotate(-8) scale(1.05)">
    <path d="{ARROW}" fill="#ffffff" stroke="{BLUE2}" stroke-width="9" stroke-linejoin="round"/>
  </g>
</g>"""


def logo():
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">{icon()}</svg>'


def banner():
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 400" width="1280" height="400">
  <rect width="1280" height="400" rx="28" fill="{INK}"/>
  <g opacity=".07" fill="none" stroke="#ffffff" stroke-width="2">
    {''.join(f'<rect x="{760 + c * 96}" y="{30 + r * 96}" width="80" height="80" rx="16"/>' for r in range(4) for c in range(6))}
  </g>
  {icon(80, 64, 272)}
  <text x="400" y="225" font-family="{FONT}" font-size="150" font-weight="800" fill="#ffffff" letter-spacing="-4">kuse</text>
  <text x="406" y="285" font-family="{FONT}" font-size="38" fill="{MUTED}">Your keyboard is the mouse.</text>
  <text x="406" y="330" font-family="{FONT}" font-size="24" fill="{BLUE}">for KDE Plasma · Wayland</text>
</svg>"""


def keycap(x, y, label, caption="", w=64, hot=True):
    fill = "#24384d" if hot else "#1a2430"
    stroke = BLUE if hot else LINE
    color = "#ffffff" if hot else "#5d7086"
    cap = (f'<text x="{x + w / 2}" y="{y + 88}" font-family="{FONT}" font-size="15" fill="{MUTED}" '
           f'text-anchor="middle">{caption}</text>') if caption else ""
    return (f'<rect x="{x}" y="{y + 4}" width="{w}" height="60" rx="12" fill="#0b1016"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="58" rx="12" fill="{fill}" stroke="{stroke}" stroke-width="2"/>'
            f'<text x="{x + w / 2}" y="{y + 38}" font-family="{FONT}" font-size="24" font-weight="700" fill="{color}" '
            f'text-anchor="middle">{label}</text>{cap}')


def keymap():
    rows = [
        (40, 40, [("Esc", "stop", 64)]),
        (40, 150, [("Q", "middle click"), ("W", "up"), ("E", ""), ("R", "scroll up")]),
        (64, 260, [("A", "left"), ("S", "down"), ("D", "right"), ("F", "scroll down")]),
        (100, 370, [("Z", ""), ("X", "double click"), ("C", "right click"), ("V", "drag")]),
    ]
    parts = []
    for x0, y, keys in rows:
        x = x0
        for k in keys:
            label, cap = k[0], k[1]
            w = k[2] if len(k) > 2 else 64
            parts.append(keycap(x, y, label, cap, w, hot=bool(cap)))
            x += w + 50
    parts.append(keycap(150, 480, "Space", "click", w=330))
    parts.append(keycap(40, 480, "Shift", "hold to glide", w=88))
    side = [("Super + Space", "turn kuse on / off"), ("W A S D", "jump to the next button"),
            ("Shift + W A S D", "glide freely (for anything else)"), ("Enter", "click and stop"),
            ("Esc", "close a menu, or stop")]
    ty = 150
    parts.append(f'<text x="560" y="{ty - 70}" font-family="{FONT}" font-size="26" font-weight="700" fill="#ffffff">Your left hand does everything</text>')
    for k, desc in side:
        parts.append(f'<text x="560" y="{ty}" font-family="{FONT}" font-size="21" font-weight="700" fill="{BLUE}">{k}</text>'
                     f'<text x="760" y="{ty}" font-family="{FONT}" font-size="21" fill="#d5e1ec">{desc}</text>')
        ty += 52
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1100 600" width="1100" height="600">'
            f'<rect width="1100" height="600" rx="24" fill="{INK}"/>{"".join(parts)}</svg>')


def demo():
    """Animated: the pointer glides between real-looking targets as keys are pressed (SMIL, loops)."""
    W, H = 960, 600
    wx, wy, ww, wh = 40, 30, 880, 470
    folders = [(330 + 150 * c, 205 + 130 * r) for r in range(2) for c in range(3)]
    names = ["Documents", "Downloads", "Music", "Pictures", "Projects", "Videos"]
    # (key pressed, target point, what it is)
    steps = [
        ("", folders[0]), ("D", folders[1]), ("D", folders[2]), ("S", folders[5]), ("A", folders[4]),
        ("W", folders[1]), ("W", (480, 87)), ("D", (800, 87)), ("W", (853, 47)), ("S", (800, 87)),
        ("S", (630, 205)), ("S", (630, 335)), ("S", (690, 545)),
    ]
    T = 1.0            # seconds per step
    GLIDE = 0.22       # seconds of movement
    total = T * len(steps)
    vals, times, splines = [], [], []
    for i, (_, (px, py)) in enumerate(steps):
        t_arrive = i * T + (GLIDE if i else 0)
        if i:
            vals.append(f"{px} {py}")
            times.append(t_arrive / total)
            splines.append("0.25 0.9 0.35 1")  # ease-out glide
        else:
            vals.append(f"{px} {py}")
            times.append(0)
        t_leave = (i + 1) * T
        vals.append(f"{px} {py}")
        times.append(min(t_leave, total) / total)
        splines.append("0 0 1 1")
    times[-1] = 1
    splines = splines[:len(vals) - 1]
    motion = (f'<animateTransform attributeName="transform" type="translate" dur="{total}s" repeatCount="indefinite" '
              f'values="{";".join(vals)}" keyTimes="{";".join(f"{t:.4f}" for t in times)}" '
              f'calcMode="spline" keySplines="{";".join(splines)}"/>')

    def pulse(i):  # ring flash when the pointer arrives
        a = (i * T + GLIDE) / total
        b = min((i * T + GLIDE + 0.45) / total, 1)
        return (f'<animate attributeName="opacity" dur="{total}s" repeatCount="indefinite" '
                f'values="0;0;.9;0;0" keyTimes="0;{max(a - 0.001, 0):.4f};{a:.4f};{b:.4f};1"/>')

    badges = []
    for i, (k, _) in enumerate(steps):
        if not k:
            continue
        a, b = i * T / total, min((i * T + 0.8) / total, 0.9999)
        badges.append(
            f'<g opacity="0"><animate attributeName="opacity" dur="{total}s" repeatCount="indefinite" '
            f'values="0;1;1;0;0" keyTimes="0;{a:.4f};{(a + b) / 2:.4f};{b:.4f};1" calcMode="discrete"/>'
            f'<rect x="{W - 130}" y="{H - 82}" width="64" height="58" rx="12" fill="#24384d" stroke="{BLUE}" stroke-width="2"/>'
            f'<text x="{W - 98}" y="{H - 44}" font-family="{FONT}" font-size="26" font-weight="700" fill="#fff" text-anchor="middle">{k}</text></g>')
    rings = "".join(f'<circle r="26" fill="none" stroke="{BLUE}" stroke-width="4" opacity="0">{pulse(i)}</circle>'
                    for i in range(1, len(steps)))

    def folder(x, y, name):
        return (f'<g transform="translate({x - 40} {y - 42})"><rect x="6" y="20" width="68" height="50" rx="7" fill="#3daee9" opacity=".9"/>'
                f'<path d="M6 26 v-12 a6 6 0 0 1 6 -6 h20 l8 8 h28 a6 6 0 0 1 6 6 v4 Z" fill="#7fcaf2"/></g>'
                f'<text x="{x}" y="{y + 50}" font-family="{FONT}" font-size="15" fill="#d5e1ec" text-anchor="middle">{name}</text>')

    side = "".join(f'<text x="70" y="{150 + 34 * i}" font-family="{FONT}" font-size="15" fill="#c3d2df">{n}</text>'
                   for i, n in enumerate(["Home", "Desktop", "Documents", "Downloads", "Music", "Pictures"]))
    panel_icons = "".join(f'<rect x="{430 + 50 * i}" y="{H - 82}" width="34" height="34" rx="8" fill="{c}"/>'
                          for i, c in enumerate(["#3daee9", "#f67400", "#27ae60", "#9b59b6"]))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
  <rect width="{W}" height="{H}" rx="24" fill="{INK}"/>
  <rect x="{wx}" y="{wy}" width="{ww}" height="{wh}" rx="12" fill="{CARD}" stroke="{LINE}" stroke-width="2"/>
  <rect x="{wx}" y="{wy}" width="{ww}" height="36" rx="12" fill="#222e3c"/><rect x="{wx}" y="{wy + 24}" width="{ww}" height="12" fill="#222e3c"/>
  <text x="{wx + ww / 2}" y="{wy + 24}" font-family="{FONT}" font-size="15" fill="#c3d2df" text-anchor="middle">Home — Files</text>
  <path d="M818 43 l7 7 l7 -7" fill="none" stroke="#c3d2df" stroke-width="2.4"/>
  <path d="M853 39 l8 8 l-8 8 l-8 -8 Z" fill="none" stroke="#c3d2df" stroke-width="2.4"/>
  <path d="M882 40 l12 12 m0 -12 l-12 12" stroke="#c3d2df" stroke-width="2.4"/>
  <rect x="{wx + 14}" y="70" width="34" height="34" rx="8" fill="#2b3a4c"/><rect x="{wx + 54}" y="70" width="34" height="34" rx="8" fill="#2b3a4c"/>
  <rect x="200" y="70" width="560" height="34" rx="8" fill="#141c26" stroke="{LINE}"/>
  <text x="218" y="92" font-family="{FONT}" font-size="15" fill="#8ea3b8">› Home</text>
  <rect x="783" y="70" width="34" height="34" rx="8" fill="#2b3a4c"/><circle cx="798" cy="85" r="7" fill="none" stroke="#c3d2df" stroke-width="2.4"/>
  <rect x="823" y="70" width="34" height="34" rx="8" fill="#2b3a4c"/>
  <rect x="{wx}" y="116" width="170" height="{wh - 86}" fill="#18212b"/>
  {side}
  {"".join(folder(x, y, n) for (x, y), n in zip(folders, names))}
  <rect x="0" y="{H - 92}" width="{W}" height="92" fill="#141c26"/><rect x="0" y="{H - 92}" width="{W}" height="1" fill="{LINE}"/>
  <circle cx="60" cy="{H - 65}" r="17" fill="{BLUE}"/>{panel_icons}
  <text x="690" y="{H - 58}" font-family="{FONT}" font-size="17" fill="#d5e1ec" text-anchor="middle">14:02</text>
  <text x="{W - 150}" y="{H - 53}" font-family="{FONT}" font-size="15" fill="{MUTED}" text-anchor="end">key pressed</text>
  {"".join(badges)}
  <g transform="translate({steps[0][1][0]} {steps[0][1][1]})">{motion}{rings}
    <g transform="scale(.19)"><path d="{ARROW}" fill="#ffffff" stroke="#0b1016" stroke-width="10" stroke-linejoin="round"/></g>
  </g>
</svg>"""


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, fn in (("logo", logo), ("banner", banner), ("keys", keymap), ("demo", demo)):
        with open(os.path.join(OUT, f"{name}.svg"), "w") as f:
            f.write(fn())
        print("wrote docs/" + name + ".svg")


if __name__ == "__main__":
    main()
