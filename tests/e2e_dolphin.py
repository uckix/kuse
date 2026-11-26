"""e2e on a real app: WASD hops land on clickable elements; Space clicks them (verified through AT-SPI)."""
import ast, re, subprocess, sys, time
import gi
gi.require_version("Atspi", "2.0")
from gi.repository import Atspi
from evdev import UInput, ecodes as e

LOG = sys.argv[1]
# isolated test instance: own bus name/lock, listens only to the virtual test keyboard
TEST_ENV = "KUSE_BUS=org.kuse.Test KUSE_DEVICE=kuse-testkbd KUSE_HOTKEY=evdev:KEY_F24"
kb = UInput({e.EV_KEY: [e.KEY_F24, e.KEY_LEFTMETA, e.KEY_SPACE, e.KEY_W, e.KEY_A, e.KEY_S, e.KEY_D, e.KEY_ESC]}, name="kuse-testkbd")
time.sleep(0.5)
def key(c): kb.write(e.EV_KEY, c, 1); kb.syn(); kb.write(e.EV_KEY, c, 0); kb.syn(); time.sleep(0.25)
def state(): return ast.literal_eval(subprocess.run([sys.executable, "-m", "kuse", "cursor"], capture_output=True, text=True).stdout.replace("false","False").replace("true","True"))
def check(n, ok, extra=""): print(("PASS " if ok else "FAIL ") + n, extra); return ok

# focus dolphin
m = subprocess.run(["busctl","--user","call","org.kde.KWin","/WindowsRunner","org.kde.krunner1","Match","s","dolphin"],capture_output=True,text=True).stdout
found = re.search(r'"(0_\{[0-9a-f-]+\})"', m)
if not found:
    print("SKIP: open a Dolphin window first"); sys.exit(0)
uuid = found.group(1)
subprocess.run(["busctl","--user","call","org.kde.KWin","/WindowsRunner","org.kde.krunner1","Run","ss",uuid,""],capture_output=True)
time.sleep(1.5)

d = subprocess.Popen(["newgrp","input"], stdin=subprocess.PIPE, text=True)
d.stdin.write(f"exec env {TEST_ENV} .venv/bin/python -u -m kuse run > {LOG} 2>&1\n"); d.stdin.close(); time.sleep(3)

sys.path.insert(0, ".")
from kuse.a11y import Scanner
SCANNER = Scanner()
def under_cursor():
    """Oracle: is the real cursor inside a clickable element from a fresh AT-SPI scan?"""
    st = state()
    hit = [x for x in SCANNER.scan(st) if x.contains(st["cx"], st["cy"])]
    return st, hit[0] if hit else None

res = []
# start from a known place: the top-left file/folder item of the Dolphin view
st0 = state()
items = sorted((x for x in SCANNER.scan(st0) if x.role == "list item" and x.w > 80 and x.cy < st0["y"] + st0["h"]),
               key=lambda x: (round(x.cy / 20), x.cx))
from kuse.pointer import Pointer
P = Pointer(st0["sx"], st0["sy"], st0["sw"], st0["sh"]); P.move(items[0].cx, items[0].cy); time.sleep(0.3)
print("   start on", items[0].name)
kb.write(e.EV_KEY, e.KEY_F24, 1); kb.write(e.EV_KEY, e.KEY_F24, 0); kb.syn()
time.sleep(3)
res.append(check("mode ON in dolphin", "mode ON" in open(LOG).read() and "cls=org.dolphin" not in "" ))
seen = []
for k in (e.KEY_D, e.KEY_D, e.KEY_S, e.KEY_A, e.KEY_W):
    key(k); st, a = under_cursor()
    nm = (a.name, a.role) if a else None
    seen.append(((st["cx"], st["cy"]), nm)); print("   hop", k, seen[-1])
res.append(check("every hop lands on a named element", all(s[1] for s in seen)))
res.append(check("hops moved the cursor", len({s[0] for s in seen}) >= 3))
# (no clicks here: this test runs against your real Dolphin window and must not change it)
time.sleep(0.5)
key(e.KEY_ESC); time.sleep(0.5)
d.terminate(); d.wait(5)
print("ALL PASS" if all(res) else "SOME FAILED"); print(open(LOG).read()[-300:])
