"""Read-only queries on data/woods.sqlite (from import_woods): outlines of woods and their main trees, from the maps of some regions."""

import sqlite3
import threading
from array import array
from functools import lru_cache

from . import mvt
from .store import mercator

EXTENT = 4096
MARGIN = 64  # around a tile, in its own units, so that outlines are not drawn along tile edges
STORED = range(7, 10)  # zooms whose tiles are in the file: they cover whole regions, and drawing one can take seconds
LEVELS = range(7, 14)  # zooms with an outline of their own; maps enlarge the last one
WORLD = 1 << 26  # coordinates are whole numbers of 1/WORLD of the world's width, about 0.4 m in Italy
FORMAT = 1  # raise when the content of the tiles changes
FIRST_REGION = "Friuli Venezia Giulia"  # the only one in files made before they named their regions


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


def inside(shape, x, y):
    """Whether a point is in a shape from unpack()."""
    found = False
    for ring in (r for polygon in shape for r in polygon):   # a hole turns it back to outside
        for (x1, y1), (x2, y2) in zip(ring[-1:] + ring[:-1], ring):
            if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                found = not found
    return found


class Woods:
    """Answers "no woods" to everything when the file is missing: this data is optional."""

    def __init__(self, path):
        self.uri = f"file:{path}?mode=ro" if path.exists() else None
        self.version = f"{FORMAT}-{int(path.stat().st_mtime)}" if self.uri else None
        self.local = threading.local()
        self.tile = lru_cache(maxsize=2000)(self._tile)
        self.hectares = lru_cache(maxsize=1)(self._hectares)
        self.sources = lru_cache(maxsize=1)(self._sources)

    def rows(self, sql, args=()):
        if not self.uri:
            return []
        if not hasattr(self.local, "db"):
            self.local.db = sqlite3.connect(self.uri, uri=True, check_same_thread=False)
        return self.local.db.execute(sql, args).fetchall()

    def _sources(self):
        """{id: dict(region, area, credit, url)}"""
        named = any(c[1] == "region" for c in self.rows("PRAGMA table_info(sources)"))
        return {i: dict(region=region or FIRST_REGION, area=area, credit=credit, url=url) for i, region, area, credit, url in self.rows(
            f"SELECT id, {'region' if named else 'NULL'}, area, credit, url FROM sources ORDER BY id")}

    def _hectares(self):
        """{species: [(source, hectares of its woods that name the species), ...]}"""
        found = {}
        stored = self.rows("SELECT 1 FROM sqlite_master WHERE name = 'totals'")   # not in older files
        for species, source, hectares in self.rows("SELECT species, source, hectares FROM totals" if stored else
                "SELECT t.species, w.source, sum(w.hectares) FROM trees t JOIN woods w ON w.id = t.wood GROUP BY 1, 2"):
            found.setdefault(species, []).append((source, hectares))
        return found

    def of(self, species, area):
        """(hectares, sources) of the woods in the area that name the species, or None."""
        found = [(self.sources()[i], ha) for i, ha in self.hectares().get(species, []) if area in ("EUROPE", self.sources()[i]["area"])]
        return (round(sum(ha for _, ha in found)), [source for source, _ in found]) if found else None

    def regions(self, area):
        """The regions of the area whose woods are mapped, of whatever trees, with the page of each map."""
        return sorted((dict(name=s["region"], url=s["url"]) for s in self.sources().values() if area in ("EUROPE", s["area"])), key=lambda r: r["name"])

    def at(self, lat, lon):
        """The wood a point is in, or None."""
        x, y = (round(v * WORLD) for v in mercator(lon, max(-85, min(85, lat))))
        for wood, kind, category, source, blob in self.rows(
                """SELECT w.id, w.type, w.category, w.source, g.rings FROM boxes b JOIN woods w ON w.id = b.wood
                   JOIN shapes g ON g.wood = w.id AND g.level = ?
                   WHERE b.x0 <= ? AND b.x1 >= ? AND b.y0 <= ? AND b.y1 >= ? ORDER BY b.wood""", (LEVELS[-1], x, x, y, y)):
            if inside(unpack(blob), x, y):
                species = [s for s, in self.rows("SELECT species FROM trees WHERE wood = ? ORDER BY 1", (wood,))]
                s = self.sources()[source]
                return dict(type=kind, category=category, species=species, region=s["region"], credit=s["credit"], url=s["url"])
        return None

    def _tile(self, species, z, x, y):
        if z in STORED and self.rows("SELECT 1 FROM sqlite_master WHERE name = 'tiles'"):   # not in files from before there were several maps
            return next((data for data, in self.rows("SELECT data FROM tiles WHERE species = ? AND z = ? AND x = ? AND y = ?", (species, z, x, y))), b"")
        return self.draw(species, z, x, y)

    def draw(self, species, z, x, y):
        """Vector tile, layer `woods`: the woods that name the species, one feature per forest `type`."""
        if not LEVELS[0] <= z <= LEVELS[-1]:
            return b""
        size = WORLD >> z
        left, top, scale, pad = x * size, y * size, EXTENT / size, size * MARGIN // EXTENT
        rows = self.rows(
            """SELECT w.type, g.rings, b.x0 >= ?1 AND b.x1 <= ?2 AND b.y0 >= ?3 AND b.y1 <= ?4
               FROM boxes b CROSS JOIN trees t ON t.species = ?6 AND t.wood = b.wood
               CROSS JOIN shapes g ON g.level = ?5 AND g.wood = b.wood CROSS JOIN woods w ON w.id = b.wood
               WHERE b.x1 >= ?1 AND b.x0 <= ?2 AND b.y1 >= ?3 AND b.y0 <= ?4 ORDER BY w.type, w.id""",   # CROSS: first what is in the tile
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
