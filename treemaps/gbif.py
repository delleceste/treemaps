"""Small GBIF client: cached on disk, few parallel requests, backs off when told to.

GBIF is a free public service that answers 429 when pushed, so every response is
cached and identical requests in flight are shared.
"""

import asyncio
import hashlib
import json
import re
import sqlite3
import time
from collections import Counter
from urllib.parse import urlencode

import httpx

from . import mvt
from .common_names import SPECIES_NAMES
from .name_sources import OPEN

API = "https://api.gbif.org/v1/"
# "adhoc" tiles accept every search filter. The finer "density" tiles silently ignore
# `license`, so they would put non-commercial records back on the map.
TILES = "https://api.gbif.org/v2/map/occurrence/adhoc/{z}/{x}/{y}.mvt"
DAY = 86400

# Everything except fossils and living collections (botanic gardens): neither says
# where a tree grows in the landscape.
BASIS = [
    "HUMAN_OBSERVATION", "MACHINE_OBSERVATION", "OBSERVATION", "OCCURRENCE",
    "PRESERVED_SPECIMEN", "MATERIAL_SAMPLE", "MATERIAL_CITATION",
]
# Only licences that allow commercial use. An allow-list, so unknown licences stay out too.
LICENCES = ["CC0_1_0", "CC_BY_4_0"]
# Shared by the counts and the map tiles: they must always describe the same records.
FILTER = [
    ("hasCoordinate", "true"), ("hasGeospatialIssue", "false"),
    ("occurrenceStatus", "DETECTED"),  # GBIF also holds records of trees looked for and not found
    *[("basisOfRecord", b) for b in BASIS], *[("license", x) for x in LICENCES],
]
LANGUAGES = {"it": "ita", "en": "eng", "de": "deu", "fr": "fra", "es": "spa"}


CATALOGUE = "7ddf754f-d193-4cc9-b351-99906754a03b"   # the Catalogue of Life, among GBIF's checklists
FEW_PICTURES = 4


def open_licence(text):
    """(name, address) of the licence of a photo if it allows commercial use and changes, like LICENCES, else None."""
    found = re.fullmatch(r"https?://creativecommons\.org/(licenses/by|publicdomain/zero)/(\d\.\d)(/.*)?", (text or "").strip().lower())
    if not found:
        return None
    kind, version = found[1], found[2]
    return f"{'CC BY' if kind == 'licenses/by' else 'CC0'} {version}", f"https://creativecommons.org/{kind}/{version}/"


class GbifError(Exception):
    pass


class Gbif:
    def __init__(self, cache_path, transport=None):
        self.db = sqlite3.connect(cache_path)
        self.db.execute("CREATE TABLE IF NOT EXISTS cache(url TEXT PRIMARY KEY, expires REAL, body TEXT)")
        self.db.execute("DELETE FROM cache WHERE expires < ?", (time.time(),))
        self.db.commit()
        self.http = httpx.AsyncClient(base_url=API, timeout=30, transport=transport)
        self.slots = asyncio.Semaphore(4)
        self.in_flight = {}

    async def close(self):
        await self.http.aclose()
        self.db.close()

    async def get(self, path, params=(), ttl=DAY):
        return await self._get(str(httpx.URL(API + path, params=list(params))), ttl, lambda r: r.json())

    async def _get(self, url, ttl, read):
        row = self.db.execute("SELECT body FROM cache WHERE url=? AND expires>?", (url, time.time())).fetchone()
        if row:
            return json.loads(row[0])
        task = self.in_flight.get(url)
        if task is None:
            task = self.in_flight[url] = asyncio.create_task(self._fetch(url, ttl, read))
            task.add_done_callback(lambda _: self.in_flight.pop(url, None))
        return await asyncio.shield(task)

    async def _fetch(self, url, ttl, read):
        error = None
        for attempt in range(4):
            wait = 2**attempt
            try:
                async with self.slots:
                    r = await self.http.get(url)
                if r.status_code in (200, 204):   # 204: an empty tile
                    answer = read(r)
                    self.db.execute("REPLACE INTO cache VALUES(?,?,?)", (url, time.time() + ttl, json.dumps(answer, ensure_ascii=False)))
                    self.db.commit()
                    return answer
                error = f"GBIF answered {r.status_code}"
                if r.status_code != 429 and r.status_code < 500:
                    break
                retry_after = r.headers.get("retry-after", "")
                if retry_after.isdigit():
                    wait = min(int(retry_after), 15)
            except httpx.HTTPError as e:
                error = f"GBIF unreachable ({type(e).__name__})"
            if attempt < 3:
                await asyncio.sleep(wait)
        raise GbifError(error)

    async def match(self, name, rank):
        """GBIF key of a plant name, or None when there is no exact match."""
        m = await self.get("species/match", [("name", name), ("rank", rank), ("kingdom", "Plantae"), ("strict", "true")], 90 * DAY)
        if m.get("matchType") != "EXACT" or m.get("rank") != rank:
            return None
        return m.get("speciesKey" if rank == "SPECIES" else "genusKey") or m.get("usageKey")

    async def try_match(self, name):
        """Species key by name, or None; also None when GBIF fails, since only common names depend on it."""
        try:
            return await self.match(name, "SPECIES")
        except GbifError:
            return None

    async def species_counts(self, genus_key, where):
        """{species key: number of records} of a genus, plus the total including records not named to species."""
        d = await self.get(
            "occurrence/search",
            [("genusKey", genus_key), ("limit", 0), ("facet", "speciesKey"), ("facetLimit", 1000), *FILTER, *where],
        )
        facets = d.get("facets") or [{"counts": []}]
        return {int(c["name"]): c["count"] for c in facets[0]["counts"]}, d["count"]

    async def points(self, key, z, x, y):
        """[x, y, records, geohash] of each cell with records in a map tile; x and y are fractions of the tile."""
        url = tile_url([]).replace("{key}", str(key)).format(z=z, x=x, y=y)
        read = lambda r: [[round(px, 5), round(py, 5), p["total"], p["geohash"]] for px, py, p in mvt.points(r.content)]
        return await self._get(url, 30 * DAY, read)

    async def name(self, key):
        d = await self.get(f"species/{key}", ttl=90 * DAY)
        return d.get("canonicalName") or d["scientificName"]

    async def common_names(self, key, name):
        """{language: the common name most open sources agree on, or ours}, for the languages that have one. `name`: the species of this key."""
        d = await self.get(f"species/{key}/vernacularNames", [("limit", 300)], 90 * DAY)
        out = {}
        for lang, code in LANGUAGES.items():
            names = Counter(r["vernacularName"].strip().lower() for r in d["results"] if r.get("language") == code and r.get("source") in OPEN)
            if names:
                out[lang] = names.most_common(1)[0][0]
        return out | SPECIES_NAMES.get(name, {})

    async def catalogue_key(self, name):
        """The key of a species in the Catalogue of Life, which the pages of www.gbif.org use, or None."""
        url = str(httpx.URL("https://api.gbif.org/v2/species/match", params=dict(scientificName=name, kingdom="Plantae", checklistKey=CATALOGUE)))
        try:
            found = await self._get(url, 90 * DAY, lambda r: r.json())
        except GbifError:
            return None
        usage = found.get("usage") or {}
        return usage.get("key") if usage.get("canonicalName") == name else None

    async def pictures(self, key, limit):
        """Photos of a species under open licences: of living trees, by as many people as possible, and herbarium sheets where there are few.

        The newest come first, so in winter they would be bare trees: May to October is asked for before the rest of the year."""
        out, seen = [], set()
        for basis, months in (("HUMAN_OBSERVATION", [("month", "5,10")]), ("HUMAN_OBSERVATION", []), ("PRESERVED_SPECIMEN", [])):
            if len(out) >= min(limit, FEW_PICTURES):
                break
            d = await self.get("occurrence/search", [("taxonKey", key), ("mediaType", "StillImage"), ("basisOfRecord", basis), ("occurrenceStatus", "PRESENT"),
                                                     *[("license", x) for x in LICENCES], *months, ("limit", 100)], 7 * DAY)
            found, turns = [], Counter()
            for record in d["results"]:
                for media in record.get("media", ()):
                    # The licence of a record is that of its data: each photo has its own, and many forbid commercial use.
                    licence, creator = open_licence(media.get("license")), media.get("creator") or media.get("rightsHolder")
                    if media.get("type") != "StillImage" or not media.get("identifier") or not licence or not creator:
                        continue
                    if media["identifier"] in seen:
                        continue
                    seen.add(media["identifier"])
                    digest = hashlib.md5(media["identifier"].encode()).hexdigest()
                    image = f"{API}image/cache/{{}}/occurrence/{record['key']}/media/{digest}"
                    turns[creator] += 1
                    found.append((turns[creator], dict(
                        small=image.format("300x300"), large=image.format("fit-in/1200x1200"), page=f"https://www.gbif.org/occurrence/{record['key']}", creator=creator,
                        licence=licence[0], licence_url=licence[1], country=record.get("countryCode"), herbarium=basis == "PRESERVED_SPECIMEN")))
            out += [picture for _, picture in sorted(found, key=lambda f: f[0])]   # everybody's first photo, then the second ones
        return out[:limit]

    async def common_name(self, key, name, lang):
        """None when there is no common name, or GBIF fails."""
        try:
            return (await self.common_names(key, name)).get(lang)
        except GbifError:
            return None


def tile_url(where):
    """Tile URL template; the client fills {z} {x} {y} and {key}."""
    return f"{TILES}?taxonKey={{key}}&" + urlencode([("srs", "EPSG:3857"), ("mode", "GEO_CENTROID"), *FILTER, *where])


def search_page(genus_key, where):
    """GBIF's own page for the same records. It lists the datasets, which CC BY asks us to credit."""
    params = [("taxon_key", genus_key), *[(re.sub("([A-Z])", r"_\1", k).lower(), v) for k, v in [*FILTER, *where]]]
    return "https://www.gbif.org/occurrence/search?" + urlencode(params)
