"""Bends a trim along its stroke, as CrowDraw does with `bendsAlongStroke` (StrokeBend.swift and Bend.metal in the app).

Every dab is cut across into slices. Each slice lies where the path is at that point, between two cuts it shares with its neighbours.
"""

import math

import numpy as np


STATIONS = 12  # to a brush width
WINDOW, FADE, FOLD = 1.7, 0.65, math.radians(155)
SLICE = math.pi / 6


def bends(brush):
    """Whether the brush's repeats bend: its picture has to point along the stroke and nothing else may turn it."""
    dynamics = brush.get("importedDynamics") or {}
    return bool(brush.get("bendsAlongStroke") and brush.get("shapeTexture") and brush.get("rotationMode") == "followStroke"
                and not any(brush.get(key) for key in ("rotationJitter", "tiltFlatten", "wetMix", "pixelSnap"))
                and dynamics.get("followStroke", 1) == 1 and not dynamics.get("strokeRotationJitter"))


def _ease(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def _direction(angle):
    return np.array([math.cos(angle), math.sin(angle)])


def _slopes(chord, a, b):
    """Slopes of the path against its chord where a slice begins and ends."""
    out = []
    for angle in (a, b):
        d = _direction(angle)
        out.append(min(2.5, max(-2.5, (chord[0]*d[1] - chord[1]*d[0]) / max(chord @ d, 0.05))))
    return out


class Bend:
    """The stroke's path as a trim of the given diameter follows it."""

    def __init__(self, points, arc, diameter, largest, reach):
        """`reach`: how far a dab of diameter 2 goes along and across the stroke."""
        keep = np.r_[True, np.diff(arc) > 1e-9]
        self.points, self.arc = np.asarray(points, dtype=float)[keep], np.asarray(arc, dtype=float)[keep]
        self.step = max(1.5, diameter / STATIONS)
        self.along, self.across = (largest / 2 * r for r in reach)
        smoothing, total = 2 * self.step, self.arc[-1]
        ends = [self._raw(np.array(pair)) for pair in ((0, min(total, smoothing)), (max(0, total - smoothing), total))]
        self.ends = [(b - a) / length if (length := math.hypot(*(b - a))) > 1e-4 else np.array([1., 0.]) for a, b in ends]
        window = math.ceil(WINDOW * 2 * self.across / self.step)
        self.first = -math.ceil(self.along / self.step) - 2
        numbers = np.arange(self.first, math.ceil((total + self.along) / self.step) + window + 3)
        k = np.arange(-4, 5)
        weights = (5 - np.abs(k)) / 25
        spread = self._point((numbers[:, None] * self.step + k * smoothing / 4).ravel()).reshape(len(numbers), 9, 2)
        self.stations = (spread * weights[None, :, None]).sum(axis=1)
        d = np.empty_like(self.stations)
        d[1:-1], d[0], d[-1] = self.stations[2:] - self.stations[:-2], self.stations[1] - self.stations[0], self.stations[-1] - self.stations[-2]
        self.angles = np.unwrap(np.arctan2(d[:, 1], d[:, 0]))
        self.reaches = self._reach(window)

    def _raw(self, s):
        return np.column_stack([np.interp(s, self.arc, self.points[:, axis]) for axis in (0, 1)])

    def _point(self, s):
        """The path runs on straight past both ends."""
        return self._raw(s) + np.minimum(s, 0)[:, None] * self.ends[0] + np.maximum(s - self.arc[-1], 0)[:, None] * self.ends[1]

    def _reach(self, window):
        """How far the trim may go to either side before another part of the bend is nearer."""
        n = len(self.stations)
        out = np.full((n, 2), self.across * 1.45)
        normals = np.column_stack((-np.sin(self.angles), np.cos(self.angles)))
        for offset in range(2, window + 1):  # next-door stations only see the spike in the middle of a corner
            fade = max(1 - _ease((offset / window - FADE) / (1 - FADE)), 1e-3)
            for i, k in ((np.arange(n - offset), np.arange(offset, n)), (np.arange(offset, n), np.arange(n - offset))):
                d = self.stations[k] - self.stations[i]
                side = (normals[i] * d).sum(axis=1)
                near = (np.abs(side) > 1e-4) & (np.abs(self.angles[k] - self.angles[i]) <= FOLD)
                radius = np.where(near, (d * d).sum(axis=1) / (2 * np.maximum(np.abs(side), 1e-4)) / fade, np.inf)
                column = (side > 0).astype(int)
                out[i, column] = np.minimum(out[i, column], radius)
        return out + self.across * 0.02

    def _cut(self, j, f):
        p, angles, reaches = self.stations[j:j+2], self.angles[j:j+2], self.reaches[j:j+2]
        if f in (0, 1):
            return p[f], angles[f], reaches[f]
        chord = p[1] - p[0]
        length = math.hypot(*chord)
        at = p[0] + chord * f
        if length > 1e-4:
            a, b = _slopes(chord / length, *angles)
            at = at + np.array([-chord[1], chord[0]]) * ((f - 2*f*f + f**3) * a + (f**3 - f*f) * b)
        return at, angles[0] + (angles[1] - angles[0]) * f, reaches[0] + (reaches[1] - reaches[0]) * f

    def slices(self, dabs, unit):
        """`dabs`: (distance along the stroke, diameter) in order. Yields the dab's index, two cuts, where they are along the dab in its radii,
        and the diameters there, in the order the app paints them. `unit`: how far a dab of diameter 2 goes along the stroke."""
        at, sizes = np.array([d[0] for d in dabs]), np.array([d[1] for d in dabs])
        least = 0.1 / self.step
        low, high = at - sizes / 2 * unit, at + sizes / 2 * unit
        for j in range(len(self.stations) - 1):
            start = (self.first + j) * self.step
            here = np.flatnonzero((low < start + self.step) & (high > start))
            if not here.size:
                continue
            parts = max(1, min(12, math.ceil(abs(self.angles[j+1] - self.angles[j]) / SLICE)))
            for k in here:
                a, b = max(0, (low[k] - start) / self.step), min(1, (high[k] - start) / self.step)
                a, b = 0 if a < least else a, 1 if b > 1 - least else b
                if b - a <= least:
                    continue
                marks = [a, *(p / parts for p in range(1, parts) if a + least < p / parts < b - least), b]
                for f, g in zip(marks, marks[1:]):
                    s = np.array([start + f * self.step, start + g * self.step])
                    radius = max(sizes[k] / 2, 0.25)
                    yield k, self._cut(j, f), self._cut(j, g), (s - at[k]) / radius, np.interp(s, at, sizes)


def pixels(first, second, sizes, width, height):
    """The pixels of a slice: their box, which of them it owns, how far each is from the first cut to the second (0 to 1) and how far to the
    side of the path (px)."""
    (pa, ta, ra), (pb, tb, rb) = first, second
    da, db = _direction(ta), _direction(tb)
    na, nb = np.array([-da[1], da[0]]), np.array([-db[1], db[0]])
    chord = pb - pa
    length = math.hypot(*chord)
    a, b = _slopes(chord / length, ta, tb) if length > 1e-4 else (0, 0)
    widest = max(sizes) * 0.75
    grow = 1 / math.sqrt(max(0.25, (1 + da @ db) / 2))
    corners = np.array([p + n * side * ((min(r[int(side > 0)], widest) + 1) * grow + length * (abs(a) + abs(b)) * 0.15 + 1)
                        for p, n, r in ((pa, na, ra), (pb, nb, rb)) for side in (-1, 1)])
    x0, y0 = np.maximum(0, np.floor(corners.min(axis=0) - 1)).astype(int)
    x1, y1 = np.minimum((width, height), np.ceil(corners.max(axis=0) + 1)).astype(int)
    if x0 >= x1 or y0 >= y1:
        return None
    yy, xx = np.mgrid[y0:y1, x0:x1] + 0.5
    past_a = (xx - pa[0]) * da[0] + (yy - pa[1]) * da[1]
    past_b = (xx - pb[0]) * db[0] + (yy - pb[1]) * db[1]
    t = past_a / np.maximum(past_a - past_b, 1e-3)
    owned = (past_a >= 0) & (past_b < 0)
    t = np.clip(t, 0, 1)
    bow = (t - 2*t*t + t**3) * a + (t**3 - t*t) * b
    cx, cy = pa[0] + chord[0]*t - chord[1]*bow, pa[1] + chord[1]*t + chord[0]*bow
    nx, ny = na[0] + (nb[0] - na[0])*t, na[1] + (nb[1] - na[1])*t
    size = np.maximum(np.hypot(nx, ny), 1e-6)
    across = ((xx - cx)*nx + (yy - cy)*ny) / size
    owned = owned & (across >= -(ra[0] + (rb[0] - ra[0])*t + 1)) & (across <= ra[1] + (rb[1] - ra[1])*t + 1)
    return (slice(y0, y1), slice(x0, x1)), owned, t, across
