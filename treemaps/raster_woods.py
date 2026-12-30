"""Turn a classified raster, such as a map of the main trees made from satellite images, into outlines that import_woods reads like any other map.

Needs GDAL's command-line tools (tested with 3.13). Single pixels of such maps are often wrong, so each larger cell takes the commonest class of its
pixels, and patches too small to be a wood go to the neighbour they touch most: a copse to the fields around it, a clearing to its wood.
"""

import os
import subprocess
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory


@dataclass(frozen=True)
class Raster:
    classes: dict           # {value: class of wood, from 1 up}; other values are no wood
    member: str = ""        # the raster inside the file, if that is a zip
    cell: int = 30          # metres
    hectares: float = 0.5   # of the smallest patch
    without: str = ""       # condition for the areas of the source's second file, a shapefile in a zip, that other maps cover


def run(*command):
    done = subprocess.run([str(c) for c in command], capture_output=True, text=True, env=os.environ | {"GDAL_CACHEMAX": "800"})   # MB
    if done.returncode:
        raise RuntimeError(f"{command[0]} failed: {done.stderr.strip()[-500:]}")


@contextmanager
def outlines(paths, raster):
    """A GeoPackage with the outline and the `class` of each wood, which is deleted after use."""
    path = f"/vsizip/{Path(paths[0]).resolve()}/{raster.member}" if raster.member else paths[0]
    small = ("--co", "COMPRESS=ZSTD", "--co", "TILED=YES")
    with TemporaryDirectory(dir=Path(paths[0]).parent) as folder:
        classes, cells, sieved, woods = (Path(folder) / name for name in ("classes.tif", "cells.tif", "sieved.tif", "woods.gpkg"))
        mapping = ";".join([f"{value}={number}" for value, number in raster.classes.items()] + ["DEFAULT=0"])   # 0 is what is no wood
        run("gdal", "raster", "pipeline", "-q", "read", path, "!", "edit", "--nodata", "none", "!", "reclassify", "-m", mapping, "--ot", "Byte", "!",
            "write", *small, classes)
        # "none": what is no wood counts too, or every cell with a single wooded pixel would become a wood.
        run("gdalwarp", "-q", "-srcnodata", "none", "-tap", "-tr", raster.cell, raster.cell, "-r", "mode", "-co", "COMPRESS=ZSTD", "-co", "TILED=YES", classes, cells)
        classes.unlink()
        if raster.without:
            run("gdal_rasterize", "-q", "-burn", 0, "-where", raster.without, f"/vsizip/{Path(paths[1]).resolve()}", cells)
        run("gdal", "raster", "sieve", "-q", "-s", round(raster.hectares * 1e4 / raster.cell**2), *small, cells, sieved)
        run("gdal", "raster", "edit", "-q", "--nodata", 0, sieved)   # not to be outlined
        run("gdal", "raster", "polygonize", "-q", "--attribute-name", "class", "--output-layer", "woods", sieved, woods)
        yield woods
