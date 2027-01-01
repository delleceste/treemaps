"""Partial translations. Only text can change, never the branching or source indices."""

import json
from functools import lru_cache


@lru_cache(maxsize=None)
def draft(directory, genus):
    path = directory / "it" / f"{genus}.json"
    return json.loads(path.read_text("utf-8")) if genus.isalpha() and path.is_file() else {}


def translate(original, it):
    if not it:
        return original
    genus = original["genus"]

    def require(ok, context):
        if not ok:
            raise ValueError(f"it/{genus}.json: {context}")

    def text(value):
        return isinstance(value, str) and bool(value.strip())

    require(it["genus"] == genus and not set(it) - {"genus", "species", "similar", "key", "note", "review"},
            "unexpected genus or field")
    result = original.copy()
    if "note" in it:
        require(original.get("note") and text(it["note"]), "invalid note")
        result["note"] = it["note"]
    species = result["species"] = original["species"].copy()
    for name, fields in it["species"].items():
        require(name in species, name)
        expected = {k for k, v in species[name].items() if v and k != "from"}
        require(set(fields) == expected and all(map(text, fields.values())), f"check fields for {name}")
        species[name] = species[name] | fields
    for name, review in it.get("review", {}).items():
        require(name in it["species"] and set(review) == {"source", "checked", "question"} and
                all(map(text, review.values())) and review["source"].startswith("https://"), f"check review for {name}")

    pairs = {(p["a"], p["b"]): p for p in original.get("similar") or []}
    seen = set()
    for p in it.get("similar", []):
        key = p["a"], p["b"]
        require(key in pairs and key not in seen, f"unknown, reversed or repeated pair {key}")
        seen.add(key)
        rows = p["differences"]
        require([r[0] for r in rows] == [r[0] for r in pairs[key]["differences"]] and
                all(len(r) == 3 and text(r[1]) and text(r[2]) for r in rows), f"check differences for {key}")
        pairs[key] = pairs[key] | {"differences": rows}
    result["similar"] = list(pairs.values())

    if it.get("key"):
        key = result["key"] = original["key"].copy()
        for step, labels in it["key"].items():
            require(step in key and isinstance(labels, list) and len(labels) == 2 and all(map(text, labels)),
                    f"check key step {step}")
            key[step] = [[part, label, dest] for (part, _, dest), label in zip(key[step], labels)]
    return result
