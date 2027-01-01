import { inItalian } from './places-it.js';
import { italian } from './italian.js';

const refused = (why, status) => Object.assign(Error(why), { status });

// A refusal is thrown as an Error with the server's `status`.
export async function api(path, options) {
  const it = document.documentElement.lang === 'it';   // set by italian.js
  const r = await fetch('/api/v1/' + path, options).catch(e => {
    throw e.name === 'AbortError' ? e : Error(it ? 'Il server non risponde. Controlla la connessione.' : 'The server does not answer. Check the connection.');
  });
  const body = await r.json().catch(() => ({}));
  if (!r.ok) {
    const why = typeof body.detail === 'string' ? body.detail : `The server answered ${r.status}`;
    if (!it) throw refused(why, r.status);
    if (r.status === 429 && why.startsWith('Too many')) throw refused('Troppe richieste. Riprova tra poco.', r.status);
    throw refused(italian(why).replace(/^The server answered/, 'Il server ha risposto')
      .replace(/^There are no records of (\S+) for .+ here\.$/, 'Non ci sono segnalazioni di $1 in questa zona.'), r.status);
  }
  return it ? inItalian(body) : body;
}
