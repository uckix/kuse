"""Find clickable elements through AT-SPI.

Fast path: one Collection.GetMatches query per window, then all GetExtents calls pipelined
asynchronously on the a11y bus (Telegram: 5.2 s tree walk -> ~0.4 s). Falls back to a tree walk
for toolkits without the Collection interface.
"""
import time
from dataclasses import dataclass, field

import gi
gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, Gio, GLib  # noqa: E402

R = Atspi.Role
S = Atspi.StateType
INTERACTIVE = [
    R.PUSH_BUTTON, R.TOGGLE_BUTTON, R.CHECK_BOX, R.RADIO_BUTTON, R.LINK, R.MENU_ITEM,
    R.CHECK_MENU_ITEM, R.RADIO_MENU_ITEM, R.MENU, R.PAGE_TAB, R.LIST_ITEM, R.TREE_ITEM,
    R.TABLE_CELL, R.ENTRY, R.PASSWORD_TEXT, R.COMBO_BOX, R.SLIDER, R.SPIN_BUTTON, R.ICON,
    R.TABLE_ROW,
]
# Containers that merely *have* actions in some toolkits; never useful as targets.
NOT_TARGETS = [
    R.FRAME, R.WINDOW, R.DIALOG, R.FILLER, R.PANEL, R.SCROLL_PANE, R.VIEWPORT, R.DOCUMENT_WEB,
    R.DOCUMENT_FRAME, R.TOOL_BAR, R.MENU_BAR, R.PAGE_TAB_LIST, R.LIST, R.TREE, R.TABLE,
    R.TREE_TABLE, R.SPLIT_PANE, R.SCROLL_BAR, R.STATUS_BAR, R.SEPARATOR, R.APPLICATION,
    R.SECTION, R.LANDMARK, R.LABEL, R.STATIC, R.PARAGRAPH, R.HEADING,
]
EDIT_ROLES = {R.ENTRY, R.PASSWORD_TEXT}
COORD_WINDOW = 1

try:  # don't let a frozen app block us (default D-Bus timeout is 25 s)
    Atspi.set_timeout(400, 2000)
except Exception:
    pass


@dataclass(eq=False)
class Element:
    x: float
    y: float
    w: float
    h: float
    editable: bool = False
    acc: object = field(default=None, repr=False)  # Atspi.Accessible, for debugging/names
    label: str = ""                                  # for synthetic targets (window buttons)

    @property
    def cx(self):
        return self.x + self.w / 2

    @property
    def cy(self):
        return self.y + self.h / 2

    def contains(self, x, y):
        return self.x <= x < self.x + self.w and self.y <= y < self.y + self.h

    @property
    def name(self):
        if self.acc is None:
            return self.label
        try:
            return self.acc.get_name() or ""
        except Exception:
            return ""

    @property
    def role(self):
        if self.acc is None:
            return "window button"
        try:
            return self.acc.get_role_name()
        except Exception:
            return "?"


def _rule(states=(S.SHOWING,), roles=(), roles_match=Atspi.CollectionMatchType.NONE,
          ifaces=(), ifaces_match=Atspi.CollectionMatchType.NONE):
    return Atspi.MatchRule.new(Atspi.StateSet.new(list(states)), Atspi.CollectionMatchType.ALL,
                               None, Atspi.CollectionMatchType.NONE,
                               list(roles), roles_match, list(ifaces), ifaces_match, False)


class Scanner:
    def __init__(self):
        self._conn = None
        self.r_roles = _rule(roles=INTERACTIVE, roles_match=Atspi.CollectionMatchType.ANY)
        self.r_action = _rule(roles=NOT_TARGETS, roles_match=Atspi.CollectionMatchType.NONE,
                              ifaces=["Action"], ifaces_match=Atspi.CollectionMatchType.ALL)
        self.r_edit = _rule(states=(S.SHOWING, S.EDITABLE))
        self.r_focus_edit = _rule(states=(S.FOCUSED, S.EDITABLE))

    # ---- plumbing
    def conn(self):
        if self._conn is None or self._conn.is_closed():
            addr = Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(
                "org.a11y.Bus", "/org/a11y/bus", "org.a11y.Bus", "GetAddress", None,
                GLib.VariantType("(s)"), Gio.DBusCallFlags.NONE, 1000, None).unpack()[0]
            self._conn = Gio.DBusConnection.new_for_address_sync(
                addr, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
                | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
        return self._conn

    @staticmethod
    def find_app(pid):
        desk = Atspi.get_desktop(0)
        for i in range(desk.get_child_count()):
            try:
                app = desk.get_child_at_index(i)
                if app and app.get_process_id() == pid:
                    return app
            except GLib.Error:
                continue
        return None

    @staticmethod
    def frames(app, w, h, prefer_active):
        """Top-level accessibles of `app` that correspond to a compositor window of size w x h."""
        out, active = [], []
        for i in range(app.get_child_count()):
            try:
                f = app.get_child_at_index(i)
                st = f.get_state_set()
                if not st.contains(S.SHOWING):
                    continue
                comp = f.get_component_iface()
                if not comp:
                    continue
                ex = comp.get_extents(Atspi.CoordType.WINDOW)
                if abs(ex.width - w) <= 3 and abs(ex.height - h) <= 3:
                    out.append(f)
                if prefer_active and st.contains(S.ACTIVE):
                    active.append(f)
            except GLib.Error:
                continue
        return active or out

    def _pipeline(self, calls, reply, budget):
        """Send many D-Bus calls at once and wait for all replies -> {index: unpacked reply}."""
        conn, res, pending = self.conn(), {}, [len(calls)]

        def done(c, r, i):
            try:
                res[i] = c.call_finish(r).unpack()[0]
            except GLib.Error:
                pass
            pending[0] -= 1

        for i, (bus, path, iface, method, args) in enumerate(calls):
            conn.call(bus, path, iface, method, args, GLib.VariantType(reply),
                      Gio.DBusCallFlags.NONE, 800, None, done, i)
        ctx, end = GLib.MainContext.default(), time.time() + budget
        while pending[0] > 0 and time.time() < end:
            ctx.iteration(False) or time.sleep(0.001)
        return res

    def _extents(self, accs, budget):
        return self._pipeline([(a.app.bus_name, a.path, "org.a11y.atspi.Component", "GetExtents",
                                GLib.Variant("(u)", (COORD_WINDOW,))) for a in accs], "((iiii))", budget)

    def _visible_parents(self, els, budget):
        """Drop elements whose parent is hidden. Qt keeps items of closed combo-box popups etc.
        flagged SHOWING; the Collection query only checks the element itself."""
        els = [x for x in els if x.acc is not None]
        parents = self._pipeline([(x.acc.app.bus_name, x.acc.path, "org.freedesktop.DBus.Properties", "Get",
                                   GLib.Variant("(ss)", ("org.a11y.atspi.Accessible", "Parent")))
                                  for x in els], "(v)", budget / 2)
        idx = [i for i in range(len(els)) if i in parents]
        states = self._pipeline([(parents[i][0], parents[i][1], "org.a11y.atspi.Accessible", "GetState", None)
                                 for i in idx], "(au)", budget / 2)
        word, bit = divmod(int(S.SHOWING), 32)
        hidden = {idx[j] for j, st in states.items() if len(st) > word and not (st[word] >> bit) & 1}
        return [x for i, x in enumerate(els) if i not in hidden]

    def _matches(self, frame, rule):
        return frame.get_collection_iface().get_matches(rule, Atspi.CollectionSortOrder.CANONICAL, 0, True)

    # ---- scanning
    def _collect_fast(self, frame, budget):
        accs, seen = [], set()
        for rule in (self.r_roles, self.r_action):
            for a in self._matches(frame, rule):
                if a.path not in seen:
                    seen.add(a.path)
                    accs.append(a)
        edit = {a.path for a in self._matches(frame, self.r_edit)}
        ext = self._extents(accs, budget)
        out = []
        for i, a in enumerate(accs):
            if i in ext:
                x, y, w, h = ext[i]
                out.append(Element(x, y, w, h, a.path in edit, a))
        return out

    def _collect_walk(self, frame, budget):
        out, ctx = [], {"n": 0, "deadline": time.time() + budget}
        inter, bad = set(INTERACTIVE), set(NOT_TARGETS)

        def walk(node, depth):
            if ctx["n"] > 6000 or time.time() > ctx["deadline"] or depth > 60:
                return
            ctx["n"] += 1
            try:
                st = node.get_state_set()
                if not st.contains(S.SHOWING):
                    return
                role = node.get_role()
                if role not in bad:
                    ok = role in inter
                    if not ok:
                        act = node.get_action_iface()
                        ok = bool(act and act.get_n_actions() > 0)
                    comp = node.get_component_iface() if ok else None
                    if comp:
                        e = comp.get_extents(Atspi.CoordType.WINDOW)
                        out.append(Element(e.x, e.y, e.width, e.height,
                                           role in EDIT_ROLES or st.contains(S.EDITABLE), node))
                for i in range(node.get_child_count()):
                    c = node.get_child_at_index(i)
                    if c:
                        walk(c, depth + 1)
            except GLib.Error:
                return

        walk(frame, 0)
        return out

    def _collect(self, frame, budget):
        try:
            if frame.get_collection_iface():
                return self._collect_fast(frame, budget)
        except GLib.Error:
            pass
        return self._collect_walk(frame, budget)

    def scan(self, st, budget=1.2):
        """Clickable elements (screen coords) of the active window plus panels/docks."""
        sources = []
        if st.get("pid") and "x" in st:
            sources.append((st["pid"], st["x"], st["y"], st["w"], st["h"], True))
        for d in st.get("docks", []):
            sources.append((d["pid"], d["x"], d["y"], d["w"], d["h"], False))
        end = time.time() + budget
        screen = (st["sx"], st["sy"], st["sx"] + st["sw"], st["sy"] + st["sh"])
        out = []
        for pid, ox, oy, ww, wh, is_main in sources:
            app = self.find_app(pid)
            if not app:
                continue
            area = max(ww * wh, 1)
            keys, found = set(), []
            for f in self.frames(app, ww, wh, prefer_active=is_main):
                for e in self._collect(f, max(0.1, end - time.time())):
                    if e.w <= 1 or e.h <= 1 or e.w * e.h > 0.6 * area:
                        continue
                    if not (0 <= e.cx < ww and 0 <= e.cy < wh):  # outside the window (scrolled away)
                        continue
                    e.x += ox
                    e.y += oy
                    if not (screen[0] <= e.cx < screen[2] and screen[1] <= e.cy < screen[3]):
                        continue
                    key = (round(e.cx / 4), round(e.cy / 4), round(e.w / 8), round(e.h / 8))
                    if key in keys:
                        continue
                    keys.add(key)
                    found.append(e)
            out += self._visible_parents(found, max(0.2, end - time.time()))
        return out

    def focused_editable_at(self, st, x, y):
        """True if the active window's focused element is an editable field under (x, y)."""
        app = self.find_app(st.get("pid", 0))
        if not app or "x" not in st:
            return False
        try:
            for f in self.frames(app, st["w"], st["h"], prefer_active=True):
                for a in self._matches(f, self.r_focus_edit):
                    e = a.get_component_iface().get_extents(Atspi.CoordType.WINDOW)
                    if e.x + st["x"] <= x < e.x + st["x"] + e.width and e.y + st["y"] <= y < e.y + st["y"] + e.height:
                        return True
        except GLib.Error:
            pass
        return False
