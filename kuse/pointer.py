"""Virtual absolute pointer + tiny virtual keyboard via /dev/uinput (no root needed here).

Device names start with "kuse" so the daemon never grabs its own devices.
"""
import time

from evdev import AbsInfo, UInput, ecodes as e

RANGE = 32767
NAV_KEYS = [e.KEY_UP, e.KEY_DOWN, e.KEY_LEFT, e.KEY_RIGHT, e.KEY_ENTER, e.KEY_ESC]


class Pointer:
    def __init__(self, sx, sy, sw, sh):
        self.set_screen(sx, sy, sw, sh)
        cap = {
            e.EV_KEY: [e.BTN_LEFT, e.BTN_RIGHT, e.BTN_MIDDLE],
            e.EV_ABS: [(e.ABS_X, AbsInfo(0, 0, RANGE, 0, 0, 0)), (e.ABS_Y, AbsInfo(0, 0, RANGE, 0, 0, 0))],
            e.EV_REL: [e.REL_WHEEL, e.REL_HWHEEL],
        }
        self.ui = UInput(cap, name="kuse-pointer")
        self.kb = UInput({e.EV_KEY: NAV_KEYS}, name="kuse-keys")
        self.held = set()
        time.sleep(0.3)  # let the compositor pick the devices up

    def set_screen(self, sx, sy, sw, sh):
        """Absolute axes map onto KWin's whole virtual screen; keep it in sync (monitor hotplug)."""
        self.sx, self.sy, self.sw, self.sh = sx, sy, max(sw, 1), max(sh, 1)

    def move(self, x, y):
        ax = round((x - self.sx + 0.5) / self.sw * RANGE)
        ay = round((y - self.sy + 0.5) / self.sh * RANGE)
        self.ui.write(e.EV_ABS, e.ABS_X, max(0, min(RANGE, ax)))
        self.ui.write(e.EV_ABS, e.ABS_Y, max(0, min(RANGE, ay)))
        self.ui.syn()

    def button(self, btn, down):
        self.ui.write(e.EV_KEY, btn, 1 if down else 0)
        self.ui.syn()
        (self.held.add if down else self.held.discard)(btn)

    def click(self, btn=e.BTN_LEFT, times=1):
        for i in range(times):
            if i:
                time.sleep(0.04)
            self.button(btn, True)
            self.button(btn, False)

    def release_all(self):
        for btn in list(self.held):
            self.button(btn, False)

    def wheel(self, n, horizontal=False):
        self.ui.write(e.EV_REL, e.REL_HWHEEL if horizontal else e.REL_WHEEL, n)
        self.ui.syn()

    def tap(self, key):
        self.kb.write(e.EV_KEY, key, 1)
        self.kb.syn()
        self.kb.write(e.EV_KEY, key, 0)
        self.kb.syn()

    def close(self):
        self.release_all()
        self.ui.close()
        self.kb.close()
