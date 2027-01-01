"""Load the outlines of woods from official forest maps into data/woods.sqlite.

Run:  python -m treemaps.import_woods                    every map in woods_sources.py, then restart the service.
                                                  Those that need a login are left out until you have downloaded their files
      python -m treemaps.import_woods veneto lazio       only these: the others already in the file stay

The maps label each wood with a forest type, such as "Ostrio-querceto a scotano". woods_sources.py says where each map comes from and
turns its types into the trees they state.
"""

import argparse
import io
import json
import os
import re
import shutil
import sqlite3
import struct
import subprocess
import tempfile
import time
import zipfile
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from functools import lru_cache, partial
from itertools import groupby, islice
from multiprocessing import Pool
from pathlib import Path

from pyproj import Transformer

from . import raster_woods
from .build_data import DATA, fetch
from .woods import LAYOUT, LEVELS, STORED, WORLD, Woods, heights, inside, layout, pack, shape_id, unpack
from .woods_sources import SOURCES

SCHEMA = f"""PRAGMA user_version = {LAYOUT};
CREATE TABLE sources(id INTEGER PRIMARY KEY, credit TEXT, url TEXT, area TEXT, region TEXT, year INTEGER);
CREATE TABLE woods(id INTEGER PRIMARY KEY, source INTEGER, type TEXT, category TEXT, hectares REAL);
CREATE TABLE trees(species TEXT, wood INTEGER, PRIMARY KEY(species, wood)) WITHOUT ROWID;
CREATE INDEX trees_wood ON trees(wood);
CREATE TABLE shapes(id INTEGER PRIMARY KEY, rings BLOB);
CREATE VIRTUAL TABLE boxes USING rtree_i32(wood, x0, x1, y0, y1);
"""
# Tiles of whole regions, which would take seconds to draw. Made again at each import, as they join the sources.
# Not WITHOUT ROWID: a search among keys would then read whole tiles.
TILES = "CREATE TABLE tiles(species TEXT, z INTEGER, x INTEGER, y INTEGER, data BLOB, PRIMARY KEY(species, z, x, y))"
# What the list of species needs of each source: adding it up takes seconds when the file is not in memory yet.
TOTALS = """DROP TABLE IF EXISTS totals;
CREATE TABLE totals AS SELECT t.species, w.source, sum(w.hectares) AS hectares FROM trees t JOIN woods w ON w.id = t.wood GROUP BY 1, 2"""
BLOCK = 10_000_000  # numbers for the woods of each source
BATCH = 20_000  # areas handed out at once: a Pool would otherwise read a whole country into memory
HALF = 20037508.342789244  # half the width of the world in EPSG:3857

MAPS = DATA / "maps"   # the downloaded files; may be deleted once loaded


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


def shp_records(data):
    """The bytes of each shape of a .shp file."""
    q = 100
    while q < len(data):
        size, = struct.unpack(">i", data[q + 4:q + 8])
        yield data[q + 8:q + 8 + size * 2]
        q += 8 + size * 2


def shp_rings(shape):
    """Rings of a polygon of a .shp file; none for an empty shape."""
    kind, = struct.unpack("<i", shape[:4])
    if not kind:
        return []
    if kind not in (5, 15, 25):
        raise ValueError(f"Shape type {kind} is not a polygon.")
    parts, points = struct.unpack("<2i", shape[36:44])
    starts = [*struct.unpack(f"<{parts}i", shape[44:44 + 4 * parts]), points]
    p = 44 + 4 * parts
    xy = struct.unpack(f"<{2 * points}d", shape[p:p + 16 * points])
    return [list(zip(xy[2 * a:2 * b:2], xy[2 * a + 1:2 * b:2])) for a, b in zip(starts, starts[1:])]


def gpkg_rings(blob):
    """Rings of a polygon of a GeoPackage, turned as in a shapefile: outer ones clockwise, holes the other way."""
    if blob[3] & 16:   # empty
        return []
    q, rings = 8 + (0, 32, 48, 48, 64)[blob[3] >> 1 & 7], []

    def read(form, size):
        nonlocal q
        q += size
        return struct.unpack(form, blob[q - size:q])

    def geometry():
        order = "<" if read("B", 1)[0] else ">"
        kind, count = read(order + "2I", 8)
        if kind == 6:
            for _ in range(count):
                geometry()
        elif kind == 3:
            for i in range(count):
                n, = read(order + "I", 4)
                xy = read(f"{order}{2 * n}d", 16 * n)
                ring = list(zip(xy[::2], xy[1::2]))
                rings.append(ring if (signed_area(ring) < 0) == (i == 0) else ring[::-1])   # y upwards: clockwise is negative
        else:
            raise ValueError(f"Geometry type {kind} is not a plain polygon.")

    geometry()
    return rings


def joined_rings(blobs):
    """Rings of neighbouring polygons of a GeoPackage as one: the edges that two of them share go. Where only one side
    of a border has a point, that bit of it stays."""
    after = defaultdict(list)   # point -> the points that follow it, outer rings clockwise
    for blob in blobs:
        for ring in gpkg_rings(blob):
            ring = [(round(x, 2), round(y, 2)) for x, y in ring]
            for a, b in zip(ring, ring[1:]):
                if a in after.get(b, ()):
                    after[b].remove(a)
                elif a != b:
                    after[a].append(b)
    rings = []
    for first in after:
        while after[first]:
            path, seen = [first], {first: 0}
            while after[path[-1]]:
                point = after[path[-1]].pop()
                if point in seen:   # back at a point of the path: what lies between is a ring
                    rings.append(path[seen[point]:] + [point])
                    for p in path[seen[point] + 1:]:
                        del seen[p]
                    del path[seen[point] + 1:]
                else:
                    seen[point] = len(path)
                    path.append(point)
    return [r for r in rings if abs(signed_area(r)) >= 1]   # smaller ones are only slits in such a border


def shapefiles(archive):
    """{ending: (archive, member)} of each shapefile in a zip, also of those in a zip inside it."""
    found = defaultdict(dict)
    for member in archive.infolist():
        stem, _, ending = member.filename.rpartition(".")
        if ending.lower() == "zip":
            yield from shapefiles(zipfile.ZipFile(io.BytesIO(archive.read(member))))
        found[stem][ending.lower()] = (archive, member)
    yield from (files for files in found.values() if {"shp", "dbf", "prj"} <= files.keys())


def in_zip(path):
    """{ending: bytes} of each shapefile in a zip."""
    with zipfile.ZipFile(path) as archive:
        for files in shapefiles(archive):
            yield {ending: files[ending][0].read(files[ending][1]) for ending in ("prj", "dbf", "shp")}


def unpacked(path):
    """{ending: bytes} of the shapefile in a 7z archive, which Python cannot open. FreeBSD and macOS call bsdtar tar."""
    tool = shutil.which("bsdtar") or "tar"
    run = lambda *args: subprocess.run([tool, *args], check=True, capture_output=True).stdout
    stems = [name[:-4] for name in run("-tf", path).decode().splitlines() if name.lower().endswith(".shp")]
    if len(stems) != 1:
        raise ValueError(f"{path.name} has {len(stems)} shapefiles, not one.")
    return {ending: run("-xOf", path, f"{stems[0]}.{ending}") for ending in ("prj", "dbf", "shp")}


def geopackage(path, source):
    """(attributes, geometry) of each area of a GeoPackage, or of the one in a zip."""
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        if path.suffix == ".zip":   # SQLite needs a file
            with zipfile.ZipFile(path) as archive:
                member, = (m for m in archive.infolist() if m.filename.endswith(".gpkg"))
                path = Path(archive.extract(member, folder))
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        db.row_factory = sqlite3.Row
        tables = db.execute("SELECT table_name, column_name, srs_id FROM gpkg_contents JOIN (SELECT table_name, column_name FROM gpkg_geometry_columns) USING(table_name) WHERE data_type = 'features'").fetchall()
        for _, _, epsg in tables:
            if epsg != source.epsg:
                raise ValueError(f"{path.name} is in EPSG:{epsg}, not {source.epsg}: check the coordinates before loading it.")
        (table, geometry, _), *more = tables
        if more and not source.query:
            raise ValueError(f"{path.name} has several maps: the source must say what to select.")
        for row in db.execute(source.query.format(sheet=path.stem.rpartition("_")[2].lower()) if source.query else f'SELECT * FROM "{table}"'):
            yield {k.lower(): row[k] for k in row.keys()}, row[geometry]
        db.close()


DATABASE_FILE = re.compile(r"/(a[0-9a-f]{8}\.\w+|gdb|timestamps)$", re.I)   # with a shapefile left among these, GDAL opens that instead


@contextmanager
def unzipped(path):
    """The largest Esri geodatabase in a zip, as a folder: GDAL reads one inside a zip very slowly when it is large."""
    with tempfile.TemporaryDirectory(dir=path.parent) as folder, zipfile.ZipFile(path) as archive:
        sizes = defaultdict(int)
        for f in archive.infolist():
            if inner := re.match(r"(.*?\.gdb)/", f.filename, re.I):
                sizes[inner[1]] += f.file_size
        name = max(sizes, key=sizes.get)
        archive.extractall(folder, [f for f in archive.infolist() if f.filename.startswith(name + "/") and DATABASE_FILE.search(f.filename)])
        yield Path(folder) / name


def to_geopackage(out, database, source, **names):
    """What source.sql picks from a file that Python cannot read, as a GeoPackage. Neighbours alike in all columns are made one here, unless `joined`
    does it later."""
    picked, new = out.with_suffix(".picked.gpkg"), out.with_suffix(".new.gpkg")
    picked.unlink(missing_ok=True)
    new.unlink(missing_ok=True)
    run = lambda *args: subprocess.run(["ogr2ogr", *args, "-nln", "areas", "-lco", "GEOMETRY_NAME=geom", "-lco", "SPATIAL_INDEX=NO"], check=True)
    if source.joined:
        run(picked, database, "-dim", "XY", "-nlt", "CONVERT_TO_LINEAR", "-nlt", "PROMOTE_TO_MULTI", "-dialect", "SQLite", "-sql", source.sql.format(**names))
        # Inventories have a point every few metres. This thins a border alike on both sides, so that `joined_rings` still finds it.
        subprocess.run(["gdal", "vector", "pipeline", "--quiet", "read", picked, "!", "simplify-coverage", "--tolerance", "5",
                        "!", "reproject", "--dst-crs", f"EPSG:{source.epsg}", "!", "write", "--lco", "SPATIAL_INDEX=NO", new], check=True)
    else:
        run(picked, database, "-t_srs", f"EPSG:{source.epsg}", "-dialect", "SQLite", "-sql", source.sql)
        db = sqlite3.connect(picked)
        kinds = ", ".join(c[1] for c in db.execute("PRAGMA table_info(areas)") if c[1] not in ("fid", "geom"))
        db.execute(f"CREATE INDEX kinds ON areas({kinds})")   # without it ogr2ogr sorts all outlines in memory, 8 GB for Vestland
        db.commit()
        db.close()
        # One outline that crosses itself would make the union of its whole group empty.
        run(new, picked, "-explodecollections", "-sql",
            f"SELECT {kinds}, ST_CollectionExtract(ST_Union(ST_MakeValid(geom)), 3) AS geom FROM areas GROUP BY {kinds}")
    picked.unlink()
    new.rename(out)


def converted(path, source):
    """The GeoPackages made of a download, one for each of source.parts. Kept for the next time."""
    outs = {part: path.with_suffix(f".{part}.gpkg" if part else ".gpkg") for part in source.parts}
    if todo := {part: out for part, out in outs.items() if not out.exists()}:
        with unzipped(path) if source.joined else nullcontext(path) as database, ThreadPoolExecutor(4) as threads:   # each may take 4 GB of memory
            layer = (source.layers or {}).get(path.name)
            for done in [threads.submit(to_geopackage, out, database, source, layer=layer, part=part) for part, out in todo.items()]:
                done.result()
    return list(outs.values())


def joined(source, rows):
    """(attributes, outlines) of the areas of a GeoPackage, where those of one type and the same trees in the same `square` have become one, with
    the hectares of all."""
    for _, near in groupby(rows, key=lambda item: item[0]["square"]):
        kinds = {}
        for row, geometry in near:
            if kind := source.read(row):
                key = kind, *source.trees(kind[0], row)
                if key in kinds:
                    kinds[key][0]["area"] += row["area"]
                    kinds[key][1].append(geometry)
                else:
                    kinds[key] = row, [geometry]
        yield from kinds.values()


def to_download(source, folder):
    """The files of a source that only the user can get, and that are not there yet."""
    return [name for _, name in source.files if source.by_hand and not (folder / name).exists()]


def esri_rings(rings):
    """Rings of a polygon of an ArcGIS service, which turn as in a shapefile."""
    return rings


def esri_page(path, source, last):
    """(attributes, rings) of each area in one page of answers of an ArcGIS service."""
    page = json.loads(path.read_bytes())
    if "features" not in page:   # an error comes as a normal answer
        raise ValueError(f"{path.name} has no areas: delete it and load again.")
    if page.get("spatialReference", {}).get("wkid") != source.epsg:
        raise ValueError(f"{path.name} is not in EPSG:{source.epsg}: check the coordinates before loading it.")
    if last and page.get("exceededTransferLimit"):
        raise ValueError(f"{path.name} is full: there may be more areas than the pages listed.")
    for area in page["features"]:
        yield area["attributes"], area.get("geometry", {}).get("rings", [])


def areas_of(source, folder):
    """(attributes, decoder, bytes of the outline) of each area of a source."""
    if missing := to_download(source, folder):
        raise ValueError(f"These files need a login. Download them from {source.page} into {folder}: {', '.join(missing)}")
    if source.raster:
        with raster_woods.outlines([fetch(url, folder / name) for url, name in source.files], source.raster) as path:
            for row, geometry in geopackage(path, source):
                yield row, gpkg_rings, geometry
        return
    count, more = 0, {}
    if source.join:
        key, url, name, table = source.join
        more = table(fetch(url, folder / name))
    for url, name in source.files:
        path, before = fetch(url, folder / name), count
        if source.sql or source.query or path.suffix == ".gpkg":
            for package in converted(path, source) if source.sql else [path]:
                rows = geopackage(package, source)
                for row, geometry in joined(source, rows) if source.joined else rows:
                    count += 1
                    yield row, joined_rings if source.joined else gpkg_rings, geometry
            continue
        if name.endswith(".json"):
            for row, rings in esri_page(path, source, name == source.files[-1][1]):
                count += 1
                yield row, esri_rings, rings
            continue
        for parts in [unpacked(path)] if name.endswith(".7z") else in_zip(path):
            if not re.search(source.grid, parts["prj"].decode("latin1"), re.S):
                raise ValueError(f"{name} has unexpected coordinates: check them before loading it.")
            for row, shape in zip(read_table(parts["dbf"], source.encoding), shp_records(parts["shp"]), strict=True):
                count += 1
                yield row | dict(file=name) | (more.get(row[key], {}) if more else {}), shp_rings, shape
        if "startIndex" in url and name == source.files[-1][1] and count - before >= 5000:
            raise ValueError(f"{name} is full: there may be more areas than the pages listed.")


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
        middle = [(a + b) / 2 for a, b in zip(*hole[:2])]   # of a side: a corner may lie on the outer ring
        around = [p for p in outer if contains(p[0], *middle)]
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


# ---- outlines ----


@lru_cache
def to_mercator(epsg):
    return Transformer.from_crs(epsg, 3857, always_xy=True).transform


def outline(epsg, item):
    """What the file needs of one area: ([x0, x1, y0, y1], {level: packed shape}, hectares), or None if nothing is left of it."""
    decode, data = item
    flat, size = [], 0
    for ring in decode(data):
        size -= signed_area(ring)   # y upwards here, so clockwise is negative
        xs, ys = to_mercator(epsg)(*zip(*ring))
        line = [(round((x / HALF + 1) / 2 * WORLD), round((1 - y / HALF) / 2 * WORLD)) for x, y in zip(xs, ys)]
        flat.append([p for i, p in enumerate(line) if p != line[i - 1]])   # also drops the closing point
    shape = polygons([r for r in flat if len(r) > 2])
    if not shape:
        return None
    outer = [p for rings in shape for p in rings[0]]
    xs, ys = [p[0] for p in outer], [p[1] for p in outer]
    levels = {}
    for level in sorted(LEVELS, reverse=True):   # each from the finer one before
        # Half a pixel, where a tile of this zoom is 512 pixels wide.
        less = simpler(shape, WORLD / 2**level / 1024)
        if not less:
            if level < max(LEVELS):
                break
            less = shape   # the finest level keeps every wood: it also tells which wood a point is in
        shape = less
        levels[level] = pack(shape, level)
    return [min(xs), max(xs), min(ys), max(ys)], levels, size / 1e4


# ---- database ----


def start(new, path, numbers):
    """The new file, with what the old one has of other sources."""
    if path.exists():
        if layout(path) != LAYOUT:   # its other maps would be lost without a word
            raise ValueError(f"{path} was made by another version, and its outlines cannot be read: move it away and load all its maps again.")
        shutil.copyfile(path, new)
    db = sqlite3.connect(new)
    db.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF")
    if path.exists():
        if {n for n, in db.execute("SELECT id FROM sources")} - numbers:
            for number in numbers:
                for level in LEVELS:
                    db.execute("DELETE FROM shapes WHERE id IN (SELECT ? << 32 | id FROM woods WHERE source = ?)", (level, number))
                for table in ("trees", "boxes"):
                    db.execute(f"DELETE FROM {table} WHERE wood IN (SELECT id FROM woods WHERE source = ?)", (number,))
                db.execute("DELETE FROM woods WHERE source = ?", (number,))
                db.execute("DELETE FROM sources WHERE id = ?", (number,))
            db.commit()
            return db
        db.close()
        new.unlink()
        db = sqlite3.connect(new)
        db.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF")
    db.executescript(SCHEMA)
    return db


def add(db, source, areas, run):
    """Add the woods of a source, and count them. `run` is map, or the like of a Pool."""
    db.execute("INSERT INTO sources VALUES(?,?,?,?,?,?)", (source.number, source.credit, source.page, source.area, source.region, source.year))
    count, kept = defaultdict(float), deque()

    def items():
        for row, decode, data in areas:
            if kind := source.read(row):
                kept.append((row, *kind))
                yield decode, data
            else:
                count["skipped"] += 1

    def outlines():
        left = items()
        while batch := list(islice(left, BATCH)):
            yield from run(partial(outline, source.epsg), batch)

    unknown, seen = defaultdict(float), set()
    for number, result in enumerate(outlines(), 1):
        row, name, category = kept.popleft()
        if not result:
            count["empty"] += 1
            continue
        box, levels, hectares = result
        if (name, *box) in seen:   # the files of neighbouring provinces share some woods
            count["repeated"] += 1
            continue
        seen.add((name, *box))
        if source.hectares:
            hectares = source.hectares(row)
        wood = source.number * BLOCK + number
        species = source.trees(name, row)
        if not species:   # never drawn: the finest outline is enough to tell which wood a point is in
            levels = {LEVELS[-1]: levels[LEVELS[-1]]}
        db.execute("INSERT INTO woods VALUES(?,?,?,?,?)", (wood, source.number, name, category, hectares))
        db.executemany("INSERT INTO trees VALUES(?,?)", [(s, wood) for s in species])
        db.execute("INSERT INTO boxes VALUES(?,?,?,?,?)", (wood, *box))
        db.executemany("INSERT INTO shapes VALUES(?,?)", [(shape_id(level, wood), blob) for level, blob in levels.items()])
        count["woods"] += 1
        count["hectares"] += hectares
        if species:
            count["with_trees"] += 1
            count["hectares_with_trees"] += hectares
        else:
            unknown[name] += hectares
    return {k: round(v) for k, v in count.items()} | dict(unknown=dict(sorted(unknown.items(), key=lambda x: -x[1])))


@lru_cache(maxsize=1)
def reader(path):
    """The file, opened once per process."""
    return Woods(path)


def neighbours(db, numbers):
    """[(wood, woods of the sources before its own that may overlap it), ...], where one of the two is of the sources just loaded: the others were compared before."""
    found = defaultdict(set)
    for number in numbers:
        for wood, other in db.execute(
                """SELECT a.wood, b.wood FROM boxes a CROSS JOIN boxes b ON b.x0 <= a.x1 AND b.x1 >= a.x0 AND b.y0 <= a.y1 AND b.y1 >= a.y0
                   WHERE a.wood / ?1 = ?2 AND b.wood / ?1 <> ?2""", (BLOCK, number)):
            found[max(wood, other)].add(min(wood, other))
    return [(wood, sorted(others)) for wood, others in found.items()]


def covered(path, job):
    """The wood, if others cover half of it or more; else None."""
    wood, others = job
    shape = "SELECT rings FROM shapes WHERE id = ?"
    mine, *rest = (heights(unpack(reader(path).rows(shape, (shape_id(LEVELS[-1], w),))[0][0])) for w in (wood, *others))
    (x0, x1, y0, y1), = reader(path).rows("SELECT x0, x1, y0, y1 FROM boxes WHERE wood = ?", (wood,))
    points = [(x0 + (x1 - x0) * (i + 0.5) / 12, y0 + (y1 - y0) * (j + 0.5) / 12) for i in range(12) for j in range(12)]
    points = [p for p in points if inside(mine, *p)]
    return wood if points and 2 * sum(any(inside(o, *p) for o in rest) for p in points) >= len(points) else None


def draw(path, job):
    """A tile of the zooms that are stored."""
    return *job, reader(path).draw(*job)


def tile_jobs(db):
    """(species, z, x, y) of the stored tiles that have any woods."""
    jobs = set()
    for species, x0, x1, y0, y1 in db.execute("SELECT DISTINCT species, x0 >> 16, x1 >> 16, y0 >> 16, y1 >> 16 FROM trees JOIN boxes USING(wood)"):
        for z in STORED:
            shift = 10 - z   # WORLD is 2**26, so these are tiles of zoom 10
            for x in range(x0 >> shift, (x1 >> shift) + 1):
                for y in range(y0 >> shift, (y1 >> shift) + 1):
                    jobs.add((species, z, x, y))
    return sorted(jobs)


def load(path, sources, run=map):
    """Load [(source, its areas), ...] into `path`, leaving the old file untouched until the end."""
    new = path.with_suffix(".new")
    new.unlink(missing_ok=True)
    reader.cache_clear()   # it may have the file of an earlier load open
    db = start(new, path, {source.number for source, _ in sources})
    try:
        results = {}
        for source, areas in sources:
            began = time.time()
            results[source.region] = add(db, source, areas, run)
            db.commit()
            print(source.region, {k: v for k, v in results[source.region].items() if k != "unknown"}, f"{time.time() - began:.0f} s", flush=True)
        # Where two maps have the same wood, that of the first source stays: Friuli's for Sappada, which left Veneto in 2017.
        twice = [w for w in list(run(partial(covered, new), neighbours(db, [source.number for source, _ in sources]))) if w]
        db.execute("CREATE TEMP TABLE twice(wood INTEGER PRIMARY KEY)")
        db.executemany("INSERT INTO twice VALUES(?)", [(w,) for w in twice])
        for level in LEVELS:
            db.execute("DELETE FROM shapes WHERE id IN (SELECT ? << 32 | wood FROM twice)", (level,))
        for table, column in (("trees", "wood"), ("boxes", "wood"), ("woods", "id")):
            db.execute(f"DELETE FROM {table} WHERE {column} IN (SELECT wood FROM twice)")
        print(len(twice), "woods left out, as another map has them", flush=True)
        db.execute("DROP TABLE IF EXISTS tiles")
        db.execute(TILES)
        db.commit()
        # All drawn first: the file cannot be read and written at once.
        db.executemany("INSERT INTO tiles VALUES(?,?,?,?,?)", [row for row in list(run(partial(draw, new), tile_jobs(db))) if row[4]])
        db.executescript(TOTALS)
        db.execute("ANALYZE")
        db.commit()
        db.close()
        new.rename(path)
        return results
    finally:
        db.close()
        new.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("maps", nargs="*", metavar="map", help=f"one or more of: {', '.join(SOURCES)} (default: all whose files can be had)")
    names = parser.parse_args().maps or [n for n, source in SOURCES.items() if not to_download(source, MAPS)]
    if wrong := [n for n in names if n not in SOURCES]:
        parser.error(f"unknown map: {', '.join(wrong)}")
    MAPS.mkdir(parents=True, exist_ok=True)
    path = DATA / "woods.sqlite"
    with Pool(min(8, os.cpu_count() or 1)) as pool:
        results = load(path, [(SOURCES[n], areas_of(SOURCES[n], MAPS)) for n in names], partial(pool.imap, chunksize=100))
    print(f"{path.stat().st_size >> 20} MiB")
    for region, r in results.items():
        print(f"\n{region}: {r.get('hectares_with_trees', 0)} of {r['hectares']} hectares have trees; the largest types without, in hectares:")
        print("; ".join(f"{name} {ha:.0f}" for name, ha in islice(r["unknown"].items(), 12)))


if __name__ == "__main__":
    main()
