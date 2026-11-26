#!/usr/bin/env python3
"""Probe: which apps expose clickable elements via AT-SPI, and are coords usable on Wayland?"""
import gi
gi.require_version("Atspi", "2.0")
from gi.repository import Atspi

CLICK_ROLES = {
    Atspi.Role.PUSH_BUTTON, Atspi.Role.TOGGLE_BUTTON, Atspi.Role.CHECK_BOX,
    Atspi.Role.RADIO_BUTTON, Atspi.Role.LINK, Atspi.Role.MENU_ITEM,
    Atspi.Role.PAGE_TAB, Atspi.Role.LIST_ITEM, Atspi.Role.TREE_ITEM,
    Atspi.Role.TABLE_CELL, Atspi.Role.ENTRY, Atspi.Role.COMBO_BOX,
    Atspi.Role.TEXT, Atspi.Role.ICON, Atspi.Role.CHECK_MENU_ITEM,
    Atspi.Role.RADIO_MENU_ITEM, Atspi.Role.MENU, Atspi.Role.SLIDER,
}


def walk(node, depth=0, maxdepth=40, out=None, budget=[4000]):
    if out is None:
        out = []
    if budget[0] <= 0 or depth > maxdepth:
        return out
    budget[0] -= 1
    try:
        role = node.get_role()
        st = node.get_state_set()
        showing = st.contains(Atspi.StateType.SHOWING)
        if not showing and depth > 0:
            return out  # prune invisible subtrees (huge win for speed)
        if role in CLICK_ROLES:
            comp = node.get_component_iface()
            if comp:
                s = comp.get_extents(Atspi.CoordType.SCREEN)
                w = comp.get_extents(Atspi.CoordType.WINDOW)
                if s.width > 0 and s.height > 0:
                    out.append((node.get_role_name(), node.get_name() or "", (s.x, s.y, s.width, s.height), (w.x, w.y)))
        for i in range(node.get_child_count()):
            c = node.get_child_at_index(i)
            if c:
                walk(c, depth + 1, maxdepth, out, budget)
    except Exception:
        pass
    return out


def main():
    desk = Atspi.get_desktop(0)
    for i in range(desk.get_child_count()):
        app = desk.get_child_at_index(i)
        if not app:
            continue
        name = app.get_name()
        print(f"\n=== app: {name} (windows={app.get_child_count()})")
        for j in range(app.get_child_count()):
            win = app.get_child_at_index(j)
            if not win:
                continue
            st = win.get_state_set()
            active = st.contains(Atspi.StateType.ACTIVE)
            budget = [4000]
            els = walk(win, out=[], budget=budget)
            print(f"  window {win.get_name()!r} active={active} clickable={len(els)}")
            for role, nm, scr, wnd in els[:6]:
                print(f"     {role:14} {nm[:30]!r:34} screen={scr} win={wnd}")


if __name__ == "__main__":
    main()
