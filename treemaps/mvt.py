"""Minimal Mapbox Vector Tile writer: one layer of multipoints or of polygons. Several times faster than a general library.

Format: https://github.com/mapbox/vector-tile-spec/tree/master/2.1
"""


POINT, POLYGON = 1, 3


def varint(n):
    out = bytearray()
    while n > 127:
        out.append(n & 127 | 128)
        n >>= 7
    out.append(n)
    return bytes(out)


def field(number, data):
    """Length-delimited protobuf field."""
    return varint(number << 3 | 2) + varint(len(data)) + data


def multipoint(points):
    """MoveTo command followed by zigzag-encoded steps from point to point."""
    out = bytearray(varint(len(points) << 3 | 1))
    steps(out, points, 0, 0)
    return bytes(out)


def polygon(rings):
    """Each outer ring (clockwise on screen) followed by its holes (the other way), without repeating the first point."""
    out, last = bytearray(), (0, 0)
    for ring in rings:
        out += b"\x09"  # MoveTo, once
        last = steps(out, ring[:1], *last)
        out += varint(len(ring) - 1 << 3 | 2)  # LineTo
        last = steps(out, ring[1:], *last)
        out += b"\x0f"  # ClosePath
    return bytes(out)


def steps(out, points, px, py):
    """Append the zigzag-encoded steps from (px, py) through the points; returns the last one."""
    for x, y in points:
        for step in (x - px, y - py):
            n = step << 1 if step >= 0 else (-step << 1) - 1
            while n > 127:
                out.append(n & 127 | 128)
                n >>= 7
            out.append(n)
        px, py = x, y
    return px, py


def encode(layer, features, extent, kind=POINT):
    """`features`: (properties, points) pairs, or (properties, rings) for POLYGON.
    Properties are strings or non-negative integers, points tile coordinates."""
    keys, values, body = {}, {}, bytearray()
    draw = polygon if kind == POLYGON else multipoint
    for properties, shape in features:
        tags = b"".join(varint(keys.setdefault(k, len(keys))) + varint(values.setdefault(v, len(values))) for k, v in properties.items())
        body += field(2, field(2, tags) + b"\x18" + varint(kind) + field(4, draw(shape)))
    if not body:
        return b""
    out = field(1, layer.encode()) + body
    out += b"".join(field(3, k.encode()) for k in keys)
    out += b"".join(field(4, field(1, v.encode()) if isinstance(v, str) else b"\x28" + varint(v)) for v in values)  # 0x28: uint_value
    return field(3, bytes(out) + b"\x28" + varint(extent) + b"\x78\x02")  # extent, version 2
