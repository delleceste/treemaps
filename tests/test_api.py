import json
import sqlite3
from functools import partial

import httpx
import mapbox_vector_tile
import pytest
from fastapi.testclient import TestClient

from treemaps import app as service
from treemaps import build_data, gbif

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
            names = [dict(vernacularName=n, language="ita") for n in ("Elce", "Leccio", "leccio")] if path == "species/1/vernacularNames" else []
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
