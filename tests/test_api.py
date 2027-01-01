import asyncio
import base64
import dataclasses
import io
import json
import math
import os
import random
import re
import sqlite3
import shutil
import struct
import subprocess
import zipfile
from email import policy
from email.parser import BytesParser
from functools import partial

import httpx
import mapbox_vector_tile
import pytest
from fastapi.testclient import TestClient

from treemaps import app as service
from treemaps import areas as areas_of_the_world
from treemaps import build_data, data_sources, export_query, gbif, import_gbif, import_woods, leaf_shapes, leaves, licences, mvt, raster_woods, regions, scatter, similar, surveys, wide, woods_sources
from treemaps import woods as woods_store

NAMES = {1: "Quercus ilex", 2: "Quercus conferta", 3: "Quercus libani", 4: "Quercus trojana", 5: "Quercus ilex"}
COUNTS = {1: 100, 2: 50, 3: 5, 4: 2, 5: 1}  # 5 is a doubtful homonym of 1


def build_db(path):
    db = sqlite3.connect(path)
    db.executescript(build_data.SCHEMA + build_data.INDEXES)
    species = [(10, "Quercus ilex"), (20, "Quercus frainetto"), (30, "Quercus libani"), (40, "Quercus trojana"), (50, "Quercus × hispanica")]
    db.executemany("INSERT INTO species VALUES(?, 'Quercus', ?, 'Fagaceae', 'tree', 1)", species)
    db.executemany("INSERT INTO names VALUES(?, ?, 1)", [(n, i) for i, n in species])
    db.executemany("INSERT INTO names VALUES(?, ?, 0)", [("Quercus conferta", 20), ("Quercus dubia", 10), ("Quercus dubia", 20)])
    db.executemany("INSERT INTO range VALUES(?, ?, ?)", [(10, "ITA", 0), (20, "ITA", 0), (30, "TUR", 0), (40, "SIC", 1)])
    plots = [("Quercus ilex", "Italy", 11.0, 43.0), ("Quercus ilex", "Italy", 13.78, 45.65), ("Quercus frainetto", "Italy", 11.0, 43.0),
             ("Quercus trojana", "Italy", 17.0, 40.8), ("Quercus ilex", "Spain", -4.0, 40.0)]
    db.executemany("INSERT INTO inventory VALUES('Quercus',?,?,?,?,?,?)", [(*p, *build_data.mercator(p[2], p[3])) for p in plots])
    db.commit()
    db.close()


class FakeGbif:
    """Answers like api.gbif.org for the handful of taxa above, and records the requests."""

    def __init__(self):
        self.requests, self.fail_with = [], []

    def __call__(self, request):
        self.requests.append(request)
        if self.fail_with:
            return httpx.Response(self.fail_with.pop(0), headers={"retry-after": "0"})
        path, q = request.url.path.removeprefix("/v1/"), request.url.params
        if path == "species/match":
            if q["name"] == "Quercus":
                return httpx.Response(200, json=dict(matchType="EXACT", rank="GENUS", genusKey=99, usageKey=99))
            key = next((k for k, n in NAMES.items() if n == q["name"]), None)
            return httpx.Response(200, json=dict(matchType="EXACT", rank="SPECIES", speciesKey=key) if key else dict(matchType="NONE"))
        if path == "occurrence/search":
            counts = [dict(name=str(k), count=n) for k, n in COUNTS.items()]
            return httpx.Response(200, json=dict(count=160, facets=[dict(field="SPECIES_KEY", counts=counts)]))
        if path.endswith("/vernacularNames"):
            names = [dict(vernacularName=n, language="ita", source="TAXREF") for n in ("Elce", "Leccio", "leccio")]
            names += [dict(vernacularName="sughera", language="ita", source=s) for s in ("Checklist of Vermont Species", "a new one", None, "a new one")] if names else [] if path == "species/1/vernacularNames" else []
            return httpx.Response(200, json=dict(results=names))
        return httpx.Response(200, json=dict(canonicalName=NAMES[int(path.split("/")[1])]))


@pytest.fixture
def fake():
    return FakeGbif()


@pytest.fixture
def client(tmp_path, monkeypatch, fake):
    build_db(tmp_path / "trees.sqlite")
    monkeypatch.setattr(service, "DATA", tmp_path)
    monkeypatch.setattr(service.gbif, "Gbif", partial(gbif.Gbif, transport=httpx.MockTransport(fake)))
    with TestClient(service.app) as c:
        yield c


def test_identify_photo(client, monkeypatch):
    photo = b"\xff\xd8\xfftest"
    url = "/api/v1/identify?lang=it"
    headers = {"Content-Type": "image/jpeg"}
    monkeypatch.delenv("PLANTNET_API_KEY", raising=False)
    assert client.post(url, content=photo, headers=headers).status_code == 503
    monkeypatch.setenv("PLANTNET_API_KEY", "test-key")
    assert client.post(url, content=b"invalid", headers=headers).status_code == 400
    assert client.post(url, content=photo).status_code == 415

    def plantnet(request):
        assert request.url.host == "my-api.plantnet.org"
        assert request.url.params["lang"] == "it"
        assert request.url.params["api-key"] == "test-key"
        assert photo in request.content
        species = dict(scientificNameWithoutAuthor="Quercus ilex", commonNames=["Leccio"])
        return httpx.Response(200, json={"results": [dict(species=species, score=0.85)]})

    monkeypatch.setattr(httpx, "AsyncClient", partial(httpx.AsyncClient, transport=httpx.MockTransport(plantnet)))
    assert client.post(url, content=photo, headers=headers).json() == [
        dict(name="Quercus ilex", common_names=["Leccio"], score=0.85)
    ]


def test_identify_multiple_photos_sends_one_request(client, monkeypatch):
    photos = [b"\xff\xd8\xffleaf", b"\xff\xd8\xffbark"]
    encoded = [base64.b64encode(photo).decode() for photo in photos]
    monkeypatch.setenv("PLANTNET_API_KEY", "test-key")
    requests = []

    def plantnet(request):
        requests.append(request)
        return httpx.Response(200, json={"results": [
            {"species": {"scientificNameWithoutAuthor": "Quercus ilex"}, "score": 0.9}
        ]})

    monkeypatch.setattr(httpx, "AsyncClient", partial(httpx.AsyncClient, transport=httpx.MockTransport(plantnet)))
    url = "/api/v1/identify"
    assert client.post(url, json=encoded + ["bad"]).status_code == 400
    assert client.post(url, json=encoded * 3).status_code == 400
    assert client.post(url, json=encoded).json() == [{"name": "Quercus ilex", "common_names": [], "score": 0.9}]
    assert len(requests) == 1
    request = requests[0]
    content_type = request.headers["Content-Type"]
    parts = BytesParser(policy=policy.default).parsebytes(
        f"Content-Type: {content_type}\r\n\r\n".encode() + request.content
    ).iter_parts()
    assert [(part.get_param("name", header="content-disposition"), part.get_payload(decode=True)) for part in parts] == [
        ("organs", b"auto"), ("organs", b"auto"), ("images", photos[0]), ("images", photos[1]),
    ]


def test_search_matches_scientific_synonyms_without_records(client):
    reply = client.get("/api/v1/search", params={"q": "QUERCUS  conferta"})
    assert reply.json() == [{"name": "Quercus frainetto", "genus": "Quercus", "common_name": None}]


@pytest.mark.parametrize(("query", "name"), [
    ("frainetto quercus", "Quercus frainetto"),
    ("querucs ilex", "Quercus ilex"),
    ("quercus × hispanica", "Quercus × hispanica"),
])
def test_search_matches_tokens_typos_and_hybrids(client, query, name):
    rows = client.get("/api/v1/search", params={"q": query}).json()
    assert [row["name"] for row in rows] == [name]


def test_search_matches_family(client):
    rows = client.get("/api/v1/search", params={"q": "Fagaceae"}).json()
    assert len(rows) == 5
    assert {row["genus"] for row in rows} == {"Quercus"}


def species(client, **params):
    r = client.get("/api/v1/genera/quercus/species", params=dict(area="IT", lang="it") | params)
    assert r.status_code == 200, r.text
    return r.json(), {s["name"]: s for s in r.json()["species"]}


def test_joins_gbif_inventory_and_checklist(client):
    data, rows = species(client)
    assert list(rows) == ["Quercus ilex", "Quercus conferta", "Quercus libani", "Quercus trojana"]
    assert (rows["Quercus ilex"]["records"], rows["Quercus ilex"]["inventory"]) == (101, 2)
    assert rows["Quercus ilex"]["gbif_keys"] == [1, 5]
    assert rows["Quercus ilex"]["common_name"] == "leccio"
    # GBIF's Q. conferta and the inventory's Q. frainetto are one species
    assert rows["Quercus conferta"]["accepted_name"] == "Quercus frainetto"
    assert rows["Quercus conferta"]["inventory_names"] == ["Quercus frainetto"]
    assert {n: r["status"] for n, r in rows.items()} == {
        "Quercus ilex": "native", "Quercus conferta": "native", "Quercus libani": "unlisted", "Quercus trojana": "introduced"}
    assert data["inventory"] == 4


def test_inventory_species_below_the_limit_keep_their_gbif_count(client):
    data, rows = species(client, limit=1)
    assert set(rows) == {"Quercus ilex", "Quercus trojana", "Quercus frainetto"}
    assert (rows["Quercus trojana"]["records"], rows["Quercus trojana"]["inventory"]) == (2, 1)
    assert sum(r["records"] for r in rows.values()) + data["others"]["records"] == sum(COUNTS.values())


def test_bbox_limits_both_sources(client, fake):
    data, rows = species(client, bbox="13,45,14,46")
    assert data["inventory"] == 1
    search = next(r for r in fake.requests if r.url.path.endswith("occurrence/search"))
    assert search.url.params["decimalLatitude"] == "45.0,46.0"
    assert search.url.params["country"] == "IT"


@pytest.mark.parametrize("bbox", ["1,2,3", "a,b,c,d", "14,45,13,46", "nan,45,14,46", "0,-91,1,0"])
def test_bad_bbox(client, bbox):
    assert client.get("/api/v1/genera/Quercus/species", params=dict(bbox=bbox)).status_code == 422


def test_unknown_genus_and_area(client):
    assert client.get("/api/v1/genera/Nonsense/species").status_code == 404
    assert client.get("/api/v1/genera/Quercus/species", params=dict(area="XX")).status_code == 404


def test_near_uses_true_distance(client):
    near = client.get("/api/v1/near", params=dict(genus="Quercus", lat=45.65, lon=13.80, radius_km=3)).json()
    assert {s["name"]: s["inventory"] for s in near["species"]}["Quercus ilex"] == 1
    far = client.get("/api/v1/near", params=dict(genus="Quercus", lat=45.65, lon=13.80, radius_km=1)).json()
    assert {s["name"]: s["inventory"] for s in far["species"]}["Quercus ilex"] == 0


def test_tile_places_points_and_filters_by_country(client):
    url = "/api/v1/inventory/5/16/11.mvt"
    r = client.get(url, params=dict(genus="Quercus", area="IT"))
    layer = mapbox_vector_tile.decode(r.content, default_options=dict(y_coord_down=True))["inventory"]
    points = {f["properties"]["species"]: f["geometry"]["coordinates"] for f in layer["features"]}
    mx, my = build_data.mercator(11.0, 43.0)
    x, y = points["Quercus frainetto"] if isinstance(points["Quercus frainetto"][0], int) else points["Quercus frainetto"][0]
    assert abs(x - (mx * 32 - 16) * 4096) <= 16 and abs(y - (my * 32 - 11) * 4096) <= 16
    assert client.get(url, params=dict(genus="Quercus", area="ES")).status_code == 204
    assert client.get("/api/v1/inventory/2/9/0.mvt", params=dict(genus="Quercus")).status_code == 404


def test_counts_and_map_use_only_open_licences(client, fake):
    data, _ = species(client)
    client.get("/api/v1/near", params=dict(genus="Quercus", lat=45.65, lon=13.80))
    searches = [r.url.params for r in fake.requests if r.url.path.endswith("occurrence/search")]
    assert len(searches) == 2
    assert all(q.get_list("license") == ["CC0_1_0", "CC_BY_4_0"] for q in searches)

    tiles = httpx.URL(data["layers"]["records"]["tiles"].format(z=5, x=17, y=11, key=1))
    assert tiles.path == "/v2/map/occurrence/adhoc/5/17/11.mvt"  # density tiles ignore the licence
    extra = {"genusKey", "limit", "facet", "facetLimit"}
    assert {(k, v) for k, v in searches[0].multi_items() if k not in extra} == {
        (k, v) for k, v in tiles.params.multi_items() if k not in {"taxonKey", "srs", "mode"}}
    credit = httpx.URL(data["attribution"][0]["url"]).params
    assert credit["country"] == "IT" and credit["taxon_key"] == "99" and credit.get_list("license") == ["CC0_1_0", "CC_BY_4_0"]


def test_europe_map_is_limited_to_europe(client):
    data, _ = species(client, area="EUROPE")
    assert httpx.URL(data["layers"]["records"]["tiles"].format(z=0, x=0, y=0, key=1)).params["continent"] == "EUROPE"


def export_row(species="Quercus ilex", cell="1kmE4425N2235", records=1, **changes):
    row = dict(genus="Quercus", species=species, countrycode="IT", datasetkey="d1", license="CC0_1_0", basisofrecord="HUMAN_OBSERVATION",
               occurrencestatus="DETECTED", hasgeospatialissues="false", eeacellcode=cell, records=str(records))
    return row | changes


UNUSABLE = [
    dict(license="CC_BY_NC_4_0"), dict(license=""), dict(basisofrecord="LIVING_SPECIMEN"), dict(basisofrecord="FOSSIL_SPECIMEN"),
    dict(occurrencestatus="NOT_DETECTED"), dict(hasgeospatialissues="true"), dict(cell=""),
]


def test_names_of_the_checklist(tmp_path):
    columns = "plant_name_id taxon_name genus taxon_rank taxon_status accepted_plant_name_id parent_plant_name_id lifeform_description family".split()
    names = [("1", "Maackia amurensis", "Maackia", "Species", "Accepted", "1", "", "shrub or tree"), ("2", "Amorpha fruticosa", "Amorpha", "Species", "Accepted", "2", "", "shrub"),
             ("3", "Amorpha fruticosa", "Amorpha", "Species", "Illegitimate", "1", "", ""), ("4", "Washingtonia filifera", "Washingtonia", "Species", "Accepted", "4", "", "tree"),
             ("5", "Washingtonia filifera var. robusta", "Washingtonia", "Variety", "Accepted", "5", "4", "tree"), ("6", "Washingtonia robusta", "Washingtonia", "Species", "Synonym", "5", "", ""),
             ("7", "Platanus × hispanica", "Platanus", "Species", "Artificial Hybrid", "7", "", "tree"), ("8", "Platanus × acerifolia", "Platanus", "Species", "Synonym", "7", "", ""),
             ("9", "Platanus orientalis", "Platanus", "Species", "Accepted", "9", "", "tree"), ("10", "Platanus × nova", "Platanus", "Species", "Artificial Hybrid", "10", "", ""),
             ("11", "Chamaerops humilis", "Chamaerops", "Species", "Accepted", "11", "", "subshrub or shrub"), ("12", "× Hesperotropsis leylandii", "Hesperotropsis", "Species", "Artificial Hybrid", "12", "", "tree"),
             ("13", "Prunus amygdalus", "Prunus", "Species", "Accepted", "13", "", "tree"), ("14", "Prunus avium", "Prunus", "Species", "Accepted", "14", "", "tree"),
             ("15", "Prunus dulcis", "Prunus", "Species", "Synonym", "14", "", ""), ("16", "Prunus dulcis", "Prunus", "Species", "Illegitimate", "13", "", "")]
    with zipfile.ZipFile(tmp_path / "wcvp.zip", "w") as z:
        z.writestr("wcvp_names.csv", "\n".join("|".join(row) for row in [columns, *((*n, "F") for n in names)]))
        z.writestr("wcvp_distribution.csv", "plant_name_id|area_code_l3|introduced|extinct|location_doubtful\n11|ITA|0|0|0\n")
    db = sqlite3.connect(tmp_path / "trees.sqlite")
    db.executescript(build_data.SCHEMA)
    build_data.load_wcvp(db, tmp_path / "wcvp.zip")
    db.commit()
    db.close()
    store = service.Store(tmp_path / "trees.sqlite")
    name = lambda n: (store.resolve(n) or (0, None))[1]
    assert name("Amorpha fruticosa") is None and name("Washingtonia robusta") == "Washingtonia filifera"
    assert name("Platanus acerifolia") == name("Platanus hispanica") == "Platanus × hispanica" and store.is_tree("Platanus nova")
    assert store.is_tree("Chamaerops humilis") and name("Hesperotropsis leylandii") == "Hesperotropsis leylandii"
    assert name("Prunus dulcis") == "Prunus amygdalus"


INVENTORY = next(iter(surveys.SURVEYS))


def load_export(tmp_path, rows, sql="continent = 'EUROPE'", key="0000001-1"):
    info = dict(doi="10.15468/dl.test", created="2026-12-30T12:00:00", request=dict(sql=sql))
    datasets = [("d1", "Herbarium", "10.1/h"), ("d2", "National Forest Inventory of Utopia", None), (INVENTORY, "IFN", "10.1/i"), ("dx", "Unused", None)]
    return import_gbif.load(tmp_path / "records.sqlite", service.Store(tmp_path / "trees.sqlite"), key, info, rows, datasets)


def use_own_copy(tmp_path, rows, **kw):
    result = load_export(tmp_path, rows, **kw)
    service.app.state.store = service.Store(tmp_path / "trees.sqlite", tmp_path / "records.sqlite")
    return result


def world_row(species, lat, lon, records=1, **changes):
    """A row as returned by the queries of export_query."""
    return dict(genus="Quercus", species=species, countrycode="IT", datasetkey="d1", license="CC0_1_0", lat=str(lat), lon=str(lon),
                records=str(records), lastyear="2020", bestuncertainty="10") | changes


@pytest.fixture
def own(tmp_path, client):
    """The service with its own copy of Quercus, as after an import and a restart. EU-Forest has Q. ilex at 43.0, 11.0."""
    result = use_own_copy(tmp_path, [
        world_row("Quercus ilex", 43.0, 11.0, 50),                          # same square as EU-Forest
        world_row("Quercus ilex", 43.0, 11.0, 5, datasetkey="d2", license="CC_BY_4_0"),
        world_row("Quercus ilex", 44.0, 11.0, 7),                           # sightings only
        world_row("Quercus ilex", 42.0, 12.0, 300, datasetkey=INVENTORY),   # an inventory inside GBIF
        world_row("Quercus conferta", 44.0, 11.0, 2),
        world_row("", 44.0, 11.0, 3),
        world_row("Quercus ilex", 44.0, 11.0, 1000, license="CC_BY_NC_4_0"),
    ])
    assert (result["records"], result["left_out"], result["to_review"]) == (367, 1000, ["d2"])
    return client


def test_one_tree_is_loaded_under_one_name(tmp_path, client):
    with sqlite3.connect(tmp_path / "trees.sqlite") as db:
        db.executemany("INSERT INTO inventory VALUES(?,?,'Italy',?,?,?,?)", [
            (name.split()[0], name, lon, 44.0, *build_data.mercator(lon, 44.0)) for name, lon in (("Sorbus aria", 11.0), ("Sorbus aria", 11.5), ("Sorbus aucuparia", 11.0))])
    result = load_export(tmp_path, [world_row(name, 44.0, lon, genus=name.split()[0], countrycode=country) for name, lon, country in (
        ("Aria edulis", 11.0, "IT"), ("Sorbus aucuparia", 12.0, "IT"), ("Nerium indicum", 11.0, "IT"), ("Nerium oleander", 11.0, "IT"),
        ("Tilia endochrysea", 40.0, "RU"), ("Tilia endochrysea", 110.0, "CN"))])
    assert result["records"] == 6
    with sqlite3.connect(tmp_path / "records.sqlite") as db:
        found = db.execute("SELECT genus, species, lon, surveyed, n FROM squares ORDER BY 1, 2, 3").fetchall()
    assert found == [("Aria", "Aria edulis", 11.0, 1, 1), ("Aria", "Aria edulis", 11.5, 1, 0), ("Nerium", "Nerium oleander", 11.0, 0, 2),
                     ("Sorbus", "Sorbus aucuparia", 11.0, 1, 0), ("Sorbus", "Sorbus aucuparia", 12.0, 0, 1),
                     ("Tilia", "Tilia dasystyla", 40.0, 0, 1), ("Tilia", "Tilia endochrysea", 110.0, 0, 1)]


def test_search_matches_common_names(own, tmp_path):
    with sqlite3.connect(tmp_path / "records.sqlite") as db:
        db.execute("INSERT INTO common_names(species, it, en) VALUES ('Quercus ilex', 'leccio', 'holm oak')")
    reply = own.get("/api/v1/search", params={"q": "léccio", "lang": "en"})
    assert reply.json() == [{"name": "Quercus ilex", "genus": "Quercus", "common_name": "holm oak"}]


def test_a_square_counts_once_and_inventories_win(own, fake):
    data, rows = species(own)
    # Q. ilex in Italy: 43.0/11.0 (EU-Forest and sightings), 45.65/13.78 (EU-Forest), 42.0/12.0 (GBIF inventory), 44.0/11.0 (sightings)
    assert {k: rows["Quercus ilex"][k] for k in ("squares", "surveyed", "records")} == dict(squares=4, surveyed=3, records=62)
    # EU-Forest's Q. frainetto is GBIF's Q. conferta
    assert (rows["Quercus conferta"]["squares"], rows["Quercus conferta"]["surveyed"]) == (2, 1)
    assert "Quercus frainetto" not in rows and rows["Quercus trojana"]["squares"] == 1
    assert rows["Quercus ilex"]["common_name"] == "leccio"
    assert (data["source"], data["squares"], data["surveyed"]) == ("own", 7, 5)
    assert data["attribution"][0]["url"] == "https://doi.org/10.15468/dl.test"
    assert not any(q.url.path.endswith("occurrence/search") for q in fake.requests)


def test_own_tile_tells_surveys_from_sightings(own):
    data, _ = species(own)
    r = own.get(data["layers"]["squares"]["tiles"].format(z=5, x=16, y=11))
    layer = mapbox_vector_tile.decode(r.content, default_options=dict(y_coord_down=True))["records"]
    ilex = {f["properties"]["kind"]: f for f in layer["features"] if f["properties"]["species"] == "Quercus ilex"}
    assert ilex["both"]["properties"]["total"] == 10 and ilex["sighting"]["properties"]["total"] == 1
    mx, my = build_data.mercator(11.0, 43.0)
    x, y = ilex["both"]["geometry"]["coordinates"]
    assert abs(x - (mx * 32 - 16) * 4096) <= 16 and abs(y - (my * 32 - 11) * 4096) <= 16


def leaf_tile(client, address, z, lon, lat):
    mx, my = build_data.mercator(lon, lat)
    x, y = int(mx * 2**z), int(my * 2**z)
    r = client.get(address.format(z=z, x=x, y=y))
    if r.status_code == 204:
        return {}
    layer = mapbox_vector_tile.decode(r.content, default_options=dict(y_coord_down=True))["leaves"]
    found = {}
    for f in layer["features"]:
        points = f["geometry"]["coordinates"]
        points = [points] if f["geometry"]["type"] == "Point" else points
        found[f["properties"]["species"]] = f["properties"], [((x + px / 4096) / 2**z * 360 - 180, (y + py / 4096) / 2**z) for px, py in points]
    return found


def test_leaves_are_drawn_within_their_square(own):
    address = trees(own, radius_km=2)[0]["layers"]["leaves"]["tiles"]
    found = leaf_tile(own, address, 12, 11.0, 44.0)
    assert set(found) == {"Quercus ilex", "Quercus conferta"}
    assert found["Quercus ilex"][0]["leaf"] == "oak-holm" and found["Quercus conferta"][0]["leaf"] == "oak-hungarian"
    assert found["Quercus ilex"][0]["status"] == "native"
    assert all(20 <= p["size"] <= p["room"] <= 128 and p["zoom"] == 12 for p, _ in found.values())
    south, north = build_data.mercator(11.0, 43.995)[1], build_data.mercator(11.0, 44.005)[1]
    points = [p for _, ps in found.values() for p in ps]
    assert len(set(points)) == 2 and all(abs(lon - 11.0) <= 0.005 and north <= y <= south for lon, y in points)
    assert leaf_tile(own, address, 9, 11.0, 44.0) == {}


def test_leaves_of_the_wider_zooms_come_from_larger_squares(own, tmp_path, capsys):
    assert trees(own, radius_km=2)[0]["layers"]["leaves"]["minzoom"] == 10
    wide.build(tmp_path / "trees.sqlite", tmp_path / "records.sqlite", tmp_path / "wide.sqlite")
    service.app.state.store = service.Store(tmp_path / "trees.sqlite", tmp_path / "records.sqlite", tmp_path / "wide.sqlite")
    layer = trees(own, radius_km=2)[0]["layers"]["leaves"]
    recorded = {}
    for name, lon, lat in service.app.state.store.rows("SELECT species, lon, lat FROM own.squares"):
        recorded.setdefault(name, []).append((lon, lat))
    assert layer["minzoom"] == 5 and leaf_tile(own, layer["tiles"], 4, 11.0, 44.0) == {}
    for z in range(5, 11):
        found = leaf_tile(own, layer["tiles"], z, 11.0, 44.0)
        assert found, z
        for name, (_, points) in found.items():
            for lon, y in points:
                lat = scatter.degrees(0, y * scatter.TILE, 0)[1]
                assert (round(lon, 2), round(lat, 2)) in recorded[name], (z, name)
    genus = own.get("/api/v1/genera/Quercus/species", params=dict(area="IT")).json()["layers"]["leaves"]
    assert genus["minzoom"] == 8 and leaf_tile(own, genus["tiles"], 7, 11.0, 44.0) == {} != leaf_tile(own, genus["tiles"], 8, 11.0, 44.0)
    # A file made from other records is not used.
    with sqlite3.connect(tmp_path / "wide.sqlite") as db:
        db.execute("UPDATE made_from SET key = 'older'")
    db.close()
    assert service.Store(tmp_path / "trees.sqlite", tmp_path / "records.sqlite", tmp_path / "wide.sqlite").leaves_from() == 10
    assert "python -m treemaps.wide" in capsys.readouterr().out


def test_numbers_of_larger_squares():
    for step in (1, *scatter.STEPS):
        assert all(scatter.number(scatter.middle(i, step), step) == i for i in (-9000, -1, 0, 1, 1100, 9000))
        assert all(scatter.number(k / 100, step) == k // step for k in range(-70, 70))


def test_wide_leaves_retain_a_single_precise_record_across_merges(tmp_path, client):
    load_export(tmp_path, [
        world_row("Quercus robur", 46.09, -0.15, bestuncertainty="5000"),
        world_row("Quercus robur", 46.11, -0.13),
        world_row("Quercus robur", 46.14, -0.14),
    ])
    paths = tmp_path / "trees.sqlite", tmp_path / "records.sqlite", tmp_path / "wide.sqlite"
    wide.build(*paths)
    store = service.Store(*paths)
    for step in scatter.STEPS:
        rows = store._wide_rows(step, -0.32, 46.08, -0.01, 46.39, None, "EUROPE")
        points = {(x, y) for name, _, x, y in rows if name == "Quercus robur"}
        assert points and points <= {(-0.13, 46.11), (-0.14, 46.14)}


def test_all_tree_gaps_only_get_leaves_on_recorded_squares(monkeypatch):
    # One leaf exhausts the budget. The distant record fits, the adjacent one does not.
    monkeypatch.setattr(scatter, "FILL", 0.005)
    rows = [("A", "IT", 0.01, -0.01), ("B", "IT", 0.02, -0.01), ("C", "IT", 0.13, -0.01)]
    found = scatter.Scatter(lambda step, w, s, e, n: [r for r in rows if w <= r[2] <= e and s <= r[3] <= n])
    cell = 10, 1024, 1024, ()
    first, = found.cell(*cell)
    extra, = found.more(*cell)
    assert first[3] == "A" and extra[3:] == ("C", "IT", (13, -1))
    assert extra[:2] == scatter.pixels(0.13, -0.01, 10)
    assert math.dist(first[:2], extra[:2]) >= scatter.LARGE + scatter.GAP


def test_high_zoom_density_includes_adjacent_recorded_rows():
    rows = [("A", "IT", 13.23, lat) for lat in (46.06, 46.07, 46.08)] + [("B", "IT", 13.23, 46.07)]
    found = scatter.Scatter(lambda step, w, s, e, n, *_: [r for r in rows if w <= r[2] <= e and s <= r[3] <= n])
    x, y = scatter.pixels(13.23, 46.07, 14)
    cell = 14, int(x // scatter.CELL), int(y // scatter.CELL), ("Genus", "IT")
    ranked, *_ = found.ranked(*cell)
    density = {name: d for spots, name in ranked for d, i, j in spots if (i, j) == (1323, 4607)}
    assert density == {"A": 3 / 9, "B": 1 / 9}
    assert found.cell(*cell)[0][:2] == (x, y)


@pytest.mark.parametrize("lon,lat", [
    (-123.12, 49.28), (0, 0), (13.23, 67), (-70.2, -70), (15.14, 78.19), (140, -84.8),
    (180, 45), (-180, -45), (0, -85.05), (0, 85.05),
])
def test_one_record_yields_one_leaf_across_cell_boundaries(lon, lat):
    rows = [("Tree", "XX", lon, lat)]
    load = lambda step, w, s, e, n: rows if w <= lon <= e and s <= lat <= n else []
    for z in (12, 13, 14):
        left, top = scatter.pixels(lon - 0.005, lat + 0.005, z)
        right, bottom = scatter.pixels(lon + 0.005, lat - 0.005, z)
        tiles = [(x, y) for x in range(int(left // scatter.TILE), int(right // scatter.TILE) + 1)
                 for y in range(int(top // scatter.TILE), int(bottom // scatter.TILE) + 1)
                 if 0 <= x < 2**z and 0 <= y < 2**z]
        found = scatter.Scatter(load)
        drawn = {(x, y): found.tile(z, x, y) for x, y in tiles}
        (x, y, px, py), = [(x, y, px, py) for (x, y), leaves in drawn.items() for px, py, *_ in leaves]
        at = scatter.degrees((x + px) * scatter.TILE, (y + py) * scatter.TILE, z)
        assert tuple(round(value, 2) for value in at) == (lon, lat)
        again = scatter.Scatter(load)
        assert drawn == {(x, y): again.tile(z, x, y) for x, y in reversed(tiles)}


def test_density_spacing_and_growth_across_the_date_line():
    rows = [("A", "XX", -179.99, 0), ("A", "XX", 179.99, 0), ("B", "XX", 179.98, 0)]
    found = scatter.Scatter(lambda step, w, s, e, n: [r for r in rows if w <= r[2] <= e and s <= r[3] <= n])
    z = 10
    west, = found.tile(z, 0, 512)
    east, = found.tile(z, 1023, 512)
    assert (west[4], east[4]) == ("A", "B")
    distance = (west[0] + 1 - east[0]) * scatter.TILE
    assert (west[3] + east[3]) / 2 < distance < scatter.ROOM
    ranked, *_ = found.ranked(z, 0, 1024, ())
    assert ranked[0][0][0][0] == 2 / (17 * 17)


def scattered():
    """A made-up country of 60 x 60 squares: one species everywhere, one in half of them, thirty in a few."""
    rng, rows = random.Random(1), []
    for i in range(1100, 1160):
        for j in range(4400, 4460):
            names = ["Everywhere"] + ["Half"] * (rng.random() < 0.5) + [f"Rare {k}" for k in range(30) if rng.random() < 0.03]
            rows += [(name, "IT", i / 100, j / 100) for name in names]
    return rows, scatter.Scatter(lambda step, w, s, e, n: [r for r in rows if w <= r[2] <= e and s <= r[3] <= n])


@pytest.mark.parametrize("z", [10, 11, 13])
def test_leaves_neither_touch_nor_repeat_nearby(z):
    rows, found = scattered()
    mx, my = build_data.mercator(11.3, 44.3)
    x, y = int(mx * 2**z), int(my * 2**z)
    leaves_ = [((x + dx + px) * 512, (y + dy + py) * 512, size, name, room) for dx in (0, 1) for dy in (0, 1)
               for px, py, size, room, name, _ in found.tile(z, x + dx, y + dy)]
    assert len(leaves_) > 20
    recorded = {(r[0], round(r[2] * 100), round(r[3] * 100)) for r in rows}
    for k, a in enumerate(leaves_):
        lon, lat = scatter.degrees(a[0], a[1], z)
        assert (a[3], round(lon * 100), round(lat * 100)) in recorded
        for b in leaves_[:k]:
            distance = math.dist(a[:2], b[:2])
            assert distance >= (a[4] + b[4]) / 2 and (a[3] != b[3] or distance >= scatter.APART - 1)
    assert all(size <= room <= scatter.ROOM for *_, size, _, room in leaves_)
    # A tile is the same whichever is asked for first, so a leaf does not jump when the map is moved.
    assert scattered()[1].tile(z, x + 1, y + 1) == found.tile(z, x + 1, y + 1)


def test_leaves_are_larger_where_denser_and_rare_ones_come_with_zoom():
    _, found = scattered()
    seen = {}
    for z in (10, 13):
        mx, my = build_data.mercator(11.3, 44.3)
        tile = found.tile(z, int(mx * 2**z), int(my * 2**z))
        seen[z] = {name: max(leaf[2] for leaf in tile if leaf[4] == name) for name in {leaf[4] for leaf in tile}}
    rare = [size for name, size in seen[10].items() if name.startswith("Rare")]
    assert seen[10]["Everywhere"] > seen[10]["Half"] > max(rare)
    assert min(size for name, size in seen[13].items()) > min(rare)   # fewer squares around, so each counts for more


def test_a_leaf_with_free_space_around_may_grow():
    rows = [("Alone", "IT", 11.3, 44.3), ("Left", "IT", 12.3, 44.3), ("Right", "IT", 12.31, 44.3)]
    found = scatter.Scatter(lambda step, w, s, e, n: [r for r in rows if w <= r[2] <= e and s <= r[3] <= n])
    room = {}
    for lon in (11.3, 12.3, 12.31):
        mx, my = build_data.mercator(lon, 44.3)
        room |= {leaf[4]: leaf[3] for leaf in found.tile(11, int(mx * 2**11), int(my * 2**11))}
    assert room["Alone"] == scatter.ROOM and scatter.SMALL <= room["Left"] < 60 and scatter.SMALL <= room["Right"] < 60


def test_leaves_of_one_genus_cover_their_dots():
    found = scatter.Scatter(lambda step, w, s, e, n, *_: [("Quercus ilex", "IT", 11.3, 44.3)])
    mx, my = build_data.mercator(11.3, 44.3)
    tile = int(mx * 2**12), int(my * 2**12)
    away = lambda what: [math.dist(leaf[:2], (mx * 2**12 - tile[0], my * 2**12 - tile[1])) * 512 for leaf in found.tile(12, *tile, *what)]
    assert away(("Quercus", "IT"))[0] < 0.01 < 5 < away((None, "IT"))[0]


@pytest.mark.parametrize("z", [10, 11, 13])
def test_the_map_of_one_genus_fills_its_space_with_leaves(z):
    rows, _ = scattered()
    found = scatter.Scatter(lambda step, w, s, e, n, *_: [r for r in rows if r[0] != "Everywhere" and w <= r[2] <= e and s <= r[3] <= n])
    mx, my = build_data.mercator(11.3, 44.3)
    x, y = int(mx * 2**z), int(my * 2**z)
    around = [(cx, cy) for cx in range(2 * x, 2 * x + 4) for cy in range(2 * y, 2 * y + 4)]
    what = ("Quercus", "IT")
    first = [leaf for c in around for leaf in found.cell(z, *c, what)]
    every = [leaf for c in around for leaf in found.leaves(z, *c, what)]
    assert set(first) < set(every) and len({(leaf[3], leaf[5]) for leaf in every}) == len(every)   # more leaves, never two of a species in a square
    recorded = set(rows)
    for px, py, _, name, country, (i, j) in every:
        assert (name, country, i / 100, j / 100) in recorded
        lon, lat = scatter.degrees(px, py, z)
        assert (round(lon * 100), round(lat * 100)) == (i, j)
    for px, py, _, _, _, (i, j) in set(every) - set(first):
        assert (px, py) == scatter.pixels(i / 100, j / 100, z)
    for k, a in enumerate(every):
        assert all(math.dist(a[:2], b[:2]) >= (a[2] + b[2]) / 2 for b in every[:k])
    again = scatter.Scatter(found.load)
    assert again.tile(z, x + 1, y + 1, *what) == found.tile(z, x + 1, y + 1, *what)


def test_genus_fill_prefers_open_space_over_denser_squares():
    rows = [("Quercus robur", "IT", lon, 0) for lon in (0.01, 0.02, 0.03, 0.04, 0.05, 0.08)]
    found = scatter.Scatter(lambda step, w, s, e, n, *_: [r for r in rows if w <= r[2] <= e and s <= r[3] <= n])
    z = 11
    cx = cy = 2**z
    what = ("Quercus", "IT")

    assert [leaf[5] for leaf in found.cell(z, cx, cy, what)] == [(4, 0)]
    assert [leaf[5] for leaf in found.more(z, cx, cy, what)] == [(8, 0), (1, 0)]


def test_one_species_has_leaves_also_where_others_grow(own):
    address = species(own)[0]["layers"]["leaves"]["tiles"]
    assert len(leaf_tile(own, address, 12, 11.0, 44.0)) == 2
    alone = leaf_tile(own, address + "&species=Quercus%20conferta", 12, 11.0, 44.0)
    assert list(alone) == ["Quercus conferta"]
    assert leaf_tile(own, address + "&species=Quercus%20nova", 12, 11.0, 44.0) == {}


def test_details_of_one_tree(own):
    ask = lambda **q: own.get("/api/v1/tree", params=dict(name="Quercus ilex", lat=44.003, lon=10.997) | q)
    d = ask().json()
    assert (d["name"], d["genus"], d["family"], d["lifeform"], d["status"]) == ("Quercus ilex", "Quercus", "Fagaceae", "tree", "native")
    assert d["here"] == dict(country="IT", surveyed=False, records=7) and d["area"]["code"] == "IT"
    assert d["countries"]["IT"] == 4 and d["squares"] == sum(d["countries"].values())
    assert ask(lat=43.0, lon=11.0).json()["here"]["surveyed"] is True
    away = ask(lat=50, lon=8).json()   # no record there: the checklist's region at the point counts
    assert away["here"] is None and away["area"] == dict(code="DE", name="Germany") and away["status"] == "unlisted"
    assert d["native_in"] == ["Italy"] and ask(name="Quercus libani").json()["squares"] == 0   # known to the checklist only
    assert ask(name="Quercus conferta").json()["accepted_name"] == "Quercus frainetto"
    assert ask(name="Nonsense alba").status_code == 404


def test_leaves_need_our_own_copy(client):
    assert client.get("/api/v1/leaves/12/2173/1482.mvt").status_code == 404


def test_every_genus_has_a_leaf():
    folder = leaves.OUT.parent.parent / "docs" / "gbif-export"
    exported = {genus for name in ("europe", "europe-more") for genus in re.findall(r"'([A-Z][a-z]+)'", (folder / f"{name}.sql").read_text().split("genus IN")[1])}
    gbif_only = set(export_query.ALSO["EUROPE"]) - {"Hesperotropsis"}   # get Kew's genus when loaded
    assert gbif_only < exported and exported - gbif_only == set(leaves.GENERA) - {g for group in leaves.ELSEWHERE.values() for g in group.split()}
    assert {*leaves.GENERA.values(), *leaves.SPECIES.values()} == set(leaf_shapes.SHAPES)
    assert json.loads(leaves.OUT.read_text()) == leaves.build()  # else run python -m treemaps.leaves
    assert leaves.leaf_of("Quercus robur") == "oak-english" and leaves.leaf_of("Nonsense alba") is None


def test_every_shape_has_a_detailed_drawing():
    details = json.loads(json.dumps(leaves.details()))
    assert json.loads(leaves.DETAILS.read_text()) == details  # else run python -m treemaps.leaves
    kinds = {kind for layers in details["shapes"].values() for kind, _ in layers}
    drawn = set(re.findall(r"kind === '(\w+)'", leaves.OUT.with_name("leafdetail.js").read_text()))
    assert kinds == drawn


def test_look_alikes_have_leaves_of_their_own():
    for group in ("Larix decidua,Cedrus atlantica,Cedrus deodara,Picea abies,Abies alba,Taxus baccata,Pseudotsuga menziesii",
                  "Prunus avium,Carpinus betulus,Castanea sativa,Fagus sylvatica,Ostrya carpinifolia,Ulmus minor,Corylus avellana,Betula pendula,Alnus glutinosa",
                  "Quercus robur,Quercus petraea,Quercus pubescens,Quercus cerris,Quercus ilex,Quercus suber,Quercus coccifera,Quercus rubra"):
        names = group.split(",")
        assert len({leaves.leaf_of(name) for name in names}) == len(names)
    listed = [f"{genus} {name}" for group in leaves.EXCEPTIONS.values() for genus, names in group.items() for name in names.split()]
    assert len(listed) == len(set(listed)) and {name.split()[0] for name in listed} <= set(leaves.GENERA)


def test_leaf_drawings_fill_their_square():
    for name, path in leaves.build()["shapes"].items():
        xs, ys = [], []
        for part in path.split("M")[1:]:
            numbers = [int(n) for n in re.findall(r"-?\d+", part)]
            for values, start, steps in ((xs, numbers[0], numbers[2::2]), (ys, numbers[1], numbers[3::2])):
                values.append(start)
                for step in steps:
                    values.append(values[-1] + step)
        assert min(xs + ys) >= leaves.EDGE - 1 and max(xs + ys) <= leaves.BOX - leaves.EDGE + 1, name
        assert max(max(xs) - min(xs), max(ys) - min(ys)) >= leaves.BOX - 2 * leaves.EDGE - 2, name


def test_tile_writer_agrees_with_a_reference_decoder():
    rng = random.Random(1)
    features = [(dict(species=f"Quercus sp{i} ×é", total=10**i, kind="survey"), [(rng.randint(-64, 4160), rng.randint(-64, 4160)) for _ in range(i * 40 + 1)])
                for i in range(6)]
    layer = mapbox_vector_tile.decode(mvt.encode("records", features, 4096), default_options=dict(y_coord_down=True))["records"]
    assert (layer["extent"], layer["version"], len(layer["features"])) == (4096, 2, 6)
    for (properties, points), f in zip(features, layer["features"]):
        got = f["geometry"]["coordinates"]
        assert f["properties"] == properties
        assert [tuple(p) for p in (got if f["geometry"]["type"] == "MultiPoint" else [got])] == points
    assert mvt.encode("records", [], 4096) == b""


def test_tile_address_changes_with_the_data(own, tmp_path):
    before = species(own)[0]["layers"]["squares"]["tiles"]
    os.utime(tmp_path / "records.sqlite", (1, 1))
    service.app.state.store = service.Store(tmp_path / "trees.sqlite", tmp_path / "records.sqlite")
    assert species(own)[0]["layers"]["squares"]["tiles"] != before


def test_near_uses_own_copy(own, fake):
    d = own.get("/api/v1/near", params=dict(genus="Quercus", lat=43.0, lon=11.0, radius_km=3, area="IT")).json()
    assert {s["name"]: (s["squares"], s["surveyed"]) for s in d["species"]} == {"Quercus ilex": (1, 1), "Quercus conferta": (1, 1)}
    assert not any(q.url.path.endswith("occurrence/search") for q in fake.requests)


def trees(client, **params):
    r = client.get("/api/v1/trees", params=dict(lat=43.0, lon=11.0, lang="it") | params)
    assert r.status_code == 200, r.text
    return r.json(), {t["name"]: t for t in r.json()["species"]}


def test_nearby_visual_traits_use_the_accepted_species(own):
    from treemaps.traits import visual_traits

    _, rows = trees(own)
    assert rows["Quercus ilex"]["traits"]["fruit"] == "acorn"
    assert rows["Quercus conferta"]["traits"] == visual_traits("Quercus frainetto")
    assert visual_traits("Acer platanoides") == dict(leaf="simple", arrangement="opposite", lobes="pointed", fruit="winged")
    assert visual_traits("Acer campestre")["lobes"] == "rounded"
    assert visual_traits("Fraxinus excelsior")["leaf"] == "compound"
    assert visual_traits("Picea abies") == dict(leaf="needles", fruit="cone")
    assert visual_traits("Platanus × hispanica")["arrangement"] == "alternate"
    assert visual_traits("Acer unknown") == {}


def test_viewport_follows_visible_bounds(own):
    def view(box, **params):
        return own.get("/api/v1/view", params={"bbox": box, **params}).json()
    data = view("10.95,42.98,11.02,43.04")
    assert data["step"] == 1
    assert {row["name"] for row in data["species"]} == {"Quercus ilex", "Quercus conferta"}
    assert view("10.95,43.001,11.02,43.04")["species"] == []
    assert "coverage" not in data
    assert view("10.95,42.98,11.02,43.04", coverage=True)["coverage"] == [[11, 43, True]]
    assert view("10.95,43.98,11.02,44.04", coverage=True)["coverage"] == [[11, 44, False]]
    assert view("10.95,43.001,11.02,43.04", coverage=True)["coverage"] == []
    assert view("-90,0,90,60")["step"] is None
    assert view("-90,0,90,60", coverage=True)["coverage"] is None
    assert own.get("/api/v1/view?bbox=0,0,0,0").status_code == 422


def test_nearby_record_coverage(own):
    assert "coverage" not in trees(own)[0]
    assert trees(own, coverage=True, radius_km=2)[0]["coverage"] == [[11, 43, True]]
    assert trees(own, coverage=True, radius_km=2, lat=44)[0]["coverage"] == [[11, 44, False]]


def test_trees_around_a_point(own, fake):
    fake.requests.clear()
    data, rows = trees(own, radius_km=2)
    assert data["squares"] == 1 and data["area"]["code"] == "IT" and data["radius_km"] == 2
    assert {n: (t["squares"], t["surveyed"], t["share"], t["status"]) for n, t in rows.items()} == {
        "Quercus ilex": (1, 1, 1, "native"), "Quercus conferta": (1, 1, 1, "native")}
    assert data["attribution"][0]["url"] == "https://doi.org/10.15468/dl.test"
    assert fake.requests == []  # never asks GBIF


def test_trees_widens_until_enough_is_found(own, monkeypatch):
    assert trees(own)[0]["radius_km"] == 20  # only two species exist here
    monkeypatch.setattr(service, "ENOUGH_SPECIES", 2)
    assert trees(own)[0]["radius_km"] == 20  # and each in a single square
    monkeypatch.setattr(service, "ENOUGH_SQUARES", 1)
    assert trees(own)[0]["radius_km"] == 2
    nothing, _ = trees(own, lat=10, lon=-150)
    assert (nothing["species"], nothing["squares"], nothing["area"]["code"]) == ([], 0, "EUROPE")
    assert own.get("/api/v1/trees", params=dict(lat=43, lon=11, radius_km=500)).status_code == 422


def test_trees_across_a_border(client, tmp_path):
    use_own_copy(tmp_path, [world_row("Quercus ilex", 44.0, 11.0), world_row("Quercus ilex", 44.01, 11.0, countrycode="SI"),
                            world_row("Quercus trojana", 44.01, 11.0, countrycode="SI"), world_row("Quercus conferta", 44.0, 11.0), world_row("Quercus libani", 44.0, 11.0)])
    data, rows = trees(client, lat=44.0, lon=11.0, radius_km=5)
    assert data["area"]["code"] == "IT"
    assert {n: t["countries"] for n, t in rows.items()} == {
        "Quercus ilex": ["IT", "SI"], "Quercus trojana": ["SI"], "Quercus conferta": ["IT"], "Quercus libani": ["IT"]}


def test_a_rare_species_can_be_asked_for(own):
    assert list(species(own, limit=1)[1]) == ["Quercus ilex"]
    data, rows = species(own, limit=1, include="Quercus trojana")
    assert list(rows) == ["Quercus ilex", "Quercus trojana"]
    assert data["others"] == dict(species=1, squares=2)
    assert list(species(own, limit=1, include="Quercus nonsense")[1]) == ["Quercus ilex"]


def test_trees_needs_our_own_copy(client):
    assert client.get("/api/v1/trees", params=dict(lat=43, lon=11)).status_code == 503


def test_trees_joins_synonyms_and_skips_what_is_vague_or_no_tree(client, tmp_path):
    db = sqlite3.connect(tmp_path / "trees.sqlite")
    db.execute("INSERT INTO species VALUES(60, 'Rosa', 'Rosa canina', 'Rosaceae', 'shrub', 0)")
    db.execute("INSERT INTO names VALUES('Rosa canina', 60, 1)")
    db.commit()
    db.close()
    use_own_copy(tmp_path, [
        world_row("Quercus conferta", 44.0, 11.0), world_row("Quercus conferta", 44.01, 11.0),
        world_row("Quercus frainetto", 44.0, 11.0), world_row("Quercus frainetto", 44.0, 11.01),   # the same species
        world_row("Quercus nova", 44.0, 11.0),                                                     # not in the checklist, but an oak
        world_row("Quercus libani", 44.0, 11.0, bestuncertainty="7071"),                           # somewhere in a 10 km square
        world_row("Rosa canina", 44.0, 11.0, genus="Rosa"),
    ])
    data, rows = trees(client, lat=44.0, lon=11.0, radius_km=5)
    assert {n: t["squares"] for n, t in rows.items()} == {"Quercus conferta": 3, "Quercus nova": 1}
    assert rows["Quercus nova"]["status"] == "unknown" and data["squares"] == 3
    assert "Quercus libani" in trees(client, lat=44.0, lon=11.0, radius_km=10)[1]


def test_common_names_are_fetched_once_and_retried_after_a_failure(own, tmp_path):
    def add(gbif_server):
        return asyncio.run(import_gbif.add_common_names(tmp_path / "records.sqlite", service.app.state.store, httpx.MockTransport(gbif_server)))
    (tmp_path / "gbif-cache.sqlite").rename(tmp_path / "old-cache.sqlite")
    assert add(lambda request: httpx.Response(400)) > 0
    fresh = FakeGbif()
    assert add(fresh) == 0 and fresh.requests
    assert trees(own, radius_km=2)[1]["Quercus ilex"]["common_name"] == "leccio"
    assert trees(own, radius_km=2, lang="de")[1]["Quercus ilex"]["common_name"] is None
    again = FakeGbif()
    assert add(again) == 0 and again.requests == []


def test_an_import_keeps_the_other_genera(own, tmp_path):
    use_own_copy(tmp_path, [world_row("Fagus sylvatica", 44.0, 11.0, genus="Fagus")])
    db = sqlite3.connect(tmp_path / "records.sqlite")
    assert db.execute("SELECT genus, sum(n) FROM squares WHERE n > 0 GROUP BY 1").fetchall() == [("Fagus", 1), ("Quercus", 67)]
    db.close()


def test_every_answer_credits_its_sources_and_quotes_their_terms(own):
    for answer in (species(own)[0], species(own, area="CN")[0], trees(own)[0]):
        used = {name for source in answer["attribution"] for name in source["licences"]}
        assert used == {t["licence"] for t in answer["terms"]} and all(t["terms"] and t["url"].startswith("https://") for t in answer["terms"])
        names = {source["short"] for source in answer["attribution"]}
        assert {"GBIF", "WCVP Kew", "OpenStreetMap"} <= names and ("EU-Forest" in names) == (answer["area"]["code"] != "CN")
    for source in woods_sources.SOURCES.values():
        assert licences.with_terms(licences.wood_credit(source.credit, source.page, source.region))["terms"], source.region


def test_own_copy_credits_every_dataset(own):
    d = own.get("/api/v1/genera/Quercus/sources?area=IT").json()
    assert d["export"]["doi"] == "10.15468/dl.test"
    assert [(x["title"], x["doi"], x["licences"], x["forest_inventory"], x["records"]) for x in d["datasets"]] == [
        ("IFN", "10.1/i", ["CC0_1_0"], True, 300), ("Herbarium", "10.1/h", ["CC0_1_0"], False, 62),
        ("National Forest Inventory of Utopia", None, ["CC_BY_4_0"], False, 5)]


def test_cyprus_is_live_unless_the_export_asked_for_it(own, tmp_path):
    assert species(own, area="CY")[0]["source"] == "live"
    assert own.get("/api/v1/genera/Quercus/sources?area=CY").status_code == 404
    assert own.get("/api/v1/records/5/17/11.mvt?genus=Quercus&area=CY").status_code == 404
    use_own_copy(tmp_path, [world_row("Quercus ilex", 35.0, 33.0, countrycode="CY")], sql="(continent = 'EUROPE' OR countryCode = 'CY')")
    assert species(own, area="CY")[0]["source"] == "own"


def test_first_export_format_and_its_filters(client, tmp_path):
    result = load_export(tmp_path, [export_row(records=7), export_row("", records=1), *(export_row(records=1000, **u) for u in UNUSABLE)])
    assert (result["records"], result["left_out"]) == (8, 1000 * len(UNUSABLE))
    lon, lat = import_gbif.positions([export_row()])[0]
    assert import_gbif.to_wgs84.transform(4425500, 2235500) == pytest.approx((lon, lat), abs=0.006)


def test_importing_again_replaces_and_a_bad_export_changes_nothing(client, tmp_path):
    load_export(tmp_path, [world_row("Quercus ilex", 44.0, 11.0, 7)])
    load_export(tmp_path, [world_row("Quercus ilex", 44.0, 11.0, 9)])
    before = (tmp_path / "records.sqlite").read_bytes()
    with pytest.raises(SystemExit):
        load_export(tmp_path, [world_row("Quercus ilex", 44.0, 11.0, license="CC_BY_NC_4_0")])
    mixed = [{k: v for k, v in world_row(s, 44.0, 11.0).items() if k != "genus"} for s in ("Quercus ilex", "Fagus sylvatica", "")]
    with pytest.raises(SystemExit):
        load_export(tmp_path, mixed)
    assert (tmp_path / "records.sqlite").read_bytes() == before
    assert not (tmp_path / "records.new").exists()
    db = sqlite3.connect(tmp_path / "records.sqlite")
    assert db.execute("SELECT sum(n) FROM squares").fetchone() == (9,)
    db.close()


def test_export_queries_fit_gbif_and_hold_every_genus_once():
    genera = [f"Genus{i:04}" for i in range(3000)]
    parts = export_query.queries(genera, "WORLD")
    assert len(parts) > 1 and all(len(q) < 12_000 for q in parts)
    assert [g for q in parts for g in re.findall(r"Genus\d{4}", q)] == genera
    assert "'CY'" in export_query.query(["Quercus"], "EUROPE")
    china = export_query.query([], "CN")
    assert "countryCode = 'CN'" in china and "genus IN" not in china and import_gbif.region_of(china) == "CN"
    assert import_gbif.region_of(export_query.query(["Quercus"], "EUROPE")) == "EUROPE"


def test_a_country_elsewhere_is_loaded_beside_europe(own, tmp_path):
    before = species(own, area="EUROPE")[0]
    assert species(own, area="CN")[0]["source"] == species(own, area="WORLD")[0]["source"] == "live"
    far = dict(countrycode="CN", datasetkey="d2")
    # First the layout that files had when there was only Europe.
    db = sqlite3.connect(tmp_path / "records.sqlite")
    db.executescript("CREATE TABLE old(genus TEXT PRIMARY KEY, export TEXT); INSERT INTO old SELECT genus, export FROM covered; DROP TABLE covered; ALTER TABLE old RENAME TO covered")
    db.close()
    service.app.state.store = service.Store(tmp_path / "trees.sqlite", tmp_path / "records.sqlite")
    assert species(own, area="EUROPE")[0]["squares"] == before["squares"] and species(own, area="CN")[0]["source"] == "live"
    for _ in range(2):   # loading it again changes nothing
        result = use_own_copy(tmp_path, [world_row("Quercus libani", 30.0, 110.0, 4, **far), world_row("Quercus ilex", 31.0, 110.0, 1, **far),
                                         world_row("Poa annua", 30.0, 110.0, 9, genus="Poa", **far), world_row("", 30.0, 110.0, 6, genus="", **far),
                                         world_row("Larix gmelinii", 35.86, 104.2, 8, genus="Larix", **far)], sql=export_query.query([], "CN"), key="0000002-2")
        assert (result["records"], result["left_out"], result["squares"], result["genera"]) == (5, 23, 2, 1)
        after, china = species(own, area="EUROPE")[0], species(own, area="CN")[0]
        assert (after["squares"], after["records"], after["surveyed"]) == (before["squares"], before["records"], before["surveyed"])
        assert china["source"] == "own" and china["squares"] == 2 and china["surveyed"] == 0
        assert {d["dataset"] for d in own.get("/api/v1/genera/Quercus/sources?area=EUROPE").json()["datasets"]} >= {"d1", "d2"}
    around, _ = trees(own, lat=30.0, lon=110.0)
    assert around["area"]["code"] == "CN" and around["covers"] == ["Europe", "China"]
    near = own.get("/api/v1/near", params=dict(genus="Quercus", lat=30.0, lon=110.0, area="CN")).json()
    assert [s["name"] for s in near["species"]] == ["Quercus libani"]


def test_russia_is_in_europe_as_far_as_the_urals_and_in_an_export_of_its_own(own, tmp_path):
    before = species(own, area="EUROPE")[0]["squares"]
    row = lambda lat, lon, n, genus="Quercus": world_row(f"{genus} russica", lat, lon, n, genus=genus, countrycode="RU")
    italy, west = world_row("Quercus ilex", 44.0, 11.0, 7), row(55.0, 37.0, 1)
    # Europe's export holds the west, and a few places in Chukotka said to be in Europe.
    use_own_copy(tmp_path, [italy, west, row(66.0, -175.0, 1), row(56.0, 38.0, 1, "Fagus")])
    europe, _ = species(own, area="EUROPE")
    oaks = europe["squares"]
    assert sum(s["name"] == "Quercus russica" and s["squares"] == 1 for s in europe["species"]) == 1 and oaks < before + 2
    assert species(own, area="RU")[0]["source"] == "live"   # the west alone would pass for the whole
    whole = [west, row(66.0, -175.0, 1), row(56.0, 93.0, 5), row(43.0, 132.0, 5)]
    for step in ("russia", "europe", "russia"):   # in any order, nothing is lost or counted twice
        if step == "russia":
            use_own_copy(tmp_path, whole, sql=export_query.query([], "RU"), key="0000003-3")
        else:
            result = use_own_copy(tmp_path, [italy, west, row(56.0, 38.0, 2, "Fagus")])
            assert (result["records"], result["left_out"]) == (9, 1)   # Russia's own export has no Fagus here
        (europe, _), (russia, _) = species(own, area="EUROPE"), species(own, area="RU")
        assert europe["squares"] == oaks and (russia["source"], russia["squares"], russia["records"]) == ("own", 4, 12)
    tile = lambda area, x, y: own.get(f"/api/v1/records/2/{x}/{y}.mvt?genus=Quercus&area={area}").status_code
    assert (tile("EUROPE", 2, 1), tile("EUROPE", 3, 1), tile("RU", 2, 1), tile("RU", 3, 1), tile("RU", 0, 0)) == (200, 204, 200, 200, 200)
    tree = own.get("/api/v1/tree", params=dict(name="Quercus russica", lat=43.0, lon=132.0)).json()
    assert tree["area"] == dict(code="RU", name="Russia") and (tree["europe"], tree["countries"]) == (1, dict(RU=4))
    assert trees(own, lat=43.0, lon=132.0)[0]["area"]["code"] == "RU"
    assert {d["dataset"] for d in own.get("/api/v1/genera/Quercus/sources?area=RU").json()["datasets"]} == {"d1"}


def test_turkey_is_in_europe_as_far_as_the_straits_and_in_an_export_of_its_own(own, tmp_path):
    row = lambda lat, lon: world_row("Quercus turcica", lat, lon, 1, genus="Quercus", countrycode="TR")
    # Edirne, Gallipoli, the European shore of Istanbul; then Canakkale, Bursa, the Asian shore, Ankara, Kas.
    europe = [row(41.68, 26.56), row(40.41, 26.67), row(41.05, 28.99)]
    asia = [row(40.13, 26.42), row(40.18, 29.06), row(40.99, 29.06), row(39.93, 32.86), row(36.2, 29.64)]
    use_own_copy(tmp_path, [world_row("Quercus ilex", 44.0, 11.0, 7), *europe])
    squares = lambda area: [s["squares"] for s in species(own, area=area)[0]["species"] if s["name"] == "Quercus turcica"]
    assert squares("EUROPE") == [3] and species(own, area="TR")[0]["source"] == "live"   # the corner alone would pass for the whole
    use_own_copy(tmp_path, europe + asia, sql=export_query.query([], "TR"), key="0000004-4")
    assert squares("EUROPE") == [3] and squares("TR") == [8]
    tile = lambda area: own.get(f"/api/v1/records/6/37/24.mvt?genus=Quercus&area={area}").status_code   # Ankara, which the tiles must leave out of Europe too
    assert (tile("EUROPE"), tile("TR")) == (204, 200)
    assert trees(own, lat=39.93, lon=32.86)[0]["area"]["code"] == "TR"


def test_russia_has_only_its_own_regions():
    parts, names = regions.regions(), areas_of_the_world.AREAS["RU"]["l3"]
    assert len(set(names)) == 21 and {"RUC", "NCS", "SAK"} < set(names) and not {"KRY", "BLT", "TCS", "UKR"} & set(names)
    assert {c for c, r in parts.items() if r["part"] in ("Siberia", "Russian Far East")} < set(names)
    places = dict(RUC=(55.75, 37.6), NCS=(43.5, 43.5), WSB=(55.0, 73.4), PRM=(43.8, 132.5), MAG=(66.0, -175.0))
    assert {code: regions.region_at(lon, lat) for code, (lat, lon) in places.items()} == {code: code for code in places}


def test_the_united_states_are_the_states_and_no_neighbour():
    parts, names = regions.regions(), areas_of_the_world.AREAS["US"]["l3"]
    assert len(names) == len(set(names)) == 52 and {c for c, r in parts.items() if r["part"].endswith("U.S.A.")} | {"ASK", "ALU", "HAW"} == set(names)
    for place, (lat, lon) in dict(NWY=(42.9, -75.5), CAL=(37.0, -120.0), ASK=(64.8, -147.7), HAW=(19.6, -155.5)).items():
        assert regions.region_at(lon, lat) == place and service.area_at(lat, lon) == "US"
    assert service.area_at(45.5, -73.6) == "CA" and service.area_at(25.7, -100.3) == "WORLD"   # Montreal, Monterrey


def test_the_query_for_the_united_states_names_trees_as_gbif_does():
    sql = (leaves.OUT.parent.parent / "docs" / "gbif-export" / "us.sql").read_text()
    genera = re.findall(r"'(\w+)'", sql.split("genus IN")[1])
    assert sql == export_query.query(genera, "US") and len(sql) < 12_000 and import_gbif.region_of(sql) == "US"
    assert {"Quercus", "Carya", "Neltuma", "Morella", "Chloromeles", "Sequoia"} < set(genera)
    assert set(genera) - set(export_query.ALSO["US"]) <= set(leaves.GENERA)   # each has a leaf; the others get Kew's genus when loaded
    assert all(key in sql for key in export_query.WITHOUT["US"]) and "datasetKey NOT IN" not in export_query.query([], "CA")


def test_trees_in_genera_that_kew_does_not_have_get_its_names(own, tmp_path):
    db = sqlite3.connect(tmp_path / "trees.sqlite")
    ilex, = db.execute("SELECT id FROM species WHERE name = 'Quercus ilex'").fetchone()
    db.execute("INSERT INTO names VALUES('Oldoak ilex', ?, 0)", (ilex,))
    db.commit()
    db.close()
    us = lambda species, lat, n: world_row(species, lat, -80.0, n, genus=(species or "Oldoak ?").split()[0], countrycode="US")
    rows = [us("Oldoak ilex", 40.0, 3), us("Quercus ilex", 40.0, 2), us("Oldoak ilex", 41.0, 1), us("Oldoak nova", 40.0, 5), us("", 40.0, 7)]
    result = use_own_copy(tmp_path, rows, sql=export_query.query(["Oldoak", "Quercus"], "US"), key="0000003-3")
    assert (result["records"], result["left_out"], result["squares"], result["genera"]) == (6, 12, 2, 1)
    data, found = species(own, area="US")
    assert data["source"] == "own" and [(name, s["squares"], s["records"]) for name, s in found.items() if s["squares"]] == [("Quercus ilex", 2, 6)]


def test_trees_under_another_genus_never_replace_the_rest_of_theirs(own, tmp_path, capsys):
    db = sqlite3.connect(tmp_path / "trees.sqlite")
    db.execute("INSERT INTO names SELECT 'Oldoak ilex', id, 0 FROM species WHERE name = 'Quercus ilex'")
    db.commit()
    db.close()
    before = species(own, area="EUROPE")[0]
    rows = [world_row("Oldoak ilex", 45.0, 12.0, 3, genus="Oldoak"), world_row("Fagus sylvatica", 45.0, 12.0, 1, genus="Fagus")]
    use_own_copy(tmp_path, rows, sql=export_query.query(["Oldoak", "Fagus"], "EUROPE"), key="0000004-4")
    assert "Quercus" in capsys.readouterr().out and species(own, area="EUROPE")[0]["squares"] == before["squares"]
    both = [rows[0], world_row("Quercus ilex", 44.0, 11.0, 7)]   # asked for together
    use_own_copy(tmp_path, both, sql=export_query.query(["Oldoak", "Quercus"], "EUROPE"), key="0000005-5")
    ilex = species(own, area="EUROPE")[1]["Quercus ilex"]
    assert ilex["records"] == 10 and ilex["squares"] >= 2


def test_the_second_query_for_europe_asks_for_both_names():
    sql = (leaves.OUT.parent.parent / "docs" / "gbif-export" / "europe-more.sql").read_text()
    genera = re.findall(r"'(\w+)'", sql.split("genus IN")[1])
    assert sql == export_query.query(genera, "EUROPE") and set(export_query.ALSO["EUROPE"]) < set(genera)
    assert {"Chamaerops", "Myrica", "Nothofagus", "Rhamnus", "Malus", "Echinopsis"} < set(genera)


def test_relatives_leave_out_the_tree_itself_and_say_where_they_are_native(client):
    d = client.get("/api/v1/genera/Quercus/relatives", params=dict(of="Quercus ilex", lang="it")).json()
    assert [s["name"] for s in d["species"]] == ["Quercus conferta", "Quercus libani", "Quercus trojana"]
    assert d["species"][0]["native_in"] == ["Italy"] and d["species"][1]["native_in"] == ["Turkey"]


def test_densest_place_is_within_the_native_range(client, fake):
    def cells(z, places):
        """A tile as GBIF makes them, through the reference encoder."""
        def at(lon, lat):
            x, y = build_data.mercator(lon, lat)
            return x * 2**z, y * 2**z
        def tile(tx, ty):
            features = [dict(geometry=f"POINT({int((x - tx) * 4096)} {int((y - ty) * 4096)})", properties=dict(total=n, geohash=f"{z}-{i}"))
                        for i, (lon, lat, n) in enumerate(places) for x, y in [at(lon, lat)] if (int(x), int(y)) == (tx, ty)]
            return mapbox_vector_tile.encode([dict(name="occurrence", features=features)], default_options=dict(y_coord_down=True)) if features else b""
        return tile
    # Oaks in Britain are planted; in Italy one garden reports a lot, but the wood is around 43, 11.
    wide, close = cells(1, [(-1.5, 52, 90_000), (11.2, 43, 5000), (100, 30, 10)]), cells(5, [(12.4, 41.95, 900)] + [(11 + i / 20, 43.1, 200) for i in range(6)])
    ask = fake.__call__
    def answer(request):
        found = re.search(r"/adhoc/(\d+)/(\d+)/(\d+)\.mvt", request.url.path)
        if not found:
            return ask(request)
        z, x, y = map(int, found.groups())
        data = (wide if z == 1 else close)(x, y)
        return httpx.Response(200 if data else 204, content=data)
    service.app.state.gbif.http = httpx.AsyncClient(base_url=gbif.API, transport=httpx.MockTransport(answer))
    d = client.get("/api/v1/densest?name=Quercus ilex").json()
    assert d["at"] == pytest.approx([11.1, 43.1], abs=0.11) and d["native"] is True and d["region"] == "Italy"
    assert d["records"] == 95_010 and d["area"]["code"] == "EUROPE"
    d = client.get("/api/v1/densest?name=Quercus libani").json()   # native to Turkey, without records there
    assert d["native"] is False
    assert client.get("/api/v1/densest?name=Nonsense alba").status_code == 404


def test_live_queries_leave_out_absences(client, fake):
    data, _ = species(client)
    search = next(q for q in fake.requests if q.url.path.endswith("occurrence/search"))
    assert search.url.params["occurrenceStatus"] == "DETECTED"
    assert "occurrenceStatus=DETECTED" in data["layers"]["records"]["tiles"]


def test_responses_are_cached(client, fake):
    species(client)
    n = len(fake.requests)
    species(client)
    assert len(fake.requests) == n


def test_retries_when_rate_limited(client, fake):
    fake.fail_with = [429, 503]
    species(client)


def test_gbif_failure_is_reported(client, fake):
    fake.fail_with = [400]
    r = client.get("/api/v1/genera/Quercus/species")
    assert r.status_code == 502 and "GBIF answered 400" in r.json()["detail"]


def test_ambiguous_synonym_is_not_guessed(client):
    store = service.app.state.store
    assert store.resolve("Quercus dubia") is None
    assert store.resolve("Quercus ×hispanica")[1] == store.resolve("Quercus hispanica")[1] == "Quercus × hispanica"


def test_genera_and_web_app(client):
    assert client.get("/api/v1/genera?area=IT").json() == [
        dict(genus="Quercus", family="Fagaceae", tree_species=3, name_it="quercia", name_en="oak")]
    assert "Treemaps" in client.get("/").text
    assert json.loads(client.get("/manifest.webmanifest").text)["name"] == "Treemaps"


def test_browsers_check_for_new_versions_of_the_page(client):
    for path in ("/", "/app.js", "/style.css"):
        r = client.get(path)
        assert r.headers["cache-control"] == "no-cache"
        again = client.get(path, headers={"if-none-match": r.headers["etag"]})
        assert (again.status_code, again.headers["cache-control"]) == (304, "no-cache")


@pytest.mark.parametrize("name, trees", [
    ("Ostrio-querceto a scotano, var. a terebinto", ["Ostrya carpinifolia", "Quercus pubescens", "Cotinus coggygria", "Pistacia terebinthus"]),
    ("Robinieto misto su castagneto dei suoli mesici", ["Robinia pseudoacacia"]),
    ("Neocolonizzazione esalpica tendente alla faggeta submontana con ostria", []),
    ("Lariceto in successione con pecceta", ["Larix decidua"]),
    ("Frassineto palustre di frassino meridionale", ["Fraxinus angustifolia"]),
    ("Carpino-frassineto maggiore dei terrazzi fluviali", ["Carpinus betulus", "Fraxinus excelsior"]),
    ("Abieti-piceo-faggeto dei suoli mesici montano", ["Fagus sylvatica", "Picea abies", "Abies alba"]),
    ("Pineta di pino nero montana con pino silvestre", ["Pinus nigra", "Pinus sylvestris"]),
    ("Querco-carpineto planiziale", ["Carpinus betulus"]),
])
def test_trees_are_read_from_forest_types(name, trees):
    assert woods_sources.trees_of(name) == woods_sources.FVG.trees(name, {}) == trees


@pytest.mark.parametrize("region, row, trees", [
    ("lombardia", dict(tip_rl="Orno-ostrieto tipico var. con faggio", categoria="Orno-ostrieti"),
     ["Fagus sylvatica", "Ostrya carpinifolia", "Fraxinus ornus"]),
    ("lombardia", dict(tip_rl="Querceto di rovere e/o farnia del pianalto", categoria="Querceti"), []),   # either oak
    ("lombardia", dict(tip_rl="Lariceto in successione con pecceta", categoria="Lariceti"), ["Larix decidua"]),
    ("lombardia", dict(tip_rl="Betuleti e Corileti non classificabili", categoria="Betuleti e Corileti"), []),
    ("lombardia", dict(tip_rl="Cespuglieti DUSAF", categoria="Non classificabile DUSAF"), None),
    ("trentino", dict(tipi_descr="faggeta con carpino nero"), ["Fagus sylvatica", "Ostrya carpinifolia"]),   # carPINO NERO is no pine
    ("trentino", dict(tipi_descr="pineta con faggio o specie nobili"), []),
    ("trentino", dict(tipi_descr="querceto di rovere (o cerro)"), ["Quercus petraea"]),
    ("veneto", dict(categoria="Formazioni antropogene", tipo="Robinieto", specifiche=""), ["Robinia pseudoacacia"]),
    ("veneto", dict(categoria="Formazioni antropogene", tipo="Formazione antropogena di conifere", specifiche="Pecceta su faggeta submontana tipica"), ["Picea abies"]),
    ("veneto", dict(categoria="Alnete", tipo="Alneta di ontano nero e/o bianco", specifiche=""), []),   # either alder
    ("veneto", dict(categoria="Mughete", tipo="Mugheta microterma", specifiche="non bosco"), ["Pinus mugo"]),
    ("piemonte", dict(ca_1="LC", tf_1="LC51X", vp_1=None), ["Larix decidua", "Pinus cembra"]),
    ("piemonte", dict(ca_1="LC", tf_1="LC51E", vp_1=None), ["Larix decidua"]),   # "var. a larice": nearly only larch
    ("piemonte", dict(ca_1="LC", tf_1="LC51B", vp_1="K"), ["Picea abies", "Larix decidua", "Pinus cembra"]),
    ("piemonte", dict(ca_1="QC", tf_1="QC10X", vp_1=None), []),
    ("piemonte", dict(ca_1="QC", tf_1="QC10D", vp_1=None), ["Carpinus betulus"]),
    ("piemonte", dict(ca_1="FA", tf_1="FA60X", vp_1="Z"), None),   # burnt
    ("liguria", dict(cod_catfor="CA", descr_cod0="CASTAGNETO ACIDOFILO var con pino silvestre e/o altre conifere"), ["Castanea sativa"]),
    ("liguria", dict(cod_catfor="PC", descr_cod0="PINETA INTERNA SU OFIOLITI DI PINO MARITTIMO"), ["Pinus pinaster"]),   # "su" the rock
    ("liguria", dict(cod_catfor="NA", descr_cod0="aree non classificabili antropizzate"), None),
    ("emilia", dict(nomeuso="Bosco", nometipo="Cerrete", nomecat="x", specie1="Quercus cerris - Cerro", specie2="Sorbus domestica - Sorbo domestico"),
     ["Cormus domestica", "Quercus cerris"]),
    ("emilia", dict(nomeuso="Parco, giardino", nometipo="Cerrete", nomecat="x", specie1="Quercus cerris - Cerro", specie2=""), None),
    ("lazio", dict(categoria="Cerreta", tipologia="Querceto a cerro e farnetto"), ["Quercus cerris", "Quercus conferta"]),
    ("lazio", dict(categoria="Ostrieto", tipologia="Orno-ostrieto e boscaglie a carpinella"), []),
])
def test_each_map_has_its_own_words(region, row, trees):
    source = woods_sources.SOURCES[region]
    read = source.read(row)
    assert (read and source.trees(read[0], row)) == trees


def test_sources_are_told_apart():
    sources = woods_sources.SOURCES.values()
    files = [name for s in sources for _, name in s.files]
    assert len({s.number for s in sources}) == len({s.credit for s in sources}) == len(sources) and len(set(files)) == len(files)
    assert all(s.page.startswith("https://") and s.credit.endswith(("(IODL 2.0)", "(CC BY 4.0)", "(Licence Ouverte 2.0)", "(no conditions apply)", "(NLOD 1.0)", "(dl-de/by-2-0)", "(CC0 1.0)", "(OGL Ontario 1.0)", "(OGL British Columbia 2.0)")) for s in sources)


def ring(west, south, east, north, clockwise=True):
    points = [(west, south), (west, north), (east, north), (east, south), (west, south)]
    return points if clockwise else points[::-1]


def shapefile(*shapes):
    """The bytes of a .shp file with these polygons, each a list of rings."""
    out = bytes(100)
    for number, rings in enumerate(shapes, 1):
        starts = [sum(map(len, rings[:i])) for i in range(len(rings))]
        body = struct.pack("<i4d2i", 5, 0, 0, 0, 0, len(rings), sum(map(len, rings))) + struct.pack(f"<{len(rings)}i", *starts)
        body += b"".join(struct.pack("<2d", *p) for r in rings for p in r)
        out += struct.pack(">2i", number, len(body) // 2) + body
    return out


def areas(rows, *shapes):
    records = import_woods.shp_records(shapefile(*shapes))
    return [(row, import_woods.shp_rings, record) for row, record in zip(rows, records, strict=True)]


FRIULI = dataclasses.replace(woods_sources.FVG, epsg=4326)
VENETO = dataclasses.replace(woods_sources.SOURCES["veneto"], epsg=4326)
BEECH_AND_SPRUCE = ring(11.10, 43.00, 11.11, 43.01)


def friuli():
    """Two woods: one of holm oak with a clearing and a second part, one of beech and spruce."""
    rows = [dict(nome_tipo="Lecceta con pino nero", nome_cat="FORMAZIONI COSTIERE", area="30"),
            dict(nome_tipo="Piceo-faggeto dei suoli xerici", nome_cat="PICEO-FAGGETI", area="12.4")]
    return areas(rows, [ring(11.00, 43.00, 11.03, 43.03), ring(11.01, 43.01, 11.02, 43.02, clockwise=False), ring(11.05, 43.00, 11.06, 43.01)],
                 [BEECH_AND_SPRUCE])


def veneto():
    """A beech wood, the same again as from the file of the next province, and one that Friuli's map has too."""
    beech, border = ring(11.20, 43.00, 11.21, 43.01), ring(11.101, 43.00, 11.111, 43.01)
    return areas([dict(categoria="Faggete", tipo="Faggeta submontana tipica", specifiche="", sup_ha=ha) for ha in ("80", "80", "81")], [beech], [beech], [border])


@pytest.fixture
def wooded(own, tmp_path):
    path = tmp_path / "woods.sqlite"
    result, = import_woods.load(path, [(FRIULI, friuli())]).values()
    assert result == dict(woods=2, hectares=42, with_trees=2, hectares_with_trees=42, unknown={})
    assert not path.with_suffix(".new").exists()
    service.app.state.woods = woods_store.Woods(path)
    return own


def test_the_wood_a_point_is_in(wooded):
    def wood(lon, lat):
        return trees(wooded, lat=lat, lon=lon)[0]["wood"]
    assert wood(11.005, 43.005) == dict(type="Lecceta con pino nero", category="Formazioni costiere",
                                        species=["Pinus nigra", "Quercus ilex"], region="Friuli Venezia Giulia", credit=FRIULI.credit)
    assert wood(11.015, 43.015) is None        # in the clearing
    assert wood(11.04, 43.005) is None         # between the two parts
    assert wood(11.055, 43.005)["type"] == "Lecceta con pino nero"
    assert wood(11.105, 43.005)["species"] == ["Fagus sylvatica", "Picea abies"]
    data, _ = trees(wooded, lat=43.005, lon=11.005)
    credit = data["attribution"][-1]
    assert (credit["name"], credit["url"], credit["short"], credit["licences"]) == (FRIULI.credit, FRIULI.page, FRIULI.region, ["IODL 2.0"])
    assert "IODL 2.0" in [t["licence"] for t in data["terms"]]


def test_species_with_woods_say_so(wooded):
    data, rows = species(wooded)
    assert rows["Quercus ilex"]["woods_ha"] == 30 and "woods_ha" not in rows["Quercus conferta"]
    assert data["attribution"][-1]["name"] == FRIULI.credit
    assert "woods" in species(wooded, area="EUROPE")[0]["layers"]
    assert "woods" not in species(wooded, area="ES")[0]["layers"]


def test_explore_forest_outlines_and_details(wooded):
    maps = wooded.get("/api/v1/forests").json()
    assert maps["regions"][0]["name"] == FRIULI.region
    z = maps["layer"]["minzoom"]
    x, y = (int(value * 2**z) for value in build_data.mercator(11.005, 43.005))
    tile = wooded.get(maps["layer"]["tiles"].format(z=z, x=x, y=y))
    features = mapbox_vector_tile.decode(tile.content)["forests"]["features"]
    wood = wooded.get("/api/v1/forests/at", params=dict(lon=11.005, lat=43.005)).json()
    assert wood["id"] in {feature["properties"]["wood"] for feature in features}
    assert wooded.get(f"/api/v1/forests/{wood['id']}").json() == wood
    assert wood["species"] == ["Pinus nigra", "Quercus ilex"]
    assert wood["hectares"] == 30
    assert wooded.get("/api/v1/forests/at", params=dict(lon=11.015, lat=43.015)).json() is None


def test_forest_mode_without_maps(own):
    maps = own.get("/api/v1/forests").json()
    assert maps["layer"] is None
    assert maps["regions"] == []
    assert own.get("/api/v1/forests/1").status_code == 404


def test_wood_tiles_keep_clearings_and_parts(wooded):
    layer = species(wooded)[0]["layers"]["woods"]
    n = 2**11
    mx, my = build_data.mercator(11.015, 43.015)
    r = wooded.get(layer["tiles"].format(z=11, x=int(mx * n), y=int(my * n), species="Quercus ilex"))
    assert r.status_code == 200
    feature, = mapbox_vector_tile.decode(r.content, default_options=dict(y_coord_down=True))["woods"]["features"]
    assert feature["properties"] == dict(type="Lecceta con pino nero") and feature["geometry"]["type"] == "MultiPolygon"
    assert sorted(len(polygon) for polygon in feature["geometry"]["coordinates"]) == [1, 2]
    outer, clearing = next(p for p in feature["geometry"]["coordinates"] if len(p) == 2)
    x0, y0 = build_data.mercator(11.0, 43.03)
    assert min(x for x, _ in outer) == pytest.approx((x0 * n - int(mx * n)) * 4096, abs=2)
    assert min(y for _, y in outer) == pytest.approx((y0 * n - int(my * n)) * 4096, abs=2)
    assert len(clearing) == 5
    assert wooded.get(layer["tiles"].format(z=11, x=0, y=0, species="Quercus ilex")).status_code == 204
    assert wooded.get(layer["tiles"].format(z=5, x=16, y=11, species="Quercus ilex")).status_code == 204
    assert wooded.get(layer["tiles"].format(z=11, x=5000, y=0, species="Quercus ilex")).status_code == 404


def test_a_wood_larger_than_the_tile_is_cut_to_it(wooded):
    n = 2**13
    mx, my = build_data.mercator(11.005, 43.005)
    r = wooded.get(f"/api/v1/woods/13/{int(mx * n)}/{int(my * n)}.mvt", params=dict(species="Quercus ilex"))
    feature, = mapbox_vector_tile.decode(r.content, default_options=dict(y_coord_down=True))["woods"]["features"]
    polygons = feature["geometry"]["coordinates"] if feature["geometry"]["type"] == "MultiPolygon" else [feature["geometry"]["coordinates"]]
    assert all(-64 <= v <= 4160 for p in polygons for line in p for point in line for v in point)


def test_each_map_can_be_loaded_alone(wooded, tmp_path):
    path = tmp_path / "woods.sqlite"
    for _ in range(2):   # loading it again replaces it
        result, = import_woods.load(path, [(VENETO, veneto())]).values()
        assert (result["woods"], result["repeated"], result["hectares"]) == (2, 1, 161)
        woods = service.app.state.woods = woods_store.Woods(path)
        assert woods.rows("SELECT source, count(*) FROM woods GROUP BY 1") == [(1, 2), (2, 1)]   # Friuli's wood is not counted twice
        assert woods.rows("SELECT count(*) FROM shapes WHERE id >> 32 = 13") == woods.rows("SELECT count(*) FROM boxes") == [(3,)]
    assert woods.of("Fagus sylvatica", "IT")[0] == 92 and [s["region"] for s in woods.of("Fagus sylvatica", "IT")[1]] == ["Friuli Venezia Giulia", "Veneto"]
    assert woods.at(43.005, 11.205)["region"] == "Veneto" and woods.at(43.005, 11.105)["region"] == "Friuli Venezia Giulia"
    assert woods.at(43.015, 11.015) is None and woods.at(43.005, 11.005)["species"] == ["Pinus nigra", "Quercus ilex"]
    data, rows = species(wooded)
    assert rows["Quercus ilex"]["woods_in"] == ["Friuli Venezia Giulia"] and VENETO.credit not in [a["name"] for a in data["attribution"]]
    assert [r["name"] for r in data["layers"]["woods"]["regions"]] == ["Friuli Venezia Giulia", "Veneto"]


def test_stored_tiles_are_those_that_would_be_drawn(wooded):
    woods = service.app.state.woods
    stored = woods.rows("SELECT species, z, x, y, data FROM tiles")
    assert {z for _, z, *_ in stored} == {7, 8, 9} and all(woods.draw(*tile) == woods.tile(*tile) == data for *tile, data in stored)


def test_a_file_of_another_layout_is_ignored_and_not_added_to(wooded, tmp_path, capsys):
    path = tmp_path / "woods.sqlite"
    db = sqlite3.connect(path)
    db.execute("PRAGMA user_version = 0")
    db.close()
    before = path.read_bytes()
    woods = service.app.state.woods = woods_store.Woods(path)
    assert woods.at(43.005, 11.005) is None and "import_woods" in capsys.readouterr().out and "woods_ha" not in species(wooded)[1]["Quercus ilex"]
    with pytest.raises(ValueError, match="another version"):
        import_woods.load(path, [(VENETO, veneto())])
    assert path.read_bytes() == before


def test_outlines_are_packed_to_the_grid_of_their_level():
    shape = [[[(5, 1000), (-3, 7), (1 << 26, 64), (5, 1000)], [(8, 8), (16, 8), (8, 16)]], [[(0, 0), (1, 1), (2, 0)]]]
    assert woods_store.unpack(woods_store.pack(shape, 14)) == shape
    for level in (7, 10, 13):
        half = 1 << 14 - level >> 1
        points = lambda s: [p for polygon in s for ring in polygon for p in ring]
        assert all(abs(a - b) <= half for p, q in zip(points(shape), points(woods_store.unpack(woods_store.pack(shape, level))), strict=True) for a, b in zip(p, q))


def test_maps_are_read_from_geopackages_and_nested_zips(tmp_path):
    outer, hole = ring(0, 0, 100, 100), ring(10, 10, 20, 20)   # both clockwise: a GeoPackage does not say which way they turn
    polygon = struct.pack("<BII", 1, 3, 2) + b"".join(struct.pack("<I10d", 5, *(v for p in r for v in p)) for r in (outer, hole))
    blob = b"GP\0\3" + struct.pack("<i4d", 32632, 0, 100, 0, 100) + struct.pack("<BII", 1, 6, 1) + polygon
    db = sqlite3.connect(tmp_path / "map.gpkg")
    db.executescript("""CREATE TABLE gpkg_contents(table_name, data_type, srs_id); INSERT INTO gpkg_contents VALUES('m', 'features', 32632);
                        CREATE TABLE gpkg_geometry_columns(table_name, column_name); INSERT INTO gpkg_geometry_columns VALUES('m', 'geom');
                        CREATE TABLE m(geom BLOB, TF_1 TEXT)""")
    db.execute("INSERT INTO m VALUES(?, 'FA60X')", (blob,))
    db.commit()
    piemonte = dataclasses.replace(woods_sources.SOURCES["piemonte"], files=[("", "map.gpkg")])
    (row, decode, data), = import_woods.areas_of(piemonte, tmp_path)
    assert row["tf_1"] == "FA60X" and [import_woods.signed_area(r) for r in decode(data)] == [-10000, 100]
    with pytest.raises(ValueError, match="EPSG:32632"):
        list(import_woods.areas_of(dataclasses.replace(piemonte, epsg=25832), tmp_path))

    header = struct.pack("<4xIHH20x", 1, 65, 11) + b"CATEGORIA\0\0C" + bytes(4) + b"\x0a" + bytes(15) + b"\r"
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, "w") as z:
        for ending, content in dict(prj=b'PROJCS["Monte Mario / Italy zone 1"]', dbf=header + b" Faggete   ", shp=shapefile([outer])).items():
            z.writestr(f"bl.{ending}", content)
    with zipfile.ZipFile(tmp_path / "map.zip", "w") as z:
        z.writestr("maps/BL.zip", inner.getvalue())
    source = dataclasses.replace(VENETO, files=[("", "map.zip")])
    (row, decode, data), = import_woods.areas_of(source, tmp_path)
    assert row == dict(categoria="Faggete", file="map.zip") and decode(data) == [outer]
    with pytest.raises(ValueError, match="coordinates"):
        list(import_woods.areas_of(dataclasses.replace(source, grid="Italy_2"), tmp_path))


def test_france_names_a_tree_only_where_one_species_is_meant():
    france = woods_sources.SOURCES["france"]
    assert len({name for _, name in france.files}) == 96

    def trees(essence, department="038", kind="Forêt fermée", code="FF"):
        row = dict(tfv=kind, code_tfv=code, tfv_g11="x", essence=essence, file=f"BDFORET_2-0__SHP_LAMB93_D{department}_2014-04-01.7z")
        return france.read(row) and france.trees(kind, row)

    assert trees("Hêtre") == ["Fagus sylvatica"] and trees("Pin d\x92Alep") == ["Pinus halepensis"]
    assert trees("Mélèze") == ["Larix decidua"] and trees("Mélèze", "019") == []
    assert trees("Chênes sempervirents", "084") == ["Quercus ilex"] and trees("Chênes sempervirents", "083") == []
    assert trees("Sapin, épicéa") == trees("Chênes décidus") == trees("Feuillus") == []
    assert trees("NC", kind="Lande", code="LA4") is None and trees("NR", kind="Forêt fermée sans couvert arboré") is None


def test_spain_names_up_to_three_species_and_no_groups():
    spain = woods_sources.SOURCES["spain"]
    trees = lambda *codes: spain.trees("x", dict(zip(("id_sp1", "id_sp2", "id_sp3"), codes)))
    assert trees("24", "45", "0") == ["Pinus halepensis", "Quercus ilex"] and trees("245", "45", "20") == ["Quercus ilex"] and trees("57", "0", "0") == []
    assert all(re.fullmatch(r"[A-Z][a-z]+ [a-z-]+", name) for name in woods_sources.SPAIN.values())
    assert len(spain.files) == sum(-(-n // 5000) for n in woods_sources.SPAIN_WOODS.values()) and sum(woods_sources.SPAIN_WOODS.values()) == 911383


def test_romania_names_only_the_trees_of_every_wood_of_a_habitat(tmp_path):
    romania = woods_sources.SOURCES["romania"]

    def trees(code):
        row = dict(id_localid=code)
        return romania.read(row) and romania.trees(romania.read(row)[0], row)

    assert trees("91V0") == ["Fagus sylvatica"] and trees("9170") == ["Quercus petraea", "Carpinus betulus"]
    assert trees("91M0") == trees("92A0") == trees("9420") == [] and trees("92D0") is None   # one oak or another; willow or poplar; "și/sau"; shrubs
    assert all(re.fullmatch(r"[A-Z][a-z]+ [a-z]+", t) for _, named in woods_sources.ROMANIA.values() for t in named)
    assert romania.files[-1][1] == "romania-habitate-37000.json"

    square = [[5400000, 2600000], [5400000, 2601000], [5401000, 2601000], [5401000, 2600000], [5400000, 2600000]]
    page = dict(spatialReference=dict(wkid=3035), features=[
        dict(attributes=dict(objectid=1, id_localid="9410"), geometry=dict(rings=[square])), dict(attributes=dict(objectid=2, id_localid="9410"))])

    def load(**changes):
        (tmp_path / "x.json").write_text(json.dumps(page | changes))
        return import_woods.load(tmp_path / "woods.sqlite", [(romania, import_woods.areas_of(dataclasses.replace(romania, files=[("", "x.json")]), tmp_path))])

    assert load() == dict(Romania=dict(woods=1, hectares=100, with_trees=1, hectares_with_trees=100, empty=1, unknown={}))
    for wrong, changes in (("full", dict(exceededTransferLimit=True)), ("EPSG", dict(spatialReference=dict(wkid=4258)))):
        with pytest.raises(ValueError, match=wrong):
            load(**changes)
    (tmp_path / "x.json").write_text('{"error": {"code": 500}}')
    with pytest.raises(ValueError, match="no areas"):
        list(import_woods.areas_of(dataclasses.replace(romania, files=[("", "x.json")]), tmp_path))


def test_satellite_maps_say_so_and_name_no_groups():
    germany, nrw, thueringen = (woods_sources.SOURCES[name] for name in ("germany", "nrw", "thueringen"))
    named = lambda source: {source.read(row)[0][10:-21]: source.trees("x", row) for row in ({"class": n} for n in source.raster.classes.values())}
    assert all(source.read({"class": 2})[0] == f"Dominant: {tree} (satellite estimate)" for source, tree in ((germany, "spruce"), (nrw, "beech")))
    assert {kind for kind, trees in named(germany).items() if not trees} == {"Douglas fir, often mistaken for spruce", "alder, often mistaken", "larch", "oak", "birch", "other broadleaves"}
    assert named(nrw)["spruce"] == named(germany)["spruce"] == ["Picea abies"] and named(nrw)["oak"] == []
    assert germany.raster.classes[0] == 1 and 666 not in germany.raster.classes and nrw.raster.classes[9] == 8   # 666: canopy lost; 9: spruce
    sweden = woods_sources.SOURCES["sweden"]
    assert named(sweden)["pine and spruce"] == ["Pinus sylvestris", "Picea abies"] and [k for k, trees in named(sweden).items() if trees] == ["pine", "spruce", "pine and spruce"]
    assert sweden.raster.classes[121] == 1 and sweden.raster.classes[23] == 8 and not {118, 128} & set(sweden.raster.classes)   # clear-cuts
    stand = dict(ba_kurz="TEI", klartext="Eiche > 120 Jahre", area=25000)
    assert (thueringen.read(stand)[0], thueringen.trees("x", stand), thueringen.hectares(stand)) == ("Eiche > 120 Jahre", ["Quercus petraea"], 2.5)
    assert thueringen.trees("x", dict(ba_kurz="EI")) == [] and all(re.fullmatch(r"[A-Z][a-z]+ [a-z]+", name) for name in woods_sources.THUERINGEN.values())


@pytest.mark.skipif(not shutil.which("gdal"), reason="needs GDAL")
def test_a_raster_becomes_woods_without_specks(tmp_path):
    pixels = [[7 if x < 30 else 0 for x in range(60)] for _ in range(60)]                          # wood on the left half, 300 m wide
    for x, y, value in [(10, 10, 3), (45, 10, 7), (46, 10, 7), (10, 40, 0), (50, 50, 666)]:
        pixels[y][x] = value
    grid = "ncols 60\nnrows 60\nxllcorner 4320000\nyllcorner 3210000\ncellsize 10\n"
    (tmp_path / "map.asc").write_text(grid + "\n".join(" ".join(map(str, row)) for row in pixels))
    raster_woods.run("gdal_translate", "-q", "-a_srs", "EPSG:3035", tmp_path / "map.asc", tmp_path / "map.tif")
    source = dataclasses.replace(woods_sources.SOURCES["germany"], files=[("", "map.tif")], raster=raster_woods.Raster({7: 2}))
    (row, decoder, blob), = import_woods.areas_of(source, tmp_path)
    (outer, *holes), = [decoder(blob)]
    assert source.trees("x", row) == ["Picea abies"] and not holes and abs(import_woods.signed_area(outer)) == 300 * 600
    assert not [p for p in tmp_path.iterdir() if p.is_dir()]


def test_quebec_joins_the_species_of_the_main_storey(tmp_path):
    quebec = woods_sources.SOURCES["quebec"]
    db = sqlite3.connect(tmp_path / "CARTE_ECO_MAJ_31G.gpkg")
    db.executescript("""CREATE TABLE gpkg_contents(table_name, data_type, srs_id); CREATE TABLE gpkg_geometry_columns(table_name, column_name, srs_id);
        INSERT INTO gpkg_contents VALUES('pee_maj_31g', 'features', 32198), ('meta_maj_31g', 'features', 32198), ('essence_maj_31g', 'attributes', 0);
        INSERT INTO gpkg_geometry_columns VALUES('pee_maj_31g', 'geom', 32198), ('meta_maj_31g', 'geom', 32198);
        CREATE TABLE pee_maj_31g(fid INTEGER PRIMARY KEY, geom, geoc_maj, type_couv, et_domi, superficie);
        CREATE VIRTUAL TABLE rtree_pee_maj_31g_geom USING rtree(id, minx, maxx, miny, maxy);
        CREATE TABLE essence_maj_31g(geoc_maj, etage, essence, st_ess_pc);
        INSERT INTO pee_maj_31g VALUES(1, x'00', 'a', 'M', NULL, 5), (2, x'00', 'b', 'F', 'INF', 6), (3, x'00', 'c', NULL, NULL, 7), (4, x'00', 'd', 'R', NULL, 8);
        INSERT INTO essence_maj_31g VALUES('a', 'SUP', 'ES', 30), ('a', 'SUP', 'PU', 60), ('a', 'SUP', 'BJ', 10), ('a', 'INF', 'HG', 100),
            ('b', 'SUP', 'BP', 100), ('b', 'INF', 'EO', 100), ('d', 'SUP', 'RX', NULL);
        INSERT INTO rtree_pee_maj_31g_geom SELECT fid, 9000 * fid, 9000 * fid + 9, -500000, -499990 FROM pee_maj_31g""")
    db.close()
    with zipfile.ZipFile(tmp_path / "CARTE_ECO_MAJ_31G_GPKG.zip", "w") as z:
        z.write(tmp_path / "CARTE_ECO_MAJ_31G.gpkg", "CARTE_ECO_MAJ_31G.gpkg")
    rows = [row for row, _, _ in import_woods.areas_of(dataclasses.replace(quebec, files=[("", "CARTE_ECO_MAJ_31G_GPKG.zip")]), tmp_path)]
    assert [(quebec.read(row)[0], quebec.trees("x", row), quebec.hectares(row)) for row in rows] == [
        ("Peuplement mélangé à pruche du Canada", ["Tsuga canadensis", "Acer saccharum"], 5), ("Peuplement feuillu à érable rouge", ["Acer rubrum"], 6), ("Peuplement résineux", [], 8)]
    assert quebec.trees("x", dict(trees="SE:70,EP:30")) == ["Abies balsamea", "Picea glauca"]
    assert len(quebec.files) == 53 and not set(woods_sources.QUEBEC) & set(woods_sources.QUEBEC_GROUPS)
    assert all(re.fullmatch(r"[A-Z][a-z]+ [a-z]+", name) and "\n" not in french for name, french in woods_sources.QUEBEC.values())
    assert not [p for p in tmp_path.iterdir() if p.is_dir()]   # the unpacked map is gone


def test_finland_names_the_main_species_and_those_with_a_fifth_of_the_timber():
    finland = woods_sources.SOURCES["finland"]
    assert len({name for _, name in finland.files}) == 19

    def wood(main, volumes, group="1", stage="03"):
        kind = finland.read(dict(maintreespecies=main, volumes=volumes, maingroup=group, developmentclass=stage))
        return kind and (kind[0], finland.trees(kind[0], {}))

    assert wood("1", "1:45 2:10 2:10 29:20 3:15") == ("Mänty, kuusi, lehtipuu", ["Pinus sylvestris", "Picea abies"])
    assert wood("2", "1:80 2:20") == ("Kuusi, mänty", ["Picea abies", "Pinus sylvestris"]) and wood("3", None) == ("Rauduskoivu", ["Betula pendula"])
    assert wood("29", "29:90 1:10") == ("Lehtipuu", []) and wood("27", "27:5 3:5") == ("Visakoivu, rauduskoivu", ["Betula pendula"])
    assert wood("1", "1:9", group="3") is wood("1", "1:9", stage="A0") is wood(None, None) is None


def test_neighbouring_stands_of_a_type_become_one_wood(tmp_path):
    """Three stands in a row: pine, pine, spruce."""
    rows = [("1", [(0, 0), (0, 100), (100, 100), (100, 0)]), ("1", [(100, 0), (100, 100), (200, 100), (200, 0)]),
            ("2", [(200, 0), (200, 100), (300, 100), (300, 0)])]
    db = sqlite3.connect(tmp_path / "map.gpkg")
    db.executescript("""CREATE TABLE gpkg_contents(table_name, data_type, srs_id); INSERT INTO gpkg_contents VALUES('stand', 'features', 3067);
        CREATE TABLE gpkg_geometry_columns(table_name, column_name); INSERT INTO gpkg_geometry_columns VALUES('stand', 'geometry');
        CREATE TABLE stand(id INTEGER PRIMARY KEY, standid, area, geometry); CREATE TABLE growthplacedata(standid, maingroup);
        CREATE TABLE treestand(standid, treestandid, treestandclass, developmentclass, maintreespecies);
        CREATE TABLE treestratum(treestandid, storey, treespecies, volume);
        CREATE VIRTUAL TABLE rtree_stand_geometry USING rtree(id, minx, maxx, miny, maxy)""")
    for i, (main, ring) in enumerate(rows, 1):
        points = [v for p in (*ring, ring[0]) for v in p]
        blob = b"GP\0\1" + struct.pack("<iBIII", 3067, 1, 3, 1, len(points) // 2) + struct.pack(f"<{len(points)}d", *points)
        db.execute("INSERT INTO stand VALUES(?,?,1,?)", (i, 70 + i, blob))
        db.execute("INSERT INTO growthplacedata VALUES(?,'1')", (70 + i,))
        db.executemany("INSERT INTO treestand VALUES(?,?,?,'03',?)", [(70 + i, 10 * i, "2", main), (70 + i, 10 * i + 1, "3", "3")])
        db.executemany("INSERT INTO treestratum VALUES(?,?,?,?)", [(10 * i, "1", main, 50), (10 * i, "2", "4", 90), (10 * i + 1, "1", "4", 90)])
        db.execute("INSERT INTO rtree_stand_geometry VALUES(?,?,?,0,100)", (i, ring[0][0], ring[-1][0]))
    db.commit()
    with zipfile.ZipFile(tmp_path / "map.zip", "w") as z:
        z.write(tmp_path / "map.gpkg", "MV_x.gpkg")
    finland = dataclasses.replace(woods_sources.SOURCES["finland"], files=[("", "map.zip")])
    pine, spruce = import_woods.areas_of(finland, tmp_path)
    assert finland.read(pine[0]) == ("Mänty", "") and pine[0]["area"] == 2 and finland.read(spruce[0]) == ("Kuusi", "")
    ring, = pine[1](pine[2])
    assert import_woods.signed_area(ring) == -20000 and set(ring) == {(0, 0), (0, 100), (100, 100), (200, 100), (200, 0), (100, 0)}
    assert len(list(import_woods.areas_of(dataclasses.replace(finland, joined=False), tmp_path))) == 3
    with pytest.raises(ValueError, match="EPSG:3067"):
        list(import_woods.areas_of(dataclasses.replace(finland, epsg=25832), tmp_path))
    assert not [p for p in tmp_path.iterdir() if p.is_dir()]   # the unpacked file is gone


def test_slovakia_joins_the_storeys_of_each_stand(tmp_path):
    storeys = [("a", 30, "", "SM", 100, "", 0), ("a", 70, "", "BK", 90, "JD", 10), ("a", 0, "", "BO", 100, "", 0),   # the last: trees left over, without area
               ("b", 5, "108", "JS", 60, "TB", 40), ("c", 5, "511", "JS", 60, "DS", 40), ("d", 5, "511", "", 0, "", 0)]
    columns = ["IDPS", "VYM", "HSLT", *(f"{c}{i}" for i in range(1, 9) for c in ("DR", "ZS"))]
    with zipfile.ZipFile(tmp_path / "sk-opis-2025.zip", "w") as z:
        z.writestr("opis.csv", "\r\n".join(";".join(map(str, [*row, *[""] * (len(columns) - len(row))])) for row in [columns, *storeys]).encode("cp1250"))
    header = struct.pack("<4xIHH20x", 5, 65, 2) + b"IDPS".ljust(11, b"\0") + b"C" + bytes(4) + b"\x01" + bytes(15) + b"\r"
    with zipfile.ZipFile(tmp_path / "sk-jprl-2025.zip", "w") as z:
        for ending, content in dict(prj=b'PROJCS["S-JTSK_Krovak_East_North"]', dbf=header + b" a b c d  ", shp=shapefile(*[[ring(0, 0, 100, 100)]] * 5)).items():
            z.writestr(f"JPRL.{ending}", content)
    slovakia = woods_sources.SOURCES["slovakia"]
    rows = [row for row, _, _ in import_woods.areas_of(slovakia, tmp_path)]
    assert rows[0]["trees"] == "BK:63,SM:30,JD:7"
    assert [(slovakia.read(row) or [None])[0] for row in rows] == [
        "Lesný porast, hlavná drevina buk lesný", *["Lesný porast, hlavná drevina jaseň štíhly"] * 2, None, None]   # d is bare, the last is no stand
    assert [slovakia.trees("x", row) for row in rows[:3]] == [["Fagus sylvatica", "Picea abies"], [], ["Fraxinus excelsior", "Quercus robur"]]
    assert not set(woods_sources.SLOVAKIA) & set(woods_sources.SLOVAKIA_GROUPS)
    assert all(re.fullmatch(r"[A-Z][a-z]+ [a-z]+", name) and "\n" not in slovak for name, slovak in woods_sources.SLOVAKIA.values())


def test_records_that_mark_no_place_or_no_tree_are_left_out():
    row = dict(genus="Platycladus", species="Platycladus orientalis", countrycode="US", datasetkey="d1", lat="36.8", lon="-121.85", license="CC0_1_0", records="1")
    assert import_gbif.usable(row) and not import_gbif.usable(row | dict(datasetkey="e0b59ee7-19ae-4eb0-9217-33317fb50d47"))   # DNA in sea water
    assert not import_gbif.usable(row | dict(lat="28.0", lon="-82.0")) and import_gbif.usable(row | dict(lat="28.0", lon="-82.01"))   # "Florida"


def test_portugal_names_the_tree_of_a_class_and_no_groups():
    portugal = woods_sources.SOURCES["portugal"]
    trees = lambda name: portugal.trees(*[portugal.read(dict(cos25v1_n4_l=name))[0], {}])
    assert trees("Florestas de sobreiro") == trees("Superfícies silvopastoris de sobreiro") == ["Quercus suber"]
    assert trees("Florestas de pinheiro bravo") == ["Pinus pinaster"] and trees("Superfícies agrossilvícolas de pinheiro manso") == ["Pinus pinea"]
    assert trees("Florestas de outros carvalhos") == trees("Florestas de outras resinosas") == trees("Florestas de acácias") == []


def test_iceland_names_genera_of_one_species_and_leaves_scrub_out():
    iceland = woods_sources.SOURCES["iceland"]

    def wood(*codes):
        row = {f"yfirtegund{i}": code for i, code in enumerate(codes, 1)}
        kind, _ = iceland.read(row)
        return kind, iceland.trees(kind, row)

    assert wood("L", "G", "B") == ("Ræktað skóglendi: lerki, greni, birki", ["Larix sibirica", "Betula pubescens"])   # spruce may be of several species
    assert wood("F", "F", None) == ("Ræktað skóglendi: fura", ["Pinus contorta"])
    assert wood(None, None, None) == wood("0", "", None) == ("Ræktað skóglendi: tegund óskráð", [])
    natural = lambda kind: iceland.read(dict(grodurfelag_text=kind))
    assert natural("Birkiskógur") == ("Birkiskógur", "") and iceland.trees("Birkiskógur", {}) == ["Betula pubescens"]
    assert natural("Birkikjarr") is natural(None) is None


def test_norway_names_spruce_only_where_no_other_is_planted():
    norway = woods_sources.SOURCES["norway"]
    trees = lambda kind, komid, gran=0, furu=0: norway.trees("x", dict(treslag=kind, komid=komid, gran=gran, furu=furu))
    assert trees(1, 3403) == trees(1, 301) == trees(1, 1833) == ["Picea abies"] and trees(1, 4601) == trees(1, 1804) == trees(1, 5503) == []
    assert trees(3, 5001) == ["Picea abies", "Pinus sylvestris"] and trees(3, 1103) == trees(2, 3403) == ["Pinus sylvestris"] and trees(5, 3403) == []
    assert trees(4, 3403) == [] and trees(4, 3403, gran=1) == ["Picea abies"] and trees(4, 4601, 1, 1) == ["Pinus sylvestris"]
    assert len(norway.files) == 15 and "/56_25835_" in norway.files[-1][0] and "/18_25833_" in norway.files[3][0]


def test_stands_of_ontario_and_british_columbia_name_their_trees():
    read, trees = woods_sources.stands_of(woods_sources.ONTARIO, woods_sources.CANADA_GROUPS["ontario"])
    row = dict(comp="Bf  20Sb  50PO  20Cw  10")
    assert read(row) == ("Forest, leading species black spruce", "") and trees("", row) == ["Picea mariana", "Abies balsamea"]   # cedar has too little, PO is a group
    assert read(dict(comp="PO 100")) == ("Forest, leading species poplar", "") and read(dict(comp=" ")) is None
    # British Columbia has stands with species but no shares: only the leading one counts.
    db, columns = sqlite3.connect(":memory:"), [f"SPECIES_{kind}_{i}" for i in range(1, 7) for kind in ("CD", "PCT")]
    db.execute(f"CREATE TABLE stands({', '.join(columns)})")
    db.executemany(f"INSERT INTO stands VALUES({', '.join('?' * 12)})", [("FDC", None, "HW", None, *[None] * 8), ("SX", 60.0, "BL", 30.0, "AT", 10.0, *[None] * 6)])
    comps = [dict(comp=c) for c, in db.execute(woods_sources.BC_FORESTS.partition(" AS comp")[0] + " FROM stands")]
    read, trees = woods_sources.stands_of(woods_sources.BRITISH_COLUMBIA, woods_sources.CANADA_GROUPS["bc"])
    assert [(read(r)[0][24:], trees("", r)) for r in comps] == [("coastal Douglas-fir", ["Pseudotsuga menziesii"]), ("hybrid spruce", ["Abies lasiocarpa"])]
    for table, groups in ((woods_sources.ONTARIO, "ontario"), (woods_sources.BRITISH_COLUMBIA, "bc")):
        assert not set(table) & set(woods_sources.CANADA_GROUPS[groups])
        assert all(re.fullmatch(r"[A-Z][a-z]+ [a-z]+", species) and "\n" not in english for english, species in table.values())


@pytest.mark.skipif(not shutil.which("gdal") or not shutil.which("ogr2ogr"), reason="needs GDAL 3.11 or later")
def test_large_inventories_are_thinned_in_parts_and_then_joined(tmp_path):
    wavy = [(500 + (3 if i % 2 else 0), i * 4.0) for i in range(251)]   # the border of two stands, a point every 4 m
    left, right = [(0, 0), *wavy, (0, 1000), (0, 0)], [(1000, 0), *wavy, (1000, 1000), (1000, 0)]
    shape = lambda ring: dict(type="Polygon", coordinates=[ring])
    stands = [dict(type="Feature", properties=dict(sheet=sheet, comp=comp), geometry=shape(ring))
              for sheet, comp, ring in (("a", "Sb 100", left), ("a", "Sb 100", right), ("b", "Pj 100", left))]
    (tmp_path / "x.json").write_text(json.dumps(dict(type="FeatureCollection", features=stands)))
    subprocess.run(["ogr2ogr", tmp_path / "x.gdb", tmp_path / "x.json", "-f", "OpenFileGDB", "-a_srs", "EPSG:3005", "-nln", "stands", "-lco", "GEOMETRY_NAME=Shape",
                    "-nlt", "MULTIPOLYGON"], check=True)
    with zipfile.ZipFile(tmp_path / "x.gdb.zip", "w") as z:
        for f in (tmp_path / "x.gdb").iterdir():
            z.write(f, f"x.gdb/{f.name}")
        z.writestr("x.gdb/stray.shp", b"")   # as in Ontario's Trout Lake
    shutil.rmtree(tmp_path / "x.gdb")
    source = dataclasses.replace(woods_sources.SOURCES["ontario"], files=[("", "x.gdb.zip")], epsg=3005, parts=("a", "b"), layers={"x.gdb.zip": "stands"},
                                 sql=f"SELECT comp, {woods_sources.CANADA_SQUARE} FROM {{layer}} WHERE sheet = '{{part}}'")
    found = [(row["comp"], decode(data)) for row, decode, data in import_woods.areas_of(source, tmp_path)]
    assert [(comp, len(rings), round(-sum(map(import_woods.signed_area, rings)))) for comp, rings in found][0] == ("Sb 100", 1, 1_000_000)   # no seam is left
    assert found[1][0] == "Pj 100" and len(found[1][1][0]) < 20   # the waves of 3 m are gone
    assert sorted(p.name for p in tmp_path.iterdir()) == ["x.gdb.a.gpkg", "x.gdb.b.gpkg", "x.gdb.zip", "x.json"]


@pytest.mark.skipif(not shutil.which("ogr2ogr"), reason="needs ogr2ogr")
def test_ogr2ogr_joins_the_neighbours_of_a_kind(tmp_path):
    square = lambda x, height=90, kind=1: dict(type="Feature", properties=dict(komid=3403, srtreslagsam=kind, gran_prosent=80.0, furu_prosent=20.0, srhoydem=height),
                                               geometry=dict(type="Polygon", coordinates=[[[x, 60], [x, 60.01], [x + 0.01, 60.01], [x + 0.01, 60], [x, 60]]]))
    # Two spruce stands side by side, one apart, a pine stand, a felled one.
    stands = [square(11), square(11.01), square(11.05), square(11.02, kind=2), square(11.03, height=0)]
    stands.append(square(11.005))   # crosses itself, on both of the first
    stands[-1]["geometry"]["coordinates"] = [[[11.005, 60.002], [11.015, 60.008], [11.015, 60.002], [11.005, 60.008], [11.005, 60.002]]]
    (tmp_path / "map.json").write_text(json.dumps(dict(type="FeatureCollection", name="sr16", features=stands)))
    source = dataclasses.replace(woods_sources.SOURCES["norway"], files=[("", "map.json")],
                                 sql=woods_sources.NORWAY.replace("geo\n", "geometry\n"))
    found = sorted((*source.read(row), round(import_woods.outline(source.epsg, (decode, data))[2])) for row, decode, data in import_woods.areas_of(source, tmp_path))
    assert found == [("Furudominert", "", 62), ("Grandominert", "", 62), ("Grandominert", "", 124)]


def test_czechia_names_no_tree_for_managed_beech_woods_and_waits_for_its_files(tmp_path):
    czechia = woods_sources.SOURCES["czechia"]
    trees = lambda code: czechia.trees("x", dict(kod=code))
    assert czechia.read(dict(kod="D116")) == ("Smrčiny nepřírodní", "") and czechia.read(dict(kod="B111")) is None   # arable land
    assert trees("D116") == trees("D126") == ["Picea abies"] and trees("D124") == ["Fagus sylvatica"] and trees("D112") == trees("D122") == []
    assert len({name for _, name in czechia.files}) == 14
    with pytest.raises(ValueError, match="need a login.*Praha_KVES_2025.zip"):
        next(import_woods.areas_of(czechia, tmp_path))
    assert import_woods.to_download(woods_sources.SOURCES["spain"], tmp_path) == []   # fetched by the importer itself


@pytest.mark.skipif(not shutil.which("bsdtar"), reason="needs bsdtar")
def test_a_7z_archive_is_read_as_a_zip_is(tmp_path):
    for ending in ("prj", "dbf", "shp"):
        (tmp_path / f"m.{ending}").write_bytes(ending.encode())
    subprocess.run(["bsdtar", "-a", "-cf", "m.7z", "m.prj", "m.dbf", "m.shp"], cwd=tmp_path, check=True)
    assert import_woods.unpacked(tmp_path / "m.7z") == dict(prj=b"prj", dbf=b"dbf", shp=b"shp")


def test_everything_works_without_woods(own):
    data, rows = species(own)
    assert "woods" not in data["layers"] and "woods_ha" not in rows["Quercus ilex"]
    assert trees(own, radius_km=2)[0]["wood"] is None
    assert own.get("/api/v1/woods/11/1086/750.mvt?species=Quercus ilex").status_code == 404


def test_corners_keeps_only_real_ones():
    from treemaps.woods import corners
    square = [(0, 0), (8, 0), (8, 8), (0, 8)]
    assert corners(square) == square
    assert sorted(corners([(0, 0), (8, 0), (8, 0), (16, 0), (16, 16), (8, 16), (0, 16)])) == [(0, 0), (0, 16), (16, 0), (16, 16)]
    assert sorted(corners([(0, 0), (8, 0), (8, 8), (16, 8), (8, 8), (0, 8)])) == sorted(square)   # a spike
    assert corners([(0, 0), (8, 0), (16, 0)]) == corners([(0, 0), (8, 8)]) == corners([]) == []


def test_trees_ranks_by_records_and_woods(wooded):
    data, rows = trees(wooded, lat=43.005, lon=11.005, radius_km=2)
    ilex, nigra = rows["Quercus ilex"], rows["Pinus nigra"]   # both main trees of the wood; only the oak is on record
    assert ilex["squares"] == 1 and ilex["share"] == ilex["likely"] == 1 and 0 < ilex["woods_share"] < 1
    assert (nigra["squares"], nigra["share"], nigra["countries"]) == (0, 0, []) and nigra["likely"] == nigra["woods_share"] > 0
    assert [t["likely"] for t in data["species"]] == sorted((t["likely"] for t in data["species"]), reverse=True)
    genera = {g["name"]: g for g in data["genera"]}
    assert list(genera) == ["Quercus", "Pinus"] and genera["Quercus"]["species"] == 2 and genera["Quercus"]["status"] == "native"
    assert genera["Quercus"]["common_name"] == "quercia" and genera["Pinus"]["likely"] == nigra["likely"]
    assert any("Friuli" in a["short"] for a in data["attribution"])   # its map is credited even where the point is in no wood


def test_trees_from_woods_alone(wooded):
    data, rows = trees(wooded, lat=43.005, lon=11.105, radius_km=1)
    assert data["squares"] == 0 and rows and all(t["share"] == 0 and t["likely"] > 0 for t in rows.values())


def test_health_names_the_https_port(client, monkeypatch):
    assert client.get("/api/v1/health").json()["https_port"] is None
    monkeypatch.setenv("TREEMAPS_HTTPS_PORT", "8443")
    assert client.get("/api/v1/health").json()["https_port"] == 8443


def test_photo_key_from_a_file_without_a_restart(client, monkeypatch, tmp_path):
    monkeypatch.delenv("PLANTNET_API_KEY", raising=False)
    health = lambda: client.get("/api/v1/health")
    assert health().json()["identify"] is False
    (tmp_path / "plantnet.key").write_text(" \n")
    assert health().json()["identify"] is False
    (tmp_path / "plantnet.key").write_text("file-key\n")
    assert health().json()["identify"] is True and "file-key" not in health().text
    assert service.plantnet_key() == "file-key"
    monkeypatch.setenv("PLANTNET_API_KEY", "other-key")
    assert service.plantnet_key() == "other-key"


def test_the_list_of_downloads_is_complete():
    text = data_sources.LIST.read_text()
    missing = [path.name for _, url, path in data_sources.files() if f"`{path.name}`" not in text or f"<{url}>" not in text]
    assert not missing, "run python -m treemaps.data_sources"
    assert all((data_sources.DOCS / "gbif-export" / f"{name}.sql").read_text().strip("\n") in text for name in data_sources.EXPORTS)
    assert {p.stem for p in (data_sources.DOCS / "gbif-export").glob("*.sql")} == set(data_sources.EXPORTS)


def test_checksum_ignores_when_a_zip_was_packed(tmp_path):
    def packed(name, year, letter=b"a"):
        with zipfile.ZipFile(tmp_path / name, "w") as archive:
            archive.writestr(zipfile.ZipInfo("woods.dbf", (year, 1, 1, 0, 0, 0)), bytes([3, year - 1900, 1, 1]) + letter)
        return data_sources.checksum(tmp_path / name)
    assert packed("a.zip", 2025) == packed("b.zip", 2026) != packed("c.zip", 2026, b"b")


def test_the_list_remembers_deleted_files(tmp_path, monkeypatch):
    path = tmp_path / "map.zip"
    item = ("somewhere", "https://example.org/map.zip", path)
    path.write_bytes(b"trees")
    row = data_sources.described(item, {})
    (tmp_path / "list.md").write_text(row + "\n")
    monkeypatch.setattr(data_sources, "LIST", tmp_path / "list.md")
    path.unlink()
    assert data_sources.described(item, data_sources.listed()) == row


# ---- the map in view, and similar trees ----

def tree_entry(text, checked=True):
    return dict(shape=text, edge=None, stalk=None, detail=None, fruit="an acorn", flower=None, bark=None) | {"from": [0] if checked else []}


OAKS = dict(
    genus="Quercus", sources=[dict(name="A flora", url="https://example.org/oaks")],
    species={"Quercus ilex": tree_entry("not lobed"), "Quercus frainetto": tree_entry("lobed"), "Quercus libani": tree_entry("toothed", False), "Quercus trojana": tree_entry("toothed")},
    similar=[dict(a="Quercus frainetto", b="Quercus ilex", differences=[["shape", "lobed", "not lobed"]]), dict(a="Quercus libani", b="Quercus ilex", differences=[["shape", "toothed", "smooth"]])],
    key={"1": [["shape", "Lobed", ["Quercus frainetto"]], ["shape", "Not lobed", "2"]],
         "2": [["edge", "Smooth", ["Quercus ilex"]], ["edge", "Toothed", "3"]],
         "3": [["fruit", "Large", ["Quercus libani"]], ["fruit", "Small", ["Quercus trojana"]]]})


@pytest.fixture
def oaks(own, tmp_path, monkeypatch):
    (tmp_path / "keys").mkdir()
    (tmp_path / "keys" / "Quercus.json").write_text(json.dumps(OAKS))
    monkeypatch.setattr(similar, "FILES", tmp_path / "keys")
    similar.genus_file.cache_clear()
    yield own
    similar.genus_file.cache_clear()


def test_similar_trees_near_first(oaks):
    d = oaks.get("/api/v1/similar", params=dict(name="Quercus ilex", lat=43.0, lon=11.0, lang="it")).json()
    assert [(o["name"], o["where"], o["checked"]) for o in d["others"]] == [
        ("Quercus frainetto", "near", True), ("Quercus libani", "elsewhere", False), ("Quercus trojana", "planted", True)]
    assert d["others"][0]["differences"] == [["shape", "not lobed", "lobed"]]   # written the other way round in the file
    assert d["place"] == "Italy" and d["this"]["shape"] == "not lobed" and d["sources"] == OAKS["sources"]
    assert [(c["text"], c["next"]) for c in d["keys"]["near"]["choices"]] == [("Lobed", dict(species=["Quercus frainetto"])), ("Not lobed", dict(species=["Quercus ilex"]))]
    # a second name of a species leads to the same page
    assert oaks.get("/api/v1/similar", params=dict(name="Quercus conferta", lat=43.0, lon=11.0)).json()["name"] == "Quercus frainetto"
    assert oaks.get("/api/v1/similar", params=dict(name="Fagus sylvatica", lat=43.0, lon=11.0)).status_code == 404


def test_a_key_asks_only_what_matters():
    key = OAKS["key"]
    assert similar.prune(key, {"Quercus libani", "Quercus trojana"})["choices"][0]["text"] == "Large"
    assert similar.prune(key, {"Quercus ilex"}) == dict(species=["Quercus ilex"]) and similar.prune(key, {"Quercus robur"}) is None


def test_mistakes_in_a_file_are_found():
    assert similar.mistakes("Quercus", OAKS) == []
    def broken(change):
        d = json.loads(json.dumps(OAKS))
        change(d)
        return " ".join(similar.mistakes("Quercus", d))
    assert "never leads to Quercus ilex" in broken(lambda d: d["key"]["2"][0].__setitem__(2, ["Quercus trojana"]))
    assert "exactly once" in broken(lambda d: d["key"]["3"][0].__setitem__(2, "2"))
    assert "at most" in broken(lambda d: d["species"]["Quercus ilex"].update(shape="x" * 500))
    assert "belongs in another file" in broken(lambda d: d["species"].update({"Fagus sylvatica": tree_entry("oval")}))
    assert "in the order" in broken(lambda d: d["similar"][0].update(differences=[["bark", "a", "b"], ["shape", "a", "b"]]))


def test_the_files_on_similar_trees_are_right():
    for path in similar.FILES.glob("*.json"):
        assert similar.mistakes(path.stem, similar.genus_file(path.stem)) == [], path.name


def test_similar_trees_where_countries_share_a_region_of_the_checklist(client, tmp_path, monkeypatch):
    """Slovenia and Croatia are one region there, so the country comes from the records."""
    use_own_copy(tmp_path, [world_row("Quercus ilex", 45.8, 14.5, countrycode="SI"), world_row("Quercus trojana", 46.5, 16.0, countrycode="SI")])
    (tmp_path / "keys").mkdir()
    (tmp_path / "keys" / "Quercus.json").write_text(json.dumps(OAKS))
    monkeypatch.setattr(similar, "FILES", tmp_path / "keys")
    similar.genus_file.cache_clear()
    d = client.get("/api/v1/similar", params=dict(name="Quercus ilex", lat=45.81, lon=14.51)).json()
    assert d["place"] == "Slovenia" and d["recorded"] is True and d["keys"]["near"] is None
    assert [c["next"] for c in d["keys"]["planted"]["choices"]] == [dict(species=["Quercus ilex"]), dict(species=["Quercus trojana"])]
    # Even without a direct comparison, a planted result needs its description in the shortlist.
    trojana = next(o for o in d["others"] if o["name"] == "Quercus trojana")
    assert trojana["where"] == "planted" and trojana["differences"] is None
    assert trojana["shape"] == "toothed" and trojana["checked"] and d["sources"] == OAKS["sources"]
    away = client.get("/api/v1/similar", params=dict(name="Quercus ilex", lat=40.0, lon=-80.0)).json()
    assert not away["recorded"] and away["place"] not in ("Europe", "Slovenia") and {o["where"] for o in away["others"]} == {"elsewhere"}
    similar.genus_file.cache_clear()


def photo(key, creator, licence="http://creativecommons.org/licenses/by/4.0/", basis="HUMAN_OBSERVATION", **more):
    return dict(key=key, basisOfRecord=basis, countryCode="IT", media=[dict(type="StillImage", identifier=f"https://photos.example/{key}.jpg", license=licence, creator=creator) | more])


def test_pictures_are_open_and_credited(client, fake, monkeypatch):
    asked = []
    async def records(path, params=(), ttl=0):
        q = dict(params)
        if path == "species/match":
            return dict(matchType="EXACT", rank="SPECIES", speciesKey=1)
        asked.append((q["basisOfRecord"], [v for k, v in params if k == "license"]))
        if q["basisOfRecord"] == "PRESERVED_SPECIMEN":
            return dict(count=1, results=[photo(9, "Herbarium", basis="PRESERVED_SPECIMEN")])
        return dict(count=5, results=[photo(1, "Ann"), photo(2, "Ann"), photo(3, "Bob", "http://creativecommons.org/licenses/by-nc/4.0/"),   # the record is open, this photo is not
                                      photo(4, "Cem", "CC0 1.0"), photo(5, "Dee", None), photo(6, "Eve", "https://creativecommons.org/publicdomain/zero/1.0/legalcode"), photo(7, None)])
    async def key(name):
        return "6NZ8C"
    monkeypatch.setattr(service.app.state.gbif, "get", records)
    monkeypatch.setattr(service.app.state.gbif, "catalogue_key", key)
    d = client.get("/api/v1/pictures", params=dict(name="Quercus ilex")).json()
    assert [(p["page"].rsplit("/", 1)[1], p["creator"], p["licence"], p["herbarium"]) for p in d["pictures"]] == [
        ("1", "Ann", "CC BY 4.0", False), ("6", "Eve", "CC0 1.0", False), ("2", "Ann", "CC BY 4.0", False), ("9", "Herbarium", "CC BY 4.0", True)]
    assert d["pictures"][0]["small"].startswith("https://api.gbif.org/v1/image/cache/") and "/occurrence/1/media/" in d["pictures"][0]["small"]
    assert d["gallery"].endswith("taxonKey=6NZ8C") and all(licences == gbif.LICENCES for _, licences in asked)


def test_uncertain_squares_do_not_enter_the_local_key(oaks, tmp_path):
    with sqlite3.connect(tmp_path / "records.sqlite") as db:
        db.execute("UPDATE squares SET accuracy=350240 WHERE species LIKE 'Quercus f%' OR species='Quercus conferta'")
    params = dict(lat=43, lon=11)
    d = oaks.get("/api/v1/similar", params=dict(name="Quercus ilex", **params)).json()
    assert d["keys"]["near"] is None
    assert all(o["where"] != "near" for o in d["others"])
    assert "Quercus conferta" not in trees(oaks, radius_km=20, **params)[1]


def test_walk_cells_and_sections(own):
    response = own.post("/api/v1/walk", json=[[11, 44], [11, 44.02]])
    assert response.status_code == 200
    parts = response.json()["sections"]
    assert len(parts) == 3 and parts[0]["line"][-1] == parts[1]["line"][0]
    assert 2.2 < parts[-1]["end"] < 2.3
    assert parts[0]["cells"] == [[11, 44, ["Quercus frainetto", "Quercus ilex"]]]
    assert parts[2]["cells"] == []
    for bad in ([], [[11, 44]] * 2, [[11, 44], [11, 48]], [[11, 89], [11, 89.01]]):
        assert own.post("/api/v1/walk", json=bad).status_code == 422


def test_guide_pairs_only_between_local_species(own):
    names = ["Fagus sylvatica", "Carpinus betulus"]
    assert own.post("/api/v1/guide-pairs", json=names[:1]).json() == []
    pair, = own.post("/api/v1/guide-pairs?lang=it", json=names * 2).json()
    assert {pair["a"], pair["b"]} == set(names)
    assert pair["sources"]
    assert "nervature" in str(pair["differences"])
    for name in names:
        d = own.get("/api/v1/similar", params=dict(name=name, lat=43, lon=11, lang="it")).json()
        assert d["this"]["shape"].startswith("Semplice")
        row = next(o for o in d["others"] if o["name"] == names[1 - names.index(name)])
        assert row["differences"][0][1] == pair["differences"][0][1 if name == pair["a"] else 2]


def test_italian_drafts_follow_source_fields_and_pair_direction():
    from treemaps import italian

    for path in (similar.FILES / "it").glob("*.json"):
        genus = path.stem
        original = similar.genus_file(genus)
        translated = similar.genus_file(genus, "it")
        assert similar.mistakes(genus, translated) == []
        draft = italian.draft(similar.FILES, genus)
        assert translated["sources"] == original["sources"]
        assert translated.get("note") == draft.get("note", original.get("note"))
        for name, fields in draft["species"].items():
            assert translated["species"][name] == original["species"][name] | fields
            assert translated["species"][name] != original["species"][name]
        for step, choices in (original.get("key") or {}).items():
            for i, (part, text, dest) in enumerate(choices):
                label = draft["key"][step][i] if step in draft.get("key", {}) else text
                assert translated["key"][step][i] == [part, label, dest]
        for pair in draft["similar"]:
            a, b = pair["a"], pair["b"]
            assert pair["differences"] == next(
                source["differences"] for source in translated["similar"]
                if (source["a"], source["b"]) == (a, b)
            )
            for name, other in ((a, b), (b, a)):
                own = name.split()[0]
                own_pair = next(
                    (source for source in (similar.genus_file(own, "it") or {}).get("similar", [])
                     if {source["a"], source["b"]} == {a, b}),
                    pair,
                )
                expected = [(k, x, y) if name == own_pair["a"] else (k, y, x)
                            for k, x, y in own_pair["differences"]]
                assert similar.pairs(name, "it")[other] == expected


def test_italian_draft_rejects_misaligned_content():
    from treemaps import italian

    for change in ({"key": {"1": ["Una sola scelta"]}}, {"key": {"999": ["A", "B"]}},
                   {"species": {"Quercus ilex": {"shape": "Manca il frutto"}}},
                   {"similar": [dict(a="Quercus frainetto", b="Quercus ilex", differences=[["fruit", "A", "B"]])]}):
        with pytest.raises(ValueError):
            italian.translate(OAKS, {"genus": "Quercus", "species": {}} | change)


def test_oak_draft_online_and_offline(own):
    names = ["Quercus cerris", "Quercus pubescens"]
    pair, = own.post("/api/v1/guide-pairs?lang=it", json=names).json()
    assert "squame ricurve" in str(pair["differences"])
    for lang in ("it", "en", "it"):
        reply = own.get("/api/v1/similar", params=dict(name=names[0], lat=43, lon=11, lang=lang)).json()
        row = next(o for o in reply["others"] if o["name"] == names[1])
        assert (pair["differences"] == row["differences"]) == (lang == "it")
        assert reply["this"]["shape"].startswith("Semplice" if lang == "it" else "Simple")


def test_italian_key_paths_to_translated_species():
    from treemaps import italian

    for path in (similar.FILES / "it").glob("*.json"):
        draft = italian.draft(similar.FILES, path.stem)
        key = similar.genus_file(path.stem).get("key")
        if not key:
            continue

        def visit(step):
            names = set()
            for _, _, target in key[step]:
                names.update(visit(target) if isinstance(target, str) else target)
            if names.intersection(draft["species"]):
                assert step in draft["key"], (path.stem, step)
            return names

        visit("1")


def test_all_elm_and_lime_entries_have_italian_drafts():
    from treemaps import italian

    for genus in ("Ulmus", "Tilia"):
        original = similar.genus_file(genus)
        draft = italian.draft(similar.FILES, genus)
        assert draft["species"].keys() == original["species"].keys()
        assert draft["key"].keys() == original["key"].keys()
        assert draft["review"].keys() == draft["species"].keys()
        assert draft["note"] != original["note"]
        for name in original["species"]:
            english = similar.pairs(name)
            translated = similar.pairs(name, "it")
            assert translated.keys() == english.keys()
            for other, differences in english.items():
                assert translated[other] != differences, (name, other)


def test_area_to_keep_holds_what_the_page_would_ask(own):
    got = own.get("/api/v1/area?lat=44&lon=11&lang=it")
    assert got.status_code == 200
    area = got.json()
    first = area["places"][0]
    assert first == own.get("/api/v1/trees?lat=44&lon=11&lang=it").json() and len(area["places"]) == 49
    names = {t["accepted_name"] or t["name"] for place in area["places"] for t in place["species"]}
    assert "Quercus ilex" in names and set(area["profiles"]) <= names and set(area["similar"]) <= names
    assert area["profiles"]["Quercus ilex"] == own.get("/api/v1/species/profile?name=Quercus ilex&area=" + first["area"]["code"]).json()
    assert area["similar"]["Quercus ilex"] == own.get("/api/v1/similar?name=Quercus ilex&lat=44&lon=11&lang=it").json()
    assert area["areas"] == own.get("/api/v1/areas").json() and area["leaves"] == first["layers"]["leaves"]


def test_points_of_an_area():
    for lat, lon in ((44, 11), (-84, 179.99), (0, -180)):
        points = service.points_around(lat, lon)
        assert len(points) == 49 and points[0] == (lat, lon) and all(-180 <= o < 180 and abs(a) < 85 for a, o in points)


def test_files_of_the_page_to_keep(client):
    kept = client.get("/api/v1/app").json()
    assert {"/", "/app.js", "/vendor/maplibre-gl.mjs", "/vendor/maplibre-gl-worker.mjs"} <= set(kept["files"]) and "/sw.js" not in kept["files"]
    assert kept == client.get("/api/v1/app").json()
    assert {client.get(path).status_code for path in [*kept["files"], "/sw.js"]} == {200}
