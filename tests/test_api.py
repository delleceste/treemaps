import json
import sqlite3
from functools import partial

import httpx
import mapbox_vector_tile
import pytest
from fastapi.testclient import TestClient

from treemaps import app as service
from treemaps import build_data, gbif, import_gbif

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


def export_row(species="Quercus ilex", cell="1kmE4425N2235", records=1, **changes):
    row = dict(genus="Quercus", species=species, countrycode="IT", datasetkey="d1", license="CC0_1_0", basisofrecord="HUMAN_OBSERVATION",
               occurrencestatus="DETECTED", hasgeospatialissues="false", eeacellcode=cell, records=str(records))
    return row | changes


UNUSABLE = [
    dict(license="CC_BY_NC_4_0"), dict(license=""), dict(basisofrecord="LIVING_SPECIMEN"), dict(basisofrecord="FOSSIL_SPECIMEN"),
    dict(occurrencestatus="NOT_DETECTED"), dict(hasgeospatialissues="true"), dict(cell=""),
]


def load_export(tmp_path, rows):
    db = sqlite3.connect(tmp_path / "records.sqlite")
    try:
        return import_gbif.load(db, "0000001-1", "10.15468/dl.test", "2026-12-30", rows, [("d1", "Herbarium", "10.1/h"), ("d2", "Survey", None), ("dx", "Unused", None)])
    finally:
        db.close()


@pytest.fixture
def own(tmp_path, client):
    """The service with its own copy of Quercus, as after an import and a restart."""
    rows = [export_row(records=7), export_row(records=5, datasetkey="d2", license="CC_BY_4_0"), export_row("Quercus conferta", records=2),
            export_row("", records=3), export_row(records=4, countrycode="ES", cell="1kmE3100N2000"), *(export_row(records=1000, **u) for u in UNUSABLE)]
    result = load_export(tmp_path, rows)
    assert (result["records"], result["left_out"], result["datasets"]) == (21, 1000 * len(UNUSABLE), 2)
    service.app.state.store = service.Store(tmp_path / "trees.sqlite", tmp_path / "records.sqlite")
    return client


def test_own_copy_replaces_live_counts_and_tiles(own, fake):
    data, rows = species(own)
    assert data["records"] == 17
    assert {n: (r["records"], r["inventory"]) for n, r in rows.items()} == {
        "Quercus ilex": (12, 2), "Quercus conferta": (2, 1), "Quercus trojana": (0, 1)}
    assert rows["Quercus ilex"]["common_name"] == "leccio"
    assert not any(q.url.path.endswith("occurrence/search") for q in fake.requests)
    assert data["layers"]["records"]["per"] == "genus" and data["attribution"][0]["url"] == "https://doi.org/10.15468/dl.test"

    mx, my = build_data.mercator(*import_gbif.locate(["1kmE4425N2235"])["1kmE4425N2235"])
    x, y = int(mx * 32), int(my * 32)
    r = own.get(data["layers"]["records"]["tiles"].format(z=5, x=x, y=y))
    layer = mapbox_vector_tile.decode(r.content, default_options=dict(y_coord_down=True))["records"]
    assert {f["properties"]["species"]: f["properties"]["total"] for f in layer["features"]} == {"Quercus ilex": 10, "Quercus conferta": 1}
    px, py = layer["features"][0]["geometry"]["coordinates"]
    assert abs(px - (mx * 32 - x) * 4096) <= 16 and abs(py - (my * 32 - y) * 4096) <= 16


def test_own_copy_credits_every_dataset(own):
    d = own.get("/api/v1/genera/Quercus/sources?area=IT").json()
    assert d["export"]["doi"] == "10.15468/dl.test"
    assert [(x["title"], x["doi"], x["licences"], x["records"]) for x in d["datasets"]] == [
        ("Herbarium", "10.1/h", ["CC0_1_0"], 12), ("Survey", None, ["CC_BY_4_0"], 5)]


def test_own_copy_does_not_cover_cyprus(own):
    data, _ = species(own, area="CY")
    assert data["layers"]["records"]["per"] == "species" and data["sources"] is None
    assert own.get("/api/v1/genera/Quercus/sources?area=CY").status_code == 404
    assert own.get("/api/v1/records/5/17/11.mvt?genus=Quercus&area=CY").status_code == 404


def test_importing_again_replaces_and_an_empty_export_changes_nothing(tmp_path):
    load_export(tmp_path, [export_row(records=7)])
    assert load_export(tmp_path, [export_row(records=9)])["records"] == 9
    with pytest.raises(SystemExit):
        load_export(tmp_path, [export_row(license="CC_BY_NC_4_0")])
    db = sqlite3.connect(tmp_path / "records.sqlite")
    assert db.execute("SELECT sum(n) FROM cells").fetchone() == (9,)
    db.close()


def test_genus_level_records_need_a_genus_column_when_genera_are_mixed():
    def without_genus(row):
        return {k: v for k, v in row.items() if k != "genus"}
    one = [without_genus(export_row()), without_genus(export_row(""))]
    assert all(k[0] == "Quercus" for k in import_gbif.summarise(one)[0])
    with pytest.raises(SystemExit):
        import_gbif.summarise([*one, without_genus(export_row("Fagus sylvatica"))])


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
