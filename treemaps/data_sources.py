"""The list of everything downloaded for Treemaps, docs/DATA_SOURCES.md, which is in git while the files are not.

Run:  python -m treemaps.data_sources             write the list again, after adding a source or downloading files anew
      python -m treemaps.data_sources --fetch     download what is missing from data/, then say which files differ from the list
      python -m treemaps.data_sources --fetch finland quebec     only these; "base" and "gbif" are the files that are no forest maps
"""

import argparse
import hashlib
import re
import time
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .build_data import DATA, SOURCES as BASE, fetch
from .import_woods import MAPS
from .woods_sources import SOURCES

DOCS = Path(__file__).resolve().parent.parent / "docs"
LIST = DOCS / "DATA_SOURCES.md"
GBIF = "https://api.gbif.org/v1/occurrence/download/request/{}.zip"
# The download that each query gave. Those without one have not been submitted yet.
EXPORTS = {"europe": ("0026188-261214114630708", "10.15468/dl.cmz233", "2027-06-30"), "cn": ("0026638-261214114630708", "10.15468/dl.4uekpe", "2027-06-30"),
           "europe-more": ("0030116-261214114630708", "10.15468/dl.wrzmyr", "2027-07-01"),
           "ca": ("0030153-261214114630708", "10.15468/dl.89jp9f", "2027-07-01"),
           "ru": ("0030156-261214114630708", "10.15468/dl.tv2tg3", "2027-07-01"),
           "tr": ("0030118-261214114630708", "10.15468/dl.a64v2q", "2027-07-01"), "us": ("0030038-261214114630708", "10.15468/dl.sp63r2", "2027-07-01")}
HEAD = """# Where the data came from

Everything needed to get the data again. The files themselves are too large for git: they are in `data/`, which git ignores.
This list is written by `python -m treemaps.data_sources`: do not edit it by hand.

**To free space**, delete `data/maps/` (about 50 GB) and `data/gbif-exports/` whenever you like: the app does not use them, only the databases made from
them. Keep `data/*.sqlite`. The importers download what they need again by themselves, or get it beforehand:

```sh
python -m treemaps.data_sources --fetch    # downloads what is missing, then compares the files with this list
python -m treemaps.data_sources --fetch finland quebec      # only the files of these maps
python -m treemaps.build_data              # data/trees.sqlite
python -m treemaps.import_gbif KEY         # data/records.sqlite and data/wide.sqlite, once for each GBIF download below
python -m treemaps.import_woods            # data/woods.sqlite, about two hours
```

Publishers update their files, some every week, and may move them. Then the checksum differs from the one here, and the page of the source
says where to look. The checksum is SHA-256; for a zip, that of the list of its files, as some servers pack it anew each time. "Got on" is the date of our copy.
"""


def files():
    """[(section, URL, path)] of all files that can be downloaded without a login."""
    found = [("base", url, DATA / name) for name, url in BASE.items()]
    found += [("gbif", GBIF.format(export[0]), DATA / "gbif-exports" / f"{export[0]}.zip") for export in EXPORTS.values() if export]
    for key, source in SOURCES.items():
        if not source.by_hand:
            found += [(key, url, MAPS / name) for url, name in [*source.files, *([source.join[1:3]] if source.join else [])]]
    return found


def checksum(path):
    """Of a zip, that of the list of its files, each with its size and CRC: some servers pack one anew at each request, with
    another date, which .dbf tables have in their first bytes too."""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            crc = lambda f: zlib.crc32(archive.read(f)[4:]) if f.filename.lower().endswith(".dbf") else f.CRC
            return hashlib.sha256("\n".join(sorted(f"{crc(f):08x} {f.file_size} {f.filename}" for f in archive.infolist())).encode()).hexdigest()
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def described(item, before):
    """One row of a table: file, size, date, checksum, URL. Of a file deleted since, what the list had `before`."""
    _, url, path = item
    if not path.exists():
        size, day, digest = before.get(path.name, ("", "not yet", ""))
        return f"| `{path.name}` | {size} | {day} | {f'`{digest}`' if digest else ''} | <{url}> |"
    about = path.stat()
    return f"| `{path.name}` | {about.st_size} | {time.strftime('%Y-%m-%d', time.localtime(about.st_mtime))} | `{checksum(path)}` | <{url}> |"


def sql(text):
    return ["", "```sql", text.strip("\n"), "```"]


def written():
    todo, before = files(), listed()
    with ThreadPoolExecutor(8) as pool:
        rows = list(pool.map(lambda item: described(item, before), todo))
    table = lambda section: ["", "| File | Bytes | Got on | Checksum | URL |", "|---|---|---|---|---|", *(row for (s, *_), row in zip(todo, rows) if s == section)]
    out = [HEAD, "## Names, native ranges and forest inventories", "", "In `data/`, for `build_data`: EU-Forest, and Kew's World Checklist of Vascular Plants.", *table("base"),
           "", "## Observations: GBIF", "",
           "In `data/gbif-exports/`, for `import_gbif`. GBIF deletes a download after some months. To make a new one, log in at",
           "<https://www.gbif.org/occurrence/download/sql> and submit the query, then use the key in GBIF's email here and in `treemaps/data_sources.py`.", *table("gbif")]
    for name, export in EXPORTS.items():
        out += ["", f"### `gbif-export/{name}.sql`", "",
                f"Download key `{export[0]}`, <https://doi.org/{export[1]}>. GBIF keeps the file until {export[2]}." if export else "Not submitted yet.",
                *sql((DOCS / "gbif-export" / f"{name}.sql").read_text())]
    out += ["", "## Forest maps", "", "In `data/maps/`, for `import_woods`. A query here is not sent anywhere: it picks the rows from the downloaded file."]
    for key, source in SOURCES.items():
        out += ["", f"### {source.region}: `{key}`", "", f"{source.credit}  ", f"<{source.page}>"]
        if source.by_hand:
            out += ["", "**Not loaded yet**: the files need a login. Download them by hand from that page: " + ", ".join(f"`{name}`" for _, name in source.files) + "."]
        else:
            out += table(key)
        for query in (source.query, source.sql):
            if query:
                out += sql(query)
    return "\n".join(out) + "\n"


def listed():
    """{file: (bytes, date, checksum)} as in the list."""
    text = LIST.read_text() if LIST.exists() else ""
    return {name: about for name, *about in re.findall(r"^\| `([^`]+)` \| (\d+) \| ([^|]+) \| `(\w+)` \|", text, re.M)}


def get(items):
    """Download the missing files of one source, in turn so as not to press its server. Returns what went wrong."""
    failed = []
    for _, url, path in items:
        path.parent.mkdir(parents=True, exist_ok=True)
        for left in (2, 1, 0):
            try:
                fetch(url, path)
                break
            except OSError as error:
                if not left:
                    failed.append(f"could not get {path.name}: {error}, {url}")
    return failed


def fetch_missing(sections):
    todo = [item for item in files() if not sections or item[0] in sections]
    groups = [[item for item in todo if item[0] == section] for section in dict.fromkeys(section for section, *_ in todo)]
    with ThreadPoolExecutor(4) as pool:
        failed = [line for lines in pool.map(get, groups) for line in lines]
    before, here = listed(), [path for *_, path in todo if path.exists()]
    with ThreadPoolExecutor(8) as pool:
        now = dict(zip((path.name for path in here), pool.map(checksum, here)))
    other = [name for name, digest in now.items() if before.get(name, [""])[-1] != digest]
    print(f"{len(now) - len(other)} files are as in the list.")
    for name in other:
        print("not as in the list, so probably a newer version:", name)
    print(*failed, sep="\n")
    return not failed


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    names = ["base", "gbif", *(name for name, source in SOURCES.items() if not source.by_hand)]
    parser.add_argument("--fetch", nargs="*", metavar="source", help=f"all, or some of: {', '.join(names)}")
    sections = parser.parse_args().fetch
    if sections is not None:
        if wrong := [name for name in sections if name not in names]:
            parser.error(f"unknown source: {', '.join(wrong)}")
        raise SystemExit(not fetch_missing(sections))
    LIST.write_text(written())
    print("wrote", LIST)


if __name__ == "__main__":
    main()
