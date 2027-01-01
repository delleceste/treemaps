"""Places leaves on the map: one for each species in each neighbourhood, larger where more of the squares around have it.

The method is a Poisson-disc scatter with discs of different sizes, measured in screen pixels and worked out anew for each zoom:
- The densest species goes first, on the spot where it is densest, always in a square where it is on record.
- No two leaves touch, and a species does not come again within APART. So rarer species fill the gaps, and when one zooms in
  a large leaf splits into smaller ones, with room for species that did not fit before.
- The world is cut into cells, filled in four rounds like the colours of a chequered floor (even/odd column and row). A cell looks only at
  the neighbours of earlier rounds, so each tile can be drawn alone, and a leaf stays where it is when the map is moved.
- Where the species around are few, leaves are first tried further apart.
- On the all-tree map, a cell that spent its budget may still have a large gap. A second round
  looks for other recorded species there, keeping APART and enough space for a full-sized leaf.
- A map of one genus has few species, so most of it would stay empty and show only dots. There a second round puts leaves on more of the squares with a
  dot, starting with those farthest from the leaves already placed. Density breaks ties. The leaves of the first round stay where they are.
- Only then is the free space around each leaf measured: its `room` is how large it may be drawn with no two touching, even if all are drawn so.
"""

import math
import threading
from functools import lru_cache
from itertools import accumulate
from operator import add
from zlib import crc32

TILE, CELL = 512, 256  # pixels: a tile as MapLibre shows it, and a cell
APART = 250            # between leaves of one species; at most CELL, as only the neighbouring cells are looked at
AGAIN = 44             # between any two leaves of the second round
AROUND = 125           # half the side of the window in which density is measured
SMALL, LARGE = 20, 64  # size of a leaf; its area grows with the density
MAIN = 10              # so many species of a cell should find room: where they are all dense, the leaves shrink
FILL = 0.45            # part of a cell that leaves may cover (as discs); what is left out appears as one zooms in
GAP = 3
SPREAD = 2             # where there is space, leaves keep up to so many times their distance, to have room to grow
ROOM = 128             # no leaf is drawn larger; at most CELL, for the same reason as APART
GOLDEN = 2.39996
STEPS = 2, 4, 8, 16, 32   # squares for the zooms further out than those of 0.01 degrees go, in hundredths of a degree on a side (see wide.py)
SAMPLE_SIDE = max(STEPS)  # stride for the recorded square within a wide sample
NEARBY = tuple((dx, dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1))


def pixels(lon, lat, z):
    n = TILE * 2**z
    return (lon + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n


def degrees(x, y, z):
    n = TILE * 2**z
    return x / n * 360 - 180, math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))


def middle(index, step):
    """Degrees of the middle of a square, from its number. Square 1100 of step 1 has its middle at 11.00."""
    return (index * step + (step - 1) / 2) / 100


def number(degrees, step):
    return round((degrees * 100 - (step - 1) / 2) / step)


class Scatter:
    """`load(step, west, south, east, north, *what)` gives (species, country, lon, lat) rows at recorded 1 km square centres.
    `step(z)` is the side of the squares at a zoom, in hundredths of a degree.
    `what`: nothing, or the genus (None for all trees), the area, and perhaps the one species wanted."""

    def __init__(self, load, step=lambda z: 1):
        self.load, self.step = load, step
        self.cell = lru_cache(maxsize=4000)(self._cell)
        self.ranked = lru_cache(maxsize=4000)(self._ranked)
        self.more = lru_cache(maxsize=4000)(self._more)
        self.rooms = lru_cache(maxsize=4000)(self._rooms)
        self.block = lru_cache(maxsize=200)(self._block)
        self.lock = threading.Lock()   # tiles asked for together need the same cells: one works them out, the others find them ready

    def _block(self, z, bx, by, what):
        """For each cell, map species and density square to (country, recorded x, recorded y)."""
        west, north = degrees(bx * 4 * CELL, by * 4 * CELL, z)
        east, south = degrees((bx + 1) * 4 * CELL, (by + 1) * 4 * CELL, z)
        cells, touched, step = {}, {}, self.step(z)
        half = step / 200
        world = TILE * 2**z
        places = {}   # many species share a place
        for name, country, lon, lat in self.load(step, west - half, south - half, east + half, north + half, *what):
            place = places.get((lon, lat))
            if place is None:
                x, y = pixels(lon, lat, z)
                if x == world:  # +180° belongs to the last tile, whose right edge is exclusive.
                    x = math.nextafter(world, 0)
                place = places[lon, lat] = (number(lon, step), number(lat, step)), x, y
            square, x, y = place
            if not (0 <= x < world and 0 <= y < world):
                continue
            if step > 1 or (what and what[0]):
                # Only the cell containing the observation may claim its dot.
                cx, cy = int(x // CELL), int(y // CELL)
                if cx // 4 == bx and cy // 4 == by:
                    cells.setdefault((cx, cy), {}).setdefault(name, {})[square] = country, x, y
                continue
            if square not in touched:   # the cells that the square is in, in part at least
                (x1, y1), (x2, y2) = pixels(lon - half, lat + half, z), pixels(lon + half, lat - half, z)
                # Mercator stretches a polar square across several rows at close zooms.
                # Keep its candidates in adjacent cells so they all check each other.
                y1, y2 = max(y1, y - CELL / 2), min(y2, y + CELL / 2)
                touched[square] = [cells.setdefault((cx, cy), {}) for cx in range(int(x1 // CELL), int(x2 // CELL) + 1)
                                   for cy in range(int(y1 // CELL), int(y2 // CELL) + 1) if cx // 4 == bx and cy // 4 == by]
            for cell in touched[square]:
                cell.setdefault(name, {})[square] = country, x, y
        return cells

    def squares(self, z, cx, cy, what):
        columns = TILE * 2**z // CELL
        if not (0 <= cx < columns and 0 <= cy < columns):
            return {}
        return self.block(z, cx // 4, cy // 4, what).get((cx, cy), {})

    def _neighbours(self, get, z, cx, cy, what, offsets=NEARBY):
        """Across the date line, use the adjacent copy of the world's opposite edge."""
        columns = TILE * 2**z // CELL
        leaves = []
        for dx, dy in offsets:
            wrap, column = divmod(cx + dx, columns)
            adjacent = get(z, column, cy + dy, what)
            if wrap:
                leaves.extend((x + wrap * columns * CELL, *rest) for x, *rest in adjacent)
            else:
                leaves.extend(adjacent)
        return leaves

    def _ranked(self, z, cx, cy, what):
        """The species of a cell that has any, the densest first: ([([(density, i, j) of its squares, the densest first], species)], how much their leaves shrink,
        width and height of a square in pixels)."""
        here = self.squares(z, cx, cy, what)
        # A square and the window around it, in squares.
        latitude = degrees((cx + 0.5) * CELL, (cy + 0.5) * CELL, z)[1]
        step = self.step(z)
        wide = TILE * 2**z / 36000 * step
        high = wide / math.cos(math.radians(latitude))
        # A lone record must not become 100% dense when its square fills the screen.
        di, dj = max(1, int(AROUND / wide)), max(1, int(AROUND / high))
        whole = (2 * di + 1) * (2 * dj + 1)

        columns, rows = zip(*(square for squares in here.values() for square in squares))
        i0, i1, j0, j1 = min(columns) - di, max(columns) + di, min(rows) - dj, max(rows) + dj
        # At high zoom even the next recorded row may be several cells away.
        half = step / 200
        left, top = pixels(middle(i0, step) - half, middle(j1, step) + half, z)
        right, bottom = pixels(middle(i1, step) + half, middle(j0, step) - half, z)
        around = []
        for x in range(int(left // CELL), int(right // CELL) + 1):
            wrap, column = divmod(x, TILE * 2**z // CELL)
            for y in range(int(top // CELL), int(bottom // CELL) + 1):
                around.append((self.squares(z, column, y, what), wrap * (36000 // step)))
        ranked = []
        for name, squares in here.items():
            count = window({(i + shift, j) for cell, shift in around if name in cell for i, j in cell[name]
                            if i0 <= i + shift <= i1 and j0 <= j <= j1}, di, dj)
            spots = sorted(((count(i, j) / whole, i, j) for i, j in squares), key=lambda s: (-s[0], crc32(f"{name}{s[1]},{s[2]}".encode())))
            ranked.append((spots, name))
        ranked.sort(key=lambda r: (-r[0][0][0], r[1]))
        sizes = [max(SMALL, LARGE * math.sqrt(spots[0][0])) for spots, _ in ranked]
        shrink = min(1, math.sqrt(FILL * CELL**2 / sum(s * s for s in sizes[:MAIN])))
        return ranked, shrink, wide, min(high, CELL)

    def _cell(self, z, cx, cy, what):
        """[(x, y, size, species, country, square)] of the leaves in a cell, x and y in pixels of the world at this zoom."""
        here = self.squares(z, cx, cy, what)
        if not here:
            return []
        placed = self._neighbours(self.cell, z, cx, cy, what, earlier(cx, cy))
        x0, y0, reach = cx * CELL, cy * CELL, LARGE * SPREAD + GAP
        close = [leaf[:3] for leaf in placed if x0 - reach < leaf[0] < x0 + CELL + reach and y0 - reach < leaf[1] < y0 + CELL + reach]
        ranked, shrink, wide, high = self.ranked(z, cx, cy, what)
        sizes = [max(SMALL, LARGE * math.sqrt(spots[0][0])) for spots, _ in ranked]
        room, step = FILL * CELL**2, self.step(z)

        # The free space: what the leaves of all species here would cover, against what they may.
        loose = max(1, min(SPREAD, math.sqrt(room / sum(s * s for s in sizes))))
        genus = what and what[0]
        spreads = (loose, 1) if loose > 1 and not genus else (1,)
        tries = 1 if step > 1 else max(1, min(40, int(wide * high / 200)))
        mine = []
        for spots, name in ranked:
            if room <= 0:
                break
            same = [(leaf[:2], leaf[5]) for leaf in placed if leaf[3] == name]
            seed = 0 if genus else crc32(name.encode())
            for spread, (density, i, j) in [(spread, spot) for spread in spreads for spot in spots[:40]]:
                if any((i, j) == square for _, square in same):
                    continue
                size = max(SMALL, LARGE * math.sqrt(density) * shrink)
                country, mx, my = here[name][i, j]
                found = None
                # Only move away from a genus dot to show another species sharing that very dot.
                on_dot = genus and not any(leaf[5] == (i, j) for leaf in mine)
                for k in range(1 if on_dot else tries):
                    # A sunflower's spiral fills the square evenly. Each species starts elsewhere on it, or all would stand in rows.
                    k = (k + seed) % tries
                    r, a = 0.45 * math.sqrt(k / tries), k * GOLDEN
                    x, y = mx + r * wide * math.cos(a), my + r * high * math.sin(a)
                    if not (x0 <= x < x0 + CELL and y0 <= y < y0 + CELL) or any(math.dist((x, y), p) < APART for p, _ in same):
                        continue
                    if all((x - px)**2 + (y - py)**2 >= ((size + s) / 2 * spread + GAP)**2 for px, py, s in close):
                        found = x, y, round(size), name, country, (i, j)
                        break
                if found:
                    close.append(found[:3])
                    mine.append(found)
                    room -= found[2]**2
                    break
        return mine

    def _more(self, z, cx, cy, what):
        """The leaves of the second round, like those of `cell`."""
        here = self.squares(z, cx, cy, what)
        if not here:
            return []
        genus = what and what[0]
        room = FILL * CELL**2 - sum(leaf[2]**2 for leaf in self.cell(z, cx, cy, what))
        if not genus and room > 0:
            return []
        placed = self._neighbours(self.cell, z, cx, cy, what)
        placed.extend(self._neighbours(self.more, z, cx, cy, what, earlier(cx, cy)))
        ranked, shrink, _, _ = self.ranked(z, cx, cy, what)
        if not genus:
            return self._fill_gaps(z, cx, cy, what, placed, ranked, shrink)
        spots = sorted(((density, name, i, j) for spots, name in ranked for density, i, j in spots),
                       key=lambda s: (-s[0], crc32(f"{s[1]}{s[2]},{s[3]}".encode()), s[1:]))
        mine, drawn = [], {(leaf[3], leaf[5]) for leaf in placed}
        candidates = []
        for density, name, i, j in spots:
            if (name, (i, j)) in drawn:
                continue
            country, x, y = here[name][i, j]
            size = max(SMALL, round(LARGE * math.sqrt(density) * shrink))
            candidates.append((math.inf, (x, y, size, name, country, (i, j))))

        for leaf in placed:
            candidates = with_clearance(candidates, leaf)
        while candidates and room > 0:
            _, leaf = max(candidates, key=lambda candidate: candidate[0])
            mine.append(leaf)
            room -= leaf[2]**2
            candidates = with_clearance(candidates, leaf)
        return mine

    def _fill_gaps(self, z, cx, cy, what, placed, ranked, shrink):
        """After the budget runs out, only fill gaps wide enough for a large leaf."""
        here = self.squares(z, cx, cy, what)
        drawn = {leaf[3] for leaf in self.cell(z, cx, cy, what)}
        by_name = {}
        close = []
        reach = LARGE + GAP
        for px, py, _, name, _, square in placed:
            by_name.setdefault(name, []).append((px, py, square))
            if cx * CELL - reach < px < (cx + 1) * CELL + reach and cy * CELL - reach < py < (cy + 1) * CELL + reach:
                close.append((px, py))
        mine = []
        for spots, name in ranked:
            if name in drawn:
                continue
            same = by_name.get(name, ())
            for density, i, j in spots:
                country, x, y = here[name][i, j]
                if x // CELL != cx or y // CELL != cy:
                    continue
                if any(square == (i, j) or math.hypot(x - px, y - py) < APART for px, py, square in same):
                    continue
                if any((x - px)**2 + (y - py)**2 < reach**2 for px, py in close):
                    continue
                size = max(SMALL, round(LARGE * math.sqrt(density) * shrink))
                leaf = x, y, size, name, country, (i, j)
                mine.append(leaf)
                close.append((x, y))
                break
        return mine

    def leaves(self, z, cx, cy, what):
        return self.cell(z, cx, cy, what) + self.more(z, cx, cy, what)

    def _rooms(self, z, cx, cy, what):
        """For each leaf of a cell, the size it can grow to. Two neighbours share the distance between them in proportion to their sizes."""
        mine = self.leaves(z, cx, cy, what)
        near = [leaf[:3] for leaf in self._neighbours(self.leaves, z, cx, cy, what)] if mine else []
        rooms = []
        for x, y, size, *_ in mine:
            free = min((2 * (math.dist((x, y), (px, py)) - GAP) / (size + s) for px, py, s in near if (px, py) != (x, y)), default=ROOM)
            rooms.append(max(size, min(ROOM, int(size * free / 4) * 4)))   # in steps of 4, so that leaves alike share a feature of the tile
        return rooms

    def tile(self, z, x, y, *what):
        """(x, y, size, room, species, country) of the leaves of a tile, x and y from 0 to 1 within it."""
        with self.lock:
            return [((px / TILE) - x, (py / TILE) - y, size, room, name, country)
                    for cy in (2 * y, 2 * y + 1) for cx in (2 * x, 2 * x + 1)
                    for (px, py, size, name, country, _), room in zip(self.leaves(z, cx, cy, what), self.rooms(z, cx, cy, what))]


def with_clearance(candidates, leaf):
    """Update each candidate's nearest squared distance and discard any that are too close."""
    px, py, size, *_ = leaf
    remaining = []
    for nearest, candidate in candidates:
        x, y, other_size, *_ = candidate
        distance = (x - px)**2 + (y - py)**2
        if distance >= max(AGAIN, (size + other_size) / 2 + GAP)**2:
            remaining.append((min(nearest, distance), candidate))
    return remaining


def earlier(cx, cy):
    """Where the neighbours of a cell are that are filled in the rounds before its own."""
    turn = lambda cx, cy: cx % 2 + 2 * (cy % 2)
    return [(dx, dy) for dx, dy in NEARBY if turn(cx + dx, cy + dy) < turn(cx, cy)]


def window(squares, di, dj):
    """A function that counts the squares within di columns and dj rows of a given one."""
    if not di and not dj:
        return lambda i, j: 1
    i0, j0 = min(i for i, _ in squares), min(j for _, j in squares)
    columns, rows = max(i for i, _ in squares) - i0 + 1, max(j for _, j in squares) - j0 + 1
    if len(squares) * len(squares) < 4 * columns * rows:
        return lambda i, j: sum(abs(a - i) <= di and abs(b - j) <= dj for a, b in squares)
    line = [[0] * columns for _ in range(rows)]
    for i, j in squares:
        line[j - j0][i - i0] = 1
    sums = [[0] * (columns + 1)]   # number of squares above and to the left
    for j in range(rows):
        sums.append(list(map(add, accumulate(line[j], initial=0), sums[-1])))

    def count(i, j):
        a, b = max(0, i - i0 - di), min(columns, i - i0 + di + 1)
        c, d = max(0, j - j0 - dj), min(rows, j - j0 + dj + 1)
        return sums[d][b] - sums[c][b] - sums[d][a] + sums[c][a]

    return count
