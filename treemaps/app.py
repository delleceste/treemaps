"""HTTP service: JSON API, inventory vector tiles, and the web app that uses them.

Run:  .venv/bin/uvicorn treemaps.app:app --port 8000      (API docs at /docs)
"""

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import gbif
from .areas import AREAS
from .build_data import DATA
from .store import Store

WEB = Path(__file__).resolve().parent.parent / "web"
ATTRIBUTION = [
    dict(name="EU-Forest, Mauri et al. 2017 (CC0)", url="https://doi.org/10.1038/sdata.2016.123", what="forest inventory plots"),
    dict(name="WCVP v16, Royal Botanic Gardens, Kew (CC BY)", url="https://doi.org/10.34885/egs6-cp24", what="native ranges and names"),
]

Area = Annotated[str, Query(description="EUROPE or an ISO country code, see /api/v1/areas")]
Lang = Literal["it", "en", "de", "fr", "es"]


@asynccontextmanager
async def lifespan(app):
    app.state.store = Store(DATA / "trees.sqlite")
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


async def merge(request, genus, area, counts, inventory, limit, lang):
    """One row per species, joining GBIF counts, inventory counts and the WCVP checklist."""
    store, client = request.app.state.store, request.app.state.gbif
    keys = sorted(counts, key=counts.get, reverse=True)[:limit]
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

    async def common(row):
        return await client.common_name(row["gbif_keys"][0], lang) if row["gbif_keys"] else None

    out = sorted(rows.values(), key=lambda r: (-r["records"] - r["inventory"], r["name"]))
    for row, common_name in zip(out, await asyncio.gather(*map(common, out))):
        found = store.resolve(row["name"])
        row["common_name"] = common_name
        row["accepted_name"] = found[1] if found else None
        row["is_tree"] = bool(found[2]) if found else None
        row["status"] = store.status(found[0], area) if found else "unknown"
    shown = {key for r in out for key in r["gbif_keys"]}
    rest = [n for k, n in counts.items() if k not in shown]
    return out, dict(species=len(rest), records=sum(rest))


@app.get("/api/v1/health")
def health(request: Request):
    return dict(ok=True, inventory_records=request.app.state.store.rows("SELECT count(*) FROM inventory")[0][0])


@app.get("/api/v1/areas")
def areas():
    """Areas that can be queried, with the bounding box to frame them."""
    return [dict(code=c, name=a["name"], bbox=a["bbox"], has_inventory=c == "EUROPE" or bool(a["inv"])) for c, a in AREAS.items()]


@app.get("/api/v1/genera")
def genera(request: Request, area: Area = "IT"):
    """Tree genera listed in an area, with the number of tree species of each."""
    return request.app.state.store.genera(check_area(area))


@app.get("/api/v1/genera/{genus}/species")
async def species(
    request: Request,
    genus: str,
    area: Area = "IT",
    bbox: Annotated[str | None, Query(description="west,south,east,north: count only inside this box")] = None,
    limit: Annotated[int, Query(ge=1, le=60)] = 30,
    lang: Lang = "en",
):
    """Species of a genus in an area, most recorded first, with the tile layers that draw them."""
    store, client = request.app.state.store, request.app.state.gbif
    genus, area = check_genus(store, genus), check_area(area)
    box = parse_bbox(bbox) if bbox else None
    key = await client.match(genus, "GENUS")
    if key is None:
        raise HTTPException(404, f"GBIF has no exact match for genus {genus}")
    in_area = [("continent", "EUROPE")] if area == "EUROPE" else [("country", area)]
    where = list(in_area)
    if box:
        where += [("decimalLongitude", f"{box[0]},{box[2]}"), ("decimalLatitude", f"{box[1]},{box[3]}")]
    counts, total = await client.species_counts(key, where)
    inventory = store.inventory_counts(genus, area, box)
    rows, others = await merge(request, genus, area, counts, inventory, limit, lang)
    return dict(
        genus=genus,
        gbif_key=key,
        area=dict(code=area, name=AREAS[area]["name"], bbox=AREAS[area]["bbox"]),
        records=total,
        inventory=sum(inventory.values()),
        species=rows,
        others=others,
        checklist_note=AREAS[area].get("coarse"),
        layers=dict(
            records=dict(tiles=gbif.tile_url(in_area), source_layer="occurrence"),
            inventory=dict(tiles=f"/api/v1/inventory/{{z}}/{{x}}/{{y}}.mvt?genus={genus}&area={area}", source_layer="inventory"),
        ),
        attribution=[
            dict(name="GBIF.org and its data publishers (CC0, CC BY)", url=gbif.search_page(key, in_area), what="occurrence records"),
            *ATTRIBUTION,
        ],
    )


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
    key = await client.match(genus, "GENUS")
    counts, total = await client.species_counts(key, [("geoDistance", f"{lat:.3f},{lon:.3f},{radius_km:g}km")]) if key else ({}, 0)
    rows, others = await merge(request, genus, area, counts, store.inventory_near(genus, lat, lon, radius_km), 15, lang)
    return dict(genus=genus, lat=lat, lon=lon, radius_km=radius_km, records=total, species=rows, others=others)


@app.get("/api/v1/inventory/{z}/{x}/{y}.mvt")
def inventory_tile(request: Request, z: int, x: int, y: int, genus: str, area: Area = "EUROPE"):
    """EU-Forest plots as a Mapbox vector tile: layer `inventory`, property `species`."""
    if not (0 <= z <= 14 and 0 <= x < 2**z and 0 <= y < 2**z):
        raise HTTPException(404, "No such tile")
    store = request.app.state.store
    data = store.inventory_tile(check_genus(store, genus), check_area(area), z, x, y)
    return Response(data, 200 if data else 204, media_type="application/vnd.mapbox-vector-tile",
                    headers={"Cache-Control": "public, max-age=86400"})


app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
