"""Download the open map data that scripts/make_surroundings.py makes blender/surroundings.npz from: about 1 GB, into FOLDER, which has to lie outside the repository.

uv run --no-project --with numpy --with scipy --with rasterio --with laspy --with pyproj python scripts/fetch_surroundings.py FOLDER

What is there already is not fetched again. The requests say nothing about who asks or why. Sources and licences: docs/PROVENANCE.md.
It asks for heights first, works out from them which land can be seen from the plot, and then fetches the coloured point cloud only for that land.
"""
import json
import math
import struct
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
AGENT = {"User-Agent": "terrain-check/1.0", "Accept": "*/*"}
E0, N0 = 425021.002, 6435682.001
WEST, SOUTH, SIDE = 423900, 6435300, 2500  # the square that is looked at closely
HEIGHTS = "https://hoydedata.no/arcgis/rest/services/{}/ImageServer/exportImage?"
CLOUD = "https://hoydedata.no/Potree_vol33/6641/e00ce522-c071-42ee-952e-f30d98ec3d12/data/r/"  # "Bilde Agder del3 2026", in pieces of an octree
CORNER, SPAN = (372737.78, 6428562.8, -242.32), 81933.6
MAP = "https://overpass-api.de/api/interpreter"


def get(url, data=None, wait=60):
    for tries in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=AGENT), timeout=wait) as answer:
                return answer.read()
        except OSError as error:
            if tries == 3:
                raise
            print("  again:", error)
            time.sleep(2 * tries + 1)


def heights(job):
    """One piece of a height model. A single project is only served at its own cell size."""
    service, project, x0, y0, x1, y1, cell, file = job
    if file.exists():
        return
    ask = {"f": "json", "bbox": f"{x0},{y0},{x1},{y1}", "bboxSR": 25832, "imageSR": 25832, "size": f"{round((x1 - x0) / cell)},{round((y1 - y0) / cell)}", "format": "tiff", "pixelType": "F32",
           "interpolation": "RSP_NearestNeighbor", "renderingRule": json.dumps({"rasterFunction": "None"})}
    if project:
        ask["mosaicRule"] = json.dumps({"mosaicMethod": "esriMosaicAttribute", "where": f"LAS_PROJECT_ID={project} AND CATEGORY=1"})
    file.write_bytes(get(json.loads(get(HEIGHTS.format(service) + urllib.parse.urlencode(ask)))["href"]))
    print(" ", file.name)


def piece(name):
    """Where a piece of the cloud lies: its lower corner and its size."""
    x, y, z, s = *CORNER, SPAN
    for c in map(int, name):
        s /= 2
        x, y, z = x + s * (c >> 2 & 1), y + s * (c >> 1 & 1), z + s * (c & 1)
    return x, y, z, s


def folder(name):
    return "".join(name[k : k + 5] + "/" for k in range(0, len(name) // 5 * 5, 5))


def listed(name, nodes):
    """Reads the list that begins at this piece: which pieces there are below it, five steps down, and how many points each has."""
    data, queue, k = get(CLOUD + folder(name) + f"r{name}.hrc"), [name], 0
    while queue and k * 5 < len(data):
        here = queue.pop(0)
        below, nodes[here] = struct.unpack_from("<BI", data, k * 5)
        k += 1
        if len(here) - len(name) < 5:
            queue += [here + str(c) for c in range(8) if below >> c & 1]


def sight(raw):
    """Which land can be seen from the plot, if nothing on the plot or on our headland were in the way: cells of 1 m in the square, and of 10 m out to 10 km.
    Rays go out from every place where somebody can stand, and a cell counts when it rises over all that lies before it."""
    import rasterio
    sys.path.insert(0, str(ROOT / "blender"))
    import new_cabin as nc
    import new_site as ns
    from scipy import ndimage as nd
    square = np.zeros((SIDE, SIDE), "f4")
    for i in range(5):
        for j in range(5):
            a = rasterio.open(raw / f"heights/s26-{i}{j}.tif").read(1)[::-1]
            square[j * 500 : j * 500 + 500, i * 500 : i * 500 + 500] = np.nanmax(np.where(np.abs(a) < 400, a, np.nan).reshape(500, 4, 500, 4), (1, 3))
    ground = national(raw)
    lab, _ = nd.label(ground == 0)
    size = np.bincount(lab.ravel())
    size[0] = 0
    sea = (size >= 500)[lab]
    top = np.where(sea, 0, np.where(np.isfinite(square), square, ground))
    y, x = np.mgrid[0:SIDE, 0:SIDE] + 0.5
    x, y = x + WEST - E0, y + SOUTH - N0
    islands, _ = nd.label(~sea)
    home = (islands == islands[int(N0 - SOUTH), int(E0 - WEST)]) & (np.hypot(x, y) < 260)
    top = np.where(home, np.minimum(top, ground), top)
    a = rasterio.open(raw / "heights/NHM_DOM_25832-10.tif").read(1)[::-1]
    far = np.where(np.isfinite(a) & (np.abs(a) < 2000), a, 0)
    # where people stand: the plot, the decks, both cabins and the jetty, with their eyes 1.62 m above it
    eyes, site = [], ns.site
    spots = lambda ring, step: np.array([(u, v) for u in np.arange(min(p[0] for p in ring), max(p[0] for p in ring), step) for v in np.arange(min(p[1] for p in ring), max(p[1] for p in ring), step) if ns.beside(u, v, [tuple(p[:2]) for p in ring]) == 0])
    plot = spots(ns.PARCEL, 3.0)
    level = ns.national(*plot.T) + ns.corrected(*plot.T)
    eyes += [(u, v, h + 1.62) for (u, v), h in zip(plot, level) if h > 0.3]
    own = lambda ring: [ns.world(*p) for p in ring]
    x0, t0, x1, t1 = ns.CABIN
    for ring, high in ((own(ns.DECK_RING), ns.FLOOR + ns.DECK), (own([(x0, t0), (x1, t0), (x1, t1), (x0, t1)]), ns.FLOOR), (own(ns.PLACE_DECK), ns.FLOOR + ns.UP), (site["upper_deck"], float(ns.P["DU"][2])), ([ns.P[k] for k in ("JE", "JW", "JSW", "JD", "J8", "J9", "J10", "JSE")], float(ns.P["J9"][2])),
                       (own([(-1.5, nc.LOFT["from"]), (1.5, nc.LOFT["from"]), (1.5, nc.LONG), (-1.5, nc.LONG)]), ns.FLOOR + nc.LOFT["floor"] - 0.67)):
        eyes += [(u, v, high + 1.62) for u, v in spots(ring, 2.0)]
    near, beyond = np.zeros((SIDE, SIDE), bool), np.zeros(far.shape, bool)
    way = np.radians(np.arange(0, 360, 0.2))
    steps = np.concatenate([np.arange(1.5, 300, 0.7), np.arange(300, 2600, 1.0), np.arange(2600, 9800, 8.0)]).astype("f4")

    def look(eye):
        u, v = eye[0] + np.outer(np.sin(way), steps), eye[1] + np.outer(np.cos(way), steps)
        i, j = np.floor(u + E0 - WEST).astype(int), np.floor(v + N0 - SOUTH).astype(int)
        inner = (i >= 0) & (i < SIDE) & (j >= 0) & (j < SIDE)
        p, q = np.clip(((u + E0 - 415000) / 10).astype(int), 0, far.shape[1] - 1), np.clip(((v + N0 - 6425700) / 10).astype(int), 0, far.shape[0] - 1)
        rise = (np.where(inner, top[np.clip(j, 0, SIDE - 1), np.clip(i, 0, SIDE - 1)], far[q, p]) - eye[2] - steps**2 / 14650000.0) / steps
        seen = rise >= np.maximum.accumulate(rise, 1)
        return j[seen & inner], i[seen & inner], q[seen & ~inner], p[seen & ~inner]

    with ThreadPoolExecutor(6) as pool:
        for j, i, q, p in pool.map(look, eyes):
            near[j, i], beyond[q, p] = True, True
    print(f"  seen from {len(eyes)} places: {(near & ~sea).sum()} m2 of land in the square")
    return near, beyond & (far > 0.5), sea


def national(raw):
    import rasterio
    out = np.zeros((4000, 4000), "f4")
    for i in range(2):
        for j in range(2):
            out[j * 2000 : j * 2000 + 2000, i * 2000 : i * 2000 + 2000] = rasterio.open(raw / f"heights/dtm1-{i}{j}.tif").read(1)[::-1]
    return np.nan_to_num(out[800 : 800 + SIDE, 400 : 400 + SIDE])


def cloud(raw, near, beyond, sea):
    """The pieces of the coloured cloud over the land that is seen: 35 cm between the points out to 800 m and 70 cm further off, 3 m over the rest of the square, and 20 m out to 14 km."""
    from scipy import ndimage as nd
    nodes, want = {}, set()
    close = nd.binary_dilation(near & ~sea, iterations=10)
    y, x = np.nonzero(close)
    off = np.hypot(x + WEST - E0, y + SOUTH - N0)
    need = {level: np.zeros((SIDE, SIDE), bool) for level in (10, 11)}
    for level, far in ((11, 800), (10, 1e9)):
        need[level][y[off < far], x[off < far]] = True
    gap = np.argwhere(beyond) * 10 + (6425700 + 5, 415000 + 5)

    def reach(name):
        x, y, _, s = piece(name)
        return math.hypot(max(x - E0, 0, E0 - x - s), max(y - N0, 0, N0 - y - s))

    def wanted(name):
        x, y, z, s = piece(name)
        level = len(name)
        if z > 300 or z + s < -3 or level > 11:
            return False
        if level <= 5:
            return reach(name) < 14000
        if level <= 7 and ((gap[:, 1] > x) & (gap[:, 1] < x + s) & (gap[:, 0] > y) & (gap[:, 0] < y + s)).any():
            return True
        if level <= 8:
            return reach(name) < 1900
        a, b, c, d = (int(np.clip(v, 0, SIDE)) for v in (x - WEST, y - SOUTH, x + s - WEST + 1, y + s - SOUTH + 1))
        return bool(need[max(level, 10)][b:d, a:c].any())

    for level in (0, 5, 10):
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda n: listed(n, nodes), [""] if not level else [n for n in list(nodes) if len(n) == level and wanted(n)]))
    want = [n for n in nodes if len(n) >= 2 and nodes[n] and wanted(n)]
    for name in ("n", "ring"):
        (raw / "cloud" / name).mkdir(parents=True, exist_ok=True)

    def fetch(name):
        for where in (["ring"] if len(name) < 6 or reach(name) > 1900 else ["n"]):
            file = raw / "cloud" / where / f"r{name}.laz"
            if not file.exists():
                file.write_bytes(get(CLOUD + folder(name) + f"r{name}.laz"))

    with ThreadPoolExecutor(5) as pool:
        list(pool.map(fetch, want))
    print(f"  {len(want)} pieces of the cloud, {sum(nodes[n] for n in want) / 1e6:.1f} million points")


if __name__ == "__main__":
    raw = Path(sys.argv[1]).resolve()
    assert ROOT not in raw.parents, "the raw data does not belong in the repository"
    (raw / "heights").mkdir(parents=True, exist_ok=True)
    tile = lambda i, j: (WEST + 500 * i, SOUTH + 500 * j, WEST + 500 * i + 500, SOUTH + 500 * j + 500)
    every = [(i, j) for i in range(5) for j in range(5)]
    jobs = [("DOM", 6641, *tile(i, j), 0.25, raw / f"heights/s26-{i}{j}.tif") for i, j in every]  # the surface of 2026
    jobs += [("NHM_DTM_25832", None, 423500 + 2000 * i, 6434500 + 2000 * j, 425500 + 2000 * i, 6436500 + 2000 * j, 1, raw / f"heights/dtm1-{i}{j}.tif") for i in range(2) for j in range(2)]  # the national ground
    jobs += [("NHM_DOM_25832", None, 415000, 6425700, 435000, 6445700, 10, raw / "heights/NHM_DOM_25832-10.tif"), ("NHM_DOM_25832", None, 390000, 6405000, 470000, 6475000, 50, raw / "heights/far50.tif")]
    print("heights")
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(heights, jobs))
    if not (raw / "osm.json").exists():
        print("outlines")
        box = "58.040,7.685,58.078,7.785"
        kinds = "".join(f'{what}["{key}"]({box});' for what, key in (("way", "building"), ("relation", "building"), ("way", "highway"), ("way", "natural"), ("way", "man_made"), ("way", "landuse")))
        (raw / "osm.json").write_bytes(get(MAP, urllib.parse.urlencode({"data": f"[out:json][timeout:60];({kinds});out body geom;"}).encode(), 90))
    print("what can be seen")
    near, beyond, sea = sight(raw)
    (raw / "made").mkdir(exist_ok=True)
    np.save(raw / "made/seen.npy", near)
    np.save(raw / "made/national.npy", national(raw))
    # older surfaces, for the heights of broadleaf trees, which were bare in 2026: only where land is seen
    some = [(i, j) for i, j in every if (near & ~sea)[j * 500 : j * 500 + 500, i * 500 : i * 500 + 500].sum() > 250]
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(heights, [("DOM", 6115, *tile(i, j), 0.25, raw / f"heights/s23-{i}{j}.tif") for i, j in some] + [("DOM", 30, *tile(i, j), 0.5, raw / f"heights/l13-{i}{j}.tif") for i, j in some]))
    print("the cloud")
    cloud(raw, near, beyond, sea)
