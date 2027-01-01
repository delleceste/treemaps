"""How to tell similar trees apart: treemaps/lookalikes/<Genus>.json, described in docs/LOOKALIKES.md.

Run:  python -m treemaps.similar review [Genus ...]    writes a CSV review worksheet for Italy, Europe and China
      python -m treemaps.similar check [Genus ...]    finds mistakes in the files
      python -m treemaps.similar todo [Genus ...]     lists the species on the map of Europe that a file still lacks
"""

import csv
import json
import sys
from functools import lru_cache
from pathlib import Path

from . import italian

FILES = Path(__file__).resolve().parent / "lookalikes"
# In the order in which the page shows them: the leaf first (its shape, its lobes or teeth, its stalk, what is peculiar to it), then the rest.
MAIN = ("shape", "edge", "stalk", "detail", "fruit", "flower", "bark")
PARTS = (*MAIN, "twig", "bud", "habit", "place")
SPECIES_LENGTH, DIFFERENCE_LENGTH, CHOICE_LENGTH, NOTE_LENGTH = 200, 130, 190, 400
ENOUGH_SQUARES = 3   # species in fewer squares of Europe are mostly mistakes or single planted trees


@lru_cache(maxsize=None)
def genus_file(genus, lang="en"):
    """The content of a genus' file, or None."""
    if lang != "en":
        original = genus_file(genus)
        return italian.translate(original, italian.draft(FILES, genus)) if lang == "it" and original else original
    path = FILES / f"{genus}.json"
    return json.loads(path.read_text("utf-8")) if genus.isalpha() and path.exists() else None


def pairs(name, lang="en"):
    """{other species: [(part, how this one is, how the other is)]}, the most easily confused first.

    A pair is written once, in the file of either genus; that of the species' own genus counts if both have it."""
    out = {}
    own = name.partition(" ")[0]
    for genus in (own, *sorted(p.stem for p in FILES.glob("*.json") if p.stem != own)):
        for pair in (genus_file(genus, lang) or {}).get("similar", ()):
            if name == pair["a"]:
                out.setdefault(pair["b"], [(part, a, b) for part, a, b in pair["differences"]])
            elif name == pair["b"]:
                out.setdefault(pair["a"], [(part, b, a) for part, a, b in pair["differences"]])
    return out


def prune(key, wanted, step="1"):
    """The part of a key that is needed to tell the `wanted` species apart: {"choices": [{part, text, next}]} or, at an end, {"species": [...]}.
    Questions with a single answer left are skipped. None if no species is wanted."""
    choices = []
    for part, text, to in key[step]:
        if isinstance(to, str):
            after = prune(key, wanted, to)
        else:
            left = [name for name in to if name in wanted]
            after = dict(species=left) if left else None
        if after:
            choices.append(dict(part=part, text=text, next=after))
    if len(choices) < 2:
        return choices[0]["next"] if choices else None
    if all("species" in c["next"] for c in choices) and len({tuple(sorted(c["next"]["species"])) for c in choices}) == 1:
        return choices[0]["next"]   # the answer would not matter
    return dict(choices=choices)


# ---- checks --------------------------------------------------------------

def mistakes(genus, d):
    """What is wrong with the content of a file, as sentences."""
    out = []

    def text(value, limit, where, optional=False):
        if value is None and optional:
            return
        if not isinstance(value, str) or not value.strip():
            out.append(f"{where}: no text")
        elif len(value) > limit:
            out.append(f"{where}: {len(value)} characters, at most {limit}")

    if set(d) - {"genus", "note", "sources", "species", "similar", "key"}:
        out.append(f"unknown fields {sorted(set(d) - {'genus', 'note', 'sources', 'species', 'similar', 'key'})}")
    if d.get("genus") != genus:
        out.append(f"`genus` must be {genus}")
    text(d.get("note"), NOTE_LENGTH, "note", optional=True)
    sources, species, key = d.get("sources") or [], d.get("species") or {}, d.get("key")
    for i, s in enumerate(sources):
        if set(s) != {"name", "url"} or not s["url"].startswith(("https://", "http://")):
            out.append(f"source {i}: needs a name and a url")
    if not species:
        out.append("no species")
    for name, s in species.items():
        if name.partition(" ")[0] != genus:
            out.append(f"{name}: belongs in another file")
        if set(s) - {*MAIN, "other", "from"} or not {*MAIN, "from"} <= set(s):
            out.append(f"{name}: needs {", ".join(MAIN)}, from, and may have other")
            continue
        for part in (*MAIN, "other"):
            text(s.get(part), SPECIES_LENGTH, f"{name}, {part}", optional=True)
        if not any(s[part] for part in MAIN):
            out.append(f"{name}: describes nothing")
        if not isinstance(s["from"], list) or not all(isinstance(i, int) and 0 <= i < len(sources) for i in s["from"]):
            out.append(f"{name}: `from` must list numbers of sources, counted from 0")
    seen = set()
    for pair in d.get("similar") or []:
        a, b = pair.get("a"), pair.get("b")
        where = f"{a} / {b}"
        if set(pair) != {"a", "b", "differences"} or not pair["differences"]:
            out.append(f"{where}: needs a, b, differences")
            continue
        if a == b or frozenset((a, b)) in seen:
            out.append(f"{where}: twice")
        seen.add(frozenset((a, b)))
        if not {a, b} & set(species):
            out.append(f"{where}: neither is in this file")
        for name in (a, b):
            if name.partition(" ")[0] == genus and name not in species:
                out.append(f"{where}: {name} is not among the species")
        order = [PARTS.index(p[0]) if len(p) == 3 and p[0] in PARTS else -1 for p in pair["differences"]]
        if -1 in order or order != sorted(set(order)):
            out.append(f"{where}: differences are [part, a, b], each part once, in the order {', '.join(PARTS)}")
            continue
        for part, one, other in pair["differences"]:
            text(one, DIFFERENCE_LENGTH, f"{where}, {part} of a")
            text(other, DIFFERENCE_LENGTH, f"{where}, {part} of b")
    if len(species) > 1 and not key:
        out.append("no key")
    if key:
        out += key_mistakes(key, species, text)
    return out


def key_mistakes(key, species, text):
    out, led_to, ends = [], [], set()
    if "1" not in key:
        return ["key: the first step must be \"1\""]
    for step, choices in key.items():
        if len(choices) != 2:
            out.append(f"key {step}: needs two choices, has {len(choices)}")
        for choice in choices:
            if len(choice) != 3 or choice[0] not in PARTS:
                out.append(f"key {step}: a choice is [part, text, next], with part one of {', '.join(PARTS)}")
                continue
            text(choice[1], CHOICE_LENGTH, f"key {step}")
            to = choice[2]
            if isinstance(to, str):
                led_to.append(to)
                if to not in key:
                    out.append(f"key {step}: leads to {to}, which does not exist. The end of a path is a list of species")
            elif isinstance(to, list) and to:
                ends.update(to)
                out += [f"key {step}: {name} is not among the species" for name in to if name not in species]
            else:
                out.append(f"key {step}: leads nowhere")
    for step in key:
        if led_to.count(step) != (step != "1"):
            out.append(f"key {step}: must be led to exactly once (the first: never), not {led_to.count(step)} times")
    out += [f"key: never leads to {name}" for name in species if name not in ends]
    return out


def on_the_map(region="EUROPE", minimum=ENOUGH_SQUARES):
    """{genus: {species: squares}} of the trees recorded in a region, under the names the checklist accepts. Unnamed hybrids are left out."""
    from .areas import inside
    from .build_data import DATA
    from .store import Store
    store, out = Store(DATA / "trees.sqlite", DATA / "records.sqlite"), {}
    where = "country = 'IT'" if region == "IT" else inside(region)
    for name, n in store.rows(f"SELECT species, count(*) FROM own.squares WHERE {where} AND species != '' GROUP BY 1"):
        found = store.resolve(name)
        if not store.is_tree(name) or (not found and (" x " in name or "×" in name)):
            continue
        accepted = found[1] if found else name
        genus = out.setdefault(accepted.partition(" ")[0], {})
        genus[accepted] = genus.get(accepted, 0) + n
    return {genus: {s: n for s, n in sorted(names.items(), key=lambda i: -i[1]) if n >= minimum} for genus, names in sorted(out.items())}


def strangers(d):
    """The names in the pairs of a file that the checklist does not accept as they are written, nor the map uses: the page would never find them."""
    from .build_data import DATA
    from .store import Store
    store, out = Store(DATA / "trees.sqlite", DATA / "records.sqlite"), []
    for name in sorted({pair[side] for pair in d.get("similar") or [] for side in "ab"} - set(d["species"])):
        found = store.resolve(name)
        if not found:
            if not store.rows("SELECT 1 FROM own.squares WHERE genus = ? AND species = ? LIMIT 1", (name.partition(" ")[0], name)):
                out.append(f"{name}: neither in the checklist nor on the map")
        elif found[1] != name:
            out.append(f"{name}: the accepted name is {found[1]}")
    return out


def main():
    what, *genera = sys.argv[1:] or [""]
    if what == "check":
        bad = 0
        for genus in genera or sorted(p.stem for p in FILES.glob("*.json")):
            try:
                d = genus_file(genus)
                translated = genus_file(genus, "it")
                found = mistakes(genus, d) or strangers(d) if d else ["there is no file"]
                if translated is not d:
                    found.extend(mistakes(genus, translated))
            except (ValueError, TypeError, KeyError, AttributeError) as e:
                found = [f"cannot be read: {e!r}"]
            bad += bool(found)
            print(f"{genus}: " + ("; ".join(["wrong", *found]) if found else f"right, {len(d['species'])} species, {len(d.get('similar') or [])} pairs"))
        sys.exit(bool(bad))
    if what == "review":
        writer = csv.writer(sys.stdout)
        writer.writerow(["region", "name", "squares", "description", "Italian draft", "source URLs",
                         "desk source", "checked clues", "open question", "reviewer", "review date", "corrections"])
        for region in ("IT", "EUROPE", "CN"):
            rows = []
            for genus, names in on_the_map(region, minimum=1).items():
                if genera and genus not in genera:
                    continue
                file = genus_file(genus) or {}
                translations = italian.draft(FILES, genus)
                for name, count in names.items():
                    entry = file.get("species", {}).get(name)
                    urls = [file["sources"][i]["url"] for i in entry["from"]] if entry else []
                    review = translations.get("review", {}).get(name, {})
                    rows.append([region, name, count, "missing" if not entry else "sourced" if urls else "unchecked",
                                     "yes" if name in translations.get("species", {}) else "no", " ".join(urls),
                                     review.get("source", ""), review.get("checked", ""), review.get("question", ""),
                                     "", "", ""])
            writer.writerows(sorted(rows, key=lambda row: (-row[2], row[1])))
        return
    if what == "todo":
        for genus, names in on_the_map().items():
            have = (genus_file(genus) or {}).get("species", {})
            left = {s: n for s, n in names.items() if s not in have}
            if left and (not genera or genus in genera):
                print(f"{genus}: " + ", ".join(f"{s} ({n})" for s, n in left.items()))
        return
    sys.exit(__doc__)


if __name__ == "__main__":
    main()
