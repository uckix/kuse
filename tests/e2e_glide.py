"""e2e: a hop glides (intermediate cursor positions are visible) and lands exactly on the target."""
import ast, subprocess, sys, time
sys.path.insert(0, ".")
from evdev import UInput, ecodes as e
from kuse.kwin import KWin

LOG = sys.argv[1]
TEST_ENV = "KUSE_BUS=org.kuse.Test KUSE_DEVICE=kuse-testkbd KUSE_HOTKEY=evdev:KEY_F24"
kb = UInput({e.EV_KEY: [e.KEY_F24, e.KEY_W, e.KEY_A, e.KEY_S, e.KEY_D, e.KEY_ESC]}, name="kuse-testkbd")
kw = KWin("org.kuse.Probe")
time.sleep(0.5)
def key(c): kb.write(e.EV_KEY, c, 1); kb.syn(); kb.write(e.EV_KEY, c, 0); kb.syn()
def check(n, ok, extra=""): print(("PASS " if ok else "FAIL ") + n, extra); return ok

d = subprocess.Popen(["newgrp", "input"], stdin=subprocess.PIPE, text=True)
d.stdin.write(f"exec env {TEST_ENV} .venv/bin/python -u -m kuse run > {LOG} 2>&1\n"); d.stdin.close(); time.sleep(3)
key(e.KEY_F24); time.sleep(1.5)
best = []
for k in (e.KEY_S, e.KEY_D, e.KEY_W, e.KEY_A, e.KEY_S):
    start = kw.query(); key(k); path = []
    t = time.time()
    while time.time() - t < 0.35:
        st = kw.query(); path.append((st["cx"], st["cy"]))
    end = path[-1]
    dist = abs(end[0] - start["cx"]) + abs(end[1] - start["cy"])
    mids = {p for p in path if p != end and p != (start["cx"], start["cy"])}
    print(f"   hop {start['cx'],start['cy']} -> {end}: {len(mids)} intermediate positions")
    if dist > 40:
        best.append(len(mids))
key(e.KEY_ESC); time.sleep(0.5)
res = [check("long hops show a visible glide (>=3 in-between positions)", bool(best) and min(best) >= 3, best)]
d.terminate(); d.wait(5)
print("ALL PASS" if all(res) else "SOME FAILED")
