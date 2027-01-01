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
  AND genus IN ('Atadinus', 'Chamaerops', 'Echinopsis', 'Eriolobus', 'Hesperotropsis', 'Lophozonia', 'Malus', 'Morella', 'Myrica', 'Nothofagus', 'Rhamnus', 'Tormimalus', 'Trichocereus')
GROUP BY genus, species, countryCode, datasetKey, license,
  ROUND(decimalLatitude, 2), ROUND(decimalLongitude, 2)
