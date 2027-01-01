"""Make blender/surroundings.npz: the land, the trees and the houses round the bay, as far as they can be seen from the plot.

uv run --no-project --with numpy --with scipy --with rasterio --with "laspy[lazrs]" --with pyproj --with pillow --with scikit-image \
  python scripts/make_surroundings.py FOLDER land houses lie trees ring write

FOLDER keeps what scripts/fetch_surroundings.py has downloaded (about 0.7 GB, not in the repository), and what one step makes for the next.
Sources: ground and surfaces (c) Kartverket, CC BY 4.0; outlines (c) OpenStreetMap contributors, ODbL. See docs/PROVENANCE.md.

Metres east and north of the address point, heights in NN2000. Grids have their first row in the south.
"""
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy import ndimage as nd

ROOT = Path(__file__).resolve().parents[1]
E0, N0 = 425021.002, 6435682.001  # the address point, EPSG:25832
WEST, SOUTH, SIDE = 423900.0, 6435300.0, 2500  # the square that is looked at closely
X0, Y0 = WEST - E0, SOUTH - N0
CELL = 0.5
N = round(SIDE / CELL)
LIFT = 0.11  # the survey of 2026 lies so much too low here, measured at a stone in the lawn that three photos show, and about as much at roofs and decks
BEND = 14650000.0  # how much the far land sinks below the level of the sea: distance squared through this, with the bending of light

# Of the colours of the 2026 cloud, in linear light. The air between the plane and the ground adds a blue veil, measured over deep water and in the darkest shadows.
# The rest is turned so that asphalt and roofing felt are grey, and set so that sunlit rock is as light as in the rest of the model.
VEIL, GAINS = np.array([0.015, 0.036, 0.048]), 1.35 * np.array([1.08, 1.00, 1.20])


def linear(c):
    c = c.astype("f4") / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def true_colour(c):
    """What share of the light a surface throws back, in red, green and blue, from the colours of the cloud."""
    return np.maximum(linear(c) - VEIL, 0.002) * GAINS


# Across the bay a new house has taken the place of the yellow cabin that the photos of 2024 show. The model has the yellow one: in here, x0, y0, x1, y1, the ground and the shore are
# those of the laser, from before the new house, and the trees those of 2023. surroundings.py builds the cabin itself.
BEFORE = (23.0, 176.0, 54.0, 225.0)
YELLOW = (936841183, 936840525, 936840502)  # its parts on the map
ROOFS = [(39.9, 205.6, 48.6, 214.2), (32.6, 214.3, 43.7, 219.2)]  # where its two roofs lie in the surface of 2023


def before(cell):
    """The part of a grid that is made as it was before the new house."""
    return np.s_[round((BEFORE[1] - Y0) / cell) : round((BEFORE[3] - Y0) / cell), round((BEFORE[0] - X0) / cell) : round((BEFORE[2] - X0) / cell)]


class Work:
    def __init__(self, folder):
        self.raw, self.made = Path(folder), Path(folder) / "made"
        self.made.mkdir(exist_ok=True)

    def tiles(self, name, cell):
        """Tiles of 500 m side by side; what is missing or odd is NaN."""
        import rasterio
        n = round(500 / cell)
        out = np.full((5 * n, 5 * n), np.nan, "f4")
        for i in range(5):
            for j in range(5):
                file = self.raw / "heights" / f"{name}-{i}{j}.tif"
                if file.exists():
                    a = rasterio.open(file).read(1)[::-1]
                    out[j * n : (j + 1) * n, i * n : (i + 1) * n] = np.where(np.abs(a) < 400, a, np.nan)
        return out

    def save(self, **arrays):
        for name, a in arrays.items():
            np.save(self.made / f"{name}.npy", a)

    def __getattr__(self, name):
        return np.load(self.made / f"{name}.npy")

    def cloud(self):
        """All points of the 2026 cloud that were fetched: places from the corner of the square, and colours."""
        import laspy
        if not (self.made / "points.npy").exists():
            p, c = [], []
            for file in sorted((self.raw / "cloud/n").glob("*.laz")):
                las = laspy.read(file)
                at = np.column_stack([las.x - WEST, las.y - SOUTH, las.z]).astype("f4")
                ok = (at[:, :2] > 0).all(1) & (at[:, :2] < SIDE).all(1) & (at[:, 2] > -3) & (at[:, 2] < 200)
                p.append(at[ok])
                c.append((np.stack([las.red, las.green, las.blue], -1) >> 8).astype("u1")[ok])
            self.save(points=np.concatenate(p), colours=np.concatenate(c))
        return self.points, self.colours


def doubled(a):
    """A grid of 1 m cells at 50 cm, straight lines between the old middles."""
    c = np.clip((np.arange(2 * len(a)) + 0.5) / 2 - 0.5, 0, len(a) - 1)
    k = np.minimum(c.astype(int), len(a) - 2)
    u = (c - k).astype("f4")
    a = a[k] * (1 - u)[:, None] + a[k + 1] * u[:, None]
    return a[:, k] * (1 - u) + a[:, k + 1] * u


def big(mask, least):
    """The parts of a mask that hold together and have at least so many cells."""
    lab, _ = nd.label(mask)
    size = np.bincount(lab.ravel())
    size[0] = 0
    return (size >= least)[lab]


def blur(a, weight, size):
    """The mean of `a` over where `weight` is, spread `size` cells far."""
    w = nd.gaussian_filter(weight.astype("f4"), size)
    flat = a if a.ndim == 3 else a[..., None]
    out = np.stack([nd.gaussian_filter(np.where(weight > 0, flat[..., k] * weight, 0).astype("f4"), size) for k in range(flat.shape[-1])], -1) / np.maximum(w, 1e-6)[..., None]
    return (out if a.ndim == 3 else out[..., 0]), w


def seen_colours(work):
    """The colour of whatever lies on top, at 50 cm, and where there were points for it."""
    p, c = work.cloud()
    i, j = (p[:, 0] / CELL).astype(int), (p[:, 1] / CELL).astype(int)
    order = np.argsort(p[:, 2], kind="stable")
    top = np.full((N, N), -1, "i8")
    top[j[order], i[order]] = order
    there = top >= 0
    near = nd.distance_transform_edt(~there, return_distances=False, return_indices=True)
    return c[top[near[0], near[1]]], there


def land(work):
    """What is water, how high the ground is, and what lies on it."""
    started = time.time()
    national = doubled(work.national)  # 1 m, from laser: the ground under the trees too
    surface = work.tiles("s26", 0.25) + LIFT
    with np.errstate(all="ignore"):
        cells = surface.reshape(N, 2, N, 2)
        top, mid = np.nanmax(cells, (1, 3)), np.nanmean(cells, (1, 3))
    raw, there = seen_colours(work)
    colour = true_colour(raw)
    light = colour @ np.array([0.2126, 0.7152, 0.0722], "f4")
    # the sea: where the national ground has it, but along the shore whatever is dark and blue
    sea = big(np.repeat(np.repeat(work.national == 0, 2, 0), 2, 1), 2000)
    shore = nd.binary_dilation(sea, iterations=6) & nd.binary_dilation(~sea, iterations=6)
    soft = nd.gaussian_filter(light, 0.7)
    bluish = nd.gaussian_filter(colour[..., 2] - colour[..., 0], 0.7) > -0.004
    water = np.where(shore & there, np.where(sea, soft < 0.11, (soft < 0.045) & bluish), sea)  # rock under clear water is seen too, but darker
    water = big(water, 400)
    water = ~big(~water, 8)
    off = np.where(np.isfinite(mid), mid - national, 99)
    # bare ground: light, without the green of plants, and the surface of 2026 lies close to the ground of the laser
    green = (2 * colour[..., 1] - colour[..., 0] - colour[..., 2]) / colour.sum(-1)
    slope = np.hypot(*np.gradient(nd.gaussian_filter(national, 1), CELL))
    rock = (light > 0.10) & (green < 0.10) & (np.abs(off) < 0.8 + 0.9 * slope) & ~water & (top - mid < 0.7)
    low = (np.abs(off) < 0.45 + 0.35 * slope) & ~water
    rock = nd.median_filter(rock, 3)
    bare = big(rock | (low & (light > 0.07)), 12)
    cut, laser = islet_ground(work)
    over = mid[cut] - laser
    steep = np.hypot(*np.gradient(nd.gaussian_filter(laser, 0.7), CELL))
    bare[cut] = nd.binary_opening((np.abs(over) < 0.30 + 0.30 * steep) & (light[cut] > 0.09) & (green[cut] < 0.085)) & (laser > 0.05)
    water[cut] = ~big(laser > 0.03, 12)
    near, sure = blur(np.clip(off, -2.5, 2.5), (bare & np.isfinite(mid)).astype("f4"), 1.0)
    ground = national + near * np.clip(sure * 1.6 - 0.15, 0, 1)
    fine = nd.median_filter(np.where(bare, mid, ground), 3)
    ground = np.where(bare & (nd.minimum_filter(bare, 3) > 0), fine, ground)
    ground[cut] = laser
    old = before(CELL)
    ground[old], water[old] = national[old], sea[old]
    work.save(surface=surface, water=water, ground=ground.astype("f4"), top26=top, mid26=mid, hues=raw, there=there, bare=bare, rock=rock)
    print(f"land {time.time() - started:.0f} s: water {water.mean():.3f} of the square, bare ground {bare.sum() / 4:.0f} m2, of which rock {rock.sum() / 4:.0f}; "
          f"on bare ground 2026 is {np.median(off[bare]):+.2f} m off the national ground, and 90 % of it within {np.quantile(np.abs(off[bare]), 0.9):.2f}")


ISLETS = (-46.0, 44.0, 34.0, 88.0)  # x0, y0, x1, y1, round both islets in front of the plot


def islet_ground(work):
    """The ground of the islets under their bushes, on the 50 cm grid: from the laser that build_scene.py uses for the plot, which has twice the points of the national ground. Both agree with the outline of the rock in the photo over the bay; the survey of 2026 saw the tops of the bushes."""
    sys.path.insert(0, str(ROOT / "blender"))
    import new_site
    a, b, c, d = ISLETS
    cut = np.s_[round((b - Y0) * 2) : round((d - Y0) * 2), round((a - X0) * 2) : round((c - X0) * 2)]
    x, y = np.meshgrid((np.arange(cut[1].start, cut[1].stop) + 0.5) * CELL + X0, (np.arange(cut[0].start, cut[0].stop) + 0.5) * CELL + Y0)
    return cut, new_site.national(x, y)


def _bare_dome(x, y):
    """The front and the top of the dome at the south-east end of the larger islet. The photo over the bay shows bare rock there; the survey from above has it higher than the laser where it is steep, as if something grew on it."""
    way, far = np.degrees(np.arctan2(x + 8.72, y - 12.05)), np.hypot(x + 8.72, y - 12.05)  # from where the photo was taken
    return (way > 24.3) & (way < 33.0) & (far > 42) & (far < 57.5)


PLOT = 130.0  # out to here the model has ground of its own, see build_scene.py


def zone(work):
    """What is looked at closely, as cells of 1 m: all land that can be seen from the plot if nothing on our headland were in the way, and a little round it; and the ground that the model has already."""
    seen = work.seen
    y, x = np.mgrid[0:SIDE, 0:SIDE] + 0.5
    x, y = x + X0, y + Y0
    dry = ~(work.water.reshape(SIDE, 2, SIDE, 2).mean((1, 3)) > 0.5)
    box = (x > -127) & (x < 110.5) & (y > -108) & (y < 130.5)
    seen = big(nd.binary_closing(nd.binary_dilation(seen & dry, iterations=10), iterations=4), 300) & ~box
    return seen, box, x, y


EDGE = 30  # cells of the next tiles that are looked at too, so that no crown is cut in two


def trees_in(job):
    """The trees of one tile of 500 m."""
    from skimage.segmentation import watershed
    folder, i, j = job
    work, n = Work(folder), 1000
    r0, r1, c0, c1 = (int(np.clip(v, 0, N)) for v in (j * n - EDGE, (j + 1) * n + EDGE, i * n - EDGE, (i + 1) * n + EDGE))
    cut = lambda name: np.load(work.made / f"{name}.npy", mmap_mode="r")[r0:r1, c0:c1]
    want, ground, water, colour = np.array(cut("want")), np.array(cut("ground")), np.array(cut("water")), true_colour(np.array(cut("hues")))
    high = {year: np.where(np.isfinite(h) & ~water & want, np.clip(h, 0, 32), 0).astype("f4") for year, h in ((2026, cut("top26") - ground), (2023, cut("top23") - ground), (2013, cut("top13") - ground))}
    # Broadleaf trees were bare when the 2026 photos were taken, and often only their trunks or the ground were found. Where something still stands, the older heights count as well.
    still = nd.maximum_filter(np.maximum(high[2026], high[2023]), 7) > np.maximum(1.5, 0.35 * high[2013])
    green = (2 * colour[..., 1] - colour[..., 0] - colour[..., 2]) / colour.sum(-1)
    naked = nd.gaussian_filter(green, 2) < 0.05
    high[2023] = np.minimum(high[2023], np.where(np.isfinite(cut("top13")), 1.3 * np.maximum(high[2026], high[2013]) + 2, 40))  # over the water by the shore one survey alone can be far off
    tall = np.maximum(high[2026], np.where(naked | (high[2026] > 2), high[2023], 0))
    tall = np.maximum(tall, np.where(still & naked, high[2013], 0))
    tall = np.where(nd.binary_opening(tall > 0.7), tall, 0)
    rows, columns = np.mgrid[r0:r1, c0:c1]
    old, (down, along) = np.zeros(tall.shape, bool), before(CELL)
    old[(rows >= down.start) & (rows < down.stop) & (columns >= along.start) & (columns < along.stop)] = True
    tall = np.where(old, np.where(nd.binary_opening(high[2023] > 0.7), high[2023], 0), tall)
    if (work.made / "houses_mask.npy").exists():
        tall[cut("houses_mask")] = 0
    soft = nd.gaussian_filter(tall, 0.9)
    peak = np.zeros(soft.shape, bool)
    for low, top, r in ((0.8, 3, 2), (3, 7, 3), (7, 12, 4), (12, 40, 5)):  # half the width of the window, in half metres: the taller a tree, the further off is the next
        reach = np.hypot(*np.mgrid[-r : r + 1, -r : r + 1]) <= r + 0.3
        peak |= (soft == nd.maximum_filter(soft, footprint=reach)) & (soft >= low) & (soft < top)
    marks, count = nd.label(peak & want)
    if not count:
        return np.zeros((0, 9), "f4")
    lab, number = watershed(-soft, marks, mask=(tall > 0.6) & want), np.arange(1, count + 1)
    spots = np.array(nd.center_of_mass(peak, marks, number))
    area, height = nd.sum_labels(np.ones_like(soft), lab, number) * CELL**2, nd.maximum(tall, lab, number)
    crown = np.where((tall > 0.6 * np.concatenate([[99], height])[lab]) & (lab > 0), lab, 0)
    tone = np.stack([nd.mean(colour[..., k], crown, number) for k in range(3)], -1)
    leaf = nd.mean(green, crown, number)
    y, x = spots.T
    lower = nd.minimum_filter(ground, 3)  # on a steep place a trunk reaches down to the lower side
    low = lower[np.clip(y.round().astype(int), 0, len(ground) - 1), np.clip(x.round().astype(int), 0, ground.shape[1] - 1)]
    wide = np.clip(np.sqrt(area / np.pi) * 1.15, 0.5, 0.30 * height + 1.2)
    open_ = nd.mean((np.array(cut("bare")) & (nd.gaussian_filter(colour[..., 1], 1) > 0.10)).astype("f4"), np.where(tall > 0.6, lab, 0), number)
    ok = (height > 0.8) & (area >= 1.0) & np.isfinite(tone).all(1) & ((open_ < 0.45) | (nd.maximum(old, lab, number) > 0))  # under the others the ground lies open now: they have been cut down
    ok &= (y + r0 >= j * n) & (y + r0 < (j + 1) * n) & (x + c0 >= i * n) & (x + c0 < (i + 1) * n)  # the others belong to the next tile
    found = np.column_stack([x, y, low, height - 0.3, wide, leaf, tone])[ok]  # the survey has the very tip, which hardly shows
    more = [found] + [np.array(q).reshape(-1, 9) for q in between(found, tall, green, lower, want, cut("front"), cut("kind") if (work.made / "kind.npy").exists() else None, 1000 * j + i)]
    a, b = np.array([c0, r0]), np.array([i * n, j * n])
    more = [q[((q[:, :2].round() + a >= b) & (q[:, :2].round() + a < b + n)).all(1)] if k else q for k, q in enumerate(more)]
    out = np.concatenate(more)
    out[:, 0], out[:, 1] = (out[:, 0] + c0 + 0.5) * CELL + X0, (out[:, 1] + r0 + 0.5) * CELL + Y0
    return out.astype("f4")


def between(found, tall, green, ground, want, front, kind, seed):
    """What the tops do not show, in the parts that are seen from the plot: trees that stand under and between the others until the woods are as closed as in the survey, and low growth on the open ground at their edges."""
    rng, (h, w) = np.random.default_rng(seed), tall.shape
    covered = np.zeros((h, w), bool)

    def cover(x, y, r):
        r = max(1.0, r / CELL)
        a, b, c, d = (int(v) for v in (max(0, y - r), min(h, y + r + 2), max(0, x - r), min(w, x + r + 2)))
        yy, xx = np.ogrid[a:b, c:d]
        covered[a:b, c:d] |= (yy - y) ** 2 + (xx - x) ** 2 <= r * r

    for x, y, _, high, wide, *_ in found:
        cover(x, y, 0.80 * wide)
    smooth, extra, low = nd.gaussian_filter(green, 3), [], []
    for limit, high, out, give, where in ((3.5, 40.0, extra, lambda t: t * rng.uniform(0.72, 0.95), 1), (-9.0, 3.5, low, lambda t: rng.uniform(0.9, 2.8), 2)):
        islet = front == 3  # here everything that stands is put up, down to a metre high, and low growth only where the survey has some
        fits = np.where(islet, want & (tall > (1.1 if out is extra else 0.35)) & (tall <= (40 if out is extra else 1.1)), (tall > limit) & (tall <= high))
        spots = np.argwhere((front >= where) & ~covered & fits & (ground > 0.5) & (islet | (True if kind is None else kind == PLANTS)))
        for j, i in spots[rng.permutation(len(spots))]:
            if covered[j, i] or (out is low and rng.uniform() > 0.5):
                continue
            size = float(tall[j, i] * rng.uniform(0.85, 1.05)) if front[j, i] == 3 else float(give(tall[j, i]))
            wide = float(np.clip(size * rng.uniform(0.26, 0.36) + 0.35, 0.8, 4.2))
            leaf = float(smooth[j, i]) if out is extra else float(rng.choice([0.0, 0.1], p=[0.78, 0.22]))
            out.append((i, j, float(ground[j, i]), size, wide, leaf, *(0.06, 0.07, 0.035)))
            cover(i, j, 1.15 * wide if out is extra else 1.9 * wide)
    return extra, low


def houses(work):
    """Every building on the map: its outline as a rectangle, the shape and the height of its roof from the surface of 2026, and the colours of roof and walls where the cloud has any."""
    from PIL import Image, ImageDraw
    from pyproj import Transformer
    from scipy.spatial import ConvexHull
    started, out, mask = time.time(), [], np.zeros((N, N), bool)
    turn = Transformer.from_crs(4326, 25832, always_xy=True)
    p, c = work.cloud()
    p = p + np.array([X0, Y0, 0], "f4")
    order = np.argsort(p[:, 0])
    p, c = p[order], c[order]
    ground = work.ground
    fine, near_ = work.surface, lambda v, o: np.clip(((v - o) * 4).astype(int), 0, 4 * SIDE - 1)
    for e in json.loads((work.raw / "osm.json").read_text())["elements"]:
        tags = e.get("tags", {})
        if "building" not in tags or "geometry" not in e:
            continue
        ring = np.column_stack(turn.transform([q["lon"] for q in e["geometry"]], [q["lat"] for q in e["geometry"]])) - (E0, N0)
        if (ring < (X0 + 4, Y0 + 4)).any() or (ring > (X0 + SIDE - 4, Y0 + SIDE - 4)).any():
            continue
        hull = ring[ConvexHull(ring).vertices]
        best = None
        for a, b in zip(hull, np.roll(hull, -1, 0)):  # the smallest rectangle round it has a side along one of its own
            u = (b - a) / np.linalg.norm(b - a)
            v = np.array([-u[1], u[0]])
            lo, hi = np.min(hull @ np.stack([u, v], 1), 0), np.max(hull @ np.stack([u, v], 1), 0)
            size = hi - lo
            if best is None or size.prod() < best[0]:
                best = size.prod(), u, v, lo, hi
        _, u, v, lo, hi = best
        if (hi - lo)[1] > (hi - lo)[0]:  # the first axis along the longer side
            u, v, lo, hi = v, -u, np.array([lo[1], -hi[0]]), np.array([hi[1], -lo[0]])
        middle, half = ((lo + hi) / 2) @ np.stack([u, v]), (hi - lo) / 2
        fill = abs(np.sum(ring[:-1, 0] * ring[1:, 1] - ring[1:, 0] * ring[:-1, 1])) / 2 / (4 * half.prod())  # how much of the rectangle the outline takes up
        reach = float(np.hypot(*half)) + 1.5
        k0, k1 = np.searchsorted(p[:, 0], [middle[0] - reach, middle[0] + reach])
        q, hue = p[k0:k1], c[k0:k1]
        near = np.abs(q[:, 1] - middle[1]) < reach
        q, hue = q[near], true_colour(hue[near])
        s, t = (q[:, :2] - middle) @ u, (q[:, :2] - middle) @ v
        cells = Image.new("1", (1, 1))
        i, j = np.round((ring[:, 0] - X0) / CELL).astype(int), np.round((ring[:, 1] - Y0) / CELL).astype(int)
        cells = Image.new("1", (np.ptp(i) + 5, np.ptp(j) + 5))
        ImageDraw.Draw(cells).polygon([(a - i.min() + 2, b - j.min() + 2) for a, b in zip(i, j)], fill=1, outline=1)
        cells = nd.binary_dilation(np.asarray(cells))
        part = np.s_[j.min() - 2 : j.max() + 3, i.min() - 2 : i.max() + 3]
        low = float(np.quantile(ground[part][cells], 0.15))
        mask[part] |= cells
        roof = (np.abs(s) < half[0] - 0.3) & (np.abs(t) < half[1] - 0.3) & (q[:, 2] > low + 1.3)
        kind, ridge, eave, error = "none", low + 3.2, low + 2.4, np.nan
        a, b = (np.linspace(-1, 1, max(4, int(4 * h)))[1:-1] for h in half)  # the roof itself from the 25 cm surface
        a, b = (g.ravel() for g in np.meshgrid(a * (1 - 0.3 / half[0]), b * (1 - 0.3 / half[1])))
        at = middle + np.outer(a * half[0], u) + np.outer(b * half[1], v)
        z = fine[near_(at[:, 1], Y0), near_(at[:, 0], X0)]
        good = np.isfinite(z) & (z > low + 1.3) & (z < low + 16)
        if good.sum() > 12 and good.mean() > 0.3:
            z, a, b = z[good], a[good], b[good]
            ok = np.abs(z - np.median(z)) < 4
            fits = {}
            for name, rows in {"along": [1 - np.abs(b), np.ones_like(a)], "across": [1 - np.abs(a), np.ones_like(a)], "flat": [np.ones_like(a)], "lean": [b, np.ones_like(a)], "lean2": [a, np.ones_like(a)]}.items():
                rows, keep = np.stack(rows, 1), ok.copy()
                for _ in range(4):  # chimneys and branches over the roof are left out
                    w = np.linalg.lstsq(rows[keep], z[keep], rcond=None)[0]
                    off = z - rows @ w
                    keep = ok & (np.abs(off - np.median(off[keep])) < max(0.25, 2 * np.median(np.abs(off[keep]))))
                fits[name] = float(np.mean(np.minimum(np.abs(off[ok]), 1.0))), w
            bad = {n: v[0] + (0.05 if n in ("lean", "lean2") else 0.03 if n == "flat" else 0) + (1 if n in ("along", "across") and v[1][0] < 0.25 else 0) for n, v in fits.items()}
            kind = min(bad, key=bad.get)
            error, w = fits[kind]
            eave, ridge = (w[1], w[1] + w[0]) if kind in ("along", "across") else (w[0], w[0]) if kind == "flat" else (w[1] - abs(w[0]), w[1] + abs(w[0]))
            if kind in ("along", "across"):
                ridge += 0.3  # the surface rounds off what is sharp: our own boathouse and annex come out so much too low
            if kind.startswith("lean") and w[0] < 0:
                kind += "-"
        edge = (np.abs(s) < half[0] + 0.7) & (np.abs(t) < half[1] + 0.7) & ((np.abs(s) > half[0] - 0.35) | (np.abs(t) > half[1] - 0.35)) & (q[:, 2] > low + 0.9) & (q[:, 2] < eave - 0.45)
        tone = lambda k, least: np.median(hue[k], 0) if k.sum() >= least else np.full(3, np.nan)
        out.append([*middle, *u, *half, low, eave, ridge, ["none", "along", "across", "flat", "lean", "lean2", "lean-", "lean2-"].index(kind), fill, error, *tone(roof, 15), *tone(edge, 12), edge.sum(), e["id"], ("cabin", "house", "boathouse", "shed", "garage").index(tags["building"]) if tags["building"] in ("cabin", "house", "boathouse", "shed", "garage") else 9])
    for x0, y0, x1, y1 in ROOFS:
        mask[round((y0 - Y0 - 0.3) / CELL) : round((y1 - Y0 + 0.3) / CELL), round((x0 - X0 - 0.3) / CELL) : round((x1 - X0 + 0.3) / CELL)] = True
    work.save(houses=np.array(out, "f8"), houses_mask=mask)
    h = np.array(out)
    print(f"houses {time.time() - started:.0f} s: {len(h)}, roofs " + str({n: int((h[:, 9] == k).sum()) for k, n in enumerate(["none", "along", "across", "flat", "lean", "lean2", "lean-", "lean2-"])}) + f"; off the fitted roof by {np.nanmedian(h[:, 11]):.2f} m (median); walls with a colour {np.isfinite(h[:, 15]).sum()}")


def trees(work):
    """Every tree by itself: where it stands, how high it is and how wide, how green it was in the spring, and its colour."""
    started = time.time()
    close, box, x, y = zone(work)
    want = np.repeat(np.repeat(nd.binary_dilation(close | box, iterations=3), 2, 0), 2, 1)
    # where the ground or the lower parts of trees can be seen from the plot, and a little in among them
    open_ = work.seen & (np.nanmax(np.nan_to_num(work.top26 - work.ground).reshape(SIDE, 2, SIDE, 2), (1, 3)) < 3) & close
    open_ = big(open_, 3)
    grown = lambda m, r: nd.distance_transform_edt(~m) <= r
    front = np.repeat(np.repeat((grown(open_, 11) & grown(work.seen, 4) & close).astype("u1") + (grown(open_, 2.5) & close), 2, 0), 2, 1)  # 2 where low growth shows too
    work.save(open=grown(open_, 2) & close)
    cut, _ = islet_ground(work)
    front[cut] = 3
    want[np.repeat(np.repeat(_bare_dome(x, y), 2, 0), 2, 1)] = False
    print(f"  seen on the ground {open_.sum()} m2, front of the woods {(front > 0).sum() // 4} m2")
    with np.errstate(all="ignore"):
        work.save(want=want, front=front, top23=np.nanmax(work.tiles("s23", 0.25).reshape(N, 2, N, 2), (1, 3)), top13=work.tiles("l13", 0.5))
    jobs = [(str(work.raw), i, j) for i in range(5) for j in range(5) if want[j * 1000 : j * 1000 + 1000, i * 1000 : i * 1000 + 1000].any()]
    with ProcessPoolExecutor(5) as pool:
        made = np.concatenate(list(pool.map(trees_in, jobs)))
    work.save(trees=made)
    h, d = made[:, 3], np.hypot(made[:, 0], made[:, 1])
    print(f"trees {time.time() - started:.0f} s: {len(made)}, of them {(d < 130).sum()} within 130 m and {(d < 330).sum()} within 330; height {np.round(np.quantile(h, (0.1, 0.5, 0.9, 1)), 1)}, half width {np.round(np.quantile(made[:, 4], (0.1, 0.5, 0.9)), 1)}, "
          f"green index {np.round(np.quantile(made[:, 5], (0.05, 0.25, 0.5, 0.75, 0.95)), 2)}; land looked at closely {close.sum()} m2")


WATER, ROCK, PLANTS, GRASS, GRAVEL = range(5)


def packed(a, step):
    """Heights as whole steps, each as what it differs from the one before: that zips far better."""
    whole = np.round(a / step).astype("i4")
    out = whole.copy()
    out[1:] -= whole[:-1]
    return out.astype("i2")


def root(c):
    """Shares of light in 8 bits, with fine steps where it is dark."""
    return np.round(np.sqrt(np.clip(c, 0, 1)) * 255).astype("u1")


half = lambda v, n: v.reshape(len(v) // n, n, v.shape[1] // n, n, *v.shape[2:]).mean((1, 3))
RIM = 80  # cells of the next tiles, for the evening out


def lie_in(job):
    """What the ground of one tile is made of, at 50 cm, and the sums for its colour at 1 m: only where the ground is seen and the sun reached it."""
    folder, i, j = job
    work, n = Work(folder), 1000
    r0, r1, c0, c1 = (int(np.clip(v, 0, N)) for v in (j * n - RIM, (j + 1) * n + RIM, i * n - RIM, (i + 1) * n + RIM))
    cut = lambda name: np.array(np.load(work.made / f"{name}.npy", mmap_mode="r")[r0:r1, c0:c1])
    colour, water, bare, roads = true_colour(cut("hues")), cut("water"), cut("bare"), cut("roads")
    light = colour @ np.array([0.2126, 0.7152, 0.0722], "f4")
    green = (2 * colour[..., 1] - colour[..., 0] - colour[..., 2]) / colour.sum(-1)
    soft = nd.gaussian_filter(light, 1)
    kind = np.full(light.shape, PLANTS, "u1")
    kind[bare & (soft > 0.17)] = ROCK
    kind[bare & (nd.gaussian_filter(green, 1.5) > 0.075) & (soft > 0.07) & (soft < 0.24)] = GRASS
    kind[roads & (soft > 0.06)] = GRAVEL
    kind = np.where(big(kind == ROCK, 6) | (kind != ROCK), kind, PLANTS)
    steep = np.hypot(*np.gradient(nd.gaussian_filter(cut("ground"), 1), CELL)) > 0.13
    kind[(kind == PLANTS) & (cut("ground") < 0.9) & steep] = ROCK  # nothing grows where the waves reach
    kind[water] = WATER
    usual = nd.gaussian_filter(half(np.where(bare, light, 0), 4), 4) / np.maximum(nd.gaussian_filter(half(bare.astype("f4"), 4), 4), 1e-3)
    lit = bare & ~water & (light > 0.45 * np.repeat(np.repeat(usual, 4, 0), 4, 1))
    tone, which = np.zeros((light.shape[0] // 2, light.shape[1] // 2, 3), "f4"), kind.reshape(light.shape[0] // 2, 2, light.shape[1] // 2, 2).max((1, 3))
    for k in (ROCK, PLANTS, GRASS, GRAVEL):
        here = lit & (kind == k)
        sure, total = half(here.astype("f4"), 2), half(np.where(here[..., None], colour, 0), 2)
        near, near_sure = np.stack([nd.gaussian_filter(total[..., c], 0.8) for c in range(3)], -1), nd.gaussian_filter(sure, 0.8)
        wide, wide_sure = np.stack([nd.gaussian_filter(half(total[..., c], 4), 3) for c in range(3)], -1), nd.gaussian_filter(half(sure, 4), 3)
        up = lambda v: np.repeat(np.repeat(v, 4, 0), 4, 1)
        base = np.where((up(wide_sure) > 0.02)[..., None], up(wide / np.maximum(wide_sure, 1e-4)[..., None]), USUAL[k])
        fine = near / np.maximum(near_sure, 1e-4)[..., None]
        tone = np.where((which == k)[..., None], base + (fine - base) * np.clip(near_sure * 2, 0, 1)[..., None], tone)
    a, b = j * n - r0, i * n - c0
    return i, j, kind[a : a + n, b : b + n], root(tone[a // 2 : a // 2 + n // 2, b // 2 : b // 2 + n // 2])


USUAL = {1: (0.33, 0.28, 0.24), 2: (0.14, 0.12, 0.08), 3: (0.15, 0.15, 0.08), 4: (0.26, 0.24, 0.22)}  # where nothing of the kind is near by


def lie(work):
    from PIL import Image, ImageDraw
    from pyproj import Transformer
    started = time.time()
    turn, roads = Transformer.from_crs(4326, 25832, always_xy=True), Image.new("1", (N, N))
    for e in json.loads((work.raw / "osm.json").read_text())["elements"]:
        wide = {"tertiary": 6.5, "secondary": 7, "residential": 5, "unclassified": 4.5, "service": 3.2, "track": 2.4}.get(e.get("tags", {}).get("highway"))
        if wide and "geometry" in e:
            at = np.column_stack(turn.transform([q["lon"] for q in e["geometry"]], [q["lat"] for q in e["geometry"]])) - (WEST, SOUTH)
            ImageDraw.Draw(roads).line([tuple(v) for v in at / CELL], fill=1, width=round(wide / CELL))
    work.save(roads=np.asarray(roads))
    kind, tone = np.zeros((N, N), "u1"), np.zeros((SIDE, SIDE, 3), "u1")
    with ProcessPoolExecutor(5) as pool:
        for i, j, k, t in pool.map(lie_in, [(str(work.raw), i, j) for i in range(5) for j in range(5)]):
            kind[j * 1000 : j * 1000 + 1000, i * 1000 : i * 1000 + 1000], tone[j * 500 : j * 500 + 500, i * 500 : i * 500 + 500] = k, t
    work.save(kind=kind, tone=tone)
    inside = np.repeat(np.repeat(zone(work)[0], 2, 0), 2, 1)
    print(f"lie {time.time() - started:.0f} s:", ", ".join(f"{n} {(kind[inside] == k).sum() / 4:.0f} m2" for k, n in enumerate(("water", "rock", "plants", "grass", "gravel"))))


def ring(work):
    """The land outside the square, out to 14 km: points on lines away from the plot, closer together where the gap between the islands lets you see them. Height of what lies on top, and its colour."""
    import laspy
    import rasterio
    from scipy.spatial import cKDTree
    started = time.time()
    ten, fifty = (rasterio.open(work.raw / "heights" / name) for name in ("NHM_DOM_25832-10.tif", "far50.tif"))
    grids = []
    for r in (ten, fifty):
        a = r.read(1)[::-1]
        grids.append((np.where(np.isfinite(a) & (np.abs(a) < 2000), a, 0).astype("f4"), r.bounds.left - E0, r.bounds.bottom - N0, r.res[0]))

    def high(x, y):
        out = np.zeros(x.shape, "f4")
        for a, west, south, cell in grids[::-1]:
            i, j = ((x - west) / cell).astype(int), ((y - south) / cell).astype(int)
            ok = (i >= 0) & (i < a.shape[1]) & (j >= 0) & (j < a.shape[0]) & (x >= west) & (y >= south)
            out[ok] = a[j[ok], i[ok]]
        return out

    parts = []
    for first, last, turn, steps in ((98.0, 416.0, 1.0, 72), (56.0, 98.0, 0.25, 150)):  # all the way round but for the gap, and the gap
        way = np.radians(np.arange(first, last + turn / 2, turn))
        sx, sy = np.sin(way), np.cos(way)
        edge = np.minimum(np.where(sx > 0, (X0 + SIDE) / np.maximum(sx, 1e-9), X0 / np.minimum(sx, -1e-9)), np.where(sy > 0, (Y0 + SIDE) / np.maximum(sy, 1e-9), Y0 / np.minimum(sy, -1e-9))) - 12
        far = edge[:, None] * (14000 / edge[:, None]) ** (np.arange(steps + 1) / steps)
        wide, deep = far * np.radians(turn), np.gradient(far, axis=1)
        samples = [high(sx[:, None] * (far + u * deep) + sy[:, None] * v * wide, sy[:, None] * (far + u * deep) - sx[:, None] * v * wide) for u in (-0.4, -0.2, 0, 0.2, 0.4) for v in (-0.4, 0, 0.4)]
        z = np.quantile(np.stack(samples), 0.8, axis=0)
        wet = np.mean(np.stack(samples) <= 0.05, axis=0)
        parts.append((sx[:, None] * far, sy[:, None] * far, np.where(wet > 0.75, -2.0, z), wet))
    p, c = [], []
    for file in sorted((work.raw / "cloud/ring").glob("*.laz")):
        las = laspy.read(file)
        p.append(np.column_stack([las.x - E0, las.y - N0]))
        c.append((np.stack([las.red, las.green, las.blue], -1) >> 8).astype("u1"))
    tree, c = cKDTree(np.concatenate(p)), true_colour(np.concatenate(c))
    out = {}
    for name, (x, y, z, wet) in zip(("round", "gap"), parts):
        off, k = tree.query(np.column_stack([x.ravel(), y.ravel()]), k=6)
        tone = np.median(c[k], axis=1).reshape(*x.shape, 3)
        out |= {f"{name}_xy": np.stack([x, y], -1).astype("f4"), f"{name}_z": packed(z, 0.25), f"{name}_wet": np.round(wet * 255).astype("u1"), f"{name}_tone": root(tone)}
    np.savez(work.raw / "ring.npz", **out)
    print(f"ring {time.time() - started:.0f} s:", ", ".join(f"{k} {v.shape}" for k, v in out.items() if k.endswith("_z")), "land", [round(float((v < 128).mean()), 2) for k, v in out.items() if k.endswith("_wet")])


def write(work):
    started = time.time()
    close, box, x, y = zone(work)
    ground, water = work.ground, work.water
    kind, tone = work.kind, work.tone
    with np.errstate(all="ignore"):
        high = np.nanmax(np.stack([np.nan_to_num(v - ground) for v in (work.top26, work.top23, work.top13)]), 0)
    woods = nd.uniform_filter((half((high > 3).astype("f4"), 2)), 7)
    keep = nd.binary_dilation(close, iterations=1)  # cells of 1 m with a rim, each four heights
    four = lambda a: a.reshape(SIDE, 2, SIDE, 2, *a.shape[2:]).swapaxes(1, 2)[keep].reshape(-1, *a.shape[2:])
    off = nd.distance_transform_cdt(water[::2, ::2], metric="chessboard").astype("f4")
    low = np.where(water, -0.5 - 0.25 * np.minimum(np.repeat(np.repeat(off, 2, 0), 2, 1), 14), np.maximum(ground, 0.02))
    out = {"keep": np.packbits(keep), "low": packed(four(low), 0.02), "kind": four(kind), "tone": tone[keep], "woods": np.round(woods[keep] * 15).astype("u1")}
    # the islets in front of the plot: where rock shows on them. Their heights are in the ground that build_scene.py has
    cut, laser = islet_ground(work)
    at = np.meshgrid(np.arange(cut[1].start, cut[1].stop) * CELL + X0, np.arange(cut[0].start, cut[0].stop) * CELL + Y0)
    out["islets_at"], out["islets_kind"] = np.array([ISLETS[0], ISLETS[1], CELL]), np.where(water[cut], WATER, np.where(work.bare[cut] | (laser < 0.9) | _bare_dome(*at), ROCK, PLANTS)).astype("u1")
    # the same kinds and colours for the rest of the ground the model has, outside what the photos show
    part = np.s_[round((-108.0 - Y0) * 2) : round((130.5 - Y0) * 2), round((-127.0 - X0) * 2) : round((110.5 - X0) * 2)]
    out["near_kind"], out["near_at"] = kind[part], np.array([(part[1].start + 0.5) * CELL + X0, (part[0].start + 0.5) * CELL + Y0, CELL])
    # every other piece of land in the square at 5 m, with its trees on it as one cloth, for the view from the air
    n = SIDE // 5
    top = np.where(np.isfinite(work.top26) & ~water & ~work.houses_mask, np.fmax(work.top26, ground), ground)
    cloth = np.quantile(top.reshape(n, 10, n, 10).swapaxes(1, 2).reshape(n, n, 100), 0.65, axis=-1)
    share = water.reshape(n, 10, n, 10).mean((1, 3))
    hue = true_colour(work.hues).reshape(n, 10, n, 10, 3).mean((1, 3))
    naked = ((2 * hue[..., 1] - hue[..., 0] - hue[..., 2]) / hue.sum(-1) < 0.06) & (np.nanmedian(np.where(np.isfinite(work.top26), work.top26 - ground, 0).reshape(n, 10, n, 10).swapaxes(1, 2).reshape(n, n, 100), -1) > 1.5)
    out["cloth_naked"] = np.packbits(naked)
    out["cloth"], out["cloth_wet"], out["cloth_tone"] = packed(np.clip(cloth, -1, 250), 0.1), np.round(share * 255).astype("u1"), root(hue)
    trees_, h = work.trees, work.houses
    out["trees"] = np.round(np.column_stack([trees_[:, 0] * 10, trees_[:, 1] * 10, trees_[:, 2] * 20, trees_[:, 3] * 20, trees_[:, 4] * 50])).astype("i2")
    near_by = lambda m, q, r=7: nd.maximum_filter(m, r)[np.clip((q[:, 1] - Y0).astype(int), 0, SIDE - 1), np.clip((q[:, 0] - X0).astype(int), 0, SIDE - 1)]
    out["open"] = np.packbits(work.open)
    out["trees_leaf"], out["trees_tone"] = np.round(np.clip(trees_[:, 5], -0.2, 0.3) * 250).astype("i1"), root(trees_[:, 6:9])
    h = h[~np.isin(h[:, 19], YELLOW)]
    out["houses"], out["houses_id"], out["houses_seen"] = h[:, :19].astype("f4"), h[:, 19].astype("i8"), near_by(work.seen, h, 9)
    out["square"] = np.array([X0, Y0, SIDE])
    if (work.raw / "ring.npz").exists():
        out |= dict(np.load(work.raw / "ring.npz"))
    file = ROOT / "blender/surroundings.npz"
    np.savez_compressed(file, **out)
    import zlib
    print(f"written in {time.time() - started:.0f} s: {file.stat().st_size / 1e6:.2f} MB;", ", ".join(f"{k} {len(zlib.compress(np.ascontiguousarray(v).tobytes(), 6)) / 1e3:.0f} kB" for k, v in out.items() if v.nbytes > 30000))


if __name__ == "__main__":
    work = Work(sys.argv[1])
    for step in sys.argv[2:]:
        {"land": land, "houses": houses, "trees": trees, "lie": lie, "ring": ring, "write": write}[step](work)
