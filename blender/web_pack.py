"""Pack what web_model.py made into the few files the page loads: shapes in one binary file, and pictures.

uv run --no-project --with pillow --with numpy python blender/web_pack.py RAW_DIR OUT_DIR

Pictures hold light, squeezed so that both a dark room and a sunny lawn fit in 8 bits: see squeeze().

What belongs to one stage only, the place as it is today or dug out, has a name that begins with `today-` or `dig-`. Its shapes go into
a file of their own, which the page fetches when somebody wants to see that stage.
"""
import gzip
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

import digging
import grain
import new_cabin as nc
import new_site

RAW, OUT = Path(sys.argv[1]), Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)
GAIN = {"cabin-in": 20.0, "yard-in": 6.0, "hems": 4.0, "rooms": 4.0, "horizon": 5.0, "cabin-out": 6.0, "today-house": 6.0, "place": 6.0, "far": 3.0, "far-trees": 3.0}  # how much dark parts are lifted; the page undoes squeeze() with the same number
Image.MAX_IMAGE_PIXELS = None
site = json.loads((Path(__file__).resolve().parent / "site.json").read_text())


def gain(name):
    return GAIN.get(name, 2.0)


def squeeze(name, light):
    x = gain(name) * np.maximum(light.astype("f4"), 0)
    return (np.sqrt(x / (1 + x)) * 255).round().astype("u1")


def save(name, pixels, quality, outline=100):
    """The picture at full size, and at half size for phones. `outline` is how exactly the edge of what is see-through is kept, 100 for to the point."""
    picture = Image.fromarray(pixels)
    for suffix, size in (("", picture.size), ("-small", (picture.width // 2, picture.height // 2))):
        picture.resize(size, Image.LANCZOS).save(OUT / f"{name}{suffix}.webp", quality=quality, alpha_quality=outline, method=5, use_sharp_yuv=True)
    return [round((OUT / f"{name}{suffix}.webp").stat().st_size / 1e6, 2) for suffix in ("", "-small")]


def double(a):
    """Twice the size, straight lines between the old points."""
    out = np.stack([np.asarray(Image.fromarray(a[..., k].astype("f4")).resize((a.shape[1] * 2, a.shape[0] * 2), Image.BILINEAR)) for k in range(3)], -1)
    return out


def painted(name):
    raw = np.load(RAW / f"{name}.npz")
    light = raw["light"].astype("f4")
    glow = double(raw["glow"])
    if name == "place":  # the fire lights the stones round it, but seen at its full strength it is only white
        glow = glow * np.float32((1, 1.35, 1.1)) * (0.62 / np.maximum(glow.max(-1, keepdims=True), 0.62))
    light = raw["colour"].astype("f4") * (light if light.shape == raw["colour"].shape else double(light)) + glow
    return save(name, squeeze(name, light), {"cabin-in": 96, "far": 84}.get(name, 94))


def seen_from_above(name):
    light = np.load(RAW / f"{name}.npz")["light"].astype("f4")
    if name == "above-wide" and (RAW / "above-near.npz").exists():
        # The far picture has no blades of grass, which makes it lighter. Bring its greens to the colour they have in the near one.
        other = np.load(RAW / "above-near.npz")
        (x0, _, x1, y1), (a0, b0, a1, b1) = np.load(RAW / f"{name}.npz")["window"], other["window"]
        fine = light.shape[1] / (x1 - x0)
        box = [round(v * fine) for v in (a0 - x0, y1 - b1, a1 - x0, y1 - b0)]
        mine = light[box[1] : box[3], box[0] : box[2]]
        near = np.stack([np.asarray(Image.fromarray(other["light"][..., k].astype("f4")).resize((mine.shape[1], mine.shape[0]), Image.BOX)) for k in range(3)], -1)
        green = lambda a: np.clip((a[..., 1] / np.maximum(np.maximum(a[..., 0], a[..., 2]), 1e-4) - 1.08) / 0.2, 0, 1)
        both = (green(mine) > 0.9) & (green(near) > 0.9) & (near[..., 1] > 0.02)
        change = np.median(near[both], 0) / np.median(mine[both], 0)
        print(f"far greens times {np.round(change, 2)}, from {both.sum()} places")
        light *= 1 + (change - 1) * green(light)[..., None]
    return save(name, squeeze(name, light), 80 if name.startswith("far-") else 88)


LOWEST = 0.17  # 2.6 degrees up: below that you see land nearly everywhere, and the formula stays as it is there


def clear_sky(row, turn, sun):
    """What the light of a clear sky is made of, for the places of a picture of the whole round: row 0 is the horizon and 1 straight up, turn is from north by east.
    The air scatters light evenly and to both sides, and dust scatters it forwards, which is the glow round the sun; each of them changes with the height.
    skyIn() in looks.ts is the same formula."""
    high = np.pi / 2 * row * abs(row)
    towards = np.cos(high) * np.sin(turn) * sun[0] + np.cos(high) * np.cos(turn) * sun[1] + np.sin(high) * sun[2]
    powers = np.broadcast_to(np.maximum(row, LOWEST), towards.shape)[..., None] ** np.arange(6)
    return np.concatenate([powers, powers * (towards**2)[..., None], powers * ((1.5776 - 1.52 * towards) ** -1.5)[..., None]], -1)


def turns(wide):
    """Which way each column of a picture of the whole round looks, from north by east."""
    return (np.arange(wide) + 0.5) / wide * 2 * np.pi - np.pi


def measure_sky(raw):
    """How much there is of each part of clear_sky(), in red, green and blue."""
    light = raw["sky"][: raw["sky"].shape[0] // 2].astype("f8")
    height = 1 - (np.arange(len(light)) + 0.5) / len(light)
    light, height = light[height > LOWEST**2], height[height > LOWEST**2]
    made_of = clear_sky(np.sqrt(height)[:, None], turns(light.shape[1])[None], raw["sun"])
    fair = (np.sqrt(np.maximum(np.cos(height * np.pi / 2), 0.25))[:, None] / light.mean(-1))[..., None]  # parts of the sky count by their size, and dark ones as much as bright ones
    clear = np.linalg.lstsq((made_of * fair).reshape(-1, 18), (light * fair).reshape(-1, 3), rcond=None)[0]
    off = abs(made_of @ clear / light - 1)
    print(f"the formula for the sky is {100 * np.sqrt((off**2).mean()):.1f} % off, and less than {100 * np.quantile(off, 0.999):.1f} % nearly everywhere")
    return clear


def horizon(name):
    """The bay and the land all the way round, for what windows and railings mirror: the page has the land itself as shapes. It holds the share of the sky's light that is seen there, so that
    bare sky is plain white. The sky is a formula: in a compressed picture it gets streaks. Most rows are close to the horizon, where there is something to see: the height goes with the square of the row."""
    land = np.load(RAW / f"{name}.npz")["land"].astype("f4")
    while land.shape[1] > 1024:
        land = (land[::2, ::2] + land[1::2, ::2] + land[::2, 1::2] + land[1::2, 1::2]) / 4
    tall = land.shape[0]
    row = 1 - (np.arange(tall // 2) + 0.5) / (tall // 2) * 2
    at = np.clip((1 - np.sign(row) * row**2) / 2 * tall - 0.5, 0, tall - 1)
    low = np.floor(at).astype(int)
    part = (at - low)[:, None, None]
    seen = land[low] * (1 - part) + land[np.minimum(low + 1, tall - 1)] * part
    share = np.stack([line[:, :3] / (clear_sky(np.full(1, r), turns(land.shape[1]), sky["sun"]) @ sky["clear"]) + 1 - line[:, 3:] for r, line in zip(row, seen)])
    x = gain(name) * np.clip(share, 0, 1)
    return save(name, (np.sqrt(x / (1 + x) * (1 + 1 / gain(name))) * 255).round().astype("u1"), 93)


def run_out(sheet):
    """The colour of the leaves, let out over the clear parts beside them, or their rims would go dark; and how solid each spot is."""
    alpha = np.clip(sheet[..., 3:], 0, 1)
    colour = sheet[..., :3] / np.maximum(alpha, 1e-3)
    weight = (alpha > 0.35).astype("f4")
    known = np.where(weight > 0, colour, 0)
    for step in (1, 2, 4, 8, 16):
        total, share = known * weight, weight.copy()
        for axis in (0, 1):
            total = total + np.roll(total, step, axis) + np.roll(total, -step, axis)
            share = share + np.roll(share, step, axis) + np.roll(share, -step, axis)
        known = np.where(weight > 0, known, total / np.maximum(share, 1e-6))
        weight = np.maximum(weight, (share > 0).astype("f4"))
    return known, alpha


def trees(name):
    known, alpha = run_out(np.load(RAW / "trees.npz")["sheet"].astype("f4"))
    return save("trees", np.concatenate([squeeze(name, known), (alpha * 255).round().astype("u1")], -1), 88)


def far_trees(name):
    known, alpha = run_out(np.load(RAW / "far-trees.npz")["sheet"].astype("f4"))
    return save(name, np.concatenate([squeeze(name, known), (alpha * 255).round().astype("u1")], -1), 78, 70)


def filled(sheet, sizes, turns):
    """How wide and high the picture of each kind of tree is in metres, and the part of it that the tree fills, over all sides: as wide as the furthest twig, and up to the top."""
    tiles, kinds = (sheet[..., 3] > 0.06).reshape(turns, -1, len(sizes), sheet.shape[1] // len(sizes)).any(0), []  # rows, kinds, columns
    for number, (wide, high) in enumerate(sizes):
        rows, columns = np.where(tiles[:, number])
        middle = (tiles.shape[2] - 1) / 2
        kinds.append([round(float(v), 3) for v in (wide, high, min(1, 2 * (abs(columns - middle).max() + 3) / tiles.shape[2]), min(1, 1 - (rows.min() - 3) / tiles.shape[0]))])
    return kinds


def plants(name):
    """Tufts in two rows of four: how much lighter or darker every spot is than the whole plant. The page gives them the colour and the light of the ground they stand on."""
    sheet = np.load(RAW / "plants.npz")["sheet"].astype("f4")
    out = []
    for one in np.split(sheet, sheet.shape[1] // sheet.shape[0], axis=1):
        known, alpha = run_out(one)
        middle = (known * alpha).sum((0, 1)) / alpha.sum()
        share = known / (0.65 * middle + 0.35 * middle.mean())
        out.append(np.concatenate([np.sqrt(np.clip(share, 0, 3) / 3), alpha], -1))
    rows = [np.concatenate(out[k : k + 4], 1) for k in (0, 4)]
    return save("plants", (np.concatenate(rows) * 255).round().astype("u1"), 88)


def cover(name):
    return save(name, (np.load(RAW / f"{name}.npz")["seen"].astype("f4") * 255).round().astype("u1"), 90)


def grain_code(rows):
    """What kind of surface a corner belongs to and which way its grain runs, in 16 bits: 3 for the kind, and the direction folded flat onto a square of 63 by 127 fields. Kind 8 is written as 0, but it has a direction and what is of no kind has none. model.ts unfolds it."""
    way, kind = rows[:, :3] * np.where(rows[:, 2:3] < 0, -1, 1), rows[:, 3].astype(int)
    flat = way[:, :2] / np.maximum(np.abs(way).sum(1, keepdims=True), 1e-6)
    u, v = np.round((flat[:, 0] + flat[:, 1]) * 31).astype(int), np.round((flat[:, 0] - flat[:, 1]) * 63).astype(int)
    return np.where(kind > 0, kind % 8 << 13 | (u + 31) * 127 + v + 63, 0)


def folded(a):
    """The same bytes in an order that zips far better: column by column, every number as what it differs from the one above it, and the low bytes apart from the high ones. model.ts unfolds them."""
    a = a.reshape(len(a), -1)
    step = a.copy()
    step[1:] = a[1:] - a[:-1]  # of unsigned numbers, so it goes round at the end
    return step.T.copy().view("u1").reshape(a.shape[1], len(a), a.itemsize).transpose(0, 2, 1).tobytes()


class Pack:
    """Shapes one after another in a single file, with a list of where each begins."""

    def __init__(self):
        self.data, self.items, self.tables = bytearray(), {}, {}

    def put(self, array):
        while len(self.data) % 4:
            self.data.append(0)
        at = len(self.data)
        self.data += folded(array)
        return at

    def table(self, name, array):
        """Numbers that are not a shape, a row for everything."""
        self.tables[name] = {"at": self.put(array), "rows": array.shape[0], "columns": array.shape[1], "bytes": array.itemsize}

    def shape(self, name, rows, index, columns, step=None):
        """`step` is how finely places are kept, in metres; without it they are kept as finely as 16 bits allow."""
        place = rows[:, :3]
        low, high = place.min(0), place.max(0)
        step = np.maximum(high - low, 1e-6) / 65535 if step is None else np.array(step, float)
        whole = np.zeros((len(rows), 4), "u2")
        whole[:, :3] = np.round((place - low) / step)
        if columns == "uv" and rows.shape[1] > 5:
            whole[:, 3] = grain_code(rows[:, 5:9])
        item = {"points": len(rows), "corners": len(index), "low": low.tolist(), "step": step.tolist(), "place": self.put(whole)}
        if columns == "uv":
            item["uv"] = self.put((np.round(np.clip(rows[:, 3:5], 0, 1) * 16383).astype("u2") * 4 if name.startswith("far") else np.round(np.clip(rows[:, 3:5], 0, 1) * 65535)).astype("u2"))
        if columns == "normal":
            turned = np.zeros((len(rows), 4), "i1")
            turned[:, :3] = np.round(rows[:, 3:6] * 127)
            item["normal"] = self.put(turned.view("u1"))
        wide = len(rows) > 65535
        item["index"], item["wide"] = self.put(index.astype("u4" if wide else "u2")), wide
        self.items[name] = item


STAGES = [name for name in ("today", "dig") if (RAW / f"{name}-ground-near.npz").exists()]
packs, jobs = {name: Pack() for name in ("new", *STAGES)}, {}
for file in sorted(RAW.glob("*.npz")):
    name = file.stem
    stage = name.split("-")[0] if name.startswith(("today-", "dig-")) else "new"
    if stage not in packs or name.endswith("-stand"):
        continue
    if name in ("trees", "plants", "horizon", "far-trees") or name.endswith("cover") or "above-" in name:
        jobs[name] = {"trees": trees, "plants": plants, "horizon": horizon, "far-trees": far_trees}.get(name, cover if name.endswith("cover") else seen_from_above)
        continue
    raw = np.load(file)
    columns = "normal" if name.endswith(("-clear", "-dark", "-mirror")) else "" if "ground-" in name else "uv"
    steps = {"far": (0.125, 0.125, 0.02), "far-ground-square": (0.25, 0.25, 0.05), "far-ground-round": (2, 2, 0.25)}  # what is far away is kept less finely
    for part, which, step in ((name, "index", steps.get(name)), *((("far-things", "things", None),) if name == "far" else ())):
        used, first, index = np.unique(raw[which], return_index=True, return_inverse=True)
        order = np.argsort(first)  # the corners in the order in which the triangles want them, which zips better too
        rows, index = raw["rows"][used[order]], np.argsort(order)[index.ravel()]
        if columns == "uv":
            rows[:, 4] = 1 - rows[:, 4]  # counted from the top of the picture
        packs[stage].shape(part, rows, index.ravel(), columns, step)
    if columns == "uv":
        jobs[name] = painted
if "dig" in packs:
    for name, (rows, index) in digging.blocks().items():
        packs["dig"].shape(f"dig-{name}", np.column_stack([rows, np.zeros(len(rows))]) / (1, 1, 1, digging.THICKEST, 1), index.ravel(), "uv")
with np.load(RAW / "horizon.npz") as raw:
    sky = {"sun": raw["sun"], "clear": measure_sky(raw)}
jobs["grain"] = lambda name: save(name, np.repeat(grain.sheet()[..., None], 3, -1), 72)
with ThreadPoolExecutor(5) as pool:
    for (name, _), size in zip(jobs.items(), pool.map(lambda job: job[1](job[0]), jobs.items())):
        print(f"{name:14s} {size[0]:6.2f} MB, {size[1]:5.2f} MB for phones")



def light_in_rooms(origin, across, inland, floor):
    """How light it is in each room, for the eye to adapt to: the middle value over its walls, floor and furniture."""
    raw = np.load(RAW / "cabin-in.npz")
    at, index = raw["rows"], raw["index"].reshape(-1, 3)
    place, spot = at[:, :3][index], at[:, 3:5][index]
    size = np.linalg.norm(np.cross(place[:, 1] - place[:, 0], place[:, 2] - place[:, 0]), axis=1)
    every = raw["light"].shape[0] // raw["glow"].shape[0]  # the light can be as fine as the colours, or half as fine
    level = (raw["light"][::every, ::every].astype("f4") * raw["colour"][::2, ::2].astype("f4") + raw["glow"]) @ np.array([0.2126, 0.7152, 0.0722], "f4")
    rng = np.random.default_rng(1)
    pick = rng.choice(len(index), 60000, p=size / size.sum())
    u, v = rng.random((2, len(pick), 1))
    u, v = np.where(u + v > 1, 1 - u, u), np.where(u + v > 1, 1 - v, v)
    mix = lambda a: a[pick, 0] + (a[pick, 1] - a[pick, 0]) * u + (a[pick, 2] - a[pick, 0]) * v
    where, on = mix(place), mix(spot)
    tall, wide = level.shape
    seen = level[np.clip(((1 - on[:, 1]) * tall).astype(int), 0, tall - 1), np.clip((on[:, 0] * wide).astype(int), 0, wide - 1)]
    x, t, h = (where[:, :2] - origin) @ across, (where[:, :2] - origin) @ inland, where[:, 2] - floor
    out = []
    for room in nc.PLAN["rooms"]:
        inside, ring = np.zeros(len(x), bool), np.array(room["ring"], float)
        middle = ring.mean(0)
        ring = ring + np.sign(ring - middle) * 0.02  # with the walls themselves
        for (x0, t0), (x1, t1) in zip(ring, np.roll(ring, -1, 0)):
            with np.errstate(divide="ignore", invalid="ignore"):
                inside ^= ((t0 > t) != (t1 > t)) & (x < (x1 - x0) * (t - t0) / (t1 - t0) + x0)
        inside &= (h > 0.3) & (h < 2.2)
        out.append(round(float(np.median(seen[inside])), 5))
        print(f"light in {room['name']:24s} {out[-1]:.4f} from {inside.sum()} spots")
    up = (t > nc.LOFT["from"]) & (h > nc.LOFT["floor"])
    out.append(round(float(np.median(seen[up])), 5))
    print(f"light in the hems {out[-1]:.4f} from {up.sum()} spots")
    return out


def floors_below():
    """The floor of the storage without the tank room in its corner, and that of the tank room."""
    (x0, t0, x1, t1), w, room = nc.STORAGE["walls"], nc.STORAGE["wall"], nc.STORAGE["room"]
    (a, b), less = room["walls"], room["wall"] + 2 * room["lining"]
    return (x1 - x0 - 2 * w) * (t1 - t0 - 2 * w - nc.STORAGE["lining"]) - (x1 - w - a) * (b - t0 - w), (x1 - w - a - less) * (b - t0 - w - less)


points = {k: np.array(v, float) for k, v in site["points"].items()} | new_site.corners()
across = (points["MNE"] - points["MNW"])[:2] / np.linalg.norm((points["MNE"] - points["MNW"])[:2])
to_sea = np.array([-across[1], across[0]])
edge = (points["T2"] - points["T3"])[:2] / np.linalg.norm((points["T2"] - points["T3"])[:2])
sea = float((points["FNE"] - points["MN"])[:2] @ to_sea) - nc.WALL
deck, floor, store = nc.levels(site["boards"])
own = lambda x, y: (points["MN"][:2] + across * x + to_sea * y).tolist()  # a point given in the cabin's own axes
def place_axes():
    """The axes of the roofed place outdoors, as the page wants them."""
    middle, u, v = (np.array(new_site.world(*new_site.place_at(*p))) for p in ((0, 0), (1, 0), (0, 1)))
    return {"origin": middle.round(4).tolist(), "across": (u - middle).round(6).tolist(), "inland": (v - middle).round(6).tolist()}


model = {
    "gain": {name: gain(name) for name in jobs},
    "sky": {name: value.round(5).tolist() for name, value in sky.items()},
    "shapes": packs["new"].items,
    # the other stages: the shapes that are only there, and which part of the ground the picture from above covers
    "stages": {name: {"shapes": packs[name].items, "above": np.load(RAW / f"{name}-above-near.npz")["window"].tolist()} for name in STAGES},
    # the cabin's own axes: a point at x across and t inland from the sea front is origin + across * x + inland * t
    "cabin": {"origin": own(0, sea), "across": across.tolist(), "inland": (-to_sea).tolist(), "floor": floor, "deck": deck,
              "half": nc.HALF, "long": nc.LONG, "wall": nc.WALL, "loft": nc.LOFT, "slope": nc.SLOPE, "ridge": nc.RIDGE, "ceiling": nc.CEILING, "inside": round(nc.lining(0), 3), "rooms": nc.PLAN["rooms"]},
    # the storage's axes start at the west corner of the deck's front edge
    "storage": {"areas": [round(v, 1) for v in floors_below()], "tank": nc.STORAGE["room"]["walls"], "head": nc.HEAD, "origin": points["T3"][:2].tolist(), "across": edge.tolist(), "inland": [float(edge[1]), float(-edge[0])], "floor": store, **{k: nc.STORAGE[k] for k in ("walls", "wall", "height")}},
    # the pipes and the tank, which the page can show through the ground
    "pipes": [{"kind": kind.split()[0], "thick": thick, "run": [[round(float(v), 3) for v in (*new_site.world(x, t), new_site.FLOOR + z)] for x, t, z in run]} for kind, thick, run in new_site.pipe_lines()],
    "tank": [[round(float(v), 3) for v in (*new_site.world(x, t), new_site.FLOOR + z)] for z in (new_site.STORE + 0.02, new_site.STORE + nc.STORAGE["room"]["high"]) for x, t in ((new_site.TANK[0], new_site.TANK[1]), (new_site.TANK[2], new_site.TANK[1]), (new_site.TANK[2], new_site.TANK[3]), (new_site.TANK[0], new_site.TANK[3]))],
    # the roofed place outdoors, in axes of its own: where its middle is, how far its roof reaches, its floor above the sea, and its size out to the posts
    "place": {**place_axes(), "roof": [round(float(v), 3) for v in np.array(new_site.PLACE_BOX) + np.array([-1, -1, 1, 1]) * [new_site.PLACE["over"][k] for k in ("back", "glass", "open", "stone")]], "walls": list(new_site.PLACE_BOX), "floor": round(new_site.FLOOR + new_site.UP, 3),
              "high": round(new_site.PLACE_EAVE - 0.3, 2), "area": round((new_site.PLACE_BOX[2] - new_site.PLACE_BOX[0]) * (new_site.PLACE_BOX[3] - new_site.PLACE_BOX[1]), 1)},
    # where people stand today, above the sea
    "today": {"floor": site["floor"], "boards": site["boards"]},
    # the outline of the deck, as in build_scene.py
    "deck": [[float(v) for v in new_site.world(*p)] for p in new_site.DECK_RING],
}
if "dig" in STAGES:
    # how much there is to dig, and the new cabin as a few lines in the air above the pit
    model["dig"] = {k: round(v, 1) for k, v in digging.amounts(trenches=False).items()} | {"soilDepth": digging.SOIL, "thickest": digging.THICKEST}
    spots = {"storage": ("Storage and tank room", sum(new_site.STORAGE[::2]) / 2, sum(new_site.STORAGE[1::2]) / 2), "cabin": ("Cabin", 0, nc.LONG / 2 + 0.6), "place": ("Outdoor place", *new_site.place_at(0, 0))}
    model["dig"]["parts"] = [{"name": spots[k][0], **{name: round(v, 1) for name, v in part.items()}, "at": [round(float(v), 2) for v in (*new_site.world(*spots[k][1:]), new_site.FLOOR + (new_site.UP if k == "place" else 0) + 1.1)]} for k, part in digging.shares().items()]
    at = lambda x, t, h: [round(float(v), 3) for v in (*new_site.world(x, t), new_site.FLOOR + h)]
    (x0, t0, x1, t1), eave, (a, b, c, d) = new_site.CABIN, nc.RIDGE - nc.SLOPE * nc.OUT, new_site.STORAGE
    model["outline"] = [
        *[[at(x0, t0, h), at(x1, t0, h), at(x1, t1, h), at(x0, t1, h), at(x0, t0, h)] for h in (0, eave)],
        *[[at(x, t, 0), at(x, t, eave)] for x in (x0, x1) for t in (t0, t1)], *[[at(x0, t, eave), at(0, t, nc.RIDGE), at(x1, t, eave)] for t in (t0, t1)], [at(0, t0, nc.RIDGE), at(0, t1, nc.RIDGE)],
        *[[at(a, b, h), at(c, b, h), at(c, d, h), at(a, d, h), at(a, b, h)] for h in (new_site.STORE, new_site.DECK)], *[[at(x, t, new_site.STORE), at(x, t, new_site.DECK)] for x in (a, c) for t in (b, d)],
    ]
    (x0, t0, x1, t1), up, mid = new_site.PLACE_BOX, new_site.UP, sum(new_site.PLACE_BOX[::2]) / 2
    eave, top = up + new_site.PLACE_EAVE, up + new_site.PLACE_RIDGE
    square, at = at, lambda u, v, h: square(*new_site.place_at(u, v), h)
    model["outline"] += [
        *[[at(x0, t0, h), at(x1, t0, h), at(x1, t1, h), at(x0, t1, h), at(x0, t0, h)] for h in (up, eave)], *[[at(x, t, up), at(x, t, eave)] for x in (x0, x1) for t in (t0, t1)],
        *[[at(x0, t, eave), at(mid, t, top), at(x1, t, eave)] for t in (t0, t1)], [at(mid, t0, top), at(mid, t1, top)],
    ]
if (RAW / "cabin-in.npz").exists():
    model["cabin"]["light"] = light_in_rooms(np.array(own(0, sea)), across, -to_sea, floor)
for name in ("near", "wide"):
    if (RAW / f"above-{name}.npz").exists():
        model.setdefault("above", {})[name] = np.load(RAW / f"above-{name}.npz")["window"].tolist()
if "above" in model:
    model["above"]["rock"] = [-15.35, 11.29, 1.2]  # even, bare rock on the knoll: the page puts it on everything that stands upright. x, y, half its width
if (RAW / "plants.npz").exists():
    model["plants"] = np.load(RAW / "plants.npz")["sizes"].round(3).tolist()
if (RAW / "trees.npz").exists():
    raw = np.load(RAW / "trees.npz")
    # where trees stand in any of the stages, and in which: 1 for the new cabin, 2 today, 4 dug out
    sizes, seen = raw["sizes"], {}
    for bit, rows in ((1, raw["stand"]), *((bit, np.load(RAW / f"{name}-stand.npz")["stand"]) for name, bit in (("today", 2), ("dig", 4)) if name in STAGES)):
        for row in rows:
            key = tuple(np.round(row, 1).tolist())
            seen[key] = row, seen.get(key, (0, 0))[1] | bit
    stand, stages = np.array([row for row, _ in seen.values()]), [bits for _, bits in seen.values()]
    kinds = filled(raw["sheet"], sizes, 8)
    # a tree on its own gets this much of the light it had alone under the sky, and one deep in the forest less; measured against renders
    apart = np.hypot(*(stand[:, None, :2] - stand[None, :, :2]).transpose(2, 0, 1))
    crowd = np.clip(np.exp(-((apart / 7) ** 2)).sum(1) - 1, 0, 4) / 4
    light = 0.60 - 0.25 * crowd
    model["trees"] = {"turns": 8, "kinds": kinds, "stand": [[*(round(float(v), 2) for v in (*row, bright)), bits] for row, bright, bits in zip(stand, light, stages)]}
if (RAW / "far-trees.npz").exists():
    # the land across the bay: every tree there, what the pictures from above cover, and how the air between lightens what is far off
    raw = np.load(RAW / "far-trees.npz")
    stand = raw["stand"]
    stand = stand[np.lexsort((stand[:, 1] // 40, stand[:, 0] // 40, -stand[:, -1]))]  # those that can show from the plot first, and neighbours together, which zips better
    low, step = stand[:, :3].min(0), np.ptp(stand[:, :3], 0) / 65535
    packs["new"].table("far-place", np.column_stack([np.round((stand[:, :3] - low) / step), stand[:, 3]]).astype("u2"))
    packs["new"].table("far-looks", np.round(np.clip(np.column_stack([stand[:, 4:9] / 2, stand[:, 9]]), 0, 1) * 255).astype("u1"))
    import surroundings_air as air
    model["far"] = {"shown": [int(np.load(RAW / f"far-ground-{part}.npz")["shown"]) for part in ("square", "round")], "trees": {"turns": int(raw["turns"]), "kinds": filled(raw["sheet"], raw["sizes"], int(raw["turns"])), "near": int(stand[:, -1].sum()), "low": low.tolist(), "step": step.tolist()},
                    "square": np.load(RAW / "far-above-square.npz")["window"].tolist(), "round": np.load(RAW / "far-above-round.npz")["window"].tolist(), "air": list(air.AIR), "airlight": list(air.AIRLIGHT)}
model["tables"] = packs["new"].tables
for name, pack in packs.items():
    (OUT / ("shapes.bin" if name == "new" else f"shapes-{name}.bin")).write_bytes(gzip.compress(bytes(pack.data), 9, mtime=0))
# Every file is named after what is in it. A browser keeps files for a while, and would else put the pictures of one version on the shapes of another.
model["files"] = {}  # the name the page asks for: the name of the file, and its size for the progress bar
for file in sorted(OUT.iterdir()):
    if file.suffix in (".bin", ".webp"):
        if file.name.count(".") == 1:
            marked = OUT / f"{file.stem}.{hashlib.sha256(file.read_bytes()).hexdigest()[:10]}{file.suffix}"
            model["files"][file.name] = [marked.name, file.stat().st_size]
            file.replace(marked)
for file in OUT.iterdir():
    if file.suffix in (".bin", ".webp") and file.name not in {name for name, _ in model["files"].values()}:
        file.unlink()  # from an earlier version
(OUT / "model.json").write_text(json.dumps(model, separators=(",", ":")))
print(f"list {(OUT / 'model.json').stat().st_size / 1e3:.0f} kB")
for stage, pack in packs.items():
    print(f"shapes for {stage}: {len(gzip.compress(bytes(pack.data), 9)) / 1e6:.2f} MB, {len(pack.data) / 1e6:.2f} unzipped")
    for name, item in pack.items.items():
        print(f"  {name:18s} {item['points']:7d} points {item['corners'] // 3:7d} triangles")
