"""Load a GBIF export (made with docs/gbif-export.sql) into data/records.sqlite.

Run:  python -m treemaps.import_gbif 0026064-261214114630708

The argument is GBIF's download key. Genera already loaded are replaced.
Only sightings with an open licence are kept: see `usable`.
"""

import argparse
import csv
import io
import json
import re
import sqlite3
import urllib.request
import zipfile
from collections import Counter

from pyproj import Transformer

from .build_data import DATA, fetch, mercator
from .gbif import API, BASIS, LICENCES

SCHEMA = """
CREATE TABLE IF NOT EXISTS exports(key TEXT PRIMARY KEY, doi TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS covered(genus TEXT PRIMARY KEY, export TEXT);
CREATE TABLE IF NOT EXISTS cells(genus TEXT, species TEXT, country TEXT, lon REAL, lat REAL, mx REAL, my REAL, n INTEGER);
CREATE TABLE IF NOT EXISTS credits(genus TEXT, country TEXT, dataset TEXT, licence TEXT, n INTEGER);
CREATE TABLE IF NOT EXISTS datasets(key TEXT PRIMARY KEY, title TEXT, doi TEXT);
CREATE INDEX IF NOT EXISTS cells_place ON cells(genus, mx, my, species, country, n);
CREATE INDEX IF NOT EXISTS cells_country ON cells(genus, country, species, n, lon, lat);
CREATE INDEX IF NOT EXISTS credits_genus ON credits(genus, country);
"""
CELL = re.compile(r"1kmE(\d+)N(\d+)$")


def usable(row):
    """Trees that were found (not looked for and missed), wild, well located, and free for commercial use."""
    return (
        row["license"] in LICENCES
        and row["basisofrecord"] in BASIS
        and row["occurrencestatus"] in ("DETECTED", "PRESENT")
        and row["hasgeospatialissues"] == "false"
        and CELL.match(row["eeacellcode"]) is not None
    )


def read_rows(path):
    with zipfile.ZipFile(path) as z:
        text = io.TextIOWrapper(z.open(z.namelist()[0]), encoding="utf-8", newline="")
        yield from csv.DictReader(text, delimiter="\t", quoting=csv.QUOTE_NONE)


def summarise(rows):
    """Counts per 1 km cell and per dataset. Records named only to genus have species ''."""
    cells, credits, genera, skipped = Counter(), Counter(), set(), 0
    for r in rows:
        n = int(r["records"])
        if not usable(r):
            skipped += n
            continue
        genus = r.get("genus") or r["species"].partition(" ")[0]
        genera.add(genus)
        cells[genus, r["species"], r["countrycode"], r["eeacellcode"]] += n
        credits[genus, r["countrycode"], r["datasetkey"], r["license"]] += n
    genera.discard("")
    if any(k[0] == "" for k in cells):
        # The export has no genus column; that is only unambiguous when it holds a single genus.
        if len(genera) != 1:
            raise SystemExit("This export holds several genera, so its query must also select `genus`.")
        only = next(iter(genera))
        for counter in (cells, credits):
            for key in [k for k in counter if k[0] == ""]:
                counter[(only, *key[1:])] += counter.pop(key)
    return cells, credits, genera, skipped


def locate(codes):
    """Centre of each grid cell as (lon, lat)."""
    codes = list(codes)
    en = [CELL.match(c).groups() for c in codes]
    to_wgs84 = Transformer.from_crs(3035, 4326, always_xy=True)
    lons, lats = to_wgs84.transform([int(e) * 1000 + 500 for e, _ in en], [int(n) * 1000 + 500 for _, n in en])
    return dict(zip(codes, zip(lons, lats)))


def load(db, key, doi, created, rows, datasets):
    cells, credits, genera, skipped = summarise(rows)
    if not genera:
        raise SystemExit("The export has no usable records; nothing was changed.")
    place = locate({k[3] for k in cells})
    db.executescript(SCHEMA)
    with db:
        for g in genera:
            for table in ("covered", "cells", "credits"):
                db.execute(f"DELETE FROM {table} WHERE genus = ?", (g,))
            db.execute("INSERT INTO covered VALUES(?,?)", (g, key))
        db.execute("REPLACE INTO exports VALUES(?,?,?)", (key, doi, created))
        db.executemany(
            "INSERT INTO cells VALUES(?,?,?,?,?,?,?,?)",
            ((g, s, c, *place[code], *mercator(*place[code]), n) for (g, s, c, code), n in cells.items()))
        db.executemany("INSERT INTO credits VALUES(?,?,?,?,?)", ((*k, n) for k, n in credits.items()))
        used = {k[2] for k in credits}
        db.executemany("REPLACE INTO datasets VALUES(?,?,?)", (d for d in datasets if d[0] in used))
    db.execute("ANALYZE")
    return dict(genera=len(genera), cells=len(cells), records=sum(cells.values()), left_out=skipped, datasets=len(used))


def get_json(path):
    with urllib.request.urlopen(API + path, timeout=60) as r:
        return json.load(r)


def dataset_list(key):
    """(key, title, doi) of every dataset GBIF counted in the export."""
    out, offset = [], 0
    while True:
        page = get_json(f"occurrence/download/{key}/datasets?limit=500&offset={offset}")
        out += [(d["datasetKey"], d["datasetTitle"], d.get("datasetDOI")) for d in page["results"]]
        offset += len(page["results"])
        if page["endOfRecords"] or not page["results"]:
            return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("key", help="GBIF download key")
    key = parser.parse_args().key
    if not re.fullmatch(r"\d{7}-\d+", key):
        parser.error("a download key looks like 0026064-261214114630708")
    info = get_json(f"occurrence/download/{key}")
    if info["status"] != "SUCCEEDED":
        raise SystemExit(f"GBIF says this export is {info['status']}.")
    folder = DATA / "gbif-exports"
    folder.mkdir(parents=True, exist_ok=True)
    path = fetch(f"{API}occurrence/download/request/{key}.zip", folder / f"{key}.zip")
    db = sqlite3.connect(DATA / "records.sqlite")
    print(load(db, key, info["doi"], info["created"][:10], read_rows(path), dataset_list(key)))
    db.close()


if __name__ == "__main__":
    main()
