"""Ask KWin (via a one-shot KWin script) for the active window, its popups, panels, cursor and screen.

Wayland apps/AT-SPI only know window-relative coordinates, so window origins come from the
compositor. A query costs ~7 ms.
"""
import json
import os
import threading
import time

from gi.repository import Gio, GLib

NAME = "org.kuse.Daemon"
PATH = "/org/kuse/Daemon"
IFACE = "org.kuse.Daemon"
SCRIPT_ID = "kuse-state"
XML = f"""<node><interface name='{IFACE}'>
<method name='State'><arg type='s' name='json' direction='in'/></method></interface></node>"""

JS_TMPL = """
var w = workspace.activeWindow, c = workspace.cursorPos, v = workspace.virtualScreenGeometry;
var r = {cx: c.x, cy: c.y, sx: v.x, sy: v.y, sw: v.width, sh: v.height, pid: 0, popups: [], docks: []};
if (w) { var g = w.clientGeometry;
  r.pid = w.pid; r.x = g.x; r.y = g.y; r.w = g.width; r.h = g.height;
  r.cls = w.resourceClass; r.full = w.fullScreen;
  var f = w.frameGeometry; r.fx = f.x; r.fy = f.y; r.fw = f.width; r.fh = f.height;
  r.noBorder = w.noBorder; r.minimizable = w.minimizable; r.maximizable = w.maximizable;
  r.closeable = w.closeable; }
var all = workspace.stackingOrder;
for (var i = 0; i < all.length; i++) {
  var o = all[i];
  if (o.minimized || o.deleted || o.hidden) continue;
  var q = o.clientGeometry, rec = {pid: o.pid, x: q.x, y: q.y, w: q.width, h: q.height, cls: o.resourceClass};
  if (o.tooltip || o.notification || o.criticalNotification || o.onScreenDisplay || o.splash) continue;
  if (o.popupWindow) r.popups.push(rec);          // any app's menus (panel/desktop menus belong to plasmashell)
  else if (o.dock || o.appletPopup || (!o.normalWindow && !o.desktopWindow && o !== w))
    r.docks.push(rec);   // panels, applet popups, Plasma dialogs (panel settings...): extra target sources
}
callDBus("@NAME@", "@PATH@", "@IFACE@", "State", JSON.stringify(r));
"""


HOTKEY_PATH = "/org/kuse/Hotkey"
HOTKEY_IFACE = "org.kuse.Hotkey"
HOTKEY_XML = f"""<node><interface name='{HOTKEY_IFACE}'><method name='Toggle'/></interface></node>"""
# A real KDE global shortcut: KWin consumes the keystroke, so apps never receive Meta+Space
# (otherwise Qt types a space into the focused text field). Rebindable in System Settings > Shortcuts.
HOTKEY_JS = """
registerShortcut("@ID@", "kuse: toggle smart pointer", "@KEYS@", function () {
  callDBus("@BUS@", "@PATH@", "@IFACE@", "Toggle");
});
"""


class HotkeyListener:
    """Receives Toggle() from the KWin shortcut on a private connection + thread, and signals the
    main loop through a pipe (the main loop does not iterate GLib while idle)."""

    def __init__(self, bus_name):
        self.bus_name = bus_name
        self.rfd, self.wfd = os.pipe()
        os.set_blocking(self.rfd, False)
        ready = threading.Event()
        threading.Thread(target=self._run, args=(ready,), daemon=True).start()
        ready.wait(3)

    def _run(self, ready):
        ctx = GLib.MainContext.new()
        ctx.push_thread_default()
        addr = Gio.dbus_address_get_for_bus_sync(Gio.BusType.SESSION, None)
        conn = Gio.DBusConnection.new_for_address_sync(
            addr, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
            | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
        node = Gio.DBusNodeInfo.new_for_xml(HOTKEY_XML)
        conn.register_object(HOTKEY_PATH, node.interfaces[0], self._on_call, None, None)
        Gio.bus_own_name_on_connection(conn, self.bus_name, Gio.BusNameOwnerFlags.NONE, None, None)
        loop = GLib.MainLoop.new(ctx, False)
        ready.set()
        loop.run()

    def _on_call(self, conn, sender, path, iface, method, params, invocation):
        os.write(self.wfd, b"t")
        invocation.return_value(None)

    def drain(self):
        try:
            return len(os.read(self.rfd, 64))
        except BlockingIOError:
            return 0


class KWin:
    def __init__(self, name=NAME):
        self.name = name
        self.script_id = SCRIPT_ID + "-" + name
        self.script_file = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), f"kuse-{name}.js")
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.result = None
        node = Gio.DBusNodeInfo.new_for_xml(XML)
        self.bus.register_object(PATH, node.interfaces[0], self._on_call, None, None)
        Gio.bus_own_name_on_connection(self.bus, name, Gio.BusNameOwnerFlags.NONE, None, None)
        with open(self.script_file, "w") as f:
            f.write(JS_TMPL.replace("@NAME@", name).replace("@PATH@", PATH).replace("@IFACE@", IFACE))
        self._enable_a11y()

    def _enable_a11y(self):
        """Tell apps (Firefox, GTK...) that an assistive technology is running."""
        for prop in ("IsEnabled", "ScreenReaderEnabled"):
            try:
                self.bus.call_sync(
                    "org.a11y.Bus", "/org/a11y/bus", "org.freedesktop.DBus.Properties", "Set",
                    GLib.Variant("(ssv)", ("org.a11y.Status", prop, GLib.Variant("b", True))),
                    None, Gio.DBusCallFlags.NONE, 1000, None)
            except GLib.Error:
                pass

    def _on_call(self, conn, sender, path, iface, method, params, invocation):
        try:
            self.result = json.loads(params.unpack()[0])
        except (ValueError, TypeError):
            pass
        invocation.return_value(None)

    def _call(self, path, iface, method, args, reply):
        return self.bus.call_sync("org.kde.KWin", path, iface, method, args,
                                  GLib.VariantType(reply) if reply else None,
                                  Gio.DBusCallFlags.NONE, 1500, None)

    def _unload(self):
        try:
            self._call("/Scripting", "org.kde.kwin.Scripting", "unloadScript",
                       GLib.Variant("(s)", (self.script_id,)), "(b)")
        except GLib.Error:
            pass

    def query(self, timeout=1.0):
        """Return dict(cx,cy,sx,sy,sw,sh,pid,x,y,w,h,cls,popups,docks) or None."""
        self.result = None
        self._unload()
        try:
            sid = self._call("/Scripting", "org.kde.kwin.Scripting", "loadScript",
                             GLib.Variant("(ss)", (self.script_file, self.script_id)), "(i)").unpack()[0]
            self._call(f"/Scripting/Script{sid}", "org.kde.kwin.Script", "run", None, None)
        except GLib.Error as e:
            print("kwin query failed:", e, flush=True)
            return None
        ctx = GLib.MainContext.default()
        end = time.time() + timeout
        while self.result is None and time.time() < end:
            ctx.iteration(False) or time.sleep(0.001)
        self._unload()
        return self.result

    # ---- persistent global shortcut
    def _hotkey_id(self):
        return "kuse-hotkey-" + self.name

    def load_hotkey(self, keys, bus_name):
        path = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), f"kuse-hotkey-{self.name}.js")
        with open(path, "w") as f:
            f.write(HOTKEY_JS.replace("@ID@", "kuse-toggle-" + self.name).replace("@KEYS@", keys)
                    .replace("@BUS@", bus_name).replace("@PATH@", HOTKEY_PATH).replace("@IFACE@", HOTKEY_IFACE))
        self.unload_hotkey()
        try:
            sid = self._call("/Scripting", "org.kde.kwin.Scripting", "loadScript",
                             GLib.Variant("(ss)", (path, self._hotkey_id())), "(i)").unpack()[0]
            self._call(f"/Scripting/Script{sid}", "org.kde.kwin.Script", "run", None, None)
            return True
        except GLib.Error as e:
            print("hotkey registration failed:", e, flush=True)
            return False

    def hotkey_loaded(self):
        try:
            return self._call("/Scripting", "org.kde.kwin.Scripting", "isScriptLoaded",
                              GLib.Variant("(s)", (self._hotkey_id(),)), "(b)").unpack()[0]
        except GLib.Error:
            return False

    def unload_hotkey(self):
        try:
            self._call("/Scripting", "org.kde.kwin.Scripting", "unloadScript",
                       GLib.Variant("(s)", (self._hotkey_id(),)), "(b)")
        except GLib.Error:
            pass

    def osd(self, text, icon="input-mouse"):
        """Plasma's centred OSD (like the volume popup): transient, not kept in notification history."""
        try:
            self.bus.call_sync("org.kde.plasmashell", "/org/kde/osdService", "org.kde.osdService",
                               "showText", GLib.Variant("(ss)", (icon, text)), None,
                               Gio.DBusCallFlags.NO_AUTO_START, 300, None)
            return True
        except GLib.Error:
            return False
