"""User settings from ~/.config/kuse/config.toml. Every key is optional."""
import os
import tomllib

PATH = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "kuse", "config.toml")

# config key -> (constant in main.py, type)
KEYS = {
    "hotkey": ("HOTKEY", str),
    "glide": ("ANIMATE", bool),
    "glide_min_ms": ("ANIM_MIN", lambda v: float(v) / 1000),
    "glide_max_ms": ("ANIM_MAX", lambda v: float(v) / 1000),
    "free_move_start_speed": ("FREE_MIN_SPEED", float),
    "free_move_top_speed": ("FREE_MAX_SPEED", float),
    "free_move_accel_seconds": ("FREE_ACCEL_TIME", float),
    "nudge_px": ("STEP", float),
}

TEMPLATE = """# kuse settings - remove the leading '#' to change a value, then run: kuse restart

# Key combination that turns kuse on/off (any KDE shortcut, e.g. "Meta+Space", "Meta+Alt+K").
# You can also change it later in System Settings > Shortcuts > "kuse: toggle smart pointer".
#hotkey = "Meta+Space"

# Smooth glide when the pointer jumps to a target.
#glide = true
#glide_min_ms = 90      # short jumps
#glide_max_ms = 220     # long jumps

# Shift + W/A/S/D free movement (pixels per second).
#free_move_start_speed = 150
#free_move_top_speed = 1800
#free_move_accel_seconds = 0.8

# How far W/A/S/D nudges the pointer when there is nothing clickable in that direction.
#nudge_px = 60
"""


def load():
    """Return {CONSTANT_NAME: value} for every valid key in the config file."""
    try:
        with open(PATH, "rb") as f:
            raw = tomllib.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, tomllib.TOMLDecodeError) as err:
        print(f"kuse: ignoring {PATH}: {err}")
        return {}
    out = {}
    for key, value in raw.items():
        if key not in KEYS:
            print(f"kuse: unknown setting '{key}' in {PATH}")
            continue
        const, conv = KEYS[key]
        try:
            out[const] = conv(value)
        except (TypeError, ValueError):
            print(f"kuse: bad value for '{key}' in {PATH}")
    return out


def write_template():
    if os.path.exists(PATH):
        return False
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH, "w") as f:
        f.write(TEMPLATE)
    return True
