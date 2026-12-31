"""The drawing of the leaf icons: see leaves, which says what tree gets which shape and writes them to a file.

A shape is a list of closed outlines; solids turn one way, holes (veins) the other. One unit is about 1/60 of an icon's height.
All of them are drawn here from scratch, from general botanical knowledge: outline, margin, veins, number of needles, fruit.

A line may have a tone, which only the large, detailed icons show: "stem", "needle", "scale", "fruit". Some tones are not in the small icons at all (EXTRA):
"shade", the darker half of a blade; "core", a twig drawn thinner than there; and open lines for "rib", the midrib, "main", the side veins, and "fine", the
small ones. These stand for the wide veins of the small icons, "wide", which the large ones leave out.
"""

from math import atan2, cos, exp, hypot, pi, radians, sin

OPEN = "rib", "main", "fine"
EXTRA = "shade", "core", *OPEN


class Part(list):
    """The points of a line, and its tone."""

    def __init__(self, points, tone=None):
        super().__init__(points)
        self.tone = tone or getattr(points, "tone", None)


def outlines(shape):
    """What the small icons show of a shape."""
    return [line for line in shape if getattr(line, "tone", None) not in EXTRA]


# ---- first set of tools ----


def area(points):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1])) / 2


def solid(points):
    return Part(points if area(points) > 0 else points[::-1], getattr(points, "tone", None))


def hole(points):
    return Part(solid(points)[::-1], getattr(points, "tone", None))


def cut(points):
    return Part(hole(points), "wide")


def wood(points):
    return Part(solid(points), "stem")


def move(shape, x=0, y=0, turn=0, size=1):
    """Turn clockwise by degrees, scale, then shift."""
    c, s = cos(radians(turn)) * size, sin(radians(turn)) * size
    return [Part([(px * c + py * s + x, -px * s + py * c + y) for px, py in line], getattr(line, "tone", None)) for line in shape]


def flip(shape):
    return [Part([(x, -y) for x, y in line][::-1], getattr(line, "tone", None)) for line in shape]


def mirror(shape):
    return [Part([(-x, y) for x, y in line][::-1], getattr(line, "tone", None)) for line in shape]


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

    ring, middle = out[0], [(at(long * i / 12), long * i / 12) for i in range(12)]
    out.append(Part([(at(y) + h, y) for h, y in side] + middle[::-1], "shade"))
    if not rib and wide > 3:
        out.append(Part(middle[:11], "fine"))
    if not veins and wide > 6:
        out += small_veins(middle, ring, max(2.4, long / 9), 52, wide * 0.42, both=True)
    if rib:
        ys = [long * (0.05 + 0.8 * i / 12) for i in range(13)]
        w = min(1.7, wide * 0.11)
        out.append(Part([(at(y), y) for y in ys], "rib"))
        out.append(cut([(at(y) + w / 2 * (1 - i / 16), y) for i, y in enumerate(ys)] + [(at(y) - w / 2 * (1 - i / 16), y) for i, y in reversed(list(enumerate(ys)))]))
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
            ends = (x + s * 1.7, long * t + 1), (x + s * h * reach, long * t + reach * h * (0.7 + slant))
            out += [cut(strip(*ends[0], *ends[1], 1.2, 0.7)), Part([(x, long * t), ends[1]], "main")]
            out += small_veins(ends, ring, 3.4, 44, 6)
    if stem:
        out.append(wood(strip(0, -stem, 0, 1.5, 2.4, 2)))
    return out


def small_veins(line, ring, gap=4.0, turn=42, most=7.0, both=False, start=0.0):
    """Small veins that leave a larger one, left and right in turn, or in pairs, and end inside the outline `ring`."""
    out, way, due, side = [], 0.0, gap * 0.7 + start, 1
    for (ax, ay), (bx, by) in zip(line, line[1:]):
        d = hypot(bx - ax, by - ay)
        while d and due <= way + d:
            x0, y0 = ax + (bx - ax) * (due - way) / d, ay + (by - ay) * (due - way) / d
            for s in (1, -1) if both else (side,):
                heading, x, y, points = atan2(bx - ax, by - ay) + s * radians(turn), x0, y0, [(x0, y0)]
                while hypot(x - x0, y - y0) < most:
                    x, y = x + sin(heading) * 0.7, y + cos(heading) * 0.7
                    heading -= s * 0.035   # bent a little towards the tip
                    if not within(ring, x + sin(heading) * 1.1, y + cos(heading) * 1.1):
                        break
                    points.append((x, y))
                if len(points) > 2:
                    out.append(Part(points[::3] + points[-1:] if len(points) % 3 != 1 else points[::3], "fine"))
            due, side = due + gap, -side
        way += d
    return out


def hand(lobes, stem=16, core=0, **kw):
    """Lobes or leaflets spreading from the top of the stem: (degrees from upright, length, width)."""
    out = [wood(strip(0, -stem, 0, 2, 2.4, 2.4))]
    for turn, long, wide in lobes:
        out += move(blade(long, wide, stem=0, **kw), turn=turn)
    if core:
        out.append(solid(oval(0, core * 0.55, core, core)))
    return out


def feather(pairs, long, wide, end=True, angle=60, span=46, stem=10, taper=0.35, drop=0, **kw):
    """Leaflets in pairs along a midrib (or leaves along a twig)."""
    kw = dict(p=0.7, q=0.8, rib=False) | kw
    out = [wood(strip(0, -stem, 0, span, 2.4, 1.4))]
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
    out = [solid(strip(0, -stem, 0, span, thick, thick * 0.7)), Part(strip(0, -stem, 0, span, min(thick, 2.4), 1), "core")]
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
    return Part(solid([(m + h, y) for m, h, y in zip(mid, half, ys)] + [(m - h, y) for m, h, y in reversed(list(zip(mid, half, ys)))]), "needle")


def tuft(n, long, wide=2, spread=200):
    """Needles or sword leaves in a rosette."""
    out = [wood(strip(0, -12, 0, 2, 4, 5)), solid(oval(0, 1, 3.6, 3.6))]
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
    out = [wood(strip(0, -20, 0, 2, 3, 3)), solid(oval(0, 3, fused, fused))]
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
        out.append(cut(strip(sin(radians(a)) * 13, 2 + cos(radians(a)) * 13, sin(radians(a)) * 29, 2 + cos(radians(a)) * 29, 0.9, 1.3)))
    for i in range(41):   # veins that only fork, over and over
        a = radians(-64 + 128 * i / 40)
        near, far = (3 if i % 4 == 0 else 14 if i % 2 == 0 else 23), 38 - 17 * exp(-((i - 20) / 1.6) ** 2)
        b = radians(-64 + 128 * (i // 4 * 4 if i % 4 < 3 else i + 1) / 40) if i % 4 else a
        out.append(Part([(sin(b) * near, 2 + cos(b) * near), (sin(a) * (near + 6), 2 + cos(a) * (near + 6)), (sin(a) * far, 2 + cos(a) * far)], "main" if i % 4 == 0 else "fine"))
    out.append(Part([(0, 0), *[p for p in edge if p[0] > 0], (0, 24)], "shade"))
    return out


def tulip_tree():
    half = [(0, 2), (12, 0), (20, 4), (27, 12), (18, 18), (17, 24), (25, 38), (14, 36), (0, 29)]
    ring = solid(half + [(-x, y) for x, y in half[1:-1]][::-1])
    veins = [((0, y0), (s * x, y)) for s in (-1, 1) for y0, x, y in ((8, 23, 12.5), (16, 20, 34), (4, 15, 4.5))]
    return [ring, wood(strip(0, -18, 0, 4, 2.4, 2.4)), cut(strip(0, 5, 0, 25, 1.7, 1)), Part([*half, (0, 2)], "shade"), Part([(0, 2), (0, 28)], "rib"),
            *[cut(strip(s * 1.8, 9, s * 15, 15, 1.2, 0.8)) for s in (-1, 1)], *[cut(strip(s * 1.8, 17, s * 15, 31, 1.2, 0.8)) for s in (-1, 1)],
            *[Part(line, "main") for line in veins], *[small for line in veins for small in small_veins(line, ring, 3.6, 44, 7)]]


def two_lobes():
    """Bauhinia: like the print of a hoof."""
    out = [wood(strip(0, -14, 0, 4, 2.4, 2.4))]
    for s in (-1, 1):
        out += move([oval(0, 20, 12.5, 21), *[Part(arc(0, 1, a, 36, -a * 0.9, 8), "main") for a in (-34, 0, 34)]], s * 9, 0, s * 9)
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
    out = [wood(strip(0, -8, 0, 4, 4, 4))]
    for i in range(n):
        turn = -36 + 72 * i / (n - 1)
        for k in range(8):
            out += move([solid(strip(0, k * long / 8, 0, (k + 0.82) * long / 8, 2.6, 2.6))], turn=turn)
    return out



# ---- second set of tools: a leaf from a hand-made outline, teeth of several kinds, veins that end inside it ----


def curve(points, n=7):
    """A smooth line through the points (Catmull-Rom); a point (x, y, 1) is a sharp corner."""
    out = []
    for i in range(len(points) - 1):
        a, b = points[i], points[i + 1]
        before = a if len(a) > 2 or i == 0 else points[i - 1]
        after = b if len(b) > 2 or i + 2 == len(points) else points[i + 2]
        for k in range(n):
            t = k / n
            out.append(tuple(0.5 * (2 * a[d] + (b[d] - before[d]) * t + (2 * before[d] - 5 * a[d] + 4 * b[d] - after[d]) * t**2
                                    + (3 * a[d] - before[d] - 3 * b[d] + after[d]) * t**3) for d in (0, 1)))
    return [*out, tuple(points[-1][:2])]


def stroke(points, w1, w2=None):
    """A line with a width that changes evenly along it."""
    w2, last = w1 if w2 is None else w2, len(points) - 1
    left, right = [], []
    for i, (x, y) in enumerate(points):
        (ax, ay), (bx, by) = points[max(0, i - 1)], points[min(last, i + 1)]
        d, w = hypot(bx - ax, by - ay) or 1, (w1 + (w2 - w1) * i / last) / 2
        nx, ny = (by - ay) / d * w, (ax - bx) / d * w
        left.append((x + nx, y + ny))
        right.append((x - nx, y - ny))
    return solid(left + right[::-1])


def arc(x, y, turn, long, bend=0.0, n=6):
    """Points of a line that starts at (x, y), `turn` degrees from upright, and turns by `bend` degrees on its way."""
    out = [(x, y)]
    for i in range(n):
        a = radians(turn + bend * (i + 0.5) / n)
        x, y = x + sin(a) * long / n, y + cos(a) * long / n
        out.append((x, y))
    return out


def within(ring, x, y):
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def toothed(line, kind, n, depth, start=0.06, end=1.0):
    """The line, going from the base up its right side to the tip, with n teeth between two parts of its length."""
    if not kind:
        return line
    ways = [0]
    for a, b in zip(line, line[1:]):
        ways.append(ways[-1] + hypot(b[0] - a[0], b[1] - a[1]))
    total, out, k = ways[-1], [], 0
    steps = {"saw": (0, 0.35, 0.72, 0.74), "double": (0, 0.2, 0.3, 0.32, 0.72, 0.74, 0.86, 0.88), "bristle": (0, 0.3, 0.55, 0.7, 0.8, 0.82),
             "round": (0, 0.12, 0.3, 0.5, 0.7, 0.88), "wavy": tuple(i / 8 for i in range(8)), "spine": (0, 0.22, 0.38, 0.5, 0.62, 0.78)}[kind]
    marks = sorted({w for w in ways if w / total < start or w / total > end} | {(start + (end - start) * (i + f) / n) * total for i in range(n) for f in steps} | {total})
    for w in marks:
        while k < len(ways) - 2 and ways[k + 1] < w:
            k += 1
        (ax, ay), (bx, by) = line[k], line[k + 1]
        d = ways[k + 1] - ways[k] or 1
        f, tx, ty = (w - ways[k]) / d, (bx - ax) / d, (by - ay) / d
        x, y, at = ax + (bx - ax) * f, ay + (by - ay) * f, (w / total - start) / (end - start)
        up = 0
        if 0 <= at < 1:
            p = at * n % 1
            near = min(1, 0.45 + at * n * 0.5, (1 - at) * n * 0.6)
            if kind == "saw":
                up = p / 0.72 if p < 0.73 else (1 - p) / 0.3 * 0.2
            elif kind == "double":
                up = {0: 0, 1: 0.45, 2: 0.62, 3: 0.4, 4: 1, 5: 0.4, 6: 0.5, 7: 0.1}[min(range(8), key=lambda i: abs(steps[i] - p))]
            elif kind == "bristle":
                up = (p / 0.8) ** 2 if p < 0.81 else 0
            elif kind == "round":
                up = abs(sin(pi * p)) ** 0.7
            elif kind == "wavy":
                up = 0.5 - 0.5 * cos(2 * pi * p)
            else:
                up = max(0, 1 - abs(p - 0.5) / 0.28) ** 1.5
            up *= depth * near
        slant = {"saw": 0.7, "double": 0.7, "bristle": 1.0}.get(kind, 0)
        out.append((x + ty * up + tx * up * slant, y - tx * up + ty * up * slant))
    return out


def half(long, wide, at=0.45, base="round", tip="point"):
    """Right side of a simple leaf: its widest part `at` a share of the length, and the kind of base and tip."""
    w, m, r = wide / 2, long * at, long * (1 - at)
    low = dict(wedge=[(0, 0, 1), (w * 0.52, m * 0.42)], round=[(0, 0, 1), (w * 0.52, m * 0.08), (w * 0.88, m * 0.45)],
               heart=[(0, 0, 1), (w * 0.3, -long * 0.085), (w * 0.72, -long * 0.05), (w * 0.96, m * 0.42)],
               cut=[(0, 0, 1), (w * 0.6, m * 0.02), (w * 0.92, m * 0.32)], ear=[(0, 0, 1), (w * 0.3, -long * 0.03), (w * 0.62, m * 0.12), (w * 0.8, m * 0.5)])[base]
    high = dict(point=[(w * 0.83, m + r * 0.38), (w * 0.44, m + r * 0.74), (0, long, 1)],
                long=[(w * 0.74, m + r * 0.34), (w * 0.32, m + r * 0.62), (w * 0.12, m + r * 0.8), (0, long, 1)],
                abrupt=[(w * 0.86, m + r * 0.42), (w * 0.4, m + r * 0.74), (w * 0.13, m + r * 0.83), (0, long, 1)],
                round=[(w * 0.88, m + r * 0.5), (w * 0.5, m + r * 0.88), (0, long)],
                blunt=[(w * 0.88, m + r * 0.45), (w * 0.46, m + r * 0.83), (0, long, 1)],
                notch=[(w * 0.92, m + r * 0.5), (w * 0.62, m + r * 0.93), (w * 0.24, m + r * 1.04), (0, long - 4, 1)])[tip]
    return low + [(w, m)] + high


def lobed(long, lobes, sinus=0.4, pointed=False, up=2.5, base=(3, 4), top=6.0, bristle=0.0):
    """Right side of an oak-like leaf. `lobes`: (height of the middle, half its breadth, width) from the base up; `sinus` is how
    much of the width remains between them."""
    out = [(0, 0, 1), base]
    for i, (y, b, w) in enumerate(lobes):
        inner = sinus * (w + (lobes[i - 1][2] if i else w)) / 2
        out.append((inner, y - b))
        if pointed:
            out += [(w * 0.72, y - b * 0.35 + up * 0.5), (w + bristle, y + up + bristle * 0.5, 1), (w * 0.62, y + b * 0.55 + up * 0.4)]
        else:
            out += [(w * 0.82, y - b * 0.55 + up * 0.5), (w, y + up), (w * 0.8, y + b * 0.6 + up)]
    y, b, w = lobes[-1]
    out.append((sinus * w, y + b + (0 if pointed else up * 0.6)))
    return out + ([(top * 0.7, long - top * 0.9), (0, long, 1)] if pointed else [(top, long - top * 0.7), (top * 0.6, long - 0.8), (0, long)])


def leaf(right, left=None, edge=None, n=12, depth=2.0, start=0.06, stem=9, veins=0, angle=48, arch=0.1, first=0.1, last=0.82, bend=0.0, rib=1.8, vein=1.2,
         stemw=2.4, reach=0.84, mid=0.88, lines=()):
    """A leaf from the outline of its right side (and of its left, if it differs), with a midrib and side veins cut out.

    veins: number on each side, leaving the midrib at `angle` and turning upwards by the part `arch`; lines: extra veins as
    lists of points, drawn on both sides."""
    sides = [curve(right), curve(left or right)]
    long = sides[0][-1][1]

    def at(p):
        return p[0] + bend * (max(0, p[1]) / long) ** 2 * long, p[1]

    plain = sides[0] + [(-x, y) for x, y in sides[1][::-1]]
    teeth = [toothed(side, edge, n, depth, start) for side in sides]
    out = [solid([at(p) for p in teeth[0] + [(-x, y) for x, y in teeth[1][::-1]]])]
    middle = [(0, long * i / 12) for i in range(13)]
    out.append(Part([at(p) for p in teeth[0] + middle[::-1]], "shade"))
    small, found = [], {}
    if rib:
        out.append(cut(stroke([at((0, long * (0.02 + mid * i / 10))) for i in range(11)], rib, rib * 0.35)))
        out.append(Part([at((0, long * 0.95 * i / 10)) for i in range(11)], "rib"))
    for k in range(veins):
        y0 = long * (first + (last - first) * k / max(1, veins - 1))
        for s in (1, -1):
            points, x, y, way = [], 0.0, y0, 0.0
            while way < 60:
                a = radians(angle * (1 - arch * way / 10))
                x, y, way = x + s * sin(a), y + cos(a), way + 1
                if not within(plain, x / reach, y) or not within(plain, x, y + 1.5):
                    break
                points.append((x, y))
            if len(points) > 3:
                out.append(cut(stroke([at(p) for p in points[::3] + points[-1:]], vein, vein * 0.55)))
                small.append(Part([(0, y0), *points[::3], points[-1]], "main"))
                found[k, s] = points
                small += small_veins(points[len(points) // 2:], plain, 3.2, 40, 4.5)
    # Between two side veins run small ones across, like the rungs of a ladder.
    apart = long * (last - first) / max(1, veins - 1)
    for (k, s), points in found.items():
        upper, back = found.get((k + 1, s), ()), round(apart * cos(radians(angle)))
        for i in range(max(2, back), len(points), 3):
            if i - back < len(upper):
                (ax, ay), (bx, by) = points[i], upper[i - back]
                small.append(Part([(ax, ay), ((ax + bx) / 2 + s * 0.45, (ay + by) / 2 + 0.45), (bx, by)], "fine"))
    if not veins and not lines:
        small += small_veins(middle[:12], plain, max(2.6, long / 13), angle, 30, both=True)
    for line in lines:
        for s in (1, -1):
            small += small_veins([(s * x, y) for x, y in curve(line, 4)], plain, 3.8, 42, 8)
    if lines:
        small += small_veins(middle[1:12], plain, 4.6, 46, 5, both=True)
    out += [Part([at(p) for p in line], line.tone) for line in small]
    for line in lines:
        for s in (1, -1):
            out.append(cut(stroke([at((s * x, y)) for x, y in curve(line, 4)], vein * 1.15, vein * 0.55)))
            small.append(Part([(s * x, y) for x, y in curve(line, 4)], "main"))
    if stem:
        out.append(wood(stroke([(0, -stem), (0, -stem / 2), (0, 1.5)], stemw, stemw * 0.85)))
    return out


def pinnate(pairs, part, end=True, angle=60, close=14, span=44, stem=10, taper=0.25, top=1.0, stalk=0.6, first=0.06, skew=0.0):
    """Copies of one leaflet in pairs along a midrib, the last one `top` times as large."""
    out = [wood(strip(0, -stem, 0, span, 2.4, 1.6))]
    for i in range(pairs):
        f = i / max(1, pairs - 1)
        size = 1 - taper * abs(f - 0.4) / 0.6
        for s in (-1, 1):
            y = span * (first + ((0.84 if end else 0.98) - first) * f) + skew * s
            piece = part if s > 0 else mirror(part)
            out += move(piece, s * stalk, y, s * (angle - close * f), size)
    return out + (move(part, 0, span - 1, 0, top) if end else [])


# ---- fruits and other marks, some 16 units high, hanging from (0, 0) ----


def dot(x, y, r, n=14):
    return solid(oval(x, y, r, r, 0, n))


def acorn(size=1.0, stalk=3.0, cup="plain"):
    """An acorn; the cup is plain, or `hairy` with long scales, as in Turkey oak."""
    out = [solid(curve([(-4.3, -5.8, 1), (-4.6, -10), (-3, -14.6), (0, -17.2, 1), (3, -14.6), (4.6, -10), (4.3, -5.8, 1), (-4.3, -5.8, 1)])),
           solid(curve([(-5.6, -4.6, 1), (-4.8, -1.4), (0, 0.4), (4.8, -1.4), (5.6, -4.6, 1), (-5.6, -4.6, 1)])), stroke([(0, -0.5), (0, stalk / 2), (0, stalk)], 1.8)]
    if cup == "hairy":
        out += [line for a in (-105, -75, -45, -18, 18, 45, 75, 105) for line in move([needle(7.6, 2.4)], 0, -3, a)]
    if cup == "deep":
        out[1] = solid(curve([(-6, -8.2, 1), (-5.8, -3), (0, 0.6), (5.8, -3), (6, -8.2, 1), (-6, -8.2, 1)]))
        out[0] = solid(curve([(-4.2, -9.4, 1), (-4, -12), (0, -16.4, 1), (4, -12), (4.2, -9.4, 1), (-4.2, -9.4, 1)]))
    return move(out, size=size)


def burr(r=5.2, spikes=16, long=4.6, slit=False):
    out = [dot(0, -r - long, r)]
    for i in range(spikes):
        out += move([needle(long + 2, 1.9)], 0, -r - long, 360 * i / spikes)
        out[-1] = [(x + sin(2 * pi * i / spikes) * (r - 1.6), y + cos(2 * pi * i / spikes) * (r - 1.6)) for x, y in out[-1]]
    if slit:
        out += [hole(strip(0, -r - long - 4.5, 0, -r - long + 2, 1.8, 0.8))]
    return out + [stroke([(0, 0), (0, -2), (0, -4)], 1.8)]


def hop(wide=11, long=19):
    """The fruit of hop-hornbeam: a hanging cluster of papery bags."""
    out = [solid(curve([(0, 0, 1), (wide * 0.42, -long * 0.14), (wide * 0.5, -long * 0.5), (wide * 0.3, -long * 0.86), (0, -long, 1), (-wide * 0.3, -long * 0.86),
                        (-wide * 0.5, -long * 0.5), (-wide * 0.42, -long * 0.14), (0, 0, 1)])), stroke([(0, -1), (0, 1.5), (0, 4)], 1.7)]
    for i in range(3):
        y = -long * (0.3 + 0.2 * i)
        out.append(hole(stroke(curve([(-wide * 0.4, y + 1.6), (-wide * 0.2, y - 1.8), (0, y + 0.6, 1), (wide * 0.2, y - 1.8), (wide * 0.4, y + 1.6)], 3), 1.1)))
    return out


def bract(lobes=3):
    """The bract of a hornbeam nut: three-lobed in C. betulus, one toothed blade in C. orientalis."""
    if lobes == 3:
        out = [solid(curve([(0, 0, 1), (3.4, -2), (8.6, -9.6), (6.4, -11), (2.9, -7.4, 1), (2.8, -14), (0, -20), (-2.8, -14), (-2.9, -7.4, 1), (-6.4, -11), (-8.6, -9.6), (-3.4, -2), (0, 0, 1)]))]
    else:
        side = toothed(curve([(0, 0, 1), (4.4, -3), (5.6, -8), (3.4, -13), (0, -17, 1)]), "saw", 5, 1.2)
        out = [solid(side + [(-x, y) for x, y in side[::-1]])]
    return out + [hole(oval(0, -3.9, 1.7, 2.1, 0, 10)), stroke([(0, -1), (0, 1), (0, 3)], 1.6)]


def disc(r=6.6, stalk=2.0, seed=0.0):
    """The round winged fruit of an elm."""
    return [solid(curve([(0, 0, 1), (r * 0.72, -r * 0.3), (r, -r), (r * 0.7, -r * 1.72), (r * 0.2, -r * 1.98), (0, -r * 2 + 2.4, 1), (-r * 0.2, -r * 1.98), (-r * 0.7, -r * 1.72), (-r, -r), (-r * 0.72, -r * 0.3), (0, 0, 1)])),
            hole(oval(0, -r + seed, r * 0.46, r * 0.52, 0, 14)), dot(0, -r + seed, r * 0.26, 10), stroke([(0, -1), (0, stalk / 2), (0, stalk)], 1.5)]


def key(long=19, wide=5.2):
    """The winged fruit of an ash."""
    return [solid(curve([(0, 0, 1), (wide * 0.36, -long * 0.2), (wide * 0.5, -long * 0.62), (wide * 0.3, -long * 0.93), (0, -long + 1), (-wide * 0.3, -long * 0.93), (-wide * 0.5, -long * 0.62), (-wide * 0.36, -long * 0.2), (0, 0, 1)])),
            hole(strip(0, -3, 0, -long * 0.48, 1.3, 1.3)), stroke([(0, -1), (0, 1.5), (0, 4)], 1.5)]


def wings(spread, long=15, wide=6.2):
    """The paired winged fruit of a maple; `spread` is the angle between the wings."""
    out = [stroke([(0, -3), (0, 0), (0, 3)], 1.6)]
    for s in (-1, 1):
        blade_ = [(0, 0), (wide * 0.5, long * 0.3), (wide * 0.62, long * 0.74), (wide * 0.2, long), (-wide * 0.24, long * 0.86), (-wide * 0.22, long * 0.4), (0, 0)]
        out += move([solid(curve(blade_ if s > 0 else [(-x, y) for x, y in blade_], 4))], s * 1.6, -2.4, s * (180 - spread / 2))
        out.append(dot(s * 2.1, -3.6, 2.7, 10))
    return out


def cherry(count=2, r=4.3, stalk=13, spread=26, long=1.0, seam=False):
    """Round fruits on stalks from one point."""
    out = []
    for i in range(count):
        a = 0 if count == 1 else -spread / 2 + spread * i / (count - 1)
        line = [(x, -y) for x, y in arc(0, 0, a, stalk, -a * 0.5)]
        x, y = line[-1]
        out += [stroke(line, 1.5), solid(oval(x, y - r * long * 0.8, r, r * long, 0, 16))]
        if seam:
            out.append(hole(stroke(curve([(x - r * 0.2, y + r * 0.1), (x - r * 0.62, y - r * long * 0.8), (x - r * 0.15, y - r * long * 1.6)], 4), 1.0, 0.8)))
    return out


def raceme(long=24, r=2.1, pairs=5, bend=10):
    """A hanging string of small berries."""
    line = [(x, -y) for x, y in arc(0, 0, 0, long, bend, 10)]
    out = [stroke(line, 1.3, 0.9)]
    for i in range(pairs):
        x, y = line[2 + round(8 * i / (pairs - 1))]
        size = r * (1.1 - 0.35 * i / (pairs - 1))
        out += [dot(x - size * 1.15, y, size, 10), dot(x + size * 1.15, y - 0.8, size, 10)]
    return out


def bunch(count=7, r=2.5, stalk=7, wide=17):
    """A flat cluster of berries that spreads from one stalk, upwards."""
    out = [stroke([(0, -4), (0, 0), (0, stalk * 0.5)], 1.6)]
    for i in range(count):
        x = -wide / 2 + wide * i / (count - 1)
        y = stalk + 4.2 - (x / wide * 2) ** 2 * 3.2 + (1.9 if i % 2 else 0)
        out += [stroke([(0, stalk * 0.4), (x * 0.55, stalk * 0.75), (x, y)], 1.0), dot(x, y, r, 10)]
    return out


def catkin(long=19, wide=5.0, rings=4):
    """A hanging catkin, or the slender cone of a birch."""
    out = [solid(curve([(0, 0, 1), (wide * 0.48, -long * 0.12), (wide * 0.5, -long * 0.6), (wide * 0.3, -long * 0.92), (0, -long), (-wide * 0.3, -long * 0.92), (-wide * 0.5, -long * 0.6), (-wide * 0.48, -long * 0.12), (0, 0, 1)])),
           stroke([(0, -1), (0, 1.5), (0, 4)], 1.5)]
    for i in range(rings):
        y = -long * (0.2 + 0.6 * i / max(1, rings - 1))
        out.append(hole(strip(-wide * 0.3, y + 0.9, wide * 0.3, y - 0.9, 1.1)))
    return out


def cone(long=18, wide=9, rows=3, blunt=0.75, stalk=2.0):
    """A woody cone, hanging; two sets of slanted lines stand for the scales."""
    w = wide / 2
    out = [solid(curve([(0, 0, 1), (w * 0.8, -long * 0.1), (w, -long * 0.36), (w * blunt, -long * 0.76), (0, -long), (-w * blunt, -long * 0.76), (-w, -long * 0.36), (-w * 0.8, -long * 0.1), (0, 0, 1)])),
           stroke([(0, -1), (0, stalk / 2), (0, stalk)], 2)]
    for i in range(rows):
        y = -long * (0.24 + 0.5 * i / max(1, rows - 1))
        k = 0.72 * (1 if y > -long * 0.6 else blunt)
        out.append(hole(stroke(curve([(-w * k, y + w * 0.35), (0, y - w * 0.3, 1), (w * k, y + w * 0.35)], 3), 1.2)))
    return out


def conelets(count=2, r=3.4):
    """The small woody cones of an alder."""
    out = []
    for i in range(count):
        a = -34 + 68 * i / max(1, count - 1) if count > 1 else 0
        line = [(x, -y) for x, y in arc(0, 0, a, 8, -a * 0.4)]
        x, y = line[-1]
        out += [stroke(line, 1.5), solid(oval(x, y - r * 1.1, r, r * 1.35, 0, 14)), hole(strip(x - r * 0.6, y - r * 0.8, x + r * 0.6, y - r * 0.8, 1.1)), hole(strip(x - r * 0.5, y - r * 1.6, x + r * 0.5, y - r * 1.6, 1.1))]
    return out


def ball_cone(r=5.6):
    """The round cone of a cypress."""
    y = -r - 1
    return [solid([(r * (1 + 0.1 * cos(8 * a)) * cos(a), y + r * (1 + 0.1 * cos(8 * a)) * sin(a)) for a in (2 * pi * i / 40 for i in range(40))]), stroke([(0, -2), (0, 0), (0, 2.5)], 1.8),
            hole(strip(-r * 0.7, y + r * 0.1, r * 0.7, y - r * 0.1, 1.1)), hole(strip(-r * 0.1, y + r * 0.7, -r * 0.3, y, 1.1)), hole(strip(r * 0.15, y, r * 0.35, y - r * 0.7, 1.1))]


def hazelnut(r=5.0):
    side = [(0, 0, 1), (r, -1.6), (r * 1.25, -r * 1.3), (r * 1.45, -r * 2.05, 1), (r * 0.8, -r * 1.72), (r * 0.5, -r * 2.2, 1), (0, -r * 1.8)]
    husk = curve(side, 4)
    return [solid(husk + [(-x, y) for x, y in husk[::-1]]), hole(oval(0, -r * 1.75, r * 0.94, r * 1.05, 0, 18)), dot(0, -r * 1.85, r * 0.72), stroke([(0, -1), (0, 1.5), (0, 3.5)], 1.7)]


def almond(long=13, wide=8.4, seam=True, stalk=2.5, tip=1):
    w = wide / 2
    out = [solid(curve([(0, 0, 1), (w * 0.85, -long * 0.2), (w, -long * 0.5), (w * 0.55, -long * 0.84), (0, -long, tip) if tip else (0, -long), (-w * 0.55, -long * 0.84), (-w, -long * 0.5), (-w * 0.85, -long * 0.2), (0, 0, 1)])),
           stroke([(0, -1), (0, stalk / 2), (0, stalk)], 1.7)]
    return out + ([hole(stroke(curve([(-w * 0.1, -long * 0.12), (-w * 0.55, -long * 0.5), (-w * 0.1, -long * 0.86)], 4), 1.1, 0.8))] if seam else [])


def pear(long=15, wide=10, calyx=True):
    w = wide / 2
    out = [solid(curve([(0, 0, 1), (w * 0.42, -long * 0.12), (w * 0.62, -long * 0.38), (w, -long * 0.7), (w * 0.5, -long * 0.98), (0, -long), (-w * 0.5, -long * 0.98), (-w, -long * 0.7), (-w * 0.62, -long * 0.38), (-w * 0.42, -long * 0.12), (0, 0, 1)])),
           stroke([(0, -1), (0, 2), (1, 4.5)], 1.6)]
    return out + ([hole(oval(0, -long + 1.6, 1.8, 0.9, 0, 8))] if calyx else [])


def crowned(r=6.0, stalk=2.0, long=3.4):
    """A round fruit with a crown of sepals: pomegranate, medlar, rose family."""
    out = [dot(0, -r, r), stroke([(0, -1), (0, stalk / 2), (0, stalk)], 1.8)]
    return out + [line for a in (-32, 0, 32) for line in move([needle(long + 2, 2.6)], sin(radians(a)) * r * 0.5, -2 * r + 1.8, 180 - a)]


def spindle():
    """The four-lobed capsule of the spindle tree."""
    return [dot(-3.3, -4, 3.5, 12), dot(3.3, -4, 3.5, 12), dot(-2.6, -8.6, 3, 12), dot(2.6, -8.6, 3, 12), stroke([(0, -2), (0, 1), (0, 4)], 1.5), hole(strip(0, -1.8, 0, -10, 1.0))]


def lime_fruit(balls=3, r=2.0, wing=22, stalk=11, up=False):
    """The bract of a lime with its small round fruits."""
    out = [solid(curve([(0, 1, 1), (3, -4), (2.9, -wing * 0.6), (1, -wing), (-1, -wing), (-2.4, -wing * 0.6), (-2.4, -4), (0, 1, 1)]))]
    x0, y0 = 1.6, -wing * 0.45
    for i in range(balls):
        a = (62 if up else 128) + (i - (balls - 1) / 2) * 40
        line = arc(x0, y0, a, stalk, 0)
        out += [stroke(line, 1.0), dot(*line[-1], r, 10)]
    return out


def pod(long=20, wide=4.6, bend=30, bumps=0):
    line = [(x, -y) for x, y in arc(0, 0, 0, long, bend, 8)]
    out = [stroke(line, wide, wide * 0.7), dot(*line[-1], wide * 0.35, 8), dot(*line[0], wide * 0.4, 8), stroke([(0, 0), (0, 2), (0, 4)], 1.5)]
    return out + [hole(oval(*line[1 + round(6 * i / max(1, bumps - 1))], 0.9, 0.9, 0, 8)) for i in range(bumps)]


def beside(shape, mark, y=0.0, side=1, gap=2.2, shift=0.0):
    """Put a mark beside the leaf, as near as it goes without touching it; y is the height of its top, or more if it would hang below the stalk."""
    mark = [line if getattr(line, "tone", None) else Part(line, "fruit") for line in mark]
    foot = min(py for line in shape for _, py in line) - min(py for line in mark for _, py in line)
    mark = move(mark, 0, max(y, foot))
    near = [(px * side, py) for line in outlines(shape) for px, py in line[::2]]
    low, high = min(py for line in mark for _, py in line) - gap, max(py for line in mark for _, py in line) + gap
    near = [p for p in near if low < p[1] < high]
    own = [(px * side, py) for line in mark for px, py in line[::3]]
    x = 60.0
    while x > -10 and all((px - ox - x + 1.0) ** 2 + (py - oy) ** 2 > gap * gap for px, py in near for ox, oy in own if ox + x - 1.0 < px + 8):
        x -= 1.0
    return shape + move(mark, side * (x + shift))


# ---- conifers ----


def tufts(twig, spots, n, long, wide, spread, bow=0.0, thick=2.6):
    """Needles in bundles on short shoots along a twig: (x, y, direction) each."""
    out = [wood(stroke(twig, thick, thick * 0.7))]
    for x, y, turn in spots:
        out.append(dot(x + sin(radians(turn)) * 0.8, y + cos(radians(turn)) * 0.8, 1.9, 10))
        for i in range(n):
            a = turn - spread / 2 + spread * i / (n - 1)
            out += move([needle(long * (1 - 0.1 * (i % 2)), wide, bow * (1 if a > turn else -1))], x, y, a)
    return out


def shaggy(n, long, wide, angle, close, span, thick=2.4, blunt=False, uneven=0.0, stem=8, tip=True, shift=0.0):
    """Needles in two rows along a twig; uneven: every other one shorter; shift: the rows out of step."""
    out = [solid(strip(0, -stem, 0, span, thick, thick * 0.7)), Part(strip(0, -stem, 0, span, min(thick, 2.4), 1), "core")]
    for i in range(n):
        f = i / (n - 1)
        size = (1 - 0.4 * f**2) * min(1, 0.72 + f * 2) * (1 - uneven * (i % 2))
        for s in (-1, 1):
            one = [solid(curve([(-wide / 2, 0, 1), (-wide / 2, long * 0.96), (0, long), (wide / 2, long * 0.96), (wide / 2, 0, 1)], 2))] if blunt else [needle(long, wide)]
            out += move(one, 0, (span - 1) * f + shift * (s > 0), s * (angle - close * f), size)
    return out + (move([needle(long * 0.6, wide)], 0, span - 1) if tip else [])


def pine(count, long, wide=2.6, spread=16, bow=0.08, sheath=5.0, twist=0.0):
    out = [wood(strip(0, -7, 0, sheath, 4.6, 4.2))]
    for i in range(count):
        a = 0 if count == 1 else -spread / 2 + spread * i / (count - 1)
        line = [(x, y) for x, y in arc(0, 2, a, long, (bow * 300 if a > 0 else -bow * 300) * (abs(a) > 0.1) + twist * (1 if i % 2 else -1), 10)]
        out += [stroke(line, wide, wide * 0.6), dot(*line[-1], wide * 0.3, 6)]
    return out


def cord(line, w, w2=None):
    """A twig covered with scale leaves: a line with a scalloped edge."""
    w2, last = w if w2 is None else w2, len(line) - 1
    out = [stroke(line, w * 0.8, w2 * 0.8)]
    for i, (x, y) in enumerate(line):
        f = i / last
        out.append(Part(dot(x, y, (w + (w2 - w) * f) * 0.58, 8), "scale"))
    return out


def cypress(turn=34, w=4.4):
    """Cord-like twigs that branch in every direction."""
    out = cord(arc(0, 0, 0, 52, 6, 17), w, w * 0.75)
    for y, side, long, a in ((8, 1, 27, turn), (14, -1, 25, turn), (24, 1, 20, turn - 4), (30, -1, 17, turn - 4), (40, 1, 10, turn - 8)):
        line = arc(0.4 * y / 52, y, side * a, long, -side * 18, round(long / 3))
        out += cord(line, w * 0.85, w * 0.65)
        if long > 15:
            x1, y1 = line[len(line) // 3]
            out += cord(arc(x1, y1, side * (a + 34), long * 0.42, -side * 20, max(2, round(long * 0.42 / 3))), w * 0.75, w * 0.6)
    return out


def frond(pairs=6, long=25, w=4.2, turn=52, sub=3, bend=-22, span=54, small=0.75):
    """A flat fern-like spray, as in thuja and Lawson cypress: each branch bears short twigs on its upper side."""
    out = cord(arc(0, -4, 0, span + 4, 0, 19), w, w * 0.7)
    for i in range(pairs):
        f = i / pairs
        for s in (-1, 1):
            y = span * (0.1 + 0.8 * f) + (span / pairs * 0.4 if s > 0 else 0)
            size = long * (1 - 0.8 * f) * (0.75 + min(0.25, f))
            line = arc(0, y, s * turn, size, s * bend, max(3, round(size / 2.7)))
            out += cord(line, w * 0.8, w * 0.6)
            for k in range(sub):
                g = 0.34 + 0.5 * k / max(1, sub - 1)
                x1, y1 = line[round(g * (len(line) - 1))]
                piece = size * 0.34 * (1.2 - 0.6 * g)
                if piece > 3:
                    out += cord(arc(x1, y1, s * (turn - 48 if bend < 0 else turn + 42), piece, 0, max(2, round(piece / 2.6))), w * small * 0.8, w * 0.5)
    return out


def fruits(lines):
    return [Part(list(line), "fruit") for line in lines]


def fruity(tool):
    return lambda *a, **kw: fruits(tool(*a, **kw))


acorn, burr, hop, bract, disc, key, wings, cherry, raceme, bunch, catkin, cone, conelets, ball_cone, hazelnut, almond, pear, crowned, spindle, lime_fruit, pod = map(fruity, (
    acorn, burr, hop, bract, disc, key, wings, cherry, raceme, bunch, catkin, cone, conelets, ball_cone, hazelnut, almond, pear, crowned, spindle, lime_fruit, pod))

# ---- shapes: name -> (outlines, degrees to lean, so that long leaves fill the square) ----


def simple(long, wide, at=0.45, base="round", tip="point", mark=None, y=0.0, side=1, gap=2.2, **kw):
    """A leaf with an outline of the usual kinds, and perhaps a fruit beside its stalk."""
    shape = leaf(half(long, wide, at, base, tip), **kw)
    return beside(shape, mark, y, side, gap) if mark else shape


def oak(long, lobes, mark=None, y=0.0, side=1, veins=True, stem=6, **kw):
    lines = [[(0.6, max(2, y0 - w * 0.62)), (w * 0.72, y0 + kw.get("up", 2.5) * 0.7)] for y0, _, w in lobes if y0 > 11] if veins else ()
    shape = leaf(lobed(long, lobes, **kw), stem=stem, lines=lines)
    return beside(shape, mark, y, side) if mark else shape


LEAFLET = dict(stem=0, rib=0)

SHAPES = {
    # ---- oaks ----
    "oak-english": (oak(56, [(13, 5.5, 13), (24.5, 6, 18), (36.5, 6, 22), (47, 4.6, 16)], acorn(0.95, 15), 7, sinus=0.42, base=(4.5, 1.5), top=8, stem=3), 0),
    "oak-sessile": (oak(54, [(11, 4, 12), (19.5, 4.4, 16), (28.5, 4.6, 18.5), (37.5, 4.4, 17.5), (45.5, 3.6, 13)], acorn(0.9, 1), 2, sinus=0.66, base=(4, 5), top=7, stem=14), 0),
    "oak-downy": (oak(48, [(12, 5, 13), (22.5, 5.4, 18), (33, 5, 18), (41, 3.6, 13)], acorn(0.8, 1.5), 1, sinus=0.6, base=(5, 4), top=7, stem=8, up=1.5), 0),
    "oak-hungarian": (oak(62, [(9, 3.4, 8), (16.5, 3.6, 13), (24.5, 3.9, 18), (33, 4.1, 22.5), (42, 4.2, 25), (51, 4, 21)], sinus=0.36, base=(4, 0.5), top=9, stem=2, up=5), 0),
    "oak-turkey": (oak(60, [(8, 3.6, 9), (16, 3.8, 14), (24.5, 4, 17), (33, 4, 17), (41.5, 3.9, 14), (49, 3.4, 9)], acorn(0.95, 1, "hairy"), 4, sinus=0.44, pointed=True, base=(2.6, 3), top=5, stem=8, up=3), 0),
    "oak-holm": (simple(52, 20, 0.42, "round", "point", acorn(0.95, 1, "deep"), 7, edge="spine", n=4, depth=1.5, start=0.5, veins=5, angle=55, stem=8), 0),
    "oak-holm-round": (simple(44, 28, 0.45, "round", "blunt", acorn(0.95, 1, "deep"), 6, edge="spine", n=6, depth=2.6, start=0.2, veins=6, angle=60, stem=6), 0),
    "oak-cork": (simple(46, 27, 0.42, "round", "point", acorn(1.0, 1, "deep"), 4, edge="spine", n=5, depth=3.2, start=0.14, veins=5, angle=52, stem=11), 0),
    "oak-kermes": (simple(38, 25, 0.4, "heart", "point", acorn(1.0, 0, "hairy"), 9, edge="spine", n=5, depth=6.5, start=0.05, veins=0, stem=4, rib=1.3), 0),
    "oak-macedonian": (simple(58, 21, 0.45, "round", "point", None, edge="bristle", n=10, depth=3.6, start=0.05, veins=10, angle=52, stem=5), 0),
    "oak-red": (oak(60, [(12, 5, 12), (24, 5.8, 21), (37, 6, 24), (48, 4.2, 14)], sinus=0.5, pointed=True, bristle=2.5, base=(3, 5), top=6, stem=10, up=7), 0),
    "oak-pin": (oak(56, [(12, 5.5, 17), (26, 6.4, 25), (40, 5.6, 18)], sinus=0.17, pointed=True, bristle=2.5, base=(2, 6), top=4, stem=14, up=5, veins=False), 0),
    "oak-pyrenean": (oak(56, [(10, 4.2, 12), (20, 4.8, 18), (31.5, 5.2, 21), (43, 4.8, 17)], sinus=0.26, base=(3, 3), top=6, stem=8, up=5), 0),
    "oak-small-toothed": (simple(50, 25, 0.5, "round", "blunt", acorn(0.8, 1), 2, edge="saw", n=8, depth=2.4, start=0.08, veins=8, angle=50, stem=7), 0),
    "oak-valonia": (oak(52, [(10, 4.4, 13), (20, 5, 18), (31, 5, 17), (41, 4, 11)], acorn(1.15, 0, "hairy"), 5, sinus=0.58, pointed=True, bristle=1.5, base=(5, 1.5), top=5, stem=8, up=3), 0),
    # ---- beech, hornbeams, elms, chestnut, hazel, birches, alders ----
    "beech": (simple(48, 34, 0.46, "round", "point", burr(5.4, 14, 1.4, True), 3, edge="wavy", n=6, depth=1.5, start=0.05, veins=6, angle=52, arch=0.03, stem=7, reach=0.93, vein=1.4), 0),
    "hornbeam": (simple(54, 28, 0.42, "round", "point", bract(3), 6, edge="double", n=11, depth=2.2, veins=11, angle=46, arch=0.0, stem=8, reach=0.95, vein=1.1), 0),
    "hornbeam-oriental": (simple(38, 23, 0.4, "round", "point", bract(1), 7, edge="double", n=9, depth=2, veins=9, angle=48, arch=0, stem=6, reach=0.95), 0),
    "hop-hornbeam": (simple(56, 26, 0.36, "round", "long", hop(12, 21), 9, edge="double", n=12, depth=2, veins=9, angle=46, arch=0, stem=6, reach=0.92), 0),
    "elm-field": (beside(leaf(half(48, 30, 0.5, "round", "abrupt"), [(0, 5, 1), (7, 6), (13, 13), (14, 24), (11.6, 34), (6, 41), (2, 43.5), (0, 48, 1)], edge="double", n=9, depth=2.4, veins=8, angle=46, arch=0, stem=7, reach=0.92), disc(6.6, 2), 6), 0),
    "elm-wych": (beside(leaf([(0, 0, 1), (8, 0.5), (16, 12), (21, 28), (22, 38), (17, 45, 1), (12, 44), (6.5, 49), (0, 57, 1)], [(0, 4, 1), (9, 6), (16, 16), (20.5, 29), (21, 38), (16, 45, 1), (12, 44), (6.5, 49), (0, 57, 1)], edge="double", n=11, depth=2.4, veins=9, angle=44, arch=0, stem=3, reach=0.92), disc(7.6, 1), 7), 0),
    "elm-white": (beside(leaf(half(50, 36, 0.52, "heart", "abrupt"), [(0, 9, 1), (6, 9), (12.5, 17), (15, 27), (12, 37), (6, 43), (2, 45.5), (0, 50, 1)], edge="double", n=10, depth=2.6, veins=9, angle=46, arch=0, stem=6, reach=0.92), move(disc(5.2, 12), y=0), 0), 0),
    "chestnut": (simple(68, 24, 0.47, "round", "long", None, edge="bristle", n=12, depth=4.6, start=0.04, veins=12, angle=48, arch=0, stem=5, reach=0.98, vein=1.1) + move(burr(5.4, 18, 5), 17, 13), 30),
    "hazel": (simple(46, 41, 0.52, "heart", "abrupt", hazelnut(4.8), 1, edge="double", n=8, depth=3, veins=6, angle=48, arch=0.04, stem=8, reach=0.9, vein=1.3), 0),
    "birch-silver": (beside(leaf([(0, 0, 1), (8, 0.5), (18, 9, 1), (13.5, 20), (6.5, 33), (2.4, 41), (0, 48, 1)], edge="double", n=8, depth=2.8, start=0.3, veins=6, angle=50, arch=0, stem=15, reach=0.9), catkin(21, 5.4), 1), 0),
    "birch-downy": (simple(43, 32, 0.4, "round", "point", catkin(17, 5.4), 0, edge="saw", n=10, depth=2.2, start=0.12, veins=5, angle=48, arch=0, stem=12, reach=0.9), 0),
    "alder-black": (simple(44, 40, 0.58, "wedge", "notch", conelets(3), 0, edge="round", n=11, depth=1.2, start=0.2, veins=6, angle=50, arch=0, stem=12, reach=0.9, mid=0.8, vein=1.4), 0),
    "alder-grey": (simple(48, 33, 0.42, "round", "point", conelets(3, 3), -1, edge="double", n=8, depth=3.2, veins=9, angle=50, arch=0, stem=11, reach=0.92), 0),
    "alder-italian": (simple(44, 36, 0.4, "heart", "point", conelets(2, 4.8), 0, edge="saw", n=20, depth=0.9, veins=5, angle=52, arch=0.12, stem=15), 0),
    "alder-green": (simple(44, 33, 0.42, "round", "point", conelets(3, 2.6), 0, edge="double", n=13, depth=1.7, veins=7, angle=48, arch=0.02, stem=9, reach=0.9), 0),
    # ---- limes, poplars, willows ----
    "lime-small": (simple(38, 39, 0.4, "heart", "abrupt", lime_fruit(4, 1.8, 22, 10, True), 10, edge="saw", n=16, depth=1.3, veins=4, angle=50, arch=0.12, stem=16, lines=[[(0.4, 1), (9, 4), (14.5, 10)]]), 0),
    "lime-large": (simple(47, 45, 0.42, "heart", "abrupt", lime_fruit(3, 2.7, 24, 9), 5, edge="saw", n=17, depth=1.9, veins=6, angle=48, arch=0.06, stem=11, reach=0.9, lines=[[(0.4, 1), (10, 4), (17, 11)]]), 0),
    "lime-silver": (beside(leaf(half(46, 46, 0.42, "heart", "abrupt"), [(0, 7, 1), (9, 5.5), (17, 11), (18.5, 21), (14, 31), (6.6, 38), (2.2, 41), (0, 46, 1)], edge="double", n=12, depth=2.2, veins=6, angle=48, arch=0.05, stem=15, reach=0.88), lime_fruit(5, 2.0, 22, 9), 1), 0),
    "poplar-black": (leaf([(0, 0, 1), (10, 1), (20, 9), (20.5, 14), (13, 25), (6, 36), (2, 43), (0, 50, 1)], edge="round", n=15, depth=1.1, start=0.22, veins=5, angle=52, arch=0.06, stem=19), 0),
    "poplar-canadian": (leaf([(0, 0, 1), (12, -1), (22, 5), (21, 14), (14, 27), (7, 37), (0, 46, 1)], edge="saw", n=14, depth=1.7, start=0.2, veins=5, angle=54, arch=0.06, stem=20), 0),
    "poplar-aspen": (leaf([(0, 0, 1), (11, -0.5), (20, 9), (21, 20), (15, 31), (6, 37), (0, 39.5, 1)], edge="round", n=8, depth=2.8, start=0.08, veins=4, angle=52, arch=0.08, stem=28, stemw=2.6), 0),
    "poplar-white": (leaf([(0, 0, 1), (8, -2), (17, -1), (19, 5, 1), (15.5, 10), (22, 13), (29, 21, 1), (24, 28), (15, 28), (14.5, 33), (11, 41), (7, 44, 1), (0, 51, 1)], edge="wavy", n=9, depth=1.6, stem=16, lines=[[(0.5, 2), (10, 11), (22, 20)], [(0.5, 22), (7, 31)]]), 0),
    "poplar-grey": (leaf([(0, 0, 1), (10, 0), (19, 8), (21, 19), (16.5, 31), (7, 39), (0, 43, 1)], edge="round", n=5, depth=3.8, start=0.1, veins=5, angle=50, arch=0.06, stem=17), 0),
    "poplar-balsam": (simple(56, 30, 0.32, "round", "long", None, edge="round", n=16, depth=0.8, veins=7, angle=52, arch=0.08, stem=11), 0),
    "willow-white": (simple(62, 10.5, 0.45, "wedge", "long", None, edge="saw", n=18, depth=0.8, veins=0, stem=4, rib=1.4) + move(simple(38, 7.5, 0.45, "wedge", "long", stem=0, rib=1.1), 1.0, -1, 58), 25),
    "willow-crack": (leaf(half(64, 15, 0.34, "wedge", "long"), edge="saw", n=14, depth=1.6, veins=8, angle=40, stem=8, bend=0.14), 28),
    "willow-goat": (simple(46, 33, 0.52, "round", "abrupt", [solid(oval(0, -7.6, 4.8, 7.4)), *[hole(oval(x, y, 0.8, 0.8, 0, 6)) for x, y in ((-2, -4.6), (2, -4.6), (0, -7.6), (-2, -10.6), (2, -10.6))], stroke([(0, -1), (0, 2), (0, 4)], 1.8)], 5, edge="wavy", n=9, depth=0.8, veins=7, angle=52, arch=0.08, stem=8, vein=1.4), 0),
    "willow-grey": (simple(48, 24, 0.62, "wedge", "blunt", None, edge="wavy", n=10, depth=0.7, veins=8, angle=48, arch=0.08, stem=6), 0),
    "willow-eared": (simple(38, 25, 0.64, "wedge", "abrupt", None, edge="wavy", n=6, depth=1.9, veins=6, angle=50, arch=0.08, stem=7, vein=1.4) + [solid(oval(s * 5.2, -5, 3.8, 2.3, -s * 24)) for s in (-1, 1)], 0),
    "willow-osier": (leaf(half(68, 6.4, 0.4, "wedge", "long"), stem=4, rib=1.5, bend=0.06) + move(leaf(half(52, 5.6, 0.4, "wedge", "long"), stem=0, rib=1.3), -0.6, -1, -20) + move(leaf(half(50, 5.6, 0.4, "wedge", "long"), stem=0, rib=1.3), 0.8, -1, 24), 22),
    "willow-bay": (simple(52, 24, 0.44, "round", "long", None, edge="saw", n=22, depth=0.9, veins=8, angle=50, arch=0.08, stem=8), 0),
    "willow-dark": (simple(46, 25, 0.48, "round", "point", None, edge="saw", n=12, depth=1.4, veins=7, angle=48, arch=0.08, stem=7) + [solid(oval(s * 4.6, -4.4, 3.2, 1.9, -s * 24)) for s in (-1, 1)], 0),
    "willow-purple": (pinnate(3, leaf(half(27, 6.4, 0.72, "wedge", "blunt"), stem=0, rib=1.1), True, 46, 14, 34, 6, 0.1, 1.0), 0),
    "willow-almond": (simple(58, 16, 0.42, "round", "long", None, edge="saw", n=18, depth=1.2, veins=8, angle=44, stem=6) + [solid(oval(s * 4.8, -3.4, 3.6, 2.1, -s * 24)) for s in (-1, 1)], 0),
    # ---- maples ----
    "maple-sycamore": (beside(leaf([(0, 0, 1), (8, -5), (19, -7), (27, -1, 1), (21, 5), (14.5, 9, 1), (26, 12.5), (33, 21), (34.5, 31, 1), (24, 30), (9.5, 21.5, 1), (13.5, 31), (12, 41), (0, 53, 1)], edge="round", n=17, depth=1.7, start=0.1, stem=15, lines=[[(0.5, 1), (12, 11), (26, 24)], [(0.5, 0), (18, -1)]]), wings(85), -1), 0),
    "maple-norway": (beside(leaf([(0, 0, 1), (9, -4), (24, -9, 1), (21, 0), (33, 4, 1), (22, 9), (18.5, 12), (24, 13), (37, 13.5, 1), (30, 20), (38, 29, 1), (27, 27), (27, 38, 1), (17, 27), (10, 23.5), (10.5, 29), (19, 38, 1), (10, 38), (8, 43), (0, 55, 1)], stem=17, lines=[[(0.5, 1), (12, 10), (28, 22)], [(0.5, 0), (20, -2)]]), wings(140), -3), 0),
    "maple-field": (beside(leaf([(0, 0, 1), (8, -4), (17, -4.5), (20.5, 0), (18, 5), (11, 8.5, 1), (17, 9), (27, 10), (30.5, 16), (27.5, 20), (29, 26), (23, 30), (16, 26), (8.5, 20.5, 1), (10, 27), (13.5, 33), (11, 38), (8, 40), (6, 46), (0, 48)], stem=14, lines=[[(0.5, 1), (12, 11), (23, 20)], [(0.5, 0), (14, 0)]]), wings(178, 14), -5), 0),
    "maple-montpellier": (beside(leaf([(0, 0, 1), (9, -1.5), (23, 3), (33, 11), (35, 19), (26, 21), (9.5, 17, 1), (12, 26), (11, 38), (0, 45)], stem=15, lines=[[(0.5, 1), (12, 9), (27, 15)]]), wings(48, 14), 0), 0),
    "maple-italian": (beside(leaf([(0, 0, 1), (9, -5), (19, -4.5), (24, 1), (21, 7), (19, 9.5), (28, 12), (33, 21), (26, 26), (16.5, 25.5), (16, 32), (11, 40), (0, 45, 1)], edge="round", n=10, depth=1.9, start=0.14, stem=15, lines=[[(0.5, 1), (12, 11), (24, 19)], [(0.5, 0), (15, 0)]]), wings(70), -1), 0),
    "maple-silver": (leaf([(0, 0, 1), (6, -2), (22, -11, 1), (17, 0), (28, 1, 1), (17, 6), (8, 9), (17, 14), (30, 14, 1), (25, 21), (39, 33, 1), (26, 30), (25, 40, 1), (15, 26), (5, 17), (5, 26), (15, 36, 1), (9, 38), (12, 46, 1), (5, 47), (0, 59, 1)], stem=17, rib=1.5), 0),
    "maple-red": (leaf([(0, 0, 1), (9, -2), (18, 3), (20, 8, 1), (17, 13), (25, 21), (28, 32, 1), (19, 31), (11, 26, 1), (11, 34), (8, 42), (0, 52, 1)], edge="saw", n=11, depth=2.2, start=0.18, stem=18, lines=[[(0.5, 2), (10, 14), (21, 25)]]), 0),
    "maple-tatarian": (leaf([(0, 0, 1), (9, -3), (18, 3), (19, 10), (15.5, 18), (14, 25), (10, 36), (0, 50, 1)], edge="double", n=9, depth=2.6, start=0.1, stem=14, veins=6, angle=48, arch=0.04, reach=0.9), 0),
    "maple-ash-leaved": (beside(pinnate(2, leaf([(0, 0, 1), (6, 2), (8.4, 9), (7, 14), (8.6, 18, 1), (4, 22), (0, 30, 1)], edge="saw", n=5, depth=1.3, stem=0, veins=4, angle=44, rib=1.2, vein=0.9), True, 68, 6, 27, 14, 0.12, 1.12, 1.5, 0.12), wings(48, 13), -1), 0),
    # ---- stone fruits and their kin ----
    "cherry-wild": (simple(50, 27, 0.55, "round", "long", cherry(2, 4.8, 15, 30), 7, edge="saw", n=12, depth=2.6, veins=8, angle=54, arch=0.08, stem=15) + [dot(s * 2.4, -3.2, 1.7, 8) for s in (-1, 1)], 0),
    "cherry-sour": (simple(44, 26, 0.5, "round", "point", cherry(1, 5.6, 11), 3, edge="saw", n=15, depth=1.4, veins=7, angle=52, arch=0.08, stem=10), 0),
    "cherry-mahaleb": (simple(34, 32, 0.45, "heart", "abrupt", raceme(16, 2.6, 3, 0), 0, edge="round", n=13, depth=1.1, veins=4, angle=50, arch=0.14, stem=14), 0),
    "cherry-bird": (simple(52, 26, 0.52, "round", "abrupt", raceme(28, 2.3, 6, 14), 14, edge="saw", n=22, depth=1.0, veins=9, angle=58, arch=0.1, stem=9), 0),
    "cherry-black": (simple(56, 19, 0.45, "round", "long", raceme(26, 2.3, 6, 14), 12, edge="round", n=20, depth=0.8, veins=0, stem=9), 0),
    "cherry-laurel": (simple(60, 22, 0.55, "wedge", "abrupt", None, edge="saw", n=7, depth=0.9, start=0.3, veins=7, angle=58, arch=0.12, stem=6) + move(flip(raceme(24, 2.2, 5, 0)), 17, -6), 0),
    "cherry-portugal": (simple(56, 21, 0.4, "round", "long", None, edge="saw", n=14, depth=1.5, veins=8, angle=56, arch=0.1, stem=9, stemw=3.4), 25),
    "blackthorn": ([wood(stroke([(-1, -12), (0, 14), (-1, 44)], 3.2, 2)), wood(strip(0, 2, 15, -4, 3.6, 0.4)), wood(strip(0, 22, -15, 17, 3.4, 0.4)), *fruits([dot(9.5, 9.5, 6.2)]), wood(stroke([(0, 14), (5, 13)], 1.6))]
                   + move(leaf(half(21, 11, 0.6, "wedge", "blunt"), edge="saw", n=7, depth=1, stem=2, rib=1.2), -0.5, 3, -58) + move(leaf(half(23, 12, 0.6, "wedge", "blunt"), edge="saw", n=7, depth=1, stem=2, rib=1.2), 0.5, 24, 50)
                   + move(leaf(half(22, 11.5, 0.6, "wedge", "blunt"), edge="saw", n=7, depth=1, stem=2, rib=1.2), -0.5, 30, -46) + move(leaf(half(24, 12.5, 0.6, "wedge", "blunt"), edge="saw", n=7, depth=1, stem=0, rib=1.2), -1, 43, 6), 0),
    "plum": (simple(48, 27, 0.55, "wedge", "blunt", cherry(1, 5.6, 5, 0, 1.3, True), 2, edge="round", n=12, depth=1.5, veins=7, angle=50, arch=0.08, stem=9), 0),
    "plum-cherry": (simple(42, 24, 0.45, "round", "point", cherry(1, 6.4, 7, 0, 1.0, True), 2, edge="round", n=14, depth=1.0, veins=6, angle=48, arch=0.1, stem=9), 0),
    "almond-tree": (simple(60, 14, 0.36, "round", "long", almond(15, 9.6), 9, edge="round", n=17, depth=0.7, stem=10), 0),
    "peach": (leaf(half(66, 16, 0.5, "wedge", "long"), edge="saw", n=20, depth=0.9, veins=10, angle=56, arch=0.12, stem=5, bend=0.2) + move(fruits([dot(0, -6.5, 6.8), hole(stroke(curve([(-1, -0.6), (-3.4, -6), (-0.6, -12.4)], 5), 1.3, 0.8)), stroke([(0, -1), (0, 2)], 2)]), 15, 14), 12),
    "apricot": (simple(40, 41, 0.42, "heart", "abrupt", move([dot(0, -6, 6.2), hole(stroke(curve([(-1, -0.6), (-3, -6), (-0.6, -11.4)], 5), 1.3, 0.8)), stroke([(0, -1), (0, 2)], 2)]), -1, edge="round", n=16, depth=1.0, veins=4, angle=52, arch=0.12, stem=17), 0),
    "apple": (simple(43, 31, 0.48, "round", "point", crowned(6.4, 3, 1.2), 0, edge="saw", n=12, depth=1.6, veins=6, angle=50, arch=0.1, stem=11), 0),
    "pear-tree": (simple(38, 32, 0.42, "round", "abrupt", pear(17, 11.5), -1, edge="round", n=18, depth=0.7, veins=5, angle=50, arch=0.12, stem=20), 0),
    "pear-almond-leaved": (simple(46, 16, 0.48, "wedge", "blunt", move([dot(0, -7, 5), stroke([(0, -2), (0, 2), (0, 5)], 2.2)]), 1, veins=5, angle=46, stem=11), 0),
    "quince": (simple(44, 36, 0.46, "round", "blunt", pear(17, 15), 1, veins=6, angle=52, arch=0.1, stem=6, rib=2.4, vein=1.5), 0),
    "medlar": (simple(58, 21, 0.55, "wedge", "blunt", crowned(6, 1, 5.4), 7, edge="saw", n=8, depth=0.8, start=0.6, veins=8, angle=54, arch=0.1, stem=4), 0),
    "loquat": (simple(64, 23, 0.6, "wedge", "point", None, edge="bristle", n=8, depth=1.8, start=0.34, veins=10, angle=50, arch=0.0, stem=4, reach=0.92, rib=2.6, vein=1.8), 25),
    "strawberry-tree": (simple(56, 20, 0.52, "wedge", "point", [solid([(6.6 * (1 + 0.13 * cos(11 * a)) * cos(a), -8 + 6.6 * (1 + 0.13 * cos(11 * a)) * sin(a)) for a in (2 * pi * i / 66 for i in range(66))]), stroke([(0, -2), (0, 1), (1, 4)], 1.7)], 4, edge="saw", n=15, depth=1.5, veins=0, stem=8), 0),
    "hawthorn-common": (beside(leaf([(0, 0, 1), (2.6, 7), (5, 11), (12, 12), (20, 15.5, 1), (17, 18.5), (17.5, 22, 1), (11, 21), (6.4, 21.5), (11, 24.5), (17.5, 30, 1), (13, 31), (13, 35.5, 1), (8, 33), (6, 34), (7.4, 38), (8.5, 42.5, 1), (4, 42), (0, 46, 1)], stem=13, lines=[[(0.5, 9), (6, 13.5), (13, 16.5)], [(0.5, 20), (5, 24.5), (11, 29)]]), cherry(1, 5, 9), 1), 0),
    "hawthorn-midland": (beside(leaf([(0, 0, 1), (4, 6), (12, 13), (18, 20), (18.5, 26), (14, 28.5), (12.5, 29.5, 1), (14.5, 34), (11, 39), (0, 42)], edge="saw", n=10, depth=1.5, start=0.3, stem=9, lines=[[(0.5, 9), (6, 15), (13, 23)], [(0.5, 20), (5, 28), (8, 34)]]), cherry(2, 4.6, 8, 60), 1), 0),
    "hawthorn-azarole": (beside(leaf([(0, 0, 1), (3, 9), (6, 16), (12, 21), (20, 27), (21, 32), (15, 34), (7, 30, 1), (8, 37), (6, 43), (0, 45)], stem=8, lines=[[(0.5, 12), (6, 20), (14, 28)]]), crowned(7, 3, 2), 3), 0),
    # ---- rowans and whitebeams ----
    "rowan-tree": (beside(pinnate(6, leaf(half(20, 6.6, 0.42, "round", "point"), edge="saw", n=8, depth=1.0, **LEAFLET), True, 70, 14, 46, 13, 0.15), bunch(6, 2.4, 6, 15), -10), 0),
    "service-tree": (beside(pinnate(6, leaf(half(20, 7.0, 0.5, "round", "blunt"), edge="saw", n=5, depth=1.2, start=0.45, **LEAFLET), True, 70, 14, 46, 13, 0.15), pear(15, 11), -2), 0),
    "whitebeam": (simple(48, 33, 0.48, "round", "blunt", bunch(5, 2.7, 5, 14), -8, edge="double", n=9, depth=2.4, veins=9, angle=46, arch=0, stem=7, reach=0.93, vein=1.3), 0),
    "whitebeam-swedish": (beside(leaf(lobed(48, [(10, 3.6, 14), (18.5, 4, 17), (27, 4, 16), (35, 3.6, 12)], sinus=0.7, base=(6, 3), top=6, up=3), edge="saw", n=20, depth=1.0, start=0.1, veins=6, angle=46, arch=0, stem=9), bunch(5, 2.7, 5, 14), -9), 0),
    "wild-service": (beside(leaf([(0, 0, 1), (10, 0), (23, 1, 1), (22, 6), (14.5, 12, 1), (21, 14), (25, 20.5, 1), (19.5, 22), (11.5, 23, 1), (17, 26.5), (19.5, 33, 1), (13, 33), (8, 34, 1), (10, 40), (0, 52, 1)], edge="saw", n=20, depth=1.1, stem=15, lines=[[(0.5, 1), (9, 3), (17, 3)], [(0.5, 9), (9, 14), (19, 19)], [(0.5, 20), (7, 25), (14, 31)]]), bunch(4, 2.7, 5, 11), -11), 0),
    # ---- ashes, walnuts and others with leaflets ----
    "ash-common": (beside(pinnate(4, leaf(half(25, 9, 0.45, "wedge", "long"), edge="saw", n=8, depth=1.1, stem=0, rib=1.1), True, 62, 12, 46, 9, 0.15), key(20, 5.4), 0), 0),
    "ash-narrow-leaved": (beside(pinnate(5, leaf(half(26, 5.6, 0.4, "wedge", "long"), edge="saw", n=5, depth=1.0, **LEAFLET), True, 54, 14, 46, 9, 0.12), key(19, 4.6), -1), 0),
    "ash-manna": (beside(pinnate(3, leaf(half(21, 12.4, 0.45, "round", "abrupt"), edge="round", n=9, depth=0.5, stem=3.4, stemw=1.4, rib=1.2), True, 72, 8, 40, 12, 0.05, 1.0, 3.2), key(17, 3.8), -1), 0),
    "walnut-common": (beside(pinnate(3, leaf(half(25, 12.5, 0.46, "round", "point"), stem=0, rib=1.3, veins=5, angle=54, vein=0.9), True, 66, 6, 38, 10, 0.32, 1.22), [dot(0, -7, 7), hole(stroke(curve([(0.4, -1), (-1.4, -7), (0.4, -13)], 4), 1.2)), stroke([(0, -1), (0, 3)], 2.2)], -1), 0),
    "walnut-black": (pinnate(8, leaf(half(22, 6.2, 0.3, "round", "long"), edge="saw", n=8, depth=0.7, **LEAFLET), False, 72, 16, 54, 8, 0.4) + move(fruits([dot(0, -7, 6.6), stroke([(0, -1), (0, 3)], 2)]), 15, 2), 0),
    "wingnut": (pinnate(7, leaf(half(21, 7, 0.45, "round", "point"), edge="saw", n=8, depth=0.7, **LEAFLET), True, 66, 14, 48, 6, 0.3) + move(fruits([line for i in range(7) for line in (dot(0, -4.4 * i, 1.6, 8), solid(oval(-2.4, -4.4 * i, 1.8, 1.3, 0, 8)), solid(oval(2.4, -4.4 * i, 1.8, 1.3, 0, 8)))]), 21, 20), 0),
    "tree-of-heaven-tree": (beside(pinnate(7, leaf([(0, 0, 1), (2.6, 0.4), (4.0, 3, 1), (2.9, 6), (2.1, 13), (0, 22, 1)], **LEAFLET), True, 70, 16, 52, 9, 0.3), [solid(curve([(0, 0, 1), (2.6, -7), (0, -19, 1), (-2.6, -7), (0, 0, 1)])), hole(oval(0, -9, 1.0, 1.6, 0, 8))], -1), 0),
    "sumac-staghorn": (pinnate(6, leaf(half(23, 4.8, 0.35, "round", "long"), edge="saw", n=7, depth=0.9, **LEAFLET), True, 66, 14, 44, 10, 0.3) + move(fruits([solid(curve([(0, 0, 1), (4, 2), (3.4, 9), (0, 19, 1), (-3.4, 9), (-4, 2), (0, 0, 1)]))]), 16, -9), 0),
    "robinia-tree": (pinnate(5, leaf(half(15, 9.4, 0.5, "round", "round"), stem=1.6, stemw=1.3, rib=0), True, 76, 10, 44, 12, 0.12, 1.05, 1.4) + [wood(strip(s, -10, s * 7, -5, 3, 0.4)) for s in (-1, 1)], 0),
    "mastic-tree": (beside(pinnate(4, leaf(half(18, 7.4, 0.5, "wedge", "blunt"), **LEAFLET), False, 60, 8, 42, 9, 0.12) + [stroke([(0, 0), (0, 42)], 4.2, 3.4)], bunch(6, 2.0, 4, 12), -7), 0),
    "terebinth-tree": (pinnate(4, leaf(half(19, 9.4, 0.5, "round", "point"), stem=0, rib=1.1), True, 66, 8, 38, 9, 0.1), 0),
    "carob-tree": (pinnate(3, leaf(half(18, 15, 0.5, "round", "notch"), stem=0, rib=1.3), False, 66, 8, 32, 7, 0.05) + move(pod(24, 5.6, 34), 15, 0), 0),
    "honey-locust-tree": (pinnate(9, leaf(half(13, 4.8, 0.45, "round", "blunt"), **LEAFLET), False, 74, 16, 50, 9, 0.2) + move(pod(30, 5.4, 60, 4), 12, 14, 8), 0),
    "laburnum-tree": (hand([(0, 32, 17), (-80, 29, 16), (80, 29, 16)], 18, p=0.75, q=0.6) + move(pod(18, 4, 24, 3), 15, -4), 0),
    "elder-tree": (beside(pinnate(2, leaf(half(26, 13.5, 0.45, "round", "long"), edge="saw", n=10, depth=1.4, stem=0, rib=1.3), True, 70, 4, 27, 14, 0.06, 1.08, 0.6, 0.12), bunch(9, 1.9, 7, 19), -14, gap=1.6), 0),
    "conker-tree": (beside(hand([(a, 42 - abs(a) * 0.13, 15) for a in (-120, -78, -38, 0, 38, 78, 120)], 20, edge="saw", n=10, depth=0.9, p=1.25, q=0.5), burr(5.0, 9, 2.4), -4), 0),
    # ---- dogwoods, spindle, viburnums and other shrubs ----
    "dogwood": (beside(leaf(half(46, 29, 0.46, "round", "abrupt"), stem=8, lines=[[(0.5, 4), (8, 11), (12, 23)], [(0.5, 11), (6, 19), (8.6, 32)], [(0.5, 20), (4, 28), (5, 37)]]), bunch(7, 2.5, 6, 17), -13), 0),
    "cornel": (beside(leaf(half(48, 25, 0.42, "round", "long"), stem=6, lines=[[(0.5, 3), (7, 10), (10.4, 21)], [(0.5, 9), (6, 17), (8.2, 28)], [(0.5, 16), (4.6, 24), (5.8, 35)], [(0.5, 23), (3, 31), (3.4, 40)]]), cherry(1, 4.4, 6, 0, 1.6), 6), 0),
    "spindle-tree": (simple(50, 21, 0.46, "wedge", "long", spindle(), 1, edge="saw", n=20, depth=0.7, veins=6, angle=46, stem=7), 0),
    "spindle-japanese": (simple(44, 26, 0.58, "wedge", "round", spindle(), 1, edge="round", n=10, depth=1.0, start=0.3, veins=5, angle=48, stem=7), 0),
    "laurustinus": (simple(48, 25, 0.45, "round", "point", bunch(8, 2.4, 6, 18), -13, veins=5, angle=48, arch=0.14, stem=7), 0),
    "wayfaring-tree": (simple(46, 33, 0.42, "heart", "point", bunch(8, 2.6, 5, 18), -14, edge="saw", n=20, depth=1.2, veins=9, angle=52, arch=0.02, stem=7, reach=0.94, rib=2.2, vein=1.4), 0),
    "viburnum-wrinkled": (simple(64, 19, 0.4, "round", "point", None, veins=12, angle=62, arch=0.1, stem=5, rib=2.4, vein=1.5), 25),
    "guelder-rose": (beside(leaf([(0, 0, 1), (8, -1), (18, 6), (27, 18), (30, 30, 1), (21, 30), (10, 25, 1), (13, 34), (10, 42), (0, 50, 1)], edge="saw", n=8, depth=2.8, start=0.16, stem=14, lines=[[(0.5, 2), (10, 12), (22, 25)]]), bunch(5, 3, 5, 14), -8), 0),
    "box": (twig(5, 14, 9, p=0.5, q=0.42, rib=True), 0),
    "myrtle": (beside(twig(5, 18, 7.4, p=0.5, q=0.95, rib=True, angle=56), crowned(4.6, 5, 2.6), -1), 0),
    "privet": (twig(4, 21, 8.6, p=0.6, q=0.8, rib=True, angle=56), 0),
    "privet-glossy": (simple(54, 28, 0.36, "round", "long", bunch(7, 2, 6, 14), -11, veins=5, angle=52, arch=0.12, stem=9), 0),
    "mock-privet": (beside(pinnate(4, leaf(half(19, 9.6, 0.4, "round", "point"), edge="saw", n=6, depth=1, stem=0, rib=1.1), True, 58, 10, 42, 8, 0.15), cherry(1, 3.6, 5), -1), 0),
    "buckthorn-italian": (simple(44, 23, 0.45, "round", "point", bunch(5, 2.6, 4, 11), -8, edge="spine", n=6, depth=1.1, start=0.2, veins=4, angle=42, arch=0.1, stem=6), 0),
    "buckthorn": (beside(leaf(half(42, 30, 0.46, "round", "abrupt"), edge="round", n=18, depth=0.9, stem=13, lines=[[(0.5, 4), (8, 11), (12, 23)], [(0.5, 10), (6, 18), (8.6, 30)], [(0.5, 17), (4, 25), (5, 34)]]), bunch(4, 2.8, 3, 10), -11), 0),
    "alder-buckthorn": (simple(46, 28, 0.55, "round", "abrupt", cherry(2, 3.8, 8, 50), 1, veins=8, angle=54, arch=0.08, stem=9), 0),
    "smoke-tree": (simple(35, 32, 0.52, "round", "round", None, veins=6, angle=56, arch=0.06, stem=20, stemw=2.2, reach=0.9, vein=1.3), 0),
    "olive": (beside(pinnate(3, leaf(half(27, 7, 0.45, "wedge", "point"), stem=0, rib=1.1), True, 50, 10, 32, 6, 0.08), almond(14, 9, False, 5, 0), -1), 0),
    "laurel": (simple(54, 20, 0.45, "wedge", "point", almond(12, 9, False, 4, 0), 4, edge="wavy", n=9, depth=0.9, veins=8, angle=54, arch=0.1, stem=8), 0),
    "pomegranate": (pinnate(3, leaf(half(22, 7.2, 0.5, "wedge", "blunt"), stem=0, rib=1.0), True, 50, 8, 34, 4, 0.06) + move(crowned(8.6, 3, 5.5), 13.5, -2), 0),
    "myrtle-oleander": (hand([(-40, 52, 8), (0, 60, 8.6), (40, 52, 8)], 12, p=0.75, q=0.95), 0),
    "rose-of-sharon": (leaf([(0, 0, 1), (6, 5), (13, 12), (18, 21, 1), (12.5, 25), (9.5, 26, 1), (10, 33), (5, 42), (0, 48, 1)], edge="saw", n=7, depth=2.0, start=0.3, stem=9, lines=[[(0.5, 3), (7, 11), (13, 19)], [(0.5, 16), (4.6, 24), (6.6, 32)]]), 0),
    "fig-tree": (beside(leaf([(0, 0, 1), (8, -5), (18, -5), (21, 1), (16, 7), (9.5, 11), (15, 13), (27, 17), (31, 26), (26, 32), (17, 29), (8.5, 21), (8, 27), (13, 36), (12, 46), (6, 51), (0, 52)], edge="round", n=22, depth=0.6, stem=12, lines=[[(0.5, 1), (10, 13), (24, 26)], [(0.5, 0), (13, 0)]]), pear(17, 13), -2), 0),
    "jujube": (beside(leaf(half(42, 23, 0.42, "round", "blunt"), edge="saw", n=11, depth=1.3, stem=6, lines=[[(0.5, 2), (6.4, 12), (6, 30)]]), almond(15, 9.4, False, 3, 0), 3), 0),
    "christ-thorn": (beside(leaf(half(38, 29, 0.4, "round", "point"), edge="saw", n=14, depth=0.8, stem=8, lines=[[(0.5, 1), (8, 11), (7, 28)]]), [dot(0, -7.6, 8), hole(oval(0, -7.6, 5.4, 5.4, 0, 18)), dot(0, -7.6, 3.6), stroke([(0, 0), (0, 3)], 1.8)], 0), 0),
    "nettle-tree": (beside(leaf([(0, 0, 1), (6.6, 1), (11.4, 11), (10.6, 22), (5.6, 36), (1.8, 48), (0, 58, 1)], [(0, 4, 1), (7, 5), (11.6, 14), (10.4, 24), (5.6, 36), (1.8, 48), (0, 58, 1)], edge="saw", n=12, depth=1.7, start=0.18, stem=7, lines=[[(0.5, 4), (5.6, 13), (5, 28)]], veins=0), cherry(1, 4.6, 13), 5), 0),
    "mulberry-black": (simple(47, 42, 0.38, "heart", "point", move([dot(x, y, 2.6, 9) for x, y in ((-2.4, -3), (2.4, -3), (-3.4, -7), (0, -6.4), (3.4, -7), (-2.6, -11), (2.6, -11), (0, -13.6))] + [stroke([(0, -1), (0, 2)], 1.8)]), -1, edge="saw", n=9, depth=2.8, veins=5, angle=48, arch=0.05, stem=8), 0),
    "mulberry-white": (beside(leaf([(0, 0, 1), (6, -3.5), (15, -1.5), (18.5, 7), (15, 14), (11.5, 17), (17, 21), (17, 28), (9, 37), (0, 46, 1)], [(0, 0, 1), (6, -3.5), (15, -1.5), (19, 8), (17, 18), (12, 29), (5, 39), (0, 46, 1)], edge="saw", n=10, depth=2.2, veins=5, angle=48, arch=0.05, stem=13), move([dot(x, y, 2.1, 9) for x, y in ((-2, -3), (2, -3), (-2.6, -6.4), (0.8, -6), (2.8, -7), (-1.8, -9.8), (1.6, -10.6), (0, -13))] + [stroke([(0, -1), (0, 4)], 1.5)]), 0), 0),
    "paper-mulberry": (leaf([(0, 0, 1), (8, -4), (20, -1), (25, 8), (20, 13), (12, 14), (18, 18), (27, 26), (24, 33), (15, 31), (10, 28), (13, 36), (9, 45), (0, 54, 1)], [(0, 0, 1), (8, -4), (19, 0), (23, 9), (17, 14), (13, 17), (18, 24), (17, 34), (9, 45), (0, 54, 1)], edge="saw", n=17, depth=1.8, stem=12, lines=[[(0.5, 1), (8, 11), (15, 22)], [(0.5, 0), (13, 5)]]), 0),
    "lilac": (simple(48, 38, 0.32, "heart", "long", None, veins=5, angle=50, arch=0.12, stem=16), 0),
    "judas-tree": (simple(37, 44, 0.46, "heart", "round", pod(20, 5, 10, 3), -1, stem=18, lines=[[(0.4, 0), (9, 9), (11, 25)], [(0.4, 0), (14, 4), (18, 14)]], mid=0.85), 0),
    "holly": (leaf([(0, 0, 1), (5, 3), (13, 5, 1), (8.5, 12), (16, 17, 1), (9.5, 24), (16, 30, 1), (8.5, 35), (12, 42, 1), (4, 45), (0, 52, 1)], stem=6, rib=2.2) + move(fruits([dot(-3, 0, 3.6), dot(4.4, -1.4, 3.6), dot(0.6, -7.2, 3.6)]), 12, -3), 0),
    "gum": (leaf(half(64, 12, 0.32, "round", "long"), stem=9, bend=0.3) + move(fruits([solid([(-3, -4), (3, -4), (3.4, -8.4), (0, -12), (-3.4, -8.4)]), stroke([(0, -3), (0, 1)], 1.6)]), 15, 10), 14),
    "castor-bean": (hand([(a, 40 - abs(a) * 0.09, 13) for a in (-128, -91, -55, -18, 18, 55, 91, 128)], 16, 9, edge="saw", n=8, depth=1.2, p=0.8, q=0.9), 0),
    "plane-tree": (beside(leaf([(0, 0, 1), (9, 0), (22, -7, 1), (23, 1), (33, 4, 1), (26, 10), (22, 14), (29, 17), (39, 20, 1), (32, 25), (32, 36, 1), (22, 32), (14, 29), (14, 35), (20, 43, 1), (10, 44), (0, 56, 1)], stem=12, lines=[[(0.5, 2), (12, 12), (28, 23)], [(0.5, 0), (18, 0)]]), [solid([(6 * (1 + 0.1 * cos(12 * a)) * cos(a), -12 + 6 * (1 + 0.1 * cos(12 * a)) * sin(a)) for a in (2 * pi * i / 60 for i in range(60))]), stroke([(0, -7), (0, 0), (1, 7)], 1.4)], -4), 0),
    # ---- conifers ----
    "larch-european": (tufts([(10, -34), (2, -20), (-2, -6), (0, 12), (8, 30)], [(-1, -10, 200), (7, 28, 20)], 20, 20, 1.7, 342, 0, 3.6)
                       + move(fruits([solid(oval(0, 6, 5, 6.4)), hole(stroke([(-3.6, 5.4), (0, 3.4), (3.6, 5.4)], 1.1)), hole(stroke([(-3.6, 9), (0, 7), (3.6, 9)], 1.1)), stroke([(0, 0), (-5, -6)], 1.8)]), 22, -20, 0, 1.1), 0),
    "cedar-atlas": (tufts([(-33, 0), (0, 2), (33, 0)], [(-22, 0.8, -10), (22, 0.8, 10)], 6, 20, 3.4, 140, 0, 5.6) + tufts([(-33, 0), (33, 0)], [(-24, 0, 186), (0, 1, 180), (24, 0, 174)], 5, 15, 3.2, 120, 0, 2)
                    + fruits([solid(curve([(-7.4, 5, 1), (-9.4, 13), (-8.8, 24), (-4.8, 30), (0, 30.6), (4.8, 30), (8.8, 24), (9.4, 13), (7.4, 5, 1), (-7.4, 5, 1)]))]) + fruits([hole(strip(-7, y, 7, y, 1.5)) for y in (11, 17, 23)]), 0),
    "cedar-deodar": (tufts([(-30, 14), (-8, 13), (12, 5), (27, -12)], [(-20, 14, 0), (6, 8.6, 22)], 5, 25, 3.0, 112, 0, 4.6) + tufts([(-30, 14), (-8, 13), (12, 5), (27, -12)], [(-20, 13, 180), (6, 7, 200), (26, -11, 140)], 3, 19, 3.0, 84, 0, 2), 0),
    "spruce-norway": (shaggy(13, 12, 2.6, 52, 20, 52, 4.4, shift=2) + move(cone(29, 9.6, 5, 0.8), 14.5, 19), 0),
    "spruce-blue": (shaggy(12, 20, 2.8, 70, 34, 50, 5, shift=2), 0),
    "spruce-sitka": (shaggy(13, 15, 2.8, 62, 26, 52, 4.4, shift=2) + move(cone(17, 8.4, 3, 0.8), 17, 5), 0),
    "fir-silver": (shaggy(12, 19, 3.4, 86, 22, 52, 3, True, 0.24, tip=False), 0),
    "fir-grand": (shaggy(11, 27, 3.0, 88, 20, 52, 3, True, 0.3, tip=False), 0),
    "douglas-fir": (shaggy(13, 17, 2.0, 66, 26, 50, 2.6, shift=2) + move(cone(18, 8.6, 3, 0.8) + [line for y in (-6, -10.5, -15) for s in (-1, 1) for line in move([needle(6, 1.7)], s * 3, y, s * 122)], 16, 4), 0),
    "hemlock-western": (shaggy(14, 13, 2.9, 86, 16, 52, 2, True, 0.42, tip=False) + move(cone(11, 6.4, 2, 0.8, 1), 14, -1), 0),
    "yew-tree": (shaggy(12, 21, 3.3, 72, 18, 50, 3) + move(fruits([dot(0, -5.2, 5.4), hole(oval(0, -7.4, 2.7, 2.7, 0, 12)), dot(0, -7, 1.5, 9), stroke([(0, -1), (0, 1.5)], 2)]), 15, -1), 0),
    "pine-scots": (beside(pine(2, 38, 3.8, 48, 0.02, 7, 34), cone(18, 10, 3), 2, gap=1.5), 0),
    "pine-mountain": (beside(pine(2, 32, 4.6, 62, -0.16, 8), cone(14, 10, 2, 0.85, 1), 1, gap=1.5), 0),
    "pine-black": (pine(2, 62, 4.2, 16, 0.06, 7) + move(cone(18, 10, 3), 17, 14), 22),
    "pine-stone": (pine(2, 56, 3.8, 30, 0.05, 7) + move(cone(19, 18, 3, 0.8, 1), 24, 16), 0),
    "pine-aleppo": (pine(2, 58, 1.9, 28, -0.08, 5) + move(pine(2, 48, 1.8, 24, 0.05, 5), -1, 0, -34) + move(cone(22, 8.6, 4, 0.6, 5), 16, 14), 0),
    "pine-maritime": (pine(2, 66, 5.0, 14, 0.04, 8) + move(cone(28, 11, 5, 0.62, 1), 18, 22), 20),
    "pine-swiss": (beside(pine(5, 38, 2.5, 74, 0.03, 6), cone(17, 13, 3, 0.8, 1), 3, gap=1.5), 0),
    "pine-weymouth": (beside(pine(5, 52, 1.6, 56, 0.12, 5), cone(30, 6.6, 5, 0.8, 1), 14, gap=1.5), 0),
    "pine-lodgepole": (beside(pine(2, 34, 4.2, 66, 0.0, 7, 40), cone(13, 8, 2, 0.8, 1), 0, gap=1.5), 0),
    "pine-monterey": (pine(3, 58, 2.6, 34, 0.05, 6) + move(cone(17, 13, 3, 0.7, 1), 21, 12), 0),
    "cypress-italian": (cypress() + move(ball_cone(6.6), -16, 4), 0),
    "cypress-lawson": (frond(7, 25, 2.8, 50, 2, 26) + move(ball_cone(3.2), 14, -2), 0),
    "thuja": (frond(5, 31, 5.0, 64, 2, -46, 54, 1.0), 0),
    "juniper-common": (shaggy(8, 21, 3.0, 66, 14, 46, 2.6, shift=0) + fruits([dot(s * 5.4, y, 3.7) for s, y in ((1, 4.4), (-1, 17), (1, 29.6))]), 0),
    "juniper-prickly": (shaggy(7, 25, 4.0, 62, 14, 42, 2.6, shift=0) + fruits([dot(s * 6.4, y, 4.8) for s, y in ((1, 4), (-1, 18))]), 0),
    "juniper-phoenician": (cypress(30, 3.8) + fruits([dot(-15, -4, 4.6), stroke([(-15, -2), (-12, 3)], 1.4), dot(14, -3, 4.2), stroke([(14, -1), (11, 4)], 1.4)]), 0),
    "coast-redwood": (shaggy(11, 19, 3.6, 74, 30, 52, 3), 0),
    "tree-heath": (shoot(13, 8.5, 2.1, 52, 38, 16) + fruits([line for x, y in ((7, 38), (-7, 39), (5.5, 45), (-5.5, 46), (0, 50), (8, 31), (-8, 32)) for line in (solid(oval(x, y, 2.7, 3.1, 0, 12)),)]), 0),
    # ---- kinds of leaf shared by several genera ----
    "round": (blade(40, 35, 0.6, 0.45, veins=5, stem=16), 0),                                                       # smoke tree
    "round-saw": (blade(40, 33, 0.5, 0.62, "saw", 15, 1.3, veins=4, stem=17), 0),                                     # pear
    "heart": (blade(42, 40, 0.42, 0.55, heart=0.2, veins=3, stem=16), 0),                                            # Judas tree
    "heart-tip": (blade(48, 38, 0.38, 0.95, heart=0.2, veins=3, stem=14), 0),                                        # lilac
    "heart-large": (blade(50, 47, 0.36, 0.8, heart=0.2, veins=4, stem=14), 0),                                       # paulownia, catalpa
    "egg-saw-veined": (blade(52, 29, 0.5, 0.8, "saw", 13, 2, veins=8, stem=7), 0),                                     # hornbeam
    "egg-wavy-veined": (blade(48, 32, 0.6, 0.68, "round", 7, 0.8, veins=7, stem=8), 0),                               # beech
    "egg-long-tip-saw": (blade(54, 25, 0.42, 1.25, "saw", 11, 1.8, veins=4, stem=8), 0),                              # hackberry
    "egg-saw": (blade(50, 29, 0.55, 0.78, "saw", 15, 1.5, veins=5, stem=12), 0),                                       # cherry, apple
    "egg": (blade(48, 29, 0.55, 0.7, veins=5, stem=10), 0),                                                          # entire, generic
    "egg-felted": (blade(46, 34, 0.55, 0.6, "round", 9, 0.6, veins=6, stem=6), 0),                                    # quince, wayfaring tree
    "egg-large": (blade(56, 28, 0.75, 0.6, veins=7, stem=6), 0),                                                     # magnolia
    "long": (blade(58, 17, 0.7, 0.75, veins=6, stem=8), 38),                                                         # laurel
    "long-saw": (blade(60, 18, 0.7, 0.8, "saw", 16, 1.4, veins=8, stem=6), 38),                                       # strawberry tree, loquat
    "narrow": (blade(62, 9.5, 0.7, 0.85, stem=6), 40),                                                               # olive
    "sickle": (blade(62, 11, 0.6, 1.0, bend=0.28, stem=8), 28),                                                      # eucalyptus
    "spoon": (blade(48, 24, 1.1, 0.4, veins=4, stem=6), 25),                                                         # pittosporum
    "spoon-saw": (blade(50, 25, 1.1, 0.5, "saw", 11, 1.7, veins=5, stem=6), 25),                                      # coyote brush
    "spiny-small": (blade(46, 30, 0.45, 0.6, "spine", 6, 6, veins=5, stem=6), 0),                                     # kermes and cork oak
    "bent-saw": (blade(50, 33, 0.38, 0.95, "saw", 7, 3.4, heart=0.1, veins=4, stem=18), 0),                           # large toothed
    "hawthorn": (blade(42, 52, 0.55, 0.65, "points", 3, 0.74, slant=0.3, stem=14), 0),
    "maple-pointed": (hand([(0, 42, 21), (-50, 40, 20), (50, 40, 20), (-102, 26, 14), (102, 26, 14)], 18, 8, edge="points", n=3, depth=0.42, p=0.7, q=0.9), 0),
    "maple-fine": (hand([(a, 42 - abs(a) * 0.12, 12) for a in (-116, -78, -39, 0, 39, 78, 116)], 14, 5, edge="saw", n=8, depth=1, p=0.9, q=1.2), 0),
    "star": (hand([(0, 42, 17), (-54, 39, 16), (54, 39, 16), (-108, 30, 14), (108, 30, 14)], 18, 6, edge="saw", n=9, depth=0.9, p=0.75, q=0.95), 0),
    "guelder": (hand([(0, 38, 21), (-44, 36, 19), (44, 36, 19)], 16, 6, edge="saw", n=5, depth=2.8, p=0.7, q=0.85), 0),
    "cassava": (hand([(a, 40 - abs(a) * 0.1, 9) for a in (-120, -80, -40, 0, 40, 80, 120)], 18, 4, p=0.9, q=0.8), 0),
    "passion": (hand([(0, 38, 18), (-68, 32, 16), (68, 32, 16)], 14, 7, p=0.7, q=0.75), 0),
    "ginkgo": (ginkgo(), 0),
    "tulip-tree": (tulip_tree(), 0),
    "hoof": (two_lobes(), 0),
    "chaste-tree": (hand([(a, 42 - abs(a) * 0.16, 9) for a in (-100, -50, 0, 50, 100)], 22, p=0.8, q=1.0), 0),
    "three": (hand([(0, 36, 19), (-78, 33, 18), (78, 33, 18)], 24, p=0.75, q=0.65), 0),
    "three-small": (feather(3, 11, 8, True, 62, 40, taper=0.1, p=0.8, q=0.45), 0),
    "manna-ash": (feather(3, 24, 12, edge="round", n=6, depth=0.5, angle=68), 0),
    "walnut": (feather(3, 27, 14, angle=66, taper=0.3, rib=True), 0),
    "black-walnut": (feather(8, 21, 5.6, edge="saw", n=8, depth=0.5, angle=68, q=1.0, taper=0.3), 0),
    "hickory": (feather(2, 32, 13, edge="saw", n=9, depth=0.8, angle=60, span=34, stem=16, taper=0.2, p=0.9), 0),
    "elder": (feather(2, 27, 13, edge="saw", n=9, depth=1.1, angle=70, span=32, stem=16, taper=0.1, q=0.95), 0),
    "robinia": (feather(6, 17, 9.5, angle=74, taper=0.15, p=0.5, q=0.45), 0),
    "sumac": (feather(8, 23, 5.4, edge="saw", n=7, depth=0.9, angle=64, taper=0.3, p=0.5, q=0.95, span=50), 0),
    "mastic": (feather(4, 20, 8.5, False, 60, 40, taper=0.1), 0),
    "terebinth": (feather(4, 21, 10, angle=64, taper=0.15), 0),
    "honey-locust": (feather(10, 14, 4.4, False, 74, 52, taper=0.2), 0),
    "pepper-tree": (feather(8, 21, 3.4, angle=62, span=56, taper=0.3), 0),
    "tooth-leaflets": (feather(4, 23, 10, edge="points", n=4, depth=0.3, angle=62, taper=0.25), 0),
    "mimosa": (feather(8, 24, 5.2, False, 68, 52, taper=0.35, edge="saw", n=8, depth=1.5, p=0.4, q=0.4), 0),
    "silk-tree": (feather(5, 27, 8, False, 62, 48, taper=0.25, edge="saw", n=9, depth=2.0, p=0.4, q=0.4), 0),
    "chinaberry": (feather(3, 27, 17, angle=66, taper=0.4, edge="points", n=3, depth=0.62, slant=0.3), 0),
    "fern": (feather(12, 27, 4.6, False, 74, span=60, stem=8, taper=0.75, edge="saw", n=7, depth=0.9, p=0.4, q=0.8), 0),
    "silky-oak": (feather(7, 23, 7, angle=54, span=50, taper=0.4, edge="points", n=3, depth=0.6, slant=0.4), 0),
    "twig-round": (twig(5, 14, 9.5, p=0.5, q=0.45), 0),
    "twig-egg": (twig(4, 19, 10.5), 0),
    "twig-pointed": (twig(5, 18, 7.6, p=0.55, q=0.9, rib=True), 0),
    "twig-small": (twig(7, 11, 5), 0),
    "twig-narrow": (twig(6, 21, 4.4, angle=46), 0),
    "twig-fine": (shoot(15, 9, 2.0, 58, 54), 0),
    "yew": (shoot(11, 22, 3.6, 72, 52, close=16), 0),
    "swamp-cypress": (shoot(14, 19, 2.1, 76, 54, close=20, thick=1.6), 0),
    "awl": (shoot(9, 19, 4.4, 58, 50, close=18, bow=-0.28, thick=4), 0),
    "monkey-puzzle": (shoot(6, 25, 8, 62, 46, close=22, thick=6), 0),
    "podocarp": (shoot(8, 27, 4.6, 62, 46, close=20), 0),
    "tamarisk": (spray(32, 2.4, 7, 4, ratio=0.55), 0),
    "she-oak": (whip(), 0),
    "fan-palm": (fan_palm(), 0),
    "feather-palm": (feather(14, 28, 3.2, False, 60, span=60, stem=8, taper=0.5), 0),
    "swords": (tuft(13, 46, 4.6, 210), 0),
    "aloe": (tuft(9, 44, 8.0, 190), 0),
    "banana": (paddle(), 30),
    "prickly-pear": (pads(), 0),
    "column-cactus": (column(), 0),
}
