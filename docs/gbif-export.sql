SELECT
  species,
  speciesKey,
  countryCode,
  datasetKey,
  license,
  basisOfRecord,
  occurrenceStatus,
  hasGeospatialIssues,
  GBIF_EEARGCode(1000, decimalLatitude, decimalLongitude, 0) AS eeaCellCode,
  COUNT(*) AS records
FROM occurrence
WHERE genus = 'Quercus'
  AND continent = 'EUROPE'
  AND decimalLatitude IS NOT NULL
  AND decimalLongitude IS NOT NULL
GROUP BY species, speciesKey, countryCode, datasetKey, license,
  basisOfRecord, occurrenceStatus, hasGeospatialIssues, eeaCellCode
