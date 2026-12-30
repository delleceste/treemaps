# Covering all tree species, everywhere

Measured on 30 December 2026 unless marked as an estimate.

## Size of the problem

| | Italy | Europe | World |
|---|---:|---:|---:|
| Native tree species (WCVP, life form includes "tree") | 208 | 653 | 58,155 |
| Genera with tree species | 147 ¹ | | 4,096 |
| Georeferenced GBIF records in those genera | | | ≤ 149.9 million ² |
| Forest-inventory records (EU-Forest) | 21,177 | 588,983 | none |

¹ Includes introduced trees. ² An upper bound: it also counts the shrubs and herbs of those genera, and records with a non-commercial licence, which the app leaves out.

The limit is knowledge, not computing. In a random sample of 246 tree species from the whole world:

| GBIF records with coordinates | Share of species |
|---|---:|
| none | 9% |
| fewer than 20 | 43% |
| 100 or more | 35% |
| 1,000 or more | 8% |

The median is 30 records. These counts also include non-commercial records, so what the app can use is somewhat less. So about two species in five have too few points for a meaningful distribution map,
whatever software is used. For those, only the native region from the checklist can be shown.

## What is already global

- The database already holds names, synonyms and native regions for every tree genus on Earth.
- GBIF counts and tiles are global and need no hosting.
- Only `areas.py` (the list of countries), the common names and EU-Forest are European.

## Measured on the first export (*Quercus*, Europe)

One request to GBIF took 11 minutes and gave a 16 MB file. After filtering it holds 4,542,543 records in 684,214 squares
(species × 1 km × country) from 4,303 datasets. With EU-Forest it loads in 13 seconds, using 163 MB of memory and 138 MB on disk.
Most of the work is done on disk, so memory use stays limited.

The second export, all tree genera of Europe, took GBIF 14 minutes and is a 312 MB file. It holds 50,585,597 records in 16,785,063 squares
of 225 genera, from 6,690 datasets. It loads in about 4 minutes, using 1.9 GB of memory and 4.4 GB on disk. At the same ratio,
150 million records would take about 13 GB.
A GBIF query may have 12,000 characters, so the 228 tree genera of Europe fit in one request and the 4,096 of the world in about six.
The 0.01 degree grid is the same everywhere, so Europe does not have to be redone.

## Steps (estimates)

Effort is for one developer; it is a judgement, not a measurement.

| Step | Result | Effort | Hosting |
|---|---|---|---|
| 1. Europe | this version | done | any small server, under 1 GB of disk |
| 2. World, same method | all countries in `areas.py`, search over 4,096 genera, native regions drawn as shaded polygons | 1–2 weeks | the same |
| 3. More inventories | USA (FIA), then Canada, Australia, Brazil and others, one importer each | 1–2 weeks per country | tens of GB |
| 4. Own copy of the GBIF tree records | 1 km detail at every zoom; filters by date and quality; duplicates removed; no dependence on GBIF's limits | 1–3 weeks (done for Europe) | about 5–20 GB |
| 5. Modelled ranges | probability maps from climate and soil for the roughly 20,000 species with at least 100 records | 3–6 months, and a botanist to check them | a large machine for days to weeks |

Steps 1 and 2 give nearly all of the breadth. Step 5 is a research project, and the first one whose maps could be *wrong* rather than just incomplete.
