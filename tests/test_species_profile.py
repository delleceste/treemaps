"""Profiles can be shared even on installations without local occurrence data."""

import sqlite3

from fastapi.testclient import TestClient

from treemaps import app as service
from treemaps import build_data, import_gbif
from treemaps.store import mercator


def test_profile_resolves_a_synonym_and_lists_range_without_records(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "DATA", tmp_path)
    with sqlite3.connect(tmp_path / "trees.sqlite") as db:
        db.executescript(build_data.SCHEMA + build_data.INDEXES)
        db.execute("INSERT INTO species VALUES (1, 'Quercus', 'Quercus ilex', 'Fagaceae', 'tree', 1)")
        db.executemany("INSERT INTO names VALUES (?, 1, ?)", [("Quercus ilex", 1), ("Quercus smilax", 0)])
        db.executemany("INSERT INTO range VALUES (1, ?, ?)", [("ITA", 0), ("SIC", 1)])

    with TestClient(service.app) as client:
        reply = client.get("/api/v1/species/profile", params={"name": "Quercus smilax", "area": "IT"})
        assert reply.status_code == 200
        profile = reply.json()
        assert profile["name"] == "Quercus ilex"
        assert profile["requested_name"] == "Quercus smilax"
        assert profile["family"] == "Fagaceae"
        assert profile["lifeform"] == "tree"
        assert profile["status"] == "native"
        assert profile["native_in"] == ["Italy"]
        assert profile["introduced_in"] == ["Sicilia"]
        assert profile["synonyms"] == ["Quercus smilax"]
        assert profile["common_names"] == {}
        assert profile["mapped_woods"] is None
        assert profile["attribution"][0]["short"] == "WCVP Kew"
        assert client.get("/api/v1/species/profile", params={"name": "Quercus missing"}).status_code == 404
        assert client.get("/api/v1/species/nearest", params={"name": "Quercus ilex", "lat": 43, "lon": 11}).status_code == 503


def test_nearest_species_wraps_longitude_and_filters_imprecise_records(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "DATA", tmp_path)
    with sqlite3.connect(tmp_path / "trees.sqlite") as db:
        db.executescript(build_data.SCHEMA + build_data.INDEXES)
        db.execute("INSERT INTO species VALUES (1, 'Quercus', 'Quercus ilex', 'Fagaceae', 'tree', 1)")
        db.executemany("INSERT INTO names VALUES (?, 1, ?)", [("Quercus ilex", 1), ("Quercus smilax", 0)])
    with sqlite3.connect(tmp_path / "records.sqlite") as db:
        db.executescript(import_gbif.SCHEMA + import_gbif.SQUARES.format("squares") + ";" + import_gbif.INDEXES)
        for name, lon, lat, surveyed, n, accuracy in [
            ("Quercus ilex", 179.85, 55, 1, 0, 0),
            ("Quercus smilax", 179.85, 55, 0, 2, 0),
            ("Quercus smilax", -179.9, 55, 0, 1, 50),
            ("Quercus ilex", 179.94, 55, 0, 3, 5_000),
            ("Quercus ilex", 179.95, 55.8, 0, 4, 0),
        ]:
            db.execute("INSERT INTO squares VALUES ('Quercus', ?, 'RU', ?, ?, ?, ?, ?, ?, ?)",
                       (name, lon, lat, *mercator(lon, lat), surveyed, n, accuracy))

    with TestClient(service.app) as client:
        params = dict(name="Quercus ilex", lat=55, lon=179.95, radius_km=25)
        reply = client.get("/api/v1/species/nearest", params=params)
        assert reply.status_code == 200
        nearest, over_meridian = reply.json()["squares"]
        assert (nearest["name"], nearest["lon"], nearest["surveyed"], nearest["records"]) == ("Quercus ilex", 179.85, True, 2)
        assert (over_meridian["name"], over_meridian["lon"]) == ("Quercus smilax", -179.9)
        assert nearest["distance_km"] < over_meridian["distance_km"]
        assert client.get("/api/v1/species/nearest", params=params | {"limit": 1}).json()["squares"] == [nearest]
