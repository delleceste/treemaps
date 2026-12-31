"""HTTP service: JSON API, inventory vector tiles, and the web app that uses them.

Run:  .venv/bin/uvicorn treemaps.app:app --port 8000      (API docs at /docs)
"""

import asyncio
import base64
import binascii
import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

import httpx
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import gbif, similar
from .areas import AREAS, ELSEWHERE, EUROPE_BBOX, EUROPE_L3
from .build_data import DATA
from .common_names import GENUS_NAMES
from .densest import densest
from .regions import describe as region_names, region_at, regions
from .licences import ALWAYS, CHECKLIST, INVENTORY, OBSERVATIONS, credit, with_terms, wood_credit
from .store import LEAF_FORMAT, Store
from .woods import FOREST_LEVELS, LEVELS, Woods

WEB = Path(__file__).resolve().parent.parent / "web"
# Radii tried in turn around a point, until there are enough species, and the commonest is in enough squares to tell common
# from rare. The data is in squares of about 1 km, so a smaller radius makes no sense.
RADII, ENOUGH_SPECIES, ENOUGH_SQUARES = (2, 5, 10, 20), 10, 5
WIDEST_VIEW = 4000   # square degrees of a box whose trees are counted
MOST = 0.6   # of the squares in a view must be in one country for it to be about that country, and not about Europe
LOOK_AROUND = 20   # km: trees on record so near count as growing "here" when telling similar ones apart
ENOUGH_WOODS = 0.1   # or, without any records, until one tree is a main one in the woods of this part of the area

Area = Annotated[str, Query(description="WORLD, EUROPE or an ISO country code, see /api/v1/areas")]
Lang = Literal["it", "en", "de", "fr", "es"]


@asynccontextmanager
async def lifespan(app):
    app.state.store = Store(DATA / "trees.sqlite", DATA / "records.sqlite", DATA / "wide.sqlite")
    app.state.woods = Woods(DATA / "woods.sqlite")
    app.state.gbif = gbif.Gbif(DATA / "gbif-cache.sqlite")
    yield
    await app.state.gbif.close()


app = FastAPI(title="Treemaps API", version="0.1.0", lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"])


@app.exception_handler(gbif.GbifError)
async def gbif_failed(request, error):
    return JSONResponse({"detail": f"{error}. Try again in a moment."}, 502)


def check_area(area):
    area = area.upper()
    if area not in AREAS:
        raise HTTPException(404, f"Unknown area '{area}'")
    return area


def check_genus(store, name):
    genus = store.genus(name)
    if not genus:
        raise HTTPException(404, f"'{name}' is not a genus with tree species")
    return genus


def parse_bbox(text):
    try:
        w, s, e, n = (float(v) for v in text.split(","))
    except ValueError:
        raise HTTPException(422, "bbox must be west,south,east,north")
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
        raise HTTPException(422, "bbox must be west,south,east,north in degrees")
    return w, s, e, n


def area_at(lat, lon):
    """The area whose records a map centred there should show: EUROPE, one of ELSEWHERE, or WORLD."""
    code = region_at(lon, lat)
    if code in EUROPE_L3 or (code is None and EUROPE_BBOX[0] <= lon <= EUROPE_BBOX[2] and EUROPE_BBOX[1] <= lat <= EUROPE_BBOX[3]):
        return "EUROPE"
    return next((a for a in ELSEWHERE if code in AREAS[a]["l3"]), "WORLD")


def main_country(countries):
    """The country with most of the squares, if any has: what is native is said for it."""
    if not countries:
        return None
    country, n = countries.most_common(1)[0]
    return country if country in AREAS and n >= MOST * countries.total() else None


def leaf_layer(store, genus=None, area="EUROPE"):
    where = f"genus={genus}&area={area}&" if genus else ""
    return dict(tiles=f"/api/v1/leaves/{{z}}/{{x}}/{{y}}.mvt?{where}v={LEAF_FORMAT}-{store.version}", source_layer="leaves", minzoom=store.leaves_from(genus))


def basics(area):
    """What every view of an area draws on, besides the observations."""
    return [INVENTORY, *ALWAYS] if AREAS[area]["region"] == "EUROPE" else ALWAYS


def export_credit(export):
    return credit(f"GBIF.org ({export['created']}) and its data publishers", f"https://doi.org/{export['doi']}", changes="counted by squares of about 1 km", **OBSERVATIONS)


async def merge(request, area, counts, inventory, limit, lang, include=None):
    """One row per species, joining live GBIF counts, inventory counts and the WCVP checklist."""
    store, client = request.app.state.store, request.app.state.gbif
    keys = sorted(counts, key=counts.get, reverse=True)[:limit]
    if include and (key := await client.match(include, "SPECIES")) in counts and key not in keys:
        keys.append(key)
    rows = {}
    for key, name in zip(keys, await asyncio.gather(*map(client.name, keys))):
        # GBIF can hold one name under several keys (the accepted taxon plus doubtful homonyms).
        row = rows.setdefault(name, dict(name=name, gbif_keys=[], records=0, inventory=0, inventory_names=[]))
        row["gbif_keys"].append(key)
        row["records"] += counts[key]

    accepted = {}
    for name in rows:
        if found := store.resolve(name):
            accepted.setdefault(found[0], name)
    unplaced = []
    for name, n in inventory.items():
        found = store.resolve(name)
        target = name if name in rows else accepted.get(found[0]) if found else None
        if target:
            rows[target]["inventory"] += n
            rows[target]["inventory_names"].append(name)
        else:
            unplaced.append(name)
    # In the inventory but not among the most recorded species: look its key up.
    for name, key in zip(unplaced, await asyncio.gather(*(client.match(n, "SPECIES") for n in unplaced))):
        row = next((r for r in rows.values() if key in r["gbif_keys"]), None)
        if row is None:
            row = rows[name] = dict(name=name, gbif_keys=[key] if key else [], records=counts.get(key, 0), inventory=0, inventory_names=[])
        row["inventory"] += inventory[name]
        row["inventory_names"].append(name)

    out = sorted(rows.values(), key=lambda r: (-r["records"] - r["inventory"], r["name"]))
    await describe(request, out, area, lang)
    shown = {key for r in out for key in r["gbif_keys"]}
    rest = [n for k, n in counts.items() if k not in shown]
    return out, dict(species=len(rest), records=sum(rest))


async def own_rows(request, area, squares, limit, lang, include=None):
    """One row per species from our own copy, those found in most squares first; `include` is listed even if it is too rare."""
    names = sorted(squares, key=lambda n: (-squares[n][0], n))
    if include and include not in squares:
        store = request.app.state.store
        accepted = store.resolve(include)
        if accepted:
            include = next((name for name in names if store.resolve(name) == accepted), None)
    if include in names[limit:]:
        names.remove(include)
        names.insert(limit, include)
        limit += 1
    keys = await asyncio.gather(*map(request.app.state.gbif.try_match, names[:limit]))
    out = [
        dict(name=name, gbif_keys=[key] if key else [], squares=squares[name][0], surveyed=squares[name][1], records=squares[name][2])
        for name, key in zip(names, keys)
    ]
    await describe(request, out, area, lang)
    return out, dict(species=len(names) - len(out), squares=sum(squares[n][0] for n in names[limit:]))


async def describe(request, rows, area, lang):
    """Add the common name and what the WCVP checklist says to each row."""
    store, client = request.app.state.store, request.app.state.gbif

    async def common(row):
        return await client.common_name(row["gbif_keys"][0], lang) if row["gbif_keys"] else None

    for row, common_name in zip(rows, await asyncio.gather(*map(common, rows))):
        found = store.resolve(row["name"])
        row["common_name"] = common_name
        row["accepted_name"] = found[1] if found else None
        row["is_tree"] = bool(found[2]) if found else None
        row["status"] = store.status(found[0], area) if found else "unknown"


def add_woods(woods, answer):
    """Say which species have woods drawn in the area, where the tiles are, and whom to credit. Changes nothing without any."""
    credits = {}
    for row in answer["species"]:
        if found := woods.of(row["name"], answer["place"]["code"]):
            row["woods_ha"] = found[0]
            row["woods_in"] = sorted(source["region"] for source in found[1])
            credits |= {source["credit"]: wood_credit(source["credit"], source["url"], source["region"]) for source in found[1]}
    if credits:
        answer["layers"]["woods"] = dict(
            tiles=f"/api/v1/woods/{{z}}/{{x}}/{{y}}.mvt?species={{species}}&v={woods.version}",
            source_layer="woods", minzoom=LEVELS[0], maxzoom=LEVELS[-1], regions=woods.regions(answer["place"]["code"]))
        answer |= with_terms(*answer["attribution"], *credits.values())
    return answer


@app.get("/api/v1/health")
def health(request: Request):
    """`https_port`: where the same pages are served over HTTPS, which browsers want before they tell a location; null if nowhere."""
    port = os.environ.get("TREEMAPS_HTTPS_PORT", "")
    return dict(ok=True, https_port=int(port) if port.isdigit() else None, inventory_records=request.app.state.store.rows("SELECT count(*) FROM inventory")[0][0])


@app.post("/api/v1/identify")
async def identify(request: Request, lang: Lang = "en"):
    """Identify one raw JPEG or a JSON array of up to five base64 JPEGs (8 MiB total)."""
    key = os.getenv("PLANTNET_API_KEY", "").strip()
    if not key:
        raise HTTPException(503, "The server needs a Pl@ntNet API key to identify photos.")
    mime = request.headers.get("content-type")
    if mime not in ("image/jpeg", "application/json"):
        raise HTTPException(415, "Send a JPEG or a JSON array of base64 JPEGs.")
    body = bytearray()
    max_bytes = 8 * 1024 * 1024
    limit = max_bytes if mime == "image/jpeg" else (max_bytes * 4 // 3) + 32
    async for chunk in request.stream():
        if len(body) + len(chunk) > limit:
            raise HTTPException(413, "The photos are larger than 8 MiB in total.")
        body.extend(chunk)
    try:
        if mime == "image/jpeg":
            photos = [bytes(body)]
        else:
            encoded = json.loads(body)
            if not isinstance(encoded, list) or not 1 <= len(encoded) <= 5:
                raise ValueError()
            photos = [base64.b64decode(item, validate=True) for item in encoded]
    except (ValueError, TypeError, binascii.Error):
        raise HTTPException(400, "Send one to five JPEG photos.") from None
    if sum(map(len, photos)) > max_bytes:
        raise HTTPException(413, "The photos are larger than 8 MiB in total.")
    if any(not photo.startswith(b"\xff\xd8\xff") for photo in photos):
        raise HTTPException(400, "Invalid JPEG photo.")

    try:
        async with httpx.AsyncClient(timeout=20) as client:
            reply = await client.post(
                "https://my-api.plantnet.org/v2/identify/all",
                params={"api-key": key, "lang": lang, "nb-results": 5},
                files=[("images", (f"tree-{i}.jpg", photo, "image/jpeg")) for i, photo in enumerate(photos)],
                data={"organs": ["auto"] * len(photos)},
            )
        if reply.status_code == 404:
            return []
        if reply.status_code == 429:
            raise HTTPException(429, "Pl@ntNet’s request limit has been reached. Try again later.")
        reply.raise_for_status()
        return [
            dict(name=item["species"]["scientificNameWithoutAuthor"],
                 common_names=item["species"].get("commonNames") or [], score=item["score"])
            for item in reply.json()["results"][:5]
        ]
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        raise HTTPException(502, "Pl@ntNet could not process this photo. Try again later.") from None


@app.get("/api/v1/areas")
def areas():
    """Areas that can be queried, with the bounding box to frame them."""
    return [dict(code=c, name=a["name"], bbox=a["bbox"], has_inventory=c == "EUROPE" or bool(a["inv"]), in_europe=a["region"] == "EUROPE") for c, a in AREAS.items()]


@app.get("/api/v1/genera")
def genera(request: Request, area: Area = "IT"):
    """Tree genera listed in an area, with the number of tree species of each."""
    return request.app.state.store.genera(check_area(area))


@app.get("/api/v1/search")
def search(request: Request, q: Annotated[str, Query(min_length=2, max_length=100)], lang: Lang = "en"):
    """Match tree species by scientific name, synonym or available common names."""
    return request.app.state.store.search(q, lang)


@app.get("/api/v1/genera/{genus}/species")
async def species(
    request: Request,
    genus: str,
    area: Annotated[str, Query(description="as elsewhere, or HERE: what a map of the box `bbox` should show")] = "IT",
    bbox: Annotated[str | None, Query(description="west,south,east,north: count only inside this box")] = None,
    limit: Annotated[int, Query(ge=1, le=60)] = 30,
    include: Annotated[str | None, Query(description="a species to list even if it is beyond the limit")] = None,
    country: Annotated[str | None, Query(description="with area=HERE: the country that `status` is about, instead of the main one in the box")] = None,
    lang: Lang = "en",
):
    """Species of a genus in an area, commonest first, with the tile layers that draw them.

    `source` is "own" for genera in our own copy: `squares` counts squares of about 1 km where the species was found,
    `surveyed` those confirmed by an official forest inventory, `records` the other sightings.
    It is "live" for the rest: `records` are GBIF's, `inventory` the EU-Forest plots, and the two may overlap.
    `woods_ha`, where present, is the area of mapped woods with the species among the main trees, in the regions `woods_in`.
    `layers.woods` draws them; its `regions` are all those with a map of woods.

    With `area=HERE` the layers go on beyond the box, and `area` is Europe, another area with its own copy, or the world, by where the middle of the
    box is. `place` is the area that `status` and `woods_ha` are about: the country with most of the squares in the box, if there is one."""
    store, client = request.app.state.store, request.app.state.gbif
    genus, here = check_genus(store, genus), area.upper() == "HERE"
    box = parse_bbox(bbox) if bbox else None
    if here:
        if not box:
            raise HTTPException(422, "area=HERE needs a bbox")
        area = area_at((box[1] + box[3]) / 2, (box[0] + box[2]) / 2)
        if include and store.export(genus, area) and include not in store.squares(genus, area):
            area = "WORLD"   # our own copy does not have it there
    else:
        area = check_area(area)
    place = (here and country and check_area(country)) or (here and store.export(genus, area) and main_country(store.countries(genus, area, box))) or area
    answer = dict(
        genus=genus,
        area=dict(code=area, name=AREAS[area]["name"], bbox=AREAS[area]["bbox"], in_europe=AREAS[area]["region"] == "EUROPE"),
        place=dict(code=place, name=AREAS[place]["name"]),
        checklist_note=AREAS[place].get("coarse"),
    )
    if export := store.export(genus, area):
        squares = store.squares(genus, area, box)
        rows, others = await own_rows(request, place, squares, limit, lang, include)
        tiles = f"/api/v1/records/{{z}}/{{x}}/{{y}}.mvt?genus={genus}&area={area}&v={store.version}"
        return add_woods(request.app.state.woods, answer | dict(
            source="own",
            squares=sum(s[0] for s in squares.values()),
            surveyed=sum(s[1] for s in squares.values()),
            records=sum(s[2] for s in squares.values()),
            species=rows,
            others=others,
            layers=dict(squares=dict(tiles=tiles, source_layer="records"), leaves=leaf_layer(store, genus, area)),
            **with_terms(export_credit(export), *basics(area)),
            sources=f"/api/v1/genera/{genus}/sources?area={area}",
        ))

    key = await client.match(genus, "GENUS")
    if key is None:
        raise HTTPException(404, f"GBIF has no exact match for genus {genus}")
    in_area = [] if area == "WORLD" else [("continent", "EUROPE")] if area == "EUROPE" else [("country", area)]
    where = list(in_area)
    if box:
        where += [("decimalLongitude", f"{box[0]},{box[2]}"), ("decimalLatitude", f"{box[1]},{box[3]}")]
    counts, total = await client.species_counts(key, where)
    inventory = store.inventory_counts(genus, area, box)
    rows, others = await merge(request, area, counts, inventory, limit, lang, include)
    observations = credit("GBIF.org and its data publishers", gbif.search_page(key, in_area), **OBSERVATIONS)
    return add_woods(request.app.state.woods, answer | dict(
        source="live",
        gbif_key=key,
        records=total,
        inventory=sum(inventory.values()),
        species=rows,
        others=others,
        layers=dict(
            records=dict(tiles=gbif.tile_url(in_area), source_layer="occurrence"),
            inventory=dict(tiles=f"/api/v1/inventory/{{z}}/{{x}}/{{y}}.mvt?genus={genus}&area={area}", source_layer="inventory"),
        ),
        **with_terms(observations, *basics(area)),
    ))


@app.get("/api/v1/genera/{genus}/sources")
def sources(request: Request, genus: str, area: Area = "IT"):
    """Every dataset behind the observations, to credit. Only for genera in our own copy."""
    store = request.app.state.store
    genus, area = check_genus(store, genus), check_area(area)
    export = store.export(genus, area)
    if not export:
        raise HTTPException(404, f"{genus} is read live from GBIF here; see the GBIF link in `attribution`")
    return dict(export=export, datasets=store.credits(genus, area))


@app.get("/api/v1/near")
async def near(
    request: Request,
    genus: str,
    lat: Annotated[float, Query(ge=-90, le=90)],
    lon: Annotated[float, Query(ge=-180, le=180)],
    radius_km: Annotated[float, Query(gt=0, le=50)] = 5,
    area: Area = "EUROPE",
    lang: Lang = "en",
):
    """Species of a genus recorded around a point. `area` only decides the native status."""
    store, client = request.app.state.store, request.app.state.gbif
    genus, area = check_genus(store, genus), check_area(area)
    if store.export(genus, area):
        rows, others = await own_rows(request, area, store.squares_near(genus, lat, lon, radius_km, AREAS[area]["region"]), 15, lang)
        return dict(genus=genus, lat=lat, lon=lon, radius_km=radius_km, source="own", species=rows, others=others)
    key = await client.match(genus, "GENUS")
    counts, total = await client.species_counts(key, [("geoDistance", f"{lat:.3f},{lon:.3f},{radius_km:g}km")]) if key else ({}, 0)
    rows, others = await merge(request, area, counts, store.inventory_near(genus, lat, lon, radius_km), 15, lang)
    return dict(genus=genus, lat=lat, lon=lon, radius_km=radius_km, source="live", records=total, species=rows, others=others)


def country_of(code):
    """The area whose checklist has the region of this code to itself, or None."""
    return next((c for c, a in AREAS.items() if c not in ("WORLD", "EUROPE") and code in a["l3"] and not a.get("coarse")), None)


def add_from_woods(store, found, in_woods):
    """Give each tree found nearby its `woods_share`, and add those that only the maps of woods have. The maps may use another name of a species."""
    key = lambda name: (store.resolve(name) or [name])[0]
    known = {key(tree["name"]): tree for tree in found}
    for tree in found:
        tree["woods_share"] = 0
    for name, share in in_woods.items():
        if key(name) not in known:
            known[key(name)] = dict(name=name, genus=name.split()[0], squares=0, surveyed=0, records=0, countries=[], woods_share=0)
            found.append(known[key(name)])
        tree = known[key(name)]
        tree["woods_share"] = round(max(tree["woods_share"], share), 4)


def genera_of(found, records, squares, in_woods, lang):
    """The genera of the trees found nearby, the most widespread first. The status is that of its best placed species: native before introduced."""
    order, out = ["native", "introduced", "unlisted", "unknown"], []
    for genus in dict.fromkeys(tree["genus"] for tree in found):
        species = [tree for tree in found if tree["genus"] == genus]
        likely = max(records.get(genus, 0) / squares if squares else 0, in_woods.get(genus, 0), *(tree["likely"] for tree in species))
        names = dict(zip(("it", "en"), GENUS_NAMES.get(genus, (None, None))))
        out.append(dict(name=genus, common_name=names.get(lang), species=len(species), likely=round(likely, 4),
                        status=min((tree["status"] or "unknown" for tree in species), key=order.index)))
    return sorted(out, key=lambda g: (-g["likely"], g["name"]))


def around(store, woods, lat, lon, radius_km=None):
    """(species, squares, country, genera, km) from store.trees_near, within the distance asked for or the smallest with enough trees."""
    for km in [radius_km] if radius_km else RADII:
        found, squares, countries, genera = store.trees_near(lat, lon, km)
        if len(found) >= ENOUGH_SPECIES and found[0]["squares"] >= ENOUGH_SQUARES:
            break
        if not squares and max(woods.around(lat, lon, km)[0].values(), default=0) >= ENOUGH_WOODS:
            break
    country = countries.most_common(1)[0][0] if countries else None
    if not country and (code := region_at(lon, lat)):
        country = country_of(code)
    return found, squares, country, genera, km


@app.get("/api/v1/trees")
def trees(
    request: Request,
    lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
    lon: Annotated[float | None, Query(ge=-180, le=180)] = None,
    radius_km: Annotated[float | None, Query(ge=1, le=20, description="leave out to widen the search until enough is found")] = None,
    bbox: Annotated[str | None, Query(description="west,south,east,north: the trees in this box, instead of around a point")] = None,
    country: Annotated[str | None, Query(description="with bbox: the country that `status` is about, instead of the main one in the box")] = None,
    lang: Lang = "en",
):
    """Every tree species around a point or in a box, of any genus, the most widespread first: from our own copy of the records and the maps of woods.

    Squares are of about 1 km around a point and in a small box, and up to 32 km in a large one: see `square_km`. In a box, `surveyed` and `records` are not counted.

    `share` is the part of the squares (about 1 km, with any tree on record) where the species was found, and `woods_share` the part of the area
    in woods that name it as a main tree. `likely`, the larger of the two, tells common from rare nearby, but it depends on where people
    looked: it is not the chance of meeting the tree. `genera` has the same for each genus.
    `wood` is the mapped wood the point itself is in, with the main trees its forest type states, or null."""
    store = request.app.state.store
    if not store.records_uri:
        raise HTTPException(503, "This needs our own copy of the records: see import_gbif in the README")
    woods, box = request.app.state.woods, parse_bbox(bbox) if bbox else None
    if not box and (lat is None or lon is None):
        raise HTTPException(422, "Give lat and lon, or bbox")
    if box:
        if (box[2] - box[0]) * (box[3] - box[1]) > WIDEST_VIEW:
            raise HTTPException(422, "The box is too large: zoom in")
        lat, lon = (box[1] + box[3]) / 2, (box[0] + box[2]) / 2
        step, found, squares, countries, genera = store.trees_in(*box)
        chosen, country = country and check_area(country), main_country(countries)
        extent = dict(bbox=box, square_km=step)
        in_woods, genera_in_woods, maps = woods.across(*box)
        if not countries and (code := region_at(lon, lat)):
            country = country_of(code)
        country = chosen or country
    else:
        found, squares, country, genera, km = around(store, woods, lat, lon, radius_km)
        extent = dict(radius_km=km, square_km=1)
        in_woods, genera_in_woods, maps = woods.around(lat, lon, km)
    area = country if country in AREAS else "EUROPE"
    add_from_woods(store, found, in_woods)
    common = store.common_names([t["name"] for t in found], lang)
    for tree in found:
        accepted = store.resolve(tree["name"])
        tree |= dict(
            share=round(tree["squares"] / squares, 4) if squares else 0,
            likely=round(max(tree["squares"] / squares if squares else 0, tree["woods_share"]), 4),
            common_name=common.get(tree["name"]),
            accepted_name=accepted[1] if accepted else None,
            status=store.status(accepted[0], area) if accepted else "unknown",
        )
    found.sort(key=lambda t: -t["likely"])   # stable: equals stay in the order of the records
    credits = [export_credit(e) for e in store.exports()]
    wood = None if box else woods.at(lat, lon)
    wood_credits = [wood_credit(w["credit"], w["url"], w["region"]) for w in {w["region"]: w for w in [*maps, *([wood] if wood else [])]}.values()]
    if wood:
        del wood["url"]
    return dict(lat=lat, lon=lon, **extent, area=dict(code=area, name=AREAS[area]["name"]), checklist_note=AREAS[area].get("coarse"),
                squares=squares, species=found, genera=genera_of(found, genera, squares, genera_in_woods, lang), covers=store.covers(), wood=wood, layers=dict(leaves=leaf_layer(store)), **with_terms(*credits, *basics(area), *wood_credits))


@app.get("/api/v1/species/profile")
def species_profile(
    request: Request,
    name: Annotated[str, Query(min_length=1, max_length=100)],
    area: Area = "IT",
):
    """Checklist, native range and mapped woods for a species or an unambiguous synonym."""
    store = request.app.state.store
    area = check_area(area)
    found = store.resolve(name.strip())
    if not found or not found[2]:
        raise HTTPException(404, "No checklist profile for this tree species.")

    species_id, accepted, _ = found
    genus, family, lifeform = store.rows(
        "SELECT genus, family, lifeform FROM species WHERE id = ?", (species_id,)
    )[0]
    synonyms = [alias for alias in store.synonyms(species_id) if alias != accepted]
    introduced = [code for code, in store.rows(
        "SELECT DISTINCT area FROM range WHERE species_id = ? AND introduced = 1 ORDER BY area",
        (species_id,),
    )]
    common_names = {}
    if store.records_uri:
        for lang in gbif.LANGUAGES:
            local = store.common_names([accepted, name], lang)
            if label := local.get(accepted) or local.get(name):
                common_names[lang] = label

    sources = [CHECKLIST]
    mapped_woods = None
    woods = request.app.state.woods
    if found_woods := woods.of(accepted, area) or (woods.of(name, area) if name != accepted else None):
        hectares, maps = found_woods
        mapped_woods = dict(hectares=hectares, regions=[s["region"] for s in maps])
        sources.extend(wood_credit(s["credit"], s["url"], s["region"]) for s in maps)

    return dict(name=accepted, requested_name=name, genus=genus, family=family, lifeform=lifeform,
                synonyms=synonyms, common_names=common_names,
                area=dict(code=area, name=AREAS[area]["name"]), status=store.status(species_id, area),
                native_in=region_names(store.native_in(species_id)), introduced_in=region_names(introduced),
                mapped_woods=mapped_woods,
                **with_terms(*sources))


@app.get("/api/v1/species/nearest")
def nearest_species(
    request: Request,
    name: Annotated[str, Query(min_length=1, max_length=100)],
    lat: Annotated[float, Query(ge=-90, le=90)],
    lon: Annotated[float, Query(ge=-180, le=180)],
    radius_km: Annotated[int, Query(ge=1, le=250)] = 100,
    limit: Annotated[int, Query(ge=1, le=10)] = 5,
):
    """Nearest squares in the local occurrence and inventory database, within the requested radius."""
    store = request.app.state.store
    if not store.records_uri:
        raise HTTPException(503, "This requires a local copy of occurrence records.")
    if not (name := " ".join(name.split())):
        raise HTTPException(422, "A species name is required.")
    return dict(radius_km=radius_km, squares=store.nearest_squares(name, lat, lon, radius_km, limit))


@app.get("/api/v1/tree")
async def tree(
    request: Request,
    name: Annotated[str, Query(max_length=100, description="a species as the other answers name it")],
    lat: Annotated[float, Query(ge=-90, le=90)],
    lon: Annotated[float, Query(ge=-180, le=180)],
):
    """One tree species: its names, family and form, the parts of the world where it is native (`native_in`), how many 1 km squares of our own
    copy have it in Europe (`europe`) and in each country (`countries`), and in `here` its records in the square around the point, or null. `status` is for `area`:
    the country of that square or, without records there, the checklist's region at the point."""
    store = request.app.state.store
    if not store.records_uri:
        raise HTTPException(503, "This needs our own copy of the records: see import_gbif in the README")
    found = store.tree(name, lat, lon)
    if not found:
        raise HTTPException(404, f"No records of {name!r}")
    if not found["common_names"]:
        client = request.app.state.gbif
        try:
            key = await client.match(name, "SPECIES")
            found["common_names"] = await client.common_names(key) if key else {}
        except gbif.GbifError:
            pass
    accepted = store.resolve(name)
    if not found["here"] and (code := region_at(lon, lat)):
        country = country_of(code)
        return found | dict(status=store.status_there(accepted[0], [code]) if accepted else "unknown",
                            area=dict(code=country, name=regions()[code]["name"]), checklist_note=None)
    area = found["here"]["country"] if found["here"] and found["here"]["country"] in AREAS else "EUROPE"
    return found | dict(status=store.status_in(name, area), area=dict(code=area, name=AREAS[area]["name"]), checklist_note=AREAS[area].get("coarse"))


@app.get("/api/v1/genera/{genus}/relatives")
async def relatives(
    request: Request,
    genus: str,
    of: Annotated[str | None, Query(max_length=100, description="a species to leave out")] = None,
    limit: Annotated[int, Query(ge=1, le=40)] = 20,
    lang: Lang = "en",
):
    """The tree species of a genus in the whole world, most recorded first, with the regions where each is native."""
    store, client = request.app.state.store, request.app.state.gbif
    genus = check_genus(store, genus)
    key = await client.match(genus, "GENUS")
    counts, _ = await client.species_counts(key, []) if key else ({}, 0)
    keys = sorted(counts, key=counts.get, reverse=True)[:2 * limit]   # some are shrubs, or second names of others
    left_out, out = store.resolve(of) if of else None, []
    seen = {left_out[0]} if left_out else set()
    for key, name in zip(keys, await asyncio.gather(*map(client.name, keys))):
        found = store.resolve(name)
        if found and found[2] and found[0] not in seen and len(out) < limit:
            seen.add(found[0])
            out.append(dict(name=name, records=counts[key], native_in=region_names(store.native_in(found[0])), key=key))
    for row, common in zip(out, await asyncio.gather(*(client.common_name(r.pop("key"), lang) for r in out))):
        row["common_name"] = common
    return dict(genus=genus, species=out)


@app.get("/api/v1/similar")
def similar_trees(
    request: Request,
    name: Annotated[str, Query(max_length=100, description="a species as the other answers name it")],
    lat: Annotated[float, Query(ge=-90, le=90)],
    lon: Annotated[float, Query(ge=-180, le=180)],
    lang: Lang = "en",
):
    """How to tell a species from similar ones, those that occur around the point first.

    `others` are the species easily confused with it, and the rest of its genus around there. `where` says how relevant each is: "near", on record
    within 20 km (in so many `squares`); "planted", introduced or not listed in the country, but on record in it, so possible in parks and gardens; "country", native and on record in it,
    but not near; "elsewhere". Where we have no copy of the records (`recorded` is false), native trees count as "near" and introduced ones as "planted". `differences` are [part, how the species is, how the other is], or null where nothing singles the two out: compare their
    descriptions: `shape`, `edge`, `stalk` and `detail` of the leaf, `fruit`, `flower`, `bark`. `checked` tells whether a source was read for a description.
    `keys` lead to a name by questions with two answers, {choices: [{part, text, next}]} until {species: [...]}: `near` among the species of the genus around there, `planted` also
    among those that may be planted. Null where there is nothing to choose. `undescribed` are trees of the genus near there that we cannot describe."""
    store = request.app.state.store
    known = store.resolve(name)
    name = known[1] if known else name
    genus, region = name.partition(" ")[0], area_at(lat, lon)
    recorded = region != "WORLD" and store.export(genus, region) is not None
    code = region_at(lon, lat)
    country = (recorded and store.country_at(lat, lon)) or (country_of(code) if code else None)
    country = country if country in AREAS else None
    file, pairs = similar.genus_file(genus) or {}, similar.pairs(name)
    if not pairs and name not in file.get("species", {}):
        raise HTTPException(404, f"No description of {name} yet")
    near, there = {}, {}
    for g in {genus, *(other.partition(" ")[0] for other in pairs)}:
        if recorded and store.export(g, region):
            for found, rows in ((near, store.squares_near(g, lat, lon, LOOK_AROUND, region)), (there, store.squares(g, country) if country else {})):
                for used, (squares, *_) in rows.items():
                    accepted = store.resolve(used)
                    key = accepted[1] if accepted else used
                    found[key] = found.get(key, 0) + squares

    def about(other):
        described = (similar.genus_file(other.partition(" ")[0]) or {}).get("species", {}).get(other)
        accepted = store.resolve(other)
        if recorded or not code:
            status = store.status(accepted[0], country or "EUROPE") if accepted else "unknown"
        else:
            status = store.status_there(accepted[0], [code]) if accepted else "unknown"
        where = {"native": "near", "introduced": "planted"}.get(status, "elsewhere") if not recorded else "near" if near.get(other) else "elsewhere" if not there.get(other) else "country" if status == "native" else "planted"
        return dict(name=other, status=status, where=where, squares=near.get(other, 0), checked=bool(described and described["from"]),
                    **{part: described.get(part) if described else None for part in (*similar.MAIN, "other")})

    rows = {other: about(other) for other in {*pairs, *file.get("species", {})} if other != name}
    others = [row | dict(differences=pairs.get(other)) for other, row in rows.items() if other in pairs or row["where"] == "near"]
    order, rank = ["near", "planted", "country", "elsewhere"], {other: i for i, other in enumerate(pairs)}
    others.sort(key=lambda r: (r["name"] not in pairs, order.index(r["where"]), rank.get(r["name"], 0), -r["squares"], r["name"]))
    common = store.common_names([name, *(r["name"] for r in others)], lang)
    for row in others:
        row["common_name"] = common.get(row["name"])
    keys = {}
    for kind, wheres in (("near", ["near"]), ("planted", ["near", "planted"])):
        wanted = {name, *(other for other, row in rows.items() if row["where"] in wheres)}
        path = similar.prune(file["key"], wanted) if file.get("key") else None
        keys[kind] = path if path and "choices" in path else None
    sources = [s for g in dict.fromkeys([genus, *(r["name"].partition(" ")[0] for r in others)]) for s in (similar.genus_file(g) or {}).get("sources", [])]
    return dict(name=name, genus=genus, place=regions()[code]["name"] if code and not recorded else AREAS[country or "EUROPE"]["name"], recorded=recorded, radius_km=LOOK_AROUND, note=file.get("note"),
                this=about(name) | dict(common_name=common.get(name)), others=others, keys=keys,
                undescribed=sorted(n for n in near if n.startswith(genus + " ") and n != name and n not in rows), sources=list({s["url"]: s for s in sources}.values()))


@app.get("/api/v1/pictures")
async def pictures(
    request: Request,
    name: Annotated[str, Query(max_length=100, description="a species")],
    limit: Annotated[int, Query(ge=1, le=24)] = 12,
):
    """Photos of a species from GBIF's records, only under CC0 and CC BY: show `creator` and `licence` with each. `small` and `large` are copies that GBIF
    keeps, `page` the record, `gallery` all photos on GBIF's site, of any licence."""
    client = request.app.state.gbif
    key = await client.match(name, "SPECIES")
    catalogue = await client.catalogue_key(name)
    return dict(name=name, pictures=await client.pictures(key, limit) if key else [],
                gallery=f"https://www.gbif.org/occurrence/search?view=GALLERY&taxonKey={catalogue}" if catalogue else None)


@app.get("/api/v1/densest")
async def where_densest(request: Request, name: Annotated[str, Query(max_length=100, description="a species")]):
    """The place in the world with most records of a species in and around it, within its native range if it has any there.

    Records tell where people looked as much as where trees grow. `region` names the place, `records` counts the whole world, and `area` is
    the smallest of our areas (EUROPE, a country elsewhere, or WORLD) whose map shows the place."""
    store, client = request.app.state.store, request.app.state.gbif
    key, known = await client.match(name, "SPECIES"), store.resolve(name)
    found = key and await densest(client, key, store.native_in(known[0]) if known else [])
    if not found:
        raise HTTPException(404, f"No open records of {name}")
    code, genus = region_at(*found["at"]), name.partition(" ")[0]
    area = next((a for a in ("EUROPE", *ELSEWHERE) if code in AREAS[a]["l3"]), "WORLD")
    if store.export(genus, area) and name not in store.squares(genus, area):
        area = "WORLD"
    return dict(name=name, genus=genus, region=regions()[code]["name"] if code else None, area=dict(code=area, name=AREAS[area]["name"])) | found


def tile(request, draw, z, x, y, genus, area):
    if not (0 <= z <= 14 and 0 <= x < 2**z and 0 <= y < 2**z):
        raise HTTPException(404, "No such tile")
    store = request.app.state.store
    data = getattr(store, draw)(check_genus(store, genus), check_area(area), z, x, y)
    return Response(data, 200 if data else 204, media_type="application/vnd.mapbox-vector-tile",
                    headers={"Cache-Control": "public, max-age=86400"})


@app.get("/api/v1/inventory/{z}/{x}/{y}.mvt")
def inventory_tile(request: Request, z: int, x: int, y: int, genus: str, area: Area = "EUROPE"):
    """EU-Forest plots as a Mapbox vector tile: layer `inventory`, property `species`."""
    return tile(request, "inventory_tile", z, x, y, genus, area)


@app.get("/api/v1/records/{z}/{x}/{y}.mvt")
def records_tile(request: Request, z: int, x: int, y: int, genus: str, area: Area = "EUROPE"):
    """Our own copy: layer `records`, properties `species`, `kind` (survey, sighting, both) and `total` sightings."""
    if not request.app.state.store.export(genus, area):
        raise HTTPException(404, f"{genus} is not in our own copy for {area}")
    return tile(request, "records_tile", z, x, y, genus, area)


@app.get("/api/v1/leaves/{z}/{x}/{y}.mvt")
def leaves_tile(request: Request, z: int, x: int, y: int, genus: str | None = None, area: Area = "EUROPE"):
    """Our own copy, one point per species and neighbourhood, for drawing leaves: every tree, or one genus.

    Layer `leaves`, properties `species`, `leaf` (a shape in /leaves.json), `status` and `size`, in pixels where a tile is 512 pixels
    wide: the more of the squares around have the species, the larger. `room` is the size it can be drawn at without touching another
    at this `zoom`.
    The point is only somewhere within such a square.
    From zoom 5, or 8 for one genus. Before zoom 10 the squares are of 2 km and more, from wide.sqlite; without that file leaves start at 10."""
    if not (0 <= z <= 14 and 0 <= x < 2**z and 0 <= y < 2**z):
        raise HTTPException(404, "No such tile")
    store = request.app.state.store
    if not store.records_uri:
        raise HTTPException(404, "There is no own copy of the records")
    data = store.leaves_tile(z, x, y, check_genus(store, genus) if genus else None, check_area(area))
    return Response(data, 200 if data else 204, media_type="application/vnd.mapbox-vector-tile", headers={"Cache-Control": "public, max-age=86400"})


class WebFiles(StaticFiles):
    """Makes browsers ask every time whether a file has changed. Otherwise they may run an old script on a new page."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


@app.get("/api/v1/forests")
def forest_maps(request: Request):
    """Coverage and the outline layer for Forest mode."""
    woods = request.app.state.woods
    sources = woods.sources().values()
    credits = [wood_credit(s["credit"], s["url"], s["region"]) for s in sources]
    layer = dict(tiles=f"/api/v1/forests/tiles/{{z}}/{{x}}/{{y}}.mvt?v={woods.version}",
                 minzoom=FOREST_LEVELS[0], maxzoom=FOREST_LEVELS[-1]) if sources else None
    return dict(layer=layer, regions=woods.regions("WORLD"), **with_terms(*credits))


@app.get("/api/v1/forests/at")
def forest_at(request: Request, lat: Annotated[float, Query(ge=-90, le=90)], lon: Annotated[float, Query(ge=-180, le=180)]):
    """Forest mapped at this location, if any."""
    return request.app.state.woods.forest_at(lat, lon)


@app.get("/api/v1/forests/{wood}")
def forest(request: Request, wood: int):
    """Details of a polygon from the forest outline layer."""
    found = request.app.state.woods.forest(wood)
    if found is None:
        raise HTTPException(404, "Forest not found")
    return found


@app.get("/api/v1/forests/tiles/{z}/{x}/{y}.mvt")
def forest_tile(request: Request, z: int, x: int, y: int):
    """Outlines of all mapped woods at zooms 10–13."""
    woods = request.app.state.woods
    if not (z in FOREST_LEVELS and 0 <= x < 2**z and 0 <= y < 2**z) or not woods.version:
        raise HTTPException(404, "No such tile")
    data = woods.forest_tile(z, x, y)
    return Response(data, 200 if data else 204, media_type="application/vnd.mapbox-vector-tile",
                    headers={"Cache-Control": "public, max-age=86400"})


@app.get("/api/v1/woods/{z}/{x}/{y}.mvt")
def woods_tile(request: Request, z: int, x: int, y: int, species: str):
    """Outlines of the woods that have the species among their main trees: layer `woods`, property `type`. Zooms 7 to 13."""
    woods = request.app.state.woods
    if not (0 <= z <= 14 and 0 <= x < 2**z and 0 <= y < 2**z) or not woods.version:
        raise HTTPException(404, "No such tile")
    data = woods.tile(species, z, x, y)
    return Response(data, 200 if data else 204, media_type="application/vnd.mapbox-vector-tile",
                    headers={"Cache-Control": "public, max-age=86400"})


app.mount("/", WebFiles(directory=WEB, html=True), name="web")
