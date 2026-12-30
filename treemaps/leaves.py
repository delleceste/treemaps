"""Draw a leaf icon for every tree genus of Europe, and for species that differ clearly from the rest of their genus.

Run:  python -m treemaps.leaves          writes web/leaves.json

The file holds {box, shapes: {shape: SVG path}, genera: {genus: shape}, species: {species: shape}}. A path is a silhouette in
one colour (fill rule nonzero), in a square of `box` units, stem down, so that it can be tinted, or drawn on a canvas.
The icons are schematic: they show the kind of leaf (lobed, toothed, feathered, needles in twos...), not an identification key.
"""

import json
from math import cos, exp, hypot, pi, radians, sin
from pathlib import Path

BOX, EDGE = 256, 8   # a grid fine enough for whole numbers
OUT = Path(__file__).resolve().parent.parent / "web" / "leaves.json"

# ---- drawing: a shape is a list of closed outlines; solids turn one way, holes (veins) the other ----


def area(points):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1])) / 2


def solid(points):
    return points if area(points) > 0 else points[::-1]


def hole(points):
    return solid(points)[::-1]


def move(shape, x=0, y=0, turn=0, size=1):
    """Turn clockwise by degrees, scale, then shift."""
    c, s = cos(radians(turn)) * size, sin(radians(turn)) * size
    return [[(px * c + py * s + x, -px * s + py * c + y) for px, py in line] for line in shape]


def strip(x1, y1, x2, y2, w1, w2=None):
    """A straight tapered line."""
    w2 = w1 if w2 is None else w2
    d = hypot(x2 - x1, y2 - y1) or 1
    nx, ny = (y2 - y1) / d / 2, (x1 - x2) / d / 2
    return [(x1 + nx * w1, y1 + ny * w1), (x2 + nx * w2, y2 + ny * w2), (x2 - nx * w2, y2 - ny * w2), (x1 - nx * w1, y1 - ny * w1)]


def oval(x, y, rx, ry, turn=0, n=20):
    return move([[(rx * cos(2 * pi * i / n), ry * sin(2 * pi * i / n)) for i in range(n)]], x, y, turn)[0]


def blade(long=50, wide=26, p=0.6, q=0.8, edge=None, n=8, depth=2.0, heart=0.0, slant=0.0, bend=0.0, stem=8, veins=0, rib=True, notch=0.0):
    """One leaf blade from (0, 0) upwards. Its half width follows t^p (1-t)^q: a small p gives a broad base, q > 1 a drawn-out tip.

    edge: None, "saw", "round" (scallops), "spine", "lobes" (rounded), "points" (pointed lobes); n per side, depth in units,
    or as a part of the width for lobes. heart: how far the base lobes hang down."""
    top = (p / (p + q)) ** p * (q / (p + q)) ** q
    side, steps = [], 96
    ts = [i / steps for i in range(steps + 1)]
    if edge in ("saw", "spine"):
        ts = sorted(set(ts) | {(k + f) / n for k in range(n) for f in (0.001, 0.7, 0.71)} | {1.0})
    for t in ts:
        h = wide / 2 * t**p * (1 - t) ** q / top
        f, near, up = (t * n) % 1, min(1, 5 * t, 5 * (1 - t)), 0
        if edge == "saw":
            tooth = f / 0.7 if f <= 0.7 else (1 - f) / 0.3
            h, up = h + depth * tooth * near, depth * tooth * 0.7 * near
        elif edge == "round":
            h += depth * abs(sin(pi * f)) * near
        elif edge == "spine":
            tooth = max(0, 1 - abs(f - 0.7) / 0.28) ** 2
            h += depth * tooth * near
        elif edge == "lobes":
            h *= 1 - depth * (0.5 + 0.5 * cos(2 * pi * f)) ** 1.6 * min(1, 4 * t + 0.15) * min(1, 1.9 * (1 - t) + 0.1)
        elif edge == "points":
            h *= 1 - depth * abs(2 * f - 1) ** 0.8 * min(1, 5 * t + 0.1)
            last = 1 - 1 / n
            if t > last:   # the end lobe runs out in a tip
                neck = wide / 2 * last**p * (1 - last) ** q / top * (1 - depth)
                g = (t - last) * n
                h, up = neck * (1 + 0.5 * sin(pi * min(1, 1.6 * g))) * (1 - g) ** 0.8, (slant * wide * 0.45 + 2) * g
        y = long * t + up + slant * h - heart * long * (h / (wide / 2)) * (1 - t) ** 3 - notch * exp(-((h / (wide * 0.16)) ** 2)) * (t > 0.7)
        side.append((h, y))
    curve = [(bend * (y / long) ** 2 * long, y) for _, y in side]
    out = [solid([(c[0] + h, y) for (h, y), c in zip(side, curve)] + [(c[0] - h, y) for (h, y), c in zip(side[::-1], curve[::-1])])]

    def at(y):
        return bend * (y / long) ** 2 * long

    if rib:
        ys = [long * (0.05 + 0.8 * i / 12) for i in range(13)]
        w = min(1.7, wide * 0.11)
        out.append(hole([(at(y) + w / 2 * (1 - i / 16), y) for i, y in enumerate(ys)] + [(at(y) - w / 2 * (1 - i / 16), y) for i, y in reversed(list(enumerate(ys)))]))
    for k in range(veins):
        t = 0.16 + 0.6 * k / max(1, veins - 1)
        h = wide / 2 * t**p * (1 - t) ** q / top * (1 - (depth * 0.4 if edge in ("lobes", "points") else 0))
        reach = 0.72   # as far as the vein stays well inside the blade
        while reach > 0.2:
            up = t + reach * h * (0.7 + slant) / long
            if up < 0.96 and reach * h < 0.78 * wide / 2 * up**p * (1 - up) ** q / top:
                break
            reach -= 0.04
        if reach * h < 3:
            continue
        for s in (-1, 1):
            x = at(long * t)
            out.append(hole(strip(x + s * 1.7, long * t + 1, x + s * h * reach, long * t + reach * h * (0.7 + slant), 1.2, 0.7)))
    if stem:
        out.append(solid(strip(0, -stem, 0, 1.5, 2.4, 2)))
    return out


def hand(lobes, stem=16, core=0, **kw):
    """Lobes or leaflets spreading from the top of the stem: (degrees from upright, length, width)."""
    out = [solid(strip(0, -stem, 0, 2, 2.4, 2.4))]
    for turn, long, wide in lobes:
        out += move(blade(long, wide, stem=0, **kw), turn=turn)
    if core:
        out.append(solid(oval(0, core * 0.55, core, core)))
    return out


def feather(pairs, long, wide, end=True, angle=60, span=46, stem=10, taper=0.35, drop=0, **kw):
    """Leaflets in pairs along a midrib (or leaves along a twig)."""
    kw = dict(p=0.7, q=0.8, rib=False) | kw
    out = [solid(strip(0, -stem, 0, span, 2.4, 1.4))]
    for i in range(pairs):
        f = i / max(1, pairs - 1)
        size = 1 - taper * abs(f - 0.35) / 0.65
        for s in (-1, 1):
            out += move(blade(long, wide, stem=0, **kw), s * 0.6, span * (0.04 + (0.94 if not end else 0.86) * f) - drop * (s > 0), s * (angle - 18 * f), size)
    if end:
        out += move(blade(long, wide, stem=0, **kw), 0, span - 1)
    return out


def shoot(n, long, wide, angle=70, span=52, stem=8, tip=True, close=20, bow=0.0, thick=2.2):
    """Needles along a twig."""
    out = [solid(strip(0, -stem, 0, span, thick, thick * 0.7))]
    for i in range(n):
        f = i / (n - 1)
        size = 1 - 0.45 * f**2
        for s in (-1, 1):
            out += move([needle(long, wide, s * bow)], 0, span * f, s * (angle - close * f), size)
    if tip:
        out += move([needle(long * 0.55, wide)], 0, span - 1)
    return out


def needle(long, wide, bow=0.0):
    ys = [long * i / 8 for i in range(9)]
    half = [wide / 2 * min(1, 0.6 + i, (8.4 - i) / 2.4) for i in range(9)]
    mid = [bow * long * (y / long) ** 2 for y in ys]
    return solid([(m + h, y) for m, h, y in zip(mid, half, ys)] + [(m - h, y) for m, h, y in reversed(list(zip(mid, half, ys)))])


def bundle(turns, long, wide=2.6, bow=0.12):
    """Pine needles held together at the base by a sheath."""
    out = [solid(strip(0, -7, 0, 6, 4.4, 5))]
    for t in turns:
        out += move([needle(long, wide, bow * (t > 0) - bow * (t < 0))], 0, 3, t)
    return out


def tuft(n, long, wide=2, spread=200):
    """Needles or sword leaves in a rosette."""
    out = [solid(strip(0, -12, 0, 2, 4, 5)), solid(oval(0, 1, 3.6, 3.6))]
    for i in range(n):
        t = -spread / 2 + spread * i / (n - 1)
        out += move([needle(long * (1 - 0.12 * (i % 2)), wide)], 0, 1, t)
    return out


def spray(turn=40, thick=4.4, pairs=5, sub=3, long=56, ratio=0.5):
    """A flat spray of scale leaves, as in cypresses: twigs on twigs, with rounded ends."""
    out = []

    def branch(x, y, a, size, w, level):
        dx, dy = sin(radians(a)), cos(radians(a))
        out.append(solid(strip(x, y, x + dx * size, y + dy * size, w, w * 0.8)))
        out.append(solid(oval(x + dx * size, y + dy * size, w * 0.4, w * 0.4, 0, 10)))
        count = (sub, pairs)[level - 1] if level else 0
        for i in range(count):
            f = 0.12 + 0.72 * i / max(1, count - 1)
            for s in (-1, 1):
                g = f + 0.05 * s   # the sides alternate
                branch(x + dx * size * g, y + dy * size * g, a + s * turn, size * ratio * (1.08 - 0.75 * f), w * 0.82, level - 1)

    branch(0, 0, 0, long, thick, 2)
    return out


def twig(pairs, long, wide, **kw):
    return feather(pairs, long, wide, **(dict(angle=58, taper=0.25, rib=wide > 7) | kw))


def fan_palm(n=13, long=40, spread=230, fused=17):
    out = [solid(strip(0, -20, 0, 2, 3, 3)), solid(oval(0, 3, fused, fused))]
    for i in range(n):
        out += move([needle(long, 5.2)], 0, 1, -spread / 2 + spread * i / (n - 1))
    return out


def ginkgo():
    edge = [(-28, 24)]
    for i in range(29):
        a = radians(-68 + 136 * i / 28)
        r = 40 + 1.3 * sin(i * 1.9) - 15 * exp(-((i - 14) / 1.3) ** 2)
        edge.append((sin(a) * r, 2 + cos(a) * r))
    out = [solid([(0, 0), *edge[1:]]), solid(strip(0, -20, 0, 2, 2.2, 2.6))]
    for a in (-46, -30, -14, 14, 30, 46):
        out.append(hole(strip(sin(radians(a)) * 13, 2 + cos(radians(a)) * 13, sin(radians(a)) * 29, 2 + cos(radians(a)) * 29, 0.9, 1.3)))
    return out


def tulip_tree():
    half = [(0, 2), (12, 0), (20, 4), (27, 12), (18, 18), (17, 24), (25, 38), (14, 36), (0, 29)]
    return [solid(half + [(-x, y) for x, y in half[1:-1]][::-1]), solid(strip(0, -18, 0, 4, 2.4, 2.4)), hole(strip(0, 5, 0, 25, 1.7, 1)),
            *[hole(strip(s * 1.8, 9, s * 15, 15, 1.2, 0.8)) for s in (-1, 1)], *[hole(strip(s * 1.8, 17, s * 15, 31, 1.2, 0.8)) for s in (-1, 1)]]


def two_lobes():
    """Bauhinia: like the print of a hoof."""
    out = [solid(strip(0, -14, 0, 4, 2.4, 2.4))]
    for s in (-1, 1):
        out += move([oval(0, 20, 12.5, 21)], s * 9, 0, s * 9)
    return out


def paddle(slits=5):
    out = blade(62, 24, 0.45, 0.45, stem=12)
    for k in range(slits):
        for s in (-1, 1):
            y = 12 + 9 * k + 3 * (s > 0)
            out.append(hole(strip(s * 4, y, s * 13, y + 4, 0.6, 1.8)))
    return out


def pads():
    pad = [(0, 0, 11, 15, 0), (-13, 23, 8.5, 12, -38), (12, 24, 9, 13, 32), (0, 33, 7, 10, 0)]
    out = [solid(oval(*p)) for p in pad]
    for x, y, rx, ry, a in pad:
        for u, v in ((0, 0.5), (-0.45, 0), (0.45, 0), (0, -0.5)):
            out.append(hole(move([oval(u * rx, v * ry, 1.1, 1.1, 0, 8)], x, y, a)[0]))
    return out


def column(arms=True):
    out = [solid(oval(0, 28, 7.5, 30)), *[hole(strip(x, 6, x, 48, 1.3)) for x in (-2.6, 2.6)]]
    for s, y in ((-1, 14), (1, 22)) if arms else ():
        out += [solid(strip(0, y, s * 16, y + 3, 7, 7)), solid(oval(s * 16, y + 14, 4.6, 13))]
    return out


def whip(n=5, long=60):
    """Casuarina: jointed green twigs in place of leaves."""
    out = [solid(strip(0, -8, 0, 4, 4, 4))]
    for i in range(n):
        turn = -36 + 72 * i / (n - 1)
        for k in range(8):
            out += move([solid(strip(0, k * long / 8, 0, (k + 0.82) * long / 8, 2.6, 2.6))], turn=turn)
    return out


PALM5 = [(0, 40, 21), (-48, 36, 19), (48, 36, 19), (-100, 23, 14), (100, 23, 14)]
POINTED = dict(p=0.75, q=1.0)

# ---- shapes: name -> (outlines, degrees to lean, so that long leaves fill the square) ----

SHAPES = {
    # simple blades
    "round-notched-saw": (blade(40, 37, 0.5, 0.42, "saw", 13, 1.5, veins=5, stem=12, notch=6), 0),                 # alder
    "round-saw-tip": (blade(44, 37, 0.42, 0.62, "saw", 11, 2.6, heart=0.1, veins=5, stem=8), 0),                      # hazel
    "round-wavy": (blade(38, 40, 0.45, 0.5, "round", 7, 2.2, veins=3, stem=26), 0),                                  # aspen
    "round": (blade(40, 35, 0.6, 0.45, veins=5, stem=16), 0),                                                       # smoke tree
    "round-saw": (blade(40, 33, 0.5, 0.62, "saw", 15, 1.3, veins=4, stem=17), 0),                                     # pear
    "heart": (blade(42, 40, 0.42, 0.55, heart=0.2, veins=3, stem=16), 0),                                            # Judas tree
    "heart-tip": (blade(48, 38, 0.38, 0.95, heart=0.2, veins=3, stem=14), 0),                                        # lilac
    "heart-large": (blade(50, 47, 0.36, 0.8, heart=0.2, veins=4, stem=14), 0),                                       # paulownia, catalpa
    "heart-saw": (blade(44, 40, 0.38, 0.72, "saw", 13, 2, heart=0.17, veins=4, stem=15), 0),                          # lime
    "heart-coarse-saw": (blade(48, 38, 0.38, 0.85, "saw", 8, 3.4, heart=0.17, veins=4, stem=12), 0),                  # mulberry
    "triangle-saw": (blade(44, 34, 0.3, 1.05, "saw", 9, 2.6, veins=5, stem=14), 0),                                   # birch
    "triangle-wide": (blade(44, 42, 0.26, 1.0, "round", 9, 1.1, veins=4, stem=18), 0),                                # black poplar
    "egg-saw-veined": (blade(52, 29, 0.5, 0.8, "saw", 13, 2, veins=8, stem=7), 0),                                     # hornbeam
    "egg-wavy-veined": (blade(48, 32, 0.6, 0.68, "round", 7, 0.8, veins=7, stem=8), 0),                               # beech
    "egg-lopsided-saw": (move(blade(50, 32, 0.5, 0.85, "saw", 11, 2.6, veins=7, stem=5, bend=0.1), turn=0), 0),       # elm
    "egg-long-tip-saw": (blade(54, 25, 0.42, 1.25, "saw", 11, 1.8, veins=4, stem=8), 0),                              # hackberry
    "egg-saw": (blade(50, 29, 0.55, 0.78, "saw", 15, 1.5, veins=5, stem=12), 0),                                       # cherry, apple
    "egg": (blade(48, 29, 0.55, 0.7, veins=5, stem=10), 0),                                                          # entire, generic
    "egg-arching-veins": (blade(50, 30, 0.55, 0.85, veins=3, stem=9, slant=0.3), 0),                                 # dogwood
    "egg-felted": (blade(46, 34, 0.55, 0.6, "round", 9, 0.6, veins=6, stem=6), 0),                                    # quince, wayfaring tree
    "egg-large": (blade(56, 28, 0.75, 0.6, veins=7, stem=6), 0),                                                     # magnolia
    "egg-three-nerved": (blade(46, 31, 0.45, 0.85, "saw", 13, 1, veins=2, slant=0.7, stem=6), 0),                     # Christ's thorn
    "long": (blade(58, 17, 0.7, 0.75, veins=6, stem=8), 38),                                                         # laurel
    "long-wavy": (blade(58, 18, 0.7, 0.75, "round", 8, 0.9, veins=5, stem=8), 38),                                   # bay
    "long-saw": (blade(60, 18, 0.7, 0.8, "saw", 16, 1.4, veins=8, stem=6), 38),                                       # strawberry tree, loquat
    "long-coarse-saw": (blade(62, 18, 0.65, 0.85, "saw", 12, 2.8, veins=9, stem=5), 38),                              # chestnut
    "narrow": (blade(62, 9.5, 0.7, 0.85, stem=6), 40),                                                               # olive
    "narrow-saw": (blade(64, 10, 0.7, 1.05, "saw", 20, 0.8, stem=5), 40),                                            # white willow
    "sickle": (blade(62, 11, 0.6, 1.0, bend=0.28, stem=8), 28),                                                      # eucalyptus
    "spoon": (blade(48, 24, 1.1, 0.4, veins=4, stem=6), 25),                                                         # pittosporum
    "spoon-saw": (blade(50, 25, 1.1, 0.5, "saw", 11, 1.7, veins=5, stem=6), 25),                                      # coyote brush
    "spiny": (blade(50, 24, 0.6, 0.75, "spine", 5, 9, veins=4, stem=7), 0),                                           # holly
    "spiny-small": (blade(46, 30, 0.45, 0.6, "spine", 6, 6, veins=5, stem=6), 0),                                     # kermes and cork oak
    "spiny-soft": (blade(54, 21, 0.55, 0.8, "spine", 7, 3.4, veins=6, stem=8), 0),                                    # holm oak
    "bent-saw": (blade(50, 33, 0.38, 0.95, "saw", 7, 3.4, heart=0.1, veins=4, stem=18), 0),                           # large toothed
    # lobed blades
    "oak-round": (blade(56, 45, 0.95, 0.5, "lobes", 4, 0.55, slant=0.2, stem=7), 0),
    "oak-shallow": (blade(56, 38, 0.8, 0.55, "lobes", 6, 0.3, slant=0.15, veins=3, stem=9), 0),
    "oak-toothed": (blade(58, 35, 0.75, 0.65, "points", 6, 0.5, slant=0.2, stem=7), 0),
    "oak-pointed": (blade(56, 60, 0.75, 0.6, "points", 4, 0.72, slant=0.32, veins=0, stem=8), 0),
    "hawthorn": (blade(42, 52, 0.55, 0.65, "points", 3, 0.74, slant=0.3, stem=14), 0),
    "service": (blade(48, 44, 0.45, 0.75, "points", 4, 0.46, slant=0.3, veins=4, stem=15), 0),
    "whitebeam-lobed": (blade(52, 33, 0.55, 0.65, "points", 7, 0.24, slant=0.25, veins=6, stem=9), 0),
    "alder-lobed": (blade(50, 34, 0.5, 0.72, "points", 8, 0.17, slant=0.2, veins=7, stem=11), 0),
    # lobes spreading like a hand
    "maple": (hand(PALM5, 18, 7, edge="saw", n=5, depth=2.6, **POINTED), 0),
    "maple-pointed": (hand([(0, 42, 21), (-50, 40, 20), (50, 40, 20), (-102, 26, 14), (102, 26, 14)], 18, 8, edge="points", n=3, depth=0.42, p=0.7, q=0.9), 0),
    "maple-blunt": (hand([(0, 38, 20), (-52, 33, 18), (52, 33, 18), (-104, 18, 13), (104, 18, 13)], 18, 7, edge="lobes", n=2, depth=0.2, p=0.8, q=0.42), 0),
    "maple-three": (hand([(0, 36, 19), (-62, 33, 18), (62, 33, 18)], 20, 6, p=0.65, q=0.6), 0),
    "maple-fine": (hand([(a, 42 - abs(a) * 0.12, 12) for a in (-116, -78, -39, 0, 39, 78, 116)], 14, 5, edge="saw", n=8, depth=1, p=0.9, q=1.2), 0),
    "plane": (hand([(0, 42, 24), (-50, 40, 22), (50, 40, 22), (-100, 24, 15), (100, 24, 15)], 15, 9, edge="points", n=3, depth=0.3, p=0.6, q=0.85), 0),
    "star": (hand([(0, 42, 17), (-54, 39, 16), (54, 39, 16), (-108, 30, 14), (108, 30, 14)], 18, 6, edge="saw", n=9, depth=0.9, p=0.75, q=0.95), 0),
    "fig": (hand([(0, 44, 21), (-48, 38, 18), (48, 38, 18), (-104, 24, 14), (104, 24, 14)], 14, 8, p=1.0, q=0.35), 0),
    "white-poplar": (hand([(0, 36, 25), (-62, 27, 21), (62, 27, 21)], 17, 9, edge="round", n=3, depth=2.2, p=0.5, q=0.55), 0),
    "guelder": (hand([(0, 38, 21), (-44, 36, 19), (44, 36, 19)], 16, 6, edge="saw", n=5, depth=2.8, p=0.7, q=0.85), 0),
    "castor": (hand([(a, 40 - abs(a) * 0.09, 13) for a in (-128, -91, -55, -18, 18, 55, 91, 128)], 16, 9, edge="saw", n=8, depth=1.2, p=0.8, q=0.9), 0),
    "cassava": (hand([(a, 40 - abs(a) * 0.1, 9) for a in (-120, -80, -40, 0, 40, 80, 120)], 18, 4, p=0.9, q=0.8), 0),
    "passion": (hand([(0, 38, 18), (-68, 32, 16), (68, 32, 16)], 14, 7, p=0.7, q=0.75), 0),
    "ginkgo": (ginkgo(), 0),
    "tulip-tree": (tulip_tree(), 0),
    "hoof": (two_lobes(), 0),
    # leaflets
    "horse-chestnut": (hand([(a, 43 - abs(a) * 0.13, 15) for a in (-120, -78, -38, 0, 38, 78, 120)], 20, edge="saw", n=10, depth=0.9, p=1.25, q=0.5), 0),
    "chaste-tree": (hand([(a, 42 - abs(a) * 0.16, 9) for a in (-100, -50, 0, 50, 100)], 22, p=0.8, q=1.0), 0),
    "three": (hand([(0, 36, 19), (-78, 33, 18), (78, 33, 18)], 24, p=0.75, q=0.65), 0),
    "three-small": (feather(3, 11, 8, True, 62, 40, taper=0.1, p=0.8, q=0.45), 0),
    "ash": (feather(4, 25, 9.5, edge="saw", n=8, depth=0.8, angle=62), 0),
    "ash-narrow": (feather(5, 25, 6, edge="saw", n=6, depth=0.7, angle=58), 0),
    "manna-ash": (feather(3, 24, 12, edge="round", n=6, depth=0.5, angle=68), 0),
    "rowan": (feather(6, 21, 6.6, edge="saw", n=9, depth=0.9, angle=68, taper=0.2), 0),
    "walnut": (feather(3, 27, 14, angle=66, taper=0.3, rib=True), 0),
    "black-walnut": (feather(8, 21, 5.6, edge="saw", n=8, depth=0.5, angle=68, q=1.0, taper=0.3), 0),
    "hickory": (feather(2, 32, 13, edge="saw", n=9, depth=0.8, angle=60, span=34, stem=16, taper=0.2, p=0.9), 0),
    "elder": (feather(2, 27, 13, edge="saw", n=9, depth=1.1, angle=70, span=32, stem=16, taper=0.1, q=0.95), 0),
    "robinia": (feather(6, 17, 9.5, angle=74, taper=0.15, p=0.5, q=0.45), 0),
    "tree-of-heaven": (feather(9, 21, 5.6, angle=70, taper=0.3, p=0.4, q=1.0, span=52), 0),
    "sumac": (feather(8, 23, 5.4, edge="saw", n=7, depth=0.9, angle=64, taper=0.3, p=0.5, q=0.95, span=50), 0),
    "mastic": (feather(4, 20, 8.5, False, 60, 40, taper=0.1), 0),
    "terebinth": (feather(4, 21, 10, angle=64, taper=0.15), 0),
    "carob": (feather(3, 20, 15, False, 66, 36, taper=0.05, p=0.5, q=0.4), 0),
    "honey-locust": (feather(10, 14, 4.4, False, 74, 52, taper=0.2), 0),
    "pepper-tree": (feather(8, 21, 3.4, angle=62, span=56, taper=0.3), 0),
    "tooth-leaflets": (feather(4, 23, 10, edge="points", n=4, depth=0.3, angle=62, taper=0.25), 0),
    "mimosa": (feather(8, 24, 5.2, False, 68, 52, taper=0.35, edge="saw", n=8, depth=1.5, p=0.4, q=0.4), 0),
    "silk-tree": (feather(5, 27, 8, False, 62, 48, taper=0.25, edge="saw", n=9, depth=2.0, p=0.4, q=0.4), 0),
    "chinaberry": (feather(3, 27, 17, angle=66, taper=0.4, edge="points", n=3, depth=0.62, slant=0.3), 0),
    "fern": (feather(12, 27, 4.6, False, 74, span=60, stem=8, taper=0.75, edge="saw", n=7, depth=0.9, p=0.4, q=0.8), 0),
    "silky-oak": (feather(7, 23, 7, angle=54, span=50, taper=0.4, edge="points", n=3, depth=0.6, slant=0.4), 0),
    # small leaves along a twig
    "twig-round": (twig(5, 14, 9.5, p=0.5, q=0.45), 0),
    "twig-egg": (twig(4, 19, 10.5), 0),
    "twig-pointed": (twig(5, 18, 7.6, p=0.55, q=0.9, rib=True), 0),
    "twig-small": (twig(7, 11, 5), 0),
    "twig-narrow": (twig(6, 21, 4.4, angle=46), 0),
    "twig-fine": (shoot(15, 9, 2.0, 58, 54), 0),
    "whorl": (hand([(-42, 52, 9), (0, 58, 9.5), (42, 52, 9)], 12, p=0.7, q=0.9), 0),
    # needles and scales
    "pine-two": (bundle((-9, 9), 60, 3.4), 38),
    "pine-two-short": (bundle((-20, 20), 40, 4.4, 0.2), 0),
    "pine-three": (bundle((-13, 0, 13), 60, 2.8), 38),
    "pine-five": (bundle((-28, -14, 0, 14, 28), 58, 2.1, 0.08), 0),
    "fir": (shoot(13, 19, 2.8, 82, 52, close=26), 0),
    "spruce": (shoot(12, 16, 2.6, 56, 54, close=22), 0),
    "douglas": (shoot(11, 22, 2.4, 66, 52, close=26), 0),
    "yew": (shoot(11, 22, 3.6, 72, 52, close=16), 0),
    "hemlock": (shoot(13, 13, 3.0, 84, 52, close=10), 0),
    "larch": (tuft(17, 34, 2.0, 230), 0),
    "cedar": (tuft(21, 30, 2.6, 280), 0),
    "juniper": (shoot(7, 20, 2.6, 62, 50, close=8), 0),
    "redwood": (shoot(11, 18, 3.4, 70, 52, close=26), 0),
    "swamp-cypress": (shoot(14, 19, 2.1, 76, 54, close=20, thick=1.6), 0),
    "awl": (shoot(9, 19, 4.4, 58, 50, close=18, bow=-0.28, thick=4), 0),
    "monkey-puzzle": (shoot(6, 25, 8, 62, 46, close=22, thick=6), 0),
    "podocarp": (shoot(8, 27, 4.6, 62, 46, close=20), 0),
    "cypress": (spray(38, 4.4, 5, 2, ratio=0.5), 0),
    "flat-spray": (spray(48, 5.0, 5, 3, ratio=0.62), 0),
    "tamarisk": (spray(32, 2.4, 7, 4, ratio=0.55), 0),
    "she-oak": (whip(), 0),
    # palms, swords and succulents
    "fan-palm": (fan_palm(), 0),
    "feather-palm": (feather(14, 28, 3.2, False, 60, span=60, stem=8, taper=0.5), 0),
    "swords": (tuft(13, 46, 4.6, 210), 0),
    "aloe": (tuft(9, 44, 8.0, 190), 0),
    "banana": (paddle(), 30),
    "prickly-pear": (pads(), 0),
    "column-cactus": (column(), 0),
}

# ---- which shape each genus has ----

GENERA = {
    "Abies": "fir", "Acacia": "mimosa", "Acer": "maple", "Adenocarpus": "three-small", "Aesculus": "horse-chestnut", "Ailanthus": "tree-of-heaven",
    "Alangium": "heart-tip", "Albizia": "silk-tree", "Allocasuarina": "she-oak", "Alnus": "round-notched-saw", "Aloe": "aloe", "Alsophila": "fern",
    "Amelanchier": "round-saw", "Anagyris": "three", "Annona": "egg", "Aralia": "elder", "Araucaria": "monkey-puzzle", "Arbutus": "long-saw",
    "Aria": "whitebeam-lobed", "Arsorbus": "whitebeam-lobed", "Baccharis": "spoon-saw", "Bauhinia": "hoof", "Berberis": "spoon", "Betula": "triangle-saw",
    "Brachychiton": "passion", "Brachyglottis": "egg-felted", "Broussonetia": "heart-coarse-saw", "Brugmansia": "egg-large", "Buddleja": "long-saw",
    "Buxus": "twig-round", "Callitropsis": "flat-spray", "Calocedrus": "flat-spray", "Caragana": "mastic", "Carpinus": "egg-saw-veined", "Carya": "hickory",
    "Cascabela": "narrow", "Castanea": "long-coarse-saw", "Casuarina": "she-oak", "Catalpa": "heart-large", "Cedrus": "cedar", "Celtis": "egg-long-tip-saw",
    "Cephalotaxus": "yew", "Ceratonia": "carob", "Cercidiphyllum": "heart", "Cercis": "heart", "Cereus": "column-cactus", "Chamaebuxus": "twig-round",
    "Chamaecyparis": "flat-spray", "Chrysojasminum": "terebinth", "Citrus": "egg", "Cladrastis": "walnut", "Clerodendrum": "heart-tip", "Clethra": "long-saw",
    "Coprosma": "twig-egg", "Cordyline": "swords", "Cormus": "rowan", "Cornus": "egg-arching-veins", "Corylus": "round-saw-tip", "Cotinus": "round",
    "Cotoneaster": "twig-egg", "Crataegus": "hawthorn", "Cryptomeria": "awl", "Cupressus": "cypress", "Cydonia": "egg-felted",
    "Cylindropuntia": "column-cactus", "Echinopsis": "column-cactus", "Faidherbia": "silk-tree", "Furcraea": "swords",
    "Marginatocereus": "column-cactus", "Myrtillocactus": "column-cactus", "Cytisus": "three-small", "Dahlia": "elder", "Dicksonia": "fern", "Diospyros": "egg", "Dracaena": "swords",
    "Duranta": "twig-egg", "Elaeagnus": "narrow", "Erica": "twig-fine", "Eriobotrya": "long-saw", "Erythrostemon": "mimosa", "Escallonia": "spoon-saw",
    "Eucalyptus": "sickle", "Eucommia": "egg-saw", "Euonymus": "egg-saw", "Euphorbia": "column-cactus", "Fagus": "egg-wavy-veined", "Ficus": "fig",
    "Frangula": "egg-wavy-veined", "Fraxinus": "ash", "Fuchsia": "egg-saw", "Genista": "twig-fine", "Ginkgo": "ginkgo", "Gleditsia": "honey-locust",
    "Gonocytisus": "three-small", "Grevillea": "silky-oak", "Griselinia": "egg", "Gymnocladus": "silk-tree", "Gymnosporia": "spoon", "Hakea": "twig-fine",
    "Hedlundia": "whitebeam-lobed", "Hesperocyparis": "cypress", "Hibiscus": "guelder", "Hoheria": "egg-saw", "Holodiscus": "hawthorn", "Hydrangea": "egg-saw",
    "Hypericum": "twig-pointed", "Ilex": "spiny", "Jacaranda": "mimosa", "Juglans": "walnut", "Juniperus": "juniper", "Justicia": "long",
    "Kalopanax": "maple-pointed", "Koelreuteria": "tooth-leaflets", "Laburnum": "three", "Larix": "larch", "Laurus": "long-wavy", "Leptospermum": "twig-small",
    "Leucaena": "mimosa", "Ligustrum": "twig-pointed", "Liquidambar": "star", "Liriodendron": "tulip-tree", "Lonicera": "egg", "Luma": "twig-round",
    "Lycium": "twig-narrow", "Maackia": "terebinth", "Maclura": "egg", "Magnolia": "egg-large", "Malus": "egg-saw", "Manihot": "cassava",
    "Melaleuca": "twig-narrow", "Melia": "chinaberry", "Metasequoia": "swamp-cypress", "Morus": "heart-coarse-saw", "Musa": "banana", "Myoporum": "long",
    "Myrica": "long-saw", "Myrsine": "twig-round", "Myrtus": "twig-pointed", "Nerium": "whorl", "Nicotiana": "egg-large", "Nothofagus": "egg-saw-veined",
    "Oemleria": "long", "Olea": "narrow", "Opuntia": "prickly-pear", "Ostrya": "egg-saw-veined", "Paliurus": "egg-three-nerved", "Paraserianthes": "silk-tree",
    "Parasenegalia": "mimosa", "Parkinsonia": "pepper-tree", "Parrotia": "egg-wavy-veined", "Passiflora": "passion", "Paulownia": "heart-large", "Persea": "long",
    "Phellodendron": "walnut", "Philadelphus": "egg-saw", "Phillyrea": "twig-pointed", "Phoenix": "feather-palm", "Photinia": "long-saw", "Phymosia": "guelder",
    "Phytolacca": "egg", "Picea": "spruce", "Pinus": "pine-two", "Pistacia": "terebinth", "Pittosporum": "spoon", "Platanus": "plane", "Platycladus": "flat-spray",
    "Podocarpus": "podocarp", "Populus": "triangle-wide", "Prunus": "egg-saw", "Pseudotsuga": "douglas", "Ptelea": "three", "Pterocarya": "black-walnut",
    "Punica": "twig-narrow", "Pyraria": "egg-felted", "Pyrus": "round-saw", "Quercus": "oak-round", "Rhamnus": "egg-arching-veins", "Rhododendron": "long",
    "Rhus": "sumac", "Ricinus": "castor", "Robinia": "robinia", "Rosa": "manna-ash", "Rubus": "guelder", "Salix": "narrow-saw", "Sambucus": "elder",
    "Sassafras": "passion", "Schinus": "pepper-tree", "Searsia": "three", "Senna": "terebinth", "Sequoia": "redwood", "Sequoiadendron": "awl", "Sesbania": "honey-locust",
    "Shawia": "spiny-small", "Sideroxylon": "long", "Solanum": "egg-large", "Sophora": "honey-locust", "Sorbaria": "sumac", "Sorbus": "rowan", "Staphylea": "elder",
    "Strelitzia": "banana", "Styphnolobium": "robinia", "Styrax": "round", "Syringa": "heart-tip", "Tamarix": "tamarisk", "Tara": "robinia", "Taxodium": "swamp-cypress",
    "Taxus": "yew", "Tecoma": "ash", "Tetraclinis": "cypress", "Tetradium": "walnut", "Thuja": "flat-spray", "Tilia": "heart-saw", "Tipuana": "robinia",
    "Toona": "black-walnut", "Trachycarpus": "fan-palm", "Trema": "egg-long-tip-saw", "Tsuga": "hemlock", "Ulmus": "egg-lopsided-saw", "Vaccinium": "twig-egg",
    "Vachellia": "silk-tree", "Viburnum": "egg-felted", "Vitex": "chaste-tree", "Washingtonia": "fan-palm", "Weigela": "egg-saw", "Wigandia": "bent-saw",
    "Yucca": "swords", "Zelkova": "egg-saw-veined", "Ziziphus": "egg-three-nerved",
}

# ---- species that would be misleading with the shape of their genus: shape -> genus -> species ----

EXCEPTIONS = {
    "spiny-soft": {"Quercus": "ilex rotundifolia"}, "spiny-small": {"Quercus": "suber coccifera calliprinos"},
    "oak-toothed": {"Quercus": "cerris trojana libani macrolepis ithaburensis crenata"}, "oak-shallow": {"Quercus": "pontica canariensis faginea lusitanica"},
    "oak-pointed": {"Quercus": "rubra palustris coccinea velutina"},
    "maple-pointed": {"Acer": "platanoides cappadocicum saccharinum saccharum rubrum"}, "maple-blunt": {"Acer": "campestre opalus obtusatum"},
    "maple-three": {"Acer": "monspessulanum sempervirens buergerianum"}, "maple-fine": {"Acer": "palmatum japonicum"},
    "elder": {"Acer": "negundo"}, "bent-saw": {"Acer": "tataricum"},
    "white-poplar": {"Populus": "alba"}, "round-wavy": {"Populus": "tremula canescens tremuloides grandidentata"}, "egg-saw": {"Populus": "balsamifera trichocarpa", "Rhamnus": "alaternus"},
    "egg-felted": {"Salix": "caprea cinerea aurita atrocinerea appendiculata", "Sorbus": "aria", "Aria": "edulis"},
    "service": {"Sorbus": "torminalis", "Aria": "torminalis", "Crataegus": "azarolus"},
    "long-saw": {"Salix": "pentandra", "Prunus": "lusitanica", "Crataegus": "germanica"}, "narrow": {"Salix": "viminalis elaeagnos", "Pyrus": "salicifolia"},
    "alder-lobed": {"Alnus": "incana rubra"}, "heart": {"Alnus": "cordata", "Populus": "deltoides"},
    "pine-two-short": {"Pinus": "sylvestris mugo uncinata contorta banksiana"}, "pine-three": {"Pinus": "canariensis radiata ponderosa taeda jeffreyi"},
    "pine-five": {"Pinus": "strobus cembra peuce wallichiana parviflora"},
    "cypress": {"Juniperus": "phoenicea thurifera turbinata sabina virginiana chinensis"},
    "manna-ash": {"Fraxinus": "ornus"}, "ash-narrow": {"Fraxinus": "angustifolia"},
    "long": {"Prunus": "laurocerasus", "Pyrus": "elaeagrifolia", "Acacia": "melanoxylon"}, "narrow-saw": {"Prunus": "dulcis persica"},
    "egg": {"Viburnum": "tinus", "Ilex": "perado canariensis", "Ligustrum": "lucidum japonicum", "Ficus": "elastica microcarpa benjamina"},
    "guelder": {"Viburnum": "opulus"}, "mastic": {"Pistacia": "lentiscus"}, "black-walnut": {"Juglans": "nigra cinerea"}, "three": {"Citrus": "trifoliata"},
    "sickle": {"Acacia": "longifolia saligna pycnantha retinodes cyclops"}, "spoon-saw": {"Prunus": "spinosa", "Euonymus": "japonicus"},
}
SPECIES = {f"{genus} {name}": shape for shape, group in EXCEPTIONS.items() for genus, names in group.items() for name in names.split()}


def path(shape, lean=0):
    """SVG path of the shape, leaned and scaled to fill the square."""
    lines = move(shape, turn=lean)
    xs, ys = [x for line in lines for x, _ in line], [y for line in lines for _, y in line]
    k = (BOX - 2 * EDGE) / max(max(xs) - min(xs), max(ys) - min(ys))
    x0, y0 = BOX / 2 - k * (max(xs) + min(xs)) / 2, BOX / 2 + k * (max(ys) + min(ys)) / 2
    out = []
    for line in lines:
        points = [(round(x0 + k * x), round(y0 - k * y)) for x, y in thin(line, 0.16 / k * BOX / 64)]
        steps = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(points, points[1:])]
        out.append(f"M{points[0][0]} {points[0][1]}l" + " ".join(f"{x} {y}" for x, y in steps if x or y) + "z")
    return "".join(out).replace(" -", "-")


def thin(points, limit):
    """Leave out the points that lie within `limit` of the line between their neighbours (Douglas-Peucker)."""
    if len(points) < 3:
        return points
    (ax, ay), (bx, by) = points[0], points[-1]
    d = hypot(bx - ax, by - ay)
    far, at = max((abs((bx - ax) * (ay - y) - (ax - x) * (by - ay)) / d if d > 1e-9 else hypot(x - ax, y - ay), i) for i, (x, y) in enumerate(points[1:-1], 1))
    if far <= limit:
        return [points[0], points[-1]]
    return thin(points[: at + 1], limit)[:-1] + thin(points[at:], limit)


def leaf_of(species):
    """Name of the shape of a species, or None for a genus without one."""
    return SPECIES.get(species) or GENERA.get(species.partition(" ")[0])


def build():
    used = sorted({*GENERA.values(), *SPECIES.values()})
    return dict(box=BOX, shapes={name: path(*SHAPES[name]) for name in used}, genera=GENERA, species=dict(sorted(SPECIES.items())))


def main():
    data = build()
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(OUT, f"{OUT.stat().st_size / 1000:.0f} kB,", len(data["shapes"]), "shapes,", len(GENERA), "genera,", len(SPECIES), "species")


if __name__ == "__main__":
    main()
