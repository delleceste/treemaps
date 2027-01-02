import { inItalian } from './places-it.js';
import { italian } from './italian.js';
import { savedAnswer, savedAreas } from './saved-areas.js';

const refused = (why, status) => Object.assign(Error(why), { status });

// Whether the last answer came from a saved area, for want of the server. The saved copy of the page starts so: see sw.js.
let lost = globalThis.document?.documentElement.dataset.copy !== undefined;
export const disconnected = () => lost;

// A refusal is thrown as an Error with the server's `status`; without an answer the error has none. Where areas are saved on this device, they answer
// in place of a server that does not, or not soon; an answer of theirs about a place says so in `saved`.
export async function api(path, options) {
  const it = document.documentElement.lang === 'it';   // set by italian.js
  const inWords = body => it ? inItalian(body) : body;
  const some = !options?.method && savedAreas().length > 0;
  const nearby = path.startsWith('trees?');
  // An area to save is up to 10 MB, and the server may need 20 s to put it together.
  const timeout = some || nearby ? AbortSignal.timeout(nearby ? 15_000 : path.startsWith('area?') ? 300_000 : 30_000) : null;
  // Browsers from before 2024 may lack `any`: there only the caller can stop it.
  const signal = timeout && options?.signal ? AbortSignal.any?.([timeout, options.signal]) ?? options.signal : timeout ?? options?.signal;
  const asking = fetch('/api/v1/' + path, { ...options, signal });
  let r, timer;
  try {
    r = await (some ? Promise.race([asking, new Promise((_, fail) => {
      timer = setTimeout(() => fail(Error('late')), lost ? 1500 : 7000);
    })]) : asking);
    if (some && [502, 503, 504].includes(r.status)) throw Error('away');
    lost = false;
  } catch (error) {
    if (options?.signal?.aborted || error.name === 'AbortError') throw error;
    const saved = some && await savedAnswer(path).catch(() => undefined);
    options?.signal?.throwIfAborted();
    if (saved) { lost = true; return inWords(saved); }
    r ??= await asking.catch(e => {
      if (options?.signal?.aborted || e.name === 'AbortError') throw e;
      if (some) lost = true;
      throw Error((it ? 'Il server non risponde. Controlla la connessione.' : 'The server does not answer. Check the connection.')
        + (some ? it ? ' Puoi aprire le zone offline in «Salvati».' : ' You can open offline areas under “Saved”.' : ''));
    });
    lost = some && [502, 503, 504].includes(r.status);
  } finally { clearTimeout(timer); }
  const body = await r.json().catch(error => {
    if (signal?.aborted) throw error;
    return {};
  });
  if (!r.ok) {
    const why = typeof body.detail === 'string' ? body.detail : `The server answered ${r.status}`;
    if (!it) throw refused(why, r.status);
    if (r.status === 429 && why.startsWith('Too many')) throw refused('Troppe richieste. Riprova tra poco.', r.status);
    throw refused(italian(why).replace(/^The server answered/, 'Il server ha risposto')
      .replace(/^There are no records of (\S+) for .+ here\.$/, 'Non ci sono segnalazioni di $1 in questa zona.'), r.status);
  }
  return inWords(body);
}
