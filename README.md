# Treemaps

Pick a tree **genus** and an area: every species of the genus appears on one map, each in its own colour,
with observations (GBIF) next to forest-inventory plots (EU-Forest) and a check against Kew's plant checklist.

It covers Europe, country by country, and opens on *Quercus* in Italy. It is a web service with a JSON API
and a mobile-friendly page that uses it, so an Android app can use either.

## Run

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m treemaps.build_data        # downloads 120 MB, builds data/trees.sqlite (130 MB)
.venv/bin/uvicorn treemaps.app:app --port 8000 # http://localhost:8000
.venv/bin/python -m pytest -q
```

*Quercus* comes from our own copy of the GBIF records (squares of about 1 km, no live requests); other genera are read live.
To load an export, then restart the service:

```sh
.venv/bin/python -m treemaps.import_gbif 0026064-261214114630708
```

To make a new export, log in at <https://www.gbif.org/occurrence/download/sql>, submit `docs/gbif-export/europe.sql` (all 228 tree genera
of Europe), and use the download key from GBIF's email. `python -m treemaps.export_query WORLD some-folder` writes the six queries for the
whole planet. Loading a genus again replaces it.

To open it from a phone on the same network, add `--host 0.0.0.0` and browse to this computer's address.
The "find me" button needs HTTPS there, because browsers allow location only on HTTPS or localhost.

A page can be linked directly: `/?genus=Pinus&area=EUROPE`.

## API

Interactive documentation is at `/docs`, the OpenAPI schema (for generating a Kotlin client) at `/openapi.json`.

| Endpoint | Returns |
|---|---|
| `GET /api/v1/areas` | Europe and its countries, with bounding boxes |
| `GET /api/v1/genera?area=IT` | tree genera in the area, with Italian and English names |
| `GET /api/v1/genera/{genus}/species?area=IT&bbox=w,s,e,n&lang=it` | species with counts, status, common names, and tile URLs |
| `GET /api/v1/genera/{genus}/sources?area=IT` | every dataset to credit, for genera in our own copy |
| `GET /api/v1/records/{z}/{x}/{y}.mvt?genus=Quercus&area=IT` | our own copy as vector tiles |
| `GET /api/v1/near?genus=Quercus&lat=45.65&lon=13.78&radius_km=5` | species recorded around a point |
| `GET /api/v1/inventory/{z}/{x}/{y}.mvt?genus=Quercus&area=IT` | forest plots as vector tiles |

**Android:** the quickest app is a WebView (or Trusted Web Activity) on the page. A native one would use MapLibre Native with
the same vector tiles. When `source` is `own`, `layers.squares` holds every species in one tile (properties `species`, `kind`, `total`).
When it is `live`, `layers.records` needs `{key}` replaced with each of a species' `gbif_keys`, and `layers.inventory` holds the plots.

## Data

| Source | Used for | Licence |
|---|---|---|
| [GBIF](https://www.gbif.org) | observations: our own copy for *Quercus* ([export of 30 December 2026](https://doi.org/10.15468/dl.agwxbs)), live for the rest | only CC0 and CC BY records are used |
| [EU-Forest](https://doi.org/10.1038/sdata.2016.123) | 588,983 inventory records on a 1 km grid | CC0 |
| [WCVP](https://doi.org/10.34885/egs6-cp24) v16, Kew | accepted names, synonyms, native areas, world-wide | CC BY |
| [OpenFreeMap](https://openfreemap.org) | background map | OpenStreetMap, ODbL |

### Which source is trusted

Sources overlap: GBIF also contains national forest inventories, some of them several times (Portugal's four editions hold 408,182 oak records
in only 36,577 species-squares). So in our own copy:

- A species counts **once per square** of 0.01 degrees (about 1 km), however often it was reported. Counts are places, not trees or reports.
- **Official forest inventories outrank everything else**: EU-Forest, and the GBIF datasets listed in `treemaps/surveys.py`. A square with an
  inventory is drawn as surveyed (a ring); other sightings there add nothing, and show only when the surveys are switched off.
- A different species in the same square is not a conflict: a square kilometre can hold several.

`import_gbif` prints datasets that look like inventories but are not listed yet. Check each one before adding it. Compilations that mix an inventory
with other sources stay with the sightings, such as Andalusia's REDIAM flora, which alone holds 40% of the European oak records.

What to keep in mind when reading the map:

- Observations show where people *looked*. In Italy, 61,000 of 72,000 oak records come from one project, Wikiplantbase #Italia.
  An empty area is not an absence.
- EU-Forest dates from 2017, covers forests only, and is uneven: 21,177 records in Italy, 117 in Greece, none in Serbia or Ukraine.
- WCVP areas are botanical: all of former Yugoslavia is one unit, and so are the Baltic States. The API says so in `checklist_note`.
- GBIF, WCVP and EU-Forest disagree on names. Synonyms are joined through WCVP; ambiguous ones are left as "unknown", not guessed.
- Records that are not CC0 or CC BY are left out, so that the data allows commercial use. This removes 16% of the oak records in
  Italy and in Europe, including most of iNaturalist (its observers choose their own licence), and more for some species (*Q. robur* in Italy: 2,042 → 669).
- GBIF also holds records of trees looked for and *not* found. They are left out (about 11,000 for oaks in Europe).
- For genera read live, the licence filter works only on GBIF's `adhoc` tiles, which group points into cells: about 28×20 km up to zoom 6,
  4×5 km up to zoom 9, about 1 km after that. **Do not switch to the finer `density` tiles: they ignore the filter without an error.**

[GBIF's terms](https://www.gbif.org/terms) (read 30 December 2026) allow any use of CC0 and CC BY records; CC BY requires crediting the
sources in the way each publisher specifies. They leave "commercial" undefined for CC BY-NC and note that some would count even a
site with advertisements, which is why those records are left out altogether.

The [data user agreement](https://www.gbif.org/terms/data-user) (version of 15 September 2026) adds three duties:

- **Credit every publisher publicly**, by DOI where appropriate. Data read from the live search API gets no DOI, so each dataset must be
  identified and credited. The app lists them for genera in our own copy; for the others it only links to GBIF's search page, which is not enough
  for a public release.
- **Keep the owner's identifier with the data** when passing it on: exports must include `datasetKey`.
- **Do not disturb GBIF's service** through the API. The cache and the limit of 4 parallel requests are there for that.

Before publishing: bring every genus into our own copy, so that all contributing datasets are listed.
Before charging: replace the live service with our own export (step 4 in the estimate), and check the licences of the common names, which GBIF collects from many checklists.

GBIF limits request rates, so its answers are cached in `data/gbif-cache.sqlite` (counts for a day, names for 90 days).

## Scaling to every tree on the planet

See [docs/ESTIMATE.md](docs/ESTIMATE.md).
