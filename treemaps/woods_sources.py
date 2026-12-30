"""The official forest maps that import_woods can load, and how the words or codes of each become species names (as GBIF writes them).

Everything here was written from the names of the forest types, and a botanist should check it. The rule: list a tree only if the name
states it, or if the typology always means the same one. "Querceto" alone may be of several oaks, so it gives no species; "con larice
e/o abete rosso" may be either, so it gives neither.
"""

import csv
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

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
    files: list             # (URL, name in data/)
    epsg: int
    grid: str               # what a .prj file must contain: other coordinates would put the woods elsewhere
    read: Callable          # attributes (with lower-case names) -> (type, category), or None to leave the area out
    trees: Callable = certain            # (type, attributes) -> species, or just the type
    hectares: Callable | None = None     # attributes -> hectares; without it they are measured on the outline
    encoding: str = "utf-8"
    area: str = "IT"        # the country, as in areas.py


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


# Veneto's map has 18 broad categories. Where one joins two kinds of wood, only the trees that both have are listed.
VENETO = {
    "Orno-ostrieti e ostrio-querceti": ["Ostrya carpinifolia"],
    "Faggete": ["Fagus sylvatica"],
    "Peccete": ["Picea abies"],
    "Lariceti e larici-cembreti": ["Larix decidua"],
    "Mughete": ["Pinus mugo"],
    "Abieteti": ["Abies alba"],
    "Pinete di pino silvestre": ["Pinus sylvestris"],
    "Piceo-faggeti": ["Fagus sylvatica", "Picea abies"],
    "Aceri-frassineti e aceri-tiglieti": ["Acer pseudoplatanus"],
    "Querco-carpineti e carpineti": ["Carpinus betulus"],
    "Betuleti": ["Betula pendula"],
}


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
        2, "Veneto", 2005, "Regione del Veneto, Carta forestale regionale (IODL 2.0)",
        "https://www.regione.veneto.it/web/agricoltura-e-foreste/ricerca-forestale-e-cartografia",
        [("https://sharing.regione.veneto.it/index.php/s/xJTnxeP5q4d4A8f/download", "veneto-carta-forestale.zip")],
        3003, "Monte_Mario_Italy_1", lambda row: (row["categoria"], row["categoria"]),
        by_name(lambda name: VENETO.get(name, [])), lambda row: float(row["sup_ha"])),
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
)
