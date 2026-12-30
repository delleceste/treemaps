# Getting the trees of a country

What to do when asked to "get the trees for" a country. Written for Claude, or anyone else, starting without earlier context.
Read it to the end first, then update the table of countries at the bottom when done.

## What a country can have

| Layer | Where it comes from | Europe | Elsewhere |
|---|---|---|---|
| Observations: dots, "Trees here", leaves | our own copy of GBIF, `data/records.sqlite` | loaded for every country | step 1 |
| Forest inventory: rings | EU-Forest, and inventories inside GBIF (`treemaps/surveys.py`) | loaded | rarely available |
| Native, introduced, not listed | Kew's checklist, `data/trees.sqlite` | loaded | loaded for the whole world |
| **Woods: pale areas with their main trees** | official forest maps, `data/woods.sqlite` | step 2, country by country | step 2 |
| Leaf shapes | `treemaps/leaves.py` | loaded | step 3 |

So for a European country the work is usually step 2 only.

## Rules

1. **Terms first.** Read the licence on the publisher's own page before downloading much. Load only data that may be reused commercially
   with credit: CC0, CC BY, IODL 2.0, Licence Ouverte, or a public body's written terms that say as much. Not "NC", not "ND", not "no licence found":
   put those in the table below and let the user decide.
2. **Credits and terms are always on the page.** Whenever an area is on the map, the bottom of the panel names its sources, and below the list come the
   full credits, the terms **quoted word for word in their own language**, and what Treemaps changed. See step 4. Quote the terms in the reply to the user too.
3. **Do not get around checks for humans** (captcha, ALTCHA, registration, national login). Ask the user to download those files, and say which.
4. **The most authoritative source wins**, and no place counts twice. Official maps before research maps, research maps before guesses.
5. List a tree for a wood only if the source states it. "Deciduous oaks" is no species. Shrubland, bare and burnt land are not woods.
6. Send nothing about the user or the project to other services: a plain client name, no email address.
7. Downloaded files are untrusted: a new empty folder for each, never run code from there.

## Step 1. Observations, for a country outside Europe

1. Add the country to `ELSEWHERE` in `treemaps/areas.py`: name, the level-3 codes of the checklist (`treemaps/regions.json` has their names), bounding box.
   The page then shows it at once, read live from GBIF.
2. `python -m treemaps.export_query XX docs/gbif-export` writes the query. For a country with many more records than China (1.7 million plants), ask by
   tree genera as for Europe: see `queries` in that file.
3. **Only the user can submit it**, as GBIF wants a login: <https://www.gbif.org/occurrence/download/sql>. Show the query in the chat. The answer needed is the key,
   like `0026188-261214114630708`. The state of a download can be read without a login: `https://api.gbif.org/v1/occurrence/download/KEY`.
4. `python -m treemaps.import_gbif KEY`. It replaces only that country's records. Look at the datasets it prints as possible inventories.
5. Check how well records are placed: list the squares with most species, and how many species lie around each. Herbarium specimens may be piled on the middle
   of a county, which has to be said. Thousands of species with nothing around them on the middle of the country are no place at all: add that point to `NOWHERE`
   in `treemaps/import_gbif.py` and load again.

## Step 2. Woods from official forest maps

1. **Search**: the national forest service, the national geoportal and INSPIRE catalogue, the open-data portal, then regions if the country leaves forests to
   them. Wanted: polygons of today's woods with their species or forest type. Potential vegetation, or only "broadleaved / conifer", is of no use.
   Maps made from satellite images may do if nothing official exists. They are rasters, which the importer cannot read yet.
2. **Look at a sample** before anything large: one province, its fields, how many areas, how many of them name a species.
3. **Describe it** as a `Source` in `treemaps/woods_sources.py`: a new `number`, `area` (country code), `region`, `credit` ending in the licence in brackets, `page`,
   `files`, `epsg`, `grid`, `read` and `trees`. Species names must be those GBIF uses. The importer reads shapefiles in zips and 7z archives, and GeoPackages, plain
   or in a zip; `query` joins the tables of a GeoPackage where the species are in one of their own. `by_hand` marks files behind a login.
4. **Load** with `python -m treemaps.import_woods NAME`. Other maps in the file stay. Give the number of woods, and the share of the wooded area with a species.
   For a large country load into a copy of `data/woods.sqlite` first. France took 11 minutes.
5. **Check**: areas against the official hectares, random points against the original outlines, no gap or doubling at borders, tiles not much over 150 kB zipped (41 of Spain are, up to 354 kB: leaving out the smallest woods would hide up to a third of the area).
6. Update the texts that say where woods are mapped: "Pale areas" in `web/index.html`, and "Woods" and the sources table in `README.md`.

## Step 3. Leaves

Find the genera of the country without a shape (`GENERA` in `treemaps/leaves.py`), commonest first. Draw them in `treemaps/leaf_shapes.py`, or give them the shape
of a genus with similar leaves (`ELSEWHERE` there, as done for China: a genus without any is drawn as a plain oval leaf), then run `python -m treemaps.leaves`.

## Step 4. Credits and terms

`treemaps/licences.py` holds the quoted terms. A source whose licence is not there makes the tests fail, on purpose. For a new one:

1. Copy the sentences that set the conditions from the publisher's page, exactly, with the address and the language.
2. Give what was changed ("outlines simplified, ..."): CC BY asks for it.
3. Open the page for that country and check that the line at the bottom of the panel, the credits and the quote are there, on a phone's width too.

## Step 5. Test and publish

- Work in a git worktree with a link to `data/`, and serve it on another port. The main folder's `web/` is live the moment it changes.
- Run `python -m pytest -q`, and look at the page in a real browser at phone and desktop width: the genus map, "Trees here", a leaf's card, the credits.
- Commit, merge into `main`, push. Do not commit `data/`. Then restart the service, as Python changes and new data need it:

```sh
kill $(cat data/service.pid)
/usr/sbin/daemon -p data/service.pid -o data/service.log .venv/bin/uvicorn treemaps.app:app --host 0.0.0.0 --port 8000
```

- Tell the user, in a table: source, year, licence, what was loaded, what was not and why. Quote the terms.

## Countries so far (30 December 2026)

| Country | Observations | Woods |
|---|---|---|
| Italy | loaded | 8 regions loaded, see `woods_sources.py`. Two doubts to settle before a public release: a 2006 file inside Veneto's download forbids passing it on, though the Region's page says IODL 2.0; for Emilia-Romagna only the site's general notes say CC BY 4.0. Missing: Alto Adige (potential vegetation only), Valle d'Aosta (CC BY 4.0, but needs SPID: ask the user), Abruzzo (reportedly non-commercial), Puglia, Basilicata, Sicilia (no licence stated), Toscana (coarse, conflicting licences), Sardegna (partial), Marche, Umbria, Molise, Campania, Calabria (nothing found in a brief search) |
| China | loaded: 774,897 records of 1,050 genera, key `0026638-261214114630708`. Mostly specimens, piled on the middles of counties and mountains; 208 genera given leaves | no open map found in a first search |
| France | loaded | loaded, 1,679,640 woods. See below |
| Spain | loaded | loaded, 911,270 woods. See below |
| Slovenia | loaded | Doubtful. See below |
| Czechia | loaded | open map found and described, not loaded: **the user has to download 14 files, which needs an account**. See below |
| Canada | in the list of areas, read live from GBIF until the user submits `docs/gbif-export/ca.sql`; leaves done | Québec described and tried on three of 60 sheets, not loaded yet. See below |
| United States, Mexico | not added yet; one query for each country, for the user to submit | looked at, nothing loaded. See below |
| Other European countries | loaded | not looked at yet |

### France: BD Forêt V2, IGN

- Loaded with `python -m treemaps.import_woods france`: 96 files, one per department, 2.9 GB. Licence Ouverte 2.0, stated on
  <https://www.data.gouv.fr/datasets/bd-foret-r> and in each file's `LISEZ-MOI.pdf`; quoted in `treemaps/licences.py`.
- Python's default client name gets a 403, so `build_data.fetch` names itself.
- Only stands called pure name a tree: 19% of the mapped wooded area (177,282 woods, 3.4 million hectares). Mixed woods, "chênes décidus", "sapin ou épicéa" and poplar plantations name no species and
  get none. Names of two species count where only one of them makes woods in that department: see `trees_france`.
- Checked: hectares by type against the official table inside each department's archive: within 0.3% in nine departments, within 5% in the Ardèche. Twelve known places. Larch across
  the border with Piemonte: no gap, no doubling.
- A version 3 was in beta test in June 2026 (see data.gouv.fr): worth a look later.

### Spain: Mapa Forestal de España 1:25,000 (MFE25), MITECO

- Loaded with `python -m treemaps.import_woods spain`, from the ministry's public map service (WFS), listed on <https://iepnb.gob.es/recursos/servicios-interoperables>:
  191 pages of 5,000 areas. One request at a time with a pause; it takes about 45 minutes. The files on MITECO's download pages hold the same map, but behind a check for humans.
- CC BY 4.0, from <https://iepnb.gob.es/aviso-legal>: "Asimismo, si no se indica lo contrario, los conjuntos de datos se publican en este Portal, bajo los términos de la Licencia
  Creative Commons-Reconocimiento (CC-by 4.0)." The credit asked for: "© Ministerio para la Transición Ecológica y el Reto Demográfico".
- Up to three main species by code, with their share in tenths; the dictionary is `mfe25_dd.xlsx` on MITECO's page. Over 99% of the wooded area names a species.
- Dates differ by region: 2011 for Galicia, País Vasco and Navarra, 2025 for Andalucía, whose data MITECO calls provisional.
- "Quercus ilex" covers the holm oaks that GBIF mostly calls *Quercus rotundifolia* in Spain, so the woods show under *Quercus ilex*.
- Checked: every page complete and all 911,383 areas different (the Canaries repeat numbers of Extremadura, for other woods); outlines within 2% of the stated hectares in 2,702 samples
  from three regions; twelve known places on both sides of the French border.
- Newer for the País Vasco: its own map of 2024, CC BY 4.0 (<https://opendata.euskadi.eus/catalogo/-/mapa-forestal-del-pais-vasco/>). It would have to replace the MFE25 there, not join it.

### Slovenia: stands of the Forest Service (ZGS)

- `https://prostor.zgs.gov.si/geoserver/wfs`, layer `pregledovalnik:sestoji`, 350,457 stands, EPSG:3794. No licence found; the server says "NONE" for its constraints, which is
  the software's default and no permission. The user decides, perhaps after writing to ZGS.
- The shares of timber are by group (`lzskdv11`, `21`, `30`, `34`, `39`, `41`, `50`, `60`, `70`, `80`). A few look like single species, such as spruce, fir and beech; the codes are not
  confirmed.

### Czechia: Konsolidovaná vrstva ekosystémů 2025 (KVES), AOPK ČR

- **To load it**: make an account at <https://idm.nature.cz/idm/#/registration>, open <https://data.nature.cz/ds/145>, "stáhnout data", tab "Kraje", put the 14 zips in `data/`, then
  `python -m treemaps.import_woods czechia`. The site calls the map open data, but each file leads to a login. Its viewing service (`gis.nature.cz`) could be asked for the same
  areas; that would go around the login, so only class totals and 12 small samples were read there.
- CC BY 4.0, from that page: "Tato datová sada poskytovaná Agenturou ochrany přírody a krajiny České republiky podléhá licenci Creative Commons Uveďte původ 4.0 Mezinárodní.
  Pro uvedení původu použijte označení: (c) AOPK ČR".
- A map of the whole country in 44 classes, made by the nature agency from its habitat mapping, the forest institute's stand types, ZABAGED and others. 3.6 million areas and 3.02 million
  hectares are woods or dwarf pine. Classes that name a tree cover 1.31 million hectares, 43%: spruce 796,000, natural beech 281,000, Scots pine 233,000, dwarf pine 2,100.
  The dominant trees are in the [description of the 2022 edition](https://webgis.nature.cz/publicdocs/opendata/kves/Konsolidovana_vrstva_ekosystemu_2022_popis.pdf); none was found for 2025.
- **"Bučiny nepřírodní" (471,000 ha) are mostly not beech today.** On the forest institute's map of stand types, 64% of 468 sample points in them were spruce, 21% beech, maple or cherry. All beech
  in the country is 262,057 ha in the [ministry's report for 2024](https://mze.gov.cz/public/portal/mze/-a85392---35AYJG9Z/zprava-o-stavu-lesa-a-lesniho-hospodarstvi-cr-v-roce-2024), table 4.3.1.
  So that class names no tree. The same test agreed for managed spruce (95% of 790 points), managed pine (94% of 48) and natural dry pine (98% of 58), less for natural spruce
  (86% of 73) and natural beech (54% of 355 beech, maple or cherry). Counted are points whose colour could be told, in 12 squares of 1.6 km, so these shares are rough.
- Still to check with the files: that they have the column `KOD`, as the service does; whether woods at the border of two regions are in both files; load time and size, with
  twice as many areas as France. After loading, add Czechia to `README.md` and to "Pale areas" in `web/index.html`, and say there that a wood called "Bučiny nepřírodní" may be of spruce.
- Better, but not open: **the forest institute's stand types** (NLI, formerly ÚHÚL; "Druhová skladba" in <https://ga.nli.gov.cz/DsNli/Iles/>), polygons from the forest plans with the share of each group of
  trees, where spruce, fir and Scots pine are groups of one species. No licence found: its service has empty fields for the terms. The user could ask NLI for them, and for leave to reuse them commercially
  with credit, with the form on <https://nli.gov.cz/portfolio/poskytovani-dat/>. Its listed WMS services (site types, felling, health) name no species of today's stands.
- Also CC BY 4.0 and behind the same login: the [habitat mapping](https://data.nature.cz/ds/21) itself, natural woods by habitat type, more detailed than KVES and updated in December 2026. It has no managed woods to speak of.

### Québec: Carte écoforestière à jour, MRNF

- `python -m treemaps.import_woods quebec`: 60 sheets, 12.4 GB zipped. The ministry's server gives between 20 and 500 kB/s, so expect hours. CC BY 4.0, stated on
  <https://www.donneesquebec.ca/recherche/dataset/carte-ecoforestiere-avec-perturbations>. South of the 52nd parallel, public and private land; cities are blank.
- The species are in a table of their own, with their share of the basal area by storey. The importer takes the main storey, and the species with 20% or more. Codes for
  groups ("épinettes", "peupliers", "feuillus indéterminés") name none. A few old stands (inventory 3) have only a group code of another kind, and name none.
- Checked on sheet 31G: 147 random points against the original read with GDAL, all with the same species.

### North America (looked at on 30 December 2026)

- **Observations**: open plant records are 14.4 million for the US, 3.2 for Canada, 3.7 for Mexico. Leaving out CC BY-NC loses some 62 to 65% of the records of tree genera in the US and
  Canada, 26% in Mexico. The queries are `docs/gbif-export/cn.sql` with `US`, `CA` or `MX` as the country. Checklist codes: CA = ABT BRC LAB MAN NBR NFL NSC NUN NWT ONT PEI QUE SAS YUK;
  MX = MXC MXE MXG MXI MXN MXS MXT; US = the mainland states, WDC, ASK, HAW. The Aleutians cross 180°, so give the US a fixed bounding box.
- **Canada, woods**: the best. Polygons with species and shares: Québec (above), [British Columbia](https://catalogue.data.gov.bc.ca/dataset/2ebb35d8-c82f-4a17-9c96-612ac3532d55) (OGL-BC, 6.5 million polygons),
  [Ontario](https://www.arcgis.com/home/item.html?id=9de0dad6f1b3435eb46df8ee49f4ecfd) (OGL-Ontario). The last two are File Geodatabases: convert with `ogr2ogr`. New Brunswick, Yukon and Nova Scotia
  look good too, but the user has to read their licences first (pages with a check for humans).
- **United States, woods**: national species maps are rasters only (TreeMap 2022, basal area by species; CC0), which the importer cannot read.
- **Inventory plots** need an importer of their own. Québec CC BY 4.0. US FIA is CC0, to be downloaded by the user, with plots moved by up to a mile and up to 20% of the private ones swapped:
  never show them as exact. Canada's MAGPlot is only good to 10 km.
- **Mexico**: the INFyS inventory is good, but the only terms found allow personal use only. Not without a written answer from CONAFOR. INEGI's map names genera, not species.
- **Leaves missing** for 281 genera of the US (the first 20 are three quarters of the gap), 566 of Mexico.
