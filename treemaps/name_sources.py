"""Which checklists the common names may come from: name_sources.csv, shown as a table on GitHub, where the credits link to it.

GBIF collects common names from many checklists, each under a licence of its own. Only those that allow commercial use count, like the records:
a list of those allowed, so that a new or unknown one stays out. To bring it up to date after loading a new area:

    python -m treemaps.name_sources
"""

import csv
import json
import sqlite3
import time
from collections import Counter
from pathlib import Path

import httpx

FILE = Path(__file__).with_name("name_sources.csv")
# GBIF says CC BY, but the terms of IUCN's own site do not allow commercial use.
REFUSED = {"The IUCN Red List of Threatened Species"}
ALLOWED = {"http://creativecommons.org/licenses/by/4.0/legalcode": "CC BY 4.0", "http://creativecommons.org/publicdomain/zero/1.0/legalcode": "CC0 1.0"}


def read():
    with FILE.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


OPEN = frozenset(row["checklist"] for row in read())


def main():
    from .build_data import DATA
    from .gbif import API, LANGUAGES

    names, taxa = Counter(), {}
    db = sqlite3.connect(f"file:{DATA / 'gbif-cache.sqlite'}?mode=ro", uri=True)
    for (body,) in db.execute("SELECT body FROM cache WHERE url LIKE '%/vernacularNames%'"):
        for row in json.loads(body)["results"]:
            if row.get("language") in LANGUAGES.values() and row.get("source"):
                names[row["source"]] += 1
                if row.get("sourceTaxonKey"):
                    taxa.setdefault(row["source"], row["sourceTaxonKey"])
    known = {row["checklist"]: row for row in read()}
    with httpx.Client(base_url=API, timeout=30) as client:
        for source in sorted(names.keys() - known.keys() - REFUSED):
            if source not in taxa:
                print(f"left out, as GBIF does not say which checklist it is: {source}")
                continue
            key = client.get(f"species/{taxa[source]}").raise_for_status().json()["datasetKey"]
            licence = client.get(f"dataset/{key}").raise_for_status().json().get("license")
            if licence in ALLOWED:
                known[source] = dict(checklist=source, licence=ALLOWED[licence], page=f"https://www.gbif.org/dataset/{key}")
            else:
                print(f"left out, {names[source]} names, {licence}: {source}")
            time.sleep(0.3)
    with FILE.open("w", encoding="utf-8", newline="") as f:
        out = csv.DictWriter(f, ["checklist", "licence", "page"], lineterminator="\n")
        out.writeheader()
        out.writerows(known[source] for source in sorted(known))
    print(f"{len(known)} checklists in {FILE}")


if __name__ == "__main__":
    main()
