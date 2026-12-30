"""The botanical regions (WGSRPD) in which the WCVP checklist states where a plant is native: their names and rough outlines.

regions.json was made by `python -m treemaps.regions level2.geojson level3.geojson` from https://github.com/tdwg/wgsrpd (CC BY 4.0,
Biodiversity Information Standards, TDWG). Outlines are rounded to about 5 km: enough to tell a country, not a border.
"""

import json
import math
import sys
from functools import cache
from pathlib import Path

PATH = Path(__file__).with_name("regions.json")


@cache
def regions():
    """{level-3 code: dict(name, part, rings, box)}; `part` is the larger region of level 2 that it belongs to."""
    out = json.loads(PATH.read_text())
    for r in out.values():
        lons, lats = [p[0] for ring in r["rings"] for p in ring], [p[1] for ring in r["rings"] for p in ring]
        r["box"] = min(lons), min(lats), max(lons), max(lats)
    return out


def distance(region, lon, lat):
    """Degrees from a point to a region: 0 inside it."""
    inside, nearest = False, math.inf
    for ring in region["rings"]:
        for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
            if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
                inside = not inside
            dx, dy = x2 - x1, y2 - y1
            t = max(0, min(1, ((lon - x1) * dx + (lat - y1) * dy) / (dx * dx + dy * dy))) if dx or dy else 0
            nearest = min(nearest, math.hypot(x1 + t * dx - lon, y1 + t * dy - lat))
    return 0 if inside else nearest


def region_at(lon, lat, codes=None, reach=0.3):
    """Code of the region at a point, or of the nearest within `reach` degrees, or None. `codes` limits the choice."""
    best = None
    for code in regions() if codes is None else codes:
        region = regions().get(code)
        if not region:
            continue
        w, s, e, n = region["box"]
        if w - reach <= lon <= e + reach and s - reach <= lat <= n + reach:
            d = distance(region, lon, lat)
            if d <= reach and (best is None or d < best[0]):
                best = d, code
    return best[1] if best else None


def describe(codes):
    """Names for a list of regions, short enough for a label: the regions themselves if few, else the larger ones they are in."""
    known = [regions()[c] for c in codes if c in regions()]
    names = [r["name"] for r in known]
    return names if len(names) <= 2 else list(dict.fromkeys(r["part"] for r in known))


def build(level2, level3):
    from shapely.geometry import shape

    parts = {f["properties"]["LEVEL2_COD"]: f["properties"]["LEVEL2_NAM"] for f in json.loads(Path(level2).read_text())["features"]}
    out = {}
    for f in json.loads(Path(level3).read_text())["features"]:
        p, polygons = f["properties"], shape(f["geometry"])
        polygons = sorted(getattr(polygons, "geoms", [polygons]), key=lambda g: -g.area)
        kept = [g for i, g in enumerate(polygons) if i == 0 or g.area > 0.01]   # no islet under some 100 km2, unless it is all there is
        rings = [[(round(x, 2), round(y, 2)) for x, y in g.simplify(0.05).exterior.coords[:-1]] for g in kept]
        out[p["LEVEL3_COD"]] = dict(name=p["LEVEL3_NAM"], part=parts[p["LEVEL2_COD"]], rings=rings)
    PATH.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    print(len(out), "regions,", PATH.stat().st_size // 1000, "kB")


if __name__ == "__main__":
    build(*sys.argv[1:])
