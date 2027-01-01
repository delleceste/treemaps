"""Load GBIF exports into data/records.sqlite, together with the EU-Forest inventory.

Run:  python -m treemaps.import_gbif DOWNLOAD_KEY [DOWNLOAD_KEY ...]      then restart the service

Queries come from export_query. Genera already loaded are replaced. The unit is a square of
0.01 degrees (about 1 km): a species counts once per square, however often it was reported,
and official inventories (see surveys.py) outrank other sightings.

Rows are sorted and grouped mostly on disk: 20 million of them take about 2 GB of memory.
"""

import argparse
import asyncio
import csv
import io
import json
import re
import shutil
import sqlite3
import urllib.request
import zipfile

from pyproj import Transformer

from . import wide
from .areas import COUNTRIES
from .build_data import DATA, fetch, mercator
from .gbif import API, BASIS, LANGUAGES, LICENCES, Gbif, GbifError
from .store import Store, marks
from .surveys import LOOKS_LIKE_SURVEY, SURVEYS

SCHEMA = """
CREATE TABLE IF NOT EXISTS exports(key TEXT PRIMARY KEY, doi TEXT, created TEXT, cyprus INTEGER);
CREATE TABLE IF NOT EXISTS covered(genus TEXT, region TEXT, export TEXT, PRIMARY KEY(genus, region));
CREATE TABLE IF NOT EXISTS credits(genus TEXT, country TEXT, dataset TEXT, licence TEXT, survey INTEGER, n INTEGER);
CREATE TABLE IF NOT EXISTS datasets(key TEXT PRIMARY KEY, title TEXT, doi TEXT);
CREATE TABLE IF NOT EXISTS common_names(species TEXT PRIMARY KEY, it TEXT, en TEXT, de TEXT, fr TEXT, es TEXT);
"""
# `accuracy`: metres within which the best-placed record of the square lies, 0 when precise or not stated.
SQUARES = """CREATE TABLE {}(genus TEXT, species TEXT, country TEXT, lon REAL, lat REAL, mx REAL, my REAL,
             surveyed INTEGER, n INTEGER, accuracy INTEGER)"""
INDEXES = """
CREATE INDEX squares_place ON squares(genus, mx, my, species, country, surveyed, n);
CREATE INDEX squares_country ON squares(genus, country, species, surveyed, n, lon, lat);
CREATE INDEX squares_spot ON squares(lat, lon, genus, species, country, surveyed, n, accuracy);
CREATE INDEX IF NOT EXISTS credits_genus ON credits(genus, country);
"""
BATCH = 50_000
EEA_CELL = re.compile(r"1kmE(\d+)N(\d+)$")
to_wgs84 = Transformer.from_crs(3035, 4326, always_xy=True)


# Middles of a country, where records known only to be "in China" were put: thousands of species on one spot, and next to none around it.
# In China the first is a checklist of mountains 1,000 km away, the others are museum and laboratory specimens. In Russia they are museum specimens
# labelled "Russian Federation", "Siberia" or nothing, on round or central points of Siberia, and 149 species, hackberries among them, in the taiga. In the United States they are 4,300 specimens of a botanic
# garden in Florida, tropical palms among them, put in Minnesota; sequences from GenBank, with seaweeds, put in Kansas; and 5,000 specimens from all over Florida.
# In Turkey: museum specimens without a locality, sequences from GenBank, and the round middle of the country for seed banks.
NOWHERE = {("CN", 35.86, 104.2), ("CN", 38.07, 104.69), ("CN", 36.52, 103.89), ("CN", 35.0, 105.0),
           ("RU", 61.95, 96.58), ("RU", 61.52, 105.32), ("RU", 60.0, 100.0), ("RU", 59.04, 98.67),
           ("US", 44.73, -93.18), ("US", 38.82, -96.33), ("US", 28.0, -82.0),
           # Canada, then the provinces, as gazetteers have them.
           ("CA", 57.55, -98.42), ("CA", 60.0, -96.0), ("CA", 56.13, -106.35), ("CA", 54.0, -72.0), ("CA", 52.94, -73.55), ("CA", 50.0, -86.0),
           ("CA", 51.25, -85.32), ("CA", 55.0, -125.0), ("CA", 53.73, -127.65), ("CA", 55.0, -115.0), ("CA", 53.93, -116.58), ("CA", 54.0, -106.0),
           ("CA", 52.94, -106.45), ("CA", 52.0, -56.0), ("CA", 53.14, -57.66), ("CA", 45.0, -63.0),
           ("TR", 39.06, 35.18), ("TR", 38.93, 35.57), ("TR", 39.0, 35.0)}
# Datasets of no standing trees: DNA in the sea water of Monterey Bay, with 19,000 records of Platycladus.
NO_TREES = {"e0b59ee7-19ae-4eb0-9217-33317fb50d47"}


# Trees that are in the records under two names. Kew has them as one species; the second is the name that GBIF uses for most of its records.
SAME = {
    "Cephalotaxus harringtonii": "Cephalotaxus harringtonia", "Cupressus arizonica": "Hesperocyparis arizonica",
    "Cupressus lusitanica": "Hesperocyparis lusitanica", "Cupressus macrocarpa": "Hesperocyparis macrocarpa",
    "Elaeagnus rhamnoides": "Hippophae rhamnoides", "Fraxinus pallisae": "Fraxinus pallisiae", "Nerium indicum": "Nerium oleander",
    "Platanus acerifolia": "Platanus hispanica", "Prunus dulcis": "Prunus amygdalus", "Sorbus aria": "Aria edulis",
    "Sorbus chamaemespilus": "Aria chamaemespilus", "Sorbus domestica": "Cormus domestica", "Sorbus graeca": "Aria graeca",
    "Sorbus intermedia": "Hedlundia intermedia", "Sorbus mougeotii": "Hedlundia mougeotii", "Sorbus torminalis": "Aria torminalis",
}
# Two limes were named Tilia begoniifolia. GBIF takes those of Crimea and the Caucasus for the Chinese one.
MISTAKEN = {("Tilia endochrysea", "RU"): "Tilia dasystyla", ("Tilia endochrysea", "UA"): "Tilia dasystyla"}
# GBIF's names of trees in genera that Kew does not have, where Kew does not know the name either. The others are found in the checklist: see use_kew_genera.
MOVED = {f"Chloromeles {s}": f"Malus {s}" for s in ("angustifolia", "coronaria", "ioensis")}


def usable(row):
    """Trees that were found (not looked for and missed), wild, well located, and free for commercial use.

    Queries made by export_query filter on all but the licence already, and leave those columns out."""
    return (
        row["license"] in LICENCES
        and row.get("basisofrecord", BASIS[0]) in BASIS
        and row.get("occurrencestatus", "DETECTED") in ("DETECTED", "PRESENT")
        and row.get("hasgeospatialissues", "false") == "false"
        and row.get("datasetkey") not in NO_TREES
        and bool(row.get("eeacellcode") or (row.get("lat") and row.get("lon") and (row["countrycode"], float(row["lat"]), float(row["lon"])) not in NOWHERE))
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


def region_of(sql):
    """The part of the world an export is about: a country outside Europe, or EUROPE."""
    found = re.search(r"AND countryCode = '(\w\w)'", sql)
    return found[1] if found else "EUROPE"


def stage(db, rows):
    """Copy the usable rows to the temporary table `staged`; returns (records kept, records left out)."""
    db.execute("CREATE TEMP TABLE staged(genus TEXT, species TEXT, country TEXT, lon REAL, lat REAL, dataset TEXT, licence TEXT, survey INTEGER, n INTEGER, accuracy INTEGER)")
    kept = left_out = 0
    for batch in batches(rows):
        # A record without a genus, in an export that has the column, is known only to its family or so.
        good = [r for r in batch if usable(r) and (r["species"] or r.get("genus") != "")]
        n = sum(int(r["records"]) for r in good)
        kept += n
        left_out += sum(int(r["records"]) for r in batch) - n
        if good:
            db.executemany("INSERT INTO staged VALUES(?,?,?,?,?,?,?,?,?,?)", (
                (r.get("genus") or r["species"].partition(" ")[0], r["species"], r["countrycode"], lon, lat,
                 r["datasetkey"], r["license"], r["datasetkey"] in SURVEYS, int(r["records"]),
                 round(float(r.get("bestuncertainty") or 0)))
                for r, (lon, lat) in zip(good, positions(good))))
    # Without a genus column, records named only to genus are clear only if there is a single genus.
    genera = [g for (g,) in db.execute("SELECT DISTINCT genus FROM staged WHERE genus != ''")]
    if db.execute("SELECT 1 FROM staged WHERE genus = '' LIMIT 1").fetchone():
        if len(genera) != 1:
            raise SystemExit("This export holds several genera, so its query must also select `genus`.")
        db.execute("UPDATE staged SET genus = ? WHERE genus = ''", genera)
    for old, new in SAME.items():   # between genera only the inventory has such names: see stage_inventory
        if old.split()[0] == new.split()[0]:
            db.execute("UPDATE staged SET species = ? WHERE species = ?", (new, old))
    for (old, country), new in MISTAKEN.items():
        db.execute("UPDATE staged SET species = ? WHERE species = ? AND country = ?", (new, old, country))
    return kept, left_out


def use_kew_genera(db, store, asked):
    """The page finds trees by Kew's genera: species that GBIF has in one unknown to Kew get Kew's name (Morella cerifera: Myrica cerifera).

    `asked`: whether the export names its genera. If so, trees that come to a genus it did not ask for are left out, as loading replaces a genus as a whole:
    these few would take the place of all the others. If not, it holds all plants, and only genera with trees are kept."""
    db.execute("CREATE TEMP TABLE trees(genus TEXT PRIMARY KEY)")
    db.executemany("INSERT INTO trees VALUES(?)", [(g,) for g, in store.rows("SELECT DISTINCT genus FROM species WHERE is_tree")])
    db.execute("CREATE TEMP TABLE had AS SELECT DISTINCT genus FROM staged")
    db.execute("CREATE TEMP TABLE moved(old TEXT PRIMARY KEY, genus TEXT, species TEXT, was TEXT)")
    for old, was in db.execute("SELECT species, min(genus) FROM staged WHERE species != '' AND genus NOT IN (SELECT genus FROM trees) GROUP BY 1").fetchall():
        if new := MOVED.get(old) or (store.resolve(old) or (0, None))[1]:
            db.execute("INSERT INTO moved VALUES(?,?,?,?)", (old, new.partition(" ")[0], new, was))
    db.execute("UPDATE staged SET (genus, species) = (SELECT genus, species FROM moved WHERE old = staged.species) WHERE species IN (SELECT old FROM moved)")
    if asked:
        alone = [g for g, in db.execute("SELECT DISTINCT genus FROM staged WHERE genus NOT IN (SELECT genus FROM had) ORDER BY 1")]
        if alone:
            print(f"left out: GBIF has some {', '.join(alone)} under another genus, and the export does not ask for both")
        db.execute("DELETE FROM staged WHERE genus NOT IN (SELECT genus FROM had) OR genus IN (SELECT was FROM moved)")
    else:
        db.execute("DELETE FROM staged WHERE genus NOT IN (SELECT genus FROM trees)")


def stage_inventory(db, store):
    """Add EU-Forest to `staged`, under the names GBIF uses for the same species. n = 0: these are not GBIF records."""
    iso = {a["inv"]: code for code, a in COUNTRIES.items() if a["inv"]}
    by_genus = {}
    for genus, species in db.execute("SELECT DISTINCT genus, species FROM staged").fetchall():
        by_genus.setdefault(genus, set()).add(species)
    for genus, names in by_genus.items():
        names.discard("")
        accepted = {}
        for name in sorted(names, key=lambda n: (n != (store.resolve(n) or (0, ""))[1], n)):  # accepted names first
            if found := store.resolve(name):
                accepted.setdefault(found[0], name)
        rename = {}
        moved = [old for old, new in SAME.items() if new.split()[0] == genus != old.split()[0]]
        for species, country, lon, lat in store.rows(
                f"SELECT species, country, lon, lat FROM inventory WHERE genus = ? OR species IN ({marks(len(moved))})", (genus, *moved)):
            if species not in rename and species in SAME:
                rename[species] = SAME[species] if SAME[species].split()[0] == genus else None   # None: comes with its other genus
            if species not in rename:
                found = store.resolve(species)
                rename[species] = species if species in names or not found else accepted.get(found[0], species)
            if rename[species]:
                db.execute("INSERT INTO staged VALUES(?,?,?,?,?,NULL,NULL,1,0,0)", (genus, rename[species], iso[country], round(lon, 2), round(lat, 2)))


def load(path, store, key, info, rows, datasets):
    """Write `path` anew with this export added, leaving the old file untouched until the end."""
    new = path.with_suffix(".new")
    new.unlink(missing_ok=True)
    if path.exists():
        shutil.copyfile(path, new)
    db = sqlite3.connect(new)
    region = region_of(info["request"]["sql"])
    # What this export replaces. Europe's holds a part of Russia: once Russia's own has a genus, that one stays and Europe's part is left out.
    mine = "genus || ' ' || country NOT IN (SELECT genus || ' ' || region FROM covered)" if region == "EUROPE" else f"country = '{region}'"
    try:
        if [name for _, name, *_ in db.execute("PRAGMA table_info(covered)")] == ["genus", "export"]:   # made when there was only Europe
            db.executescript("""ALTER TABLE covered RENAME TO before; CREATE TABLE covered(genus TEXT, region TEXT, export TEXT, PRIMARY KEY(genus, region));
                                INSERT INTO covered SELECT genus, 'EUROPE', export FROM before; DROP TABLE before;""")
        db.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA temp_store=FILE; PRAGMA cache_size=-256000; PRAGMA threads=4;" + SCHEMA)
        read = sum(stage(db, rows))
        use_kew_genera(db, store, asked=region == "EUROPE" or "genus IN" in info["request"]["sql"])
        if not db.execute("SELECT 1 FROM staged LIMIT 1").fetchone():
            raise SystemExit("The export has no usable records; nothing was changed.")
        if region == "EUROPE":
            stage_inventory(db, store)
        db.execute("CREATE TEMP TABLE loaded AS SELECT DISTINCT genus FROM staged")
        db.execute("DELETE FROM covered WHERE region = ? AND genus IN (SELECT genus FROM loaded)", (region,))
        db.execute(f"DELETE FROM staged WHERE NOT ({mine})")
        kept, = db.execute("SELECT coalesce(sum(n), 0) FROM staged").fetchone()
        db.execute(f"DELETE FROM credits WHERE {mine} AND genus IN (SELECT genus FROM loaded)")
        db.create_function("mx", 1, lambda lon: mercator(lon, 0)[0], deterministic=True)
        db.create_function("my", 1, lambda lat: mercator(0, lat)[1], deterministic=True)
        # n counts the sightings that are not from an inventory: repeated surveys add nothing.
        # The table is written anew, because indexing at the end is much faster than keeping indexes up to date.
        db.execute(SQUARES.format("fresh"))
        old = {name for _, name, *_ in db.execute("PRAGMA table_info(squares)")}
        if old:
            db.execute(f"""INSERT INTO fresh SELECT genus, species, country, lon, lat, mx, my, surveyed, n, {'accuracy' if 'accuracy' in old else 0}
                           FROM squares WHERE NOT ({mine} AND genus IN (SELECT genus FROM loaded))""")
            db.execute("DROP TABLE squares")
        db.execute("""INSERT INTO fresh SELECT genus, species, country, lon, lat, mx(lon), my(lat), max(survey), sum(n * (1 - survey)), min(accuracy)
                      FROM staged GROUP BY genus, species, country, lon, lat""")
        db.execute("ALTER TABLE fresh RENAME TO squares")
        db.execute("INSERT INTO credits SELECT genus, country, dataset, licence, survey, sum(n) FROM staged WHERE dataset IS NOT NULL GROUP BY 1,2,3,4,5")
        db.execute("INSERT INTO covered SELECT genus, ?, ? FROM loaded", (region, key))
        db.execute("REPLACE INTO exports VALUES(?,?,?,?)", (key, info["doi"], info["created"][:10], "'CY'" in info["request"]["sql"]))
        db.executemany("REPLACE INTO datasets VALUES(?,?,?)", datasets)
        db.execute("DELETE FROM datasets WHERE key NOT IN (SELECT dataset FROM credits)")
        result = dict(records=kept, left_out=read - kept)
        result["genera"], = db.execute("SELECT count(*) FROM covered WHERE export = ?", (key,)).fetchone()
        result["squares"], result["surveyed"] = db.execute(
            f"SELECT count(*), sum(surveyed) FROM squares WHERE {mine} AND species != '' AND genus IN (SELECT genus FROM covered WHERE export = ?)", (key,)).fetchone()
        result["to_review"] = [k for k, title in db.execute("SELECT key, title FROM datasets ORDER BY 2") if k not in SURVEYS and LOOKS_LIKE_SURVEY.search(title or "")]
        db.commit()
        db.executescript(INDEXES + "ANALYZE main;")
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


async def add_common_names(path, store, transport=None):
    """Fetch the common names of trees that have none yet, so that the service need not ask GBIF. Returns how many failed."""
    db = sqlite3.connect(path)
    known = {s for (s,) in db.execute("SELECT species FROM common_names")}
    names = [s for (s,) in db.execute("SELECT DISTINCT species FROM squares WHERE species != ''") if s not in known and store.is_tree(s)]
    client = Gbif(path.with_name("gbif-cache.sqlite"), transport)

    async def fetch_one(name):
        try:
            key = await client.match(name, "SPECIES")
            found = await client.common_names(key, name) if key else {}
        except GbifError:
            return None   # tried again at the next import
        return (name, *(found.get(lang) for lang in LANGUAGES))

    try:
        rows = await asyncio.gather(*map(fetch_one, names))
    finally:
        await client.close()
    db.executemany(f"INSERT INTO common_names(species, {', '.join(LANGUAGES)}) VALUES(?{',?' * len(LANGUAGES)})", filter(None, rows))
    db.commit()
    db.close()
    return rows.count(None)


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
    print("drawing the leaves of the wider zooms", flush=True)
    wide.main()
    print("fetching common names", flush=True)
    if failed := asyncio.run(add_common_names(DATA / "records.sqlite", store)):
        print(f"  GBIF did not answer for {failed} species; they will be asked again at the next import")


if __name__ == "__main__":
    main()
