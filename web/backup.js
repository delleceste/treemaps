// The field observations as text: a copy to keep and load again, with the photos, and a table for a spreadsheet.
const text = (value, most) => typeof value === 'string' ? value.slice(0, most) : '';
const JPEG = /^\/9j\/[A-Za-z0-9+/]+={0,2}$/;   // in base64

// One observation, with only what the page knows, or null if it is none. For rows from the browser's memory and from files.
export function checked(row) {
  const name = text(row?.name, 160).trim(), date = text(row?.date, 10);
  if (typeof row?.id !== 'string' || !/^[\w,-]{1,64}$/.test(row.id) || !name || !/^\d{4}-\d\d-\d\d$/.test(date)) return null;
  const { lat, lon } = row.location ?? {}, placed = Number.isFinite(lat) && Number.isFinite(lon) && Math.abs(lat) <= 90 && Math.abs(lon) <= 180;
  return { id: row.id, name, common_name: text(row.common_name, 160) || null, date, notes: text(row.notes, 2000), location: placed ? { lat, lon } : null,
    photos: Number.isInteger(row.photos) ? Math.max(0, Math.min(5, row.photos)) : 0 };
}

// `rows`: observations with `pictures`, an array of base64 JPEGs.
export const toCopy = rows => JSON.stringify({ treemaps_observations: 1, saved: new Date().toISOString(), observations: rows });

// The observations of a copy, as { row, pictures }. Throws if the text is no such copy.
export function fromCopy(content) {
  const copy = JSON.parse(content);
  if (copy?.treemaps_observations !== 1 || !Array.isArray(copy.observations)) throw Error('not a copy');
  return copy.observations.flatMap(o => {
    const pictures = (Array.isArray(o?.pictures) ? o.pictures : []).filter(p => typeof p === 'string' && JPEG.test(p)).slice(0, 5);
    const row = checked({ ...o, photos: pictures.length });
    return row ? [{ row, pictures }] : [];
  });
}

export function toTable(rows) {
  // A spreadsheet would take a text that starts with one of these for a formula.
  const cell = value => `"${String(value ?? '').replace(/^(?=[=+@\t\r-])/, typeof value === 'number' ? '' : "'").replaceAll('"', '""')}"`;
  return '\ufeff' + [['Species', 'Common name', 'Date', 'Latitude', 'Longitude', 'Notes', 'Photos'],
    ...rows.map(r => [r.name, r.common_name, r.date, r.location?.lat, r.location?.lon, r.notes, r.photos ?? 0])].map(row => row.map(cell).join(',')).join('\r\n') + '\r\n';
}
