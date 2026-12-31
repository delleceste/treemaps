"""Write the SQL queries that ask GBIF for our own copy of the tree records.

Run:  python -m treemaps.export_query EUROPE docs/gbif-export     (or CN, or WORLD)

GBIF accepts 12,000 characters per query, so a long list of genera becomes several files.
Submit each one at https://www.gbif.org/occurrence/download/sql, then load it with import_gbif.
"""

import argparse
from pathlib import Path

from .areas import AREAS, ELSEWHERE
from .build_data import DATA
from .gbif import BASIS, LICENCES
from .store import Store, marks

LIMIT = 11_500
# GBIF puts Cyprus in Asia; import_gbif looks for 'CY' in the query to know that it is included.
REGIONS = {"EUROPE": "\n  AND (continent = 'EUROPE' OR countryCode = 'CY')", "WORLD": "",
           **{code: f"\n  AND countryCode = '{code}'" for code in ELSEWHERE}}

# Trees planted everywhere for which the checklist, as for many garden hybrids, names no country: the Leyland cypress.
ALSO = {"EUROPE": ["Hesperotropsis"]}


def quoted(values):
    return ", ".join(f"'{v}'" for v in values)


def query(genera, region):
    """Records per species, dataset and 0.01 degree cell (about 1 km), with the filters of the live service.
    Without `genera`, all plants: import_gbif then keeps the genera with trees."""
    return f"""SELECT
  genus,
  species,
  countryCode,
  datasetKey,
  license,
  ROUND(decimalLatitude, 2) AS lat,
  ROUND(decimalLongitude, 2) AS lon,
  COUNT(*) AS records,
  MAX("year") AS lastYear,
  MIN(coordinateUncertaintyInMeters) AS bestUncertainty
FROM occurrence
WHERE kingdom = 'Plantae'{REGIONS[region]}
  AND hasCoordinate = TRUE
  AND hasGeospatialIssues = FALSE
  AND occurrenceStatus = 'DETECTED'
  AND license IN ({quoted(LICENCES)})
  AND basisOfRecord IN ({quoted(BASIS)}){f"""
  AND genus IN ({quoted(genera)})""" if genera else ""}
GROUP BY genus, species, countryCode, datasetKey, license,
  ROUND(decimalLatitude, 2), ROUND(decimalLongitude, 2)
"""


def queries(genera, region):
    """As few queries as fit GBIF's length limit."""
    out, batch = [], []
    for genus in genera:
        if batch and len(query([*batch, genus], region)) > LIMIT:
            out.append(query(batch, region))
            batch = []
        batch.append(genus)
    return out + [query(batch, region)] if batch else out


def tree_genera(store, region):
    if region == "WORLD":
        return [r[0] for r in store.rows("SELECT DISTINCT genus FROM species WHERE is_tree ORDER BY 1")]
    l3 = AREAS[region]["l3"]
    return sorted({*ALSO.get(region, ()), *(r[0] for r in store.rows(
        f"SELECT DISTINCT genus FROM species JOIN range ON species_id = id WHERE is_tree AND area IN ({marks(len(l3))}) ", l3))})


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("region", choices=REGIONS)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    genera = tree_genera(Store(DATA / "trees.sqlite"), args.region)
    # China has more tree genera than fit in one query, but few enough open records to ask for all plants at once.
    parts = [query([], args.region)] if args.region in ELSEWHERE else queries(genera, args.region)
    args.folder.mkdir(parents=True, exist_ok=True)
    for i, sql in enumerate(parts, 1):
        path = args.folder / f"{args.region.lower()}{f'-{i}' if len(parts) > 1 else ''}.sql"
        path.write_text(sql)
        print(path, len(sql), "characters")
    print(len(genera), "genera")


if __name__ == "__main__":
    main()
