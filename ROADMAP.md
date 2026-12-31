# Treemaps roadmap

## Delivered

| Feature | Implementation | Use |
|---|---|---|
| Photo identification | Native capture, Pl@ntNet, local evidence | Identify → add up to five photos → send |
| Search and navigation | Names, synonyms, families and areas | Explore → search → select a result |
| Forests | Selectable woodland polygons | Forests → zoom in → tap a stand |
| Local field guide | Ranked list, leaf shapes and name cloud, with filters for native species and main trees of mapped woods | Nearby → choose a point and radius |
| Simple view | Full-screen names ranked by how widespread the trees are nearby | Nearby → Simple view → choose genera or species |
| Species profiles | Checklist, range, local records, mapped woods and favourites | Details → Save species or Copy link |
| Reference photos | Credited GBIF photos with links to the original records | Tap a map leaf or open Details → tap a photo to enlarge it |
| Similar trees | Side-by-side differences, with nearby records first and an option to include planted trees | Details → Similar trees → Compare |
| Visible clues | Put leaves on the tree, fallen leaves, buds, twigs, bark, fruit or cones, or flowers first in comparisons | Similar trees → Compare → What can you see? |
| Identification keys | Keep both possibilities open when a clue is missing. The shortlist includes descriptions for planted trees too. | Similar trees → Step by step → I can’t tell |
| Nearest records | Distance to grid centres | Details → Find nearest records |
| Offline guide | Standalone HTML with sources | Nearby → Download offline guide |
| Personal observations | Browser-local notes and optional coordinates | Saved → Add observation |
| Compare places | Shared and unique species | Nearby → Compare two places → Set as first place → select another |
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

## Next steps for identification

1. **Keep the chosen location.** When opening Similar trees through Details from a photo result, a Nearby search or a map leaf, use the original point even if the map has moved. Show which place the comparison uses.
2. **Take comparisons offline.** Include identification clues and their sources in the downloaded guide, starting with pairs of species in the local list.

The [lookalike descriptions](docs/LOOKALIKES.md) still need botanical review and Italian translation. Coverage gaps include China and rare European records.

## Seasonal information

Leaf comparisons are available all year. **Fallen leaves** puts the leaf edge first and suggests a check on the tree
itself, such as the buds of [beech and hornbeam](treemaps/lookalikes/Fagus.json).

The [flowering calendar](web/flowering.js) starts with ten species from the University of Trieste’s regional flora.
Extend it to more species, regions and fruiting periods where published sources support them. The current [GBIF exports](docs/gbif-export/europe.sql) lack the month and the stage of flowering or fruiting.

## Walk planning

- **Route guides.** Draw a walk or import a GPX track, see which trees are recorded along each section and download the guide. Show the extent of each recording cell so walkers can judge how close the record is to the path.
- **Elevation profiles.** Plot height against distance along the route. Selecting a stretch would highlight it on the map and show the trees recorded there.
