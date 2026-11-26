"""Title-bar buttons (minimize / maximize / close ...) as navigation targets.

KWin draws server-side decorations itself, so they never appear in any app's AT-SPI tree.
We place them from KWin's frame/client geometry and the user's button layout
(System Settings > Window Decorations > Titlebar Buttons, stored in kwinrc).
Geometry matches Breeze: centre of the outermost button sits ~h/2 from the edge, pitch ~0.875 h.
"""
import configparser
import os

from .a11y import Element

NAMES = {"M": "Window menu", "S": "On all desktops", "I": "Minimize", "A": "Maximize",
         "X": "Close", "F": "Keep above", "B": "Keep below", "L": "Shade", "N": "Application menu"}
DEFAULT_LEFT, DEFAULT_RIGHT = "MS", "HIAX"  # KDE defaults (H = context help, rarely shown)


def layout():
    cp = configparser.ConfigParser(strict=False, interpolation=None)
    try:
        cp.read(os.path.expanduser("~/.config/kwinrc"))
        sec = cp["org.kde.kdecoration2"]
        return sec.get("ButtonsOnLeft", DEFAULT_LEFT), sec.get("ButtonsOnRight", DEFAULT_RIGHT)
    except (KeyError, configparser.Error):
        return DEFAULT_LEFT, DEFAULT_RIGHT


def targets(st):
    """Synthetic Elements for the active window's title-bar buttons (empty for CSD/borderless)."""
    if "fy" not in st or st.get("noBorder") or st.get("full"):
        return []
    th = st["y"] - st["fy"]  # title-bar height
    if th < 12:
        return []
    left, right = layout()
    pitch = th * 0.875
    cy = st["fy"] + th / 2
    hidden = {"H"}
    if not st.get("minimizable", True):
        hidden.add("I")
    if not st.get("maximizable", True):
        hidden.add("A")
    if not st.get("closeable", True):
        hidden.add("X")

    def place(letters, edge, direction):
        out, slot = [], 0
        for ch in letters:
            if ch == "_":       # spacer
                slot += 0.5
                continue
            if ch in hidden or ch not in NAMES:
                continue
            cx = edge + direction * (th / 2 - 1 + slot * pitch)
            out.append(Element(cx - pitch / 2, cy - th / 2 + 2, pitch, th - 4, label=NAMES[ch]))
            slot += 1
        return out

    left_edge, right_edge = st["x"], st["x"] + st["w"]
    return place(left, left_edge, +1) + place(reversed(right), right_edge, -1)
