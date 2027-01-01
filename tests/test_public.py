"""A server open to everybody: TREEMAPS_PUBLIC."""

import logging
import re
from functools import partial

import httpx
import pytest
from fastapi.testclient import TestClient

from test_api import build_db, client, fake, own, service  # noqa: F401  (fixtures)
from treemaps.privacy import PAGE, notice
from treemaps.visitors import KINDS, PHOTOS_A_DAY, PHOTOS_A_DAY_PER_ADDRESS, Visitors, who

CONTACT = "Ada <b>Example</b>, ada@example.org"


@pytest.fixture
def public(own, monkeypatch):
    monkeypatch.setattr(service, "PUBLIC", True)
    monkeypatch.setattr(service, "CONTACT", CONTACT)
    return own


def test_no_whole_world_and_nothing_live(public, fake):
    assert "WORLD" not in {a["code"] for a in public.get("/api/v1/areas").json()}
    assert public.get("/api/v1/genera?area=WORLD").status_code == 404
    assert public.get("/api/v1/genera/Quercus/species?area=IT").json()["source"] == "own"
    for path in ("genera/Quercus/species?area=WORLD", "genera/Quercus/species?area=CN", "near?genus=Quercus&lat=40&lon=110&area=CN"):
        answer = public.get("/api/v1/" + path)
        assert answer.status_code == 404 and "api.gbif.org" not in answer.text, path


def test_private_server_keeps_the_world_and_has_no_limit(own):
    assert "WORLD" in {a["code"] for a in own.get("/api/v1/areas").json()}
    own.app.state.visitors = Visitors({"other": (re.compile("/api/"), 1, 1)})
    assert {own.get("/api/v1/areas").status_code for _ in range(5)} == {200}


def test_one_request_too_many(public):
    public.app.state.visitors = Visitors({"other": (re.compile("/api/"), 2, 1)})
    answers = [public.get("/api/v1/areas", headers={"Origin": "https://example.org"}) for _ in range(3)]
    assert [a.status_code for a in answers] == [200, 200, 429]
    assert "Too many requests" in answers[2].json()["detail"] and 0 < int(answers[2].headers["Retry-After"]) <= 60
    assert answers[2].headers["access-control-allow-origin"] == "*"
    assert public.get("/privacy").status_code == public.get("/").status_code == 200   # only the API counts


def test_allowance_fills_up_and_is_forgotten():
    now = [0.0]
    visitors = Visitors({"photos": (re.compile("/photo"), 2, 6), "other": (re.compile("/api/"), 5, 60)}, clock=lambda: now[0])
    assert [visitors.wait("1.2.3.4", "/photo") for _ in range(3)] == [0, 0, 10]
    assert visitors.wait("1.2.3.4", "/api/x") == visitors.wait("5.6.7.8", "/photo") == visitors.wait("1.2.3.4", "/style.css") == 0
    now[0] = 10
    assert [visitors.wait("1.2.3.4", "/photo") for _ in range(2)] == [0, 10]
    now[0] = 100
    visitors.sweep(now[0])
    assert not visitors.left


def test_every_allowance_is_full_within_an_hour():
    assert all(most / per_minute < 50 for _, most, per_minute in KINDS.values())   # as the privacy notice promises


def test_share_of_photo_identifications_lasts_a_day():
    day = [1]
    visitors = Visitors(today=lambda: day[0])
    assert [visitors.may_identify("1.2.3.4") for _ in range(PHOTOS_A_DAY_PER_ADDRESS + 2)] == [True] * PHOTOS_A_DAY_PER_ADDRESS + [False] * 2
    assert visitors.may_identify("5.6.7.8")
    day[0] = 2
    visitors.new_day()
    assert not visitors.identified and visitors.may_identify("1.2.3.4")


def test_public_server_limits_photo_identifications(public, monkeypatch):
    sent = []

    def plantnet(request):
        sent.append(request)
        return httpx.Response(200, json={"results": []})

    def post(photo=b"\xff\xd8\xfftest"):
        return public.post("/api/v1/identify", content=photo, headers={"Content-Type": "image/jpeg"})

    monkeypatch.setenv("PLANTNET_API_KEY", "test-key")
    monkeypatch.setattr(httpx, "AsyncClient", partial(httpx.AsyncClient, transport=httpx.MockTransport(plantnet)))
    assert public.get("/api/v1/health").json()["identify_daily"] == PHOTOS_A_DAY
    public.app.state.visitors = Visitors({})
    assert post(b"no photo").status_code == 400 and not public.app.state.visitors.identified   # only what goes to Pl@ntNet counts
    assert {post().status_code for _ in range(PHOTOS_A_DAY_PER_ADDRESS)} == {200}
    refused = post()
    assert refused.status_code == 429 and "tomorrow" in refused.json()["detail"] and len(sent) == PHOTOS_A_DAY_PER_ADDRESS
    monkeypatch.setattr(service, "PUBLIC", False)
    assert post().status_code == 200 and public.get("/api/v1/health").json()["identify_daily"] is None


def test_one_house_is_one_visitor():
    assert who("2001:db8:1:2:3::4") == who("2001:db8:1:2:ffff::1") != who("2001:db8:1:3::1")
    assert who("::ffff:1.2.3.4") == who("1.2.3.4") and who("testclient") == "testclient"


def test_slow_paths_exist():
    paths = [getattr(r, "path", "") for r in service.app.routes]
    slow = {p for p in paths if KINDS["slow"][0].match(re.sub(r"\{\w+\}", "x", p))}
    assert KINDS["areas"][0].match("/api/v1/area") and "/api/v1/area" in paths and not KINDS["areas"][0].match("/api/v1/areas")
    assert len(slow) == 10 and KINDS["photos"][0].match("/api/v1/identify") and "/api/v1/identify" in paths
    assert KINDS["areas"][0].match("/api/v1/area") and "/api/v1/area" in paths and not KINDS["areas"][0].match("/api/v1/areas")


def test_needs_a_contact_and_keeps_no_log(tmp_path, monkeypatch):
    build_db(tmp_path / "trees.sqlite")
    monkeypatch.setattr(service, "DATA", tmp_path)
    monkeypatch.setattr(service, "PUBLIC", True)
    monkeypatch.setattr(service, "CONTACT", "")
    with pytest.raises(RuntimeError, match="TREEMAPS_CONTACT"), TestClient(service.app):
        pass
    monkeypatch.setattr(service, "CONTACT", CONTACT)
    log = logging.getLogger("uvicorn.access")
    try:
        with TestClient(service.app):
            assert log.disabled
    finally:
        log.disabled = False


def test_privacy_notice(public):
    page = public.get("/privacy")
    assert page.headers["content-type"].startswith("text/html") and page.text == notice(True, CONTACT)
    assert page.text.count("Ada &lt;b&gt;Example&lt;/b&gt;, ada@example.org") == 2 and "private copy" not in page.text and "copia privata" not in page.text
    private = notice(False, "")
    assert "private copy" in private and "copia privata" in private and "We keep no record" not in private and "$" not in page.text + private
    assert PAGE.read_text().count("<li>") == 2 * 8   # both languages say the same things


def test_common_names_come_from_open_checklists_only(client):
    from treemaps.common_names import SPECIES_NAMES
    from treemaps.licences import LICENCES, NAMES
    from treemaps.name_sources import OPEN, REFUSED, read

    assert client.get("/api/v1/genera/Quercus/species?area=IT&lang=it").json()["species"][0]["common_name"] == "leccio"   # not "sughera", which most say
    assert {row["licence"] for row in read()} <= {"CC0 1.0", "CC BY 4.0"} <= LICENCES.keys() and not OPEN & REFUSED
    assert "Checklist of Vermont Species" not in OPEN and NAMES["url"].endswith("treemaps/name_sources.csv")
    assert all(names and names.keys() <= {"it", "en", "de", "fr", "es"} for names in SPECIES_NAMES.values())


def test_pages_are_compressed_once_and_follow_changes(tmp_path):
    from starlette.applications import Starlette
    from starlette.routing import Mount

    (tmp_path / "a.js").write_text("let a = 1;" * 500)
    web = service.WebFiles(directory=tmp_path)
    with TestClient(Starlette(routes=[Mount("/", web)])) as page:
        first = page.get("/a.js")
        assert first.headers["content-encoding"] == "gzip" and first.text == "let a = 1;" * 500 and first.headers["cache-control"] == "no-cache"
        assert "javascript" in first.headers["content-type"] and int(first.headers["content-length"]) < 200
        assert page.get("/a.js", headers={"If-None-Match": first.headers["etag"]}).status_code == 304
        plain = page.get("/a.js", headers={"Accept-Encoding": "identity"})
        assert plain.text == first.text and "content-encoding" not in plain.headers
        assert page.get("/a.js", headers={"Range": "bytes=0-4"}).text == "let a"
        (tmp_path / "a.js").write_text("let b = 2;" * 600)
        assert page.get("/a.js").text == "let b = 2;" * 600 and len(web.compressed) == 1
