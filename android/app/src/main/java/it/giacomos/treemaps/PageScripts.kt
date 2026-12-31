package it.giacomos.treemaps

/** The name under which the server's own page, and no other, finds the app. See MainActivity.allowDownloads. */
const val BRIDGE = "treemapsApp"

/**
 * A WebView cannot save a `blob:` link, and does not say its file name. So the click is taken here and the content
 * sent to the app: {name, type, data in base64}, or only the name if it could not be read.
 */
const val DOWNLOAD_SCRIPT = """
addEventListener('click', event => {
  const link = event.target.closest?.('a[download]');
  if (!link || !(link.href.startsWith('blob:') || link.origin === location.origin)) return;
  event.preventDefault();
  const name = link.download || link.pathname.split('/').pop();
  const send = message => $BRIDGE.postMessage(JSON.stringify(message));
  fetch(link.href)
    .then(answer => answer.ok ? answer.blob() : Promise.reject())
    .then(blob => {
      const reader = new FileReader();
      reader.onload = () => send({ name, type: blob.type, data: reader.result.split(',')[1] ?? '' });
      reader.onerror = () => send({ name });
      reader.readAsDataURL(blob);
    })
    .catch(() => send({ name }));
}, true);
"""

/** Closes what lies over the map: the dialog in front, the choice of a photo's place, the list of themes. True if there was one. */
const val CLOSE_SCRIPT = """
(() => {
  const middle = document.elementFromPoint(innerWidth / 2, innerHeight / 2);
  const dialog = middle?.closest('dialog[open]') ?? [...document.querySelectorAll('dialog[open]')].pop();
  if (dialog) {
    if (dialog.requestClose) dialog.requestClose(); else dialog.close();
    return true;
  }
  const cancel = document.getElementById('photo-point-cancel');
  if (cancel?.offsetParent) { cancel.click(); return true; }
  const themes = document.getElementById('themes');
  if (themes && !themes.hidden) { dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })); return true; }
  return false;
})()
"""
