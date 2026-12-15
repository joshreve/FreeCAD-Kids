"""The floor grid's layout: how big, how fine, which lines. GUI-free.

The grid lies on the floor (z = 0), centred on the origin. Its fine lines
follow the snap step, so a shape that snaps lands on a line; every 10 mm a
stronger line helps count. The X and Y axes are drawn on their own, in
FreeCAD's colours. The grid grows to cover whatever is built on it.

Drawn by freecad.kids.grid.
"""
import math

MIN_HALF = 100.0        # mm: a 200 x 200 mm plate at least, about a printer bed
MARGIN = 20.0           # mm of grid beyond the farthest shape
ROUND = 50.0            # the plate grows in 50 mm steps, not every frame
MAJOR = 10.0            # mm between strong lines
MAX_LINES = 250         # per direction, before fine lines are dropped


def half_size(boxes):
    """Half the side of the square plate covering every (xmin, ymin, xmax, ymax)."""
    reach = 0.0
    for box in boxes:
        reach = max(reach, *(abs(v) for v in box))
    return max(MIN_HALF, math.ceil((reach + MARGIN) / ROUND) * ROUND)


def spacing(snap, half):
    """(fine, strong) line spacing in mm. fine is None when there are no fine lines.

    Fine lines follow the snap step, but never closer than 1 mm and never so
    many that they turn into a grey wash.
    """
    fine = max(1.0, float(snap)) if snap and snap > 0 else 1.0
    strong = MAJOR if fine < MAJOR else fine * 5
    if fine == strong or (2 * half) / fine > MAX_LINES:
        return None, strong
    return fine, strong


def _ticks(half, step):
    n = int(math.floor(half / step + 1e-9))
    return [i * step for i in range(-n, n + 1)]


def lines(half, fine, strong):
    """Segments ((x0, y0), (x1, y1)) by kind: "fine", "strong", "x_axis", "y_axis"."""
    out = {"fine": [], "strong": [], "x_axis": [], "y_axis": []}
    strong_at = {round(t, 6) for t in _ticks(half, strong)}
    for kind, ticks in (("strong", _ticks(half, strong)),
                        ("fine", _ticks(half, fine) if fine else [])):
        for t in ticks:
            if abs(t) < 1e-9:
                continue                                    # the axes are drawn apart
            if kind == "fine" and round(t, 6) in strong_at:
                continue
            out[kind].append(((t, -half), (t, half)))       # parallel to y
            out[kind].append(((-half, t), (half, t)))       # parallel to x
    out["x_axis"].append(((-half, 0.0), (half, 0.0)))
    out["y_axis"].append(((0.0, -half), (0.0, half)))
    return out
