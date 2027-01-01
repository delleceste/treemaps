# Telling similar trees apart

One file per genus, `treemaps/lookalikes/<Genus>.json`, says how to recognise its species, which ones are easily confused, and offers a
path of two-way questions to a name. The app cuts all of it down to the trees that occur around the place on the map.

`python -m treemaps.similar todo Quercus` lists the species wanted: those on the map of Europe in at least 3 squares, with that number.
`python -m treemaps.similar check Quercus` must say "right".

## Format

```json
{
  "genus": "Quercus",
  "note": "Oaks hybridise freely; look at several leaves from the sunny part of the crown.",
  "sources": [{"name": "Flora of North America: Quercus sect. Lobatae", "url": "http://www.efloras.org/…"}],
  "species": {
    "Quercus rubra": {
      "shape": "Simple, lobed, oval in outline, 12-20 cm",
      "edge": "7-11 lobes cut less than halfway to the midrib; tips pointed, ending in bristles",
      "stalk": "2.5-5 cm, often reddish, hairless",
      "detail": "Dull green above; almost hairless below, at most tiny tufts in the vein corners",
      "fruit": "Acorn 2-3 cm, broad, in a flat saucer-shaped cup that covers a quarter of it or less; ripe in the second year",
      "flower": null,
      "bark": "Smooth and grey for long, then shallow furrows between flat, shiny ridges",
      "other": "Red-brown, almost hairless buds",
      "from": [0]
    }
  },
  "similar": [
    {"a": "Quercus rubra", "b": "Quercus palustris", "differences": [
      ["edge", "cut less than halfway to the midrib", "cut almost to the midrib, wide round bays between narrow lobes"],
      ["detail", "dull above, almost hairless below", "glossy above; clear tufts of hair in the vein corners below"],
      ["fruit", "acorn 2-3 cm, flat cup", "acorn 1-1.5 cm, almost round, thin flat cup"],
      ["bark", "furrows between shiny flat ridges", "stays smooth much longer, finely cracked when old"],
      ["habit", "broad crown, branches rising", "lower branches hang down"]]}
  ],
  "key": {
    "1": [["edge", "Lobes end in bristles", "2"], ["edge", "Lobes or teeth without bristles, or no lobes at all", ["Quercus robur"]]],
    "2": [["edge", "Lobes cut less than halfway to the midrib", ["Quercus rubra"]], ["edge", "Lobes cut almost to the midrib", ["Quercus palustris"]]]
  }
}
```

- **parts**, in the order that matters, which is the user's: **the leaf comes first by far**, then fruit, then flower, then bark.
  1. `shape`: simple or compound (how many leaflets, how arranged), lobed or not, needles or scales (how many together, how set on the twig); outline; size.
  2. `edge`: lobes: how many, how deep, tips **pointed, rounded, sharp or blunt**, shape of the bays between; or teeth: single or double, sharp or blunt; or smooth. For needles: tip and edge.
  3. `stalk`: length, thickness, hairs, colour, wings, glands; or no stalk.
  4. `detail`: what is **peculiar** and gives the tree away: an elm's lopsided leaf base that partly covers the stalk; the ear-shaped first lobes of *Quercus robur* that cover its very short stalk;
     hairs and colour below, tufts in vein corners, number of side veins, smell when crushed, milky sap, texture.
  5. `fruit`, 6. `flower`, 7. `bark`; then `twig`, `bud`, `habit`, and `place` (where it grows, "only in the Avon Gorge") only as a last resort.
- **species**: each under the name `todo` gives, exactly. The first seven parts in a parallel way, so that two species can be compared line by line:
  the same characters in the same order, with sizes in cm or mm. At most 200 characters each. `null` where no source says: **never guess**.
  `other` holds what else helps. `from` lists the sources (counted from 0) that were
  read and support the entry; an empty list means "from general knowledge", and the app says so.
- **similar**: pairs that people really confuse in the field, most confusing first, at most about 6 per species, and across genera too (*Carpinus betulus* and
  *Ostrya carpinifolia*). Think of wild trees of the same region **and** of trees planted in parks and streets. Each pair once. `differences` are
  `[part, how a is, how b is]`, each part at most once, in the order above. **Give every leaf part that differs**, then fruit, flower and bark if known and different. At most 130 characters a side. Both sides about the same character.
- **key**: numbered steps, each with exactly two choices `[part, text, next]`. `next` is another step's number as text, or a list of species. Every step is led to
  once, every species is reached at least once; a variable species may be reached twice. Ask in the order of the parts: leaf shape, lobes, stalk, peculiarities, then fruit, flower, bark; hair under a lens only when nothing else will do.
  At most 190 characters. The two choices must exclude each other. A choice must make sense on its own, as the app skips steps:
  "Leaves cut much deeper" is bad, "Leaves cut almost to the midrib" is good. Species that cannot be told apart without a
  specialist end in one list together. A genus with one species has no key.
- **note**: at most 400 characters on how sure one can be in this genus. Optional.

Plain English for someone who likes trees but is no botanist: "hairless", not "glabrous"; "leaf stalk", not "petiole". Use `×` for hybrids, as `todo` does.

## Sources

Facts are free, wording is not: write every sentence anew. Read floras and monographs, not blogs, and list only pages that were opened.
When two disagree, trust the more authoritative one, usually the regional flora or a revision of the genus.

The descriptions help to recognise a tree. They must not be used to decide whether something can be eaten.

## What is left out, for now

- **China**: its map has about 3,700 tree species in at least 3 squares. Left out on 2026-12-31, as it is several times the work done for Europe.
- **Rare names in Europe**, about 800 in only one or two squares: mostly mistakes, or single trees in collections.
- An idea for both, not built: ask an AI for the differences when someone taps such a tree, clearly marked as unchecked.

## Italian translations

1. Use the review worksheet to select common trees in Italy. Start with Quercus, Fagus, Carpinus
   and Castanea. Continue with Acer, Fraxinus, Ulmus and Tilia, then Pinus, Picea, Abies and Larix,
   followed by Betula, Corylus, Populus and Salix. Include Mediterranean and ornamental trees.
2. Add a UTF-8 file under `treemaps/lookalikes/it/<Genus>.json`. Use [Fagus](../treemaps/lookalikes/it/Fagus.json)
   as a model. Match the English genus and species names. Translate every populated field for each
   included species. Keep the original measurements and qualifiers. The loader inherits source indices.
3. Translate comparison rows in the file that owns the English pair. Keep both names, their order
   and the sequence of part identifiers. For each translated key step, supply the two Italian
   choice texts in the English order. The loader inherits each part and destination. Compare both
   choices with the original whenever a key changes. Omitted entries remain in English.
4. Check diagnostic characters against floras or monographs. In `review`, record the source URL,
   the specific clues checked and the outstanding question for each species. Flag discrepancies
   for an Italian regional flora check. Only the human reviewer fills in reviewer, date and corrections.
5. Run `.venv/bin/python -m treemaps.similar check Fagus` with the affected genera, then run
   `.venv/bin/python -m pytest -q` and `node --test tests/test_clues.mjs`. Restart the service
   to reload cached files. Download a new offline guide to pick up changed comparisons.

## Review worksheet

Run `.venv/bin/python -m treemaps.similar review > review.csv` with local records installed.
Append genus names after `review` to narrow the list. Use a new filename to preserve previous reviews.
The worksheet lists Italy first, then Europe (including Italy) and China. Each region is sorted by
decreasing square count, down to a single square. The same species can appear in several regions.
Desk checks, outstanding questions and the reviewer’s decision have separate columns. A sourced row has references
in the description file. It still needs botanical review.

For each name, compare the description, [trait tags](../treemaps/traits.py), pair differences and
identification key with the cited flora. Check variation and exceptions, especially when a trait
excludes candidates. Record corrections, reviewer and date. Check [Italian drafts](../treemaps/lookalikes/it)
against the same sources and keep the comparison in the correct order in both directions.

### Preliminary source checks

For farnia (*Quercus robur*) and rovere (*Q. petraea*), the International Dendrology Society’s
[robur](https://www.treesandshrubsonline.org/articles/quercus/quercus-robur/) and
[petraea](https://www.treesandshrubsonline.org/articles/quercus/quercus-petraea/) accounts
support the contrast between short leaf stalks and long acorn stalks in farnia, with the reverse
in rovere. They also support more regular lobing in rovere. This desk check covers those qualitative
differences only. The numerical ranges, especially lobe counts and acorn stalk lengths, vary between
accounts. Review them against the regional flora before using them as cutoffs. Botanical sign-off is pending.
