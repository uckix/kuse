"""Offline tests for spatial navigation (no desktop needed): python -m pytest tests/test_nav.py or python tests/test_nav.py"""
import sys
sys.path.insert(0, ".")
from kuse.a11y import Element  # noqa: E402
from kuse.nav import pick, under  # noqa: E402


def grid():
    # 3x2 icon grid (like Dolphin) + a toolbar row whose buttons sit at slightly different heights
    icons = [Element(100 + 150 * c, 100 + 110 * r, 120, 90) for r in range(2) for c in range(3)]
    toolbar = [Element(100, 20, 30, 30), Element(140, 24, 30, 30), Element(180, 20, 30, 30)]
    return icons, toolbar


def test_grid_moves():
    icons, _ = grid()
    a = icons[0]
    assert pick(icons, a.cx, a.cy, "d", a) is icons[1]
    assert pick(icons, a.cx, a.cy, "s", a) is icons[3]
    assert pick(icons, a.cx, a.cy, "a", a) is None
    assert pick(icons, a.cx, a.cy, "w", a) is None
    b = icons[4]
    assert pick(icons, b.cx, b.cy, "w", b) is icons[1]


def test_toolbar_down_goes_to_content_not_neighbour():
    icons, toolbar = grid()
    els = icons + toolbar
    t = toolbar[0]
    # toolbar[1] is 4 px lower but in the same row: S must go below the toolbar
    assert pick(els, t.cx, t.cy, "s", t) is icons[0]
    assert pick(els, t.cx, t.cy, "d", t) is toolbar[1]


def test_free_cursor_without_current():
    icons, _ = grid()
    assert pick(icons, 50, 145, "d") is icons[0]
    assert under(icons, 160, 140) is icons[0]
    assert under(icons, 5, 5) is None




def test_titlebar_buttons_reachable_with_w():
    from kuse import decor
    st = {"x": 0, "y": 28, "w": 1366, "h": 708, "fx": 0, "fy": 0, "fw": 1366, "fh": 736,
          "noBorder": False, "minimizable": True, "maximizable": True, "closeable": True}
    btns = {b.label: b for b in decor.targets(st)}
    assert {"Minimize", "Maximize", "Close"} <= set(btns)
    assert abs(btns["Close"].cx - 1353) <= 2 and abs(btns["Maximize"].cx - 1328) <= 2 and abs(btns["Minimize"].cx - 1304) <= 2
    toolbar = Element(1326, 34, 34, 34)  # e.g. Dolphin's "Open Menu" button under the close button
    assert pick([toolbar] + list(btns.values()), toolbar.cx, toolbar.cy, "w", toolbar) is btns["Close"]
    assert decor.targets(dict(st, noBorder=True)) == []          # client-side decorated apps
    assert "Maximize" not in {b.label for b in decor.targets(dict(st, maximizable=False))}


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("PASS", name)
