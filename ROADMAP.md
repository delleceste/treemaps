# Treemaps roadmap

## Delivered

| Feature | Implementation | Use |
|---|---|---|
| Photo identification | Native capture, Pl@ntNet, local evidence, a daily share for everybody on a public server; hidden without a key | Identify → add up to five photos → send |
| Search and navigation | Names, synonyms, families and areas | Explore → search → select a result |
| Forests | Selectable woodland polygons | Forests → zoom in → tap a stand |
| Local field guide | Ranked list, leaf shapes and name cloud, with filters for native species and main trees of mapped woods | Nearby → choose a point and radius |
| Simple view | Full-screen names ranked by how widespread the trees are nearby | Nearby → Filters and tools → Simple view → choose genera or species |
| Species profiles | Checklist, range, local records, mapped woods and favourites | Details → Save species or Copy link |
| Reference photos | Credited GBIF photos with links to the original records | Tap a map leaf or open Details → tap a photo to enlarge it |
| Similar trees | Side-by-side differences, with nearby records first and an option to include planted trees | Details → Similar trees → Compare |
| Visual identification across genera | Illustrated choices, ranked matches and missing clues in English and Italian, also offline | Identify → By sight |
| Visible clues | Put leaves on the tree, fallen leaves, buds, twigs, bark, fruit or cones, or flowers first in comparisons | Similar trees → Compare → What can you see? |
| Identification keys | Keep both possibilities open when a clue is missing. The shortlist includes descriptions for planted trees too. | Similar trees → Step by step → I can’t tell |
| Nearest records | Distance to grid centres | Details → Find nearest records |
| Offline guide | Standalone HTML with sources | Nearby → Filters and tools → Download offline guide |
| Use without signal | Trees, details, comparisons, the map and the page itself kept for 10 km around a point; needs a trusted certificate | Nearby → Save this area. Reopen under Saved → Offline areas. |
| Personal observations | Browser-local notes with photos and optional place, a copy to save and load, a table, and how to share on iNaturalist | Saved → Add observation, or Identify → Record observation |
| Compare places | Shared and unique species | Nearby → Filters and tools → Compare two places → Set as first place → select another |
| Record coverage | Cells with forest surveys or sightings alone | Explore or Nearby → Record coverage |
| Map legend | Symbols for active layers | Expand Map legend |
| Explore | List follows the viewport, with common and scientific name filters | Pan or zoom, filter by name or Saved only, and sort by recorded cells or name |
| Leaf maps | Genus and single-species maps use available space for leaves. Large drawings show veins, shading and, where applicable, twigs and fruit. | Search for a genus, select one species and zoom in |
| Map themes | Five styles and an automatic light or dark setting | Map theme → choose a style or Like the device |
| Mobile map | Three list heights and linked selection | Drag the handle or tap a leaf. Explore restores your view after Nearby or Forests. |
| Follow location | Foreground GPS on HTTPS | Choose Follow my location in the map menu. Toggle it again or pan to stop. The crosshair locates once. |
| [Android app](android/README.md) | Server selection, location, camera, offline guide downloads and Back navigation | Long-press the app icon → Servers |

The checklist now includes garden hybrids. The records importer groups recognised synonyms under one name.
See the [data catalogue](docs/DATA_SOURCES.md) for downloads, checksums and GBIF queries.

## Field workflow improvements and next priorities

1. **Nearby search state** (implemented). A new search clears previous results and disables their actions. Nearby shows the search point and radius, and offers a retry after failure. [Nearby search](web/app.js#L970)
2. **Offline save recovery** (implemented). Coordinate names cover failed map lookups, removal reports errors, and Nearby requests have a bounded network wait. [Save and removal controls](web/offline-areas.js) · [API fallback](web/api.js)
3. **Field actions and saved areas** (implemented). Nearby shows My location, Identify by sight and Save this area above the results. Saved opens offline areas directly. The standalone HTML guide remains available under Filters and tools. [Nearby and Saved controls](web/index.html#L69)
4. **Make parks useful as starting points** (medium). Let people find parks by name or town and open Nearby directly from a park card. The catalogue currently creates a focusable map marker for every park, and its cards link to visitor guides. Measure marker and keyboard navigation behavior on a phone before deciding how to group or show markers by zoom. [Park markers and cards](web/parks.js)
5. **Continue botanical review and translation** (large, parallel). Start with the common local lookalikes that the identification flow already presents, and track reviewed traits, comparisons and key steps in the existing worksheet. [Review and verification](#review-and-verification)

A field check for items 1–3 starts from a fresh session, selects a place with
location permission denied, opens identification from the resulting list, saves the area, and reopens its
trees and map without a connection.

## Seasonal information

Leaf comparisons are available all year. **Fallen leaves** puts the leaf edge first and suggests a check on the tree
itself, such as the buds of [beech and hornbeam](treemaps/lookalikes/Fagus.json).

## Second step — identification and walk planning

Implemented in the working tree except for the review and translation work in item 5.
Elevation profiles use GPX files with elevations at every point. Drawn walks have section lists and cell outlines.
The estimates below refer to the original plan.

1. **Make local identification reliable** (small). Keep the original point when opening Similar trees through Details from a photo result, Nearby, a map leaf or either place in Compare places. Show the comparison point and radius. Use the same coordinate uncertainty threshold as Nearby for local records in comparisons and identification keys.
2. **Improve visual identification** (medium). Selecting lobes on a simple leaf should rule out known compound leaves and needles, even when leaf type was skipped. Expand coverage of lobes, fruit and leaf arrangement with explicit, sourced traits. Keep unknown traits distinct from conflicts.
3. **Take comparisons offline** (medium). Include side-by-side differences and sources for pairs of species in the downloaded local list.
4. **Suggest the next clue** (medium). Offer the observation that best separates the remaining candidates, accounting for missing data. Let users skip it. Make this work offline too.
5. **Review and translate descriptions** (large). Arrange botanical review and Italian translation of the [lookalike descriptions](docs/LOOKALIKES.md). Track coverage gaps in China and among rare European records.
6. **Route guides** (large). Draw a walk or import a GPX track, see which trees are recorded along each section and download the guide. Show the extent of each recording cell so walkers can judge how close the record is to the path.
7. **Elevation profiles** (medium). Plot height against distance along the route. Selecting a stretch would highlight it on the map and show the trees recorded there.

### Review and verification

The [Italian drafts](treemaps/lookalikes/it) cover 160 species, 135 comparisons and 244 key steps.
Ulmus and Tilia have all descriptions, comparisons and key steps translated, including comparisons
filed under other genera. Fagus, Carpinus, Castanea and Fraxinus also have complete keys.
The Quercus and Acer keys cover the paths to the translated species. Pinus, Picea, Abies and Larix
have complete species descriptions and keys. Most comparisons filed under Pinus and Abies still
need translation. Betula, Corylus, Populus and Salix are next for species descriptions. Source checks
cover selected traits or taxonomy only.
Botanical approval remains open. The [review worksheet instructions](docs/LOOKALIKES.md#review-worksheet)
include China and rare European records.

The API tests cover uncertainty and walk sections. [Browser checks](tests/guide.html) cover comparison
locations, online and offline shortlist order, GPX parsing and walk downloads.
