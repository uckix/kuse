<p align="center">
  <img src="docs/banner.svg" alt="kuse — your keyboard is the mouse" width="100%">
</p>

<p align="center">
  <img alt="KDE Plasma 6" src="https://img.shields.io/badge/KDE%20Plasma-6-1d99f3?logo=kde&logoColor=white">
  <img alt="Wayland" src="https://img.shields.io/badge/Wayland-ready-3daee9">
  <img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-27ae60">
  <img alt="Version" src="https://img.shields.io/badge/version-1.0.0-9b59b6">
</p>

**kuse** lets you point and click with your keyboard instead of a touchpad or mouse.

Press **Super + Space**, then tap **W A S D**: the pointer jumps straight to the next
button, link, tab or file in that direction. Press **Space** to click. There's no aiming,
no dragging your finger across the touchpad, and no pressing Tab twenty times to reach
the thing you want.

<p align="center">
  <img src="docs/demo.svg" alt="The pointer hops between folders, the title-bar buttons and the panel as W A S D are pressed" width="90%">
</p>

---

## Why kuse?

- **Touchpads are tiring.** Small, precise movements all day strain your hand.
  kuse takes you to the exact spot with one key.
- **The Tab key is slow.** Reaching a button with Tab can take a dozen presses and you
  can't always see where you are. kuse goes in the direction you choose, in one press.
- **kuse knows what's clickable.** It isn't a slow "arrow keys move the mouse" tool.
  It sees the buttons, links, tabs, files and menus on your screen and jumps only to
  those. You still get a normal mouse pointer, and it glides there smoothly so you can
  always see where it went.

## How it works, in plain words

1. You press **Super + Space**. A small "kuse ON" message appears.
2. kuse asks the window in front of you what can be clicked. Apps already publish this
   for screen readers.
3. **W A S D** move the pointer to the nearest clickable thing above, left, below or
   right of it.
4. **Space** clicks. When you click into a text box, kuse switches off by itself so
   you can type.
5. **Esc** or **Super + Space** turns kuse off. Your keyboard is back to normal.

Everything happens on your computer. kuse has no internet features at all.

## Keys

<p align="center">
  <img src="docs/keys.svg" alt="Keyboard map: W A S D move, Space click, C right click, X double click, V drag, Q middle click, R and F scroll, Shift glide, Esc stop" width="85%">
</p>

| Key | What it does |
|---|---|
| **Super + Space** | Turn kuse on or off |
| **W A S D** | Jump to the next clickable thing up, left, down or right |
| **Shift + W A S D** | Glide the pointer freely. It speeds up the longer you hold it. Use it for pictures, videos, maps or anything kuse can't see |
| **Space** | Click |
| **Enter** | Click and turn kuse off |
| **C** | Right-click |
| **X** | Double-click |
| **Q** | Middle-click (opens a link in a new tab) |
| **V** | Start dragging. Move, then press **V** or **Space** to drop |
| **R / F** | Scroll up / down |
| **Esc** | Close an open menu. If no menu is open, turn kuse off |

**Menus.** When a right-click menu or a drop-down list is open, **W/S** move up and down
inside it, **A/D** go into and out of sub-menus, and **Space** picks the item.

**Places kuse can reach.**
- Everything in the window you're using.
- The minimize, maximize and close buttons at the top of the window.
- The panel at the bottom of the screen: app launcher, taskbar, tray and clock.
- Panel menus and pop-ups, like the clock's calendar or the tray.

## Install

You need **KDE Plasma 6** running in a **Wayland** session. That's the default on most
current KDE systems.

```bash
git clone https://github.com/uckix/kuse.git
cd kuse
./install.sh
```

The installer explains each step and asks for your password only when it has to:

- It lets kuse read your keyboard and move the pointer. It does this by adding you to
  the system's `input` group.
- It asks your apps to share what's clickable on screen.
- It installs the `kuse` command.
- It starts kuse now and every time you log in.

**Log out and back in once** after installing. Apps that are already open only start
sharing their buttons after a fresh login.

If the installer says something is missing, it prints the exact command for your system:

| System | Command |
|---|---|
| Arch, CachyOS, Manjaro | `sudo pacman -S python-gobject at-spi2-core` |
| Fedora | `sudo dnf install python3-gobject at-spi2-core` |
| Debian, Ubuntu, KDE neon | `sudo apt install python3-gi gir1.2-atspi-2.0` |

## Everyday use

```bash
kuse status     # is it running?
kuse restart    # after changing settings
kuse stop       # pause it until next login
kuse start      # run it again (and on every login)
kuse logs       # what has kuse been doing?
kuse config     # open the settings file
kuse help       # all commands and keys
```

## Settings

Run `kuse config` to open the settings file. Remove the `#` in front of a line to change
it, save, then run `kuse restart`.

```toml
hotkey = "Meta+Space"        # the on/off key ("Meta" is the Super/Windows key)
glide = true                 # smooth movement when jumping
glide_max_ms = 220           # how long a long jump takes
free_move_top_speed = 1800   # Shift + W A S D top speed
nudge_px = 60                # how far W A S D move when nothing is in that direction
```

You can also change the on/off key in **System Settings → Keyboard → Shortcuts**, where it
appears as **"kuse: toggle smart pointer"**.

## Troubleshooting

<details>
<summary><b>Nothing happens when I press Super + Space</b></summary>

Run `kuse status`. If it isn't running, run `kuse start`, then `kuse logs` to see why.
If you've just installed kuse, log out and back in once.
</details>

<details>
<summary><b>kuse only finds a few things in one app</b></summary>

That app isn't sharing its buttons yet. Close it and open it again, or log out and in
once after installing. A few apps share very little, for example some games and custom
chat apps. In those, **W A S D** nudge the pointer in small steps and **Shift + W A S D**
glide it anywhere.
</details>

<details>
<summary><b>The pointer went somewhere unexpected</b></summary>

kuse picks the nearest clickable thing in the direction you pressed. Press the opposite
key to go back. If an app keeps confusing kuse, run `kuse scan` while that app is in
front and include the output in a bug report.
</details>

<details>
<summary><b>Is kuse a keylogger?</b></summary>

No. kuse has to see key presses to react to W A S D, but it never saves them, never
writes them to its log and never sends anything anywhere. It has no network code at all.
The whole program is a few small, readable Python files in the [`kuse/`](kuse) folder.
</details>

<details>
<summary><b>My keyboard stopped working while kuse was on</b></summary>

That shouldn't happen. If an app freezes, kuse gives the keyboard back within
3 seconds. If it ever does happen, run `kuse logs` and please open an issue with the
output.
</details>

## Uninstall

```bash
./uninstall.sh
```

Your settings file stays in `~/.config/kuse` in case you come back.

---

## For developers

kuse is about 1,400 lines of Python:

| File | Job |
|---|---|
| `kuse/main.py` | Keyboard handling, the on/off mode, clicks, glide animation |
| `kuse/a11y.py` | Asks apps (over AT-SPI) what's clickable, fast, in one batch |
| `kuse/kwin.py` | Asks KWin where windows, menus and panels are; registers the shortcut |
| `kuse/nav.py` | Picks the best target in a direction |
| `kuse/decor.py` | Title-bar buttons, which KWin draws itself |
| `kuse/pointer.py` | The virtual pointer (uinput) |
| `kuse/config.py` | The settings file |

```bash
python3 tests/test_nav.py                 # quick checks, no desktop needed
.venv/bin/python tests/test_smoke.py      # turns a test copy of kuse on; never moves the pointer
.venv/bin/python tests/e2e_keys.py LOG    # drives a test copy of kuse with a virtual keyboard
.venv/bin/python tests/e2e_menu.py LOG    # right-click menu handling (uses your panel)
.venv/bin/python tests/e2e_glide.py LOG   # checks the glide animation
python3 tools/make_art.py                 # regenerates the pictures in docs/
```

The desktop tests run a separate test copy of kuse that only listens to its own virtual
keyboard. They move your real pointer for a few seconds, so don't touch the mouse while
they run.

## License

[MIT](LICENSE). Use it, change it, share it.
