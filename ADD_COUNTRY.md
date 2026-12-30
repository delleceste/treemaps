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
   or in a zip; `query` joins the tables of a GeoPackage where the species are in one of their own.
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
| Moldova | loaded, but only 815 squares | Not loaded: the official map has species for its 89,635 areas (bare ones have none), but the forest catalogue record says "Cu drept de autor". One letter may settle it. See below |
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

### Moldova: stands of Moldsilva and its institute ICAS (looked at on 30 December 2026)

- **What exists**: layer `specii_de _baza2025` (with that space) of the workspace `moldsilva` on <https://geodata.gov.md>, the map service of the cadastre agency AGCC. One stand looked at has main species, share
  of each species in tenths ("GO6FR2TE1DT1"), age, area and the date 31 December 2018. EPSG:4026. An older layer, `specii_de _baza`, showed only the main species. The newer one gives Moldsilva as the only owner, so expect no private or village woods.
  A bare area beside it had no species. The count of 89,635 areas is from a private copy on [Source Cooperative](https://source.coop/nlebovits/moldova-geodata/moldsilva/specii_de_baza2025): the official download service (WFS) answers 403 "Request forbidden by administrative rules".
- **Terms: not good enough.** The [national catalogue](https://geoportalinds.gov.md) (CSW at `/geonetwork/srv/eng/csw`) contradicts itself:
  - data set "Fondul forestier", stands with their species, `2436eb06-8167-4c29-9269-0244ca6860cb`, 2019: "Cu drept de autor" (under copyright);
  - view service "Fondul forestier", `76adac90-d3d2-4a6c-8385-987651858551`, 2016: "no conditions to access and use";
  - data set "Hotarul fondului forestier (1997-2020)", `b0805fba-957d-4562-9836-6bb72ced91a0`: "Nu există restricții pentru utilizarea datelor spațiale", but it holds outlines only, no species.
  - No record for the two species layers was found. The "none" in the map service's own answer is the software's default. The private copy is labelled CC BY 4.0 by its author, who says that this is not AGCC's statement.
- **What may open it**: Law 109/2025 on open data and Government Decision 563/2025. The [draft sent to the Government](https://www.gov.md/sites/default/files/media/documents/sedinte-de-guvern/2025-09/NU-551-MDED-2025.pdf)
  puts high-value spatial data under CC BY 4.0 or an equal licence (point 31), and lists land cover, habitats and species distribution among them (annex 3), but asks for the licence to be stated in the data's
  own record (point 20). Nothing says so for this layer. The final text, on legis.md, is behind a check for humans and was not read.
- **What the user can do**: write to Moldsilva (msilva@moldsilva.gov.md) and ICAS (icas@moldsilva.gov.md), with AGCC (info@agcc.gov.md) in copy: may `specii_de _baza2025` be reused, also commercially, with credit, under
  CC BY 4.0 or the standard open-data licence; how can it be downloaded; and is there a list of the species codes. With a yes, it is a `Source` much like Spain's.
- **Others**: the open-data portal (dataset.gov.md) has only tables from Moldsilva, on timber, hunting and leases. The first national forest inventory runs from 2026 to 2030, and no results were found.
  geoportal.md is not the State's: the name is for sale.
- **Observations**: our export leaves out next to nothing that is open and placed on the map: GBIF now has 1,242 such records of the tree genera asked for in Europe, we hold 1,222. Left out by our rules: 767 under CC BY-NC, 715 of them
  from iNaturalist, and 2,101 open ones without coordinates, mostly herbarium sheets and seed-bank lists. No forest inventory was seen among the largest data sets.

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
