"""Read-only queries on data/woods.sqlite (from import_woods): outlines of woods and their main trees, from the maps of some regions."""

import math
import re
import sqlite3
import threading
from collections import Counter
from functools import lru_cache
from itertools import accumulate

from . import mvt
from .areas import AREAS
from .store import mercator

EXTENT = 4096
MARGIN = 64  # around a tile, in its own units, so that outlines are not drawn along tile edges
STORED = range(7, 10)  # zooms whose tiles are in the file: they cover whole regions, and drawing one can take seconds
LEVELS = range(7, 14)  # zooms with an outline of their own; maps enlarge the last one
FOREST_LEVELS = range(10, LEVELS[-1] + 1)
WORLD = 1 << 26  # coordinates are whole numbers of 1/WORLD of the world's width, about 0.4 m in Italy
FINEST = 14  # the level at which a tile has a grid line for each coordinate: 4096 of them in 1/2**14 of the world
FORMAT = 2  # raise when the content of the tiles changes
LAYOUT = 3  # raise when pack() or the tables change; kept in the file as its user_version


def shape_id(level, wood):
    """The key of an outline in `shapes`, also written so in SQL. One plain number: SQLite, when it looks for a key of two columns in a
    table WITHOUT ROWID, reads whole outlines on the way."""
    return level << 32 | wood


def pack(shape, level):
    """[[outer, hole, ...], ...] as bytes: number of polygons, then of rings in each, then of points in each, then the x and the y of all points.

    Points are rounded to the grid that tiles of the level are drawn on, and each is given by its distance from the one before."""
    shift = max(0, FINEST - level)
    half = 1 << shift >> 1
    rings = [ring for polygon in shape for ring in polygon]
    values = [shift, len(shape), *map(len, shape), *map(len, rings)]
    for axis in (0, 1):
        before = 0
        for ring in rings:
            for point in ring:
                now = point[axis] + half >> shift
                values.append(now - before)
                before = now
    out = bytearray()
    for n in values:   # seven bits a byte, the lowest first; the sign is the lowest of all
        n = n << 1 if n >= 0 else ~(n << 1)
        while n > 127:
            out.append(n & 127 | 128)
            n >>= 7
        out.append(n)
    return bytes(out)


NUMBER = re.compile(rb"[\x80-\xff]*[\x00-\x7f]")   # a number as pack() writes it


class Numbers(dict):
    """{bytes of a number: the number}. Most steps between points are short, so the same few come again and again."""

    def __missing__(self, text):
        n = sum((byte & 127) << 7 * i for i, byte in enumerate(text))
        n = ~(n >> 1) if n & 1 else n >> 1
        if len(self) < 100_000:
            self[text] = n
        return n


NUMBERS = Numbers()


def unpack(blob):
    values = list(map(NUMBERS.__getitem__, NUMBER.findall(blob)))
    shift, polygons = values[:2]
    counts, q = values[2:polygons + 2], polygons + 2
    sizes, q = values[q:q + sum(counts)], q + sum(counts)
    middle = q + sum(sizes)
    points = [(x << shift, y << shift) for x, y in zip(accumulate(values[q:middle]), accumulate(values[middle:]))]
    q, rings = 0, []
    for size in sizes:
        rings.append(points[q:q + size])
        q += size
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


def heights(shape):
    """The rings of a shape from unpack(), each with its lowest and highest y, for inside()."""
    return [(ring, min(y for _, y in ring), max(y for _, y in ring)) for polygon in shape for ring in polygon if ring]


def inside(rings, x, y):
    """Whether a point is in a shape, given by heights()."""
    found = False
    for ring, low, high in rings:   # a hole turns it back to outside
        if not low <= y <= high:
            continue
        for (x1, y1), (x2, y2) in zip(ring[-1:] + ring[:-1], ring):
            if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                found = not found
    return found


def within(country, area):
    """Whether a country, by its code, is the area or a part of it."""
    return area in (country, "WORLD") or area == "EUROPE" == AREAS[country]["region"]


def layout(path):
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return db.execute("PRAGMA user_version").fetchone()[0]
    finally:
        db.close()


def corners(ring):
    """The ring without repeated points and points on a straight line, also where it turns back on itself."""
    ring, k = list(ring), 0
    while len(ring) > 2 and k < len(ring):
        (x0, y0), (x1, y1), (x2, y2) = ring[k - 1], ring[k], ring[(k + 1) % len(ring)]
        if (x1 - x0) * (y2 - y1) == (y1 - y0) * (x2 - x1):
            ring.pop(k)
            k = max(0, k - 1)
        else:
            k += 1
    return ring if len(ring) > 2 else []


class Woods:
    """Answers "no woods" to everything when the file is missing: this data is optional."""

    def __init__(self, path):
        self.uri = f"file:{path}?mode=ro" if path.exists() else None
        if self.uri and (found := layout(path)) != LAYOUT:
            print(f"{path} has outlines of layout {found}, not {LAYOUT}, and is ignored: load the woods again with python -m treemaps.import_woods", flush=True)
            self.uri = None
        self.version = f"{FORMAT}-{int(path.stat().st_mtime)}" if self.uri else None
        self.local = threading.local()
        self.tile = lru_cache(maxsize=2000)(self._tile)
        self.forest_tile = lru_cache(maxsize=256)(self._forest_tile)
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
        return {i: dict(region=region, area=area, credit=credit, url=url) for i, region, area, credit, url in self.rows(
            "SELECT id, region, area, credit, url FROM sources ORDER BY id")}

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
        found = [(self.sources()[i], ha) for i, ha in self.hectares().get(species, []) if within(self.sources()[i]["area"], area)]
        return (round(sum(ha for _, ha in found)), [source for source, _ in found]) if found else None

    def regions(self, area):
        """The regions of the area whose woods are mapped, of whatever trees, with the page of each map."""
        return sorted((dict(name=s["region"], url=s["url"]) for s in self.sources().values() if within(s["area"], area)), key=lambda r: r["name"])

    def _at(self, lat, lon, shapes):
        """The number of the wood at a point, or None. `shapes` keeps the outlines read, for the next point: some have a hundred thousand corners."""
        x, y = (round(v * WORLD) for v in mercator(lon, max(-85, min(85, lat))))
        for wood, in self.rows("SELECT wood FROM boxes WHERE x0 <= ? AND x1 >= ? AND y0 <= ? AND y1 >= ? ORDER BY wood", (x, x, y, y)):
            if wood not in shapes:
                shapes[wood] = [heights(unpack(blob)) for blob, in self.rows("SELECT rings FROM shapes WHERE id = ?", (shape_id(LEVELS[-1], wood),))]
            if any(inside(shape, x, y) for shape in shapes[wood]):
                return wood
        return None

    def forest(self, wood):
        row = self.rows("""SELECT w.id, w.type, w.category, w.hectares, s.region, s.area, s.credit, s.url, s.year
                           FROM woods w JOIN sources s ON s.id = w.source WHERE w.id = ?""", (wood,))
        if not row:
            return None
        found = dict(zip(("id", "type", "category", "hectares", "region", "area", "credit", "url", "year"), row[0]))
        found["species"] = [s for s, in self.rows("SELECT species FROM trees WHERE wood = ? ORDER BY 1", (wood,))]
        return found

    def forest_at(self, lat, lon):
        wood = self._at(lat, lon, {})
        return None if wood is None else self.forest(wood)

    def at(self, lat, lon):
        """The wood a point is in, or None."""
        wood = self._at(lat, lon, {})
        return None if wood is None else self._about(wood)

    def _about(self, wood):
        kind, category, source = self.rows("SELECT type, category, source FROM woods WHERE id = ?", (wood,))[0]
        species = [s for s, in self.rows("SELECT species FROM trees WHERE wood = ? ORDER BY 1", (wood,))]
        s = self.sources()[source]
        return dict(type=kind, category=category, species=species, region=s["region"], credit=s["credit"], url=s["url"])

    def around(self, lat, lon, km):
        """What the woods within km of a point consist of: ({species: share of the area in woods that name it}, the same for genera, the sources
        of those woods). Asked at points of a grid, as outlines may be far larger than the area."""
        steps, points, species, genera, sources, shapes, woods = 6, 0, Counter(), Counter(), {}, {}, {}
        for i in range(-steps, steps + 1):
            for j in range(-steps, steps + 1):
                if math.hypot(i, j) > steps:
                    continue
                points += 1
                north, east = i * km / steps / 111, j * km / steps / 111 / max(math.cos(math.radians(lat)), 0.05)
                found = self._at(lat + north, lon + east, shapes)
                if found is None:
                    continue
                wood = woods[found] = woods.get(found) or self._about(found)
                if wood["species"]:
                    species.update(wood["species"])
                    genera.update({name.split()[0] for name in wood["species"]})
                    sources[wood["region"]] = wood
        return {k: n / points for k, n in species.items()}, {k: n / points for k, n in genera.items()}, list(sources.values())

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
               CROSS JOIN shapes g ON g.id = (?5 << 32 | b.wood) CROSS JOIN woods w ON w.id = b.wood
               WHERE b.x1 >= ?1 AND b.x0 <= ?2 AND b.y1 >= ?3 AND b.y0 <= ?4 ORDER BY w.type, w.id""",   # CROSS: first what is in the tile
            (left - pad, left + size + pad, top - pad, top + size + pad, z, species))
        return self._polygons(rows, z, left, top, scale, "woods", "type")

    def _forest_tile(self, z, x, y):
        """All mapped wood outlines, keyed by polygon ID for selection."""
        if z not in FOREST_LEVELS:
            return b""
        size = WORLD >> z
        left, top, scale, pad = x * size, y * size, EXTENT / size, size * MARGIN // EXTENT
        rows = self.rows(
            """SELECT b.wood, g.rings, b.x0 >= ?1 AND b.x1 <= ?2 AND b.y0 >= ?3 AND b.y1 <= ?4
               FROM boxes b CROSS JOIN shapes g ON g.id = (?5 << 32 | b.wood)
               WHERE b.x1 >= ?1 AND b.x0 <= ?2 AND b.y1 >= ?3 AND b.y0 <= ?4 ORDER BY b.wood""",
            (left - pad, left + size + pad, top - pad, top + size + pad, z))
        return self._polygons(rows, z, left, top, scale, "forests", "wood")

    @staticmethod
    def _polygons(rows, z, left, top, scale, layer, key):
        grid = EXTENT // 512 if z in STORED else 1   # a pixel: the woods of a region are many and tiny, and this halves the heaviest tiles
        features = {}
        for kind, blob, whole in rows:
            for polygon in unpack(blob):
                for i, ring in enumerate(polygon):
                    ring = [((px - left) * scale, (py - top) * scale) for px, py in ring]
                    if not whole:
                        ring = clip(ring, -MARGIN, EXTENT + MARGIN)
                    ring = corners([(round(px / grid) * grid, round(py / grid) * grid) for px, py in ring])
                    turn = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring[-1:] + ring[:-1], ring))
                    if turn > 0 if i == 0 else turn < 0:
                        features.setdefault(kind, []).append(ring)
                    elif i == 0:
                        break   # nothing left of the outer ring, so nothing of its holes
        return mvt.encode(layer, (({key: k}, rings) for k, rings in features.items()), EXTENT, mvt.POLYGON)
