"""Load the outlines of woods from official forest-type maps into data/woods.sqlite. So far: Friuli Venezia Giulia.

Run:  python -m treemaps.import_woods      then restart the service

The Region's map (20,553 areas at 1:5,000, IODL 2.0) labels each wood with a forest type, such as "Ostrio-querceto a scotano".
TREES below turns that Italian name into the trees it states. It was written from the words, and a botanist should check it.
"""

import argparse
import re
import sqlite3
import struct
import zipfile
from collections import defaultdict

from pyproj import Transformer

from .build_data import DATA, fetch
from .woods import LEVELS, WORLD, pack

PAGE = "https://irdat.regione.fvg.it/consultatore-dati-ambientali-territoriali/detail/irdat/10191/direct"
URL = "https://irdat.regione.fvg.it/consultatore-dati-ambientali-territoriali/detail/irdat/dataset/10191/download/383?net=null&refSys=6708"
CREDIT = "Regione autonoma Friuli Venezia Giulia, Tipologia forestale (IODL 2.0)"

# What follows these words is the wood that was there, or may come, not the trees that stand there now.
NOT_NOW = re.compile(r" su | tendente | in successione ")
# Pattern in the lower-case name -> species, under the name GBIF uses. A tree is listed only if the name states it, or if the
# typology always means the same one: "querceto" beside hop-hornbeam is downy oak, and "aceri-" is sycamore. Left out as unclear:
# the oak of "querco-carpineto" and the elm, limes, plane and "pino" when no species is given.
TREES = [
    (r"fagget|faggio", "Fagus sylvatica"),
    (r"pecceta|piceo-|abete rosso", "Picea abies"),
    (r"abieti-|abieteto|abete bianco", "Abies alba"),
    (r"laric", "Larix decidua"),
    (r"pino nero", "Pinus nigra"),
    (r"pino silvestre", "Pinus sylvestris"),
    (r"mughet", "Pinus mugo"),
    (r"tasso", "Taxus baccata"),
    (r"ostri[aeo]", "Ostrya carpinifolia"),
    (r"\borno-", "Fraxinus ornus"),
    (r"ostrio-querceto|roverella", "Quercus pubescens"),
    (r"rovere\b|rovereto", "Quercus petraea"),
    (r"\bcerro", "Quercus cerris"),
    (r"leccet|leccio", "Quercus ilex"),
    (r"castagn", "Castanea sativa"),
    (r"carpineto|carpino-|carpino bianco", "Carpinus betulus"),
    (r"\baceri-", "Acer pseudoplatanus"),
    (r"acero riccio", "Acer platanoides"),
    (r"acero campestre", "Acer campestre"),
    (r"frassin(?!.*meridionale)", "Fraxinus excelsior"),
    (r"frassin.*meridionale", "Fraxinus angustifolia"),
    (r"robiniet", "Robinia pseudoacacia"),
    (r"ontano verde", "Alnus alnobetula"),
    (r"ontano nero", "Alnus glutinosa"),
    (r"ontano bianco", "Alnus incana"),
    (r"salice bianco", "Salix alba"),
    (r"salix caprea", "Salix caprea"),
    (r"salix cinerea", "Salix cinerea"),
    (r"salix waldsteiniana", "Salix waldsteiniana"),
    (r"salix purpurea", "Salix purpurea"),
    (r"salix triandra", "Salix triandra"),
    (r"pioppo nero", "Populus nigra"),
    (r"pioppo tremulo", "Populus tremula"),
    (r"corileto|nocciolo", "Corylus avellana"),
    (r"betuleto", "Betula pendula"),
    (r"scotano", "Cotinus coggygria"),
    (r"terebinto", "Pistacia terebinthus"),
    (r"pero corvino", "Amelanchier ovalis"),
]
TREES = [(re.compile(pattern), species) for pattern, species in TREES]

SCHEMA = """
CREATE TABLE sources(id INTEGER PRIMARY KEY, credit TEXT, url TEXT, area TEXT);
CREATE TABLE woods(id INTEGER PRIMARY KEY, source INTEGER, type TEXT, category TEXT, hectares REAL);
CREATE TABLE trees(species TEXT, wood INTEGER, PRIMARY KEY(species, wood)) WITHOUT ROWID;
CREATE INDEX trees_wood ON trees(wood);
CREATE TABLE shapes(level INTEGER, wood INTEGER, rings BLOB, PRIMARY KEY(level, wood));
CREATE VIRTUAL TABLE boxes USING rtree_i32(wood, x0, x1, y0, y1);
"""


def trees_of(name):
    """The species that a forest type states."""
    now = NOT_NOW.split(name.lower())[0]
    return [species for pattern, species in TREES if pattern.search(now)]


# ---- shapefile ----


def read_table(data, encoding):
    """Rows of a .dbf file, with lower-case column names."""
    count, start, size = struct.unpack("<IHH", data[4:12])
    columns, p = [], 32
    while data[p] != 13:
        columns.append((data[p:p + 11].split(b"\0")[0].decode().lower(), data[p + 16]))
        p += 32
    for i in range(count):
        q, row = start + i * size + 1, {}
        for name, width in columns:
            row[name] = data[q:q + width].decode(encoding, "replace").strip(" \0")
            q += width
        yield row


def read_shapes(data):
    """Rings of each polygon of a .shp file; no rings for an empty shape."""
    q = 100
    while q < len(data):
        size, = struct.unpack(">i", data[q + 4:q + 8])
        q += 8
        kind, = struct.unpack("<i", data[q:q + 4])
        rings = []
        if kind:
            if kind not in (5, 15, 25):
                raise SystemExit(f"Shape type {kind} is not a polygon.")
            parts, points = struct.unpack("<2i", data[q + 36:q + 44])
            starts = [*struct.unpack(f"<{parts}i", data[q + 44:q + 44 + 4 * parts]), points]
            p = q + 44 + 4 * parts
            xy = struct.unpack(f"<{2 * points}d", data[p:p + 16 * points])
            rings = [list(zip(xy[2 * a:2 * b:2], xy[2 * a + 1:2 * b:2])) for a, b in zip(starts, starts[1:])]
        yield rings
        q += size * 2


def signed_area(ring):
    """Positive when the ring runs clockwise on screen, where y grows downwards."""
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1])) / 2


def contains(ring, x, y):
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def polygons(rings):
    """[[outer, hole, ...], ...] from rings with y downwards. In a shapefile outer rings are clockwise, holes the other way."""
    outer = [[r] for r in rings if signed_area(r) > 0]
    for hole in (r for r in rings if signed_area(r) < 0):
        if len(outer) == 1:
            outer[0].append(hole)
            continue
        around = [p for p in outer if contains(p[0], *hole[0])]
        if around:
            min(around, key=lambda p: signed_area(p[0])).append(hole)
    return outer


def simplify(line, tolerance):
    """Douglas-Peucker: drop the points of an open line that lie within the tolerance of the simpler one."""
    keep, stack, limit = {0, len(line) - 1}, [(0, len(line) - 1)], tolerance**2
    while stack:
        a, b = stack.pop()
        (x1, y1), (x2, y2) = line[a], line[b]
        dx, dy = x2 - x1, y2 - y1
        square, far, best = dx * dx + dy * dy, limit, None
        for i in range(a + 1, b):
            x, y = line[i]
            px, py = x - x1, y - y1
            f = max(0, min(1, (px * dx + py * dy) / square)) if square else 0
            d = (px - f * dx) ** 2 + (py - f * dy) ** 2
            if d > far:
                far, best = d, i
        if best is not None:
            keep.add(best)
            stack += [(a, best), (best, b)]
    return [line[i] for i in sorted(keep)]


def simplify_ring(ring, tolerance):
    x, y = ring[0]
    far = max(range(len(ring)), key=lambda i: (ring[i][0] - x) ** 2 + (ring[i][1] - y) ** 2)
    if not far:
        return []
    return simplify(ring[:far + 1], tolerance)[:-1] + simplify([*ring[far:], ring[0]], tolerance)[:-1]


def simpler(shape, tolerance):
    """The shape with less detail, without the parts too small to see."""
    out = []
    for rings in shape:
        rings = [simplify_ring(r, tolerance) for r in rings]
        sizes = [signed_area(r) if len(r) > 2 else 0 for r in rings]
        if sizes[0] >= tolerance**2:
            out.append([rings[0]] + [r for r, a in zip(rings[1:], sizes[1:]) if a <= -(tolerance**2)])
    return out


# ---- database ----


def load(path, rows, shapes, to_mercator, source=(CREDIT, PAGE, "IT")):
    """Write `path` anew, leaving the old file untouched until the end. to_mercator: lists of x and y -> EPSG:3857 metres."""
    new = path.with_suffix(".new")
    new.unlink(missing_ok=True)
    db = sqlite3.connect(new)
    half = 20037508.342789244
    unknown, counts = defaultdict(float), dict(woods=0, trees=0)
    try:
        db.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;" + SCHEMA)
        db.execute("INSERT INTO sources VALUES(1,?,?,?)", source)
        for wood, (row, rings) in enumerate(zip(rows, shapes, strict=True), 1):
            flat = []
            for ring in rings:
                xs, ys = to_mercator(*zip(*ring))
                line = [(round((x / half + 1) / 2 * WORLD), round((1 - y / half) / 2 * WORLD)) for x, y in zip(xs, ys)]
                flat.append([p for i, p in enumerate(line) if p != line[i - 1]])   # also drops the closing point
            shape = polygons([r for r in flat if len(r) > 2])
            if not shape:
                continue
            name, hectares = row["nome_tipo"], float(row["area"] or 0)
            db.execute("INSERT INTO woods VALUES(?,1,?,?,?)", (wood, name, row["nome_cat"].capitalize(), hectares))
            species = trees_of(name)
            db.executemany("INSERT INTO trees VALUES(?,?)", [(s, wood) for s in species])
            counts["woods"] += 1
            counts["trees"] += bool(species)
            if not species:
                unknown[NOT_NOW.split(name.lower())[0]] += hectares
            outer = [p for rings in shape for p in rings[0]]
            xs, ys = [p[0] for p in outer], [p[1] for p in outer]
            db.execute("INSERT INTO boxes VALUES(?,?,?,?,?)", (wood, min(xs), max(xs), min(ys), max(ys)))
            for level in sorted(LEVELS, reverse=True):   # each from the finer one before
                # Half a pixel, where a tile of this zoom is 512 pixels wide.
                less = simpler(shape, WORLD / 2**level / 1024)
                if not less:
                    if level < max(LEVELS):
                        break
                    less = shape   # the finest level keeps every wood: it also tells which wood a point is in
                shape = less
                db.execute("INSERT INTO shapes VALUES(?,?,?)", (level, wood, pack(shape)))
        db.execute("ANALYZE")
        db.commit()
        db.close()
        new.rename(path)
        return counts | dict(unknown=dict(sorted(unknown.items(), key=lambda x: -x[1])))
    finally:
        db.close()
        new.unlink(missing_ok=True)


def main():
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    DATA.mkdir(exist_ok=True)
    with zipfile.ZipFile(fetch(URL, DATA / "fvg-tipi-forestali.zip")) as z:
        files = {name.rpartition(".")[2].lower(): z.read(name) for name in z.namelist()}
    if b"RDN2008" not in files["prj"] or b"33N" not in files["prj"]:
        raise SystemExit("The map is no longer in RDN2008 / UTM zone 33N: check the coordinates before loading it.")
    transform = Transformer.from_crs(6708, 3857, always_xy=True).transform
    result = load(DATA / "woods.sqlite", read_table(files["dbf"], "cp1252"), read_shapes(files["shp"]), transform)
    unknown = result.pop("unknown")
    print(result, f"{(DATA / 'woods.sqlite').stat().st_size >> 20} MiB")
    print("types that state no tree species, in hectares:", "; ".join(f"{name} {ha:.0f}" for name, ha in unknown.items()))


if __name__ == "__main__":
    main()
