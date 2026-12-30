"""GBIF datasets that are official forest inventories, and so outrank other sightings.

Where an inventory and other sightings report a species in the same square, the inventory is
trusted. EU-Forest, which is not in GBIF, has the same rank. A dataset belongs here only if it
is a national or regional forest inventory with a fixed sampling design; check its GBIF page first.
Compilations that merely include one (such as Andalusia's REDIAM flora) do not.
"""

import re

SURVEYS = {
    "e5f16d86-e225-4822-97be-a64ce17079c7": "France, national forest inventory (IGN)",
    "f7f060b2-b893-49b9-996e-fb888fc43523": "Finland, national forest inventories 9 to 11, rare trees (VMI)",
    "cfac873c-696e-4a6a-8ee1-c3e0f18fc323": "Portugal, national forest inventory 1995 (ICNF)",
    "eb97768a-339d-4c1b-bff8-a87e7e016a6d": "Portugal, national forest inventory 2005 (ICNF)",
    "7dccad9d-1339-4a81-9f42-c67d9a897377": "Portugal, national forest inventory 2010 (ICNF)",
    "0fe87daf-ed3c-4544-9d41-e187c408ee71": "Portugal, national forest inventory 2015 (ICNF)",
    "d59ccafb-251e-46cf-9319-37b58d88e7c5": "Sweden, national forest inventory, current plots (SLU)",
    "e1a32bea-73df-4b9b-af2e-6e148ab2641b": "Sweden, national forest inventory, discontinued plots (SLU)",
}

# Titles worth a look when a new export is loaded.
LOOKS_LIKE_SURVEY = re.compile(
    r"forest(ry)? inventor|inventaire forestier|inventario (forest|nacional forest)|waldinventur|forstinventur|"
    r"riksskogstaxering|landsskogtakser|skovstatistik|bosinventar|metsien inventointi|\bNFI\b|\bIFN\d?\b", re.I)
