"""Minimal Mapbox Vector Tile writer: one layer of multipoints. Several times faster than a general library.

Format: https://github.com/mapbox/vector-tile-spec/tree/master/2.1
"""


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
    px = py = 0
    for x, y in points:
        for step in (x - px, y - py):
            n = step << 1 if step >= 0 else (-step << 1) - 1
            while n > 127:
                out.append(n & 127 | 128)
                n >>= 7
            out.append(n)
        px, py = x, y
    return bytes(out)


def encode(layer, features, extent):
    """`features`: (properties, points) pairs. Properties are strings or non-negative integers, points tile coordinates."""
    keys, values, body = {}, {}, bytearray()
    for properties, points in features:
        tags = b"".join(varint(keys.setdefault(k, len(keys))) + varint(values.setdefault(v, len(values))) for k, v in properties.items())
        body += field(2, field(2, tags) + b"\x18\x01" + field(4, multipoint(points)))  # 0x18 0x01: type POINT
    if not body:
        return b""
    out = field(1, layer.encode()) + body
    out += b"".join(field(3, k.encode()) for k in keys)
    out += b"".join(field(4, field(1, v.encode()) if isinstance(v, str) else b"\x28" + varint(v)) for v in values)  # 0x28: uint_value
    return field(3, bytes(out) + b"\x28" + varint(extent) + b"\x78\x02")  # extent, version 2
