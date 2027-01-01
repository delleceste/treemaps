// The detailed leaves, for icons that are large on the screen: a darker half, small veins, twigs and fruits. The drawings are in leaf-drawings.json,
// made by treemaps/leaves.py, and fetched when the first one is needed. All are in shades of the one colour of the species.

let all = null;   // promise of the file, or of null where it cannot be had
const drawings = new Map();   // shape -> its layers

export async function detailOf(shape) {
  all ??= fetch('leaf-drawings.json').then(r => r.ok ? r.json() : null).catch(() => null);
  const file = await all;
  if (!file) { all = null; return null; }   // perhaps there is a connection next time
  if (!file.shapes[shape]) return null;
  if (!drawings.has(shape)) drawings.set(shape, { box: file.box, layers: file.shapes[shape].map(([kind, path]) => [kind, new Path2D(path)]) });
  return drawings.get(shape);
}

const BODY = new Set(['leaf', 'stem', 'fruit']);

// Draws on a canvas of `size` pixels, with a rim of the colour `halo` that is `edge` pixels wide.
export function drawDetail(c, { box, layers }, colour, halo, size, edge) {
  const scale = (size - 2 * edge) / box, line = pixels => pixels / scale;   // widths below are in pixels, but never thinner than in the drawing
  c.setTransform(scale, 0, 0, scale, edge, edge);
  Object.assign(c, { lineJoin: 'round', lineCap: 'round', strokeStyle: halo, lineWidth: line(2 * edge * 0.8) });
  for (const [kind, path] of layers) if (BODY.has(kind)) c.stroke(path);
  const fill = (path, style) => { c.fillStyle = style; c.fill(path); };
  const stroke = (path, style, width) => { Object.assign(c, { strokeStyle: style, lineWidth: width }); c.stroke(path); };
  const small = size >= 110;   // below that the small veins would only make the leaf pale
  // Veins are lighter than the leaf, but on a nearly white leaf they have to be darker.
  const [r, g, b] = [1, 3, 5].map(i => parseInt(colour.slice(i, i + 2), 16)), pale = 0.299 * r + 0.587 * g + 0.114 * b > 200;
  const vein = strength => pale ? `rgba(0,0,0,${(strength * 0.6).toFixed(2)})` : `rgba(255,255,255,${strength})`;
  for (const [kind, path] of layers) {
    if (kind === 'leaf') fill(path, colour);
    else if (kind === 'shade') fill(path, 'rgba(0,0,0,.15)');
    else if (kind === 'veins') fill(path, vein(0.62));
    else if (kind === 'fine') { if (small) stroke(path, vein(0.36), Math.max(2.2, line(0.55))); }
    else if (kind === 'main') stroke(path, vein(0.55), Math.max(5, line(1.1)));
    else if (kind === 'rib') stroke(path, vein(0.7), Math.max(8, line(1.5)));
    else if (kind === 'needles') stroke(path, vein(0.4), Math.max(2.5, line(0.6)));
    else if (kind === 'scales') stroke(path, 'rgba(0,0,0,.3)', Math.max(2.2, line(0.6)));
    else if (kind === 'stem') { fill(path, colour); fill(path, 'rgba(0,0,0,.38)'); }
    else if (kind === 'fruit') { fill(path, colour); fill(path, 'rgba(0,0,0,.24)'); stroke(path, 'rgba(0,0,0,.42)', Math.max(2.5, line(0.7))); }
    else if (kind === 'marks') fill(path, vein(0.5));
    else if (kind === 'shine') fill(path, 'rgba(255,255,255,.55)');
  }
}

// The mark of an introduced tree where all leaves have one colour: an arrow on a disc, in the lower left corner, as the fruits are on the right.
export function drawMark(c, colour, halo, size) {
  const r = size * 0.125, x = r * 1.2, y = size - r * 1.2, a = r * 0.42;
  c.setTransform(1, 0, 0, 1, 0, 0);
  Object.assign(c, { fillStyle: colour, strokeStyle: halo, lineWidth: r * 0.4, lineJoin: 'round', lineCap: 'round' });
  c.beginPath(); c.arc(x, y, r, 0, 7); c.stroke(); c.fill();
  c.lineWidth = r * 0.28;
  c.beginPath(); c.moveTo(x - a, y + a); c.lineTo(x + a, y - a); c.moveTo(x - a * 0.6, y - a); c.lineTo(x + a, y - a); c.lineTo(x + a, y + a * 0.6); c.stroke();
}
