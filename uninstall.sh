#!/usr/bin/env bash
# Removes kuse from this user account. Your settings file (~/.config/kuse) is kept.
set -uo pipefail
systemctl --user disable --now kuse.service 2>/dev/null
rm -f "$HOME/.config/systemd/user/kuse.service" "$HOME/.local/bin/kuse" \
      "$HOME/.config/environment.d/90-kuse-accessibility.conf"
systemctl --user daemon-reload
echo "kuse removed. Your settings are still in ~/.config/kuse (delete it if you like)."
echo "Optional: leave the 'input' group with: sudo gpasswd -d $(id -un) input"
