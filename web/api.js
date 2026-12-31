export async function api(path, options) {
  const r = await fetch('/api/v1/' + path, options);
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(typeof body.detail === 'string' ? body.detail : `The server answered ${r.status}`);
  return body;
}
