"""Read-only queries on data/trees.sqlite (built by build_data)."""

import math
import re
import sqlite3
import threading

import mapbox_vector_tile

from .areas import AREAS
from .common_names import GENUS_NAMES

EXTENT = 4096
CELLS = 256  # points closer than 1/256 of a tile are drawn as one


def marks(n):
    return ",".join("?" * n)


class Store:
    def __init__(self, path):
        if not path.exists():
            raise SystemExit(f"{path} is missing. Build it first: python -m treemaps.build_data")
        self.uri = f"file:{path}?mode=ro"
        self.local = threading.local()

    def rows(self, sql, args=()):
        if not hasattr(self.local, "db"):
            self.local.db = sqlite3.connect(self.uri, uri=True, check_same_thread=False)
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
        points = {}
        size = EXTENT // CELLS
        for species, cx, cy in rows:
            points.setdefault(species, []).append(((cx - CELLS) * size + size // 2, (cy - CELLS) * size + size // 2))
        if not points:
            return b""
        features = [
            dict(geometry=dict(type="MultiPoint", coordinates=p), properties=dict(species=s)) for s, p in points.items()
        ]
        return mapbox_vector_tile.encode(
            [dict(name="inventory", features=features)], default_options=dict(extents=EXTENT, y_coord_down=True))


def distance_km(lat1, lon1, lat2, lon2):
    a, b = math.radians(lat1), math.radians(lat2)
    h = math.sin((b - a) / 2) ** 2 + math.cos(a) * math.cos(b) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))
