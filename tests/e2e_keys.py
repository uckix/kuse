"""Headless e2e: a virtual keyboard drives the daemon; we observe the real cursor via KWin.
Safe on a locked screen: only Super+Space, Shift+D (free move) and Esc are sent."""
import json, subprocess, sys, time
from evdev import UInput, ecodes as e

LOG = sys.argv[1]
# isolated test instance: own bus name/lock, listens only to the virtual test keyboard
TEST_ENV = "KUSE_BUS=org.kuse.Test KUSE_DEVICE=kuse-testkbd KUSE_HOTKEY=evdev:KEY_F24"
kb = UInput({e.EV_KEY: [e.KEY_F24, e.KEY_LEFTMETA, e.KEY_SPACE, e.KEY_A, e.KEY_D, e.KEY_LEFTSHIFT, e.KEY_ESC]}, name="kuse-testkbd")
time.sleep(0.5)

def key(code, v): kb.write(e.EV_KEY, code, v); kb.syn()
def cursor():
    out = subprocess.run([sys.executable, "-m", "kuse", "cursor"], capture_output=True, text=True).stdout
    return json.loads(out.replace("'", '"').replace("False", "false").replace("True", "true"))
def log(): return open(LOG).read()
def check(name, ok): print(("PASS " if ok else "FAIL ") + name); return ok

daemon = subprocess.Popen(["newgrp", "input"], stdin=subprocess.PIPE, text=True)
daemon.stdin.write(f"exec env {TEST_ENV} .venv/bin/python -u -m kuse run > {LOG} 2>&1\n"); daemon.stdin.close()
time.sleep(3)
res = [check("daemon sees testkbd", "keyboards: ['kuse-testkbd']" in log())]

start = cursor()
key(e.KEY_F24, 1); key(e.KEY_F24, 0)
time.sleep(2.5)
res.append(check("hotkey enters mode", "mode ON" in log()))

key(e.KEY_LEFTSHIFT, 1); key(e.KEY_D, 1); time.sleep(0.6); key(e.KEY_D, 0); key(e.KEY_LEFTSHIFT, 0)
time.sleep(0.3)
c1 = cursor()
res.append(check(f"Shift+D free-moves right ({start['cx']} -> {c1['cx']})", c1["cx"] - start["cx"] > 100 and abs(c1["cy"] - start["cy"]) <= 1))

key(e.KEY_ESC, 1); key(e.KEY_ESC, 0)
time.sleep(0.5)
res.append(check("Esc leaves mode + ungrabs", "mode OFF" in log()))

# re-enter with the hotkey, then leave with Super+Space (grabbed, so KWin never sees it)
key(e.KEY_F24, 1); key(e.KEY_F24, 0); time.sleep(2.5)
key(e.KEY_LEFTMETA, 1); key(e.KEY_SPACE, 1); key(e.KEY_SPACE, 0); key(e.KEY_LEFTMETA, 0); time.sleep(0.5)
res.append(check("Super+Space toggles off again", log().count("mode ON") == 2 and log().count("mode OFF") == 2))
daemon.terminate(); daemon.wait(5)
print("ALL PASS" if all(res) else "SOME FAILED"); print(log()[-600:])
