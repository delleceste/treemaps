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
  const asking = fetch('/api/v1/' + path, options), some = !options?.method && savedAreas().length > 0;
  let r, timer;
  try {
    r = await (!some ? asking : Promise.race([asking, new Promise((_, fail) => { timer = setTimeout(() => fail(Error('late')), lost ? 1500 : 7000); })]));
    if (some && [502, 503, 504].includes(r.status)) throw Error('away');
    lost = false;
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    const saved = some && await savedAnswer(path).catch(() => undefined);
    if (saved) { lost = true; return inWords(saved); }
    r ??= await asking.catch(e => {
      if (e.name === 'AbortError') throw e;
      if (some) lost = true;
      const place = some && path.startsWith('trees?');
      throw Error((it ? 'Il server non risponde. Controlla la connessione.' : 'The server does not answer. Check the connection.')
        + (place ? it ? ' Questo luogo è fuori dalle zone che hai salvato.' : ' This place is outside the areas you saved.'
          : some ? it ? ' Le zone salvate sono in «In zona».' : ' Your saved areas are under “Nearby”.' : ''));
    });
  } finally { clearTimeout(timer); }
  const body = await r.json().catch(() => ({}));
  if (!r.ok) {
    const why = typeof body.detail === 'string' ? body.detail : `The server answered ${r.status}`;
    if (!it) throw refused(why, r.status);
    if (r.status === 429 && why.startsWith('Too many')) throw refused('Troppe richieste. Riprova tra poco.', r.status);
    throw refused(italian(why).replace(/^The server answered/, 'Il server ha risposto')
      .replace(/^There are no records of (\S+) for .+ here\.$/, 'Non ci sono segnalazioni di $1 in questa zona.'), r.status);
  }
  return inWords(body);
}
