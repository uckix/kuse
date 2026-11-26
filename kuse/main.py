"""kuse daemon: Super+Space toggles a smart keyboard pointer.

  W/A/S/D      jump to the nearest clickable element in that direction
               (no element that way -> small step; in an open menu -> arrow keys)
  Shift+WASD   free, accelerating movement (canvases, video, anything undetected)
  Space        left click (in a menu: Enter)      Enter  click and leave the mode
  C            right click      Q  middle click      X  double click
  V            toggle drag (hold left button; move; V or Space to drop)
  R / F        scroll up / down
  Esc          close menu if one is open, otherwise leave   Super+Space  leave
"""
import fcntl
import os
import selectors
import signal
import subprocess
import sys
import threading
import time
import traceback

from evdev import InputDevice, ecodes as e, list_devices

from . import __version__, config, decor, nav
from .a11y import Scanner
from .kwin import NAME, HotkeyListener, KWin
from .pointer import Pointer

# ---- tunables
FREE_MIN_SPEED = 150      # px/s when Shift+WASD starts
FREE_MAX_SPEED = 1800     # px/s after FREE_ACCEL_TIME seconds held
FREE_ACCEL_TIME = 0.8
STEP = 60                 # px moved by WASD when there is no element in that direction
ANIMATE = True            # glide to targets instead of teleporting
ANIM_MIN = 0.09           # s, glide duration for short hops
ANIM_MAX = 0.22           # s, cap for long hops
ANIM_PER_PX = 0.00025     # s added per pixel of distance
ANIM_FPS = 240
RESCAN_AFTER_CLICK = 0.35
RESCAN_AFTER_SCROLL = 0.25
RESCAN_LATE = 1.3        # second look after a click: slow windows (settings dialogs) appear late
MENU_GONE_AFTER = 0.3    # a menu counts as closed after this long without any popup
RESCAN_IF_OLDER = 5.0     # rescan before a hop if the element list is older than this
SYNC_IF_IDLE = 0.4        # re-read the real cursor/window if we haven't moved it for this long
WATCHDOG = 3.0            # force-release the keyboard if the loop is stuck this long
DEVICE_POLL = 2.0         # keyboard hotplug check interval
MIN_POPUP = 30            # px; smaller popups are treated as tooltips

BUS = os.environ.get("KUSE_BUS", NAME)
ONLY_DEVICE = os.environ.get("KUSE_DEVICE")  # tests: listen to this device only
# "Meta+Space" (any KDE key sequence) = KWin global shortcut, consumed before apps see it.
# "evdev:KEY_F24" = toggle on that single key read straight from the keyboard (used by tests).
HOTKEY = "Meta+Space"

# user settings (~/.config/kuse/config.toml), then environment overrides
globals().update(config.load())
HOTKEY = os.environ.get("KUSE_HOTKEY", HOTKEY)
if os.environ.get("KUSE_ANIMATE") == "0":
    ANIMATE = False
EVDEV_HOTKEY = getattr(e, HOTKEY[6:]) if HOTKEY.startswith("evdev:") else None

MOVE_KEYS = {e.KEY_W: "w", e.KEY_A: "a", e.KEY_S: "s", e.KEY_D: "d"}
MENU_KEYS = {"w": e.KEY_UP, "s": e.KEY_DOWN, "a": e.KEY_LEFT, "d": e.KEY_RIGHT}
SHIFTS = {e.KEY_LEFTSHIFT, e.KEY_RIGHTSHIFT}
METAS = {e.KEY_LEFTMETA, e.KEY_RIGHTMETA}


DEBUG = os.environ.get("KUSE_DEBUG") == "1"


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def debug(*a):
    if DEBUG:
        log("debug:", *a)


class Keyboards:
    """Keyboard devices: discovery, hotplug, grab/ungrab, physical key state."""

    def __init__(self, sel):
        self.sel = sel
        self.devs = {}        # path -> InputDevice
        self.rejected = set()  # paths that aren't keyboards (don't reopen every poll)
        self.grabbed = False

    @staticmethod
    def wanted(d):
        if ONLY_DEVICE:
            return d.name == ONLY_DEVICE
        keys = d.capabilities().get(e.EV_KEY, [])
        return e.KEY_A in keys and e.KEY_SPACE in keys and not d.name.lower().startswith("kuse")

    def sync(self):
        paths = set(list_devices())
        self.rejected &= paths
        for p in list(self.devs):
            if p not in paths:
                self.drop(self.devs[p])
        for p in paths - set(self.devs) - self.rejected:
            try:
                d = InputDevice(p)
            except OSError:
                continue
            if not self.wanted(d):
                d.close()
                self.rejected.add(p)
                continue
            self.devs[p] = d
            self.sel.register(d, selectors.EVENT_READ)
            if self.grabbed:
                self._grab(d)
            log("keyboard added:", d.name)

    def drop(self, d):
        self.devs.pop(d.path, None)
        try:
            self.sel.unregister(d)
        except (KeyError, ValueError):
            pass
        try:
            d.close()
        except OSError:
            pass
        log("keyboard removed:", d.name)

    def held(self):
        keys = set()
        for d in list(self.devs.values()):
            try:
                keys |= set(d.active_keys())
            except OSError:
                self.drop(d)
        return keys

    def _grab(self, d):
        try:
            d.grab()
        except OSError:
            pass

    def grab(self):
        self.grabbed = True
        for d in list(self.devs.values()):
            self._grab(d)

    def ungrab(self):
        self.grabbed = False
        for d in list(self.devs.values()):
            try:
                d.ungrab()
            except OSError:
                pass


class Kuse:
    def __init__(self):
        self.kw = KWin(BUS)
        st = self.kw.query() or {"sx": 0, "sy": 0, "sw": 1366, "sh": 768, "cx": 683, "cy": 384}
        self.st = st
        self.ptr = Pointer(st["sx"], st["sy"], st["sw"], st["sh"])
        self.scanner = Scanner()
        self.sel = selectors.DefaultSelector()
        self.kbd = Keyboards(self.sel)
        self.kbd.sync()
        self.hot = None
        if EVDEV_HOTKEY is None:
            self.hot = HotkeyListener(BUS + ".Hotkey")
            self.sel.register(self.hot.rfd, selectors.EVENT_READ, "hotkey")
            self.kw.load_hotkey(HOTKEY, BUS + ".Hotkey")
        self.active = self.exiting = False
        self.mods = set()          # modifiers as seen in the event stream (kernel state can be ahead)
        self.elements, self.cur, self.scanned_at = [], None, 0.0
        self.x, self.y = float(st["cx"]), float(st["cy"])
        self.last_move = 0.0
        self.anim = None           # (x0, y0, x1, y1, t0, duration) while gliding
        self.px, self.py = self.x, self.y  # where the pointer is actually shown right now
        self.move_keys, self.hold_t0, self.last_tick = set(), 0.0, 0.0
        self.rescans, self.check_edit = [], False
        self.menu = False
        self.menu_closing, self.menu_empty_since = False, None
        self.dragging = False
        self.why = ""
        self.beat, self.watchdog_fired = time.time(), False

    # ---------------------------------------------------------------- feedback
    def show(self, text):
        if not self.kw.osd(text):
            subprocess.Popen(["notify-send", "-e", "-a", "kuse", "-t", "1000", "kuse", text],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # ---------------------------------------------------------------- state
    @staticmethod
    def _win(st):
        return (st.get("pid"), st.get("x"), st.get("y"), st.get("w"), st.get("h"))

    @staticmethod
    def _popups(st, min_size=MIN_POPUP):
        return [p for p in st.get("popups", []) if p["w"] >= min_size and p["h"] >= min_size]

    def refresh(self, st=None, first=False):
        before = self._popups(self.st)
        st = st or self.kw.query()
        if not st:
            return
        self.st = st
        self.ptr.set_screen(st["sx"], st["sy"], st["sw"], st["sh"])
        if first:
            self.x, self.y = float(st["cx"]), float(st["cy"])
            self.px, self.py = self.x, self.y
        self.elements = self.scanner.scan(st) + decor.targets(st)
        self.scanned_at = time.time()
        self.cur = nav.under(self.elements, self.x, self.y)
        popups = self._popups(st)
        self._menu_update(st, before, first)
        log(f"scan: {st.get('cls')} targets={len(self.elements)} popups={len(popups)} menu={self.menu}")
        debug("popups", st.get("popups"), "extra", [(d.get("cls"), d["w"], d["h"]) for d in st.get("docks", [])])
        if self.check_edit:
            self.check_edit = False
            if self.scanner.focused_editable_at(st, self.x, self.y):
                self.leave("typing")

    def _menu_update(self, st, before=None, first=False):
        """Menu mode (WASD = arrows). KWin can briefly report no popup while Plasma takes focus,
        so a menu only counts as closed when we closed it, or after MENU_GONE_AFTER without popups."""
        popups, now = self._popups(st), time.time()
        if popups:
            self.menu_empty_since = None
            if first:
                self.menu = bool(self._popups(st, 60))  # a menu was already open when we started
            elif before is not None and any(p not in before for p in popups):
                self.menu = True                          # a popup opened after our click
        elif self.menu:
            if self.menu_closing or first:
                self.menu = False
            elif self.menu_empty_since is None:
                self.menu_empty_since = now
            elif now - self.menu_empty_since > MENU_GONE_AFTER:
                self.menu = False
        if not self.menu:
            self.menu_empty_since = None
        self.menu_closing = False

    def schedule(self, *delays, replace=False):
        """Queue rescans (debounced with replace=True, e.g. while scrolling)."""
        if replace:
            self.rescans.clear()
        now = time.time()
        self.rescans = sorted(set(self.rescans) | {now + d for d in delays})

    def sync(self):
        """Pick up changes we didn't cause: touchpad moves, window switches, closed menus."""
        if time.time() - self.last_move < SYNC_IF_IDLE:
            return
        st = self.kw.query()
        if not st:
            return
        self.last_move = time.time()
        if self._win(st) != self._win(self.st) or time.time() - self.scanned_at > RESCAN_IF_OLDER:
            self.x, self.y = float(st["cx"]), float(st["cy"])
            self.px, self.py = self.x, self.y
            self.refresh(st)
            return
        self._menu_update(st)
        self.st = st
        if abs(st["cx"] - self.x) > 2 or abs(st["cy"] - self.y) > 2:
            self.x, self.y = float(st["cx"]), float(st["cy"])
            self.px, self.py = self.x, self.y
            self.cur = nav.under(self.elements, self.x, self.y)

    # ---------------------------------------------------------------- mode on/off
    def enter(self):
        t = time.time()
        while self.kbd.held():  # never grab while a key is down: the compositor would see it stuck
            if time.time() - t > 1.5:
                self.show("kuse: release all keys")
                return
            time.sleep(0.01)
        self.kbd.grab()  # grab BEFORE scanning so fast keystrokes don't leak into the app
        self.active, self.exiting = True, False
        self.move_keys.clear()
        self.mods.clear()
        self.refresh(first=True)
        log("mode ON")
        self.show(f"kuse ON · {len(self.elements)} targets" + (" · menu" if self.menu else ""))

    def leave(self, why=""):
        if self.anim:
            self.place()
        self.ptr.release_all()
        self.dragging = False
        self.exiting = True
        self.move_keys.clear()
        self.rescans.clear()
        self.why = why
        self.maybe_ungrab()

    def maybe_ungrab(self):
        if self.exiting and not self.kbd.held():
            self.kbd.ungrab()
            self.active = self.exiting = False
            log("mode OFF", self.why)
            self.show("kuse OFF" + (f" · {self.why}" if self.why else ""))

    def force_off(self, why):
        """Emergency: release everything now, even with keys held."""
        self.ptr.release_all()
        self.kbd.ungrab()
        self.active = self.exiting = self.dragging = self.menu = False
        self.move_keys.clear()
        log("mode OFF (forced):", why)
        self.show(f"kuse OFF · {why}")

    # ---------------------------------------------------------------- actions
    def goto(self, x, y, animate=False):
        s = self.st
        self.x = max(s["sx"], min(s["sx"] + s["sw"] - 1, x))
        self.y = max(s["sy"], min(s["sy"] + s["sh"] - 1, y))
        self.last_move = time.time()
        dist = ((self.x - self.px) ** 2 + (self.y - self.py) ** 2) ** 0.5
        if animate and ANIMATE and dist > 4:
            # start from where the pointer is shown now, so chained hops (held key) stay smooth
            dur = min(ANIM_MAX, ANIM_MIN + dist * ANIM_PER_PX)
            self.anim = (self.px, self.py, self.x, self.y, time.time(), dur)
            self.anim_step()
        else:
            self.anim = None
            self._show_at(self.x, self.y)

    def _show_at(self, x, y):
        self.px, self.py = x, y
        self.ptr.move(x, y)

    def anim_step(self):
        x0, y0, x1, y1, t0, dur = self.anim
        t = (time.time() - t0) / dur
        if t >= 1:
            self.anim = None
            self._show_at(x1, y1)
            return
        k = 1 - (1 - t) ** 3  # ease-out cubic: fast start, gentle landing
        self._show_at(x0 + (x1 - x0) * k, y0 + (y1 - y0) * k)
        self.last_move = time.time()

    def place(self):
        """Finish any glide and put the pointer exactly on the logical position (before clicks etc.)."""
        self.anim = None
        self._show_at(self.x, self.y)

    def jump(self, k):
        if self.menu:
            self.ptr.tap(MENU_KEYS[k])
            return
        t = nav.pick(self.elements, self.x, self.y, k, self.cur)
        if t:
            debug(f"hop {k}: {t.role} {t.name[:30]!r} at ({t.cx:.0f},{t.cy:.0f})")
            self.cur = t
            self.goto(t.cx, t.cy, animate=True)
        else:  # nothing that way (or app without accessibility): nudge the cursor
            dx, dy = nav.DIRS[k]
            self.cur = None
            self.goto(self.x + dx * STEP, self.y + dy * STEP, animate=True)

    def click(self, btn=e.BTN_LEFT, times=1):
        self.place()
        if self.dragging and btn == e.BTN_LEFT:
            self.ptr.button(e.BTN_LEFT, False)  # drop
            self.dragging = False
        else:
            self.ptr.click(btn, times)
        if btn == e.BTN_LEFT and self.cur and self.cur.editable:
            return self.leave("typing")  # text field: let the user type
        self.check_edit = btn == e.BTN_LEFT
        self.schedule(RESCAN_AFTER_CLICK, RESCAN_LATE)

    def scroll(self, n):
        self.place()
        self.ptr.wheel(n)
        self.schedule(RESCAN_AFTER_SCROLL, replace=True)

    # ---------------------------------------------------------------- events
    def on_key(self, code, value):
        if code in METAS | SHIFTS:
            (self.mods.add if value else self.mods.discard)(code)
            if code in SHIFTS and value == 0:
                self.move_keys.clear()  # Shift released: stop free movement
        if not self.active:  # idle: the KWin shortcut wakes us; evdev hotkey only in test mode
            if EVDEV_HOTKEY is not None and code == EVDEV_HOTKEY and value == 1:
                self.enter()
            return
        if self.exiting:
            return
        if code in MOVE_KEYS:
            k = MOVE_KEYS[code]
            if value == 0:
                self.move_keys.discard(k)
            elif SHIFTS & self.mods:
                if not self.move_keys:
                    self.hold_t0 = self.last_tick = time.time()
                self.move_keys.add(k)
            else:
                if value == 1:
                    self.sync()
                elif time.time() - self.scanned_at > RESCAN_IF_OLDER:
                    self.refresh()
                self.jump(k)
            return
        if value == 0:
            return
        first = value == 1
        if (code == e.KEY_SPACE and METAS & self.mods) or code == EVDEV_HOTKEY:
            self.leave()
        elif code == e.KEY_ESC:
            self.sync()
            if self.menu:
                self.ptr.tap(e.KEY_ESC)
                self.menu_closing = True
                self.schedule(RESCAN_AFTER_CLICK)
            else:
                self.leave()
        elif code == e.KEY_SPACE and first:
            self.sync()
            if self.menu:
                self.ptr.tap(e.KEY_ENTER)
                self.menu_closing = True
                self.schedule(RESCAN_AFTER_CLICK, RESCAN_LATE)
            else:
                self.click()
        elif code in (e.KEY_ENTER, e.KEY_KPENTER) and first:
            self.sync()
            if self.menu:
                self.ptr.tap(e.KEY_ENTER)
            else:
                self.place()
                self.ptr.click()
            self.leave()
        elif code == e.KEY_C and first:
            self.sync()
            self.click(e.BTN_RIGHT)
        elif code == e.KEY_Q and first:
            self.sync()
            self.click(e.BTN_MIDDLE)
        elif code == e.KEY_X and first:
            self.sync()
            self.click(e.BTN_LEFT, 2)
        elif code == e.KEY_V and first:
            self.sync()
            self.place()
            self.dragging = not self.dragging
            self.ptr.button(e.BTN_LEFT, self.dragging)
            self.show("kuse · drag" if self.dragging else "kuse · dropped")
            if not self.dragging:
                self.schedule(RESCAN_AFTER_CLICK)
        elif code == e.KEY_R:
            self.sync() if first else None
            self.scroll(1)
        elif code == e.KEY_F:
            self.sync() if first else None
            self.scroll(-1)

    def tick(self):
        now = time.time()
        dt, self.last_tick = now - self.last_tick, now
        frac = min((now - self.hold_t0) / FREE_ACCEL_TIME, 1.0)
        speed = FREE_MIN_SPEED + (FREE_MAX_SPEED - FREE_MIN_SPEED) * frac
        dx = ("d" in self.move_keys) - ("a" in self.move_keys)
        dy = ("s" in self.move_keys) - ("w" in self.move_keys)
        if dx or dy:
            norm = (dx * dx + dy * dy) ** 0.5
            self.cur = None
            self.goto(self.x + dx / norm * speed * dt, self.y + dy / norm * speed * dt)

    def toggle(self):
        if not self.active:
            self.enter()
        elif not self.exiting:
            self.leave()

    def safe(self, fn, *a):
        try:
            fn(*a)
        except Exception:
            log("error:\n" + traceback.format_exc())
            if self.active:
                self.force_off("error")

    def _watchdog(self):
        while True:
            time.sleep(0.5)
            if self.active and time.time() - self.beat > WATCHDOG:
                self.kbd.ungrab()  # give the keyboard back even though the main loop is stuck
                self.watchdog_fired = True
                log("watchdog: main loop stuck, keyboard released")
                time.sleep(WATCHDOG)

    def run(self):
        log(f"kuse running - hotkey {HOTKEY}. keyboards:", [d.name for d in self.kbd.devs.values()])
        threading.Thread(target=self._watchdog, daemon=True).start()
        next_poll = time.time() + DEVICE_POLL
        try:
            while True:
                self.beat = time.time()
                if self.watchdog_fired:
                    self.watchdog_fired = False
                    self.force_off("app not responding")
                timeouts = [max(0.0, next_poll - time.time())]
                if self.move_keys:
                    timeouts.append(0.008)
                if self.anim:
                    timeouts.append(1 / ANIM_FPS)
                if self.rescans:
                    timeouts.append(max(0.0, self.rescans[0] - time.time()))
                for key, _ in self.sel.select(min(timeouts)):
                    if key.data == "hotkey":
                        if self.hot.drain():
                            self.safe(self.toggle)
                        continue
                    dev = key.fileobj
                    try:
                        events = list(dev.read())
                    except BlockingIOError:
                        continue
                    except OSError:  # unplugged / suspended
                        self.kbd.drop(dev)
                        continue
                    for ev in events:
                        if ev.type == e.EV_KEY:
                            self.safe(self.on_key, ev.code, ev.value)
                self.beat = time.time()
                if self.anim:
                    self.safe(self.anim_step)
                if self.move_keys:
                    self.safe(self.tick)
                if self.rescans and time.time() >= self.rescans[0]:
                    now = time.time()
                    self.rescans = [t for t in self.rescans if t > now]
                    if self.active and not self.exiting:
                        self.safe(self.refresh)
                if time.time() >= next_poll:
                    next_poll = time.time() + DEVICE_POLL
                    self.safe(self.kbd.sync)
                    if self.hot and not self.kw.hotkey_loaded():  # KWin restarted
                        self.safe(self.kw.load_hotkey, HOTKEY, BUS + ".Hotkey")
                self.safe(self.maybe_ungrab)
        finally:
            self.kbd.ungrab()
            self.ptr.close()
            if self.hot:
                self.kw.unload_hotkey()


def single_instance():
    path = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), f"kuse-{BUS}.lock")
    fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("kuse is already running", file=sys.stderr)
        sys.exit(1)
    return fd


def cli_scan():
    kw = KWin("org.kuse.Cli")
    st = kw.query()
    print("state:", st)
    t = time.time()
    els = Scanner().scan(st) if st else []
    print(f"{len(els)} elements in {1000 * (time.time() - t):.0f} ms")
    for el in els[:25]:
        print(f"  {el.role:12} {el.name[:28]!r:32} ({el.cx:.0f},{el.cy:.0f}) {'EDIT' if el.editable else ''}")


def cli_move(x, y):
    kw = KWin("org.kuse.Cli")
    st = kw.query()
    p = Pointer(st["sx"], st["sy"], st["sw"], st["sh"])
    before = (st["cx"], st["cy"])
    p.move(x, y)
    time.sleep(0.2)
    after = kw.query()
    print(f"cursor before={before} target=({x},{y}) after=({after['cx']},{after['cy']})")
    p.close()


USAGE = f"""kuse {__version__} - drive your pointer with the keyboard

usage: kuse <command>

  status     is kuse running?
  start      start kuse (and keep it running after login)
  stop       stop kuse
  restart    restart kuse (after changing settings)
  logs       show what kuse has been doing
  config     open the settings file
  scan       list what kuse can click in the focused window (troubleshooting)
  run        run kuse in this terminal (what the background service does)
  version    print the version
"""


def _systemctl(*args):
    return subprocess.call(["systemctl", "--user", *args, "kuse.service"])


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "help"
    if cmd == "run":
        _lock = single_instance()  # noqa: F841  (held for the process lifetime)
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        log(f"kuse {__version__}")
        Kuse().run()
    elif cmd == "status":
        sys.exit(_systemctl("status", "--no-pager", "--lines=5"))
    elif cmd == "start":
        sys.exit(_systemctl("enable", "--now"))
    elif cmd == "stop":
        sys.exit(_systemctl("stop"))
    elif cmd == "restart":
        sys.exit(_systemctl("restart"))
    elif cmd == "logs":
        os.execvp("journalctl", ["journalctl", "--user", "-u", "kuse.service", "-n", "60", "--no-pager"])
    elif cmd == "config":
        config.write_template()
        print(config.PATH)
        if sys.stdout.isatty():
            subprocess.call(["xdg-open", config.PATH])
    elif cmd == "scan":
        cli_scan()
    elif cmd == "cursor":
        print(KWin("org.kuse.Cli").query(), flush=True)
    elif cmd == "move":
        cli_move(float(sys.argv[2]), float(sys.argv[3]))
    elif cmd in ("version", "--version", "-V"):
        print(__version__)
    else:
        print(USAGE + "\nKeys (after pressing the hotkey):\n" + __doc__.split("\n", 2)[2])
