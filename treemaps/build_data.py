"""Build data/trees.sqlite from two open datasets.

  EU-Forest (Mauri et al. 2017, CC0)  forest-inventory tree occurrences, 1 km grid
  WCVP (Kew, CC BY)                   accepted names, synonyms, native areas, world-wide

Run:  python -m treemaps.build_data
"""

import argparse
import csv
import io
import math
import sqlite3
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pyproj import Transformer

from .store import mercator

DATA = Path(__file__).resolve().parent.parent / "data"
SOURCES = {
    "eu-forest-species.csv": "https://ndownloader.figshare.com/files/6662535",
    "wcvp.zip": "http://sftp.kew.org/pub/data-repositories/WCVP/wcvp.zip",
}

ACCEPTED = "Accepted", "Artificial Hybrid"   # the second: garden hybrids, such as the London plane
ALSO_TREES = {"Chamaerops humilis"}   # shrubs to Kew, but with a trunk where they are left to grow
# Names that Kew has for two different plants, and the one that is meant on maps and in floras. Also a palm that is a variety to Kew: other names of
# varieties lead nowhere on purpose, as people tell many of them apart, such as the wild pear, Pyrus pyraster.
MEANT = {"Prunus dulcis": "Prunus amygdalus", "Salix rubens": "Salix × fragilis", "Washingtonia robusta": "Washingtonia filifera"}

SCHEMA = """
CREATE TABLE species(id INTEGER PRIMARY KEY, genus TEXT, name TEXT, family TEXT, lifeform TEXT, is_tree INTEGER);
CREATE TABLE names(name TEXT, species_id INTEGER, accepted INTEGER);
CREATE TABLE range(species_id INTEGER, area TEXT, introduced INTEGER);
CREATE TABLE inventory(genus TEXT, species TEXT, country TEXT, lon REAL, lat REAL, mx REAL, my REAL);
"""
INDEXES = """
CREATE INDEX species_genus ON species(genus, is_tree);
CREATE INDEX names_name ON names(name);
CREATE INDEX range_species ON range(species_id, area, introduced);
CREATE INDEX range_area ON range(area, species_id);
CREATE INDEX inventory_genus ON inventory(genus, mx, my, species, country, lon, lat);
ANALYZE;
"""


def fetch(url, path):
    """Download url to path, unless it is already there."""
    if not path.exists():
        print("downloading", path.name, flush=True)
        part = path.with_suffix(path.suffix + ".part")
        browser = urllib.request.build_opener(urllib.request.HTTPCookieProcessor())   # shared files on SharePoint set a cookie, then redirect
        with browser.open(urllib.request.Request(url, headers={"User-Agent": "treemaps"}), timeout=60) as src, open(part, "wb") as dst:
            while chunk := src.read(1 << 20):
                dst.write(chunk)
            length = src.headers.get("Content-Length")
            if length and not src.headers.get("Content-Encoding") and dst.tell() != int(length):   # a broken connection ends like a whole file
                raise OSError(f"{path.name}: only {dst.tell()} of {length} bytes came")
        part.rename(path)
    return path


def download(name):
    return fetch(SOURCES[name], DATA / name)


def wcvp_rows(archive, member):
    csv.field_size_limit(10**9)
    text = io.TextIOWrapper(archive.open(member), encoding="utf-8", newline="")
    return csv.DictReader(text, delimiter="|", quoting=csv.QUOTE_NONE)


def load_wcvp(db, path):
    """Keep every species of each genus that has at least one tree, anywhere on Earth."""
    with zipfile.ZipFile(path) as z:
        accepted, synonyms, tree_genera, unsaid = {}, [], set(), []
        for r in wcvp_rows(z, "wcvp_names.csv"):
            if r["taxon_rank"] != "Species":
                continue
            r["taxon_name"] = r["taxon_name"].lstrip("×+ ")   # hybrids between genera: everyone else writes them without the sign
            if r["taxon_status"] in ACCEPTED:
                tree = "tree" in (r["lifeform_description"] or "").lower() or r["taxon_name"] in ALSO_TREES
                accepted[r["plant_name_id"]] = (r["genus"], r["taxon_name"], r["family"], r["lifeform_description"], tree)
                if r["taxon_status"] != "Accepted" and not r["lifeform_description"]:
                    unsaid.append(r["plant_name_id"])
                if tree:
                    tree_genera.add(r["genus"])
            elif r["accepted_plant_name_id"]:
                synonyms.append((r["taxon_name"], r["accepted_plant_name_id"]))
        # Kew says of few garden hybrids whether they are trees. The others are what most of their genus are.
        said = {}
        for genus, _, _, lifeform, tree in accepted.values():
            if lifeform:
                said.setdefault(genus, []).append(tree)
        for i in unsaid:
            genus, *rest = accepted[i]
            accepted[i] = genus, *rest[:-1], 2 * sum(said.get(genus, ())) >= len(said.get(genus, "-"))
        keep = {i: s for i, s in accepted.items() if s[0] in tree_genera}
        # A name that is in use for one plant, tree or not, does not lead to another that had it by mistake.
        used, by_name = {s[1] for s in accepted.values()}, {s[1]: i for i, s in keep.items()}
        synonyms = [(name, i) for name, i in synonyms if name not in used and name not in MEANT]
        synonyms += [(name, by_name[meant]) for name, meant in MEANT.items() if meant in by_name]
        db.executemany("INSERT INTO species VALUES(?,?,?,?,?,?)", ((int(i), *s) for i, s in keep.items()))
        db.executemany("INSERT INTO names VALUES(?,?,1)", ((s[1], int(i)) for i, s in keep.items()))
        db.executemany("INSERT INTO names VALUES(?,?,0)", ((n, int(i)) for n, i in synonyms if i in keep))
        db.executemany(
            "INSERT INTO range VALUES(?,?,?)",
            (
                (int(r["plant_name_id"]), r["area_code_l3"], int(r["introduced"]))
                for r in wcvp_rows(z, "wcvp_distribution.csv")
                if r["plant_name_id"] in keep and r["area_code_l3"] and r["extinct"] == "0" and r["location_doubtful"] == "0"
            ),
        )


def load_inventory(db, path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = [(float(r["X"]), float(r["Y"]), r["COUNTRY"], r["SPECIES NAME"].strip()) for r in csv.DictReader(f)]
    to_wgs84 = Transformer.from_crs(3035, 4326, always_xy=True)
    lons, lats = to_wgs84.transform([r[0] for r in rows], [r[1] for r in rows])
    db.executemany(
        "INSERT INTO inventory VALUES(?,?,?,?,?,?,?)",
        ((r[3].split()[0], r[3], r[2], lon, lat, *mercator(lon, lat)) for r, lon, lat in zip(rows, lons, lats)),
    )


def main():
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    DATA.mkdir(exist_ok=True)
    with ThreadPoolExecutor() as pool:
        inventory, wcvp = pool.map(download, SOURCES)
    tmp, final = DATA / "trees.sqlite.tmp", DATA / "trees.sqlite"
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    db.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;" + SCHEMA)
    load_inventory(db, inventory)
    load_wcvp(db, wcvp)
    db.commit()
    db.executescript(INDEXES)
    for table in ("species", "names", "range", "inventory"):
        print(f"{table:10}", db.execute(f"SELECT count(*) FROM {table}").fetchone()[0])
    db.close()
    tmp.rename(final)
    print("built", final, final.stat().st_size >> 20, "MiB")


if __name__ == "__main__":
    main()
