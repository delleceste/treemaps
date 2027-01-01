"""Prepares data/wide.sqlite from the 1 km squares of data/records.sqlite: what would take too long while somebody waits.

Run:  python -m treemaps.wide     after a change to scatter.py or a new trees.sqlite, then restart the service; import_gbif does it by itself

Each zoom further out has four times as many squares in a tile, so they are joined into larger ones: twice as wide, zoom by zoom, which keeps the
work the same as at zoom 10. Leaves of one genus are then drawn when asked for. Those of all trees would take up to a second a tile, so they are drawn here,
up to zoom 12. `totals` has the squares of each species in each country and in Europe, and `shared` the larger squares that several countries share.
"""

import sqlite3
import time
from collections import defaultdict
from functools import lru_cache, partial
from itertools import product
from multiprocessing import Pool

from .build_data import DATA
from .scatter import SAMPLE_SIDE, STEPS, TILE, middle, pixels
from .store import DRAWN_TO, LEAF_FORMAT, LEAVES_FROM, LEAVES_FROM_WIDE, PRECISE, Store, inside

SCHEMA = f"""
PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA cache_size=-512000; PRAGMA threads=8; PRAGMA user_version={LEAF_FORMAT};
CREATE TABLE made_from(key TEXT, created TEXT);
CREATE TABLE names(id INTEGER PRIMARY KEY, genus TEXT, species TEXT);
CREATE TABLE wide(step INTEGER, name INTEGER, j INTEGER, i INTEGER, country TEXT, sample INTEGER, PRIMARY KEY(step, name, j, i, country)) WITHOUT ROWID;
CREATE TABLE shared(step INTEGER, j INTEGER, i INTEGER, name INTEGER, more INTEGER, PRIMARY KEY(step, j, i, name)) WITHOUT ROWID;
CREATE TABLE totals(genus TEXT, species TEXT, area TEXT, squares INTEGER, surveyed INTEGER, records INTEGER, PRIMARY KEY(genus, species, area)) WITHOUT ROWID;
CREATE TABLE tiles(z INTEGER, x INTEGER, y INTEGER, data BLOB, PRIMARY KEY(z, x, y));
"""


def join_squares(db):
    half = STEPS[0]
    # Keep one real square through every merge. The high digits select the best accuracy,
    # the low digits keep its row and column together and break ties deterministically.
    # Shift by 36000 so SQLite division and remainder also work west and south of zero.
    db.execute(f"""INSERT INTO wide
                   WITH points AS (
                       SELECT names.id, country, accuracy, CAST(round(lat * 100) AS INTEGER) + 36000 AS y,
                              CAST(round(lon * 100) AS INTEGER) + 36000 AS x
                       FROM own.squares CROSS JOIN names USING(genus, species))
                   SELECT {half}, id, y / {half} - {36000 // half}, x / {half} - {36000 // half}, country,
                          min(accuracy * {SAMPLE_SIDE**2} + (y % {SAMPLE_SIDE}) * {SAMPLE_SIDE} + x % {SAMPLE_SIDE})
                   FROM points GROUP BY 2, 3, 4, 5""")
    for finer, step in zip(STEPS, STEPS[1:]):
        db.execute("""INSERT INTO wide SELECT ?, name, (j + 36000) / 2 - 18000 AS j2, (i + 36000) / 2 - 18000 AS i2, country, min(sample)
                      FROM wide WHERE step = ? GROUP BY name, j2, i2, country""", (step, finer))
    db.execute("CREATE INDEX wide_spot ON wide(step, j, i, name, country, sample)")
    db.execute(f"""INSERT INTO shared SELECT step, j, i, name, count(*) - 1 FROM wide INDEXED BY wide_spot
                   WHERE sample / {SAMPLE_SIDE**2} <= {PRECISE} GROUP BY step, j, i, name HAVING count(*) > 1""")


def count_species(db):
    for area, where in ("country", "1"), ("'EUROPE'", inside("EUROPE")):
        db.execute(f"""INSERT INTO totals SELECT genus, species, {area}, count(*), sum(surveyed), sum(n) FROM own.squares
                       WHERE species != '' AND {where} GROUP BY 1, 2, 3""")


def groups_of_tiles(db):
    """The tiles with squares, as [(z, x, y)] of up to 64 neighbours, which share most of the work."""
    groups = defaultdict(set)
    for z in range(LEAVES_FROM_WIDE, LEAVES_FROM):
        step = STEPS[LEAVES_FROM - 1 - z]
        for j, i in db.execute("SELECT DISTINCT j, i FROM wide WHERE step = ?", (step,)):
            lon, lat, half = middle(i, step), middle(j, step), step / 200
            for a, b in product((-half, half), repeat=2):   # its corners may be in several tiles
                x, y = (max(0, min(2**z - 1, int(p // TILE))) for p in pixels(lon + a, lat + b, z))
                groups[z, x // 8, y // 8].add((z, x, y))
    half = 0.005
    spots = db.execute(f"SELECT DISTINCT lon, lat FROM own.squares WHERE species != '' AND accuracy <= {PRECISE}").fetchall()
    for z in range(LEAVES_FROM, DRAWN_TO + 1):
        last = 2**z - 1
        column = {lon: {max(0, min(last, int(pixels(lon + a, 0, z)[0] // TILE))) for a in (-half, half)} for lon in {lon for lon, _ in spots}}
        row = {lat: {max(0, min(last, int(pixels(0, lat + a, z)[1] // TILE))) for a in (-half, half)} for lat in {lat for _, lat in spots}}
        for x, y in {(x, y) for lon, lat in spots for x in column[lon] for y in row[lat]}:
            groups[z, x // 8, y // 8].add((z, x, y))
    return sorted((sorted(group) for group in groups.values()), key=len, reverse=True)


def draw(paths, group):
    store = open_store(paths)
    return [(*tile, data) for tile in group if (data := store.draw_leaves(*tile))]


@lru_cache(maxsize=1)
def open_store(paths):
    return Store(*paths)


def build(trees, records, path, run=map):
    """Write `path` anew. `run` does the drawing: map, or that of a pool."""
    new = path.with_suffix(".new")
    open_store.cache_clear()
    new.unlink(missing_ok=True)
    db = sqlite3.connect(new)
    try:
        db.executescript(SCHEMA)
        db.execute("ATTACH ? AS own", (str(records),))
        db.execute("INSERT INTO made_from SELECT key, created FROM own.exports")
        db.execute("INSERT INTO names(genus, species) SELECT DISTINCT genus, species FROM own.squares WHERE species != ''")
        db.execute("CREATE UNIQUE INDEX names_both ON names(genus, species)")
        join_squares(db)
        count_species(db)
        db.commit()
        done = [row for rows in run(partial(draw, (trees, records, new)), groups_of_tiles(db)) for row in rows]
        db.executemany("INSERT INTO tiles VALUES(?,?,?,?)", done)
        db.commit()
        db.execute("DETACH own")
        db.executescript("VACUUM; ANALYZE;")
        db.close()
        new.replace(path)
        return len(done)
    finally:
        db.close()
        new.unlink(missing_ok=True)


def main():
    start = time.time()
    with Pool(12) as pool:
        n = build(DATA / "trees.sqlite", DATA / "records.sqlite", DATA / "wide.sqlite", partial(pool.imap_unordered, chunksize=1))
    print(f"{n} tiles, {(DATA / 'wide.sqlite').stat().st_size >> 20} MiB in data/wide.sqlite, {time.time() - start:.0f} s")


if __name__ == "__main__":
    main()
