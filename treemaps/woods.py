"""Read-only queries on data/woods.sqlite (from import_woods): outlines of woods and their main trees."""

import sqlite3
import threading
from array import array
from functools import lru_cache

from . import mvt
from .build_data import mercator

EXTENT = 4096
MARGIN = 64  # around a tile, in its own units, so that outlines are not drawn along tile edges
LEVELS = range(7, 14)  # zooms with an outline of their own; maps enlarge the last one
WORLD = 1 << 26  # coordinates are whole numbers of 1/WORLD of the world's width, about 0.4 m in Friuli
FORMAT = 1  # raise when the content of the tiles changes


def pack(shape):
    """[[outer, hole, ...], ...] as bytes: number of polygons, then of rings in each, then of points in each, then the points."""
    rings = [r for polygon in shape for r in polygon]
    return array("i", [len(shape), *map(len, shape), *map(len, rings), *(v for r in rings for p in r for v in p)]).tobytes()


def unpack(blob):
    a = array("i", blob)
    n = a[0]
    counts, q = a[1:n + 1], n + 1
    sizes, q = a[q:q + sum(counts)], q + sum(counts)
    rings = []
    for size in sizes:
        rings.append(list(zip(a[q:q + 2 * size:2], a[q + 1:q + 2 * size:2])))
        q += 2 * size
    left = iter(rings)
    return [[next(left) for _ in range(k)] for k in counts]


def clip(ring, low, high):
    """The part of a ring inside a square (Sutherland-Hodgman)."""
    for axis, limit, sign in ((0, low, 1), (0, high, -1), (1, low, 1), (1, high, -1)):
        out = []
        for a, b in zip(ring[-1:] + ring[:-1], ring):
            inside_a, inside_b = (a[axis] - limit) * sign >= 0, (b[axis] - limit) * sign >= 0
            if inside_a != inside_b:
                f = (limit - a[axis]) / (b[axis] - a[axis])
                cut = a[1 - axis] + f * (b[1 - axis] - a[1 - axis])
                out.append((limit, cut) if axis == 0 else (cut, limit))
            if inside_b:
                out.append(b)
        ring = out
        if not ring:
            break
    return ring


class Woods:
    """Answers "no woods" to everything when the file is missing: this data is optional."""

    def __init__(self, path):
        self.uri = f"file:{path}?mode=ro" if path.exists() else None
        self.version = f"{FORMAT}-{int(path.stat().st_mtime)}" if self.uri else None
        self.local = threading.local()
        self.tile = lru_cache(maxsize=2000)(self._tile)
        self.hectares = lru_cache(maxsize=1)(self._hectares)

    def rows(self, sql, args=()):
        if not self.uri:
            return []
        if not hasattr(self.local, "db"):
            self.local.db = sqlite3.connect(self.uri, uri=True, check_same_thread=False)
        return self.local.db.execute(sql, args).fetchall()

    def _hectares(self):
        """{species: (hectares of woods that name it, country, credit, url)}"""
        return {r[0]: r[1:] for r in self.rows(
            """SELECT t.species, sum(w.hectares), s.area, s.credit, s.url FROM trees t JOIN woods w ON w.id = t.wood
               JOIN sources s ON s.id = w.source GROUP BY t.species""")}

    def of(self, species, area):
        """(hectares, credit, url) of the woods in the area that name the species, or None."""
        found = self.hectares().get(species)
        return (round(found[0]), *found[2:]) if found and area in ("EUROPE", found[1]) else None

    def at(self, lat, lon):
        """The wood a point is in, or None."""
        x, y = (round(v * WORLD) for v in mercator(lon, max(-85, min(85, lat))))
        for wood, kind, category, credit, url, blob in self.rows(
                """SELECT w.id, w.type, w.category, s.credit, s.url, g.rings FROM boxes b JOIN woods w ON w.id = b.wood
                   JOIN sources s ON s.id = w.source JOIN shapes g ON g.wood = w.id AND g.level = ?
                   WHERE b.x0 <= ? AND b.x1 >= ? AND b.y0 <= ? AND b.y1 >= ?""", (LEVELS[-1], x, x, y, y)):
            inside = False
            for ring in (r for polygon in unpack(blob) for r in polygon):   # a hole turns it back to outside
                for (x1, y1), (x2, y2) in zip(ring[-1:] + ring[:-1], ring):
                    if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                        inside = not inside
            if inside:
                species = [s for (s,) in self.rows("SELECT species FROM trees WHERE wood = ? ORDER BY 1", (wood,))]
                return dict(type=kind, category=category, species=species, credit=credit, url=url)
        return None

    def _tile(self, species, z, x, y):
        """Vector tile, layer `woods`: the woods that name the species, one feature per forest `type`."""
        if not LEVELS[0] <= z <= LEVELS[-1]:
            return b""
        size = WORLD >> z
        left, top, scale, pad = x * size, y * size, EXTENT / size, size * MARGIN // EXTENT
        rows = self.rows(
            """SELECT w.type, g.rings, b.x0 >= ?1 AND b.x1 <= ?2 AND b.y0 >= ?3 AND b.y1 <= ?4
               FROM trees t JOIN boxes b ON b.wood = t.wood JOIN shapes g ON g.wood = t.wood AND g.level = ?5 JOIN woods w ON w.id = t.wood
               WHERE t.species = ?6 AND b.x1 >= ?1 AND b.x0 <= ?2 AND b.y1 >= ?3 AND b.y0 <= ?4 ORDER BY w.type, w.id""",
            (left - pad, left + size + pad, top - pad, top + size + pad, z, species))
        features = {}
        for kind, blob, whole in rows:
            for polygon in unpack(blob):
                for i, ring in enumerate(polygon):
                    ring = [((px - left) * scale, (py - top) * scale) for px, py in ring]
                    if not whole:
                        ring = clip(ring, -MARGIN, EXTENT + MARGIN)
                    ring = [(round(px), round(py)) for px, py in ring]
                    ring = [p for k, p in enumerate(ring) if p != ring[k - 1]]
                    turn = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring[-1:] + ring[:-1], ring))
                    if turn > 0 if i == 0 else turn < 0:
                        features.setdefault(kind, []).append(ring)
                    elif i == 0:
                        break   # nothing left of the outer ring, so nothing of its holes
        return mvt.encode("woods", ((dict(type=k), rings) for k, rings in features.items()), EXTENT, mvt.POLYGON)
