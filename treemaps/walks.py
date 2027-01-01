"""One-kilometre walk sections and nearby recording cells."""

import math
from collections import defaultdict
from itertools import pairwise

from .store import distance_km, marks


def sections(points):
    if not 2 <= len(points) <= 20000 or any(
        not (-180 <= x <= 180 and -85 <= y <= 85) for x, y in points
    ):
        raise ValueError("Expected 2–20000 points within the map.")
    start = total = 0
    line = [points[0]]
    for (x, y), (u, v) in pairwise(points):
        if abs(x - u) > 180:
            raise ValueError("Split the walk at the date line.")
        length = distance_km(y, x, v, u)
        if total + length > 100:
            raise ValueError("Choose a walk of at most 100 km.")
        if not length:
            continue
        while total + length >= start + 1:
            t = (start + 1 - total) / length
            end = (x + (u - x) * t, y + (v - y) * t)
            yield start, start + 1, line + [end]
            line = [end]
            start += 1
        total += length
        if line[-1] != (u, v):
            line.append((u, v))
    if not total:
        raise ValueError("Choose two distinct points.")
    if total > start:
        yield start, total, line


def close_to(line, lon, lat):
    # Project onto each segment in a local tangent plane (kilometres).
    scale = 111.195 * math.cos(math.radians(lat))
    for (x, y), (u, v) in pairwise(line):
        a, b = (lon - x) * scale, (lat - y) * 111.195
        dx, dy = (u - x) * scale, (v - y) * 111.195
        t = min(1, max(0, (a * dx + b * dy) / (dx * dx + dy * dy or 1)))
        if math.hypot(a - t * dx, b - t * dy) <= 1:
            return True
    return False


def walk(store, points):
    parts = list(sections(points))
    for start, end, line in parts:
        x, y = zip(*line)
        pad = .01 / math.cos(math.radians(max(map(abs, y))))
        latitudes = [i / 100 for i in range(math.floor(min(y) * 100) - 1, math.ceil(max(y) * 100) + 2)]
        rows = store.rows(
            f"""SELECT lon, lat, species FROM own.squares WHERE lat IN ({marks(len(latitudes))})
                AND lon BETWEEN ? AND ? AND accuracy <= 1000 AND species != ''""",
            (*latitudes, min(x) - pad, max(x) + pad))
        cells = defaultdict(set)
        near = {}
        for lon, lat, name in rows:
            if (lon, lat) not in near:
                near[lon, lat] = close_to(line, lon, lat)
            if near[lon, lat] and store.is_tree(name):
                accepted = store.resolve(name)
                cells[lon, lat].add(accepted[1] if accepted else name)
        yield dict(start=start, end=end, line=line,
                   cells=[[lon, lat, sorted(names)] for (lon, lat), names in sorted(cells.items())])
