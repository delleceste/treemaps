"""Load GBIF exports into data/records.sqlite, together with the EU-Forest inventory.

Run:  python -m treemaps.import_gbif DOWNLOAD_KEY [DOWNLOAD_KEY ...]      then restart the service

Queries come from export_query. Genera already loaded are replaced. The unit is a square of
0.01 degrees (about 1 km): a species counts once per square, however often it was reported,
and official inventories (see surveys.py) outrank other sightings.

Rows are sorted and grouped on disk, so memory use does not grow with the export.
"""

import argparse
import csv
import io
import json
import re
import shutil
import sqlite3
import urllib.request
import zipfile

from pyproj import Transformer

from .areas import COUNTRIES
from .build_data import DATA, fetch, mercator
from .gbif import API, BASIS, LICENCES
from .store import Store
from .surveys import LOOKS_LIKE_SURVEY, SURVEYS

SCHEMA = """
CREATE TABLE IF NOT EXISTS exports(key TEXT PRIMARY KEY, doi TEXT, created TEXT, cyprus INTEGER);
CREATE TABLE IF NOT EXISTS covered(genus TEXT PRIMARY KEY, export TEXT);
CREATE TABLE IF NOT EXISTS squares(genus TEXT, species TEXT, country TEXT, lon REAL, lat REAL, mx REAL, my REAL, surveyed INTEGER, n INTEGER);
CREATE TABLE IF NOT EXISTS credits(genus TEXT, country TEXT, dataset TEXT, licence TEXT, survey INTEGER, n INTEGER);
CREATE TABLE IF NOT EXISTS datasets(key TEXT PRIMARY KEY, title TEXT, doi TEXT);
CREATE INDEX IF NOT EXISTS squares_place ON squares(genus, mx, my, species, country, surveyed, n);
CREATE INDEX IF NOT EXISTS squares_country ON squares(genus, country, species, surveyed, n, lon, lat);
CREATE INDEX IF NOT EXISTS credits_genus ON credits(genus, country);
"""
BATCH = 50_000
EEA_CELL = re.compile(r"1kmE(\d+)N(\d+)$")
to_wgs84 = Transformer.from_crs(3035, 4326, always_xy=True)


def usable(row):
    """Trees that were found (not looked for and missed), wild, well located, and free for commercial use.

    Queries made by export_query filter on all but the licence already, and leave those columns out."""
    return (
        row["license"] in LICENCES
        and row.get("basisofrecord", BASIS[0]) in BASIS
        and row.get("occurrencestatus", "DETECTED") in ("DETECTED", "PRESENT")
        and row.get("hasgeospatialissues", "false") == "false"
        and bool(row.get("eeacellcode") or (row.get("lat") and row.get("lon")))
    )


def read_rows(path):
    with zipfile.ZipFile(path) as z:
        text = io.TextIOWrapper(z.open(z.namelist()[0]), encoding="utf-8", newline="")
        yield from csv.DictReader(text, delimiter="\t", quoting=csv.QUOTE_NONE)


def positions(rows):
    """(lon, lat) of each row, on the 0.01 degree grid. The first export used the European 1 km grid."""
    if "lat" in rows[0]:
        return [(round(float(r["lon"]), 2), round(float(r["lat"]), 2)) for r in rows]
    en = [EEA_CELL.match(r["eeacellcode"]).groups() for r in rows]
    lons, lats = to_wgs84.transform([int(e) * 1000 + 500 for e, _ in en], [int(n) * 1000 + 500 for _, n in en])
    return [(round(x, 2), round(y, 2)) for x, y in zip(lons, lats)]


def batches(items, size=BATCH):
    batch = []
    for item in items:
        batch.append(item)
        if len(batch) == size:
            yield batch
            batch = []
    if batch:
        yield batch


def stage(db, rows):
    """Copy the usable rows to the temporary table `staged`; returns (records kept, records left out)."""
    db.execute("CREATE TEMP TABLE staged(genus TEXT, species TEXT, country TEXT, lon REAL, lat REAL, dataset TEXT, licence TEXT, survey INTEGER, n INTEGER)")
    kept = left_out = 0
    for batch in batches(rows):
        good = [r for r in batch if usable(r)]
        n = sum(int(r["records"]) for r in good)
        kept += n
        left_out += sum(int(r["records"]) for r in batch) - n
        if good:
            db.executemany("INSERT INTO staged VALUES(?,?,?,?,?,?,?,?,?)", (
                (r.get("genus") or r["species"].partition(" ")[0], r["species"], r["countrycode"], lon, lat,
                 r["datasetkey"], r["license"], r["datasetkey"] in SURVEYS, int(r["records"]))
                for r, (lon, lat) in zip(good, positions(good))))
    # Without a genus column, records named only to genus are clear only if there is a single genus.
    genera = [g for (g,) in db.execute("SELECT DISTINCT genus FROM staged WHERE genus != ''")]
    if db.execute("SELECT 1 FROM staged WHERE genus = '' LIMIT 1").fetchone():
        if len(genera) != 1:
            raise SystemExit("This export holds several genera, so its query must also select `genus`.")
        db.execute("UPDATE staged SET genus = ? WHERE genus = ''", genera)
    return kept, left_out


def stage_inventory(db, store):
    """Add EU-Forest to `staged`, under the names GBIF uses for the same species. n = 0: these are not GBIF records."""
    iso = {a["inv"]: code for code, a in COUNTRIES.items() if a["inv"]}
    for (genus,) in db.execute("SELECT DISTINCT genus FROM staged").fetchall():
        names = {s for (s,) in db.execute("SELECT DISTINCT species FROM staged WHERE genus = ? AND species != ''", (genus,))}
        accepted = {}
        for name in sorted(names, key=lambda n: (n != (store.resolve(n) or (0, ""))[1], n)):  # accepted names first
            if found := store.resolve(name):
                accepted.setdefault(found[0], name)
        rename = {}
        for species, country, lon, lat in store.rows("SELECT species, country, lon, lat FROM inventory WHERE genus = ?", (genus,)):
            if species not in rename:
                found = store.resolve(species)
                rename[species] = species if species in names or not found else accepted.get(found[0], species)
            db.execute("INSERT INTO staged VALUES(?,?,?,?,?,NULL,NULL,1,0)", (genus, rename[species], iso[country], round(lon, 2), round(lat, 2)))


def load(path, store, key, info, rows, datasets):
    """Write `path` anew with this export added, leaving the old file untouched until the end."""
    new = path.with_suffix(".new")
    new.unlink(missing_ok=True)
    if path.exists():
        shutil.copyfile(path, new)
    db = sqlite3.connect(new)
    try:
        db.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA temp_store=FILE;" + SCHEMA)
        kept, left_out = stage(db, rows)
        if not kept:
            raise SystemExit("The export has no usable records; nothing was changed.")
        stage_inventory(db, store)
        for table in ("covered", "squares", "credits"):
            db.execute(f"DELETE FROM {table} WHERE genus IN (SELECT DISTINCT genus FROM staged)")
        db.create_function("mx", 1, lambda lon: mercator(lon, 0)[0], deterministic=True)
        db.create_function("my", 1, lambda lat: mercator(0, lat)[1], deterministic=True)
        # n counts the sightings that are not from an inventory: repeated surveys add nothing.
        db.execute("""INSERT INTO squares SELECT genus, species, country, lon, lat, mx(lon), my(lat), max(survey), sum(n * (1 - survey))
                      FROM staged GROUP BY genus, species, country, lon, lat""")
        db.execute("INSERT INTO credits SELECT genus, country, dataset, licence, survey, sum(n) FROM staged WHERE dataset IS NOT NULL GROUP BY 1,2,3,4,5")
        db.execute("INSERT INTO covered SELECT DISTINCT genus, ? FROM staged", (key,))
        db.execute("REPLACE INTO exports VALUES(?,?,?,?)", (key, info["doi"], info["created"][:10], "'CY'" in info["request"]["sql"]))
        db.executemany("REPLACE INTO datasets VALUES(?,?,?)", datasets)
        db.execute("DELETE FROM datasets WHERE key NOT IN (SELECT dataset FROM credits)")
        result = dict(records=kept, left_out=left_out)
        result["genera"], = db.execute("SELECT count(*) FROM covered WHERE export = ?", (key,)).fetchone()
        result["squares"], result["surveyed"] = db.execute(
            "SELECT count(*), sum(surveyed) FROM squares WHERE species != '' AND genus IN (SELECT genus FROM covered WHERE export = ?)", (key,)).fetchone()
        result["to_review"] = [k for k, title in db.execute("SELECT key, title FROM datasets ORDER BY 2") if k not in SURVEYS and LOOKS_LIKE_SURVEY.search(title or "")]
        db.execute("ANALYZE main")
        db.commit()
        db.close()
        new.rename(path)
        return result
    finally:
        db.close()
        new.unlink(missing_ok=True)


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
    parser.add_argument("keys", nargs="+", metavar="KEY", help="GBIF download key")
    keys = parser.parse_args().keys
    for key in keys:
        if not re.fullmatch(r"\d{7}-\d+", key):
            parser.error("a download key looks like 0026064-261214114630708")
    folder = DATA / "gbif-exports"
    folder.mkdir(parents=True, exist_ok=True)
    store = Store(DATA / "trees.sqlite")
    for key in keys:
        info = get_json(f"occurrence/download/{key}")
        if info["status"] != "SUCCEEDED":
            raise SystemExit(f"GBIF says export {key} is {info['status']}.")
        path = fetch(f"{API}occurrence/download/request/{key}.zip", folder / f"{key}.zip")
        result = load(DATA / "records.sqlite", store, key, info, read_rows(path), dataset_list(key))
        review = result.pop("to_review")
        print(key, result)
        for dataset in review:
            print(f"  is this a forest inventory? https://www.gbif.org/dataset/{dataset}  (if so, add it to surveys.py and load again)")


if __name__ == "__main__":
    main()
