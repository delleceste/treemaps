"""Profiles can be shared even on installations without local occurrence data."""

import sqlite3

from fastapi.testclient import TestClient

from treemaps import app as service
from treemaps import build_data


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
