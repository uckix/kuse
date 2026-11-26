"""e2e: C opens a context menu -> menu mode (WASD = arrows), Esc closes the menu but stays in the mode.
usage: e2e_menu.py LOG [panel|dolphin]   (panel = right-click empty panel space; default)"""
import json, re, subprocess, sys, time, ast
from evdev import UInput, ecodes as e

LOG = sys.argv[1]
WHERE = sys.argv[2] if len(sys.argv) > 2 else "panel"
TEST_ENV = "KUSE_BUS=org.kuse.Test KUSE_DEVICE=kuse-testkbd KUSE_HOTKEY=evdev:KEY_F24 KUSE_DEBUG=1"
kb = UInput({e.EV_KEY: [e.KEY_F24, e.KEY_C, e.KEY_S, e.KEY_ESC, e.KEY_A]}, name="kuse-testkbd")
time.sleep(0.5)
def key(c): kb.write(e.EV_KEY, c, 1); kb.syn(); kb.write(e.EV_KEY, c, 0); kb.syn(); time.sleep(0.6)
def state(): return ast.literal_eval(subprocess.run([sys.executable, "-m", "kuse", "cursor"], capture_output=True, text=True).stdout.replace("false","False").replace("true","True"))
def check(n, ok): print(("PASS " if ok else "FAIL ") + n); return ok
def log(): return open(LOG).read()

sys.path.insert(0, "."); from kuse.pointer import Pointer
st = state()
P = Pointer(st["sx"], st["sy"], st["sw"], st["sh"])
if WHERE == "dolphin":
    m = subprocess.run(["busctl","--user","call","org.kde.KWin","/WindowsRunner","org.kde.krunner1","Match","s","dolphin"],capture_output=True,text=True).stdout
    found = re.search(r'"(0_\{[0-9a-f-]+\})"', m)
    if not found:
        print("SKIP: open a Dolphin window first"); sys.exit(0)
    subprocess.run(["busctl","--user","call","org.kde.KWin","/WindowsRunner","org.kde.krunner1","Run","ss",found.group(1),""],capture_output=True)
    time.sleep(1); st = state()
    P.move(st["x"] + st["w"] * 0.7, st["y"] + st["h"] * 0.8)  # empty view area
else:
    dock = max(st["docks"], key=lambda d: d["w"])  # the main panel
    P.move(dock["x"] + dock["w"] * 0.30, dock["y"] + dock["h"] / 2)  # empty taskbar space
time.sleep(0.3)

d = subprocess.Popen(["newgrp", "input"], stdin=subprocess.PIPE, text=True)
d.stdin.write(f"exec env {TEST_ENV} .venv/bin/python -u -m kuse run > {LOG} 2>&1\n"); d.stdin.close(); time.sleep(3)
res = []
key(e.KEY_F24); time.sleep(1)
key(e.KEY_C)  # right click -> context menu
res.append(check("right-click opened a popup", bool(state()["popups"])))
res.append(check("daemon switched to menu mode", "menu=True" in log()))
key(e.KEY_S)  # Down arrow inside the menu (highlight only)
key(e.KEY_ESC)  # closes the menu, must NOT leave the mode
time.sleep(0.5)
res.append(check("Esc closed the menu", not state()["popups"]))
res.append(check("still in kuse mode after closing the menu", "mode OFF" not in log()))
key(e.KEY_ESC)
res.append(check("second Esc leaves the mode", "mode OFF" in log()))
d.terminate(); d.wait(5)
print("ALL PASS" if all(res) else "SOME FAILED"); print(log()[-1800:])
