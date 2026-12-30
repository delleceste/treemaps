"""Minimal Mapbox Vector Tile writer: one layer of multipoints or of polygons. Several times faster than a general library.
And `points`, which reads the simplest tiles: one layer of single points.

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


def read_varint(data, i):
    n = shift = 0
    while True:
        n |= (data[i] & 127) << shift
        shift, i = shift + 7, i + 1
        if data[i - 1] < 128:
            return n, i


def read_fields(data):
    """(number, value) of each protobuf field; those of fixed length are left out."""
    i = 0
    while i < len(data):
        tag, i = read_varint(data, i)
        kind = tag & 7
        if kind == 0:
            value, i = read_varint(data, i)
        elif kind == 2:
            size, i = read_varint(data, i)
            value, i = data[i:i + size], i + size
        elif kind in (1, 5):
            i += 8 if kind == 1 else 4
            continue
        else:
            raise ValueError(f"unexpected protobuf wire type {kind}")
        yield tag >> 3, value


def read_varints(data):
    i = 0
    while i < len(data):
        n, i = read_varint(data, i)
        yield n


def points(data):
    """(x, y, properties) of every single point in a tile, x and y as fractions of the tile."""
    out = []
    for number, layer in read_fields(data):
        if number != 3:
            continue
        keys, values, features, extent = [], [], [], 4096
        for number, value in read_fields(layer):
            if number == 2:
                features.append(dict(read_fields(value)))
            elif number == 3:
                keys.append(value.decode())
            elif number == 4:
                kind, v = next(read_fields(value), (0, None))
                values.append(v.decode() if kind == 1 else (v >> 1) ^ -(v & 1) if kind == 6 else v)
            elif number == 5:
                extent = value
        for feature in features:
            tags, shape = list(read_varints(feature.get(2, b""))), list(read_varints(feature.get(4, b"")))
            if feature.get(3) == POINT and len(shape) == 3:
                x, y = ((n >> 1) ^ -(n & 1) for n in shape[1:])
                out.append((x / extent, y / extent, {keys[k]: values[v] for k, v in zip(tags[::2], tags[1::2])}))
    return out
