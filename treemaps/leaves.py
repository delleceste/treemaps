"""Which leaf icon each tree has: one for every genus of Europe, Canada, the United States and Russia (but its herbs) and the commonest of China, and for the species that are common or differ from their genus.

Run:  python -m treemaps.leaves          writes web/leaves.json, with the drawings of leaf_shapes

The file holds {box, shapes: {shape: SVG path}, genera: {genus: shape}, species: {species: shape}}. A path is a silhouette in
one colour (fill rule nonzero), in a square of `box` units, stem down, so that it can be tinted, or drawn on a canvas.
The icons are schematic. They show what sets a tree apart, often with its fruit beside the leaf, but are not an identification key.
When a shape gets another name, raise LEAF_FORMAT in store: browsers keep map tiles, which name the shapes.
"""

import json
from math import cos, hypot, radians, sin
from pathlib import Path

BOX, EDGE = 256, 8   # a grid fine enough for whole numbers
OUT = Path(__file__).resolve().parent.parent / "web" / "leaves.json"

# ---- which shape each genus has: that of its commonest species ----

GENERA = {
    "Abies": "fir-silver", "Acacia": "mimosa", "Acer": "maple-sycamore", "Adenocarpus": "three-small", "Aesculus": "conker-tree", "Ailanthus":
    "tree-of-heaven-tree", "Alangium": "heart-tip", "Albizia": "silk-tree", "Allocasuarina": "she-oak", "Alnus": "alder-black", "Aloe": "aloe",
    "Alsophila": "fern", "Amelanchier": "round-saw", "Anagyris": "three", "Annona": "egg", "Aralia": "elder", "Araucaria": "monkey-puzzle", "Arbutus":
    "strawberry-tree", "Aria": "whitebeam", "Arsorbus": "whitebeam-swedish", "Baccharis": "spoon-saw", "Bauhinia": "hoof", "Berberis": "spoon",
    "Betula": "birch-silver", "Brachychiton": "passion", "Brachyglottis": "egg-felted", "Broussonetia": "paper-mulberry", "Brugmansia": "egg-large",
    "Buddleja": "long-saw", "Buxus": "box", "Callitropsis": "cypress-lawson", "Calocedrus": "thuja", "Caragana": "mastic", "Carpinus": "hornbeam",
    "Carya": "hickory", "Cascabela": "narrow", "Castanea": "chestnut", "Casuarina": "she-oak", "Catalpa": "heart-large", "Cedrus": "cedar-atlas",
    "Celtis": "nettle-tree", "Cephalotaxus": "yew", "Ceratonia": "carob-tree", "Cercidiphyllum": "heart", "Cercis": "judas-tree", "Cereus":
    "column-cactus", "Chamaebuxus": "box", "Chamaecyparis": "cypress-lawson", "Chamaerops": "fan-palm", "Hesperotropsis": "cypress-lawson", "Chrysojasminum": "terebinth", "Citrus": "egg", "Cladrastis": "walnut",
    "Clerodendrum": "heart-tip", "Clethra": "long-saw", "Coprosma": "twig-egg", "Cordyline": "swords", "Cormus": "service-tree", "Cornus": "dogwood",
    "Corylus": "hazel", "Cotinus": "smoke-tree", "Cotoneaster": "twig-egg", "Crataegus": "hawthorn-common", "Cryptomeria": "awl", "Cupressus":
    "cypress-italian", "Cydonia": "quince", "Cylindropuntia": "column-cactus", "Cytisus": "three-small", "Dahlia": "elder", "Dicksonia": "fern",
    "Diospyros": "egg", "Dracaena": "swords", "Duranta": "twig-egg", "Echinopsis": "column-cactus", "Elaeagnus": "narrow", "Erica": "tree-heath",
    "Eriobotrya": "loquat", "Erythrostemon": "mimosa", "Escallonia": "spoon-saw", "Eucalyptus": "gum", "Eucommia": "egg-saw", "Euonymus":
    "spindle-tree", "Euphorbia": "column-cactus", "Fagus": "beech", "Faidherbia": "silk-tree", "Ficus": "fig-tree", "Frangula": "alder-buckthorn",
    "Fraxinus": "ash-common", "Fuchsia": "egg-saw", "Furcraea": "swords", "Genista": "twig-fine", "Ginkgo": "ginkgo", "Gleditsia":
    "honey-locust-tree", "Gonocytisus": "three-small", "Grevillea": "silky-oak", "Griselinia": "egg", "Gymnocladus": "silk-tree", "Gymnosporia":
    "spoon", "Hakea": "twig-fine", "Hedlundia": "whitebeam-swedish", "Hesperocyparis": "cypress-italian", "Hibiscus": "rose-of-sharon", "Hoheria":
    "egg-saw", "Holodiscus": "hawthorn", "Hydrangea": "egg-saw", "Hypericum": "twig-pointed", "Ilex": "holly", "Jacaranda": "mimosa", "Juglans":
    "walnut-common", "Juniperus": "juniper-common", "Justicia": "long", "Kalopanax": "maple-pointed", "Koelreuteria": "tooth-leaflets", "Laburnum":
    "laburnum-tree", "Larix": "larch-european", "Laurus": "laurel", "Leptospermum": "twig-small", "Leucaena": "mimosa", "Ligustrum": "privet",
    "Liquidambar": "star", "Liriodendron": "tulip-tree", "Lonicera": "egg", "Luma": "twig-round", "Lycium": "twig-narrow", "Maackia": "terebinth",
    "Maclura": "egg", "Magnolia": "egg-large", "Malus": "apple", "Manihot": "cassava", "Marginatocereus": "column-cactus", "Melaleuca": "twig-narrow",
    "Melia": "chinaberry", "Metasequoia": "swamp-cypress", "Morus": "mulberry-white", "Musa": "banana", "Myoporum": "long", "Myrica": "long-saw",
    "Myrsine": "twig-round", "Myrtillocactus": "column-cactus", "Myrtus": "myrtle", "Nerium": "myrtle-oleander", "Nicotiana": "egg-large",
    "Nothofagus": "egg-saw-veined", "Oemleria": "long", "Olea": "olive", "Opuntia": "prickly-pear", "Ostrya": "hop-hornbeam", "Paliurus":
    "christ-thorn", "Parasenegalia": "mimosa", "Paraserianthes": "silk-tree", "Parkinsonia": "pepper-tree", "Parrotia": "egg-wavy-veined",
    "Passiflora": "passion", "Paulownia": "heart-large", "Persea": "long", "Phellodendron": "walnut", "Philadelphus": "egg-saw", "Phillyrea":
    "mock-privet", "Phoenix": "feather-palm", "Photinia": "long-saw", "Phymosia": "guelder", "Phytolacca": "egg", "Picea": "spruce-norway", "Pinus":
    "pine-black", "Pistacia": "terebinth-tree", "Pittosporum": "spoon", "Platanus": "plane-tree", "Platycladus": "thuja", "Podocarpus": "podocarp",
    "Populus": "poplar-black", "Prunus": "cherry-wild", "Pseudotsuga": "douglas-fir", "Ptelea": "three", "Pterocarya": "wingnut", "Punica":
    "pomegranate", "Pyraria": "egg-felted", "Pyrus": "pear-tree", "Quercus": "oak-english", "Rhamnus": "buckthorn", "Rhododendron": "long", "Rhus":
    "sumac-staghorn", "Ricinus": "castor-bean", "Robinia": "robinia-tree", "Rosa": "manna-ash", "Rubus": "guelder", "Salix": "willow-white",
    "Sambucus": "elder-tree", "Sassafras": "passion", "Schinus": "pepper-tree", "Searsia": "three", "Senna": "terebinth", "Sequoia": "coast-redwood",
    "Sequoiadendron": "awl", "Sesbania": "honey-locust", "Shawia": "spiny-small", "Sideroxylon": "long", "Solanum": "egg-large", "Sophora":
    "honey-locust", "Sorbaria": "sumac", "Sorbus": "rowan-tree", "Staphylea": "elder", "Strelitzia": "banana", "Styphnolobium": "robinia", "Styrax":
    "round", "Syringa": "lilac", "Tamarix": "tamarisk", "Tara": "robinia", "Taxodium": "swamp-cypress", "Taxus": "yew-tree", "Tecoma": "terebinth",
    "Tetraclinis": "cypress-italian", "Tetradium": "walnut", "Thuja": "thuja", "Tilia": "lime-small", "Tipuana": "robinia", "Toona": "black-walnut",
    "Trachycarpus": "fan-palm", "Trema": "egg-long-tip-saw", "Tsuga": "hemlock-western", "Ulmus": "elm-field", "Vaccinium": "twig-egg", "Vachellia":
    "silk-tree", "Viburnum": "wayfaring-tree", "Vitex": "chaste-tree", "Washingtonia": "fan-palm", "Weigela": "egg-saw", "Wigandia": "bent-saw",
    "Yucca": "swords", "Zelkova": "egg-saw-veined", "Ziziphus": "jujube",
}

# ---- the commonest genera of China, those of Canada and the United States, and the woody ones of Russia, that Europe does not have: shape -> genera. Only shapes that others have too ----

ELSEWHERE = {
    "egg": """Lindera Litsea Neolitsea Cinnamomum Camphora Cryptocarya Beilschmiedia Syzygium Lyonia Antidesma Premna Lagerstroemia
        Bridelia Loropetalum Garcinia Schoepfia Chionanthus Wendlandia Nyssa Dendropanax Dipelta Capparis Psychotria
        Sarcosperma Craibiodendron Wrightia Neocinnamomum Rhodomyrtus Luculia Reevesia Carallia Neoshirakia Psidium
        Tabernaemontana Huodendron Acronychia Microtropis Embelia Calophyllum Scolopia Pentaphylax Miliusa Aporosa Cordia
        Rhodoleia Drypetes Gomphandra Gironniera
        Cephalanthus Garrya Rhizophora Colubrina Eugenia Carissa Chiococca Santalum Kadua Ximenia Pyrularia Laguncularia Karwinskia
        Guettarda Bourreria Geniostoma Chrysophyllum Myrcianthes Malpighia Pisonia Psydrax Bobea Neraudia Myrcia Nothocestrum Mimusops
        Exostema Pereskia Dovyalis Gynochthodes Erythroxylum Syncarpia Heterosavia Bruguiera Strychnos Brosimum Cyclophyllum Petitia
        Microdesmia""",
    "long": """Castanopsis Lithocarpus Machilus Phoebe Actinodaphne Daphniphyllum Illicium Adinandra Osmanthus Chengiodendron Aidia
        Adina Tarenna Cleyera Diplospora Melastoma Ardisia Skimmia Excoecaria Glycosmis Tetrapilus Rauvolfia Distylium
        Distyliopsis Prinsepia Anneslea Mangifera Pavetta Periploca
        Forestiera Dendromecon Chrysolepis Hamelia Conocarpus Avicennia Citharexylum Cartrema Damburneya Manilkara Cestrum
        Planchonella Leitneria Allamanda Coffea Plumeria Pleroma Pimenta Agarista Notelaea Lophostemon Callaeum Hiptage Alphitonia
        Edgeworthia Vallesia Trichostigma Licaria Bontia Corymbia Myrciaria Heritiera Morisonia Lucuma Aegiphila""",
    "long-saw": """Eurya Elaeocarpus Helicia Pieris Pyrenaria Debregeasia Polyspora Weniomeles Stranvaesia Leucothoe
        Lobelia Heteromeles Oxydendrum Notholithocarpus Eubotrys Gordonia Cyanea Clermontia Vauquelinia Comarostaphylis Ochna
        Pleradenophora Gymnanthes Trematolobelia Macadamia Delissea""",
    "egg-saw": """Sorbaronia Symplocos Camellia Pourthiaea Schima Itea Grewia Ehretia Hovenia Helwingia Xylosma Alniphyllum Maesa Croton Casearia
        Stewartia Gaultheria Pterostyrax Homalium Cleidion Oreocnide Flacourtia Bennettiodendron Melliodendron Ostodes
        Chaenomeles Deutzia Pseudocydonia
        Ceanothus Halesia Melochia Cyrtandra Pavonia Pipturus Perrottetia Hippomane Paratrophis Oncoba Catha Urera""",
    "egg-saw-veined": """Saurauia Corylopsis Micromeles
        Planera""",
    "egg-long-tip-saw": """Stachyurus Callicarpa Boehmeria Aphananthe Rhamnella Pteroceltis Dipentodon
        Acalypha Muntingia""",
    "egg-large": """Asimina Sloanea Artocarpus Sterculia Camptotheca Terminalia Microcos Pterospermum Claoxylon Emmenopterys
        Miconia Morinda Gardenia Pinckneya Ceodes Charpentiera Touchardia Megaskepasma Castilla Triplaris Mammea Cinchona Rockia""",
    "round": """Triadica
        Coccoloba Chrysobalanus""",
    "round-saw": """Euptelea Celastrus""",
    "spoon": """Arctostaphylos Ternstroemia Catunaregam Alstonia Daphne
        Heliotropium Cyrilla Scaevola Crossosoma Cliftonia Achyranthes Clusia Byrsonima Jacquinia Ochrosia Guapira Erithalis Canella
        Amphitecna Noronhia Brexia Pteralyxia Couroupita Corynocarpus Hesperomannia Lumnitzera""",
    "spoon-saw": """Artemisia Meliosma Enkianthus Rhaphiolepis Spiraea Pyracantha
        Geranium Cercocarpus Isodendrion""",
    "heart": """Exbucklandia Tetracentron Aristolochia
        Cissus Jacquemontia Homalanthus Gmelina Operculina""",
    "heart-tip": """Mallotus Macaranga Merremia Alchornea Discocleidion Davidia Smilax
        Ipomoea Thespesia Piper Bixa Hibiscadelphus Blanchardia Heliocarpus Camonea Hura""",
    "heart-large": """Vernicia Idesia
        Pterygota""",
    "narrow": """Shepherdia Homonoia Hippophae
        Chilopsis Suriana""",
    "twig-round": """Breynia
        Metrosideros Krugiodendron Mosiera Reynosia""",
    "twig-egg": """Sageretia Flueggea Atraphaxis
        Paxistima Condalia Condaliopsis Randia Wikstroemia Pseudoziziphus Crossopetalum Maytenus Gyminda Volkameria Xylococcus
        Phialanthus""",
    "twig-pointed": """Glochidion Sarcococca Decaspermum Cratoxylum Lasianthus Nageia
        Phyllanthus""",
    "three": """Bischofia Metapanax Melicope Gamblea Erythrina
        Amyris Hypelate Helietta Triphasia Esenbeckia""",
    "chaste-tree": """Heptapleurum Eleutherococcus Macropanax
        Distimake Cheirodendron Tabebuia""",
    "star": """Brassaiopsis""",
    "maple-pointed": """Tetrapanax
        Carica Cecropia Kokia""",
    "passion": """Firmiana Jatropha
        Fremontodendron Aleurites""",
    "guelder": """Physocarpus Ribes
        Chenopodium Malva Malvaviscus Malacothamnus Sabdariffa Montanoa""",
    "manna-ash": """Zanthoxylum Picrasma Brucea Garuga
        Azadirachta Spondias Cupania""",
    "elder": """Turpinia Tapiscia Dipteronia Clematis
        Ungnadia""",
    "black-walnut": """Platycarya Cyclocarya""",
    "terebinth": """Toxicodendron Ormosia Clausena Choerospondias Aglaia Cipadessa Murraya Pongamia Heynea Canarium Micromelum
        Bretschneidera Averrhoa Decaisnea
        Dermatophyllum Bursera Spathodea Metopium Polyscias Inga Picramnia Flindersia Andira Sorindeia Gliricidia Myroxylon""",
    "mastic": """Engelhardia Sapindus Dimocarpus
        Porlieria Guaiacum Swietenia Simarouba Cupaniopsis Cassia Exothea Filicium Harpullia Khaya Melicoccus Alectryon Majidea""",
    "robinia": """Dalbergia Indigofera Corethrodendron
        Dalea Olneya Eysenhardtia Coursetia Piscidia Haematoxylum Alvaradoa""",
    "silk-tree": """Archidendron
        Pseudalbizzia Pithecellobium Ebenopsis Lysiloma Falcataria Moringa Enterolobium Havardia Samanea Adenanthera""",
    "mimosa": """Senegalia
        Neltuma Strombocarpa Mimosa Calliandra Acaciella Caesalpinia Delonix Peltophorum Mariosousa Denisophytum Zapoteca
        Dichrostachys Mezoneuron""",
    "chinaberry": """Radermachera Heteropanax""",
    "podocarp": """Cunninghamia""",
    "yew": """Keteleeria Torreya Amentotaxus""",
    "fern": """Gymnosphaera
        Sphaeropteris""",
    "feather-palm": """Arenga Caryota
        Cocos Roystonea Ptychosperma Syagrus Areca Archontophoenix Pseudophoenix""",
    "three-small": """Purshia Chamaecytisus""",
    "she-oak": """Ephedra Calligonum Eremosparton
        Canotia Exocarpos""",
    "tamarisk": """Halostachys""",
    "twig-fine": """Reaumuria Xylosalsola
        Psorodendron Koeberlinia Castela""",
    "thuja": """Thujopsis""",
    "laurel": """Umbellularia""",
    "egg-wavy-veined": """Hamamelis""",
    "egg-felted": """Pluchea Calotropis Lagunaria""",
    "twig-narrow": """Gaudium""",
    "tree-heath": """Adenostoma""",
    "whitebeam-swedish": """Amelasorbus""",
    "sumac": """Lyonothamnus""",
    "honey-locust": """Tamarindus""",
    "cypress-italian": """Callitris""",
    "swords": """Pandanus""",
    "prickly-pear": """Consolea Brasiliopuntia""",
    "column-cactus": """Carnegiea Stenocereus Lophocereus Harrisia Pilosocereus""",
    "fan-palm": """Sabal Coccothrinax Pritchardia Thrinax Livistona Acoelorraphe Leucothrinax Licuala""",
}
GENERA |= {genus: shape for shape, group in ELSEWHERE.items() for genus in group.split()}

# ---- species with a shape of their own, or that would be misleading with that of their genus: shape -> genus -> species ----

EXCEPTIONS = {
    # oaks
    "oak-english": {"Quercus": "robur"}, "oak-sessile": {"Quercus": "petraea"}, "oak-downy": {"Quercus": "pubescens"}, "oak-hungarian": {"Quercus": "conferta frainetto"},
    "oak-turkey": {"Quercus": "cerris crenata"}, "oak-holm": {"Quercus": "ilex"}, "oak-holm-round": {"Quercus": "rotundifolia"}, "oak-cork": {"Quercus": "suber"},
    "oak-kermes": {"Quercus": "coccifera calliprinos"}, "oak-macedonian": {"Quercus": "trojana libani"}, "oak-red": {"Quercus": "rubra velutina"}, "oak-pin": {"Quercus": "palustris coccinea"},
    "oak-pyrenean": {"Quercus": "pyrenaica"}, "oak-small-toothed": {"Quercus": "faginea lusitanica canariensis pontica"}, "oak-valonia": {"Quercus": "macrolepis ithaburensis"},
    # beech, birch and elm families
    "beech": {"Fagus": "sylvatica orientalis"}, "hornbeam": {"Carpinus": "betulus"}, "hornbeam-oriental": {"Carpinus": "orientalis"}, "hop-hornbeam": {"Ostrya": "carpinifolia"},
    "chestnut": {"Castanea": "sativa"}, "hazel": {"Corylus": "avellana"}, "elm-field": {"Ulmus": "minor"}, "elm-wych": {"Ulmus": "glabra"}, "elm-white": {"Ulmus": "laevis"},
    "birch-silver": {"Betula": "pendula"}, "birch-downy": {"Betula": "pubescens"}, "alder-black": {"Alnus": "glutinosa"}, "alder-grey": {"Alnus": "incana rubra hirsuta"}, "alder-italian": {"Alnus": "cordata"},
    "alder-green": {"Alnus": "alnobetula viridis"}, "nettle-tree": {"Celtis": "australis"},
    # limes, poplars, willows
    "lime-small": {"Tilia": "cordata"}, "lime-large": {"Tilia": "platyphyllos europaea"}, "lime-silver": {"Tilia": "tomentosa"}, "poplar-black": {"Populus": "nigra"}, "poplar-white": {"Populus": "alba"},
    "poplar-aspen": {"Populus": "tremula tremuloides grandidentata davidiana"}, "poplar-grey": {"Populus": "canescens"}, "poplar-canadian": {"Populus": "canadensis deltoides"},
    "poplar-balsam": {"Populus": "balsamifera trichocarpa suaveolens laurifolia koreana maximowiczii"},
    "willow-white": {"Salix": "alba"}, "willow-crack": {"Salix": "fragilis rubens babylonica"}, "willow-goat": {"Salix": "caprea appendiculata bebbiana taraikensis abscondita"}, "willow-grey": {"Salix": "cinerea atrocinerea multinervis"},
    "willow-eared": {"Salix": "aurita"}, "willow-osier": {"Salix": "viminalis eleagnos elaeagnos udensis schwerinii gmelinii"}, "willow-bay": {"Salix": "pentandra pseudopentandra"}, "willow-dark": {"Salix": "myrsinifolia"},
    "willow-purple": {"Salix": "purpurea"}, "willow-almond": {"Salix": "triandra daphnoides"},
    # maples
    "maple-sycamore": {"Acer": "pseudoplatanus heldreichii"}, "maple-norway": {"Acer": "platanoides cappadocicum saccharum pictum"}, "maple-field": {"Acer": "campestre"},
    "maple-montpellier": {"Acer": "monspessulanum sempervirens buergerianum"}, "maple-italian": {"Acer": "opalus obtusatum"}, "maple-silver": {"Acer": "saccharinum"}, "maple-red": {"Acer": "rubrum"},
    "maple-tatarian": {"Acer": "tataricum"}, "maple-ash-leaved": {"Acer": "negundo"}, "maple-fine": {"Acer": "palmatum japonicum"},
    # rose family
    "cherry-wild": {"Prunus": "avium serrulata"}, "cherry-sour": {"Prunus": "cerasus fruticosa"}, "cherry-mahaleb": {"Prunus": "mahaleb"}, "cherry-bird": {"Prunus": "padus"},
    "cherry-black": {"Prunus": "serotina"}, "cherry-laurel": {"Prunus": "laurocerasus"}, "cherry-portugal": {"Prunus": "lusitanica"}, "blackthorn": {"Prunus": "spinosa fruticans"},
    "plum": {"Prunus": "domestica insititia"}, "plum-cherry": {"Prunus": "cerasifera"}, "almond-tree": {"Prunus": "dulcis amygdalus"}, "peach": {"Prunus": "persica"}, "apricot": {"Prunus": "armeniaca"},
    "apple": {"Malus": "domestica sylvestris"}, "pear-tree": {"Pyrus": "communis pyraster"}, "pear-almond-leaved": {"Pyrus": "spinosa salicifolia elaeagrifolia nivalis"}, "quince": {"Cydonia": "oblonga"},
    "medlar": {"Crataegus": "germanica"}, "loquat": {"Eriobotrya": "japonica"}, "hawthorn-common": {"Crataegus": "monogyna"}, "hawthorn-midland": {"Crataegus": "laevigata"},
    "hawthorn-azarole": {"Crataegus": "azarolus"}, "rowan-tree": {"Sorbus": "aucuparia"}, "service-tree": {"Cormus": "domestica", "Sorbus": "domestica"},
    "whitebeam": {"Sorbus": "aria", "Aria": "edulis graeca"}, "whitebeam-swedish": {"Hedlundia": "intermedia mougeotii", "Sorbus": "intermedia mougeotii"},
    "wild-service": {"Sorbus": "torminalis", "Aria": "torminalis"},
    # leaflets
    "ash-common": {"Fraxinus": "excelsior"}, "ash-narrow-leaved": {"Fraxinus": "angustifolia"}, "ash-manna": {"Fraxinus": "ornus"}, "walnut-common": {"Juglans": "regia"},
    "walnut-black": {"Juglans": "nigra cinerea mandshurica"}, "wingnut": {"Pterocarya": "fraxinifolia"}, "tree-of-heaven-tree": {"Ailanthus": "altissima"}, "sumac-staghorn": {"Rhus": "typhina coriaria"},
    "robinia-tree": {"Robinia": "pseudoacacia"}, "mastic-tree": {"Pistacia": "lentiscus"}, "terebinth-tree": {"Pistacia": "terebinthus"}, "carob-tree": {"Ceratonia": "siliqua"},
    "honey-locust-tree": {"Gleditsia": "triacanthos"}, "laburnum-tree": {"Laburnum": "anagyroides alpinum"}, "elder-tree": {"Sambucus": "nigra"}, "conker-tree": {"Aesculus": "hippocastanum"},
    # shrubs and trees of gardens and scrub
    "dogwood": {"Cornus": "sanguinea"}, "cornel": {"Cornus": "mas"}, "spindle-tree": {"Euonymus": "europaeus"}, "spindle-japanese": {"Euonymus": "japonicus"},
    "laurustinus": {"Viburnum": "tinus"}, "wayfaring-tree": {"Viburnum": "lantana"}, "viburnum-wrinkled": {"Viburnum": "rhytidophyllum"}, "guelder-rose": {"Viburnum": "opulus"},
    "box": {"Buxus": "sempervirens"}, "myrtle": {"Myrtus": "communis"}, "privet": {"Ligustrum": "vulgare sinense ovalifolium"}, "privet-glossy": {"Ligustrum": "lucidum japonicum"},
    "mock-privet": {"Phillyrea": "latifolia"}, "buckthorn-italian": {"Rhamnus": "alaternus"}, "buckthorn": {"Rhamnus": "cathartica"}, "alder-buckthorn": {"Frangula": "alnus"},
    "smoke-tree": {"Cotinus": "coggygria"}, "olive": {"Olea": "europaea"}, "laurel": {"Laurus": "nobilis"}, "pomegranate": {"Punica": "granatum"}, "myrtle-oleander": {"Nerium": "oleander"},
    "rose-of-sharon": {"Hibiscus": "syriacus"}, "fig-tree": {"Ficus": "carica"}, "jujube": {"Ziziphus": "jujuba"}, "christ-thorn": {"Paliurus": "spina-christi"},
    "mulberry-black": {"Morus": "nigra"}, "mulberry-white": {"Morus": "alba"}, "paper-mulberry": {"Broussonetia": "papyrifera"}, "lilac": {"Syringa": "vulgaris"}, "judas-tree": {"Cercis": "siliquastrum"},
    "holly": {"Ilex": "aquifolium"}, "gum": {"Eucalyptus": "globulus camaldulensis"}, "castor-bean": {"Ricinus": "communis"}, "plane-tree": {"Platanus": "hispanica orientalis"},
    "strawberry-tree": {"Arbutus": "unedo"}, "tree-heath": {"Erica": "arborea scoparia"}, "egg": {"Ilex": "perado canariensis", "Ficus": "elastica microcarpa benjamina"}, "three": {"Citrus": "trifoliata"},
    "sickle": {"Acacia": "longifolia saligna pycnantha retinodes cyclops"}, "long": {"Acacia": "melanoxylon"}, "mimosa": {"Acacia": "dealbata"},
    # conifers
    "larch-european": {"Larix": "decidua kaempferi"}, "cedar-atlas": {"Cedrus": "atlantica libani"}, "cedar-deodar": {"Cedrus": "deodara"}, "spruce-norway": {"Picea": "abies"},
    "spruce-blue": {"Picea": "pungens"}, "spruce-sitka": {"Picea": "sitchensis glauca"}, "fir-silver": {"Abies": "alba"}, "fir-grand": {"Abies": "grandis"}, "douglas-fir": {"Pseudotsuga": "menziesii"},
    "hemlock-western": {"Tsuga": "heterophylla"}, "yew-tree": {"Taxus": "baccata"}, "pine-scots": {"Pinus": "sylvestris"}, "pine-mountain": {"Pinus": "mugo uncinata"}, "pine-black": {"Pinus": "nigra"},
    "pine-stone": {"Pinus": "pinea"}, "pine-aleppo": {"Pinus": "halepensis brutia"}, "pine-maritime": {"Pinus": "pinaster"}, "pine-swiss": {"Pinus": "cembra sibirica pumila koraiensis"},
    "pine-weymouth": {"Pinus": "strobus peuce wallichiana parviflora"}, "pine-lodgepole": {"Pinus": "contorta banksiana"}, "pine-monterey": {"Pinus": "radiata canariensis ponderosa taeda jeffreyi"},
    "cypress-italian": {"Cupressus": "sempervirens"}, "cypress-lawson": {"Chamaecyparis": "lawsoniana"}, "thuja": {"Thuja": "plicata occidentalis", "Platycladus": "orientalis"}, "juniper-common": {"Juniperus": "communis"},
    "juniper-prickly": {"Juniperus": "oxycedrus macrocarpa"}, "juniper-phoenician": {"Juniperus": "phoenicea turbinata thurifera sabina virginiana chinensis"}, "coast-redwood": {"Sequoia": "sempervirens"},
}
SPECIES = {f"{genus} {name}": shape for shape, group in EXCEPTIONS.items() for genus, names in group.items() for name in names.split()}


def path(shape, lean=0):
    """SVG path of the shape, leaned and scaled to fill the square."""
    from .leaf_shapes import outlines

    c, s = cos(radians(lean)), sin(radians(lean))
    lines = [[(x * c + y * s, y * c - x * s) for x, y in line] for line in outlines(shape)]
    xs, ys = [x for line in lines for x, _ in line], [y for line in lines for _, y in line]
    k = (BOX - 2 * EDGE) / max(max(xs) - min(xs), max(ys) - min(ys))
    x0, y0 = BOX / 2 - k * (max(xs) + min(xs)) / 2, BOX / 2 + k * (max(ys) + min(ys)) / 2
    out = []
    for line in lines:
        points = [(round(x0 + k * x), round(y0 - k * y)) for x, y in thin(line, 0.16 / k * BOX / 64)]
        steps = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(points, points[1:])]
        out.append(f"M{points[0][0]} {points[0][1]}l" + " ".join(f"{x} {y}" for x, y in steps if x or y) + "z")
    return "".join(out).replace(" -", "-")


FINE = 512   # side of the square of the detailed drawings


def layers(shape, lean=0):
    """The detailed drawing for large icons, as [[kind, SVG path]] from the bottom up; the kinds are told apart in web/leafdetail.js:
    leaf, shade, veins (light areas), fine, main, rib and needles (open light lines), stem, scales, fruit, marks (light areas on a fruit), shine."""
    from .leaf_shapes import OPEN, area, outlines, oval

    c, s = cos(radians(lean)), sin(radians(lean))
    turned = lambda line: [(x * c + y * s, y * c - x * s) for x, y in line]
    points = [p for line in outlines(shape) for p in turned(line)]
    xs, ys = [x for x, _ in points], [y for _, y in points]
    k = (FINE - 2 * EDGE * FINE / BOX) / max(max(xs) - min(xs), max(ys) - min(ys))
    x0, y0 = FINE / 2 - k * (max(xs) + min(xs)) / 2, FINE / 2 + k * (max(ys) + min(ys)) / 2

    def draw(line, closed=True):
        placed = [(round(x0 + k * x), round(y0 - k * y)) for x, y in thin(turned(line), 0.5 / k)]
        steps = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(placed, placed[1:])]
        return (f"M{placed[0][0]} {placed[0][1]}l" + " ".join(f"{x} {y}" for x, y in steps if x or y) + "z" * closed).replace(" -", "-") if any(x or y for x, y in steps) else ""

    under, fruit = {kind: [] for kind in ("leaf", "scales", "shade", "veins", "fine", "main", "rib", "needles", "stem")}, []
    for line in shape:
        tone, dark = getattr(line, "tone", None), area(line) < 0
        if tone == "fruit":
            fruit.append(["marks" if dark else "fruit", draw(line)])
            wide, high = (max(p[i] for p in line) - min(p[i] for p in line) for i in (0, 1))
            if not dark and min(wide, high) > 3 and area(line) > 0.68 * wide * high:   # round enough to shine
                x, y = min(p[0] for p in line) + wide * 0.33, max(p[1] for p in line) - high * 0.3
                fruit.append(["shine", draw(oval(x, y, wide * 0.13, high * 0.1, 30, 10))])
        elif tone == "wide":
            continue
        elif tone in ("shade", "stem", "core", *OPEN):
            under["stem" if tone == "core" else tone].append(draw(line, tone not in OPEN))
        else:
            under["veins" if dark else "leaf"].append(draw(line))
            if tone == "scale":
                under["scales"].append(draw(line))
            if tone == "needle":   # the line along its middle
                half = len(line) // 2
                under["needles"].append(draw([((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(line[:half], line[::-1])][:-1], False))
    out = [[kind, "".join(paths)] for kind, paths in under.items() if any(paths)]
    for kind, d in fruit:
        if d and out and out[-1][0] == kind and kind != "fruit":
            out[-1][1] += d
        elif d:
            out.append([kind, d])
    return out


def thin(points, limit):
    """Leave out the points that lie within `limit` of the line between their neighbours (Douglas-Peucker)."""
    if len(points) < 3:
        return points
    (ax, ay), (bx, by) = points[0], points[-1]
    d = hypot(bx - ax, by - ay)
    far, at = max((abs((bx - ax) * (ay - y) - (ax - x) * (by - ay)) / d if d > 1e-9 else hypot(x - ax, y - ay), i) for i, (x, y) in enumerate(points[1:-1], 1))
    if far <= limit:
        return [points[0], points[-1]]
    return thin(points[: at + 1], limit)[:-1] + thin(points[at:], limit)


def leaf_of(species):
    """Name of the shape of a species, or None for a genus without one."""
    return SPECIES.get(species) or GENERA.get(species.partition(" ")[0])


def build():
    from .leaf_shapes import SHAPES   # only here: the service needs the tables above, not the drawings

    used = sorted({*GENERA.values(), *SPECIES.values()})
    return dict(box=BOX, shapes={name: path(*SHAPES[name]) for name in used}, genera=GENERA, species=dict(sorted(SPECIES.items())))


def details():
    """{shape: the text of its file in web/leaves/}: each is fetched when it is first drawn large."""
    from .leaf_shapes import SHAPES

    return {name: json.dumps(dict(box=FINE, layers=layers(*SHAPES[name])), separators=(",", ":")) + "\n" for name in sorted({*GENERA.values(), *SPECIES.values()})}


def main():
    folder = OUT.with_suffix("")
    folder.mkdir(exist_ok=True)
    files = details()
    for old in folder.glob("*.json"):
        if old.stem not in files:
            old.unlink()
    for name, text in files.items():
        (folder / f"{name}.json").write_text(text)
    print(folder, f"{sum(map(len, files.values())) / 1000:.0f} kB in {len(files)} files")
    data = build()
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(OUT, f"{OUT.stat().st_size / 1000:.0f} kB,", len(data["shapes"]), "shapes,", len(GENERA), "genera,", len(SPECIES), "species")


if __name__ == "__main__":
    main()
