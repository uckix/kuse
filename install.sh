#!/usr/bin/env bash
# kuse installer - safe to run again (it updates an existing install).
set -euo pipefail
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
USER_NAME="$(id -un)"
say()  { printf '\033[1;36m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m  !\033[0m %s\n' "$*"; }
die()  { printf '\033[1;31m  x\033[0m %s\n' "$*" >&2; exit 1; }
RELOGIN=0

say "Checking your system"
[ "${XDG_SESSION_TYPE:-}" = "wayland" ] || warn "kuse is made for a Wayland session (you are on '${XDG_SESSION_TYPE:-unknown}')."
[[ "${XDG_CURRENT_DESKTOP:-}" == *KDE* ]] || warn "kuse is made for KDE Plasma 6 (you are on '${XDG_CURRENT_DESKTOP:-unknown}')."
command -v python3 >/dev/null || die "python3 is missing."
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' || die "Python 3.11 or newer is needed."
if ! python3 -c 'import gi; gi.require_version("Atspi", "2.0"); from gi.repository import Atspi' 2>/dev/null; then
    die "Missing system packages. Install them, then run this again:
      Arch/CachyOS:  sudo pacman -S python-gobject at-spi2-core
      Fedora:        sudo dnf install python3-gobject at-spi2-core
      Debian/Ubuntu: sudo apt install python3-gi gir1.2-atspi-2.0"
fi

say "Creating kuse's private Python environment"
python3 -m venv --system-site-packages "$HERE/.venv"
"$HERE/.venv/bin/pip" install --quiet --disable-pip-version-check evdev

say "Keyboard and pointer access"
if ! id -nG "$USER_NAME" | tr ' ' '\n' | grep -qx input \
        && ! getent group input | cut -d: -f4 | tr ',' '\n' | grep -qx "$USER_NAME"; then
    echo "    kuse reads your keyboard (only to react to its own keys) and needs the 'input' group."
    sudo usermod -aG input "$USER_NAME"
    RELOGIN=1
fi
if [ ! -w /dev/uinput ]; then
    echo "    kuse needs permission to create a virtual pointer (/dev/uinput)."
    sudo install -m 644 "$HERE/packaging/60-kuse-uinput.rules" /etc/udev/rules.d/60-kuse-uinput.rules
    echo uinput | sudo tee /etc/modules-load.d/kuse-uinput.conf >/dev/null
    sudo modprobe uinput || true
    sudo udevadm control --reload-rules && sudo udevadm trigger --name-match=uinput || true
    RELOGIN=1
fi

say "Asking apps to share what is clickable"
mkdir -p "$HOME/.config/environment.d"
if ! cmp -s "$HERE/packaging/90-kuse-accessibility.conf" "$HOME/.config/environment.d/90-kuse-accessibility.conf"; then
    install -m 644 "$HERE/packaging/90-kuse-accessibility.conf" "$HOME/.config/environment.d/90-kuse-accessibility.conf"
    RELOGIN=1
fi

say "Installing the 'kuse' command"
mkdir -p "$HOME/.local/bin"
ln -sf "$HERE/bin/kuse" "$HOME/.local/bin/kuse"
case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) warn "Add ~/.local/bin to your PATH to use the 'kuse' command." ;; esac
"$HERE/bin/kuse" config >/dev/null 2>&1 || true   # writes a commented settings file if none exists

say "Starting kuse automatically when you log in"
mkdir -p "$HOME/.config/systemd/user"
sed "s|@HERE@|$HERE|g" "$HERE/packaging/kuse.service" > "$HOME/.config/systemd/user/kuse.service"
systemctl --user daemon-reload
systemctl --user enable kuse.service >/dev/null 2>&1
systemctl --user restart kuse.service

echo
say "Done. Press Super+Space anywhere to start."
[ "$RELOGIN" = 1 ] && warn "Log out and back in once so every app shares its buttons with kuse."
echo "    Keys: W A S D jump · Space click · C right-click · Esc stop · 'kuse help' for everything"
