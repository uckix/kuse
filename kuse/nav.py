"""Spatial navigation: pick the best clickable element in a direction."""

DIRS = {"w": (0, -1), "s": (0, 1), "a": (-1, 0), "d": (1, 0)}


def pick(elements, cx, cy, key, current=None):
    """Nearest element whose centre lies beyond the current element's edge in direction `key`.

    Score = distance along the axis + 3 x sideways offset (0 when the element overlaps the
    cursor's row/column), so aligned targets win over diagonal ones.
    """
    dx, dy = DIRS[key]
    if current is not None:
        left, top, right, bottom = current.x, current.y, current.x + current.w, current.y + current.h
    else:
        left = right = cx
        top = bottom = cy
    best, best_score = None, None
    for e in elements:
        if e is current:
            continue
        if dx:
            a = (e.cx - cx) * dx
            beyond = (e.cx - (right if dx > 0 else left)) * dx
            lat = max(e.y - cy, cy - (e.y + e.h), 0)
        else:
            a = (e.cy - cy) * dy
            beyond = (e.cy - (bottom if dy > 0 else top)) * dy
            lat = max(e.x - cx, cx - (e.x + e.w), 0)
        if a < 3 or beyond <= 0:
            continue
        score = a + 3.0 * lat
        if lat > 2.5 * a + 40:  # too far off-axis to count as "that direction"
            score += 10000
        if best_score is None or score < best_score:
            best, best_score = e, score
    return best


def under(elements, x, y):
    """Smallest element containing (x, y), if any."""
    hits = [e for e in elements if e.contains(x, y)]
    return min(hits, key=lambda e: e.w * e.h) if hits else None
