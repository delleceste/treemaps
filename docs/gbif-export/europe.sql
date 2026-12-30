SELECT
  genus,
  species,
  countryCode,
  datasetKey,
  license,
  ROUND(decimalLatitude, 2) AS lat,
  ROUND(decimalLongitude, 2) AS lon,
  COUNT(*) AS records,
  MAX("year") AS lastYear,
  MIN(coordinateUncertaintyInMeters) AS bestUncertainty
FROM occurrence
WHERE kingdom = 'Plantae'
  AND (continent = 'EUROPE' OR countryCode = 'CY')
  AND hasCoordinate = TRUE
  AND hasGeospatialIssues = FALSE
  AND occurrenceStatus = 'DETECTED'
  AND license IN ('CC0_1_0', 'CC_BY_4_0')
  AND basisOfRecord IN ('HUMAN_OBSERVATION', 'MACHINE_OBSERVATION', 'OBSERVATION', 'OCCURRENCE', 'PRESERVED_SPECIMEN', 'MATERIAL_SAMPLE', 'MATERIAL_CITATION')
  AND genus IN ('Abies', 'Acacia', 'Acer', 'Adenocarpus', 'Aesculus', 'Ailanthus', 'Alangium', 'Albizia', 'Allocasuarina', 'Alnus', 'Aloe', 'Alsophila', 'Amelanchier', 'Anagyris', 'Annona', 'Aralia', 'Araucaria', 'Arbutus', 'Aria', 'Arsorbus', 'Baccharis', 'Bauhinia', 'Berberis', 'Betula', 'Brachychiton', 'Brachyglottis', 'Broussonetia', 'Brugmansia', 'Buddleja', 'Buxus', 'Callitropsis', 'Calocedrus', 'Caragana', 'Carpinus', 'Carya', 'Cascabela', 'Castanea', 'Casuarina', 'Catalpa', 'Cedrus', 'Celtis', 'Cephalotaxus', 'Ceratonia', 'Cercidiphyllum', 'Cercis', 'Cereus', 'Chamaebuxus', 'Chamaecyparis', 'Chrysojasminum', 'Citrus', 'Cladrastis', 'Clerodendrum', 'Clethra', 'Coprosma', 'Cordyline', 'Cormus', 'Cornus', 'Corylus', 'Cotinus', 'Cotoneaster', 'Crataegus', 'Cryptomeria', 'Cupressus', 'Cydonia', 'Cylindropuntia', 'Cytisus', 'Dahlia', 'Dicksonia', 'Diospyros', 'Dracaena', 'Duranta', 'Echinopsis', 'Elaeagnus', 'Erica', 'Eriobotrya', 'Erythrostemon', 'Escallonia', 'Eucalyptus', 'Eucommia', 'Euonymus', 'Euphorbia', 'Fagus', 'Faidherbia', 'Ficus', 'Frangula', 'Fraxinus', 'Fuchsia', 'Furcraea', 'Genista', 'Ginkgo', 'Gleditsia', 'Gonocytisus', 'Grevillea', 'Griselinia', 'Gymnocladus', 'Gymnosporia', 'Hakea', 'Hedlundia', 'Hesperocyparis', 'Hibiscus', 'Hoheria', 'Holodiscus', 'Hydrangea', 'Hypericum', 'Ilex', 'Jacaranda', 'Juglans', 'Juniperus', 'Justicia', 'Kalopanax', 'Koelreuteria', 'Laburnum', 'Larix', 'Laurus', 'Leptospermum', 'Leucaena', 'Ligustrum', 'Liquidambar', 'Liriodendron', 'Lonicera', 'Luma', 'Lycium', 'Maackia', 'Maclura', 'Magnolia', 'Malus', 'Manihot', 'Marginatocereus', 'Melaleuca', 'Melia', 'Metasequoia', 'Morus', 'Musa', 'Myoporum', 'Myrica', 'Myrsine', 'Myrtillocactus', 'Myrtus', 'Nerium', 'Nicotiana', 'Nothofagus', 'Oemleria', 'Olea', 'Opuntia', 'Ostrya', 'Paliurus', 'Parasenegalia', 'Paraserianthes', 'Parkinsonia', 'Parrotia', 'Passiflora', 'Paulownia', 'Persea', 'Phellodendron', 'Philadelphus', 'Phillyrea', 'Phoenix', 'Photinia', 'Phymosia', 'Phytolacca', 'Picea', 'Pinus', 'Pistacia', 'Pittosporum', 'Platanus', 'Platycladus', 'Podocarpus', 'Populus', 'Prunus', 'Pseudotsuga', 'Ptelea', 'Pterocarya', 'Punica', 'Pyraria', 'Pyrus', 'Quercus', 'Rhamnus', 'Rhododendron', 'Rhus', 'Ricinus', 'Robinia', 'Rosa', 'Rubus', 'Salix', 'Sambucus', 'Sassafras', 'Schinus', 'Searsia', 'Senna', 'Sequoia', 'Sequoiadendron', 'Sesbania', 'Shawia', 'Sideroxylon', 'Solanum', 'Sophora', 'Sorbaria', 'Sorbus', 'Staphylea', 'Strelitzia', 'Styphnolobium', 'Styrax', 'Syringa', 'Tamarix', 'Tara', 'Taxodium', 'Taxus', 'Tecoma', 'Tetraclinis', 'Tetradium', 'Thuja', 'Tilia', 'Tipuana', 'Toona', 'Trachycarpus', 'Trema', 'Tsuga', 'Ulmus', 'Vaccinium', 'Vachellia', 'Viburnum', 'Vitex', 'Washingtonia', 'Weigela', 'Wigandia', 'Yucca', 'Zelkova', 'Ziziphus')
GROUP BY genus, species, countryCode, datasetKey, license,
  ROUND(decimalLatitude, 2), ROUND(decimalLongitude, 2)
