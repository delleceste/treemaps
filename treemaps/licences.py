"""Whom to credit, and the terms each source sets. The page prints both under every view, so a source without terms here cannot be shown.

The quotes are taken word for word from the pages at `url`, in their own language. Do not translate or shorten them inside a sentence.
"""

import re

LICENCES = {
    "CC0 1.0": dict(
        url="https://creativecommons.org/publicdomain/zero/1.0/", lang="en",
        terms="You can copy, modify, distribute and perform the work, even for commercial purposes, all without asking permission."),
    "CC BY 4.0": dict(
        url="https://creativecommons.org/licenses/by/4.0/", lang="en",
        terms="You must give appropriate credit, provide a link to the license, and indicate if changes were made. You may do so in any reasonable "
              "manner, but not in any way that suggests the licensor endorses you or your use."),
    "IODL 2.0": dict(
        url="https://www.dati.gov.it/content/italian-open-data-license-v20", lang="it",
        terms="A condizione di: indicare la fonte delle Informazioni e il nome del Licenziante, includendo, se possibile, una copia di questa licenza "
              "o un collegamento (link) ad essa. non riutilizzare le Informazioni in un modo che suggerisca che abbiano carattere di ufficialità o che "
              "il Licenziante approvi l'uso che fai delle Informazioni; prendere ogni misura ragionevole affinché gli usi innanzi consentiti non "
              "traggano in inganno altri soggetti e le Informazioni medesime non vengano travisate."),
    "Licence Ouverte 2.0": dict(
        url="https://www.etalab.gouv.fr/licence-ouverte-open-licence/", lang="fr",
        terms='Sous réserve de : mentionner la paternité de l’«Information» : sa source (a minima le nom du « Concédant ») et la date de la '
              'dernière mise à jour de l’« Information » réutilisée. […] Cette mention de paternité ne doit ni conférer un caractère '
              'officiel à la « Réutilisation » de l’« Information », ni suggérer une quelconque reconnaissance ou caution par le « Concédant '
              '», ou par toute autre entité publique, du « Réutilisateur » ou de sa « Réutilisation ».'),
    "NLOD 1.0": dict(
        url="https://data.norge.no/nlod/no/1.0", lang="no",
        terms="Lisenstaker skal navngi lisensgiver slik det blir spesifisert av lisensgiver, og henvise til denne lisensen. Når det er praktisk mulig, "
              "skal lisenstaker lenke til både denne lisensen og til kilden til informasjonen. […] Er informasjonen endret skal lisenstaker tydelig "
              "angi at endringer er blitt gjort av lisenstaker. […] Lisenstaker skal ikke bruke informasjonen på en måte som fremstår som villedende, "
              "og heller ikke fordreie eller uriktig fremstille informasjonen."),
    # What the publisher's metadata links to as "noConditionsApply", a value of the EU's code list for them.
    "no conditions apply": dict(
        url="http://inspire.ec.europa.eu/metadata-codelist/ConditionsApplyingToAccessAndUse/noConditionsApply", lang="en",
        terms="No conditions apply to access and use."),
    "dl-de/by-2-0": dict(
        url="https://www.govdata.de/dl-de/by-2-0", lang="de",
        terms="(2) Bei der Nutzung ist sicherzustellen, dass folgende Angaben als Quellenvermerk enthalten sind: Bezeichnung des Bereitstellers nach dessen "
              "Maßgabe, der Vermerk „Datenlizenz Deutschland – Namensnennung – Version 2.0\" oder „dl-de/by-2-0\" mit Verweis auf den Lizenztext unter "
              "www.govdata.de/dl-de/by-2-0 sowie einen Verweis auf den Datensatz (URI). Dies gilt nur soweit die datenhaltende Stelle die Angaben 1. bis 3. "
              "zum Quellenvermerk bereitstellt. (3) Veränderungen, Bearbeitungen, neue Gestaltungen oder sonstige Abwandlungen sind im Quellenvermerk mit "
              "dem Hinweis zu versehen, dass die Daten geändert wurden."),
    "ODbL 1.0": dict(
        url="https://opendatacommons.org/licenses/odbl/summary/", lang="en",
        terms="You must attribute any public use of the database, or works produced from the database, in the manner specified in the ODbL."),
    "OGL Ontario 1.0": dict(
        url="https://www.ontario.ca/page/open-government-licence-ontario", lang="en",
        terms="You must […] Acknowledge the source of the Information by including any attribution statement specified by the Information Provider(s) and, "
              "where possible, provide a link to this licence. […] This licence does not grant you any right to use the Information in a way that "
              "suggests any official status or that the Information Provider endorses you or your use of the Information."),
    "OGL British Columbia 2.0": dict(
        url="https://www2.gov.bc.ca/gov/content?id=A519A56BC2BF44E4A008B33FCF527F61", lang="en",
        terms="You must […] Acknowledge the source of the Information by including any attribution statement specified by the Information Provider(s) and, "
              "where possible, provide a link to this licence […] This licence does not grant you any right to use the Information in a way that "
              "suggests any official status or that the Information Provider endorses you or your use of the Information"),
}


def credit(name, url, what, short, licences, changes=None):
    """One source: `short` for a line of names, `changes` is what Treemaps did to the data, which CC BY asks to state."""
    return dict(name=name, url=url, what=what, short=short, licences=licences, changes=changes)


def wood_credit(name, url, region):
    """A forest map. Its licence is the last thing in its name, in brackets."""
    return credit(name, url, "outlines of woods by forest type", region, [re.search(r"\(([^()]+)\)$", name)[1]],
                  "outlines simplified, main trees read from the types")


def with_terms(*sources):
    """The `attribution` and `terms` of an answer."""
    named = {name for source in sources for name in source["licences"]}
    return dict(attribution=list(sources), terms=[dict(licence=name, **about) for name, about in LICENCES.items() if name in named])


INVENTORY = credit("EU-Forest, Mauri et al. 2017", "https://doi.org/10.1038/sdata.2016.123", "forest inventory plots", "EU-Forest", ["CC0 1.0"],
                   "counted by squares of about 1 km")
CHECKLIST = credit("WCVP v16, Royal Botanic Gardens, Kew", "https://doi.org/10.34885/egs6-cp24", "native ranges and names", "WCVP Kew", ["CC BY 4.0"],
                   "trees only, regions joined into countries")
REGIONS = credit("WGSRPD, Biodiversity Information Standards, TDWG", "https://www.tdwg.org/standards/wgsrpd/", "outlines of the regions of those ranges",
                 "TDWG", ["CC BY 4.0"], "outlines simplified")
BACKGROUND = credit("OpenFreeMap © OpenMapTiles, data from OpenStreetMap contributors", "https://www.openstreetmap.org/copyright", "background map",
                    "OpenStreetMap", ["ODbL 1.0"])
NAMES = credit("Catalogue of Life, GRIN and other checklists, collected by GBIF", "https://github.com/delleceste/treemaps/blob/main/treemaps/name_sources.csv",
               "common names", "GBIF", ["CC0 1.0", "CC BY 4.0"], "only the name most of them agree on; for some well-known trees our own")
ALWAYS = [CHECKLIST, REGIONS, NAMES, BACKGROUND]
OBSERVATIONS = dict(what="occurrence records", short="GBIF", licences=["CC0 1.0", "CC BY 4.0"])
