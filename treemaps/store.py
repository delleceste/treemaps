"""Read-only queries on data/trees.sqlite (from build_data) and data/records.sqlite (from import_gbif)."""

import math
import re
import sqlite3
import threading
from functools import lru_cache

import mapbox_vector_tile

from .areas import AREAS
from .common_names import GENUS_NAMES

EXTENT = 4096
CELLS = 256  # points closer than 1/256 of a tile are drawn as one


def marks(n):
    return ",".join("?" * n)


class Store:
    def __init__(self, path, records=None):
        if not path.exists():
            raise SystemExit(f"{path} is missing. Build it first: python -m treemaps.build_data")
        self.uri = f"file:{path}?mode=ro"
        self.records_uri = f"file:{records}?mode=ro" if records and records.exists() else None
        self.local = threading.local()
        self.records_tile = lru_cache(maxsize=2000)(self._records_tile)

    def rows(self, sql, args=()):
        if not hasattr(self.local, "db"):
            self.local.db = sqlite3.connect(self.uri, uri=True, check_same_thread=False)
            if self.records_uri:
                self.local.db.execute("ATTACH ? AS own", (self.records_uri,))
        return self.local.db.execute(sql, args).fetchall()

    def genus(self, name):
        row = self.rows("SELECT genus FROM species WHERE genus = ? LIMIT 1", (name.strip().capitalize(),))
        return row[0][0] if row else None

    def genera(self, area):
        """Tree genera that WCVP lists in the area, native or introduced, largest first."""
        l3 = AREAS[area]["l3"]
        rows = self.rows(
            f"""SELECT genus, family, count(*) FROM species
                WHERE is_tree AND id IN (SELECT species_id FROM range WHERE area IN ({marks(len(l3))}))
                GROUP BY genus, family ORDER BY 3 DESC, 1""", l3)
        out = []
        for genus, family, n in rows:
            it, en = GENUS_NAMES.get(genus, (None, None))
            out.append(dict(genus=genus, family=family, tree_species=n, name_it=it, name_en=en))
        return out

    def resolve(self, name):
        """(species id, accepted name, is_tree) for a scientific name, or None if absent or ambiguous."""
        plain = re.sub(r"\s*[×]\s*", " ", name).strip()
        genus, _, rest = plain.partition(" ")
        rows = self.rows(
            """SELECT DISTINCT s.id, s.name, s.is_tree, n.accepted FROM names n JOIN species s ON s.id = n.species_id
               WHERE n.name IN (?, ?)""", (plain, f"{genus} × {rest}"))
        rows = [r for r in rows if r[3]] or rows
        return rows[0][:3] if len({r[0] for r in rows}) == 1 else None

    def status(self, species_id, area):
        l3 = AREAS[area]["l3"]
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

    # ---- our own copy of GBIF records ----

    def export(self, genus, area):
        """The GBIF export that holds this genus, or None when GBIF has to be asked live."""
        # Exports are made for GBIF's continent EUROPE, and GBIF puts Cyprus in Asia.
        if not self.records_uri or area == "CY":
            return None
        rows = self.rows("SELECT e.key, e.doi, e.created FROM own.covered c JOIN own.exports e ON e.key = c.export WHERE c.genus = ?", (genus,))
        return dict(key=rows[0][0], doi=rows[0][1], created=rows[0][2]) if rows else None

    @staticmethod
    def _records_where(genus, area):
        return ("genus = ?", [genus]) if area == "EUROPE" else ("genus = ? AND country = ?", [genus, area])

    def record_counts(self, genus, area, bbox=None):
        """{species: records}; the key '' holds records named only to genus."""
        where, args = self._records_where(genus, area)
        if bbox:
            where += " AND lon BETWEEN ? AND ? AND lat BETWEEN ? AND ?"
            args += [bbox[0], bbox[2], bbox[1], bbox[3]]
        return dict(self.rows(f"SELECT species, sum(n) FROM own.cells WHERE {where} GROUP BY species", args))

    def credits(self, genus, area):
        """Datasets behind the records, largest first."""
        where, args = self._records_where(genus, area)
        rows = self.rows(
            f"""SELECT c.dataset, d.title, d.doi, group_concat(DISTINCT c.licence), sum(c.n) FROM own.credits c
                LEFT JOIN own.datasets d ON d.key = c.dataset WHERE {where} GROUP BY c.dataset ORDER BY 5 DESC, 1""", args)
        return [dict(dataset=k, title=t or k, doi=doi, licences=sorted(lic.split(",")), records=n) for k, t, doi, lic, n in rows]

    def _records_tile(self, genus, area, z, x, y):
        """Vector tile, layer `records`: per species, `total` is the records at each point rounded down to 1, 10, 100…"""
        n, pad = 2**z, 1 / 64
        where, args = self._records_where(genus, area)
        rows = self.rows(
            f"""SELECT species, CAST((mx*{n}-{x}+1)*{CELLS} AS INT) cx, CAST((my*{n}-{y}+1)*{CELLS} AS INT) cy, sum(n)
                FROM own.cells WHERE {where} AND species != '' AND mx BETWEEN ? AND ? AND my BETWEEN ? AND ?
                GROUP BY species, cx, cy""",
            (*args, (x - pad) / n, (x + 1 + pad) / n, (y - pad) / n, (y + 1 + pad) / n))
        return encode("records", ((dict(species=s, total=10 ** (len(str(t)) - 1)), cx, cy) for s, cx, cy, t in rows))


def encode(layer, points):
    """Tile with one multipoint per distinct set of properties. Positions are in CELLS, shifted by one tile."""
    groups, size = {}, EXTENT // CELLS
    for properties, cx, cy in points:
        groups.setdefault(tuple(properties.items()), []).append(((cx - CELLS) * size + size // 2, (cy - CELLS) * size + size // 2))
    if not groups:
        return b""
    features = [dict(geometry=dict(type="MultiPoint", coordinates=p), properties=dict(k)) for k, p in groups.items()]
    return mapbox_vector_tile.encode([dict(name=layer, features=features)], default_options=dict(extents=EXTENT, y_coord_down=True))


def distance_km(lat1, lon1, lat2, lon2):
    a, b = math.radians(lat1), math.radians(lat2)
    h = math.sin((b - a) / 2) ** 2 + math.cos(a) * math.cos(b) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))
