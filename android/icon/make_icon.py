#!/usr/bin/env python3
"""Draws the app's icon: a globe with a larch twig in front.

Writes the SVGs beside this file and the same shapes as Android vector drawables. Run it after a change:
    python3 make_icon.py
Everything that matters stays within 33 units of the middle (54, 54), Android's safe zone of the 108-unit canvas.
"""
from math import atan2, cos, degrees, hypot, pi, radians, sin
from pathlib import Path

HERE = Path(__file__).parent
DRAWABLE = HERE.parent / 'app/src/main/res/drawable'
GLOBE = (54, 50, 26)                       # middle and radius
TWIG = ((26.5, 63.5), (50, 76), (68, 60))    # quadratic curve, thick end first
TUFTS = ((.27, -92), (.5, 74), (1, -42))   # place on the twig, direction in degrees (-90 is up)
NEEDLES, SPREAD, LENGTH = 7, 156, 11       # of a tuft: a rosette seen from the side
CONE = (.65, 9.5, 14.5)                      # place on the twig, width, height


def on_twig(t):
    return tuple((1 - t) ** 2 * a + 2 * t * (1 - t) * b + t * t * c for a, b, c in zip(*TWIG))


def f(*numbers):
    return ' '.join(f'{n:.2f}'.rstrip('0').rstrip('.') for n in numbers)


def tuft(t, direction):
    """The knob (short shoot) and its needles, as segments."""
    x, y = on_twig(t)
    a = radians(direction)
    kx, ky = x + 3 * cos(a), y + 3 * sin(a)
    needles = []
    for i in range(NEEDLES):
        b = radians(direction - SPREAD / 2 + SPREAD * i / (NEEDLES - 1))
        far = LENGTH * (1 if i % 2 == 0 else .9)
        needles.append(((kx + 2.6 * cos(b), ky + 2.6 * sin(b)), (kx + far * cos(b), ky + far * sin(b))))
    return (kx, ky), needles


def cone(tiers=((0, .36), (.43, .67), (.74, 1))):
    """The place of the cone, and its tiers of scales as closed paths: an upright egg cut by two sagging lines."""
    t, w, h = CONE
    x, y = on_twig(t)
    y -= .8

    def edge(u):                                         # half the width at the height u, from 0 to 1
        return w / 2 * max(0, sin(pi * u ** .74)) ** .55

    path = ''
    for low, high in tiers:
        side = [low + (high - low) * i / 8 for i in range(9)]
        sag = [(edge(u), y - h * u) for u in side]
        path += f'M{f(x - sag[0][0], sag[0][1])}' + ''.join(f'L{f(x - dx, sy)}' for dx, sy in sag[1:])
        path += f'Q{f(x, sag[-1][1] + (3 if high < 1 else 0))} {f(x + sag[-1][0], sag[-1][1])}'
        path += ''.join(f'L{f(x + dx, sy)}' for dx, sy in sag[-2::-1])
        path += f'Q{f(x, sag[0][1] + (3 if low else 0))} {f(x - sag[0][0], sag[0][1])}Z'
    return (x, y, w, h), path


def near_branch(px, py, gap):
    """Whether a point of the globe's lines is too close to the branch to be drawn."""
    if any(hypot(px - x, py - y) < 1.5 + gap for x, y in (on_twig(i / 60) for i in range(61))):
        return True
    for t, direction in TUFTS:
        _, needles = tuft(t, direction)
        for (ax, ay), (bx, by) in needles:
            u = max(0, min(1, ((px - ax) * (bx - ax) + (py - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2)))
            if hypot(px - ax - u * (bx - ax), py - ay - u * (by - ay)) < 1 + gap:
                return True
    (x, y, w, h), _ = cone()
    return hypot((px - x) / (w / 2 + gap), (py - y + h / 2) / (h / 2 + gap)) < 1


def ellipse_lines(cx, cy, rx, ry, gap, shortest=4, start=0, end=360):
    """The parts of an ellipse that keep `gap` from the branch, as arcs. Scraps are left out."""
    steps, runs, run = 720, [], []
    for i in range(steps + 1):
        a = radians(start + (end - start) * i / steps)
        x, y = cx + rx * cos(a), cy + ry * sin(a)
        if near_branch(x, y, gap):
            runs.append(run)
            run = []
        else:
            run.append((x, y))
    runs.append(run)
    if end - start == 360 and len(runs) > 1 and runs[0] and runs[-1]:
        runs[0] = runs.pop() + runs[0]
    path = ''
    for run in runs:
        if sum(hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(run, run[1:])) < shortest:
            continue
        picks = [run[len(run) * k // 4] for k in range(4)] + [run[-1]]     # short arcs: no large-arc flag to work out
        path += f'M{f(*picks[0])}' + ''.join(f'A{f(rx, ry)} 0 0 1 {f(*p)}' for p in picks[1:])
    return path


def flat_line(cx, y, half, gap):
    runs, run = [], []
    for i in range(401):
        x = cx - half + 2 * half * i / 400
        if near_branch(x, y, gap):
            runs.append(run)
            run = []
        else:
            run.append(x)
    runs.append(run)
    return ''.join(f'M{f(r[0], y)}H{f(r[-1])}' for r in runs if len(r) > 1 and r[-1] - r[0] >= 3)


def shapes(kind):
    """(path, fill, stroke, width) from back to front."""
    colour = kind == 'foreground'
    cx, cy, r = GLOBE
    ink = '#000000'
    line, wood, leaf = ('#9AD4F2', '#E9BC8A', '#D3F07A') if colour else (ink,) * 3
    gap = 2 if colour else 3.1
    out = []
    if colour:
        out.append((f'M{f(cx - r, cy)}A{r} {r} 0 1 1 {f(cx + r, cy)}A{r} {r} 0 1 1 {f(cx - r, cy)}Z', '#1F6FA8', None, 0))
    # a grid of one meridian pair and two parallels: more lines run together at 48 px
    thin = 2 if colour else 2.6
    grid = ellipse_lines(cx, cy, r * .46, r - 1, gap, 12)
    for up in (-.36, .36):
        grid += flat_line(cx, cy + r * up, (r * r - (r * up) ** 2) ** .5 - 1.5, gap)
    out.append((grid, None, line, thin))
    out.append((ellipse_lines(cx, cy, r - (1 if colour else 0), r - (1 if colour else 0), gap), None, line, 2.4 if colour else 3.2))
    (a, b, c) = TWIG
    out.append((f'M{f(*a)}Q{f(*b)} {f(*c)}', None, wood, 3.2))
    knobs = needles = ''
    for t, direction in TUFTS:
        (kx, ky), lines = tuft(t, direction)
        knobs += f'M{f(kx - 2.3, ky)}a2.3 2.3 0 1 1 4.6 0a2.3 2.3 0 1 1 -4.6 0Z'
        needles += ''.join(f'M{f(*p)}L{f(*q)}' for p, q in lines)
    out.append((needles, None, leaf, 2.1))
    out.append((knobs, wood, None, 0))
    if colour:
        out.append((cone(((0, 1),))[1], '#A8432F', None, 0))
    out.append((cone()[1], '#F58A6E' if colour else ink, None, 0))
    return out


def write(kind, items):
    svg, xml = '', ''
    for path, fill, stroke, width in items:
        svg += f'  <path d="{path}" fill="{fill or "none"}"' + (f' stroke="{stroke}" stroke-width="{width}" stroke-linecap="round"' if stroke else '') + '/>\n'
        xml += '    <path\n        android:pathData="' + path + '"'
        if fill:
            xml += f'\n        android:fillColor="{fill}"'
        if stroke:
            xml += f'\n        android:strokeColor="{stroke}"\n        android:strokeWidth="{width}"\n        android:strokeLineCap="round"'
        xml += ' />\n'
    (HERE / f'{kind}.svg').write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 108 108">\n{svg}</svg>\n')
    (DRAWABLE / f'ic_launcher_{kind}.xml').write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n<!-- Written by android/icon/make_icon.py: change it there. -->\n'
        '<vector xmlns:android="http://schemas.android.com/apk/res/android"\n    android:width="108dp"\n    android:height="108dp"\n'
        f'    android:viewportWidth="108"\n    android:viewportHeight="108">\n{xml}</vector>\n')


write('background', [('M0 0H108V108H0Z', '#0C3B33', None, 0)])
tips = [q for t, direction in TUFTS for _, q in tuft(t, direction)[1]] + [on_twig(0)]
assert max(hypot(x - 54, y - 54) for x, y in tips) + 1.6 <= 33, ('outside the safe zone', [(round(x), round(y), round(hypot(x - 54, y - 54), 1)) for x, y in tips])
for kind in ('foreground', 'monochrome'):
    write(kind, shapes(kind))
