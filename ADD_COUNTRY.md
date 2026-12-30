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
5. Check how well records are placed. Herbarium specimens may be piled on the middle of a county.

## Step 2. Woods from official forest maps

1. **Search**: the national forest service, the national geoportal and INSPIRE catalogue, the open-data portal, then regions if the country leaves forests to
   them. Wanted: polygons of today's woods with their species or forest type. Potential vegetation, or only "broadleaved / conifer", is of no use.
   Maps made from satellite images may do if nothing official exists. They are rasters, which the importer cannot read yet.
2. **Look at a sample** before anything large: one province, its fields, how many areas, how many of them name a species.
3. **Describe it** as a `Source` in `treemaps/woods_sources.py`: a new `number`, `area` (country code), `region`, `credit` ending in the licence in brackets, `page`,
   `files`, `epsg`, `grid`, `read` and `trees`. Species names must be those GBIF uses. The importer reads shapefiles in zips, and GeoPackages.
4. **Load** with `python -m treemaps.import_woods NAME`. Other maps in the file stay. Give the number of woods, and the share of the wooded area with a species.
5. **Check**: areas against the official hectares, random points against the original outlines, no gap or doubling at borders, no tile over about 150 kB zipped.
6. Update the texts that say where woods are mapped: "Pale areas" in `web/index.html`, and "Woods" and the sources table in `README.md`.

## Step 3. Leaves

Find the genera of the country without a shape (`GENERA` in `treemaps/leaves.py`), commonest first. Draw them in `treemaps/leaf_shapes.py`, or give them the shape
of a genus with similar leaves, then run `python -m treemaps.leaves`.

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
| China | live; `docs/gbif-export/cn.sql` waits for the user to submit it | no open map found in a first search |
| **France** | loaded | **Next, nothing in the way.** See below |
| **Spain** | loaded | **Good, but the user must download it.** See below |
| Slovenia | loaded | Doubtful. See below |
| Other European countries | loaded | not looked at yet |

### France: BD Forêt V2, IGN

- Licence Ouverte 2.0, according to <https://www.data.gouv.fr> and <https://geoservices.ign.fr/bdforet>. The exact words to quote still have to be copied.
- 96 files, one per department, dated 2014 to 2018 or so. The list: `https://data.geopf.fr/telechargement/resource/BDFORET?page=1&limit=50` (4 pages; those named
  `BDFORET_2-0__SHP_LAMB93_D...`). A file: `https://data.geopf.fr/telechargement/download/BDFORET/NAME/NAME.7z`. Python's default client name gets a 403.
- 7z archives, which the importer cannot open yet; `bsdtar -xf` can. Shapefile `FORMATION_VEGETALE`, Lambert-93 (EPSG:2154).
- Fields: `TFV` (type, "Forêt fermée de hêtre pur") and `ESSENCE`. Clear species: Hêtre, Châtaignier, Robinier, Douglas, Mélèze, Pin sylvestre, Pin maritime, Pin d'Alep.
  Not clear, so no species: Feuillus, Conifères, Mixte, Chênes décidus, "Sapin, épicéa", "Pin laricio, pin noir", Peuplier. Only pure woods are named, so expect a modest share.
- Checked on Territoire de Belfort only: 3.9 MB, 2,407 areas, of which about 165 name one species. Mostly mixed woods there.

### Spain: Mapa Forestal de España 1:25,000 (MFE25), MITECO

- Terms, from <https://www.miteco.gob.es/es/atencion-al-ciudadano/aviso-legal.html>: "Esta información puede ser utilizada en parte o en su integridad, sin necesidad de
  autorización expresa, siempre que se cite la fuente de los documentos objeto de la reutilización, con excepción de los contenidos sobre los que existan derechos de
  propiedad intelectual o industrial por parte de terceros."
- 17 regional files, linked from <https://www.miteco.gob.es/es/cartografia-y-sig/ide/descargas/biodiversidad/mfe.html>. **Each has a check for humans (ALTCHA), so the user
  has to click them.** Galicia is a `.rar`.
- The data dictionary (`mfe25_dd.xlsx`, on that page) lists 436 tree species by code and scientific name, so this should be the richest map. EPSG:25830, Canarias 32628.
  The names of the species fields are still to be read from a file.

### Slovenia: stands of the Forest Service (ZGS)

- `https://prostor.zgs.gov.si/geoserver/wfs`, layer `pregledovalnik:sestoji`, 350,457 stands, EPSG:3794. No licence found; the server says "NONE" for its constraints, which is
  the software's default and no permission. The user decides, perhaps after writing to ZGS.
- The shares of timber are by group (`lzskdv11`, `21`, `30`, `34`, `39`, `41`, `50`, `60`, `70`, `80`). A few look like single species, such as spruce, fir and beech; the codes are not
  confirmed.
