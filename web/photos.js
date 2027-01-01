// Photos on this device: made smaller and without hidden information, and kept in the browser's database by observation.

// A JPEG of at most 1500 pixels a side. Drawing it again leaves out what cameras hide in the file, such as the place.
export async function shrink(source) {
  const url = URL.createObjectURL(source), img = new Image();
  try {
    img.src = url;
    await img.decode();
  } finally {
    URL.revokeObjectURL(url);
  }
  const scale = Math.min(1, 1500 / Math.max(img.naturalWidth, img.naturalHeight)), side = length => Math.max(1, Math.round(length * scale));
  const canvas = Object.assign(document.createElement('canvas'), { width: side(img.naturalWidth), height: side(img.naturalHeight) });
  const context = canvas.getContext('2d');
  context.fillStyle = '#fff';
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.drawImage(img, 0, 0, canvas.width, canvas.height);
  return new Promise((done, fail) => canvas.toBlob(blob => blob ? done(blob) : fail(Error('no picture')), 'image/jpeg', 0.85));
}

// To and from base64, for what has to be text.
export const toText = blob => new Promise((done, fail) => {
  const reader = new FileReader();
  reader.onload = () => done(reader.result.split(',')[1]);
  reader.onerror = () => fail(reader.error);
  reader.readAsDataURL(blob);
});
export const fromText = text => new Blob([Uint8Array.from(atob(text), c => c.charCodeAt(0))], { type: 'image/jpeg' });

const STORE = 'observation-photos';
let database;
function open() {
  database ??= new Promise((done, fail) => {
    const request = indexedDB.open('treemaps', 1);
    request.onupgradeneeded = () => request.result.createObjectStore(STORE);
    request.onsuccess = () => done(request.result);
    request.onerror = request.onblocked = () => fail(request.error ?? Error('database'));
  }).catch(error => { database = null; throw error; });
  return database;
}
async function ask(mode, what) {
  const transaction = (await open()).transaction(STORE, mode), request = what(transaction.objectStore(STORE));
  return new Promise((done, fail) => {
    transaction.oncomplete = () => done(request.result);
    transaction.onerror = transaction.onabort = () => fail(transaction.error);
  });
}
// Each observation has an array of JPEG blobs.
export const keptPhotos = async id => (await ask('readonly', store => store.get(id))) ?? [];
export const keepPhotos = (id, photos) => ask('readwrite', store => photos.length ? store.put(photos, id) : store.delete(id));

// As a click on a link: the Android app takes over such clicks to save the file.
export function download(blob, name) {
  const url = URL.createObjectURL(blob), link = Object.assign(document.createElement('a'), { href: url, download: name });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}
