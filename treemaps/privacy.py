"""The privacy notice. It says what the app really does: keep it in step with the code, in both languages."""

from html import escape
from pathlib import Path
from string import Template

PAGE = Path(__file__).with_name("privacy.html")


def notice(public, contact):
    """The page as HTML. `contact`: who runs the server and how to reach them."""
    if public:
        who = escape(contact)
        parts = dict(
            who_en=f"Responsible for this site: {who}.", who_it=f"Titolare del trattamento: {who}.",
            log_en="We keep no record of it. To limit the number of requests, we count them by address in the server's memory, and forget the address within an hour, or after midnight (UTC) if you had a photo identified: each address can do that a limited number of times a day.",
            log_it="Non lo registriamo. Per limitare il numero di richieste le contiamo per indirizzo nella memoria del server, e dimentichiamo l'indirizzo entro un'ora, o dopo la mezzanotte (UTC) se hai fatto identificare una foto: ogni indirizzo può farlo un numero limitato di volte al giorno.",
            live_en="", live_it="")
    else:
        parts = dict(
            who_en="This is a private copy of Treemaps, run by whoever gave you its address.", who_it="Questa è una copia privata di Treemaps, gestita da chi ti ha dato l'indirizzo.",
            log_en="This private copy writes the addresses and requests to a log on its own computer.",
            log_it="Questa copia privata scrive indirizzi e richieste in un registro sul proprio computer.",
            live_en="On the map of the whole world, and for a few rare genera, the dots come from GBIF in the same way, and our server may send it the point you tapped and keep the answer for a day.",
            live_it="Nella mappa di tutto il mondo, e per pochi generi rari, anche i punti arrivano da GBIF allo stesso modo, e il nostro server può inviargli il punto toccato e conservare la risposta per un giorno.")
    return Template(PAGE.read_text(encoding="utf-8")).substitute(parts)
