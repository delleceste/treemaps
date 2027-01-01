"""How many requests one visitor of a public server may make, so that nobody can take it all, or use up GBIF's and Pl@ntNet's goodwill.

Each visitor has an allowance of each kind that fills up again with time. Addresses are kept in memory only, and forgotten once their allowance is full again.
"""

import asyncio
import ipaddress
import json
import math
import re
import time

# kind: (paths, requests at once, requests per minute after that). The first kind that fits counts.
# Generous, because a mobile network or a school can put many people behind one address.
KINDS = {
    "photos": (re.compile(r"/api/v1/identify$"), 10, 0.5),
    "areas": (re.compile(r"/api/v1/area$"), 5, 0.2),   # an area to use without signal: seconds of work
    # A second of work each, or a question to GBIF.
    "slow": (re.compile(r"/api/v1/(view|densest|pictures|near|tree|walk|guide-pairs|similar|genera/[^/]+/(species|relatives))$"), 120, 40),
    "other": (re.compile(r"/api/"), 3000, 1200),
}
MOST_VISITORS = 100_000   # remembered at a time

# Pl@ntNet gives the whole server 500 identifications a day, so everybody gets a share. The browser keeps to the first number, which is for a person;
# the server holds an address to the second, as several people can share one.
PHOTOS_A_DAY = 5
PHOTOS_A_DAY_PER_ADDRESS = 20


def who(address):
    """One visitor: an IPv4 address or an IPv6 network, as a house gets 2**64 addresses or more."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    if ip.version == 6 and ip.ipv4_mapped:
        return str(ip.ipv4_mapped)
    return str(ip) if ip.version == 4 else str(ipaddress.ip_network((ip, 64), strict=False))


class Visitors:
    def __init__(self, kinds=KINDS, clock=time.monotonic, today=lambda: int(time.time() // 86400)):
        self.kinds, self.clock, self.today = kinds, clock, today   # days begin at midnight UTC, as Pl@ntNet's do
        self.day, self.identified = today(), {}   # visitor: photo identifications on that day
        self.left = {}   # (visitor, kind): (requests left, when that was)
        self.swept = clock()

    def wait(self, address, path):
        """Counts a request. Seconds to wait if it is one too many, else 0."""
        kind = next((k for k, (paths, *_) in self.kinds.items() if paths.match(path)), None)
        if kind is None:
            return 0
        now, (_, most, per_minute) = self.clock(), self.kinds[kind]
        if now - self.swept > 60 or len(self.left) >= MOST_VISITORS:
            self.sweep(now)
        key = who(address), kind
        left, since = self.left.get(key, (most, now))
        left = min(most, left + (now - since) * per_minute / 60)
        if left < 1:
            self.left[key] = left, now
            return math.ceil((1 - left) * 60 / per_minute)
        self.left[key] = left - 1, now
        return 0

    def may_identify(self, address):
        """Counts a photo identification. False if the visitor has had today's share."""
        self.new_day()
        visitor = who(address)
        if self.identified.get(visitor, 0) >= PHOTOS_A_DAY_PER_ADDRESS:
            return False
        self.identified[visitor] = self.identified.get(visitor, 0) + 1
        return True

    def new_day(self):
        if self.day != self.today():
            self.day, self.identified = self.today(), {}

    async def forget(self):
        """Sweeps every few minutes, also when nobody comes: the privacy notice promises that addresses go within an hour,
        and those that had photos identified after midnight."""
        while True:
            await asyncio.sleep(300)
            self.sweep(self.clock())
            self.new_day()

    def sweep(self, now):
        """Forgets those whose allowance is full again, and everybody if there are still too many."""
        self.swept = now
        self.left = {key: (left, since) for key, (left, since) in self.left.items()
                     if left + (now - since) * self.kinds[key[1]][2] / 60 < self.kinds[key[1]][1]}
        if len(self.left) >= MOST_VISITORS:
            self.left = {}


class Limit:
    """Middleware that answers 429 to one request too many, while `on()` is true. The app keeps the count in `state.visitors`."""

    def __init__(self, app, on):
        self.app, self.on = app, on

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and self.on():
            # The address is the visitor's own behind a proxy too: uvicorn takes it from the proxy's header, if the proxy is on the same computer.
            wait = scope["app"].state.visitors.wait((scope.get("client") or ("unknown",))[0], scope["path"])
            if wait:
                body = json.dumps({"detail": f"Too many requests. Try again in {wait} seconds."}).encode()
                await send({"type": "http.response.start", "status": 429, "headers": [
                    (b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()), (b"retry-after", str(wait).encode())]})
                return await send({"type": "http.response.body", "body": body})
        await self.app(scope, receive, send)
