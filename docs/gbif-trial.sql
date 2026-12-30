SELECT
  speciesKey,
  species,
  datasetKey,
  license,
  GBIF_EEARGCode(1000, decimalLatitude, decimalLongitude, 0) AS eeaCellCode,
  COUNT(*) AS records
FROM occurrence
WHERE genusKey = 2877951
  AND countryCode = 'IT'
  AND occurrenceStatus IN ('PRESENT', 'DETECTED')
  AND hasCoordinate = TRUE
  AND hasGeospatialIssues = FALSE
  AND license IN ('CC0_1_0', 'CC_BY_4_0',
    'http://creativecommons.org/publicdomain/zero/1.0/legalcode',
    'http://creativecommons.org/licenses/by/4.0/legalcode')
  AND basisOfRecord IN ('HUMAN_OBSERVATION', 'MACHINE_OBSERVATION', 'OBSERVATION',
    'OCCURRENCE', 'PRESERVED_SPECIMEN', 'MATERIAL_SAMPLE', 'MATERIAL_CITATION')
  AND speciesKey IS NOT NULL
GROUP BY speciesKey, species, datasetKey, license, eeaCellCode
