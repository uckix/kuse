"""Smoke tests that never move the pointer or press keys (safe to run any time):
  1. static: every self.method() called in a class exists in that class
  2. runtime: build a test copy of kuse and run the 'turn on' path (scan, menu tracking, rescans)
Run: .venv/bin/python tests/test_smoke.py
"""
import ast
import os
import sys

sys.path.insert(0, ".")
os.environ.update(KUSE_BUS="org.kuse.Smoke", KUSE_DEVICE="kuse-no-such-device", KUSE_HOTKEY="evdev:KEY_F24")


def test_methods_exist():
    for path in ("kuse/main.py", "kuse/a11y.py", "kuse/kwin.py", "kuse/pointer.py"):
        tree = ast.parse(open(path).read())
        for cls in (n for n in tree.body if isinstance(n, ast.ClassDef)):
            known = {f.name for f in cls.body if isinstance(f, ast.FunctionDef)}
            for n in ast.walk(cls):
                if isinstance(n, ast.Assign):
                    for t in n.targets:
                        for x in ast.walk(t):
                            if isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name) and x.value.id == "self":
                                known.add(x.attr)
            missing = {n.func.attr for n in ast.walk(cls) if isinstance(n, ast.Call)
                       and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name)
                       and n.func.value.id == "self" and n.func.attr not in known}
            assert not missing, f"{path}:{cls.name} calls missing methods {missing}"


def test_turn_on_path():
    from kuse.main import Kuse
    k = Kuse()
    try:
        k.refresh(first=True)                     # what Super+Space does after grabbing the keyboard
        assert k.st and "sw" in k.st
        k.schedule(0.35, 1.3)
        k.schedule(0.25, replace=True)
        assert len(k.rescans) == 1
        popup = {"pid": 1, "x": 10, "y": 10, "w": 200, "h": 120}
        k.menu = False
        k._menu_update(dict(k.st, popups=[popup]), before=[])
        assert k.menu, "new popup after a click -> menu mode"
        k._menu_update(dict(k.st, popups=[]))     # one empty report (Plasma taking focus) keeps it
        assert k.menu
        k.menu_closing = True
        k._menu_update(dict(k.st, popups=[]))     # we closed it -> off
        assert not k.menu
        k.last_move = 0
        k.sync()                                  # read real cursor/window, no movement
    finally:
        k.ptr.close()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("PASS", name)
