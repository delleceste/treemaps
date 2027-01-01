"""The official forest maps that import_woods can load, and how the words or codes of each become species names (as GBIF writes them).

Everything here was written from the names of the forest types, and a botanist should check it. The rule: list a tree only if the name
states it, or if the typology always means the same one. "Querceto" alone may be of several oaks, so it gives no species; "con larice
e/o abete rosso" may be either, so it gives neither.
"""

import csv
import io
import re
import zipfile
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from .raster_woods import Raster

# ---- from Italian names to species ----

# What follows these words is the wood that was there, or may come, not the trees that stand there now.
NOT_NOW = re.compile(r" su | tendente | in successione ")
# Left out as unclear: the oak of "querco-carpineto", and elms, limes, willows, poplars, alders or pines without their species.
TREES = [
    (r"fagget|faggio", "Fagus sylvatica"),
    (r"peccet[ae]|piceo-|abete rosso", "Picea abies"),
    (r"abieti-|abieteto|abetina|abete bianco", "Abies alba"),
    (r"laric", "Larix decidua"),
    (r"cembret|\bpino cembro", "Pinus cembra"),
    (r"\bpino nero", "Pinus nigra"),
    (r"\bpino silvestre", "Pinus sylvestris"),
    (r"\bpino uncinato", "Pinus uncinata"),
    (r"mughet", "Pinus mugo"),
    (r"\bpino marittimo", "Pinus pinaster"),
    (r"\bpino d'aleppo", "Pinus halepensis"),
    (r"\bpino domestico", "Pinus pinea"),
    (r"\bpino strobo", "Pinus strobus"),
    (r"douglasia", "Pseudotsuga menziesii"),
    (r"tasso", "Taxus baccata"),
    (r"ostri[aeo]|carpino nero", "Ostrya carpinifolia"),
    (r"\borno-|orniello", "Fraxinus ornus"),
    (r"ostrio-querceto|roverella", "Quercus pubescens"),
    (r"rovere\b|rovereto", "Quercus petraea"),
    (r"farnia", "Quercus robur"),
    (r"\bcerr[oe]", "Quercus cerris"),
    (r"farnetto", "Quercus conferta"),
    (r"leccet|leccio", "Quercus ilex"),
    (r"sugher[ae]", "Quercus suber"),
    (r"quercia rossa", "Quercus rubra"),
    (r"castagn", "Castanea sativa"),
    (r"carpineto|carpino-|carpino bianco", "Carpinus betulus"),
    (r"\bacer[io]-|acero di monte", "Acer pseudoplatanus"),
    (r"acero riccio", "Acer platanoides"),
    (r"acero campestre", "Acer campestre"),
    (r"acero opalo", "Acer opalus"),
    (r"frassin(?!.*meridionale)", "Fraxinus excelsior"),
    (r"frassin.*meridionale", "Fraxinus angustifolia"),
    (r"robini", "Robinia pseudoacacia"),
    (r"ailanto", "Ailanthus altissima"),
    (r"ontano verde", "Alnus alnobetula"),
    (r"ontano nero", "Alnus glutinosa"),
    (r"ontano bianco", "Alnus incana"),
    (r"salice bianco", "Salix alba"),
    (r"salix caprea", "Salix caprea"),
    (r"salix cinerea", "Salix cinerea"),
    (r"salix waldsteiniana", "Salix waldsteiniana"),
    (r"salix purpurea", "Salix purpurea"),
    (r"salix triandra", "Salix triandra"),
    (r"salix daphnoides", "Salix daphnoides"),
    (r"pioppo nero", "Populus nigra"),
    (r"pioppo bianco", "Populus alba"),
    (r"pioppo trem[uo]lo", "Populus tremula"),
    (r"corileto|nocciolo", "Corylus avellana"),
    (r"betulet|betulla", "Betula pendula"),
    (r"tiglio cordato", "Tilia cordata"),
    (r"tiglio a grandi foglie", "Tilia platyphyllos"),
    (r"olmo montano", "Ulmus glabra"),
    (r"olmo campestre", "Ulmus minor"),
    (r"bagolaro", "Celtis australis"),
    (r"ciliegio(?! tardivo)", "Prunus avium"),
    (r"ciliegio tardivo|prunus serotina", "Prunus serotina"),
    (r"sorbo degli uccellatori", "Sorbus aucuparia"),
    (r"sorbo montano", "Aria edulis"),
    (r"maggiociondolo alpino", "Laburnum alpinum"),
    (r"agrifoglio", "Ilex aquifolium"),
    (r"corbezzolo", "Arbutus unedo"),
    (r"bosso\b", "Buxus sempervirens"),
    (r"scotano", "Cotinus coggygria"),
    (r"terebinto", "Pistacia terebinthus"),
    (r"pero corvino", "Amelanchier ovalis"),
]
TREES = [(re.compile(pattern), species) for pattern, species in TREES]
EITHER = re.compile(r"\([^)]*\)|\b(?!e/o)\w+/\w+|\b(?:con|di|del|ad?)\s(?:(?!\b(?:con|di)\b|,).)*?\s(?:e/)?o\s[^,]*")
ONLY = re.compile(r", var\. (?:d'invasione )?(?:pura )?ad? (.+)")


def trees_of(name):
    """The species that a forest type states."""
    now = NOT_NOW.split(name.lower())[0]
    return [species for pattern, species in TREES if pattern.search(now)]


def certain(name):
    """The same, without the trees between which the name leaves a choice, as in "con faggio e/o abete bianco"."""
    return trees_of(EITHER.sub(" ", name.lower().replace("con/a ", "con ")))


def standing(name):
    """For the maps where " su " is about the soil, as in "su ofioliti", and not about a former wood."""
    return certain(name.lower().replace(" su ", " sopra "))


# ---- the maps ----


@dataclass(frozen=True)
class Source:
    number: int             # never reuse one: it tells the woods of a source apart
    region: str
    year: int | None        # of the map, where its page says it
    credit: str
    page: str               # where the map and its licence are described
    files: list             # (URL, name in data/maps/)
    epsg: int
    grid: str               # what a .prj file must contain: other coordinates would put the woods elsewhere
    read: Callable          # attributes (with lower-case names) -> (type, category), or None to leave the area out
    trees: Callable = certain            # (type, attributes) -> species, or just the type
    hectares: Callable | None = None     # attributes -> hectares; without it they are measured on the outline
    encoding: str = "utf-8"
    area: str = "IT"        # the country, as in areas.py
    join: tuple | None = None            # for shapefiles whose trees are in a table of their own: (attribute, URL, name in data/maps/, path -> {attribute: more attributes})
    query: str | None = None             # for GeoPackages with several tables: what to select, {sheet} being the end of the file's name
    sql: str = ""           # for files that Python cannot read: what ogr2ogr takes from them, before it joins neighbours that are alike
    layers: dict | None = None           # with `sql`: {name in data/maps/: the layer it calls {layer}}
    parts: tuple = ("",)    # with `sql`: a large file is converted in parts, each called {part}
    joined: bool = False    # small neighbouring areas of one type become one wood: `query` gives their area and `square`, and those of a square are joined
    by_hand: bool = False   # the files need a login: the user downloads them from `page`
    raster: Raster | None = None         # for a map of pixels: how to make outlines of it


def tidy(text):
    """A name in capitals, in the usual letters."""
    text = text.capitalize()
    for word in ("d'Aleppo", "Alpi", "Physospermum", "Spartium", "Cytisus", "Genista", "Calicotome"):
        text = re.sub(rf"\b{re.escape(word)}\b", word, text, flags=re.I)
    return re.sub(r" var\.? ", ", var. ", text).replace("liguri", "Liguri")


# Piemonte: the map has codes, whose names are in a file.
# In them "var. con X" is a wood with 25 to 50% of X beside the others, "var. a X" one with 75% or more of X (pages 12-13 of the Region's book).
with open(Path(__file__).with_name("woods_piemonte.tsv"), encoding="utf-8") as f:
    PIEMONTE = dict(csv.reader((line for line in f if not line.startswith("#")), delimiter="\t"))
PIEMONTE_GROUPS = dict(
    AB="Abetine", AF="Acero-tiglio-frassineti", AN="Alneti planiziali e montani", BS="Boscaglie pioniere e d'invasione", CA="Castagneti",
    CE="Cerrete", FA="Faggete", LC="Lariceti e cembrete", OS="Orno-ostrieti", OV="Arbusteti subalpini", PE="Peccete",
    PM="Pinete di pino marittimo", PN="Pinete di pino montano", PS="Pinete di pino silvestre", QC="Querco-carpineti",
    QR="Querceti di roverella", QV="Querceti di rovere", RB="Robinieti", RI="Rimboschimenti", SP="Saliceti e pioppeti ripari")


def read_piemonte(row):
    # AS: shrubland. Z, W, Y: wood destroyed by fire, storms or parasites.
    group = PIEMONTE_GROUPS.get(row["ca_1"])
    return (PIEMONTE[row["tf_1"]], group) if group and row["vp_1"] not in ("Z", "W", "Y") else None


def trees_piemonte(name, row):
    if only := ONLY.search(name.lower()):
        return certain("di " + only[1])
    # There "querco-carpineto" is a wood "of farnia and/or carpino bianco", so the name alone does not tell which.
    return standing(name.lower().replace("querco-carpineto", ""))


def read_lombardia(row):
    kind = row["tip_rl"].removesuffix(" DUSAF")
    # Shrubland. "DUSAF" areas come from the land-use map, where the forest plans had none: they say no more than broadleaved or conifer.
    return None if re.match("Cespuglieti|Formazioni arbustive|Rodoro-", kind) or row["categoria"] == "Formazioni arbustive" else (kind, row["categoria"])


# What the mixed categories have in common, for "... non classificabili": there the type is not known.
LOMBARDIA_MIXED = {"Betuleti e Corileti": [], "Lariceti Larici-cembreti e Cembrete": [], "Aceri-frassineti ed Aceri-tiglieti": ["Acer pseudoplatanus"]}


def trees_lombardia(name):
    mixed = LOMBARDIA_MIXED.get(name.removesuffix(" non classificabili"))
    return certain(name) if mixed is None else mixed


def read_veneto(row):
    # Planted conifers have their own name in another column, as in "Pecceta su faggeta submontana tipica".
    kind = row["specifiche"] if row["tipo"] == "Formazione antropogena di conifere" and row["specifiche"] else row["tipo"]
    return kind, row["categoria"]


def read_liguria(row):
    # Built-up land and what cannot be classified, scrub, shrubland.
    return None if row["cod_catfor"] in ("NA", "CP") or row["descr_cod0"].startswith("ARBUSTETO") else (tidy(row["descr_cod0"]), "")


# Emilia-Romagna names the first and second species of each area. Shrubs of thickets are left out, and hybrids.
LATIN = set("""Abies alba; Acer campestre; Acer monspessulanum; Acer negundo; Acer opalus; Acer platanoides; Acer pseudoplatanus;
Ailanthus altissima; Alnus cordata; Alnus glutinosa; Alnus incana; Betula pendula; Carpinus betulus; Carpinus orientalis; Castanea sativa;
Celtis australis; Cornus mas; Corylus avellana; Cupressus sempervirens; Fagus sylvatica; Fraxinus angustifolia; Fraxinus excelsior;
Fraxinus ornus; Juglans nigra; Juglans regia; Juniperus communis; Larix decidua; Ostrya carpinifolia; Picea abies; Pinus cembra;
Pinus halepensis; Pinus mugo; Pinus nigra; Pinus pinaster; Pinus pinea; Pinus strobus; Pinus sylvestris; Pinus uncinata; Pinus wallichiana;
Populus alba; Populus nigra; Populus tremula; Prunus avium; Prunus padus; Pseudotsuga menziesii; Quercus cerris; Quercus ilex;
Quercus petraea; Quercus pubescens; Quercus robur; Robinia pseudoacacia; Salix alba; Salix caprea; Salix cinerea; Sorbus aucuparia;
Tilia cordata; Tilia platyphyllos; Ulmus glabra; Ulmus laevis; Ulmus minor""".replace("\n", " ").split("; "))
RENAMED = {"Sorbus aria": "Aria edulis", "Sorbus domestica": "Cormus domestica", "Sorbus torminalis": "Aria torminalis",
           "Cupressus arizonica": "Hesperocyparis arizonica"}
# Not here: orchards, poplar and timber plantations, parks, and woods that are bare for now.
EMILIA_USES = {"Bosco", "Boschetto", "Area a vegetazione boschiva ed arbustiva in evoluzione", "Castagneto da frutto in attualità di coltura",
               "Formazione di origine artificiale su terreno agricolo", "Nuovo bosco creato come intervento compensativo",
               "Area boscata di pertinenza di infrastrutture"}


def read_emilia(row):
    kind = row["nometipo"]
    return (kind, row["nomecat"]) if row["nomeuso"] in EMILIA_USES and not re.match("Arbusteto|Saliceto arbustivo|Vegetazione", kind) else None


def trees_emilia(name, row):
    named = [" ".join(row[c].split()[:2]) for c in ("specie1", "specie2")]
    return sorted({RENAMED.get(n, n) for n in named if n in LATIN or n in RENAMED})


def read_lazio(row):
    # Shrubland. "Bosco di neoformazione" and the like stay, without species.
    return None if row["tipologia"].startswith("Arbusteti") else (row["tipologia"], row["categoria"])


def trees_lazio(name, row):
    # "Orno-ostrieto e boscaglie a carpinella" may be of Ostrya or of Carpinus orientalis, says the Region's report.
    return [] if "carpinella" in name else certain(f"{row['categoria']}, {name}")


# France names a tree only for stands it calls pure. Pin laricio and pin noir are both forms of Pinus nigra.
ESSENCES = {
    "Hêtre": "Fagus sylvatica", "Châtaignier": "Castanea sativa", "Robinier": "Robinia pseudoacacia", "Douglas": "Pseudotsuga menziesii",
    "Pin sylvestre": "Pinus sylvestris", "Pin maritime": "Pinus pinaster", "Pin d'Alep": "Pinus halepensis", "Pin laricio, pin noir": "Pinus nigra"}
# Names of two species or more, in the departments where only one of them makes woods. Elsewhere larches may be planted Larix kaempferi or
# hybrids, pines "à crochets ou cembro" may be either, and evergreen oaks may be cork oaks.
ALPS, PYRENEES = {"004", "005", "006", "026", "038", "073", "074"}, {"009", "031", "064", "065", "066"}
CORK_OAK = {"006", "011", "013", "02A", "02B", "033", "034", "040", "047", "064", "066", "083"}


def read_france(row):
    # LA: heath and grassland. "sans couvert arboré": felled or not yet grown.
    kind = row["tfv"].replace("\x92", "’")   # some files are not in the encoding they claim
    return None if row["code_tfv"].startswith("LA") or "sans couvert arboré" in kind else (kind, row["tfv_g11"])


def trees_france(name, row):
    department, named = re.search(r"_D(\w{3})_", row["file"])[1], row["essence"].replace("\x92", "'").replace("’", "'")
    if named == "Mélèze" and department in ALPS:
        return ["Larix decidua"]
    if named == "Pin à crochets, pin cembro" and department in PYRENEES:
        return ["Pinus uncinata"]
    if named == "Chênes sempervirents" and department not in CORK_OAK:
        return ["Quercus ilex"]
    return [ESSENCES[named]] if named in ESSENCES else []


FRANCE = """
001_2014-04-01 002_2017-10-04 003_2014-04-01 004_2014-04-01 005_2015-04-01 006_2021-03-01 007_2014-04-01 008_2022-04-01
009_2017-10-04 010_2021-03-01 011_2018-11-20 012_2014-04-01 013_2014-04-01 014_2014-04-01 015_2015-04-01 016_2018-01-15
017_2017-10-04 018_2014-04-01 019_2016-02-16 021_2017-10-04 022_2018-10-01 023_2017-05-10 024_2019-01-09 025_2016-02-16
026_2014-04-01 027_2014-04-01 028_2017-05-10 029_2014-04-01 02A_2017-05-10 02B_2016-02-16 030_2018-11-20 031_2019-01-09
032_2015-04-01 033_2017-05-10 034_2018-01-15 035_2018-10-01 036_2021-03-01 037_2017-05-10 038_2014-04-01 039_2016-02-16
040_2018-10-01 041_2017-05-10 042_2014-04-01 043_2021-11-15 044_2018-10-01 045_2015-04-01 046_2017-05-10 047_2018-10-01
048_2017-05-10 049_2018-10-01 050_2018-10-01 051_2021-03-01 052_2014-04-01 053_2018-10-01 054_2014-04-01 055_2015-04-01
056_2021-03-01 057_2014-04-01 058_2014-04-01 059_2014-04-01 060_2015-04-01 061_2014-04-01 062_2014-04-01 063_2014-04-01
064_2014-04-01 065_2014-04-01 066_2018-11-20 067_2014-04-01 068_2014-04-01 069_2014-04-01 070_2015-06-01 071_2018-11-20
072_2022-04-01 073_2014-04-01 074_2014-04-01 075_2018-01-15 076_2015-06-01 077_2017-10-04 078_2019-01-09 079_2014-04-01
080_2015-04-01 081_2014-04-01 082_2017-10-04 083_2015-04-01 084_2022-04-01 085_2014-04-01 086_2014-04-01 087_2016-02-16
088_2015-04-01 089_2014-04-01 090_2015-06-01 091_2018-01-15 092_2018-01-15 093_2018-01-15 094_2017-10-04 095_2015-04-01
""".split()   # department and date


# Spain gives up to three main species by code. The names are those of the map's dictionary (mfe25_dd.xlsx), in the spelling with most records in GBIF.
# Codes left out are groups or genera, such as 20 "Pinos", 49 "Otros quercus" and 57 "Salix spp.". "Quercus ilex" includes what others call Quercus rotundifolia.
SPAIN = {code: f"{genus} {name}" for code, genus, name in (item.split() for item in """
1 Heberdenia excelsa; 3 Frangula alnus; 4 Rhamnus alaternus; 5 Euonymus europaeus; 6 Myrtus communis; 8 Phillyrea latifolia; 9
Cornus sanguinea; 11 Ailanthus altissima; 12 Malus sylvestris; 13 Celtis australis; 14 Taxus baccata; 17 Cedrus atlantica; 18
Chamaecyparis lawsoniana; 21 Pinus sylvestris; 22 Pinus uncinata; 23 Pinus pinea; 24 Pinus halepensis; 25 Pinus nigra; 26 Pinus
pinaster; 27 Pinus canariensis; 28 Pinus radiata; 31 Abies alba; 32 Abies pinsapo; 33 Picea abies; 34 Pseudotsuga menziesii; 36
Cupressus sempervirens; 37 Juniperus communis; 38 Juniperus thurifera; 39 Juniperus phoenicea; 41 Quercus robur; 42 Quercus
petraea; 43 Quercus pyrenaica; 44 Quercus faginea; 45 Quercus ilex; 46 Quercus suber; 47 Quercus canariensis; 48 Quercus rubra; 51
Populus alba; 52 Populus tremula; 54 Alnus glutinosa; 55 Fraxinus angustifolia; 56 Ulmus minor; 58 Populus nigra; 61 Eucalyptus
globulus; 62 Eucalyptus camaldulensis; 64 Eucalyptus nitens; 65 Ilex aquifolium; 66 Olea europaea; 67 Ceratonia siliqua; 68
Arbutus unedo; 71 Fagus sylvatica; 72 Castanea sativa; 74 Corylus avellana; 75 Juglans regia; 76 Acer campestre; 79 Platanus
hispanica; 81 Myrica faya; 82 Ilex canariensis; 83 Erica arborea; 84 Persea indica; 85 Sideroxylon marmulano; 86 Picconia excelsa;
87 Ocotea foetens; 88 Apollonias barbujana; 92 Robinia pseudoacacia; 93 Pistacia terebinthus; 94 Laurus nobilis; 96 Rhus coriaria;
97 Sambucus nigra; 98 Carpinus betulus; 207 Acacia melanoxylon; 215 Crataegus monogyna; 217 Cedrus deodara; 219 Tetraclinis
articulata; 229 Pinus banksiana; 230 Pinus strobus; 235 Larix decidua; 236 Hesperocyparis arizonica; 237 Juniperus oxycedrus; 238
Juniperus turbinata; 243 Quercus pubescens; 244 Quercus lusitanica; 245 Quercus ilex; 253 Tamarix canariensis; 255 Fraxinus
excelsior; 256 Ulmus glabra; 257 Salix alba; 258 Populus canadensis; 264 Eucalyptus viminalis; 268 Arbutus canariensis; 273 Betula
pubescens; 275 Juglans nigra; 276 Acer monspessulanum; 277 Tilia cordata; 278 Aria edulis; 279 Platanus orientalis; 281 Myrica
rivas-martinezii; 282 Ilex perado; 283 Erica scoparia; 289 Pleiomeris canariensis; 291 Buxus balearica; 292 Styphnolobium
japonicum; 293 Pistacia atlantica; 294 Laurus azorica; 295 Prunus spinosa; 297 Sambucus racemosa; 299 Ficus carica; 307 Acacia
dealbata; 315 Crataegus laevigata; 317 Cedrus libani; 335 Larix kaempferi; 336 Hesperocyparis lusitanica; 337 Juniperus cedrus;
344 Quercus alpestris; 355 Fraxinus ornus; 356 Ulmus pumila; 357 Salix atrocinerea; 364 Eucalyptus gomphocephala; 373 Betula
pendula; 376 Acer negundo; 377 Tilia platyphyllos; 378 Sorbus aucuparia; 389 Rhamnus glandulosa; 392 Gleditsia triacanthos; 395
Prunus avium; 415 Crataegus laciniata; 435 Larix marschlinsii; 436 Hesperocyparis macrocarpa; 457 Salix babylonica; 464 Eucalyptus
robusta; 469 Phoenix canariensis; 476 Acer opalus; 478 Cormus domestica; 489 Visnea mocanera; 495 Prunus lusitanica; 499 Morus
alba; 515 Crataegus azarolus; 557 Salix cantabrica; 569 Dracaena draco; 576 Acer pseudoplatanus; 578 Aria torminalis; 595 Prunus
padus; 599 Morus nigra; 657 Salix caprea; 676 Acer platanoides; 678 Aria latifolia; 757 Salix eleagnos; 778 Aria chamaemespilus;
857 Salix fragilis; 858 Salix canariensis; 957 Salix purpurea""".split(";"))}
# Woods with trees in each region (code of the statistical office), as counted by the service. Without Ceuta and Melilla, which have none.
SPAIN_WOODS = {
    11: 49870, 12: 15400, 13: 7369, 21: 116867, 22: 16134, 23: 7946, 24: 68352, 30: 16700, 41: 154551, 42: 126142, 43: 46260, 51: 77987, 52: 42391,
    53: 5754, 61: 149136, 62: 7014, 70: 3510}


def trees_spain(name, row):
    return list(dict.fromkeys(SPAIN[code] for code in (row["id_sp1"], row["id_sp2"], row["id_sp3"]) if code in SPAIN))


# Québec: the codes of its dictionary (DICTIONNAIRE_CARTE_ECO_MAJ.xlsx) that mean one species, and those that mean a group.
QUEBEC = {code: (f"{genus} {name}", french) for code, genus, name, french in (item.split(None, 3) for item in """
BG Betula populifolia bouleau gris; BJ Betula alleghaniensis bouleau jaune; BP Betula papyrifera bouleau à papier; CB Quercus alba chêne
blanc; CC Carya cordiformis caryer cordiforme; CF Carya ovata caryer à fruits doux; CG Quercus macrocarpa chêne à gros fruits; CI Quercus
bicolor chêne bicolore; CR Quercus rubra chêne rouge; CT Prunus serotina cerisier tardif; EA Acer saccharinum érable argenté; EB Picea
glauca épinette blanche; EI Acer nigrum érable noir; EN Picea mariana épinette noire; EO Acer rubrum érable rouge; ES Acer saccharum érable
à sucre; EU Picea rubens épinette rouge; EV Picea abies épinette de Norvège; FA Fraxinus americana frêne d’Amérique; FO Fraxinus nigra frêne
noir; FP Fraxinus pennsylvanica frêne de Pennsylvanie; HG Fagus grandifolia hêtre à grandes feuilles; ME Larix decidua mélèze européen; MH
Larix marschlinsii mélèze hybride; MJ Larix kaempferi mélèze japonais; ML Larix laricina mélèze laricin; NC Juglans cinerea noyer cendré; NN
Juglans nigra noyer noir; OA Ulmus americana orme d’Amérique; OO Ulmus rubra orme rouge; OT Ulmus thomasii orme de Thomas; OV Ostrya
virginiana ostryer de Virginie; PA Populus balsamifera peuplier baumier; PB Pinus strobus pin blanc; PC Pinus rigida pin rigide; PD Populus
grandidentata peuplier à grandes dents; PG Pinus banksiana pin gris; PL Populus deltoides peuplier deltoïde; PR Pinus resinosa pin rouge; PS
Pinus sylvestris pin sylvestre; PT Populus tremuloides peuplier faux-tremble; PU Tsuga canadensis pruche du Canada; SB Abies balsamea sapin
baumier; TA Tilia americana tilleul d’Amérique; TO Thuja occidentalis thuya occidental""".replace("\n", " ").split(";"))}
QUEBEC_GROUPS = dict(item.split(None, 1) for item in """
CH chênes; EP épinettes; ER érables; FH feuillus de stations humides; FI feuillus intolérants à l’ombre; FN feuillus non commerciaux; FR
frênes; FT feuillus tolérants à l’ombre; FX feuillus indéterminés; FZ feuillus reboisés; OR ormes; PE peupliers; PH peuplier hybride; PI
pins; RX résineux indéterminés; RZ résineux reboisés; SE sapin baumier et épinette blanche""".replace("\n", " ").split(";"))
QUEBEC_COVER = dict(R="résineux", M="mélangé", F="feuillu")
# Seven more, 11M, 11N, 12K to 12N and 22P in the far east, give no shares of the trees, only codes of groups: they are left out.
QUEBEC_SHEETS = """
12E 12F 21E 21K 21L 21M 21N 21O 22A 22B 22C 22D 22E 22F 22G 22H 22I 22J 22K 22L 22M 22N 22O 23B 23C 31A 31B 31F
31G 31H 31I 31J 31K 31L 31M 31N 31O 31P 32A 32B 32C 32D 32E 32F 32G 32H 32I 32J 32K 32L 32N 32O 32P""".split()


# Without a type of cover it is water, open ground, or a wood felled or burnt that has not grown back. For `square` see Finland's.
QUEBEC_STANDS = """
SELECT q.*, p.geom FROM (
  SELECT p.fid AS number, CAST((b.minx + b.maxx) / 8000 + 1000 AS INTEGER) * 10000 + CAST((b.miny + b.maxy) / 8000 + 1000 AS INTEGER) AS square,
    p.type_couv, p.superficie AS area, e.trees
  FROM pee_maj_{sheet} p JOIN rtree_pee_maj_{sheet}_geom b ON b.id = p.fid
  LEFT JOIN (SELECT geoc_maj, etage, group_concat(essence || ':' || st_ess_pc) AS trees FROM essence_maj_{sheet} GROUP BY 1, 2) e
    ON e.geoc_maj = p.geoc_maj AND e.etage = coalesce(p.et_domi, 'SUP')
  WHERE p.type_couv IS NOT NULL ORDER BY square LIMIT -1) q CROSS JOIN pee_maj_{sheet} p ON p.fid = q.number"""


def quebec_shares(row):
    """[(code, % of the basal area), ...] in the main storey of the stand, the largest first."""
    return sorted(((code, int(share)) for code, share in (item.split(":") for item in (row["trees"] or "").split(",") if item)), key=lambda t: (-t[1], t[0]))


def read_quebec(row):
    cover, shares = f"Peuplement {QUEBEC_COVER[row['type_couv']]}", quebec_shares(row)
    if not shares:
        return cover, ""
    code = shares[0][0]
    return f"{cover} à {QUEBEC[code][1] if code in QUEBEC else QUEBEC_GROUPS.get(code, code)}".replace("’", "'"), ""


def trees_quebec(name, row):
    """The species with a fifth of the stand or more. SE is stated as two species, balsam fir and white spruce, without the share of each."""
    codes = [part for code, share in quebec_shares(row) if share >= 20 for part in (("SB", "EB") if code == "SE" else (code,))]
    return list(dict.fromkeys(QUEBEC[code][0] for code in codes if code in QUEBEC))


# Finland gives the species of each stand by code, from the list at https://koodistot.suomi.fi/codescheme;registryCode=metsarek;schemeCode=paapuulaji-v_1_0
# None: groups and genera. "Lehtipuu", any broadleaved tree, is what laser scanning tells of birches and aspens. "Sembramänty" is
# Pinus cembra by name, but most of those planted in Finland are Pinus sibirica.
FINLAND = {
    "1": ("mänty", "Pinus sylvestris"), "2": ("kuusi", "Picea abies"), "3": ("rauduskoivu", "Betula pendula"), "4": ("hieskoivu", "Betula pubescens"),
    "5": ("haapa", "Populus tremula"), "6": ("harmaaleppä", "Alnus incana"), "7": ("tervaleppä", "Alnus glutinosa"), "8": ("muu havupuu", None),
    "9": ("muu lehtipuu", None), "10": ("douglaskuusi", "Pseudotsuga menziesii"), "11": ("kataja", "Juniperus communis"),
    "12": ("kontortamänty", "Pinus contorta"), "13": ("kynäjalava", "Ulmus laevis"), "14": ("lehtikuusi", None), "15": ("metsälehmus", "Tilia cordata"),
    "16": ("mustakuusi", "Picea mariana"), "17": ("paju", None), "18": ("pihlaja", "Sorbus aucuparia"), "19": ("pihta", None), "20": ("raita", "Salix caprea"),
    "21": ("saarni", "Fraxinus excelsior"), "22": ("sembramänty", None), "23": ("serbiankuusi", "Picea omorika"), "24": ("tammi", "Quercus robur"),
    "25": ("tuomi", "Prunus padus"), "26": ("vaahtera", "Acer platanoides"), "27": ("visakoivu", "Betula pendula"), "28": ("vuorijalava", "Ulmus glabra"),
    "29": ("lehtipuu", None), "30": ("havupuu", None)}
FINLAND_FILES = """Etelä-Karjala Etelä-Pohjanmaa Etelä-Savo Kainuu Kanta-Häme Keski-Pohjanmaa Keski-Suomi Kymenlaakso Lappi_E Lappi_P Pirkanmaa Pohjanmaa
Pohjois-Karjala Pohjois-Pohjanmaa Pohjois-Savo Päijät-Häme Satakunta Uusimaa Varsinais-Suomi""".split()   # there is none for Åland
FINNISH = dict(FINLAND.values())
# The trees of today (class 2) and their cubic metres by species, without undergrowth (storey 2) and trees spared at felling (4).
# `square` numbers the squares of 4 km. The outlines are read last (LIMIT -1 keeps SQLite from changing that), so that only short rows are sorted.
FINLAND_STANDS = """
SELECT q.*, s.area, s.geometry FROM (
  SELECT s.id AS number, CAST((b.minx + b.maxx) / 8000 AS INTEGER) * 10000 + CAST((b.miny + b.maxy) / 8000 AS INTEGER) AS square,
    g.maingroup, t.developmentclass, t.maintreespecies,
    (SELECT group_concat(r.treespecies || ':' || r.volume, ' ') FROM treestratum r
     WHERE r.treestandid = t.treestandid AND ifnull(r.storey, '') NOT IN ('2', '4') AND r.volume > 0) AS volumes
  FROM stand s JOIN rtree_stand_geometry b ON b.id = s.id JOIN treestand t ON t.standid = s.standid AND t.treestandclass = '2'
  LEFT JOIN growthplacedata g ON g.standid = s.standid ORDER BY square LIMIT -1) q CROSS JOIN stand s ON s.id = q.number"""


def read_finland(row):
    """The main species, then those with a fifth of the timber or more, by their share."""
    # 1 and 2 are forest land and poorly growing forest land. A0: open, felled and not yet grown again.
    if row["maingroup"] not in ("1", "2") or row["developmentclass"] == "A0" or not row["maintreespecies"]:
        return None
    volumes = defaultdict(float)
    for code, volume in (item.split(":") for item in (row["volumes"] or "").split()):
        volumes[code] += float(volume)
    much = sorted((c for c in volumes if volumes[c] * 5 >= sum(volumes.values())), key=lambda c: -volumes[c])
    return ", ".join(dict.fromkeys(FINLAND[c][0] for c in (row["maintreespecies"], *much))).capitalize(), ""


def trees_finland(name, row):
    return list(dict.fromkeys(FINNISH[n] for n in name.lower().split(", ") if FINNISH[n]))


# Slovakia: the codes of trees in forest management plans, table 3 of <https://khulag.tuzvo.sk/sites/default/files/ciselniky_pouzivane_pri_vyhotovovani_psl.pdf>.
# DZ includes Quercus dalechampii and Q. polycarpa, of which there are hardly any records in Slovakia; DP includes Q. virgiliana.
SLOVAKIA = {code: (f"{genus} {name}", slovak) for code, genus, name, slovak in (item.split(None, 3) for item in """
SM Picea abies smrek obyčajný; SP Picea pungens smrek pichľavý; SO Picea omorika smrek omorikový; JD Abies alba jedľa biela; JO Abies
grandis jedľa obrovská; BO Pinus sylvestris borovica lesná; BC Pinus nigra borovica čierna; BB Pinus uncinata borovica barinná; BS Pinus
banksiana borovica Banksova; VJ Pinus strobus borovica hladká; KS Pinus mugo borovica horská (kosodrevina); DG Pseudotsuga menziesii
duglaska tisolistá; LB Pinus cembra borovica limbová; SC Larix decidua smrekovec opadavý; SJ Larix kaempferi smrekovec japonský; TX Taxus
baccata tis obyčajný; DL Quercus robur dub letný; DZ Quercus petraea dub zimný; DC Quercus rubra dub červený; DP Quercus pubescens dub
plstnatý; DX Quercus palustris dub močiarny; DS Quercus robur dub letný slavónsky; CR Quercus cerris dub cerový; BK Fagus sylvatica buk
lesný; HB Carpinus betulus hrab obyčajný; JH Acer pseudoplatanus javor horský; JM Acer platanoides javor mliečny; JP Acer campestre javor
poľný; JT Acer tataricum javor tatársky; JJ Acer negundo javorovec jaseňolistý; JS Fraxinus excelsior jaseň štíhly; JA Fraxinus americana
jaseň americký; JU Fraxinus angustifolia jaseň úzkolistý; JK Fraxinus ornus jaseň mannový; PJ Ailanthus altissima pajaseň žliazkatý; BH
Ulmus glabra brest horský; BP Ulmus minor brest poľný; VZ Ulmus laevis brest väzový; AG Robinia pseudoacacia agát biely; BA Betula pubescens
breza plstnatá; BR Betula pendula breza previsnutá; JL Alnus glutinosa jelša lepkavá; JX Alnus incana jelša sivá; JZ Alnus alnobetula jelša
zelená; VB Salix alba vŕba biela; VF Salix fragilis vŕba krehká; LM Tilia cordata lipa malolistá; LV Tilia platyphyllos lipa veľkolistá; OS
Populus tremula topoľ osikový; TC Populus nigra topoľ čierny; TI Populus canadensis topoľ I 214; TR Populus canadensis topoľ Robusta; TS
Populus canadensis topoľ kanadský; CS Prunus avium čerešňa vtáčia; MH Prunus mahaleb čerešňa mahalebková; JB Sorbus aucuparia jarabina
vtáčia; MK Aria edulis jarabina mukyňová; BX Aria torminalis jarabina brekyňová; OK Cormus domestica jarabina oskorušová; OC Juglans nigra
orech čierny; OV Juglans regia orech vlašský; GJ Castanea sativa gaštan jedlý; GK Aesculus hippocastanum pagaštan konský; TP Prunus padus
čremcha obyčajná; HR Pyrus pyraster hruška obyčajná; JN Malus sylvestris jabloň planá; BZ Sambucus nigra baza čierna; DR Cornus mas drieň
obyčajný; HJ Crataegus monogyna hloh jednosemenný; HO Crataegus laevigata hloh obyčajný; GT Gleditsia triacanthos gledíčia trojtŕňová""".replace("\n", " ").split(";"))}
# Codes of a genus, or of two species: TB is Populus alba or P. canescens.
SLOVAKIA_GROUPS = dict(item.split(None, 1) for item in """
JI javor introdukovaný; VK vŕba krovitá; VV vŕba hlavová; TB topoľ biely; PL platan; OH hikória, orechovec""".split(";"))


def stands_slovakia(path):
    """{stand: dict(trees="BK:65,HB:20", lowland=...)}, in % of the stand, its storeys added up. Trees left over from the former stand (storey 9) have no area."""
    area, shares, lowland = defaultdict(float), defaultdict(lambda: defaultdict(float)), set()
    with zipfile.ZipFile(path) as archive:
        name, = archive.namelist()
        for row in csv.DictReader(io.TextIOWrapper(archive.open(name), encoding="cp1250", newline=""), delimiter=";"):
            stand, storey = row["IDPS"], float(row["VYM"] or 0)
            area[stand] += storey
            for i in range(1, 9):
                if code := row[f"DR{i}"].strip():
                    shares[stand][code] += storey * float(row[f"ZS{i}"] or 0)
            if row["HSLT"].startswith("1"):   # the lowest of the eight belts of vegetation, that of oaks and floodplains
                lowland.add(stand)
    return {stand: dict(lowland=stand in lowland, trees=",".join(
        f"{code}:{share / area[stand]:.0f}" for code, share in sorted(shares[stand].items(), key=lambda t: (-t[1], t[0])) if share)) for stand in area}


def shares_slovakia(row):
    return [(code, int(share)) for code, share in (item.split(":") for item in row["trees"].split(","))]


def read_slovakia(row):
    # Without a stand it is a forest road, a meadow, water, rock and the like; without trees the stand is bare for now.
    if not row.get("trees"):
        return None
    code = shares_slovakia(row)[0][0]
    return f"Lesný porast, hlavná drevina {SLOVAKIA[code][1] if code in SLOVAKIA else SLOVAKIA_GROUPS.get(code, code)}", ""


def trees_slovakia(name, row):
    """The species with a fifth of the stand or more. JS may include Fraxinus angustifolia, the ash of the floodplains, so it names no species in the lowlands."""
    codes = [code for code, share in shares_slovakia(row) if share >= 20 and not (code == "JS" and row["lowland"])]
    return list(dict.fromkeys(SLOVAKIA[code][0] for code in codes if code in SLOVAKIA))


# Norway's map knows spruce, pine and broadleaved trees. Its 8.5 million stands are small, so neighbours alike in what is shown are made one, within
# each municipality (with `objectid AS stand` picked too, each would stay on its own). srhoydem is the mean height: 0 where all was felled. In "blanding"
# a conifer counts from a quarter of the stand, about what each has at least in "barblanding".
NORWAY = """SELECT komid, srtreslagsam AS treslag, srtreslagsam = 4 AND gran_prosent >= 25 AS gran, srtreslagsam = 4 AND furu_prosent >= 25 AS furu, geo
    FROM sr16 WHERE srtreslagsam BETWEEN 1 AND 5 AND srhoydem > 0"""
NORWAY_COUNTIES = "03 11 15 18 31 32 33 34 39 40 42 46 50 55 56".split()
NORWAY_KINDS = {1: "Grandominert", 2: "Furudominert", 3: "Barblanding", 4: "Blanding", 5: "Lauvdominert"}
# "Gran" is any spruce. In practice it is Picea abies in eastern and southern Norway and Trøndelag, and in the seven municipalities of Nordland where it
# is native and dominant (NIBIO Rapport 6/111/2020, page 22). Elsewhere spruce was planted, along the coast often Picea sitchensis: no species there.
NORWAY_SPRUCE = {3, 31, 32, 33, 34, 39, 40, 42, 50, 1811, 1813, 1824, 1825, 1826, 1832, 1833}


def trees_norway(name, row):
    spruce = row["treslag"] in (1, 3) or row["gran"]
    pine = row["treslag"] in (2, 3) or row["furu"]   # Pinus contorta makes 0.2% of the pine woods
    native = row["komid"] in NORWAY_SPRUCE or row["komid"] // 100 in NORWAY_SPRUCE
    return ["Picea abies"] * bool(spruce and native) + ["Pinus sylvestris"] * bool(pine)


# Czechia: the woods among the 44 classes of its map of ecosystems, by code, and the tree that the class means. The publisher's description of the 2022
# edition names the dominant tree of the natural ones. "Nepřírodní" are the managed woods. "Bučiny nepřírodní" names no tree on purpose: at sample points
# most of them were spruce on the forest institute's map. Oak and hornbeam, ravine, floodplain and bog woods have several trees.
CZECHIA = {code: (name, trees) for code, name, *trees in (
    ("D111", "Bory nepřírodní", "Pinus sylvestris"), ("D112", "Bučiny nepřírodní"), ("D113", "Doubravy a dubohabřiny nepřírodní"),
    ("D114", "Lužní a mokřadní lesy nepřírodní"), ("D115", "Porosty exotických dřevin"), ("D116", "Smrčiny nepřírodní", "Picea abies"),
    ("D117", "Les nepřírodní - neurčeno"), ("D121", "Lužní a mokřadní lesy přírodní"), ("D122", "Doubravy a dubohabřiny přírodní"),
    ("D123", "Suťové lesy přírodní"), ("D124", "Bučiny přírodní", "Fagus sylvatica"), ("D125", "Suché bory přírodní", "Pinus sylvestris"),
    ("D126", "Smrčiny přírodní", "Picea abies"), ("D127", "Rašelinné lesy přírodní"), ("D211", "Kosodřevina přírodní", "Pinus mugo"),
    ("D221", "Kosodřevina nepůvodní", "Pinus mugo"))}
CZECHIA_REGIONS = """Jihocesky Jihomoravsky Karlovarsky Kralovehradecky Liberecky Moravskoslezsky Olomoucky Pardubicky Plzensky Stredocesky Ustecky
Zlinsky""".split()


# Romania: habitats mapped for the management plans of protected areas, by code of the EU's Habitats Directive. The names are the official Romanian ones.
# A tree is listed if the ministry's own name of the habitat has it, unless the national guide says that such a wood may be without (Ghid sintetic de
# monitorizare, 2014, https://ibiol.ro/posmediu/pdf/Ghiduri/). It does not describe 91Z0. So none for 91M0, "pure or mixed" of three oaks, nor for 92A0 and 91E0, of willows, poplars or alders; beech
# alone for 9150, which may have fir; and for 91Y0 the hornbeam, as its oaks differ. 92D0 is not here: thickets of tamarisk.
ROMANIA = {code: (name, trees) for code, name, *trees in (item.strip().split(" | ") for item in """
9110 | Păduri de fag de tip Luzulo-Fagetum | Fagus sylvatica;
9130 | Păduri de fag de tip Asperulo-Fagetum | Fagus sylvatica;
9150 | Păduri medio-europene de fag din Cephalanthero-Fagion | Fagus sylvatica;
9160 | Păduri cu stejar pedunculat sau stejar subatlantic și medioeuropean și cu Carpinion betuli;
9170 | Păduri de stejar cu carpen de tip Galio-Carpinetum | Quercus petraea | Carpinus betulus;
9180 | Păduri din Tilio-Acerion pe versanți abrupți, grohotișuri și ravene | Acer pseudoplatanus | Fraxinus excelsior | Ulmus glabra;
91AA | Vegetație forestieră ponto-sarmatică cu stejar pufos | Quercus pubescens;
91D0 | Turbării cu vegetație forestieră;
91E0 | Păduri aluviale cu Alnus glutinosa și Fraxinus excelsior (Alno-Padion, Alnion incanae, Salicion albae);
91F0 | Păduri ripariene mixte cu Quercus robur, Ulmus laevis, Fraxinus excelsior sau Fraxinus angustifolia | Quercus robur;
91H0 | Vegetație forestieră panonică cu Quercus pubescens | Quercus pubescens;
91I0 | Vegetație de silvostepă eurosiberiană cu Quercus spp.;
91K0 | Păduri ilirice de Fagus sylvatica (Aremonio-Fagion) | Fagus sylvatica;
91L0 | Păduri ilirice de stejar cu carpen (Erythronio-Carpinion) | Quercus petraea;
91M0 | Păduri balcano-panonice de cer și gorun;
91Q0 | Păduri relictare cu Pinus sylvestris pe substrate calcaroase | Pinus sylvestris;
91V0 | Păduri dacice de fag (Symphyto-Fagion) | Fagus sylvatica;
91X0 | Păduri dobrogene de fag;
91Y0 | Păduri dacice de stejar și carpen | Carpinus betulus;
91Z0 | Păduri de tei argintiu specifice zonei Moesice | Tilia tomentosa;
9260 | Păduri de Castanea sativa | Castanea sativa | Quercus petraea;
92A0 | Zăvoaie cu Salix alba și Populus alba;
9410 | Păduri acidofile de Picea abies din regiunea montană (Vaccinio-Piceetea) | Picea abies;
9420 | Păduri de Larix decidua și/sau Pinus cembra din regiunea montană;
9530 | Vegetație forestieră sub-mediteraneeană cu endemitul Pinus nigra ssp. banatica | Pinus nigra
""".split(";"))}
ROMANIA_AREAS = 37641   # with a code that starts with 9, as counted by the service


def read_romania(row):
    code = row["id_localid"]
    return (ROMANIA[code][0], "") if code in ROMANIA else None


def estimated(classes):
    """`read` and `trees` for maps made from satellite images, given [(name of the class, its species ... or None), ...] in the order of their numbers from 1 up."""
    read = lambda row: (f"Dominant: {classes[row['class'] - 1][0]} (satellite estimate)", "")
    return read, lambda name, row: [species for species in classes[row["class"] - 1][1:] if species]


# Ontario and British Columbia: forest inventories with the share of each species, as codes, from the official tables: "FIM Forest Resources Inventory
# Technical Specifications" (November 2009, A1.15) and "Inventory Ground Sampling Field Guide" (Tree Species). None: groups, hybrids and genera.
ONTARIO = {code: (english, species) for code, english, species in (item.strip().split(" = ") for item in """
Ab = black ash = Fraxinus nigra; Ag = red ash = Fraxinus pennsylvanica; Aw = white ash = Fraxinus americana; Bb = blue-beech = Carpinus caroliniana; Bc = cherry birch =
Betula lenta; Bd = basswood = Tilia americana; Be = American beech = Fagus grandifolia; Bf = balsam fir = Abies balsamea; Bg = grey birch = Betula populifolia; Bl = big leaf
linden = Tilia platyphyllos; Bn = butternut = Juglans cinerea; Bp = European white birch = Betula pendula; Bw = white birch = Betula papyrifera; By = yellow birch =
Betula alleghaniensis; Cb = black cherry = Prunus serotina; Cd = American chestnut = Castanea dentate; Cr = eastern red cedar = Juniperus virginiana; Ct = cucumber tree =
Magnolia acuminata; Cw = eastern white cedar = Thuja occidentalis; Er = red elm = Ulmus rubra; Ew = white elm = Ulmus americana; Hb = bitternut hickory = Carya cordiformis;
He = eastern hemlock = Tsuga canadensis; Hs = shagbark hickory = Carya ovata; Iw = ironwood = Ostrya virginiana; La = tamarack = Larix laricina; Lb = black locust =
Robinia pseudoacacia; Le = European larch = Larix decidua; Mb = black maple = Acer nigrum; Mh = sugar maple = Acer saccharum; Mm = Manitoba maple = Acer negundo; Mn = Norway
maple = Acer platanoides; Mp = striped maple = Acer pensylvanicum; Mr = red maple = Acer rubrum; Ms = silver maple = Acer saccharinum; Mt = mountain maple = Acer spicatum; Ob =
bur oak = Quercus macrocarpa; Op = pin oak = Quercus palustris; Or = red oak = Quercus rubra; Ow = white oak = Quercus alba; Pb = balsam poplar = Populus balsamifera; Pe =
silver poplar = Populus alba; Pj = jack pine = Pinus banksiana; Pl = largetooth aspen = Populus grandidentata; Pn = Austrian pine = Pinus nigra; Pr = red pine = Pinus
resinosa; Ps = Scots pine = Pinus sylvestris; Pt = trembling aspen = Populus tremuloides; Pw = white pine = Pinus strobus; Sb = black spruce = Picea mariana; Sc = Colorado
spruce = Picea pungens; Sn = Norway spruce = Picea abies; Sr = red spruce = Picea rubens; Sw = white spruce = Picea glauca; Tp = tulip tree = Liriodendron tulipifera; Wb =
black walnut = Juglans nigra""".replace("\n", " ").replace("dentate", "dentata").split(";"))}
BRITISH_COLUMBIA = {code: (english, species) for code, english, species in (item.strip().split(" = ") for item in """
BA = amabilis fir = Abies amabilis; BG = grand fir = Abies grandis; BL = subalpine fir = Abies lasiocarpa; CW = western redcedar = Thuja plicata; FD = Douglas-fir =
Pseudotsuga menziesii; FDC = coastal Douglas-fir = Pseudotsuga menziesii; FDI = interior Douglas-fir = Pseudotsuga menziesii; HM = mountain hemlock = Tsuga mertensiana; HW =
western hemlock = Tsuga heterophylla; JR = Rocky Mountain juniper = Juniperus scopulorum; LA = alpine larch = Larix lyallii; LT = tamarack = Larix laricina; LW = western
larch = Larix occidentalis; PA = whitebark pine = Pinus albicaulis; PF = limber pine = Pinus flexilis; PJ = jack pine = Pinus banksiana; PL = lodgepole pine = Pinus
contorta; PLC = coastal lodgepole pine = Pinus contorta; PLI = interior lodgepole pine = Pinus contorta; PW = western white pine = Pinus monticola; PY = ponderosa pine =
Pinus ponderosa; SB = black spruce = Picea mariana; SE = Engelmann spruce = Picea engelmannii; SS = Sitka spruce = Picea sitchensis; SW = white spruce = Picea glauca; TW =
western yew = Taxus brevifolia; YC = yellow-cedar = Callitropsis nootkatensis; ACB = balsam poplar = Populus balsamifera; ACT = black cottonwood = Populus trichocarpa; AT =
trembling aspen = Populus tremuloides; DR = red alder = Alnus rubra; EP = paper birch = Betula papyrifera; EW = water birch = Betula occidentalis; GP = Pacific dogwood =
Cornus nuttallii; KC = cascara = Frangula purshiana; MB = bigleaf maple = Acer macrophyllum; QG = Garry oak = Quercus garryana; RA = arbutus =
Arbutus menziesii""".replace("\n", " ").split(";"))}
CANADA_GROUPS = dict(ontario=dict(PO="poplar", CE="cedar", Hi="hickory", OX="oak", SX="spruce", PX="pine", AX="ash"),
                     bc=dict(S="spruce", SX="hybrid spruce", SXW="hybrid spruce", SXL="hybrid spruce", SXS="hybrid spruce", SXE="hybrid spruce", AC="poplar", E="birch",
                             EA="Alaska paper birch", B="fir", H="hemlock", P="pine", L="larch", A="poplar", AX="hybrid poplar", X="unknown", XC="unknown conifer", XH="unknown hardwood"))
# The stands, in the order of the squares of 4 km in which neighbours alike are joined. `joined` wants an area too, but the outlines are measured instead.
CANADA_STANDS = """SELECT a.comp, a.square, 0 AS area, a.geom
    FROM (SELECT fid, square FROM areas ORDER BY square LIMIT -1) q CROSS JOIN areas a ON a.fid = q.fid"""
CANADA_SQUARE = "CAST(ST_X(ST_Centroid(Shape)) / 4000 + 1000 AS INTEGER) * 10000 + CAST(ST_Y(ST_Centroid(Shape)) / 4000 AS INTEGER) AS square, Shape"
# FOR is productive forest: not the treed bogs and rocks, water, or fields. DEPHARV and DEPNAT: lately cut or burnt, and not grown again yet.
ONTARIO_FORESTS = f"""SELECT OSPCOMP AS comp, {CANADA_SQUARE} FROM "{{layer}}" WHERE POLYTYPE = 'FOR' AND trim(OSPCOMP) <> '' AND trim(DEVSTAGE) NOT IN ('DEPHARV', 'DEPNAT')"""
# One file for the whole province, read by sheets of the 1:250,000 map. Treed land only: 10 million hectares of alpine and other open land have species too.
BC_SHEETS = tuple("""
082A 082B 082C 082D 082E 082F 082G 082H 082J 082K 082L 082M 082N 082O 083B 083C 083D 083E 083F 092A 092B 092C 092E 092F 092G 092H 092I 092J 092K 092L
092M 092N 092O 092P 093A 093B 093C 093D 093E 093F 093G 093H 093I 093J 093K 093L 093M 093N 093O 093P 094A 094B 094C 094D 094E 094F 094G 094H 094I 094J
094K 094L 094M 094N 094O 094P 095A 095B 095C 095D 102I 102O 102P 103A 103B 103C 103F 103G 103H 103I 103J 103K 103O 103P 104A 104B 104F 104G 104H 104I
104J 104K 104M 104N 104O 104P 105A 105B 105C 105D 114O 114P 115A
""".split())
# 45,000 stands on the coast, half a million hectares, have species without shares: only the first, which leads, is taken.
BC_FORESTS = f"""SELECT SPECIES_CD_1 || ' ' || CAST(ifnull(SPECIES_PCT_1, 100) AS INTEGER) {" ".join(f"|| ifnull(' ' || SPECIES_CD_{i} || ' ' || CAST(SPECIES_PCT_{i} AS INTEGER), '')" for i in range(2, 6))} AS comp,
    {CANADA_SQUARE} FROM VEG_COMP_LYR_R1_POLY
    WHERE MAP_ID >= '{{part}}' AND MAP_ID < '{{part}}~' AND BCLCS_LEVEL_1 = 'V' AND BCLCS_LEVEL_2 = 'T' AND SPECIES_CD_1 IS NOT NULL"""
# A file for each management unit: name here, name at the publisher, layer with the stands.
ONTARIO_UNITS = [line.split() for line in """
AbitibiRiver_2011 pp_FRI_FIMv2_AbitibiRiver_2011_2D.zip Polygon_Forest_Updated24072018
AlgomaForest_2013 pp_FRI_FIMv2_AlgomaForest_2013_2D.zip Algoma_Forest_2D
AlgonquinPark_2011 pp_FRI_FIMv2_AlgonquinPark_2011_2D.zip Polygon_Forest_2D
BancroftMindenForest_2008 pp_FRI_FIMv2_BancroftMindenForest_2008_2D.zip BA_FinalLayer
MarathomBlock_2008 pp_FRI_FIMv2_MarathomBlock_2008_2D.zip Marathon_Block
BlackSpruceForest_2015 pp_FRI_FIMv2_BlackSpruceForest_2015_2D.zip FOREST_2D
CaribouForest_175_2012 pp_FRI_FIMv2_CaribouForest_(175)_2012_2D.zip Polygon_Forest
CrossrouteForest_2010 pp_FRI_FIMv2_CrossrouteForest_2D_2010.zip Crossroute_Forest
Dogriver_MatawinForest_2012 pp_FRI_FIMv2_Dogriver_MatawinForest_2012_2D.zip Polygon_Forest
DrydenForest_2015 pp_FRI_FIMv2_DrydenForest_2015_2D.zip Polygon_Forest_2D
EnglishRiverForest_2013 pp_FRI_FIMv2_EnglishRiverForest_2013_2D.zip Polygon_Forest_Trim
FARNORTHCENTRAL_2016 pp_FRI_FIMv2_FARNORTHCENTRAL_2016_2D.gdb.zip Final_FNC
FARNORTHEAST_2016 pp_FRI_FIMv2_FARNORTHEAST_2016_2D_DRAFT.gdb.zip FarNorEast_INV_2
Far_North_West_2016 pp_FRI_FIMv2_Far_North_West_2016_2D.gdb.zip Far_North_West_Forest_2D
FrenchSevernForest_2011 pp_FRI_FIMv2_FrenchSevernForest_2011_2D.zip French_Severn_Forest
GordenCosensForest_2012 pp_FRI_FIMv2_GordenCosensForest_2012_2D.zip Polygon_Forest
HearstForest_2007 pp_FRI_FIMv2_HearstForest_2007_2D.zip Polygon_Forest
KenoraForest_644_2015 pp_FRI_FIMv2_KenoraForest_(644)_2015_2D.zip Polygon_Forest_Kenora_2D
LacSeulForest_2015 pp_FRI_FIMv2_LacSeulForest_2015_2D.zip Lac_Seul_Forest_2D
LakeNipigonForest_2014 pp_FRI_FIMv2_LakeNipigonForest_2014_2D.zip LakeNipForest
LakeSuperior_PP_2016 pp_FRI_FIMv2_LakeSuperior_(PP)_2016_2D.zip Pforest_LSPP_Nov24_2017
LakeHeadForest_796_2009 pp_FRI_FIMv2_LakeHeadForest_(796)_2009_2D.zip LAKEHEAD_FOREST
MagpieForest565_2014 pp_FRI_FIMv2_MagpieForest(565)_2014_2D.zip Pforest_2D
Martel_Forest509_2015 pp_FRI_FIMv2_Martel_Forest(509)_2015_2D.zip MAR_FRI_2D
MazinawLanark_Forest_140_2014 pp_FRI_FIMv2_MazinawLanark_Forest_(140)_2014_2D.zip forest_2D
Nagagami_Forest390_2014 pp_FRI_FIMv2_Nagagami_Forest(390)_2014_2D.zip NagInv_Version3
NorthShore_Forest_630_2013 pp_FRI_FIMv2_NorthShore_Forest_(630)_2013_2D.zip Northshore_2D
Ogoki_Forest_796_2010 pp_FRI_FIMv2_Ogoki_Forest_(796)_2010_2D.zip Polygon_Forest_2D
PinelandForest421_2011 pp_FRI_FIMv2_PinelandForest(421)_2011_2D.zip Pineland_eFRI
PukaskwaPark_2012 pp_FRI_FIMv2_PukaskwaPark_2012_2D.zip Pukaskwa_FRI_2D
QueticoPP_2009 pp_FRI_FIMv2_QueticoPP_2009_2D.zip Polygon_Forest_2D
RedLakeForest_2010 pp_FRI_FIMv2_RedLakeForest_2010_2D.zip Redlake
SapaweForest853_2013 pp_FRI_FIMv2_SapaweForest(853)_2013_2D.zip Sapawe_Pforest_noER_noCR
SpanishForest210_2013 pp_FRI_FIMv2_SpanishForest(210)_2013_2D.zip SpanishForest_2D
SudburyForest889_2013 pp_FRI_FIMv2_SudburyForest(889)_2013_2D.zip Sudbury_Forest2D
TemagamiForest898_2013 pp_FRI_FIMv2_TemagamiForest(898)_2013_2D.zip Temagami
TimiskamingForest280_2014 pp_FRI_FIMv2_TimiskamingForest(280)_2014_2D.zip Polygon_Forest_2D
TroutLakeForest120_2013 pp_FRI_FIMv2_TroutLakeForest(120)_2013_2D.zip Polygon_Forest_13082016
Wabakimi_PP_2012 pp_FRI_FIMv2_Wabakimi_PP_2012_2D.zip Polygon_Forest
WabigoonForest130_2010 pp_FRI_FIMv2_WabigoonForest(130)_2010_2D.zip Wabigoon_2D
WhiskeyJack_2008 pp_FRI_FIMv2_WhiskeyJack_2008_2D.zip Pforest2D
WhiteRiverForest_2010 pp_FRI_FIMv2_WhiteRiverForest_2010_2D.zip Polygon_Forest
WoodlandCaribouPP_2009 pp_FRI_FIMv2_WoodlandCaribouPP_2009_2D.zip WCP_Seamless
Nipissing 7ef7f1e9-6db6-4f56-86d4-cd7f2cb9c82a-NiF.zip Nipissing_Forest_3D
""".strip().split("\n")]


def canada_shares(row):
    """[(code, % of the crown cover), ...] of a stand, the largest first. Ontario writes "Sb  60Bf  40", and British Columbia's columns are put together alike."""
    return sorted(((code, int(share)) for code, share in re.findall(r"([A-Za-z]+) *(\d+)", row["comp"])), key=lambda t: -t[1])


def stands_of(species, groups):
    """`read` and `trees` for such a map: the type tells the leading species, and the trees are those with a fifth of the stand or more."""
    def read(row):
        shares = canada_shares(row)
        return (f"Forest, leading species {species[shares[0][0]][0] if shares[0][0] in species else groups.get(shares[0][0], shares[0][0])}", "") if shares else None
    return read, lambda name, row: list(dict.fromkeys(species[code][1] for code, share in canada_shares(row) if share >= 20 and code in species))


# Portugal: the woods, and the pastures and fields under trees (montado), among the classes of its map of land use. Its words name one species each, except
# "eucalipto": nearly all of it is Eucalyptus globulus (florestas.pt, "As espécies florestais mais comuns"). "Azinheira" is the holm oak that GBIF calls
# Quercus rotundifolia, as nine in ten of its records in Portugal do; Spain's map says Quercus ilex for it.
PORTUGAL = {"sobreiro": "Quercus suber", "azinheira": "Quercus rotundifolia", "castanheiro": "Castanea sativa", "alfarrobeira": "Ceratonia siliqua",
            "eucalipto": "Eucalyptus globulus", "pinheiro bravo": "Pinus pinaster", "pinheiro manso": "Pinus pinea"}


def trees_portugal(name, row):
    return [PORTUGAL[tree]] if (tree := name.partition(" de ")[2]) in PORTUGAL else []


# Iceland: the letters of its catalogue "510 Skógrækt" (January 2023), which stand for genera, and the species that each means there, by the forest service's
# own reports (FRA 2010, and the Forest Reference Level 2021-2025, pages on the "FMPs"). Birch is "predominantly" the native one. Most pine is Pinus contorta
# and most larch "Siberian or Russian", one species for Kew: the others are few, but a plantation may be of them. Spruce may be of five, so it names none.
ICELAND = {code: (name, trees) for code, name, *trees in (
    ("B", "birki", "Betula pubescens"), ("E", "elri"), ("F", "fura", "Pinus contorta"), ("G", "greni"), ("L", "lerki", "Larix sibirica"),
    ("R", "reynir", "Sorbus aucuparia"), ("V", "víðir"), ("Þi", "þinur"), ("Þö", "þöll"), ("Ö", "ösp", "Populus trichocarpa"),
    ("A", "askur", "Fraxinus excelsior"), ("Á", "álmur", "Ulmus glabra"), ("D", "döglingsviður", "Pseudotsuga menziesii"), ("YT", "ýmsar tegundir"))}


def planted_iceland(row):
    """The letters of up to three main trees, in their order."""
    return list(dict.fromkeys(code for n in "123" if (code := row[f"yfirtegund{n}"]) in ICELAND))


def read_iceland(row):
    if "grodurfelag_text" in row:   # the natural birch: woods, and scrub (birkikjarr) to leave out
        return ("Birkiskógur", "") if row["grodurfelag_text"] == "Birkiskógur" else None
    return "Ræktað skóglendi: " + (", ".join(ICELAND[code][0] for code in planted_iceland(row)) or "tegund óskráð"), ""


def trees_iceland(name, row):
    return ["Betula pubescens"] if name == "Birkiskógur" else [species for code in planted_iceland(row) for species in ICELAND[code][1]]


# Germany, by the German Aerospace Center. Its authors say which species they mean (Wegler et al. 2025, table 1). Oak and birch are two species each. Larch they
# take for Larix decidua, but Larix kaempferi is planted too and they do not tell them apart. Douglas fir names no tree on purpose: where official maps could be
# compared, 5 to 10% of these areas were Douglas fir and most of the others spruce, and it covers twice the area that the national inventory has. Alder names none
# either: 21% of it was right in Thüringen.
GERMANY = [("pine", "Pinus sylvestris"), ("spruce", "Picea abies"), ("Douglas fir, often mistaken for spruce", None), ("larch", None), ("fir", "Abies alba"),
           ("beech", "Fagus sylvatica"), ("oak", None), ("birch", None), ("alder, often mistaken", None), ("other broadleaves", None)]
# Nordrhein-Westfalen, by the state's forest service, in the order of its values from 2 (1 is bare). It speaks of groups, but only one beech, pine, spruce or
# Douglas fir makes woods to speak of there.
NRW = [("oak", None), ("beech", "Fagus sylvatica"), ("ash, maple and other hardwoods", None), ("birch, alder and other softwoods", None), ("poplar", None),
       ("pine", "Pinus sylvestris"), ("larch", None), ("spruce", "Picea abies"), ("Douglas fir", "Pseudotsuga menziesii")]

# Sweden, by the Environmental Protection Agency. 70% or more of the crowns are of the tree named; "pine" also has the planted Pinus contorta, some 5% of the pine
# forest in the national inventory, and the few larches. The low forest is that of the mountains, 2 to 5 metres high. "Noble" broadleaves are oak, beech, ash ...
SWEDEN = [("pine", "Pinus sylvestris"), ("spruce", "Picea abies"), ("pine and spruce", "Pinus sylvestris", "Picea abies"), ("conifers and broadleaves", None),
          ("birch, aspen, alder and other common broadleaves", None), ("oak, beech and other noble broadleaves", None),
          ("common broadleaves with some oak, beech or other noble ones", None), ("low mountain forest", None)]

# Thüringen: the forest service's abbreviations. No key was found on its pages; most are in that of Brandenburg's service (Betriebsanweisung zur Forsteinrichtung,
# Heft 2, 2.8), the others are plain German names (BU Buche, EB Eberesche). Not named, as groups or unclear: AH, AHS, BI, EI, EIS, ER, HLA, KB, LA, LI, MB, PA, UL ...
THUERINGEN = {code: f"{genus} {name}" for code, genus, name in (item.split() for item in """
AS Populus tremula; BAH Acer pseudoplatanus; BFI Picea pungens; BU Fagus sylvatica; BUL Ulmus glabra; CTA Abies concolor; DGL Pseudotsuga menziesii; EB
Sorbus aucuparia; EIB Taxus baccata; EK Castanea sativa; EL Aria torminalis; ELA Larix decidua; ES Fraxinus excelsior; ETA Abies procera; FAH Acer
campestre; FI Picea abies; GBI Betula pendula; HBU Carpinus betulus; JLA Larix kaempferi; KI Pinus sylvestris; KTA Abies grandis;
MBI Betula pubescens; MKI Pinus contorta; NBS Juglans nigra; NTA Abies nordmanniana; OFI Picea omorika; REI Quercus rubra;
ROB Robinia pseudoacacia; SAH Acer platanoides; SAW Salix caprea; SEI Quercus robur; SFI Picea sitchensis; SKI Pinus nigra; SLI Tilia
platyphyllos; SPA Populus nigra; TEI Quercus petraea; WER Alnus incana; WKI Pinus strobus; WLI Tilia cordata; WTA Abies alba""".split(";"))}


def by_name(trees):
    """For the maps whose species follow from the type alone."""
    return lambda name, row: trees(name)


FVG = Source(
    1, "Friuli Venezia Giulia", None, "Regione autonoma Friuli Venezia Giulia, Tipologia forestale (IODL 2.0)",
    "https://irdat.regione.fvg.it/consultatore-dati-ambientali-territoriali/detail/irdat/10191/direct",
    [("https://irdat.regione.fvg.it/consultatore-dati-ambientali-territoriali/detail/irdat/dataset/10191/download/383?net=null&refSys=6708",
      "fvg-tipi-forestali.zip")],
    6708, "RDN2008.*33N", lambda row: (row["nome_tipo"], row["nome_cat"].capitalize()), by_name(trees_of),
    lambda row: float(row["area"] or 0), "cp1252")

SOURCES = dict(
    friuli=FVG,
    veneto=Source(
        2, "Veneto", 2005, "Regione del Veneto, U.O. Foreste, Selvicoltura ed Economia montana, Carta forestale regionale, types (IODL 2.0)",
        "https://www.regione.veneto.it/web/agricoltura-e-foreste/ricerca-forestale-e-cartografia",
        # Woods, and open ones with a cover of 10 to 30%. The download on the page itself has only 18 broad categories.
        [("https://idt2-geoserver.regione.veneto.it/geoserver/ows?service=WFS&version=2.0.0&request=GetFeature&srsName=EPSG:3003&outputFormat=SHAPE-ZIP"
          f"&format_options=charset:UTF-8&typeNames=rv:{layer}", name)
         for layer, name in (("c0605011_categforestali_c", "veneto-tipi-forestali.zip"), ("c0605021_categforestalici", "veneto-bosco-rado.zip"))],
        3003, "Monte Mario / Italy zone 1", read_veneto, by_name(certain), lambda row: float(row["sup_ha"] or 0)),
    trentino=Source(
        3, "Trentino", 2021, "Provincia autonoma di Trento, Tipi forestali integrati (CC BY 4.0)",
        "https://geodati.gov.it/resource/id/p_TN:920383ad-092c-4f8f-8f8a-1c9db904b36f",
        [("https://siatservices.provincia.tn.it/idt/vector/p_TN_920383ad-092c-4f8f-8f8a-1c9db904b36f.zip", "trentino-tipi-forestali.zip")],
        25832, "ETRS_1989.*32N", lambda row: (row["tipi_descr"].capitalize(), ""), by_name(certain),
        lambda row: float(row["area_m2"]) / 1e4),
    lombardia=Source(
        4, "Lombardia", 2025, "Regione Lombardia, Carta forestale (CC BY 4.0)",
        "https://geodati.gov.it/resource/id/r_lombar:7ceabf1c-28b2-4c0b-b4ba-4be3d17afa33",
        [("http://www.geoportale.regione.lombardia.it/rlregis_download/service/package?dbId=373&cod=03", "lombardia-carta-forestale.zip")],
        32632, "WGS_1984.*32N", read_lombardia, by_name(trees_lombardia), lambda row: float(row["shape_area"]) / 1e4),
    piemonte=Source(
        5, "Piemonte", 2025, "Regione Piemonte, Carta forestale regionale 2025 (CC BY 4.0)",
        "https://geodati.gov.it/resource/id/r_piemon:130b499f-3e2d-4388-8cf0-66892cd7ee25",
        [("https://www.datigeo-piem-download.it/direct/Geoportale/RegionePiemonte/SIFOR/CF_2025.gpkg", "piemonte-carta-forestale.gpkg")],
        32632, "", read_piemonte, trees_piemonte),
    liguria=Source(
        6, "Liguria", 2025, "Regione Liguria, Tipi forestali 2025 (CC BY 4.0)", "https://geodati.gov.it/resource/id/r_liguri:D.2661",
        # The service gives at most 5,000 areas at a time.
        [("https://geoservizi.regione.liguria.it/geoserver/M2661/wfs?service=WFS&version=2.0.0&request=GetFeature&typeNames=M2661:L10450"
          f"&outputFormat=SHAPE-ZIP&count=5000&sortBy=ogr_fid&startIndex={start}", f"liguria-tipi-forestali-{start:05}.zip")
         for start in range(0, 55000, 5000)],
        25832, "ETRS.*(32N|zone 32)", read_liguria, by_name(standing)),
    emilia=Source(
        7, "Emilia-Romagna", 2025, "Regione Emilia-Romagna, Carta forestale regionale 2025 (CC BY 4.0)",
        "https://ambiente.regione.emilia-romagna.it/it/parchi-natura2000/foreste/quadro-conoscitivo/sistema-informativo-regionale/carta-forestale-regionale",
        [("https://ambiente.regione.emilia-romagna.it/it/parchi-natura2000/foreste/quadro-conoscitivo/sistema-informativo-regionale/"
          f"carta-forestale-regionale/cartaforestale{p}.zip/@@download/file", f"emilia-carta-forestale-{p}.zip")
         for p in "bo fc fe mo pc pr ra re rn".split()],
        7791, "RDN2008.*32N", read_emilia, trees_emilia, lambda row: float(row["area_ha"])),
    lazio=Source(
        8, "Lazio", 2011, "Regione Lazio, Carta forestale su base tipologica (CC BY 4.0)",
        "https://dati.lazio.it/dataset/carta-forestale-su-base-tipologica-della-regione-lazio",
        [("https://geoportale.regione.lazio.it/geoserver/ows?service=WFS&version=1.0.0&request=GetFeature&typename=geonode%3Atipi_forestali2"
          "&outputFormat=SHAPE-ZIP&srs=EPSG%3A25833&format_options=charset%3AUTF-8", "lazio-carta-forestale.zip")],
        25833, "ETRS.*(33N|zone 33)", read_lazio, trees_lazio, lambda row: float(row["hectares"])),
    france=Source(
        9, "France", 2022, "IGN, BD Forêt version 2, departments dated 2014 to 2022 (Licence Ouverte 2.0)", "https://www.data.gouv.fr/datasets/bd-foret-r",
        [(f"https://data.geopf.fr/telechargement/download/BDFORET/{name}/{name}.7z", f"{name}.7z")
         for name in (f"BDFORET_2-0__SHP_LAMB93_D{d}" for d in FRANCE)],
        2154, "RGF.*93", read_france, trees_france, area="FR"),
    spain=Source(
        10, "Spain", 2025, "© Ministerio para la Transición Ecológica y el Reto Demográfico, Mapa Forestal de España 1:25.000, regions dated 2011 to 2025 (CC BY 4.0)",
        "https://iepnb.gob.es/recursos/servicios-interoperables",
        [("https://iepnb.gob.es/geoserver/mfe25/wfs?service=WFS&version=2.0.0&request=GetFeature&typeNames=mfe25:mfe25_form_arbolada&outputFormat=SHAPE-ZIP"
          f"&srsName=EPSG:4326&count=5000&sortBy=objectid&startIndex={start}&CQL_FILTER=cd_nuts2={region}%20AND%20id_sp1%3E0"
          "&propertyName=objectid,cd_nuts2,cd_pro_ine,descr_forarb,nb_tipestr,nm_fccarb,id_sp1,nm_o1,id_sp2,nm_o2,id_sp3,nm_o3,area,geom",
          f"mfe25-{region}-{start}.zip") for region, count in SPAIN_WOODS.items() for start in range(0, count, 5000)],
        4326, "World Geodetic System 1984", lambda row: (row["descr_fora"], row["nb_tipestr"]), trees_spain, lambda row: float(row["area"]),
        encoding="latin1", area="ES"),
    quebec=Source(
        11, "Québec", 2026, "Ministère des Ressources naturelles et des Forêts du Québec, Carte écoforestière à jour, 2026 (CC BY 4.0)",
        "https://www.donneesquebec.ca/recherche/dataset/carte-ecoforestiere-avec-perturbations",
        [("https://diffusion.mffp.gouv.qc.ca/Diffusion/DonneeGratuite/Foret/DONNEES_FOR_ECO_SUD/Cartes_ecoforestieres_perturbations/02-Donnees/Decoupage250K/"
          f"{sheet}/CARTE_ECO_MAJ_{sheet}_GPKG.zip", f"CARTE_ECO_MAJ_{sheet}_GPKG.zip") for sheet in QUEBEC_SHEETS],
        32198, "", read_quebec, trees_quebec, lambda row: row["area"], area="CA", joined=True, query=QUEBEC_STANDS),
    finland=Source(
        12, "Finland", 2026, "Sisältää Suomen metsäkeskuksen metsävarakuviot-aineistoa 12/2026 (CC BY 4.0)",
        "https://www.metsakeskus.fi/fi/metsa-ja-luontotieto/rajapinnat-ja-paikkatietoaineistot/paikkatietoaineistot",
        [(f"https://avoin.metsakeskus.fi/aineistot/MV/Maakunta/MV_{quote(name)}.zip", f"finland-{name}.zip") for name in FINLAND_FILES],
        3067, "", read_finland, trees_finland, lambda row: row["area"], area="FI", query=FINLAND_STANDS, joined=True),
    slovakia=Source(
        19, "Slovakia", 2025, "Národné lesnícke centrum, JPRL a opis lesných porastov 2025 (CC BY 4.0)",
        "https://data.slovensko.sk/datasety/2896fcca-3332-4d1a-a2bc-fd11c21ac538",
        [("https://nlcskorg-my.sharepoint.com/:u:/g/personal/islhp_nlcsk_org/IQDbAIz7-cQgSrEUtbdugPOWAadqMYhnBlIy9nR5BmmREbw?e=4nkBW8&download=1",
          "sk-jprl-2025.zip")],
        5514, "S-JTSK_Krovak_East_North", read_slovakia, trees_slovakia, lambda row: float(row["plocha"]) / 1e4, "cp1250", "SK",
        join=("idps", "https://nlcskorg-my.sharepoint.com/:u:/g/personal/islhp_nlcsk_org/IQCmrley4rfSSqFqZzoYy5JJAetmOsVs_B4toczL83ShJfg?e=67rNIK&download=1",
              "sk-opis-2025.zip", stands_slovakia)),
    norway=Source(
        13, "Norway", 2026, "Kilde: NIBIO, Skogressurskart SR16, neighbouring stands of a kind joined (NLOD 1.0)",
        "https://kartkatalog.geonorge.no/metadata/27206b9e-4830-4f71-810d-d04c0dc32b59",
        [(f"https://kart8.nibio.no/uttak_Download/sr16/{c}_{dict([('18', 25833), ('55', 25833), ('56', 25835)]).get(c, 25832)}_sr16_gdb.zip", f"sr16-{c}.gdb.zip")
         for c in NORWAY_COUNTIES],
        3035, "", lambda row: (NORWAY_KINDS[row["treslag"]], ""), trees_norway, area="NO", sql=NORWAY),
    czechia=Source(
        18, "Czechia", 2025, "© AOPK ČR, Konsolidovaná vrstva ekosystémů 2025 (CC BY 4.0)", "https://data.nature.cz/ds/145",
        [(f"https://data.nature.cz/ds/145/download/kraj/{name}_KVES_2025.zip", f"{name}_KVES_2025.zip")
         for name in [*(f"{region}Kraj" for region in CZECHIA_REGIONS), "Praha", "Vysocina"]],
        5514, "Krovak_East_North", lambda row: (CZECHIA[row["kod"]][0], "") if row["kod"] in CZECHIA else None,
        lambda name, row: CZECHIA[row["kod"]][1], area="CZ", by_hand=True),
    romania=Source(
        21, "Romania", 2024, "Ministerul Mediului, Apelor și Pădurilor, România, habitats in the management plans of protected areas, 2024 (no conditions apply)",
        "https://geoportal.gov.ro/metadata_manager_v2/rest/metadata/item/1686212590648r8144069666490401/html",
        [("https://inspire.mmap.ro/server/rest/services/INSPIRE/HB_planManagement_view/MapServer/1/query?f=json&where=id_localid+LIKE+%279%25%27"
          f"&outFields=objectid,id_localid&orderByFields=objectid&outSR=3035&geometryPrecision=1&resultRecordCount=1000&resultOffset={start}",
          f"romania-habitate-{start:05}.json") for start in range(0, ROMANIA_AREAS, 1000)],
        3035, "", read_romania, lambda name, row: ROMANIA[row["id_localid"]][1], area="RO"),
    germany=Source(
        14, "Germany", 2022, "German Aerospace Center (DLR), Tree Species Germany 2022, https://doi.org/10.15489/smh8w3j8i962, a satellite estimate; joined to patches of half "
        "a hectare and cut along state boundaries © BKG 2026, dl-de/by-2-0 (CC BY 4.0)", "https://geoservice.dlr.de/web/datasets/treespecies_de_2022",
        [("https://download.geoservice.dlr.de/TREE_SPECIES_DE/files/treespecies_de_2022.tif", "treespecies_de_2022.tif"),
         ("https://sgx.geodatenzentrum.de/wfs_vg250?service=WFS&version=2.0.0&request=GetFeature&typeNames=vg250:vg250_lan&outputFormat=SHAPE-ZIP&srsName=EPSG:3035",
          "germany-states.zip")],
        # Without the two states that have an official map of all their woods, below.
        3035, "", *estimated(GERMANY), area="DE", raster=Raster({value: value + 1 for value in range(10)}, without="ags IN ('05', '16')")),
    nrw=Source(
        141, "Nordrhein-Westfalen", 2023, "Land NRW 2022, Wald und Holz NRW, Baumartenklassifikation NRW, a satellite estimate of 2022 and 2023, "
        "joined to patches of half a hectare (dl-de/by-2-0)",
        "https://www.govdata.de/suche/daten/baumartenklassifikation-nrw0832b",
        [("https://www.opengeodata.nrw.de/produkte/umwelt_klima/wald_forst/fernerkundung/baumartenklassifikation_nrw_EPSG25832_TIFF.zip", "nrw-baumarten.zip")],
        25832, "", *estimated(NRW), area="DE", raster=Raster({value: value - 1 for value in range(2, 11)}, "baumartenklassifikation_nrw.tif")),
    thueringen=Source(
        142, "Thüringen", 2021, "© GDI-Th, ThüringenForst, Baumarten, most stands surveyed between 2009 and 2020 (CC BY 4.0)",
        "https://www.govdata.de/suche/daten/baumarten",
        [("https://www.geoproxy.geoportal-th.de/download-service/opendata/forst/BAUMARTEN.zip", "thueringen-baumarten.zip")],
        25832, "ETRS.*32N", lambda row: (row["klartext"][0].upper() + row["klartext"][1:], ""),
        lambda name, row: [THUERINGEN[row["ba_kurz"]]] if row["ba_kurz"] in THUERINGEN else [], lambda row: float(row["area"]) / 1e4, "latin1", "DE"),
    sweden=Source(
        15, "Sweden", 2023, "NMD2023 v2.2, Naturvårdsverket, a satellite estimate of 2021 to 2023, joined to patches of half a hectare (CC0 1.0)",
        "https://www.naturvardsverket.se/verktyg-och-tjanster/kartor-och-karttjanster/nationella-marktackedata",
        [("https://geodata.naturvardsverket.se/nedladdning/marktacke/NMD2023/Basskikt_v2_x/NMD2023_basskikt_v2_2.zip", "sverige-nmd2023-v2_2.zip")],
        # Forest on firm ground is 111 to 117, on wetland 121 to 127; 118 and 128 are clear-cuts.
        3006, "", *estimated(SWEDEN), area="SE",
        raster=Raster({ground + n: n for ground in (110, 120) for n in range(1, 8)} | {23: 8, 43: 8}, "NMD2023bas_v2_2.tif")),
    portugal=Source(
        22, "Portugal", 2025, "Fonte: Direção-Geral do Território (DGT), Carta de Uso e Ocupação do Solo, COS2025v1-S2 (CC BY 4.0)",
        "https://dados.gov.pt/datasets/carta-de-uso-e-ocupacao-do-solo-cos-serie-2-2018v4-2025v1",
        [("https://geo2.dgterritorio.gov.pt/cos/S2/COS2025/COS2025v1-S2-gpkg.zip", "COS2025v1-S2-gpkg.zip")],
        3763, "", lambda row: (row["cos25v1_n4_l"], ""), trees_portugal, area="PT",
        query="SELECT cos25v1_n4_l, geom FROM cos2025v1 WHERE cos25v1_n4_c GLOB '5.1.*' OR cos25v1_n4_c GLOB '4.*'"),
    ontario=Source(
        24, "Ontario", None, "Contains information licensed under the Open Government Licence – Ontario: Forest Resources Inventory, Packaged Products Version 2, units dated 2007 to 2016, "
        "neighbouring stands of a kind joined (OGL Ontario 1.0)", "https://www.arcgis.com/home/item.html?id=9de0dad6f1b3435eb46df8ee49f4ecfd",
        [(f"https://ws.gisetl.lrc.gov.on.ca/fmedatadownload/Packages/{quote(file)}", f"ontario-{unit}.gdb.zip") for unit, file, _ in ONTARIO_UNITS],
        3161, "", *stands_of(ONTARIO, CANADA_GROUPS["ontario"]), area="CA", sql=ONTARIO_FORESTS, joined=True, query=CANADA_STANDS,
        layers={f"ontario-{unit}.gdb.zip": layer for unit, _, layer in ONTARIO_UNITS}),
    british_columbia=Source(
        25, "British Columbia", 2025, "Contains information licensed under the Open Government Licence – British Columbia: VRI, 2025, Forest Vegetation Composite Rank 1 Layer, "
        "neighbouring stands of a kind joined (OGL British Columbia 2.0)", "https://catalogue.data.gov.bc.ca/dataset/2ebb35d8-c82f-4a17-9c96-612ac3532d55",
        [("https://pub.data.gov.bc.ca/datasets/02dba161-fdb7-48ae-a4bb-bd6ef017c36d/current/VEG_COMP_LYR_R1_POLY_2025.gdb.zip", "VEG_COMP_LYR_R1_POLY_2025.gdb.zip")],
        3005, "", *stands_of(BRITISH_COLUMBIA, CANADA_GROUPS["bc"]), area="CA", sql=BC_FORESTS, parts=BC_SHEETS, joined=True, query=CANADA_STANDS),
    iceland=Source(
        23, "Iceland", 2026, "Land og skógur, Ræktað skóglendi and Náttúrulegt birkilendi á Íslandi (CC BY 4.0)",
        "https://gatt.natt.is/geonetwork/srv/api/records/%7BCA9E0748-7B39-4651-9B5F-157792F019D8%7D",
        [(f"https://gis.is/geoserver/land_og_skogur/wfs?service=WFS&version=2.0.0&request=GetFeature&outputFormat=geopackage&typeNames=land_og_skogur:{layer}",
          f"iceland-{layer}.gpkg") for layer in ("raektad_skoglendi", "natturulegt_birkilendi")],
        3057, "", read_iceland, trees_iceland, area="IS"),
)
