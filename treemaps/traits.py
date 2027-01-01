"""Conservative tags for the Nearby guide, using the descriptions in lookalikes/.

Use explicit wording and the group traits documented below. A missing tag never implies its opposite.
The five-lobe lists include variable species whose leaves can have five lobes.
"""

import re

from .similar import genus_file


# Typical twig arrangements in NDSU Extension's Tree Identification Keys.
# https://www.ag.ndsu.edu/extension-aben/trees/documents/key-to-trees-and-shrubs-of-nd
# Do not generalise willow arrangement to the whole genus.
ALTERNATE = {"Quercus", "Betula", "Populus", "Ulmus", "Prunus", "Tilia", "Juglans", "Crataegus"}
OPPOSITE = {"Acer", "Fraxinus", "Aesculus"}

FIVE_POINTED = {
    "Acer pseudoplatanus", "Acer platanoides", "Acer saccharinum", "Acer cappadocicum",
    "Acer palmatum", "Acer rubrum", "Acer heldreichii", "Acer lobelii",
    "Platanus × hispanica", "Platanus orientalis", "Liquidambar styraciflua",
}
FIVE_ROUNDED = {"Acer campestre", "Acer obtusatum"}


def visual_traits(name):
    genus = name.partition(" ")[0]
    entry = (genus_file(genus) or {}).get("species", {}).get(name)
    if not entry or not entry["from"]:
        return {}
    shape, fruit = ((entry[k] or "").lower() for k in ("shape", "fruit"))
    tags = {}
    if shape.startswith("simple"):
        tags["leaf"] = "simple"
    elif shape.startswith("compound") or (shape.startswith("feather-like") and "leaflets" in shape):
        tags["leaf"] = "compound"
    elif re.match(r"(?:(?:flat|single|soft|stiff|short|long) )*needles\b", shape):
        tags["leaf"] = "needles"

    # Pairs of leaflets on a compound leaf say nothing about the twig.
    if genus in OPPOSITE or shape.startswith(("compound, opposite", "simple, opposite")) or any(
        phrase in shape for phrase in ("in opposite pairs", "in facing pairs on the twig")
    ):
        tags["arrangement"] = "opposite"
    elif genus in ALTERNATE or "one by one on the twig" in shape or shape.startswith(("simple, alternate", "compound, alternate")):
        tags["arrangement"] = "alternate"

    if name in FIVE_POINTED:
        tags["lobes"] = "pointed"
    elif name in FIVE_ROUNDED:
        tags["lobes"] = "rounded"
    elif shape.startswith(("simple, not lobed", "simple, never lobed")):
        tags["lobes"] = "unlobed"

    if fruit.startswith(("winged pair", "single wing", "single narrow wing")):
        tags["fruit"] = "winged"
    elif fruit.startswith("acorn"):
        tags["fruit"] = "acorn"
    elif re.match(r"(?:(?:upright|hanging|woody|egg-shaped) )*cones?\b(?!-)", fruit):
        tags["fruit"] = "cone"
    elif re.match(r"(?:(?:flat|brown|hanging|long|narrow) )*pods?\b", fruit):
        tags["fruit"] = "pod"
    elif genus in ("Liquidambar", "Platanus") and "ball" in fruit:
        tags["fruit"] = "ball"
    return tags | EXPLICIT.get(name, {})


# Species-level additions supported by the cited shape and fruit descriptions
# in lookalikes/<Genus>.json. Keep these independent of the wording.
EXPLICIT = {
    "Fagus sylvatica": dict(lobes="unlobed", fruit="nut"),
    "Carpinus betulus": dict(lobes="unlobed", fruit="winged"),
    "Castanea sativa": dict(lobes="unlobed", fruit="nut"),
    "Corylus avellana": dict(lobes="unlobed", fruit="nut"),
    "Tilia cordata": dict(lobes="unlobed", fruit="nut"),
    "Olea europaea": dict(lobes="unlobed"),
    "Salix alba": dict(lobes="unlobed"),
    "Koelreuteria paniculata": dict(arrangement="alternate"),
    "Koelreuteria bipinnata": dict(arrangement="alternate"),
    "Sassafras albidum": dict(arrangement="alternate"),
}
