"""Small GBIF client: cached on disk, few parallel requests, backs off when told to.

GBIF is a free public service that answers 429 when pushed, so every response is
cached and identical requests in flight are shared.
"""

import asyncio
import json
import re
import sqlite3
import time
from collections import Counter
from urllib.parse import urlencode

import httpx

from . import mvt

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

    async def common_names(self, key):
        """{language: the common name most sources agree on}, for the languages that have one."""
        d = await self.get(f"species/{key}/vernacularNames", [("limit", 300)], 90 * DAY)
        out = {}
        for lang, code in LANGUAGES.items():
            names = Counter(r["vernacularName"].strip().lower() for r in d["results"] if r.get("language") == code)
            if names:
                out[lang] = names.most_common(1)[0][0]
        return out

    async def common_name(self, key, lang):
        """None when there is no common name, or GBIF fails."""
        try:
            return (await self.common_names(key)).get(lang)
        except GbifError:
            return None


def tile_url(where):
    """Tile URL template; the client fills {z} {x} {y} and {key}."""
    return f"{TILES}?taxonKey={{key}}&" + urlencode([("srs", "EPSG:3857"), ("mode", "GEO_CENTROID"), *FILTER, *where])


def search_page(genus_key, where):
    """GBIF's own page for the same records. It lists the datasets, which CC BY asks us to credit."""
    params = [("taxon_key", genus_key), *[(re.sub("([A-Z])", r"_\1", k).lower(), v) for k, v in [*FILTER, *where]]]
    return "https://www.gbif.org/occurrence/search?" + urlencode(params)
