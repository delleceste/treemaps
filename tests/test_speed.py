"""What is prepared beforehand or kept in memory must give the answers of the slow way."""

import random
from collections import Counter

from test_api import client, fake, load_export, service, wide, world_row  # noqa: F401  (fixtures)
from treemaps import scatter, woods

OAKS = ["Quercus ilex", "Quercus robur", "Quercus conferta", "Quercus pubescens"]


def scattered(n=400):
    """Records on both sides of a border, in Russia on both sides of the line of Europe, and some placed vaguely."""
    random.seed(4)
    rows = {}
    for _ in range(n):
        lon, lat = round(random.uniform(6.5, 7.6), 2), round(random.uniform(43.8, 44.9), 2)
        name, country = random.choice(OAKS), random.choice(["IT", "FR"])
        rows[name, country, lon, lat] = world_row(name, lat, lon, random.randint(1, 9), countrycode=country, bestuncertainty=random.choice(["10", "900", "5000"]))
    for lon in (50.0, 66.99, 67.0, 67.01, 90.0):
        rows[lon] = world_row("Quercus robur", 56.0, lon, countrycode="RU")
    return list(rows.values())


def stores(tmp_path):
    load_export(tmp_path, scattered())
    paths = tmp_path / "trees.sqlite", tmp_path / "records.sqlite", tmp_path / "wide.sqlite"
    wide.build(*paths)
    return service.Store(*paths[:2]), service.Store(*paths)


def test_prepared_counts_equal_those_of_the_records(tmp_path, client):
    slow, quick = stores(tmp_path)
    assert not slow.wide_uri and quick.wide_uri
    for area in ("EUROPE", "IT", "FR", "RU", "DE"):
        assert quick.squares("Quercus", area) == slow.squares("Quercus", area), area
    assert quick.squares("Quercus", "RU")["Quercus robur"][0] == 5 > quick.squares("Quercus", "EUROPE")["Quercus robur"][0] - slow.squares("Quercus", "IT")["Quercus robur"][0] - slow.squares("Quercus", "FR")["Quercus robur"][0]
    for name in OAKS:
        assert quick.tree(name, 44.0, 7.0) == slow.tree(name, 44.0, 7.0)


def test_view_counts_each_larger_square_once(tmp_path, client):
    _, store = stores(tmp_path)
    shared = 0
    for step in scatter.STEPS:
        for box in ((6.4, 43.7, 7.7, 45.0), (6.9, 44.1, 7.2, 44.4), (-20, 30, 60, 60)):
            cells, countries = {}, {}
            for name, country, x, y in store._wide_rows(step, *box, None, "EUROPE"):
                cells.setdefault(name, []).append((scatter.number(x, step), scatter.number(y, step)))
                countries.setdefault(name, Counter())[country] += 1
            shared += sum(len(c) - len(set(c)) for c in cells.values())
            squares, country = store._wide_counts(step, *box)
            assert squares == {name: len(set(c)) for name, c in cells.items()}
            assert country == {name: c.most_common(1)[0][0] for name, c in countries.items()}
    assert shared > 20   # else the border was not tried


def test_squares_in_a_box_are_found_by_place(tmp_path, client):
    slow, _ = stores(tmp_path)
    filled = 0
    for west, south, east, north in ((6.6, 43.9, 7.1, 44.5), (7.0, 44.0, 7.0, 44.9), (40, 50, 67.0, 60), (-180, -90, 180, 90)):
        for area in ("IT", "EUROPE"):
            where, args = slow._own_where("Quercus", area)
            expected = {name: tuple(counts) for name, *counts in slow.rows(
                f"""SELECT species, count(*), sum(surveyed), sum(n) FROM own.squares WHERE {where} AND species != ''
                    AND lon BETWEEN ? AND ? AND lat BETWEEN ? AND ? GROUP BY species""", (*args, west, east, south, north))}
            assert slow.squares("Quercus", area, (west, south, east, north)) == expected
            filled += bool(expected)
    assert filled >= 5


def test_leaves_drawn_beforehand_equal_those_drawn_when_asked(tmp_path, client):
    _, store = stores(tmp_path)
    drawn = {(z, x, y): data for z, x, y, data in store.rows("SELECT z, x, y, data FROM far.tiles WHERE z BETWEEN 10 AND 12")}
    assert {z for z, *_ in drawn} == {10, 11, 12}
    for z in (10, 11, 12):
        (x0, y0), (x1, y1) = (map(lambda p: int(p // scatter.TILE), scatter.pixels(*corner, z)) for corner in ((6.4, 45.0), (7.7, 43.7)))
        for x in range(x0, x1 + 1, z - 9):
            for y in range(y0, y1 + 1, z - 9):
                assert store.leaves_tile(z, x, y) == drawn.get((z, x, y), b"") == store.draw_leaves(z, x, y)


def test_outlines_are_read_back_as_written():
    random.seed(1)
    shape = [[[(random.randrange(1 << 26), random.randrange(1 << 26)) for _ in range(random.randint(3, 40))] for _ in range(random.randint(1, 3))] for _ in range(5)]
    assert woods.unpack(woods.pack(shape, woods.FINEST)) == shape
    square = [[[(0, 0), (10, 0), (10, 10), (0, 10)], [(4, 4), (6, 4), (6, 6), (4, 6)]]]
    assert [woods.inside(woods.heights(square), *p) for p in ((1, 1), (5, 5), (5, 8), (11, 5), (5, -1))] == [True, False, True, False, False]
