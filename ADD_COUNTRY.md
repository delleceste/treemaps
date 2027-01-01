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
2. **Credits and terms are always on the page.** Whenever an area is on the map, the bottom of the panel names its sources. That line, and "Terms and
   conditions" in the ⋮ menu, open the full credits, the terms **quoted word for word in their own language**, and what Treemaps changed. See step 4. Quote the terms in the reply to the user too.
3. **Do not get around checks for humans** (captcha, ALTCHA, registration, national login). Ask the user to download those files, and say which.
4. **The most authoritative source wins**, and no place counts twice. Official maps before research maps, research maps before guesses.
5. List a tree for a wood only if the source states it. "Deciduous oaks" is no species. Shrubland, bare and burnt land are not woods.
6. Send nothing about the user or the project to other services: a plain client name, no email address.
7. Downloaded files are untrusted: a new empty folder for each, never run code from there.

## Step 1. Observations, for a country outside Europe

1. Add the country to `ELSEWHERE` in `treemaps/areas.py`: name, the level-3 codes of the checklist (`treemaps/regions.json` has their names), bounding box.
   The page then shows it at once, read live from GBIF.
2. `python -m treemaps.export_query XX docs/gbif-export` writes the query. For a country with many more records than China (1.7 million plants), ask by
   tree genera as for Europe: see `queries` in that file, and `BY_GENUS`. The downloads follow GBIF's newer list of names, not the one of its plain name service
   (`v1/species/match`): to learn the genus of a tree there, ask `https://api.gbif.org/v2/species/match?scientificName=NAME&checklistKey=7ddf754f-d193-4cc9-b351-99906754a03b`.
   Genera that Kew does not have go in `ALSO`; the importer gives their trees Kew's names (`use_kew_genera`).
   GBIF checks a query without a login: POST it to `https://api.gbif.org/v1/occurrence/download/request/validate`.
3. **Only the user can submit it**, as GBIF wants a login: <https://www.gbif.org/occurrence/download/sql>. Show the query in the chat. The answer needed is the key,
   like `0026188-261214114630708`. The state of a download can be read without a login: `https://api.gbif.org/v1/occurrence/download/KEY`.
4. `python -m treemaps.import_gbif KEY`. It replaces only that country's records. Look at the datasets it prints as possible inventories.
5. Check how well records are placed: list the squares with most species, and how many species lie around each. Herbarium specimens may be piled on the middle
   of a county, which has to be said. Thousands of species with nothing around them on the middle of the country are no place at all: add that point to `NOWHERE`
   in `treemaps/import_gbif.py` and load again.

## Step 2. Woods from official forest maps

1. **Search**: the national forest service, the national geoportal and INSPIRE catalogue, the open-data portal, then regions if the country leaves forests to
   them. Wanted: polygons of today's woods with their species or forest type. Potential vegetation, or only "broadleaved / conifer", is of no use.
   Maps made from satellite images may do if nothing official exists. They are rasters: give the `Source` a `Raster`, which says which values are woods, and `treemaps/raster_woods.py`
   makes outlines of them with GDAL's command-line tools. Compare the map with official stands wherever some exist, and let doubtful classes name no species.
2. **Look at a sample** before anything large: one province, its fields, how many areas, how many of them name a species.
3. **Describe it** as a `Source` in `treemaps/woods_sources.py`: a new `number`, `area` (country code), `region`, `credit` ending in the licence in brackets, `page`,
   `files`, `epsg`, `grid`, `read` and `trees`. Species names must be those GBIF uses. The importer reads shapefiles in zips and 7z archives, and GeoPackages, plain
   or in a zip; `query` joins the tables of a GeoPackage where the species are in one of their own;
   `join` does it for a shapefile with a separate table. For other formats, such as Esri's File Geodatabase, `sql` says what
   `ogr2ogr` takes from them; neighbouring areas alike in all its columns are made one.
   or in a zip; `query` joins the tables of a GeoPackage where the species are in one of their own. `joined` makes one wood of small neighbouring stands of a type.
   or in a zip; `query` joins the tables of a GeoPackage where the species are in one of their own.
   `join` does it for a shapefile with a separate table.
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
3. Open the page for that country and check that the line at the bottom of the panel is there, and the credits and the quote in the window it opens, on a phone's width too.

## Step 5. Test and publish

- Work in a git worktree with a link to `data/`, and serve it on another port. The main folder's `web/` is live the moment it changes.
- Run `python -m pytest -q`, and look at the page in a real browser at phone and desktop width: the genus map, "Trees here", a leaf's card, the credits.
- Run `python -m treemaps.data_sources`, which lists the new downloads in `docs/DATA_SOURCES.md`; put a new GBIF export in its `EXPORTS` first.
- Commit, merge into `main`, push. Do not commit `data/`. Then restart the service, as Python changes and new data need it:

```sh
kill $(cat data/service.pid)
/usr/sbin/daemon -p data/service.pid -o data/service.log .venv/bin/uvicorn treemaps.app:app --host 0.0.0.0 --port 8000
```

- Tell the user, in a table: source, year, licence, what was loaded, what was not and why. Quote the terms.

## Still to do (1 January 2027)

Strike out what is done. In this order:

1. ~~The user submits Europe's second request, the United States and Turkey~~: done on 1 January 2027, keys in `treemaps/data_sources.py`. Canada and Russia too, the same day: no request is open.
2. **Merge** the branch `similar-trees` into `main`, once the other work in the main folder is committed. Load nothing before: the importer on `main` does not know the
   genera that GBIF names differently.
3. **Load Europe's second export**: `python -m treemaps.import_gbif KEY`. It brings the dwarf fan palm, the Leyland cypress, *Myrica faya* (11,968 records, for GBIF *Morella*), *Nothofagus alpina* and
   *N. obliqua* (1,236, *Lophozonia*), *Rhamnus fallax* (333, *Atadinus*) and a few *Malus* and *Echinopsis*. Check that *Myrica gale* still has its 47,000 squares.
4. **Load China again**, from the file already in `data/gbif-exports/`: `python -m treemaps.import_gbif 0026638-261214114630708`. It brings back 28 species of trees, such as *Myrica rubra*.
   China, the United States, Europe's second export, Turkey, Canada and Russia are already loaded in `data/records-next/records.sqlite`, a copy of the live records of 31 December 2026. If those have not changed, move it
   over `data/records.sqlite` instead of steps 3 to 5, then run `python -m treemaps.wide`. The common names of the new species are only fetched by `import_gbif` itself.
5. **Load the United States** (`python -m treemaps.import_gbif 0030038-261214114630708`) **and Turkey.** Then look for piled specimens (step 1.5), put the key in `EXPORTS` in `treemaps/data_sources.py`, as for Europe's, and change the texts that say "read live".
6. **Put the new forest data in place**: Portugal and Iceland are loaded, with all the other maps, in `data/woods-next/full/woods.sqlite` (1 January 2027). If `data/woods.sqlite` has not changed since 31 December 2026,
   stop both services and move that file over it; else run `python -m treemaps.import_woods portugal iceland`. Then delete `data/woods-next/`. Until the merge the live app does not know Iceland as a country.
7. Restart both services. Woods of the United States: Michigan first, after reading what its codes mean.

## Countries so far (1 January 2027)

| Country | Observations | Woods |
|---|---|---|
| Italy | loaded | 8 regions loaded, see `woods_sources.py`. Veneto has its detailed map of types from the Region's map service since 31 December 2026; the page of the maps, updated on 14 October 2026, puts them all under IODL 2.0, with the office to be credited (a 2006 PDF in the old download still forbade passing it on). One doubt to settle before a public release: for Emilia-Romagna only the site's general notes say CC BY 4.0. Missing: Alto Adige (potential vegetation only), Valle d'Aosta (CC BY 4.0, but needs SPID: ask the user), Abruzzo (reportedly non-commercial), Puglia, Basilicata, Sicilia (no licence stated), Toscana (coarse, conflicting licences), Sardegna (partial), Marche, Umbria, Molise, Campania, Calabria (nothing found in a brief search) |
| China | loaded: 774,897 records of 1,050 genera, key `0026638-261214114630708`. Mostly specimens, piled on the middles of counties and mountains; 208 genera given leaves | no open map found in a first search |
| France | loaded | loaded, 1,679,640 woods. See below |
| Spain | loaded | loaded, 911,270 woods. See below |
| Finland | loaded | loaded, 404,710 woods, without most state forests. See below |
| Slovakia | loaded | loaded, 458,407 woods. See below |
| Norway | loaded | loaded, 1,804,297 woods. See below |
| Germany | loaded | loaded: 1,813,334 woods, most from satellite images. See below |
| Sweden | loaded | loaded: 4,313,507 woods from satellite images. See below |
| Slovenia | loaded | Doubtful. See below |
| Hungary | loaded | nothing loaded: the forest map may not be republished. The ministry's ecosystem map is CC BY 4.0 and names some species, but it is a raster and only the user can ask for it. See below |
| Belarus | loaded | Nothing open. The official map of stands is paid for and may not be passed on. See below |
| Bulgaria | loaded | Not loaded: the map is very good, but nothing allows its reuse yet. The user can ask the forest agency. See below |
| Moldova | loaded, but only 815 squares | Not loaded: the official map has species for its 89,635 areas (bare ones have none), but the forest catalogue record says "Cu drept de autor". One letter may settle it. See below |
| Czechia | loaded | open map found and described, not loaded: **the user has to download 14 files, which needs an account**. See below |
| Canada | 720,241 records of 386 genera, key `0030153-261214114630708`, loaded in a copy and live after the merge; 16 centres of the country and its provinces are in `NOWHERE`; leaves done | Québec loaded, 1,460,242 woods. See below |
| Russia | the whole country loaded in a copy, key `0030156-261214114630708`, live after the merge; until then the part west of the Urals, with Europe; leaves done | nothing loaded: the official map names the main tree of each stand, but has no licence. See below |
| United States | 3.4 million records of 554 genera, key `0030038-261214114630708`, loaded in a copy and live after the merge; until then read live from GBIF. Three points that are no place left out (`NOWHERE`); leaves done | looked at, nothing loaded. See below |
| Mexico | not added yet; one query, for the user to submit | looked at, nothing loaded. See below |
| Ukraine | loaded | nothing loaded: the official map of stands is closed to the public. See below |
| Romania | loaded | loaded: 36,195 woods, in some protected areas only. See below |
| Portugal | loaded | loaded on the branch `similar-trees`, 388,863 woods, mainland only; live after the merge. See below |
| Iceland | loaded with Europe; in the list of countries after the merge | loaded on the branch `similar-trees`, 48,132 woods; live after the merge. A doubt about selling. See below |
| Switzerland | loaded | some cantons only; the national map is given on request. See below |
| Austria | loaded | nothing open found that names species. See below |
| Belgium | loaded | Flanders: species of 1990, terms unclear. Wallonia: not settled. See below |
| Turkey | in the list of areas after the merge, key `0030118-261214114630708`, about 25,000 squares, thinly spread: loaded in a copy, live after the merge; until then read live from GBIF. Three points that are no place left out | nothing found in a first search |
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

### Finland: metsävarakuviot, Suomen metsäkeskus

- `python -m treemaps.import_woods finland`: 19 files, one per province (two for Lapland, none for Åland), 21.8 GB zipped. They are made anew every week: change the date in the credit when
  loading. One is unpacked at a time, the largest to about 6 GB.
- CC BY 4.0, from the [product description](https://www.metsakeskus.fi/sites/default/files/document/tietotuotekuvaus-metsavarakuviot.pdf): "Metsäkeskuksen avoin metsä- ja luontotieto
  julkaistaan Creative Commons Nimeä 4.0 lisenssillä (CC BY 4.0). Lisenssin kohteena olevia aineistoja voi käyttää vapaasti kaikin mahdollisin tavoin, edellyttäen, että aineiston lähde
  mainitaan. Lisäksi on merkittävä, jos aineistoon on tehty muutoksia."
- 12,967,466 stands of 1.4 hectares on average. Those of the same trees whose middles lie in the same square of 4 km become one wood (`joined`). That halves the file (Kanta-Häme: 49 MB instead of
  104), and small stands no longer vanish when zoomed out: at zoom 7, 36% of the area of spruce is drawn instead of 14%.
- The species are codes, with cubic metres for each layer of trees. Named are the main species and those with a fifth of the timber or more. "Lehtipuu" (broadleaved tree), larch, fir,
  willow and "sembramänty" (*Pinus cembra* or *P. sibirica*) name none. Of the area tried 98% names a species, but birches nearly always go as "lehtipuu", present in 28% of it.
- Left out: open ground just felled, and land that hardly grows trees (joutomaa).
- Checked on five provinces, 2.4 million stands: stated and measured hectares agree (0 of 24,804 samples off by 5%); the area is that of the land not owned by the state (Lapland 2.81 million
  hectares against 2.78); pine, spruce and broadleaved lead on 29, 61 and 10% in Kanta-Häme, against 31, 54 and 14% in the national inventory; 45 points against the publisher's map service.
- **State forests**: the forestry company's stands are not open. For protected areas Metsähallitus calls its
  [biotope map](https://www.metsa.fi/maat-ja-vedet/paikkatieto/suojelualueiden-biotooppikuviot/) open: 2.3 million hectares with pine, spruce, birch or mountain birch as main tree.
  But it names no licence, only "Lähde: Metsähallitus", and a [state catalogue](https://ckanfeo.ymparisto.fi/dataset/biotooppikuviot) forbids passing on a map of the same name.
  Ask Metsähallitus for the terms before loading it.
- The multi-source inventory of Luke covers all of Finland, but is a raster.
### Slovakia: forest stands (JPRL) of the Národné lesnícke centrum (NLC)

- `python -m treemaps.import_woods slovakia`: two files, 436 MB, three minutes. The outlines are in one, the trees in another, a table of the storeys of each stand; `join` in the `Source` brings
  them together by the number of the stand (`IDPS`). Both are of 2025; the plans they come from began between 2016 and 2025, and each lasts ten years.
- CC BY 4.0, by the national catalogue's entries for [the outlines](https://data.slovensko.sk/datasety/2896fcca-3332-4d1a-a2bc-fd11c21ac538) and
  [the description](https://data.slovensko.sk/datasety/9d34d917-a383-4aa1-845f-cbe4ae92529c). There is no sentence to quote: the entries set the fields for the work, the database and the
  special right on databases to `http://publications.europa.eu/resource/authority/licence/CC_BY_4_0`. The catalogue answers questions at `https://data.slovensko.sk/api/sparql`.
- The files are on NLC's SharePoint, open to all, but it sets a cookie first and gives a 403 without it. A new year has new addresses: take them from the catalogue. NLC's
  [own page](https://web.nlcsk.org/datasety.html) stops at 2023 and states no licence.
- Species with 20% of the stand or more, its storeys weighted by their area; codes from table 3 of the [code lists for forest plans](https://khulag.tuzvo.sk/sites/default/files/ciselniky_pouzivane_pri_vyhotovovani_psl.pdf).
  TB is *Populus alba* or *P. canescens*, and names none. JS is *Fraxinus excelsior*, "a F. angustifolia": it names none in the lowest belt of vegetation, where the second grows.
- Over 99% of the area names a species. Left out: 5,000 hectares of stands without trees, and forest roads, meadows, water and rock. Woods without a plan, such as those on farmland, are not in the map.
- Checked: 2,873 points against the original read with GDAL, all with the same species; outlines within 0.2% of the stated hectares; 1.95 million hectares, as in the
  [official report for 2020](https://www.enviroportal.sk/uploads/report/11205.pdf), with 35.9% beech and 21.0% spruce, there 34.6% and 21.8%. 22 tiles exceed 150 kB zipped, up to 341 kB.

### Norway: Skogressurskart SR16 (SR16V), NIBIO

- `python -m treemaps.import_woods norway`: 15 counties, 4.4 GB, File Geodatabases, converted by `ogr2ogr`. Described on
  <https://kartkatalog.geonorge.no/metadata/27206b9e-4830-4f71-810d-d04c0dc32b59>, with NLOD 1.0. NIBIO's download page (<https://nibio.no/tjenester/nedlasting-av-kartdata>) says: "Alle data
  som ikke krever passord ved nedlastning kan brukes fritt, og er gjort tilgjengelig av NIBIO under Norsk lisens for offentlige data NLOD ver1.0. Følgende kildetekst må oppgis ved
  publisering: Kilde: NIBIO."
- **An estimate, not a survey**: calculated from laser and satellite data and the plots of the national inventory. NIBIO found the main tree right in about 90% of the stands it compared.
- Stands have a class: dominated by spruce, by pine, by broadleaved trees, mixed conifers, mixed. "Lauv" names no species. In the mixed class a conifer counts from 25% of the stand.
- "Furu" is *Pinus sylvestris*: *Pinus contorta* covers some 60 km², 0.2% of the pine woods. "Gran" is any spruce (Breidenbach et al. 2021, <https://arxiv.org/abs/2004.07503>). It is
  *Picea abies* in eastern and southern Norway, in Trøndelag, and in the seven municipalities of Nordland where it is native and dominant (NIBIO Rapport 6/111/2020). In Rogaland, Vestland,
  Møre og Romsdal, the rest of Nordland, Troms and Finnmark spruce was planted. *Picea sitchensis* has some 5,500 of the 12,900 hectares of spruce in Rogaland, 6,000 of 37,100 in Møre
  og Romsdal and 13,000 in Nordland (<https://snl.no/sitkagran>), so no species is given there: 4% of the country's spruce woods.
- The 8.5 million stands average 1.3 hectares. Neighbours of the same class are joined within each municipality. Tried without joining on Vestfold: twice the file, 282 instead of
  120 kB for the largest tile, zipped, and only 5% of the woods visible at zoom 7 and 44% at zoom 8, instead of 63% and 81%, as the smallest are left out there.
- Left out: 51,000 hectares felled, where nothing stands. Stands felled in part stay.
- Checked: 8,493,539 stands in the files, as many by municipality as by file; joined woods within 0.05% of their hectares; 299 of 300 random points in six counties give the class of the
  original; sixteen known places. The map has 11.4 million hectares of wood, the national inventory 12.1 (SSB table 14591). Spruce 3.38, pine 3.37, broadleaved 4.29 million
  hectares, against 3.4, 3.6 and 5.2 by the inventory of 2014 to 2018. 30 of 788 stored tiles are over 150 kB zipped, up to 265.
- Not used: AR5, which is only for members of Norge digitalt, and forestry plans (skogbruksplan), which have to be asked for at Landbruksdirektoratet. Whether they name more
  species was not seen.
### Germany: DLR's satellite map, and the maps of two states

- `python -m treemaps.import_woods germany nrw thueringen`: 0.7 GB, 9 minutes, 0.8 GB on disk. Forests are a matter of the states, and only two have an open map with species of the woods
  of **all** owners. Both outrank the national map, which is cut along the state boundaries (BKG, VG250), so no wood is there twice.
- **Thüringen**: stands with their main tree, by ThüringenForst; CC BY 4.0 according to [GovData](https://www.govdata.de/suche/daten/baumarten). The date of each stand is mostly between 2009 and 2020, so spruce
  that died since is still there. The abbreviations are explained in `THUERINGEN`; plain "Eiche", "Birke", "Lärche" name no species.
- **Nordrhein-Westfalen**: a raster of 10 m by the state's forest service, dl-de/by-2-0. It states 95% accuracy in state forests.
- **The rest**: [Tree Species Germany 2022](https://doi.org/10.15489/smh8w3j8i962) of the German Aerospace Center (DLR), a raster of 10 m. "The Tree Species Germany dataset is licensed under CC-BY-4.0."
  Pine, spruce, fir and beech name a species, those of table 1 in [its paper](https://doi.org/10.1080/01431161.2025.2530236). Oak and birch are two species each, larch is not told apart from Japanese larch.
- Cells of 30 m, patches from 0.5 ha: the wooded area shrinks by 9% (scattered pixels and small copses), but the main tree agrees with Thüringen's stands on 70% of the area, up from 61%. Right there:
  spruce 81%, pine 79%, beech 70%, oak 49%, alder 21%, Douglas fir 5%. In Nordrhein-Westfalen 10% of "Douglas fir" is Douglas fir: hence no species for it, nor for alder. Fir could not be checked, as those states have hardly any.
- Tried too: the [map of the FU Berlin](https://zenodo.org/records/15655451) (Koeltzow 2025, CC0). It agrees with Thüringen's stands on 66% of the area. It is more often right where it says beech
  (85%) or Douglas fir (50%), but has no larch, birch or alder and no published paper was found, so the Aerospace Center's stays.
- The states together have 9.5 million hectares on these maps, against 11.0 in the national inventory of 2022, which counts treeless forest land too.
- **State forests only**, so not used: Saarland (stands of 2024, CC BY 4.0) and Baden-Württemberg. Nothing open with species was found for the other states. The Thünen Institute's map was offline
  ("Wiederverfügbarkeit zu Ende Q1/2027"): worth a look then.

### Sweden: Nationella marktäckedata 2023 (NMD), Naturvårdsverket

- `python -m treemaps.import_woods sweden`: 2.2 GB, 21 minutes, 2.4 GB on disk, 6 GB of memory. A raster of 10 m from satellite images and laser scans; no open stand polygons with species were found,
  but the forest agency's site could not be opened from here.
- CC0, from the product description in the download: "Data som produceras inom samarbetet för Nationella marktäckedata tillgängliggörs med CC0 licens och är därmed fria att använda,
  återanvända, distribuera och aggregera. Ange gärna ”NMD2023 v2.[x], Naturvårdsverket” som källa."
- Pine and spruce are named where they have 70% of the crowns, both in "barrblandskog". "Tallskog" includes larch by definition, and the planted *Pinus contorta* counts as pine too: it has 458,000 of the 9.3 million
  hectares of pine forest in the national inventory. Broadleaves name nothing. Clear-cuts and young forest (118, 128) are left out.
- The producer calls pine and spruce good, better in the south, and mixed forest of low to acceptable accuracy. No independent stands were compared.
- Joining the pixels to patches of 0.5 ha takes 10% off the wooded area. 23.7 million hectares become 21.2: pine 9.0 (inventory 8.9 without contorta), spruce 4.9 (5.7), both 2.1 (3.0). The
  inventory's figures, for 2023, leave out protected areas.
- **The high mountains are blank**, about 5 million hectares from Dalarna to Lapland: the edition has no data there, though mountain birch grows in the valleys (Abisko). The edition of 2018 covers them.
- The map is dense, so 174 of its 1,090 stored tiles were over 150 kB zipped, the largest 371 kB, before corners were rounded to a pixel at zooms 7 to 9.
- Not used: the layers with the share of each tree (`NMD2023_Tradslag_v1_2.zip`, 10 GB) would tell beech from oak, and contorta from pine.

### Slovenia: stands of the Forest Service (ZGS)

- `https://prostor.zgs.gov.si/geoserver/wfs`, layer `pregledovalnik:sestoji`, 350,457 stands, EPSG:3794. No licence found; the server says "NONE" for its constraints, which is
  the software's default and no permission. The user decides, perhaps after writing to ZGS.
- The shares of timber are by group (`lzskdv11`, `21`, `30`, `34`, `39`, `41`, `50`, `60`, `70`, `80`). A few look like single species, such as spruce, fir and beech; the codes are not
  confirmed.

### Hungary: looked at on 30 December 2026, nothing loaded

- **The forest map** (Erdőtérkép, <https://erdoterkep.nebih.gov.hu/>) shows every sub-compartment of the National Forestry Database with its stand type (faállománytípus), but
  its terms rule it out. Its map service (<https://erdoterkep.nebih.gov.hu/geoserver/nebih/wfs?service=WFS&version=2.0.0&request=GetCapabilities>) says: "Előzetes írásbeli engedély
  nélkül tilos a szolgáltatásból származó adatok vagy rétegek saját geoszolgáltatásba történő integrálása, újrapublikálása, illetve az azokból származtatott szolgáltatás létrehozása.
  Az engedélyt kizárólag nem kereskedelmi (kormányzati illetve, tudományos) célú felhasználáshoz tudjuk megadni." So no republishing without written permission, which is given only
  for non-commercial use by government or science. The stands are not among the layers the service lists. The ministry sells extracts by the hectare. No stand was downloaded.
- **The ecosystem map** (Ökoszisztéma-alaptérkép, Ministry of Agriculture, 2019, state of 2015-2016, <http://alapterkep.termeszetem.hu/>) is the one to try. Its forests were classed from
  the same database. The page carries the CC BY 4.0 logo and link, and says: "A letölthető adatbázisok szabadon felhasználhatók, amennyiben a forrásra vonatkozó hivatkozásokat
  feltüntetik." The credit asked for: "Az adatbázis/elemzés az Ökoszisztéma-alaptérkép felhasználásával készült, Agrárminisztérium, 2019 (KEHOP-430-VEKOP-15-2016-00001)".
  Three things stand in the way:
  - It is a raster (GeoTIFF, 20 m); since Germany the importer can read those (`Raster`).
  - The download opens only after a questionnaire on the purpose of use, so the user has to fill it in. The file wanted is the fourth level of the forest classes ("Az Ökoszisztéma-alaptérkép
    erdőkategóriáinak mélyebb – 4. szintű – tematikus bontása"), with the map itself.
  - The help tab of the same page allows commercial use too, but on condition of "az eredeti művek módosítás nélküli továbbadása", passing the originals on unmodified. That contradicts
    CC BY 4.0. Ask okoszisztemaszolgaltatasok@termeszetem.hu which holds before loading it.
- **What it would name**, by the rules in its [documentation](https://termeszetvedelem.hu/_user/browser/File/KEHOP/NOSZTEP/KEHOP_TERK_modszertan_V5_0-nyilv%c4%82%cb%87nos-20191106.pdf):
  *Robinia pseudoacacia* (44021, 70% or more, and 44022, 50 to 70%), *Pinus sylvestris* (44011), *Pinus nigra* (44012) and *Picea abies* (44013), 70% or more each. *Fagus sylvatica* (4101)
  mostly has 50% or more, but some stands left over were added with less. Not to be taken as one species: "cseresek" (4103), which may be up to 90% sessile oak and more; oak and hornbeam
  (4102, 4109); "molyhos tölgyesek" (4104), with 20% downy oak or even less; "égeresek" (4302), two alders and mixtures; native poplars (4107); hybrid poplars and willows (44031, 44032).
- A version 2 at 10 m, for 2016 and 2023, was shown as a beta on 1 December 2026 and is being checked by experts (<https://termeszetem.hu/hu/news/uj-hirek-az-okoszisztema-alapterkeprol>).
  It is promised to be freely available: better to wait for it, and to read its licence then.
- The national INSPIRE catalogue (<https://inspire.lechnerkozpont.hu/inspire/search/>, 303 records) has no map of forest stands. CORINE Land Cover 50 is CC BY 4.0 and has polygons, but its
  classes ("lombos erdő ültetvények") name no species.
### Belarus: stands of Belgosles, not open (looked at on 30 December 2026)

- The map exists. Belgosles, the state forest survey under the Ministry of Forestry, keeps outlines of every stand with its description, and sells extracts as
  [shapefiles](https://belgosles.by/vidy-rabot/izgotovlenie-v-elektronnom-vide-izobrazheniya/). It is seen through three services, all behind a registration, with a price list or contract:
  the portal ["Леса Беларуси"](https://belgosles.by/vidy-rabot/portal-lesa-belarusi/), the phone app ["Мобильная ГисЛес"](https://belgosles.by/vidy-rabot/mobilnaya-gisles/) and
  ["Лесфонд"](https://belgosles.by/vidy-rabot/obrabotka-materialov-aero-kosmosemki-2/) on the land geoportal. No fields were seen, so neither the number of stands nor their species codes are known.
- The terms forbid what Treemaps does. [Contract of the portal](https://belgosles.by/wp-content/uploads/2026/12/itog1.pdf), 5.3.3: "использовать информацию, содержащуюся на Портале Исполнителя, для
  собственного потребления без права ее распространения (предоставления) третьим лицам"; 5.4 forbids copies and any use but for reference.
  [Contract of the app](https://belgosles.by/wp-content/uploads/2026/04/publicmgis230425.pdf), 5.7: "не осуществлять распространение картографической и таксационной информации Исполнителя в любой форме и
  любым способом, как возмездно, так и безвозмездно". So paying or registering does not help: it takes a separate written permission.
- Open to all, but no map of species: the [forest cadastre](https://belgosles.by/wp-content/uploads/2026/03/kadastr-2026_.pdf) has tables only, by district and forest enterprise (1 January 2026: 8,402,900
  hectares of woods; pine 4,022,900, birch 1,984,200, black alder 792,400, spruce 751,900, oak 272,800). The [ministry's map](https://www.mlh.by/maps/map.php) shows where entering the woods is forbidden, by district.
  The code of the [cadastral map](https://map.nca.by/) has one plain "Forest" colour, and no species.
- Not seen: the national geoportal <https://nipd.by/> did not answer, `data.gov.by` has no address, and <https://gismap.by/> and <https://vl.nca.by/> refuse our client (403). The user could open nipd.by
  and gismap.by in a browser and look for a forest layer and its terms.
- The Academy of Sciences (Institute of Experimental Botany) writes of a vegetation map in the making; no download was found. The university's [map from satellite images](https://journals.bsu.by/index.php/geography/en/article/view/6036)
  covers one nature reserve, Озёры.
- What the user could do: write to Belgosles (info@belgosles.by, ul. Zheleznodorozhnaya 27k1, 220089 Minsk) and ask for the outlines of stands with their main species for the whole country, with written
  permission to publish them simplified, commercially too, with credit.
### Bulgaria: forest inventory of the Executive Forest Agency (ИАГ), looked at on 30 December 2026

- **The map exists and is open to look at**: <https://maps.iag.bg>, linked from the agency's home page as its public map. Behind it is a map service without login,
  `https://maps.iag.bg/geoserver/wfs`, EPSG:32635. Layer `IAG:dleso_full` (titled 2025) has 6,109,214 rows, one for each tree of a stand, with the outline repeated: `key_id` and `DGS` tell the stand,
  `TR_SP` the species in Bulgarian ("Бук", "Зимен дъб", "Бял бор"), `STAGE` the storey, `PART` the share in tenths, `DOCAREA` the hectares, `FMP_YEAR` the year of the inventory.
  `IAG:dleso_brief` has 1,436,334 rows with the species as abbreviations ("бк:здб", "9:1"). There are also editions of 2022 and 2023.
- **No permission found.** The WFS leaves fees and constraints empty; the WMS says "none", which is no licence. The site's terms, <https://www.iag.bg/misc/lang/1/cat/usage/display>, protect all its
  information "доколкото не съставлява обществена информация" (unless it is public information), and go on: "Никаква част от обектите на закрила не може да се възпроизвежда, да се превежда, променя или
  използва по какъвто и да е начин без предварителното писмено съгласие на Изпълнителна агенция по горите." (No part may be used in any way without the agency's written consent.)
- **What the user can do**: ask the agency (iag@iag.bg) in writing. The law on access to public information (ЗДОИ, <https://devnya-rs.justice.bg/upload/116416/zdoi.pdf>) covers spatial data and commercial
  reuse (art. 2а), and gives information for reuse "след отправяне на писмено искане" (after a written request, art. 41е), without conditions or under standard ones (art. 41а, 6). Ask for `dleso_full`, for commercial
  reuse with credit, under CC BY 4.0 or in words that say as much.
- **Sample**, two squares of 6 km: near Haskovo 225 stands, near Belovo 948. Outlines add up to the stated hectares within 0.2%; 88% and 96% of the area names a tree or shrub. If permission comes: read the outline once for
  each stand, take the shares of the first storey ("I етаж"), and leave out names of groups and shrubs. Rows measured 4 kB as JSON, so ask for the needed fields only: all of it would be some 25 GB.
- **Not usable**: the open-data portal data.egov.bg answers 403 to a plain client, and its copy on data.europa.eu shows registers of forest plans, no map of stands. The INSPIRE catalogue (inspireportal.egov.bg) has no
  forest map. The habitat layers of the Ministry of Environment, under "No conditions apply to access and use", are squares of 10 km. Its habitat mapping of the Natura 2000 sites was found only as reports and
  PDF maps, on a site that says "Всички права запазени" (all rights reserved). WWF's map of old forests (gis.wwf.bg/forests) needs Flash, and no terms were found.
  On ArcGIS Online a private account shows copies of the inventory for Yambol and Sliven (`LESO_BAZA_*`), without a licence.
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
### Czechia: Konsolidovaná vrstva ekosystémů 2025 (KVES), AOPK ČR

- **To load it**: make an account at <https://idm.nature.cz/idm/#/registration>, open <https://data.nature.cz/ds/145>, "stáhnout data", tab "Kraje", put the 14 zips in `data/maps/`, then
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
### Romania: habitats in the management plans of protected areas, Ministry of Environment

- `python -m treemaps.import_woods romania`: 38 pages, 54 MB, two minutes to download and six to load. The ministry's INSPIRE service `HB_planManagement_view` (version of April 2024)
  gives polygons with a habitat code of the EU's directive. Only some protected areas: 1.06 million of the 7.04 million hectares of forest (national inventory, 2013-2018).
  The service has nothing for Bucegi, Retezat, Semenic, Letea or Babadag.
- Terms: the [record on geoportal.gov.ro](https://geoportal.gov.ro/metadata_manager_v2/rest/metadata/item/1686212590648r8144069666490401/html) links to the EU's "noConditionsApply": "No conditions
  apply to access and use." The download service (WFS) says the same: "Fees: no conditions apply", "AccessConstraints: None". No credit is asked for; we give it. There is no page of terms with a named licence.
- What names species: the ministry's names of the habitats, without the trees that such a wood may lack according to the national guide of 2014 (address in `woods_sources.py`). 90% of the area.
  *Quercus robur* in the mixed riverside woods (91F0) and *Tilia tomentosa* (91Z0, not in the guide) rest on the name alone. The largest without:
  91M0 (65,932 ha, "pure or mixed" Turkey, sessile or Hungarian oak) and 92A0 (19,581 ha, white willow or white or black poplar).
- A second table has finer names for about 1,000 areas of 9130, 9110, 91M0 and others (such as beech with hornbeam); they are not used.
- Not loaded: thickets of tamarisk (92D0), and heaths, scrub and mountain pine, whose codes do not start with 9.
- Checked: all 37,641 areas there and different; outlines within 0.1% of the stated hectares for 98% of those over half a hectare; 781 of 792 random points with the
  same type as in the original; the beech wood of Luncavița, the black pines of Domogled and the spruces of Ceahlău where they should be. 1,335 areas that come twice are loaded once. Others
  still overlap in part, mostly with the same type: about 0.3% of the area. Not looked at in a browser.
- Not usable: the "Forest Map of Romania" by ecosystem types of INCDS Marin Drăcea (1:100,000, images of 2000) and its map of lime and black locust woods have only a description on
  geoportal.gov.ro, with "otherRestrictions" and no address of the data; ask INCDS. The national inventory (<https://roifn.ro/site/date-brute/>) gives sample plots by county since cycle IV, not
  outlines; it asks to be cited, but names no licence, and the page ends with "Toate drepturile rezervate". geo-spatial.org lists no
  forest map. data.gov.ro was closed for maintenance on 30 December 2026: look there again.

### Québec: Carte écoforestière à jour, MRNF

- `python -m treemaps.import_woods quebec`: 53 sheets, about 12 GB zipped. Seven more in the far east (11M, 11N, 12K to 12N, 22P) have no table of tree shares, only codes of groups, and are left out. The ministry's server gives between 20 and 500 kB/s, so expect hours. CC BY 4.0, stated on
  <https://www.donneesquebec.ca/recherche/dataset/carte-ecoforestiere-avec-perturbations>. South of the 52nd parallel, public and private land; cities are blank.
- The species are in a table of their own, with their share of the basal area by storey. The importer takes the main storey, and the species with 20% or more. Codes for
  groups ("épinettes", "peupliers", "feuillus indéterminés") name none. A few old stands (inventory 3) have only a group code of another kind, and name none.
- Neighbouring stands of the same type and trees are joined within squares of 4 km, as in Finland: on three sheets 243,007 stands became 85,146 woods.
- Checked on sheet 31G: 147 random points against the original read with GDAL, all with the same species.

### Russia (looked at on 30 December 2026)

- **Observations.** Europe's export holds 231,341 squares of Russia, 133 genera, 443,793 records: all but 336 lie between 19 and 67° E, as GBIF's continent EUROPE ends at the Urals.
  Of Russia's 4.74 million open plant records 1.90 million are in Asia, and not in our copy. So Russia is in `ELSEWHERE`, with a query of its own for the whole country and all plants.
- `load` gives each genus of a country to one export only: Russia's own replaces the part from Europe's, and loading Europe's again skips what Russia's has.
  `RUSSIA_IN_EUROPE` in `treemaps/areas.py` says how far east the map of Europe goes.
- Checklist: five regions of European Russia, the North Caucasus, Siberia and the Far East. Kaliningrad is under the Baltic States (BLT) and Crimea under KRY, which is with Ukraine here,
  as GBIF gives its records the country code UA.
- After loading: much of Siberia and the Far East comes from dots on printed maps ("Flora of Siberia", "Vascular plants of the Soviet Far East") and from lists of
  local floras, both placed vaguely. Four points that only mean "in Russia" are in `NOWHERE`.
- **Woods, the official map:** the public forest map of the Federal Forestry Agency (Rosleskhoz), <https://pub.fgislk.gov.ru/map/>, part of the state system ФГИС ЛК. It has the stands
  (лесотаксационные выделы); according to the authors of [a QGIS plugin](https://plugins.qgis.org/plugins/NL_FGISLK_Layers/) each comes with its main tree (`tree_species`). No licence is on the page, only "НСПД Ⓒ".
  The [Forest Code, article 93.7](https://www.consultant.ru/document/cons_doc_LAW_64299/5080283e1d8b648c1c222a65193c6f54d3038470/), leaves the rights to the agency, and data from the register are given for a fee
  to all but a list of bodies: "предоставляются за плату". The page also limits what can be asked at once. Not without a written permission from Rosleskhoz (Pyatnitskaya 59/19, Moscow).
- The agency's own site, <https://rosleshoz.gov.ru/opendata/>, says "Материалы сайта публикуются по лицензии Creative Commons Attribution 4.0 International License", but that is another site, and its 38 open
  datasets are tables, without maps.
- **Research maps:** [Map of Russian forest for the year 2009](https://zenodo.org/records/6056054) (Schepaschenko and others, IIASA), CC BY 4.0, main tree on a grid of 150 m: a raster, modelled from
  regional statistics and satellite images. The best candidate, now that the importer can read rasters.
  [Land Resources of Russia](https://databasin.org/datasets/fcfd2ca292954b3eb91f7edc1118834f/) (IIASA, 2002, scale 1:1 million): "© 2002 Copyright", with acknowledgement asked for but no permission to reuse stated; the download
  needs an account. The maps of the Space Research Institute (IKI): no download or licence found. Global Forest Watch: no dataset with Russian leases or species in its public list.
### Ukraine: stands of Ukrderzhlisproekt (looked at on 30 December 2026)

No open map found that gives today's woods with their species. The right one exists, but not for the public:

- **Map of stands** (квартально-видільна мережа) of the state forest planning association Ukrderzhlisproekt, in <https://gis.lisproekt.gov.ua/portal/apps/sites/#/gis-lisproekt>. The forest agency's
  [report for 2025](https://forest.gov.ua/storage/app/sites/8/uploaded-files/publicnii-zvit-golovi-2025.pdf) (3.4.4) says stands can be looked at and exported there. Without an account the front
  page opens, but the pages tried behind it (cadastre prototype, self-sown woods, forest inventory, felling, forest works) answer "You do not have permissions to access this resource". Only borders of oblasts,
  districts and communities, and places to visit, are public. No licence is stated.
- **Geoportal "Forests of Ukraine"**, <https://forestry.org.ua/mv>: "Авторизований доступ до лісових ресурсів та публічний до рубок, місць відпочинку та пожеж", so stands need an account.
- **National geoportal**, <https://nsdi.gov.ua/login>: CC BY 4.0, but closed to private persons and companies in wartime: "на період воєнного стану та протягом одного місяця після його припинення
  або скасування обмежено доступ фізичних та юридичних осіб приватного права, суб'єктів господарювання, що належать до державного сектору, до публічної частини національного геопорталу."
- **Open-data portal**, <https://data.gov.ua>: the forest data found are CC BY tables without outlines. The [cadastre](https://data.gov.ua/dataset/9990cd12-3f53-42ba-8d4b-c0f333ab6b62) has totals by oblast. The
  [list of sanitary measures](https://data.gov.ua/dataset/8ce0f975-8962-410f-a905-d90539e2f014) gives the species of stands ("10АКБ"), but only of those with planned felling, and places them by compartment number.
- **Inventory by satellite 2023**, <https://nfi.lisproekt.gov.ua/rs-inventory/>: 20 m pixels, which the importer cannot read, in seven classes of dominant trees:
  pine, spruce with fir, oak, beech, hornbeam and two mixed groups. The site gives totals by region; no download of the map and no licence found.
- `https://data.forest.gov.ua` is behind a check against automated requests, so what it holds is not known. The open data of Lviv oblast (`data.loda.gov.ua`) refused our requests.

The national geoportal is closed because of the war, the others give no reason. Look for no way round, and use no copies from elsewhere. What the user can do: open `data.forest.gov.ua` in a browser, and write to Ukrderzhlisproekt
(office@lisproekt.gov.ua) for the outlines of stands with their main species, under CC BY 4.0 and with commercial use named, now or when martial law ends.

### Portugal, Iceland, Switzerland, Austria, Belgium, Turkey (1 January 2027)

- **Portugal**: [Carta de Uso e Ocupação do Solo 2025](https://dados.gov.pt/datasets/carta-de-uso-e-ocupacao-do-solo-cos-serie-2-2018v4-2025v1), Direção-Geral do Território, December 2026, "cc-by" on dados.gov.pt. Mainland only.
  Loaded: 388,863 woods, 3,639,460 ha, exactly the sum of the publisher's own hectares; 86% name a tree. Terms, from the record: "Licença de utilização - CC-BY-4.0 […]. Em qualquer utilização ou divulgação da informação, deve ser
  atribuída a respetiva autoria à Direção-Geral do Território (DGT), através da menção «Fonte: Direção-Geral do Território (DGT)», acompanhada da referência à licença CC BY 4.0 e da indicação de eventuais alterações efetuadas à informação."
  - Montado (classes 4, pastures and fields under trees, 724,827 ha) counts as woods. Without a tree: other broadleaves 244,347 ha, other oaks 167,953, other conifers 34,080, acacias 31,659.
  - "Eucalipto" is taken for *Eucalyptus globulus* (974,904 ha): the map does not say it, [florestas.pt](https://florestas.pt/conhecer/as-especies-florestais-mais-comuns-da-floresta-portuguesa/) does.
- **Iceland**: Land og skógur, service `https://gis.is/geoserver/land_og_skogur/wfs`. Loaded: 48,132 woods. **A doubt to settle before charging money**: the [record](https://gatt.natt.is/geonetwork/srv/api/records/%7BCA9E0748-7B39-4651-9B5F-157792F019D8%7D)
  says "Attribution 4.0 International (CC BY 4.0)", and right after it "Ekki er heimilt að selja gögnin til þriðja aðila" (the data may not be sold to third parties). CC BY allows it. Ask landupplysingar@landogskogur.is.
  - `raektad_skoglendi`, planted woods: 51,573 areas, 53,262 ha, about 9,000 of them copies of an outline with another genus. The letters are explained in the official catalogue
    [510 Skógrækt](https://utgafa.ni.is/landupplysingar/gagnalysingar-fitjuskrar/510skograekt_skograektin_lmi_04012023.pdf): they are genera. `ICELAND` in `woods_sources.py` names a species where the reports of the forest service say that one
    prevails (birch, pine, larch, poplar, rowan). Pine and larch are the least certain. Spruce, willow, alder and fir name none.
  - `natturulegt_birkilendi`, natural birch: 45,694 ha of woods, loaded; 98,546 ha of scrub (birkikjarr) left out, as by our rule it is not woods.
- **Switzerland**: the WSL's [map of 15 dominant species](https://ckan.opendata.swiss/de/dataset/tree-species-map-of-switzerland) (10 m, 2020, also as GeoPackage) fits best, but "Access will be granted upon request": the letter is a draft in the user's Gmail. Its licence is CC BY-SA, which would bind what we derive from it.
  Cantons publish maps of stands as open data: [Thurgau](https://ckan.opendata.swiss/dataset/forstliche-bestandeskarte) names the main species; St. Gallen, Zürich (a viewer only) and
  [Jura](https://ckan.opendata.swiss/dataset/plan-de-gestion-forestiere-peuplement-forestier) (source to be named, 24 MB) have maps of stands whose species were not checked: the servers of Thurgau and St. Gallen did not answer. Glarus gives stages of growth only.
- **Austria**: the BFW's map of tree species has 26 classes, 64% right over all, but what is described for download has [4 classes](https://inspire.lfrz.gv.at/000605/ds/BAK_Beschreibung_4Klassen.pdf), such as conifer and broadleaved: of no use here.
  No licence found. The letter to the BFW, asking for the 26 classes and written permission, is a draft in the user's Gmail.
- **Belgium**: Flanders' [Bosreferentielaag 2000](https://www.vlaanderen.be/datavindplaats/catalogus/bosreferentielaag-2000) has a species code for each wood (`BMS`), but taken over from the survey of 1990. Terms: "De gegevens zijn beschermd door het
  auteursrecht", with the rules of GDI-Vlaanderen and "Bron: ANB". Wallonia: the University of Liège published a [map of species for 2021](https://orbi.uliege.be/handle/2268/347553) in 2026; no download or licence found. The region's server could not be read.
- **Turkey**: no open map of the forest service's stands (meşcere) found. 240,316 records in GBIF, 145,339 open, 135,099 of these in Asia.
- **For gaps anywhere in Europe**: [ForestPaths](https://zenodo.org/records/13341104), CC BY 4.0, 10 m, 2020: only genera (larch, spruce, pine, beech, oak), an early version "still undergoing validation".

### North America (looked at on 30 December 2026)

- **Observations**: open plant records are 14.4 million for the US, 3.2 for Canada, 3.7 for Mexico. Leaving out CC BY-NC loses some 62 to 65% of the records of tree genera in the US and
  Canada, 26% in Mexico. The query for Mexico would be `docs/gbif-export/cn.sql` with `MX` as the country. Checklist codes: CA = ABT BRC LAB MAN NBR NFL NSC NUN NWT ONT PEI QUE SAS YUK;
  MX = MXC MXE MXG MXI MXN MXS MXT; US: see `treemaps/areas.py`.
- **Canada, woods**: the best. Polygons with species and shares: Québec (above), [British Columbia](https://catalogue.data.gov.bc.ca/dataset/2ebb35d8-c82f-4a17-9c96-612ac3532d55) (OGL-BC, 6.5 million polygons),
  [Ontario](https://www.arcgis.com/home/item.html?id=9de0dad6f1b3435eb46df8ee49f4ecfd) (OGL-Ontario). The last two are File Geodatabases: convert with `ogr2ogr`. New Brunswick, Yukon and Nova Scotia
  look good too, but the user has to read their licences first (pages with a check for humans).
- **United States, woods** (looked at again on 31 December 2026): no national map with outlines, but there are official ones for parts of the country. None is loaded.
  - **Michigan**, the best start: [stands of the state forests](https://www.arcgis.com/home/item.html?id=eb102ed1dbb84da1ae85989093027709), 159,537 areas, 4.0 million acres, open ground included. Terms: "This dataset is a public
    record and, as more fully described below, there are no restrictions on the use, reproduction, or distribution of this dataset." `CoverType` has 176 codes: their names are in the MiFI manual, not yet read,
    so it is not known how many name one species.
  - **California**: the Forest Service's [Existing Vegetation, Region 5](https://catalog.data.gov/dataset/existing-vegetation-region-5-map-service) (CALVEG), polygons from images of 1998 to 2015. data.gov gives CC0 for it.
    Its types are partly one species (Douglas fir), partly mixtures ("Mixed Conifer - Fir"). Fields and size not seen, as the server did not answer.
  - **Minnesota**: [stands of the state forests](https://gisdata.mn.gov/dataset/biota-dnr-forest-inventory), 190,985 areas, of which 145,160 with 3.79 million acres name the main species in words. The best data, but no
    terms were found with it, and the agency's general licences forbid passing data on or commercial display. Only with a written yes.
  - **TreeMap 2022** (RDS-2025-0032, 4.5 GB, 30 m, lower 48 states): "can be used without additional permissions or fees". A model that puts the most similar inventory plot on each pixel: good for a region, not for one wood.
  - Not seen: Washington (RS-FRIS), Wisconsin, and the Forest Service's other regions. Its web sites refuse automated requests (403), so the user would have to download from there.
- **United States, counts** (31 December 2026): 14.7 million open plant records. Open share by genus: *Acer* 68%, *Quercus* 46%, *Carya* 37%, *Pinus* 26%, *Pseudotsuga* 21%. New York City's street trees are in it three times
  (1995, 2005, 2015; 1.65 million records): only 2015 is asked for.
  The query names 578 genera: the 561 of Kew's trees there, and 17 more in which GBIF has some of the 2,098 species (*Morella*, *Alloberberis*, *Chloromeles* ...). Alaska and Hawaii are in, Puerto Rico and the
  other territories are not: GBIF gives them country codes of their own. Eight middles of the country and of states, looked at on 1 January 2027, have no specimens piled on them.
- **Inventory plots** need an importer of their own. Québec CC BY 4.0. US [FIA](https://catalog.data.gov/dataset/forest-inventory-and-analysis-database) is CC0 on data.gov, to be downloaded by the user, with plots moved by up to a mile and up to 20% of the private ones swapped:
  never show them as exact. Canada's MAGPlot is only good to 10 km.
- **Mexico**: the INFyS inventory is good, but the only terms found allow personal use only. Not without a written answer from CONAFOR. INEGI's map names genera, not species.
- **Leaves**: each US genus has one since 1 January 2027, of the shapes there were. Missing for 566 genera of Mexico, counted before that.
