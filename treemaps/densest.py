"""Where in the world a species is most recorded, inside its native range. GBIF's coarse map tiles answer that in five small requests."""

import asyncio
import math

from .regions import region_at

CLOSER = 5   # zoom of the second look


def position(z, x, y, px, py):
    """(lon, lat) of a point of a tile, given as fractions of it."""
    n = 2**z
    return (x + px) / n * 360 - 180, math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + py) / n))))


def tile_of(z, lon, lat):
    n = 2**z
    return int((lon + 180) / 360 * n), int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)


def crowded(cells, reach):
    """Cells by how much is recorded in and around them. The square root keeps one busy garden or herbarium from outweighing a
    whole forest region, where many places have a few records each."""
    weight = lambda c: sum(math.sqrt(o[2]) for o in cells if abs(o[1] - c[1]) <= reach and abs(o[0] - c[0]) * math.cos(math.radians(c[1])) <= reach)
    return sorted(cells, key=lambda c: (-weight(c), -c[2], c))


async def densest(client, key, native):
    """dict(at=(lon, lat), native, records) or None without any record. `native`: codes of the regions where the species is native;
    if it has no records there, the search is everywhere."""
    async def look(z, tiles):
        found = {}   # by geohash, as neighbouring tiles overlap
        for (x, y), points in zip(tiles, await asyncio.gather(*(client.points(key, z, x, y) for x, y in tiles))):
            for px, py, total, geohash in points:
                found[geohash] = (*position(z, x, y, px, py), total)
        return list(found.values())

    def pick(cells, reach, near):
        cells = crowded(cells, reach)
        return next((c for c in cells if region_at(c[0], c[1], native, near)), None) if native else None

    wide = await look(1, [(x, y) for x in (0, 1) for y in (0, 1)])
    if not wide:
        return None
    best = pick(wide, 3, 0.7)
    inside = best is not None
    best = best or crowded(wide, 3)[0]
    close = await look(CLOSER, [tile_of(CLOSER, *best[:2])])
    if close:
        best = (pick(close, 0.2, 0.05) if inside else crowded(close, 0.2)[0]) or best
    return dict(at=[round(best[0], 4), round(best[1], 4)], native=inside, records=sum(c[2] for c in wide))
