# Treemaps

**Explore** lists recorded trees in the visible map as you pan and zoom. Larger views use coarser grid cells.
Tap a species or search for a genus to focus the map. **All trees in view** clears the filter.

A genus map colours each species separately,
with observations (GBIF) next to forest-inventory plots (EU-Forest) and a check against Kew's plant checklist.

**Nearby** uses a fixed search radius and shows every tree species recorded around you, or around a point you tap, as a tag cloud or a list.

Tap a **park icon** for trees to look for and an official visitor guide. The [park list](PARKS.md) explains the conifer and broadleaf icons.

Each species has a **leaf icon**, beside its name and on the map, where more leaves appear as you zoom in.

It covers Europe, country by country, and opens on Italy. It is a web service with a JSON API
and a mobile-friendly page that uses it, so an Android app can use either.

## Run

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m treemaps.build_data        # downloads 120 MB, builds data/trees.sqlite (130 MB)
.venv/bin/uvicorn treemaps.app:app --port 8000 # http://localhost:8000
.venv/bin/python -m pytest -q
node --test tests/*.mjs                       # identification logic and copies of observations, Node.js 22.7+
```

The tree genera of Europe come from our own copy of the GBIF records (squares of about 1 km, no live requests); any other genus is read live.
To load an export, then restart the service (about 4 minutes for Europe and 9 more to prepare the leaves of all areas, 3 GB of memory, 4.4 GB on disk and 2 GB for `data/wide.sqlite`; needs twice that space while loading):

```sh
.venv/bin/python -m treemaps.import_gbif 0026188-261214114630708
```

**All downloads are listed in [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md)**, with their addresses, checksums and the GBIF queries. To free space, delete `data/maps/`
and `data/gbif-exports/`: the app does not use them, and `python -m treemaps.data_sources --fetch` gets them back.

To make a new export, log in at <https://www.gbif.org/occurrence/download/sql>, submit `docs/gbif-export/europe.sql` (all 228 tree genera
of Europe), and use the download key from GBIF's email. `python -m treemaps.export_query WORLD some-folder` writes the six queries for the
whole planet. Loading a genus again replaces it, within Europe or within the other country that the export is about.

`docs/gbif-export/europe-more.sql` asks for the dwarf fan palm and the Leyland cypress, which the first export lacked, and for trees that GBIF has in a genus unknown to Kew: above all the faya tree of the
Azores, Madeira and the Canaries, and two southern beeches. It is loaded after the first and adds to it.

China has an export of its own, made with `docs/gbif-export/cn.sql` (one query for all plants; the import keeps the genera with trees):

```sh
.venv/bin/python -m treemaps.import_gbif 0026638-261214114630708
```

Its open records are mostly herbarium specimens. Few state how exactly they were placed, and many sit on the middle of a county or a mountain range, so
single squares hold hundreds of species. Four squares that only mean "somewhere in China" are left out (`NOWHERE` in `treemaps/import_gbif.py`).

Canada, Russia, Turkey and the United States have theirs too: `ca.sql`, `ru.sql`, `tr.sql` and `us.sql` in the same folder, keys in `treemaps/data_sources.py`.

Europe's export holds Russia only as far as the Urals. Russia's own takes the place of that part, and loading Europe's again leaves it alone. The map of Europe shows Russia
as far as 67° E.

Turkey, like Russia, is partly in Europe: the map of Europe shows what lies north-west of the Dardanelles and the Bosporus.

The United States are the 50 states and Washington, without Puerto Rico and the other territories. The query names the genera with trees, and leaves
out New York's street-tree counts of 1995 and 2005, as that of 2015 is there. The checklist goes by state, but the map of the country calls native what is native in any of them.

To open it from a phone on the same network, add `--host 0.0.0.0` and browse to this computer's address.
Browsers tell a page your location only over HTTPS or on localhost. For a phone, make a certificate of your own (put in this computer's address) and serve
the same pages on a second port. `TREEMAPS_HTTPS_PORT`, set for both services, lets the plain page link to the secure one:

```sh
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 825 -subj "/CN=Treemaps" \
  -addext "subjectAltName=DNS:localhost,IP:192.168.1.10" -keyout data/https.key -out data/https.crt
chmod 600 data/https.key
export TREEMAPS_HTTPS_PORT=8443
.venv/bin/uvicorn treemaps.app:app --host 0.0.0.0 --port 8000 &
.venv/bin/uvicorn treemaps.app:app --host 0.0.0.0 --port 8443 --ssl-keyfile data/https.key --ssl-certfile data/https.crt &
```

The browser warns once that it does not know who made the certificate. A public site needs one from a recognised authority instead.
Without a location, "Trees here" and the simple view open at the point you tapped last.

**The simple view** shows only names over the whole screen: the genera or species around you, the most widespread first. Tap a genus for its species, and a
species for its map; the browser's back button returns to the names. Open it from "Trees here" or with `/?simple=1`. It comes back next time, until you
press "Map". Names are ranked by the larger of two shares: of the 1 km squares nearby with the tree on record, and of the area in mapped woods where it is
a main tree. This says how widespread a tree is, not the chance of meeting it, and in towns garden trees come first, as people often photograph them.

The page opens where you left it: same genus, area, centre and zoom, and the same point if "Trees here" was on. This is remembered in the browser only,
so each browser or phone has its own. A link to another genus or area starts with the whole area.

The outlines of woods, for France, Spain, Portugal, Iceland, Slovakia, Finland, Norway, Sweden, Germany, Québec, Ontario, British Columbia, eight Italian regions and some protected areas of Romania, are optional. To load them, then restart the service (43 GB to download, 22 of them for Finland and 12 for Québec, then about two hours and 10 GB on disk; needs twice that space while loading, 6 GB more for Finland's largest province, `bsdtar` for France, and GDAL's command-line tools for Germany and Sweden, tested with version 3.13).
Norway adds 4.4 GB to download, 45 minutes, and 1 GB on disk. Its maps are in Esri's format, so it needs `ogr2ogr` from GDAL, built with SpatiaLite. What that
makes of them stays with the downloads in `data/maps/`, which may all be deleted afterwards.
Ontario and British Columbia add 12 GB to download and 13 GB of converted files, and need GDAL 3.11 or later, whose `gdal vector simplify-coverage` thins their outlines
without opening gaps between neighbours; each conversion may take 4 GB of memory, and four run at once:

```sh
.venv/bin/python -m treemaps.import_woods                  # every map
.venv/bin/python -m treemaps.import_woods veneto lazio     # only these; the others already loaded stay
```

A page can be linked directly: `/?genus=Pinus&area=EUROPE`.

To add a country, follow [ADD_COUNTRY.md](ADD_COUNTRY.md).

## Main navigation

[Roadmap and quick reference](ROADMAP.md)

The main navigation opens **Explore**, **Nearby**, **Forests**, **Identify** and **Saved**. Open a species' **Details**
to see its checklist names, range, local records when available, and mapped woodland evidence. Copy the species link
or save the species on this device to find it under **Saved**.

## Identify a tree without knowing its genus

Open **Identify → By sight** (**Identifica → A vista** in Italian) and say where the tree is. From **Nearby**,
**Identify by sight** starts from the place shown there.
Pick the illustrated traits you can see, in any order. For example, try a simple leaf, opposite leaves on
the twig, five pointed lobes and winged fruit. Tap a choice again to remove it. Skip uncertain clues.

The list ranks trees by the number of matching traits, preserving the local ranking for ties. Species with
missing information remain visible. **Show conflicts** brings back trees whose typical traits differ from
your choices. **Photos and details** opens the species profile, and **Record observation** keeps the tree with its place. The same illustrated controls
work in newly downloaded offline guides, with no network or photo upload required.

These traits describe typical specimens and coverage varies. The [trait rules](treemaps/traits.py) use
the [lookalike descriptions](docs/LOOKALIKES.md) and selected leaf arrangements from
[NDSU Extension’s tree key](https://www.ag.ndsu.edu/extension-aben/trees/documents/key-to-trees-and-shrubs-of-nd).
A full match means all selected traits agree. Several species may match.
Selecting a lobe shape excludes known compound leaves and needles. **Check next** suggests the
trait that distinguishes the most remaining pairs with known values. **Skip** sets that
suggestion aside until you clear the clues. Both features work offline.

## Similar trees and photos

The card of a leaf on the map and the species **Details** show photos from GBIF, fetched when the page is opened: only
photos that are themselves under CC0 or CC BY, each with its author and licence, those taken from May to October first.

**Similar trees** shows trees recorded within 20 km first and lets you include planted trees.
The comparison shows its coordinates and keeps the original photo, leaf or Nearby point when you open
Details. For species shared by two places, choose which place to use in the shared list.
The 20 km search excludes records with stated uncertainty greater than 20 km.
Under **Compare → What can you see?**, choose leaves on the tree, fallen leaves, buds, twigs, bark, fruit or cones,
or flowers. Matching clues move to the top of each comparison. All clues remain available year-round.
For example, compare the edges and veins of fallen beech and hornbeam leaves, then check the buds on the tree.
The leaf may have come from a neighbouring tree.

**Step by step** narrows the species of the same genus expected there. Choose **I can’t tell** to keep both
possibilities open. Later questions can narrow one group at a time. Open **Possible species** to see the shortlist
so far, or tap an earlier answer to change it.

The descriptions in [treemaps/lookalikes](treemaps/lookalikes) are in English. The [Italian drafts](treemaps/lookalikes/it)
cover 160 species across twelve genera, including complete keys for pine, spruce, fir, larch, elm, lime, beech, hornbeam, chestnut and ash,
plus selected paths for oak and maple. Missing translations fall back to English. Online and offline comparisons share the same drafts. See
[docs/LOOKALIKES.md](docs/LOOKALIKES.md) for the format, sources and gaps. They were written with the aid of AI
and no botanist has checked them yet.

## Plan a walk and record a sighting

In **Nearby → Filters and tools → Plan a walk**, choose **Draw**, tap points on the map and select **Find trees**.
Alternatively, **Import GPX** accepts a single track segment or route. Only longitude and latitude
are sent to the Treemaps server for the search. If every point has an elevation, the profile shows
metres against kilometres. Tap the profile or a section heading to highlight that stretch and its
recording cells. **Download walk** saves a standalone HTML guide with section lists and sources.

The walk can be up to 100 km and 20,000 points within ±85° latitude. Split tracks crossing the
date line. Each kilometre lists local occurrence cells with centres within 1 km of that section,
excluding records with reported uncertainty over 1 km. A species may occur in multiple sections.
A blank section means no matching records. No external elevation service is used.

Open a species profile to find the nearest recorded squares to the current map centre. The search uses the local
occurrence database, includes matching scientific synonyms and looks within 100 km by default. Choose a result to
see its grid cell outlined on the map. Distances are measured to cell centres and individual trees may be anywhere
within the recorded area.

Use **Record observation** in a profile or **Saved → Add observation** to keep a dated note. Adding the map centre
or your own position is optional, and so are up to five photos, made smaller and without their hidden information.
You can edit or remove your entries under **Saved**. They are stored in the browser on this device and are separate
from the public occurrence data. Clearing site data removes them, so **Save a copy** now and then: **Load a copy** adds
what is missing, here or on another device, photos included. **Save as a table** writes a CSV file for a spreadsheet.

**Share on iNaturalist** under an observation explains how to give it to others: Treemaps sends nothing, it opens the
site and lets you take along the photos and the text. Observations confirmed there under CC BY or CC0 reach GBIF, and
this map when its copy of the records is next loaded.

## Search and discover trees

Search by genus, family, scientific species name, synonym, available common name or supported map area. Search handles accents, partial words and many one-letter typos. Species search uses the global checklist,
with common names from the local occurrence database when installed. Select a species to open its map. Copy the address
to share it, for example `/?genus=Quercus&area=IT&species=Quercus%20ilex`. Change the area if you want to check another region.

In **Nearby**, use **My location** or move the map and press **Search this map area**. The field guide opens as a ranked
list, with leaf illustrations and the name cloud also available. Filter the list by common or scientific name,
native status, or trees identified as main species in mapped woods.

The list shows recorded squares and the estimated share of the search area where mapped woods name the species as a
main tree. Open a species' map by selecting its name, or choose **Details** for its field guide entry.
Use **Filters and tools → Download offline guide** to export the current results, leaf illustrations and sources as a standalone HTML file.
Use **Save this area** in Nearby to keep the interactive map, trees, details and comparisons for 10 km around the selected point.
Open or manage those areas under **Saved → Offline areas**.
The download also includes side-by-side comparisons for documented pairs in the local list.
Open the file in a browser to read and search the guide without a connection.
The page is in Italian when the browser prefers Italian, in English otherwise. Forest types, and the terms of the data sources, stay in the language of the source.

## Explore forests

Open **Forests** and zoom in to see the woodland outlines from the installed maps. Tap a shaded area or use
**Inspect map centre**. A selection shows the forest type, source, mapped area and any main species named by the source.
Select a species to see its distribution, or use **Trees recorded nearby** to look up trees around the selected point.

**Mapped regions** lists the available maps. Coverage and detail vary by source. Some maps describe a forest type
without naming any species. On a server without woodland maps, install the desired regional data with
`python -m treemaps.import_woods` and restart the service.

## Use it without signal

Open **Nearby**, choose a place and then **Use without signal → Save this area**, in the map menu or under **Filters and tools**
(**Usa senza segnale → Salva questa zona**). It keeps on the device, in 15 to 60 MB, the trees within 10 km, with their details and comparisons, the
map with its leaves, roads and names, in every theme, and the page itself. Without signal, open the same address: **Nearby** shows the trees on record around your position, from the
nearest of 49 saved points, and says so. **By sight**, observations and following your location work too. Photos of trees,
Explore, Forests and the map of one genus need a connection, and the map is coarse outside the area. With little signal the saved copy takes over after some seconds.

Browsers keep a page only if it comes over HTTPS with a certificate they trust, or from `localhost`. A certificate you made yourself, accepted by hand, is not
enough, and the Android app has the same limit. Nothing is installed in the browser until somebody saves an area, and removing the last one clears everything.
OpenFreeMap [allows](https://openfreemap.org/tos/) saving an area of its map: at most 3,000 pieces and 50 MB each time, 4 at once, started by the person. The code keeps to that: in a large city
only the centre gets the finest pieces.
The parts are `web/saved-areas.js`, `web/sw.js` and `/api/v1/area`.

## Identify a tree from photos

Open **Identify → From photos** and take or upload up to five photos of the same tree. On phones the browser asks for the native camera
with the rear lens preferred. The browser and operating system decide which camera or picker opens. Desktop webcam capture
needs HTTPS or localhost. Try combining a leaf close-up with bark, flowers or fruit.

Review the previews and press **Send to Pl@ntNet**. The browser removes embedded metadata including GPS, resizes each JPEG
to at most 1500 pixels on its longest side, and sends the photos as one identification request through Treemaps.
Select a suggestion to open its map. **Photo results** returns to the same candidates without another request.
**Start over** clears the current photos and results.

Compare with nearby records using the device's current location or a point you choose on the map. You can also choose
**Without location**. Treemaps rounds the coordinates to three decimal places for the nearby records lookup.
Pl@ntNet receives the photos and language preference. Each suggestion keeps its photo score and shows any geographic
evidence available, including recorded squares, mapped woodland share, and whether the selected stand names the species.
You can sort by photo score or nearby evidence. Photo identification also works when nearby records or location
permission are unavailable. **Record observation** keeps a suggestion with the photos and the place, and
**Record without identifying** keeps the photos alone.

Create a [Pl@ntNet API key](https://my.plantnet.org/) and write it in the file `data/plantnet.key`, which git ignores: it works at once,
without a restart. Or set `PLANTNET_API_KEY` in the server environment before starting Uvicorn. Keep the key out of source control and
browser code. Without a key **Identify** shows only the way by sight, with a link to Pl@ntNet's own app; photos can still be kept with an observation.
The [free plan](https://my.plantnet.org/pricing) allows commercial use up to 500 identifications per day across the account.
Higher commercial volumes require a [paid agreement](https://my.plantnet.org/terms_of_use).

One key serves everybody who uses the server, so with `TREEMAPS_PUBLIC=1` each person gets 5 identifications a day (counted in the browser) and each
network address 20 (counted on the server, as several people can share one). The numbers are in `treemaps/visitors.py`. Days begin at midnight UTC, like
Pl@ntNet's. When the share is used up, the page offers the way by sight and Pl@ntNet's own app. A private server has no such limit.

## Open it to everybody

Everything above is for you and the people you trust. For a server that anybody can reach, set two variables:

```sh
TREEMAPS_PUBLIC=1 TREEMAPS_CONTACT="Name or company, name@example.org" \
  .venv/bin/uvicorn treemaps.app:app --host 127.0.0.1 --port 8000
```

- Each visitor gets an allowance of requests (`treemaps/visitors.py`): ample for using the map, too small to copy all of it. One too many is answered 429.
- The map shows only our own copy of the records: no whole world, and not the few rare genera that are read live elsewhere. So visitors' browsers ask GBIF for photos only.
- The server writes no log of requests. The notice at `/privacy` says so, names the contact, and is the address to give to app stores. It starts only with a contact.

Keep it behind a web server on the same computer that has a recognised certificate. That one must keep no log of requests either, or the notice is wrong. With
[Caddy](https://caddyserver.com), which gets the certificate by itself and keeps no such log unless told to:

```
trees.example.org {
    request_body {
        max_size 12MB
    }
    reverse_proxy 127.0.0.1:8000
}
```

Use one process: each would count visitors on its own. Do not let port 8000 be reached from outside.
It uses several processors even so, as the database works beside the program. For some seconds after a start, the first searches are slow.

## API

Interactive documentation is at `/docs`, the OpenAPI schema (for generating a Kotlin client) at `/openapi.json`.

| Endpoint | Returns |
|---|---|
| `GET /api/v1/area?lat=43.8&lon=11.3&lang=en` | all that the page shows about the trees within 10 km, to keep for use without signal: answers of `/trees` for 49 points, and of `/species/profile` and `/similar` for each species |
| `GET /api/v1/app` | the files of the page and a `version` that changes with them, to keep the page for use without signal |
| `POST /api/v1/identify?lang=en` | one raw `image/jpeg` or a JSON array of 1–5 base64 JPEG strings, up to 8 MiB decoded, returns suggestions with name, common_names and score |
| `GET /api/v1/search?q=holm+oak&lang=en` | tree species matching a scientific name, synonym or available common name |
| `GET /api/v1/forests` | available forest maps, attribution, and the outline tile template |
| `GET /api/v1/forests/at?lat=43.77&lon=11.25` | the mapped forest at a point, or null |
| `GET /api/v1/forests/{wood}` | details for a woodland polygon selected from the outline tiles |
| `GET /privacy` | the privacy notice as a page, in English and Italian |
| `GET /api/v1/areas` | the world, Europe and its countries, China, Canada, Russia, Turkey and the United States, with bounding boxes |
| `GET /api/v1/genera?area=IT` | tree genera in the area, with Italian and English names |
| `GET /api/v1/genera/{genus}/species?area=IT&bbox=w,s,e,n&lang=it` | species with counts, status, common names, and tile URLs |
| `GET /api/v1/genera/{genus}/sources?area=IT` | every dataset to credit, for genera in our own copy |
| `GET /api/v1/records/{z}/{x}/{y}.mvt?genus=Quercus&area=IT` | our own copy as vector tiles |
| `GET /api/v1/leaves/{z}/{x}/{y}.mvt` | one point per species and neighbourhood with its `size` and `room`, from zoom 5 (one genus: 8), for drawing leaves; add `genus=Quercus&area=IT` for one genus |
| `GET /api/v1/view?bbox=11,43,12,44` | species ranked by occupied cells in the visible box, with grid step in hundredths of a degree |
| `POST /api/v1/walk` | JSON array of longitude/latitude pairs, returns kilometre sections with recording cells and names |
| `POST /api/v1/guide-pairs?lang=it` | JSON array of accepted names, returns documented local pairs and sources |
| `GET /api/v1/trees?lat=43.77&lon=11.25&lang=it` | every tree species around a point, of any genus; `radius_km` is chosen if left out |
| `GET /api/v1/species/nearest?name=Quercus+ilex&lat=43.77&lon=11.25` | nearest recorded grid cells with counts, survey flags and distances in km |
| `GET /api/v1/species/profile?name=Quercus+ilex&area=IT` | checklist-backed species details, synonyms, native range and mapped woods |
| `GET /api/v1/similar?name=Quercus+rubra&lat=45.65&lon=13.78` | trees easily confused with a species around a point, their differences, and a key |
| `GET /api/v1/pictures?name=Quercus+rubra` | photos under CC0 or CC BY, with `creator`, `licence` and the GBIF record |
| `GET /api/v1/tree?name=Quercus ilex&lat=45.65&lon=13.78` | one species: names, family, squares per country, and its records in the square around a point |
| `GET /api/v1/genera/{genus}/relatives?of=Larix decidua` | the tree species of a genus in the whole world, most recorded first, and where each is native |
| `GET /api/v1/densest?name=Larix sibirica` | the place in the world where a species is most recorded, within its native range |
| `GET /api/v1/near?genus=Quercus&lat=45.65&lon=13.78&radius_km=5` | species recorded around a point |
| `GET /api/v1/woods/{z}/{x}/{y}.mvt?species=Fagus sylvatica` | woods with the species among the main trees, as vector tiles (polygons, zooms 7 to 13); the species list says in which regions (`woods_in`) |
| `GET /api/v1/inventory/{z}/{x}/{y}.mvt?genus=Quercus&area=IT` | forest plots as vector tiles |

**Android:** [android/](android/README.md) is an app around the page, for a server of your own. A native one would use MapLibre Native with
the same vector tiles. When `source` is `own`, `layers.squares` holds every species in one tile (properties `species`, `kind`, `total`).
When it is `live`, `layers.records` needs `{key}` replaced with each of a species' `gbif_keys`, and `layers.inventory` holds the plots.

## Data

| Source | Used for | Licence |
|---|---|---|
| [GBIF](https://www.gbif.org) | observations: our own copy for 225 genera ([export of 30 December 2026](https://doi.org/10.15468/dl.cmz233)), and for China ([export of 30 December 2026](https://doi.org/10.15468/dl.4uekpe)), live for the rest | only CC0 and CC BY records are used |
| [EU-Forest](https://doi.org/10.1038/sdata.2016.123) | 588,983 inventory records on a 1 km grid | CC0 |
| [WCVP](https://doi.org/10.34885/egs6-cp24) v16, Kew | accepted names, synonyms, native areas, world-wide | CC BY |
| [WGSRPD](https://github.com/tdwg/wgsrpd), TDWG | rough outlines of the regions in which WCVP states native ranges (`treemaps/regions.json`) | CC BY 4.0 according to [tdwg.org](https://www.tdwg.org/standards/wgsrpd/) |
| [Forest types](https://irdat.regione.fvg.it/consultatore-dati-ambientali-territoriali/detail/irdat/10191/direct), Friuli Venezia Giulia | outlines of woods, undated | IODL 2.0 |
| [Regional forest map](https://www.regione.veneto.it/web/agricoltura-e-foreste/ricerca-forestale-e-cartografia), Veneto | outlines of woods, 2005, by detailed forest type, open woods included; from the Region's [map service](https://idt2.regione.veneto.it/condizioni_utilizzo_geoportale/) | IODL 2.0 |
| [Forest types](https://geodati.gov.it/resource/id/p_TN:920383ad-092c-4f8f-8f8a-1c9db904b36f), Trentino | outlines of woods, 2021 | CC BY 4.0 |
| [Forest map](https://geodati.gov.it/resource/id/r_lombar:7ceabf1c-28b2-4c0b-b4ba-4be3d17afa33), Lombardia | outlines of woods, 2025 | CC BY 4.0 |
| [Regional forest map](https://geodati.gov.it/resource/id/r_piemon:130b499f-3e2d-4388-8cf0-66892cd7ee25), Piemonte | outlines of woods, 2025 | CC BY 4.0 |
| [Forest types](https://geodati.gov.it/resource/id/r_liguri:D.2661), Liguria | outlines of woods, 2025 | CC BY 4.0 |
| [Regional forest map](https://ambiente.regione.emilia-romagna.it/it/parchi-natura2000/foreste/quadro-conoscitivo/sistema-informativo-regionale/carta-forestale-regionale), Emilia-Romagna | outlines of woods, 2025 | CC BY 4.0 |
| [Forest map by types](https://dati.lazio.it/dataset/carta-forestale-su-base-tipologica-della-regione-lazio), Lazio | outlines of woods, 2011, images of 2005 to 2007 | CC BY 4.0 |
| [BD Forêt® V2](https://www.data.gouv.fr/datasets/bd-foret-r), IGN, France | outlines of woods, from aerial images of 2007 to 2018; names trees only for pure stands | Licence Ouverte 2.0 |
| [Mapa Forestal de España 1:25,000](https://iepnb.gob.es/recursos/servicios-interoperables), MITECO, Spain | outlines of woods, regions dated 2011 to 2025, up to three main species each | CC BY 4.0 |
| [Carta de Uso e Ocupação do Solo](https://dados.gov.pt/datasets/carta-de-uso-e-ocupacao-do-solo-cos-serie-2-2018v4-2025v1), COS2025v1, Direção-Geral do Território, Portugal | outlines of woods and of pastures and fields under trees, 2025, mainland only, one main tree each | CC BY 4.0 |
| [Planted woods](https://gatt.natt.is/geonetwork/srv/api/records/%7BCA9E0748-7B39-4651-9B5F-157792F019D8%7D) and [natural birch](https://gatt.natt.is/geonetwork/srv/api/records/%7B5AF2B0EC-47E7-4D88-8821-BF2462674862%7D), Land og skógur, Iceland | outlines of plantations, with up to three genera each, and of natural birch woods | CC BY 4.0, but the same page says the data may not be sold to third parties |
| [Metsävarakuviot](https://www.metsakeskus.fi/fi/metsa-ja-luontotieto/rajapinnat-ja-paikkatietoaineistot/paikkatietoaineistot), Suomen metsäkeskus, Finland | outlines of woods, updated weekly, without most state forests; neighbouring stands of the same trees are joined | CC BY 4.0 |
| [JPRL](https://data.slovensko.sk/datasety/2896fcca-3332-4d1a-a2bc-fd11c21ac538) and [description of stands](https://data.slovensko.sk/datasety/9d34d917-a383-4aa1-845f-cbe4ae92529c), Národné lesnícke centrum, Slovakia | outlines of forest stands, 2025, with the share of each species, from forest management plans of 2016 to 2025 | CC BY 4.0 |
| [Habitats in management plans](https://geoportal.gov.ro/metadata_manager_v2/rest/metadata/item/1686212590648r8144069666490401/html), Ministry of Environment, Romania | outlines of woods by habitat type, in some protected areas only, 2024 | "No conditions apply to access and use" |
| [Skogressurskart SR16](https://kartkatalog.geonorge.no/metadata/27206b9e-4830-4f71-810d-d04c0dc32b59), NIBIO, Norway | outlines of woods, files of October 2026; calculated from laser and satellite data and inventory plots, tells only spruce, pine and broadleaved trees apart | NLOD 1.0 |
| [Tree Species Germany](https://geoservice.dlr.de/web/datasets/treespecies_de_2022), German Aerospace Center (DLR) | outlines of woods by dominant tree, **estimated from satellite images** of 2022; for all states but the next two; cut along [state boundaries](https://gdz.bkg.bund.de) of the BKG, dl-de/by-2-0 | CC BY 4.0 |
| [Baumartenklassifikation NRW](https://www.govdata.de/suche/daten/baumartenklassifikation-nrw0832b), Wald und Holz NRW, Nordrhein-Westfalen | the same, by the state's forest service, **estimated from satellite images** of 2022 and 2023 | dl-de/by-2-0 |
| [Baumarten](https://www.govdata.de/suche/daten/baumarten), ThüringenForst, Thüringen | outlines of forest stands, most surveyed between 2009 and 2020, one main tree each | CC BY 4.0 |
| [Nationella marktäckedata](https://www.naturvardsverket.se/verktyg-och-tjanster/kartor-och-karttjanster/nationella-marktackedata), NMD2023, Naturvårdsverket, Sweden | outlines of woods by dominant tree, **estimated from satellite images** of 2021 to 2023 | CC0 1.0 |
| [Carte écoforestière à jour](https://www.donneesquebec.ca/recherche/dataset/carte-ecoforestiere-avec-perturbations), Ministère des Ressources naturelles et des Forêts, Québec | outlines of woods south of the 52nd parallel, 2026, species with a fifth of the stand or more; neighbours of the same type and trees joined; seven sheets in the far east left out, as they give no species | CC BY 4.0 |
| [Forest Resources Inventory, Packaged Products Version 2](https://www.arcgis.com/home/item.html?id=9de0dad6f1b3435eb46df8ee49f4ecfd), Ontario | outlines of woods in 44 management units and parks, 2007 to 2016, species with a fifth of the stand or more; neighbours of the same leading species and trees joined; treed bogs and land lately cut or burnt left out | Open Government Licence – Ontario |
| [VRI 2025, Forest Vegetation Composite Rank 1 Layer](https://catalogue.data.gov.bc.ca/dataset/2ebb35d8-c82f-4a17-9c96-612ac3532d55), British Columbia | outlines of treed stands, 2025, species with a fifth of the stand or more; neighbours joined as in Ontario; hybrid spruce names no species | Open Government Licence – British Columbia |
| [OpenFreeMap](https://openfreemap.org) | background map, in five themes | OpenStreetMap, ODbL |

### Which source is trusted

Sources overlap: GBIF also contains national forest inventories, some of them several times (Portugal's four editions hold 408,182 oak records
in only 36,577 species-squares). So in our own copy:

- A species counts **once per square** of 0.01 degrees (about 1 km), however often it was reported. Counts are places, not trees or reports.
- **Official forest inventories outrank everything else**: EU-Forest, and the GBIF datasets listed in `treemaps/surveys.py`. A square with an
  inventory is drawn as surveyed (a ring); other sightings there add nothing, and show only when the surveys are switched off.
- A different species in the same square is not a conflict: a square kilometre can hold several.

`import_gbif` prints datasets that look like inventories but are not listed yet. Check each one before adding it. Compilations that mix an inventory
with other sources stay with the sightings, such as Andalusia's REDIAM flora, which alone holds 40% of the European oak records.

### Trees here

- Once the area is set, taps on the map are for the leaves: each opens a card about that tree. Press and hold the map, or right-click it, to move the area.
- The card also lists the other trees of the genus. Tapping one goes to where in the world it is most recorded **within its native range**: Japanese larch
  has most records in Britain, where it is planted, but the map goes to Japan. Records show where people looked, so this is not strictly where most trees are.
- A name's size is the part of the surrounding squares, among those with any tree on record, where the species was found. It tells common from rare
  nearby, but depends on where people looked, so it is **not the chance of meeting the tree**.
- The cloud shows Latin names; "Common names" switches to those of the browser's language, where there is one.
- Without `radius_km` the search widens from 2 to 5, 10 and 20 km, until there are 10 species and the commonest is in at least 5 squares.
- About 16% of the export's rows are placed no better than within 2 km, for instance at the centre of a 10 km square. A record less precise
  than the radius is left out here, though it is still on the genus maps.
- "Tree" is what the WCVP checklist calls one, which includes tall shrubs such as *Viburnum tinus*. For a name the checklist does not have (such as
  *Platanus hispanica*), it counts if at least half of its genus are trees.
- Common names are fetched from GBIF once, by `import_gbif`. Of 2,253 species, 1,538 have an English name and 403 an Italian one.

### Leaf icons

- `web/leaf-drawings.json` holds a detailed drawing of each shape, with a shaded half, small veins and fruits, fetched when a leaf is at least 80 real pixels large
  (`web/leafdetail.js` paints it). It is made from the same tools and by the same command as `web/leaves.json`.
- `web/leaves.json` holds 236 leaf shapes as SVG paths, a shape for each of the 228 genera, and one for 260 species, which make up 96% of the
  squares in Italy and in Europe. `treemaps/leaves.py` says which tree has which shape, and `treemaps/leaf_shapes.py` draws them: change either, then
  run `python -m treemaps.leaves`.
- They show what sets a tree apart: the outline, margin and veins of the leaf, the number and length of needles, and often the fruit beside it. So a
  hornbeam has a three-lobed bract, a hop-hornbeam a hop, a wild cherry two glands on the stalk, and the pedunculate oak an acorn on a long stalk.
- They are schematic, drawn from general botanical knowledge and not from a reference work. They are **no key for identifying a tree**, and at 20 pixels
  look-alikes such as elm and hazel differ little.
- On the map, one leaf stands for a species in a neighbourhood of about 250 pixels. Its area grows with the density: the part of the
  nearby squares that have the species on record. Even at close zooms the calculation includes at least three rows and three columns.
  The densest go first. Explore checks large gaps for other species recorded there, keeping the same minimum distance between leaves of a species.
  Placement is worked out for each zoom (`treemaps/scatter.py`). Names appear at zoom 13.
- Leaves then grow into the free space around them, until they would touch: on a computer screen to 76 pixels for a scattered species and 120 for one that is
  everywhere, on a phone to 40 and 80. Where species are crowded they stay small. In the map of one genus a leaf stands on a square with the species,
  with room beside it for other species sharing the same square.
  There, squares with free space around them get a leaf too, even if the same species has one nearby. The dots and circles of the squares are drawn only further out than the first leaves; with **Observations** off there are no leaves, and the circles of the forest surveys stay at every zoom. A species shown alone gets leaves as if the others did not exist. The menu (⋮) of the map can draw the leaves of
  all-tree maps in one colour, dark on a light map and light on a dark one, instead of green for native and brown for introduced trees.
  Introduced trees then have a small arrow in the corner, and those the checklist does not list for the place are grey.
  **Leaf size → Small** in the same menu draws the same leaves at about half the size, down to 24 pixels, to leave more of the map in view; on the map of one genus at 70%, down to 36 pixels, so that needles stay visible over the woods.
- Place names give way to leaves, but cities, and towns from zoom 9, are written over them.
- "Trees here" has leaves from zoom 5, a scale of about 100 km, and one genus from zoom 8, as further out dots show better where it grows. Before zoom 10 the
  density squares are larger, 2 km at zoom 9 and twice as wide with each step out. Each leaf still sits on a recorded 1 km square
  for that species, chosen from the most precise records in the larger square. They are prepared in `data/wide.sqlite`, which
  has the leaves of all trees ready up to zoom 12, and the numbers of squares for the lists: importing an export does it, or run `python -m treemaps.wide` and restart the service. Without that file leaves start at zoom 10.
- Density depends on where people looked, and in a square crowded with species all leaves shrink, so compare sizes only within a view, and only among leaves that have room.
- A record says only which 1 km square a tree is in. A leaf stands somewhere in a square with the species, so **a leaf is not the position of a tree**.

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

Before publishing: check that no genus is still read live, so that all contributing datasets are listed.
Before charging: replace the live service with our own export (step 4 in the estimate), and read the licences again. Common names come only from the checklists in [name_sources.csv](treemaps/name_sources.csv), whose licences allow it; `python -m treemaps.name_sources` looks for new ones after an import.

GBIF limits request rates, so its answers are cached in `data/gbif-cache.sqlite` (counts for a day, names for 90 days).

### Woods

- When a single species is on the map, the woods with it among their main trees are drawn as pale areas under the dots. "Trees here" names the wood the
  point is in. Only France, Spain, Portugal (mainland), Iceland, Slovakia, Finland, Norway, Sweden, Germany, Québec, Ontario, British Columbia, the eight Italian regions listed above and some protected areas of Romania have them.
- They show **main trees only**: a species scattered in other woods, such as *Fraxinus ornus*, is under-represented, and no area does not mean no tree.
- The maps give forest types, not species. `treemaps/woods_sources.py` turns the types of each map into the trees they state, and leaves out what
  a name does not state: "querceto" alone is no species of oak, and "rovere e/o farnia" is neither. **A botanist should check those lists.**
- Share of the mapped area whose type states a tree: Friuli Venezia Giulia 97%, Veneto 95%, Trentino 96%, Lombardia 86%, Piemonte 93%, Liguria 96%,
  Emilia-Romagna over 99%, Lazio 87%, France 19%, as its map names only pure stands, Spain and Slovakia over 99%,
  Finland 98%, Norway 61%, as broadleaved woods have no species, Romania 90%, Ontario 99.9%, British Columbia 92%, as hybrid spruce names no species, Québec 81%, where young stands often have only groups such as "résineux". The import lists the largest types left out.
- **Finland's map leaves out most state forests**, which are 35% of the forestry land and 69% of it in Lapland, and Åland. Its stands were mostly measured from the air, which tells
  broadleaved trees from pine and spruce but not from each other: the birches are named in few woods, though they are common.
- **Portugal's** classes of land use name one tree each. Its montado, pastures and fields under cork oak, holm oak or stone pine, counts as woods. "Eucalipto" is taken for *Eucalyptus globulus*,
  by far the commonest. Other oaks, acacias, other broadleaves and other conifers name no tree. Madeira and the Azores are missing. Spain's map calls the holm oak *Quercus ilex* and Portugal's
  *Q. rotundifolia*, as each country does, so the pale areas change at the border.
- **Iceland's** plantations have letters for genera. They name a species where nearly all of a genus there is one, by the forest service's reports: *Betula pubescens*, *Pinus contorta*,
  *Larix sibirica* (with *L. sukaczewii*), *Populus trichocarpa*, *Sorbus aucuparia*. Spruce may be any of five and names none. Two thirds of the planted area are trees under 2 m. Birch scrub
  (birkikjarr, 98,546 ha, twice the birch woods) is left out, as it is not woods. A plantation recorded once per species has several outlines on the same place.
- Romania's map covers the woods of some protected areas, about 15% of its forest. The others are missing, not treeless: even Retezat and Bucegi are blank.
- Sweden's and Germany's, except in Thüringen, are **estimates from satellite images, not a survey**; their type says so. `treemaps/raster_woods.py` joins the pixels to patches of half a
  hectare or more, so small woods are missing. Where official stands could be compared, in Thüringen, the main tree was right for 70% of the area: beech, pine and spruce mostly. Douglas
  fir (5% right) and alder (21%) are so often mistaken that they name no tree in the German map. Groups, such as oak, birch and larch, name none either. In Sweden "pine" includes some planted
  *Pinus contorta*, and the high mountains are blank. Share naming a tree: Germany 76%, Nordrhein-Westfalen 67%, Thüringen 95%, Sweden 75%.
- The maps differ in age, scale and detail, so woods may change at a border where nothing changes on the ground.
- Where two maps have the same wood, that of the source listed first in `woods_sources.py` stays, so none is counted twice.
- To add a map, add a `Source` there. Its page must give a licence that allows any reuse with credit, and it must show the woods of today: maps of natural
  potential vegetation, such as South Tyrol's, do not qualify.

## Scaling to every tree on the planet

See [docs/ESTIMATE.md](docs/ESTIMATE.md).

## Licence

Copyright (C) 2026 Giacomo Strangolino. Treemaps is free software under the [GNU Affero General Public License](LICENSE), version 3 or, at your
option, any later version. It comes without any warranty.

Whoever runs a modified version as a network service must offer its users the modified source. The About panel links to this repository: point it to
your own source if you change the code.

This covers the code only. The data keeps the licences listed under [Data](#data), and MapLibre GL JS, in `web/vendor`, is under the
[BSD 3-clause licence](web/vendor/maplibre-LICENSE.txt).
