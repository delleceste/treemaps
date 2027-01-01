"""Read-only queries on data/trees.sqlite (from build_data) and data/records.sqlite (from import_gbif)."""

import math
import re
import sqlite3
import threading
import unicodedata
from collections import Counter
from functools import cached_property, lru_cache

from . import mvt
from .areas import AREAS, inside
from .common_names import GENUS_NAMES
from .leaves import leaf_of
from .regions import describe
from .scatter import SAMPLE_SIDE, STEPS, Scatter, number

EXTENT = 4096
TILE_FORMAT = 3  # raise when the content of the tiles changes
LEAF_FORMAT = 10  # the same for the leaf tiles, and for the other contents of wide.sqlite
GENUS_LEAF_FORMAT = 3   # the same for those of one genus alone, which are not in wide.sqlite
PRECISE = 2000  # metres: all trees together are drawn and counted only from records placed no worse
LEAVES_FROM = 10  # zoom, for the 1 km squares; from the larger ones of wide.sqlite:
LEAVES_FROM_WIDE = 5
DRAWN_TO = 12  # leaves of all trees are drawn beforehand up to this zoom; closer in, a tile holds few squares
GENUS_LEAVES_FROM = 8   # further out they would hide the dots, which show where a genus grows
# The place of a square from `mx` and `my`, which are in the index by place. The longitude is exact. The latitude is by a straight line, right to 0.002°
# between 40 and 41.25, where the line through Turkey needs it.
PLACE = dict(lon="round(mx * 360 - 180, 2)", lat="40.1 + (0.37821628 - my) * 273.3291")
CELLS = 256  # points closer than 1/256 of a tile are drawn as one


def mercator(lon, lat):
    """Web-mercator position as fractions 0..1 of the world, origin top-left."""
    return (lon + 180) / 360, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2


def spot(west, south, east, north):
    """SQL and its values for the squares of a box, to find them by the index (genus, mx, my). A hair wider, as both sides are rounded numbers."""
    left, top = mercator(west, min(north, 89.9))
    right, bottom = mercator(east, max(south, -89.9))
    return " AND mx BETWEEN ? AND ? AND my BETWEEN ? AND ?", [left - 1e-9, right + 1e-9, top - 1e-9, bottom + 1e-9]


def marks(n):
    return ",".join("?" * n)


class Store:
    def __init__(self, path, records=None, wide=None):
        if not path.exists():
            raise SystemExit(f"{path} is missing. Build it first: python -m treemaps.build_data")
        self.uri = f"file:{path}?mode=ro"
        self.local, self.wide_uri = threading.local(), None
        self.records_uri = f"file:{records}?mode=ro" if records and records.exists() else None
        # Part of the tile address, so that browsers drop old tiles when the data changes.
        self.by_region = bool(self.records_uri and self.rows("SELECT 1 FROM pragma_table_info('covered', 'own') WHERE name = 'region'"))
        self.wide_uri = f"file:{wide}?mode=ro" if self.records_uri and wide and wide.exists() else None
        self.local = threading.local()   # connects again, now with it
        made_from = "SELECT key, created FROM {}.{} ORDER BY 1"
        if self.wide_uri and (self.rows("PRAGMA far.user_version") != [(LEAF_FORMAT,)] or self.rows(made_from.format("far", "made_from")) != self.rows(made_from.format("own", "exports"))):
            print("data/wide.sqlite does not fit the records or the program, so leaves start at zoom 10. Run python -m treemaps.wide", flush=True)
            self.wide_uri = None
            self.local = threading.local()
        self.version = f"{TILE_FORMAT}-{int(records.stat().st_mtime)}" if self.records_uri else None
        self.records_tile = lru_cache(maxsize=2000)(self._records_tile)
        self.leaves_tile = lru_cache(maxsize=1000)(self._leaves_tile)
        self.scatter = Scatter(self._leaf_rows, lambda z: 1 if z >= LEAVES_FROM else STEPS[LEAVES_FROM - 1 - z])
        self.status_in = lru_cache(maxsize=50_000)(self._status_in)
        self.resolve = lru_cache(maxsize=40_000)(self._resolve)
        self.synonyms = lru_cache(maxsize=2_000)(self._synonyms)
        self.mostly_trees = lru_cache(maxsize=5000)(self._mostly_trees)
        self.genera = lru_cache(maxsize=100)(self._genera)

    def warm(self):
        """Does what the first visitors would have to wait for. Takes some seconds."""
        self.search_words
        for name in self.wide_names.values() if self.wide_uri else ():
            self.is_tree(name)
        for area in ("EUROPE", "IT"):
            self.genera(area)

    def rows(self, sql, args=()):
        if not hasattr(self.local, "db"):
            self.local.db = sqlite3.connect(self.uri, uri=True, check_same_thread=False)
            if self.records_uri:
                self.local.db.execute("ATTACH ? AS own", (self.records_uri,))
            if self.wide_uri:
                self.local.db.execute("ATTACH ? AS far", (self.wide_uri,))
        return self.local.db.execute(sql, args).fetchall()

    def genus(self, name):
        row = self.rows("SELECT genus FROM species WHERE genus = ? LIMIT 1", (name.strip().capitalize(),))
        return row[0][0] if row else None

    def _genera(self, area):
        """Tree genera that WCVP lists in the area, native or introduced, largest first."""
        l3 = AREAS[area]["l3"]
        listed = f"AND id IN (SELECT species_id FROM range WHERE area IN ({marks(len(l3))}))" if l3 else ""
        rows = self.rows(f"SELECT genus, family, count(*) FROM species WHERE is_tree {listed} GROUP BY genus, family ORDER BY 3 DESC, 1", l3 or ())
        out = []
        for genus, family, n in rows:
            it, en = GENUS_NAMES.get(genus, (None, None))
            out.append(dict(genus=genus, family=family, tree_species=n, name_it=it, name_en=en))
        return out

    @staticmethod
    def _search_key(name):
        plain = "".join(c for c in unicodedata.normalize("NFKD", name.casefold()) if not unicodedata.combining(c))
        return " ".join(re.findall(r"[^\W_]+", plain))

    @staticmethod
    def _one_edit(a, b):
        """One insertion, deletion, substitution or adjacent transposition."""
        if abs(len(a) - len(b)) > 1:
            return False
        if len(a) > len(b):
            a, b = b, a
        first = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), len(a))
        if len(a) != len(b):
            return a[first:] == b[first + 1:]
        return first < len(a) and (
            a[first + 1:] == b[first + 1:]
            or a[first:first + 2] == b[first:first + 2][::-1] and a[first + 2:] == b[first + 2:]
        )

    @staticmethod
    def _search_words(query, words, fuzzy=False):
        """Match every query word to a distinct word in one name."""
        if len(query) > len(words):
            return False
        available = list(words)
        unmatched = []
        for token in query:
            index = next((i for i, word in enumerate(available) if word.startswith(token)), None)
            if index is None:
                unmatched.append(token)
            else:
                available.pop(index)
        if fuzzy:
            return len(unmatched) == 1 and len(unmatched[0]) >= 4 and any(
                Store._one_edit(unmatched[0], word) for word in available
            )
        return not unmatched

    @cached_property
    def search_names(self):
        """[(genus, name, ((key, its words), ...), common names, all keys in one text)] of every tree."""
        names = {}
        for genus, name, family, alias in self.rows(
            "SELECT s.genus, s.name, s.family, n.name FROM species s JOIN names n ON s.id = n.species_id WHERE s.is_tree"
        ):
            names.setdefault((genus, name), set()).update(filter(None, (name, family, alias)))
        common = {}
        if self.records_uri:
            common = {name: values for name, *values in self.rows("SELECT species, it, en, de, fr, es FROM own.common_names")}
        out = []
        for (genus, name), aliases in names.items():
            labels = common.get(name, (None,) * 5)
            keys = {self._search_key(alias) for alias in aliases.union(filter(None, labels))}
            out.append((genus, name, tuple((key, tuple(key.split())) for key in keys if key), labels, "\n".join(keys)))
        return out

    @cached_property
    def search_words(self):
        """{word: numbers of the entries of search_names that have it}"""
        words = {}
        for number, (_, _, keys, _, _) in enumerate(self.search_names):
            for word in {word for _, parts in keys for word in parts}:
                words.setdefault(word, []).append(number)
        return words

    def search(self, query, lang):
        q = self._search_key(query)
        if len(q) < 2:
            return []
        idx = ("it", "en", "de", "fr", "es").index(lang)
        tokens = sorted(q.split(), key=len, reverse=True)

        def rank(keys):
            best = 5
            for key, words in keys:
                if q == key:
                    return 0
                if key.startswith(q):
                    best = 1
                elif best > 2 and f" {q}" in f" {key}":
                    best = 2
                elif best > 3 and len(tokens) > 1 and self._search_words(tokens, words):
                    best = 3
                elif best > 4 and q in key:
                    best = 4
            return best

        hits = []
        for genus, name, keys, common, text in self.search_names:
            if not all(token in text for token in tokens):   # quick, and true of every match
                continue
            score = rank(keys)
            if score < 5:
                hits.append((score, name, genus, common[idx] or common[1]))
        if not hits and len(tokens[0]) >= 4:
            near = {number for token in tokens if len(token) >= 4 for word, numbers in self.search_words.items()
                    if abs(len(word) - len(token)) <= 1 and self._one_edit(token, word) for number in numbers}
            for genus, name, keys, common, _ in (self.search_names[number] for number in sorted(near)):
                extra_words = [len(words) - len(tokens) for _, words in keys if self._search_words(tokens, words, fuzzy=True)]
                if extra_words:
                    hits.append((5 + min(extra_words), name, genus, common[idx] or common[1]))
        return [dict(name=name, genus=genus, common_name=label)
                for _, name, genus, label in sorted(hits)[:20]]

    def _resolve(self, name):
        """(species id, accepted name, is_tree) for a scientific name, or None if absent or ambiguous."""
        plain = re.sub(r"\s*[×]\s*", " ", name).strip()
        genus, _, rest = plain.partition(" ")
        rows = self.rows(
            """SELECT DISTINCT s.id, s.name, s.is_tree, n.accepted FROM names n JOIN species s ON s.id = n.species_id
               WHERE n.name IN (?, ?)""", (plain, f"{genus} × {rest}"))
        rows = [r for r in rows if r[3]] or rows
        return rows[0][:3] if len({r[0] for r in rows}) == 1 else None

    def _mostly_trees(self, genus):
        return bool(self.rows("SELECT avg(is_tree) >= 0.5 FROM species WHERE genus = ?", (genus,))[0][0])

    def _synonyms(self, species_id):
        # Existing databases index by name. Scanning table rows avoids random lookups through that index.
        return tuple(sorted({name for name, in self.rows(
            "SELECT name FROM names NOT INDEXED WHERE species_id = ? AND NOT accepted", (species_id,)
        )}))

    def is_tree(self, name):
        """Whether the checklist calls the species a tree. For a name it does not have, whether most of the genus are."""
        found = self.resolve(name)
        return bool(found[2]) if found else self.mostly_trees(name.partition(" ")[0])

    def status(self, species_id, area):
        """Status in an area; None for the whole world."""
        l3 = AREAS[area]["l3"]
        return self.status_there(species_id, l3) if l3 else None

    def native_in(self, species_id):
        """Codes of the checklist's regions where the species is native."""
        return [code for code, in self.rows("SELECT DISTINCT area FROM range WHERE species_id = ? AND introduced = 0 ORDER BY 1", (species_id,))]

    def status_there(self, species_id, l3):
        rows = self.rows(f"SELECT DISTINCT introduced FROM range WHERE species_id=? AND area IN ({marks(len(l3))})", (species_id, *l3))
        return "native" if (0,) in rows else "introduced" if rows else "unlisted"

    @staticmethod
    def _inventory_where(genus, area, bbox):
        sql, args = "genus = ?", [genus]
        if area != "EUROPE":
            sql += " AND country = ?"
            args.append(AREAS[area]["inv"] or "")
        if bbox:
            sql += " AND lon BETWEEN ? AND ? AND lat BETWEEN ? AND ?"
            args += [bbox[0], bbox[2], bbox[1], bbox[3]]
        return sql, args

    def inventory_counts(self, genus, area, bbox=None):
        where, args = self._inventory_where(genus, area, bbox)
        return dict(self.rows(f"SELECT species, count(*) FROM inventory WHERE {where} GROUP BY species", args))

    def inventory_near(self, genus, lat, lon, km):
        dlat = km / 111.0
        dlon = dlat / max(math.cos(math.radians(lat)), 0.05)
        where, args = self._inventory_where(genus, "EUROPE", (lon - dlon, lat - dlat, lon + dlon, lat + dlat))
        out = {}
        for species, x, y in self.rows(f"SELECT species, lon, lat FROM inventory WHERE {where}", args):
            if distance_km(lat, lon, y, x) <= km:
                out[species] = out.get(species, 0) + 1
        return out

    def inventory_tile(self, genus, area, z, x, y):
        """Vector tile with one multipoint per species in layer `inventory`."""
        n, pad = 2**z, 1 / 64  # a small margin, so circles are not cut at tile edges
        where, args = self._inventory_where(genus, area, None)
        rows = self.rows(
            f"""SELECT DISTINCT species, CAST((mx*{n}-{x}+1)*{CELLS} AS INT), CAST((my*{n}-{y}+1)*{CELLS} AS INT)
                FROM inventory WHERE {where} AND mx BETWEEN ? AND ? AND my BETWEEN ? AND ?""",
            (*args, (x - pad) / n, (x + 1 + pad) / n, (y - pad) / n, (y + 1 + pad) / n))
        return encode("inventory", ((dict(species=s), cx, cy) for s, cx, cy in rows))

    # ---- our own copy: GBIF sightings and forest inventories, in squares of 0.01 degrees ----

    def export(self, genus, area):
        """The GBIF export that holds this genus, or None when GBIF has to be asked live."""
        if not self.records_uri:
            return None
        region = AREAS[area]["region"]
        if not region or (region != "EUROPE" and not self.by_region):
            return None
        rows = self.rows(f"""SELECT e.key, e.doi, e.created, e.cyprus FROM own.covered c JOIN own.exports e ON e.key = c.export
                             WHERE c.genus = ? {"AND c.region = ?" if self.by_region else ""}""", (genus, region) if self.by_region else (genus,))
        # GBIF puts Cyprus in Asia, so an export of the continent EUROPE lacks it unless asked for.
        if not rows or (area == "CY" and not rows[0][3]):
            return None
        return dict(key=rows[0][0], doi=rows[0][1], created=rows[0][2])

    @staticmethod
    def _own_where(genus, area, lon="lon", lat="lat"):
        sql, args = "genus = ?", [genus]
        if area == "EUROPE":
            sql += " AND " + inside(area, lon, lat)
        else:
            sql += " AND country = ?"
            args.append(area)
        return sql, args

    def squares(self, genus, area, bbox=None):
        """{species: (squares, of which surveyed, sightings outside inventories)}. Records named only to genus are left out."""
        if self.wide_uri and not bbox:
            rows = self.rows("SELECT species, squares, surveyed, records FROM far.totals WHERE genus = ? AND area = ?", (genus, area))
            return {r[0]: r[1:] for r in rows}
        where, args = self._own_where(genus, area, **PLACE if bbox else {})
        place, box = spot(*bbox) if bbox else ("", [])
        rows = self.rows(f"SELECT species, count(*), sum(surveyed), sum(n) FROM own.squares WHERE {where}{place} AND species != '' GROUP BY species", (*args, *box))
        return {r[0]: r[1:] for r in rows}

    def squares_near(self, genus, lat, lon, km, region="EUROPE"):
        dlat = km / 111.0
        dlon = dlat / max(math.cos(math.radians(lat)), 0.05)
        where, args = self._own_where(genus, region)
        place, box = spot(lon - dlon, lat - dlat, lon + dlon, lat + dlat)
        out = {}
        sql = f"""SELECT species, lon, lat, surveyed, n FROM own.squares
                  WHERE {where}{place} AND species != '' AND accuracy <= ?"""
        for species, x, y, surveyed, n in self.rows(sql, (*args, *box, max(km, 2) * 1000)):
            if distance_km(lat, lon, y, x) <= km:
                a, b, c = out.get(species, (0, 0, 0))
                out[species] = (a + 1, b + surveyed, c + n)
        return out

    def nearest_squares(self, name, lat, lon, radius_km, limit):
        """Recorded square centres for a species, including unambiguous checklist synonyms."""
        accepted = self.resolve(name)
        names = {name}
        if accepted:
            names.add(accepted[1])
            names.update(alias for alias in self.synonyms(accepted[0]) if self.resolve(alias) == accepted)
        genera = sorted({alias.split()[0] for alias in names})

        # Bound the search on a sphere before calculating exact distances. Use the existing genus/Mercator index.
        reach = radius_km / 6371
        degrees = math.degrees(reach)
        south, north = max(-90, lat - degrees), min(90, lat + degrees)
        if south == -90 or north == 90:
            longitudes = [(-180, 180)]
        else:
            spread = math.degrees(math.asin(min(1, math.sin(reach) / math.cos(math.radians(lat)))))
            west, east = lon - spread, lon + spread
            longitudes = [(max(-180, west), min(180, east))]
            if west < -180:
                longitudes.append((west + 360, 180))
            if east > 180:
                longitudes.append((-180, east - 360))

        top, bottom = mercator(0, north)[1], mercator(0, south)[1]
        found = {}
        for west, east in longitudes:
            rows = self.rows(f"""SELECT genus, species, country, lon, lat, surveyed, n FROM own.squares
                                 WHERE genus IN ({marks(len(genera))}) AND mx BETWEEN ? AND ?
                                 AND my BETWEEN ? AND ? AND species IN ({marks(len(names))}) AND accuracy <= 1000
                                 ORDER BY species, country""",
                             (*genera, mercator(west, 0)[0], mercator(east, 0)[0], top, bottom, *sorted(names)))
            for genus, recorded, country, x, y, surveyed, count in rows:
                distance = distance_km(lat, lon, y, x)
                if distance > radius_km:
                    continue
                square = found.setdefault((x, y), dict(name=recorded, genus=genus, country=country, lon=x, lat=y,
                                                       surveyed=False, records=0, distance_km=distance))
                square["surveyed"] |= bool(surveyed)
                square["records"] += count
                if recorded == name:
                    square.update(name=recorded, genus=genus, country=country)
        closest = sorted(found.values(), key=lambda s: (s["distance_km"], s["lat"], s["lon"]))[:limit]
        return [s | {"distance_km": round(s["distance_km"], 2)} for s in closest]

    def viewport(self, west, south, east, north, lang, coverage=False):
        """Count distinct cells for each tree using the existing multi-resolution leaf grids."""
        size = (east - west) * (north - south) * 10000
        steps = (1, *STEPS) if self.wide_uri else (1,)
        step = next((n for n in steps if size <= 20000 * n * n), None)
        if not step:
            return None, [], None
        recorded = {} if coverage and step == 1 else None
        if step == 1:
            cells, countries = {}, {}
            for name, country, x, y, surveyed in self._precise_tree_rows(west, south, east, north):
                if not (west <= x <= east and south <= y <= north):
                    continue
                cells.setdefault(name, set()).add((x, y))
                countries.setdefault(name, Counter())[country] += 1
                if recorded is not None:
                    recorded[x, y] = bool(surveyed) or recorded.get((x, y), False)
            squares = {name: len(where) for name, where in cells.items()}
            country_of = {name: found.most_common(1)[0][0] for name, found in countries.items()}
        else:
            squares, country_of = self._wide_counts(step, west, south, east, north)
        names = sorted(squares, key=lambda name: (-squares[name], name))
        common = self.common_names(names, lang) if names else {}
        species = []
        for name in names:
            accepted = self.resolve(name)
            species.append(dict(name=name, accepted_name=accepted[1] if accepted else None,
                                common_name=common.get(name), squares=squares[name], country=country_of[name]))
        return step, species, None if recorded is None else [[x, y, survey] for (x, y), survey in recorded.items()]

    def trees_near(self, lat, lon, km):
        """Every tree species of our own copy found within km of a point, in most squares first.

        Returns (species, recorded square centres mapped to a survey flag, commonest country code, {genus: number of its squares}). Records placed less
        precisely than the search itself (say, "somewhere in this 10 km square") are left out."""
        dlat = km / 111.0
        dlon = dlat / max(math.cos(math.radians(lat)), 0.05)
        lats = [round(i / 100, 2) for i in range(math.floor((lat - dlat) * 100), math.ceil((lat + dlat) * 100) + 1)]
        rows = self.rows(
            f"""SELECT genus, species, country, lon, lat, surveyed, n FROM own.squares
                WHERE lat IN ({marks(len(lats))}) AND lon BETWEEN ? AND ? AND species != '' AND accuracy <= ?""",
            (*lats, lon - dlon, lon + dlon, max(km, 2) * 1000))
        squares, countries, found, genera = {}, Counter(), {}, {}
        for genus, name, country, x, y, surveyed, n in rows:
            if distance_km(lat, lon, y, x) > km or not self.is_tree(name):
                continue
            squares[x, y] = bool(surveyed) or squares.get((x, y), False)
            genera.setdefault(genus, set()).add((x, y))
            countries[country] += 1
            accepted = self.resolve(name)
            tree = found.setdefault(accepted[0] if accepted else name, dict(names=Counter(), squares=set(), surveyed=set(), records=0, countries=set()))
            tree["names"][genus, name] += 1
            tree["squares"].add((x, y))
            tree["countries"].add(country)
            tree["records"] += n
            if surveyed:
                tree["surveyed"].add((x, y))
        out = []
        for tree in found.values():   # GBIF may use two names for one species: show the one used most
            genus, name = min(tree["names"], key=lambda k: (-tree["names"][k], k))
            out.append(dict(name=name, genus=genus, squares=len(tree["squares"]), surveyed=len(tree["surveyed"]), records=tree["records"],
                            countries=sorted(tree["countries"])))
        out.sort(key=lambda t: (-t["squares"], -t["surveyed"], -t["records"], t["name"]))
        return out, squares, countries.most_common(1)[0][0] if countries else None, {genus: len(where) for genus, where in genera.items()}

    def country_at(self, lat, lon):
        """The country of the nearest square with a tree on record, within some 10 km. The checklist's regions join some countries."""
        lats = [round(i / 100, 2) for i in range(math.floor(lat * 100) - 10, math.ceil(lat * 100) + 11)]
        rows = self.rows(f"SELECT DISTINCT country, lon, lat FROM own.squares WHERE lat IN ({marks(len(lats))}) AND lon BETWEEN ? AND ? AND species != '' AND accuracy <= 2000",
                         (*lats, lon - 0.15, lon + 0.15))
        return min(rows, key=lambda r: distance_km(lat, lon, r[2], r[1]))[0] if rows else None

    def _status_in(self, name, country):
        found = self.resolve(name)
        return self.status(found[0], country if country in AREAS else "EUROPE") if found else "unknown"

    def leaves_from(self, genus=None):
        """The first zoom with leaves."""
        return LEAVES_FROM if not self.wide_uri else GENUS_LEAVES_FROM if genus else LEAVES_FROM_WIDE

    @cached_property
    def wide_names(self):
        """{number in wide.sqlite: species}"""
        return dict(self.rows("SELECT id, species FROM far.names"))

    def _wide_counts(self, step, west, south, east, north):
        """({species: number of larger squares in the box with it}, {species: the country that has most of them}) of every tree.
        Counted by the database, as there may be a million rows, and other requests can go on meanwhile."""
        i0, i1, j0, j1 = number(west, step), number(east, step), number(south, step), number(north, step)
        box = (step, *range(j0, j1 + 1), i0, i1)
        where = f"step = ? AND j IN ({marks(j1 - j0 + 1)}) AND i BETWEEN ? AND ?"
        squares, best = {}, {}
        for name, country, n, first in self.rows(f"""SELECT name, country, count(*), min((j + 18000) * 36000 + i + 18000) FROM far.wide INDEXED BY wide_spot
                                                     WHERE {where} AND sample / {SAMPLE_SIDE**2} <= {PRECISE} GROUP BY name, country""", box):
            squares[name] = squares.get(name, 0) + n
            best[name] = min(best.get(name, (1,)), (-n, first, country))
        for name, again in self.rows(f"SELECT name, sum(more) FROM far.shared WHERE {where} GROUP BY name", box):
            squares[name] -= again   # a square on a border counts once, not once for each country
        names = {number: name for number in squares if self.is_tree(name := self.wide_names[number])}
        return {name: squares[number] for number, name in names.items()}, {name: best[number][2] for number, name in names.items()}

    def _wide_rows(self, step, west, south, east, north, genus, area):
        """One recorded 1 km square per species, country and larger square (see wide.join_squares)."""
        i0, i1, j0, j1 = number(west, step), number(east, step), number(south, step), number(north, step)
        rows, args = f"step = ? AND j IN ({marks(j1 - j0 + 1)}) AND i BETWEEN ? AND ?", [step, *range(j0, j1 + 1), i0, i1]
        if genus:
            lon, lat = "((i * step + sample % step) / 100.0)", f"((j * step + sample / {SAMPLE_SIDE} % step) / 100.0)"
            where, more = ("country = ?", [area]) if area != "EUROPE" else (inside(area, lon, lat), [])
            found = self.rows(f"SELECT species, country, i, j, sample FROM far.names CROSS JOIN far.wide ON name = id WHERE genus = ? AND {rows} AND {where}", (genus, *args, *more))
        else:
            found = self.rows(f"SELECT species, country, i, j, sample FROM far.wide CROSS JOIN far.names ON id = name WHERE {rows} AND sample / {SAMPLE_SIDE**2} <= {PRECISE}", args)
        # Every step divides SAMPLE_SIDE, so the low digits give offsets within this step too.
        return [(name, country, (i * step + sample % step) / 100, (j * step + sample // SAMPLE_SIDE % step) / 100)
                for name, country, i, j, sample in found if genus or self.is_tree(name)]

    def _leaf_rows(self, step, west, south, east, north, genus, area, species=None):
        """(species, country, lon, lat) in a box: of one genus, or of one species of it, or of every tree, without those placed vaguely."""
        if species:
            return [row for row in self._leaf_rows(step, west, south, east, north, genus, area) if row[0] == species]
        if step > 1:
            return self._wide_rows(step, west, south, east, north, genus, area)
        if genus:
            where, args = self._own_where(genus, area)
            left, top = mercator(west, north)
            right, bottom = mercator(east, south)
            return self.rows(f"SELECT species, country, lon, lat FROM own.squares WHERE {where} AND species != '' AND mx BETWEEN ? AND ? AND my BETWEEN ? AND ?",
                             (*args, left, right, top, bottom))
        return [row[:4] for row in self._precise_tree_rows(west, south, east, north)]

    def _precise_tree_rows(self, west, south, east, north):
        lats = [round(i / 100, 2) for i in range(math.floor(south * 100), math.ceil(north * 100) + 1)]
        rows = self.rows(f"SELECT species, country, lon, lat, surveyed FROM own.squares WHERE lat IN ({marks(len(lats))}) AND lon BETWEEN ? AND ? AND species != '' AND accuracy <= 2000",
                         (*lats, west, east))
        return [r for r in rows if self.is_tree(r[0])]

    def _leaves_tile(self, z, x, y, genus=None, area="EUROPE", species=None):
        if z < self.leaves_from(genus):
            return b""
        if z <= DRAWN_TO and not genus and self.wide_uri:
            return next((data for data, in self.rows("SELECT data FROM far.tiles WHERE z = ? AND x = ? AND y = ?", (z, x, y))), b"")
        return self.draw_leaves(z, x, y, genus, area, species)

    def draw_leaves(self, z, x, y, genus=None, area="EUROPE", species=None):
        """Vector tile, layer `leaves`: see scatter. Properties: `species`, `leaf` (its shape in leaves.json), `status`, and in pixels at this `zoom` `size` and `room`."""
        features = {}
        for px, py, size, room, name, country in self.scatter.tile(z, x, y, genus, area, species):
            features.setdefault((name, self.status_in(name, country), size, room), []).append((int(px * EXTENT), int(py * EXTENT)))
        return mvt.encode("leaves", ((dict(species=name, leaf=leaf_of(name) or "egg", status=status, size=size, room=room, zoom=z), sorted(points))
                                     for (name, status, size, room), points in features.items()), EXTENT)

    def tree(self, name, lat, lon):
        """What our own copy and the checklist know of a species, and of its records in the 0.01° square around a point.
        None if neither has it."""
        genus = name.partition(" ")[0]
        if self.wide_uri:
            totals = {area: counts for area, *counts in self.rows("SELECT area, squares, surveyed FROM far.totals WHERE genus = ? AND species = ?", (genus, name))}
            europe = totals.pop("EUROPE", [0])[0]
            countries = [(country, *counts) for country, counts in totals.items()]
        else:
            countries = self.rows("SELECT country, count(*), sum(surveyed) FROM own.squares WHERE genus = ? AND species = ? GROUP BY country", (genus, name))
            europe = self.rows(f"SELECT count(*) FROM own.squares WHERE genus = ? AND species = ? AND {inside('EUROPE')}", (genus, name))[0][0]
        found = self.resolve(name)
        if not countries and not found:
            return None
        here = self.rows("SELECT country, surveyed, n FROM own.squares WHERE lat = ? AND lon = ? AND genus = ? AND species = ?",
                         (round(lat, 2), round(lon, 2), genus, name))
        about = self.rows("SELECT name, family, lifeform FROM species WHERE id = ?", (found[0],))[0] if found else (None, None, None)
        names = self.rows("SELECT it, en, de, fr, es FROM own.common_names WHERE species = ?", (name,))
        return dict(
            name=name, genus=genus, accepted_name=about[0], family=about[1], lifeform=about[2],
            common_names={k: v for k, v in zip(("it", "en", "de", "fr", "es"), names[0]) if v} if names else {},
            here=dict(country=here[0][0], surveyed=any(r[1] for r in here), records=sum(r[2] for r in here)) if here else None,
            europe=europe, countries={c: n for c, n, *_ in sorted(countries, key=lambda r: (-r[1], r[0]))}, squares=sum(r[1] for r in countries),
            surveyed=sum(r[2] for r in countries), native_in=describe(self.native_in(found[0])) if found else [])

    def common_names(self, names, lang):
        """{species: common name} from our own copy; `lang` must be one of gbif.LANGUAGES."""
        return dict(self.rows(f"SELECT species, {lang} FROM own.common_names WHERE species IN ({marks(len(names))})", names))

    def exports(self):
        return [dict(doi=doi, created=created) for doi, created in self.rows(
            "SELECT doi, created FROM own.exports WHERE key IN (SELECT export FROM own.covered) ORDER BY created DESC")]

    def covers(self):
        """Names of the parts of the world that our own copy holds."""
        if not self.records_uri:
            return []
        return [AREAS[r]["name"] for r, in self.rows("SELECT DISTINCT region FROM own.covered ORDER BY region != 'EUROPE', 1")] if self.by_region else ["Europe"]

    def credits(self, genus, area):
        """Datasets behind the records, largest first."""
        where, args = self._own_where(genus, area, lon=None)   # for Europe, all datasets of Russia and Turkey
        rows = self.rows(
            f"""SELECT c.dataset, d.title, d.doi, group_concat(DISTINCT c.licence), max(c.survey), sum(c.n) FROM own.credits c
                LEFT JOIN own.datasets d ON d.key = c.dataset WHERE {where} GROUP BY c.dataset ORDER BY 6 DESC, 1""", args)
        return [dict(dataset=k, title=t or k, doi=doi, licences=sorted(lic.split(",")), forest_inventory=bool(survey), records=n)
                for k, t, doi, lic, survey, n in rows]

    def _records_tile(self, genus, area, z, x, y):
        """Vector tile, layer `records`. Properties: `species`; `kind`: "survey", "sighting", or "both" where an
        inventory and other sightings agree; `total`: sightings at the point, rounded down to 1, 10, 100…"""
        n, pad = 2**z, 1 / 64
        where, args = self._own_where(genus, area, **PLACE)
        rows = self.rows(
            f"""SELECT species, CASE WHEN NOT surveyed THEN 'sighting' WHEN n > 0 THEN 'both' ELSE 'survey' END kind,
                       CAST((mx*{n}-{x}+1)*{CELLS} AS INT) cx, CAST((my*{n}-{y}+1)*{CELLS} AS INT) cy, sum(n)
                FROM own.squares WHERE {where} AND species != '' AND mx BETWEEN ? AND ? AND my BETWEEN ? AND ?
                GROUP BY species, kind, cx, cy""",
            (*args, (x - pad) / n, (x + 1 + pad) / n, (y - pad) / n, (y + 1 + pad) / n))
        return encode("records", (
            (dict(species=s, kind=kind, total=10 ** (len(str(max(t, 1))) - 1)), cx, cy) for s, kind, cx, cy, t in rows))


def encode(layer, points):
    """Tile with one multipoint per distinct set of properties. Positions are in CELLS, shifted by one tile."""
    groups, size = {}, EXTENT // CELLS
    for properties, cx, cy in points:
        groups.setdefault(tuple(properties.items()), []).append(((cx - CELLS) * size + size // 2, (cy - CELLS) * size + size // 2))
    return mvt.encode(layer, ((dict(k), sorted(p)) for k, p in groups.items()), EXTENT)


def distance_km(lat1, lon1, lat2, lon2):
    a, b = math.radians(lat1), math.radians(lat2)
    h = math.sin((b - a) / 2) ** 2 + math.cos(a) * math.cos(b) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))
