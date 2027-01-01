"""Where the new cabin stands, and the ground and the deck round it. The 3D model and the drawings both use this, so they show the same thing.

Axes as in new_cabin.json: x across (east is plus), t inland from the inside of the sea front. Heights are in metres above the finished floor.
`world(x, t)` gives metres east and north of the address point.
"""
import json
import math
from pathlib import Path

import numpy as np

import new_cabin as nc

ROOT = Path(__file__).resolve().parents[1]
site = json.loads((ROOT / "blender/site.json").read_text())
P = {k: np.array(v, float) for k, v in site["points"].items()}
scene = json.loads((ROOT / "web/public/data/scene.json").read_text())
grid = scene["terrain"]
E0, N0 = scene["property"]["easting"], scene["property"]["northing"]
_raw = np.fromfile(ROOT / "web/public/data/terrain.bin", "<f4").reshape(grid["height"], grid["width"])[::-1]
TOO_HIGH = 0.12  # the laser scan from 2013 lies so much over the ground, seen from the roofs and from stones on the lawn in the photos; the surface survey of 2026 and the national 1 m ground say the same
LAND = np.where(np.isfinite(_raw), _raw - TOO_HIGH, -0.7)
SHORE = dict(np.load(ROOT / "blender/shore.npz"))  # the shore as two of the photos show it: the steps, the rock and the stones there are finer than the national data. For the pictures only
# Bare ground as the open surface survey of spring 2026 has it (made from air photos, 25 cm between the heights, good to about 0.1 m): the yard as it is dug out now, the lawn, the bank by the annex.
# Its level is set so that it fits the roofs and the stones on the lawn.
AIR = dict(np.load(ROOT / "blender/ground_2026.npz"))
SURVEY = dict(np.load(ROOT / "blender/ground.npz")) if (ROOT / "blender/ground.npz").exists() else None  # its edges are 0
W0, S0 = grid["westCellCenterEasting"] - E0, grid["southCellCenterNorthing"] - N0
ACROSS = (P["MNE"] - P["MNW"])[:2] / np.linalg.norm((P["MNE"] - P["MNW"])[:2])
TO_SEA = np.array([-ACROSS[1], ACROSS[0]])
_front = float((P["FNE"][:2] - P["MN"][:2]) @ TO_SEA) - nc.WALL
ORIGIN = P["MN"][:2] + TO_SEA * _front

_deck, FLOOR, _store = nc.levels(site["boards"])
SEA_LEVEL = -FLOOR  # NN2000, good to about 0.1 m until it is measured
DECK, STORE = round(_deck - FLOOR, 3), round(_store - FLOOR, 3)
GRADE = -0.300  # the ground along the walls
PAVING = -0.030  # the paving by the doors
CABIN = (-nc.OUT, -nc.WALL, nc.OUT, nc.LONG + nc.WALL)
DECK_RING = [tuple(p) for p in nc.PLAN["deck"]["ring"]]
CORNER, _east = (DECK_RING[k] for k in nc.PLAN["deck"]["front"])  # the ends of the front edge
STORAGE = tuple(round(v + CORNER[k % 2], 3) for k, v in enumerate(nc.STORAGE["walls"]))  # x0, t0, x1, t1 outside
STORE_DOORS = [tuple(round(v + CORNER[0], 3) for v in door) for door in nc.STORAGE["doors"]]
assert CORNER[1] == _east[1], "the front of the deck has to be square with the cabin"
LAWN = STORE - 0.07
WALK = nc.PLAN["walk"]  # the path along the east side and the steps from it down to the yard
STEP = (WALK["level"] - (STORE - 0.05)) / WALK["risers"]
STEPS = [(round(WALK["landing"][1] - k * WALK["tread"], 3), round(WALK["level"] - k * STEP, 4)) for k in range(WALK["risers"])]  # the front edge of every step from the landing down, as (t, height of its top)
WALK_BOX = WALK["x"][0], STEPS[-1][0], WALK["x"][1], WALK["start"]
_AT_THE_DOOR = max(WALK["start"], min(q[1] for q in nc.PLAN["paving"] if q[0] > 0))  # where the paving by the front door begins, right behind the path
_room = nc.STORAGE.get("room")  # the room for the sewage tank, in the front east corner of the storage
if _room:
    ROOM = (CORNER[0] + _room["walls"][0] + _room["wall"], STORAGE[1] + nc.STORAGE["wall"], STORAGE[2] - nc.STORAGE["wall"], CORNER[1] + _room["walls"][1] - _room["wall"])  # inside its concrete walls
    ROOM_DOOR = tuple(round(v + CORNER[1], 3) for v in _room["door"])  # along t, in the east wall
    TANK = tuple(round(v + CORNER[k % 2], 3) for k, v in enumerate(_room["tank"]))
    YARD = STORAGE[2] + _room["yard"], STEPS[-1][0]  # the level ground outside its door goes so far east, and inland to the foot of the steps
PLACE = nc.PLAN["place"]  # the roofed place outdoors, its deck, and the stairs up to it
# The place has axes of its own, from its middle: u across, with the open side at the plus end, and v along, from the glass at one end to the stone wall at the other. It is turned
# from the cabin so that it stands parallel to the annex. Its deck and the stairs are in the axes of the cabin.
PLACE_BOX, PLACE_DECK = tuple(PLACE["walls"]), [tuple(p) for p in PLACE["deck"]]
_COS, _SIN = math.cos(math.radians(PLACE["turn"])), math.sin(math.radians(PLACE["turn"]))


def place_at(u, v):
    """From the axes of the place to those of the cabin."""
    return PLACE["centre"][0] + _COS * u + _SIN * v, PLACE["centre"][1] - _SIN * u + _COS * v


def in_place(x, t):
    """The other way round."""
    dx, dt = np.asarray(x, float) - PLACE["centre"][0], np.asarray(t, float) - PLACE["centre"][1]
    return _COS * dx - _SIN * dt, _SIN * dx + _COS * dt


def by_place(x, t):
    """How far a point is from the walls and posts of the place, 0 inside them."""
    return away(*in_place(x, t), PLACE_BOX)


PLACE_RING = [place_at(u, v) for u, v in ((PLACE_BOX[0], PLACE_BOX[1]), (PLACE_BOX[2], PLACE_BOX[1]), (PLACE_BOX[2], PLACE_BOX[3]), (PLACE_BOX[0], PLACE_BOX[3]))]
ANNEX_FLOOR = float(P["AWB"][2]) + 0.24  # the floor of the annex and of its porch
UP = round(float(P["DE"][2]) - FLOOR, 3)  # they are level with today's deck by the annex, so nobody has to take a step between the two
PLACE_EAVE = PLACE["clear"] + PLACE["beam"] + PLACE["roof"]  # the top of its roof over the walls, and at the ridge, both over its floor
PLACE_RIDGE = PLACE_EAVE + (PLACE_BOX[2] - PLACE_BOX[0]) / 2 * math.tan(math.radians(PLACE["pitch"]))
CLIMB = PLACE["stairs"]
CLIMB_STEP, CLIMB_TREAD = (UP - DECK) / CLIMB["risers"], (CLIMB["foot"] - CLIMB["top"]) / (CLIMB["risers"] - 1)
CLIMB_BOX = CLIMB["top"], CLIMB["from"], CLIMB["foot"], CLIMB["to"]
BANK = nc.PLAN["bank"]
PARCEL = [(a - scene["property"]["x"], b - scene["property"]["z"]) for a, b in scene["teig"]["polygons"][0]["exterior"][:-1]]  # the plot; in the file its last corner is the first one again


def world(x, t):
    x, t = np.asarray(x, float), np.asarray(t, float)
    return ORIGIN[0] + ACROSS[0] * x - TO_SEA[0] * t, ORIGIN[1] + ACROSS[1] * x - TO_SEA[1] * t


def own(px, py):
    dx, dy = np.asarray(px, float) - ORIGIN[0], np.asarray(py, float) - ORIGIN[1]
    return dx * ACROSS[0] + dy * ACROSS[1], -(dx * TO_SEA[0] + dy * TO_SEA[1])


def corners():
    """The named corners of the terrace, moved to where the new deck has them. For the parts of the model that know today's terrace by these names."""
    west, east = nc.PLAN["deck"]["front"]
    spots = {"T0": DECK_RING[max(east - 2, 0)], "T1": DECK_RING[east - 1], "T2": DECK_RING[east], "T3": DECK_RING[west]}
    return {name: np.array([*(float(v) for v in world(*p)), P[name][2]]) for name, p in spots.items()}


def _between(a, west, south, cell, px, py):
    c, r = (np.asarray(px, float) - west) / cell, (np.asarray(py, float) - south) / cell
    c0, r0 = np.clip(np.floor(c).astype(int), 0, a.shape[1] - 2), np.clip(np.floor(r).astype(int), 0, a.shape[0] - 2)
    u, v = np.clip(c - c0, 0, 1), np.clip(r - r0, 0, 1)
    return (a[r0, c0] * (1 - u) + a[r0, c0 + 1] * u) * (1 - v) + (a[r0 + 1, c0] * (1 - u) + a[r0 + 1, c0 + 1] * u) * v


def national(px, py):
    """Height above the sea in the national data from 2013, let down to where the ground is, at metres east and north of the address point."""
    return _between(LAND, W0, S0, 0.5, px, py)


def surveyed(px, py):
    """How much a survey of the plot lies above the national data, 0 where nothing is measured. See ground.py."""
    return _between(SURVEY["shift"], float(SURVEY["west"]), float(SURVEY["south"]), float(SURVEY["cell"]), px, py) if SURVEY else np.zeros(np.shape(px))


def _edge(x, t, ring):
    """How far a point is from the edge of an area, and whether it is inside it."""
    x, t = np.asarray(x, float), np.asarray(t, float)
    off, within = np.full(x.shape, np.inf), np.zeros(x.shape, bool)
    for (ax, at), (bx, bt) in zip(ring, [*ring[1:], ring[0]]):
        s = np.clip(((x - ax) * (bx - ax) + (t - at) * (bt - at)) / ((bx - ax) ** 2 + (bt - at) ** 2), 0, 1)
        off = np.minimum(off, np.hypot(x - ax - s * (bx - ax), t - at - s * (bt - at)))
        if at != bt:
            within ^= ((at > t) != (bt > t)) & (x < ax + (t - at) * (bx - ax) / (bt - at))
    return off, within


def beside(x, t, ring):
    """How far a point is from an area, 0 inside it."""
    off, within = _edge(x, t, ring)
    return np.where(within, 0.0, off)


def deep_in(x, t, ring):
    """How far inside an area a point is, 0 outside it."""
    off, within = _edge(x, t, ring)
    return np.where(within, off, 0.0)


def _bend(r2):
    return r2 * np.log(np.maximum(r2, 1e-12)) / 2


def _sheet(spots):
    """The smoothest surface through some (x, y, height)."""
    q = np.array(spots, float)
    edge = np.column_stack([np.ones(len(q)), q[:, :2]])
    full = np.block([[_bend(((q[:, None, :2] - q[None, :, :2]) ** 2).sum(-1)), edge], [edge.T, np.zeros((3, 3))]])
    return q[:, :2], np.linalg.solve(full, np.concatenate([q[:, 2], np.zeros(3)]))


def _sheet_at(spots, weights, x, y):
    """Its height at some places."""
    return weights[-3] + weights[-2] * x + weights[-1] * y + sum(w * _bend((x - a) ** 2 + (y - b) ** 2) for w, (a, b) in zip(weights, spots))


# where the ground lies lower today than in 2013. The gravelled yard behind the cabin is read off an air photo from 2026, and its height is judged from the sill of the back door.
# Under the deck the scan shows the garden terrace that was there before the deck; now the ground slopes up from the front edge to the cabin. Both are good to 0.2 or 0.3 m.
# The lawn between the deck and the boathouse runs right up to the rock, as the photos show it: with its 0.5 m grid the scan has a slope there.
LOWERED = [(part["ring"], part["side"], *_sheet(part["heights"])) for part in (site["back_yard"], site["under_deck"], site["boathouse_lawn"])]
# Under the decks by the annex it has to lie at least as low as their joists.
LOWERED += [(site[name], 4.0, np.zeros((0, 2)), np.array([P[corner][2] - 0.20, 0, 0])) for name, corner in (("lower_deck", "DE"), ("upper_deck", "DU"))]
# The rock beside today's porch rises almost straight up, which the scan rounds off: it lies up to 0.9 m higher than that. Measured in three of the photos, good to about 0.1 m.
RAISED = [(site["porch_rock"]["ring"], site["porch_rock"]["steep"], *_sheet(site["porch_rock"]["heights"]))]


def _judged(px, py):
    """How much the ground lies above the data from 2013 today, less than 0 where it lies lower, as far as the drone photos and older air photos show it."""
    px, py = np.broadcast_arrays(np.asarray(px, float), np.asarray(py, float))
    out = np.zeros(px.shape)
    for ring, side, spots, weights, up in [(*part, False) for part in LOWERED] + [(*part, True) for part in RAISED]:
        (x0, y0), (x1, y1) = np.min(ring, 0) - 3, np.max(ring, 0) + 3
        near = (px > x0) & (px < x1) & (py > y0) & (py < y1)
        if not near.any():
            continue
        x, y = px[near], py[near]
        level = _sheet_at(spots, weights, x, y) - national(x, y)
        out[near] = out[near] + np.clip(level - out[near], 0, side * deep_in(x, y, ring)) if up else np.minimum(out[near], level + side * beside(x, y, ring))
    return out


def _from_the_air(fade=2.0):
    """What the survey of 2026 adds to that, on its own grid. Round the ground it has seen the difference fades out over two metres."""
    seen, (h, w) = AIR["cm"] > -32768, AIR["cm"].shape
    x, y = np.meshgrid(float(AIR["west"]) + np.arange(w) * float(AIR["cell"]), float(AIR["south"]) + np.arange(h) * float(AIR["cell"]))
    add, known = np.where(seen, AIR["cm"] / 100 - national(x, y) - _judged(x, y), 0.0), seen * 1.0
    steps = round(fade / float(AIR["cell"]))
    for k in range(steps):
        total, count = (sum(np.pad(a, 1)[1 + i : 1 + i + h, 1 + j : 1 + j + w] for i in (-1, 0, 1) for j in (-1, 0, 1)) for a in (add * (known > 0), (known > 0) * 1.0))
        new = (known == 0) & (count > 0)
        add, known = np.where(new, total / np.maximum(count, 1), add), np.where(new, 1 - (k + 1) / steps, known)
    for _ in range(2):  # gravel and grass are smoother than the survey has them
        total, count = (sum(np.pad(a, 1)[1 + i : 1 + i + h, 1 + j : 1 + j + w] for i in (-1, 0, 1) for j in (-1, 0, 1)) for a in (add * (known > 0), (known > 0) * 1.0))
        add = np.where(known > 0, total / np.maximum(count, 1), 0)
    return add * known


_ADDED = _from_the_air()


def corrected(px, py):
    """How much the ground lies above the data from 2013 today: what a survey on the spot has found, or else what the survey from the air and the photos show."""
    px, py = np.broadcast_arrays(np.asarray(px, float), np.asarray(py, float))
    h, w = _ADDED.shape
    (x0, y0), cell = (float(AIR["west"]), float(AIR["south"])), float(AIR["cell"])
    on = (px > x0) & (px < x0 + (w - 1) * cell) & (py > y0) & (py < y0 + (h - 1) * cell)
    out = _judged(px, py) + np.where(on, _between(_ADDED, x0, y0, cell, px, py), 0)
    found = surveyed(px, py)
    return np.where(found == 0, out, found)


def sure_of_shore(px, py):
    """From 0 to 1: how sure the photos are of the height of the shore. Where they are, nothing else is asked."""
    return np.clip(_between(SHORE["sure"] / 250, float(SHORE["west"]), float(SHORE["south"]), float(SHORE["cell"]), px, py), 0, 1) * within_shore(px, py)


def shore(px, py):
    """How much the shore lies above the national data. Its heights come from the photos, so what the data is let down by is given back there."""
    return _between(SHORE["shift"], float(SHORE["west"]), float(SHORE["south"]), float(SHORE["cell"]), px, py) + TOO_HIGH * sure_of_shore(px, py)


def within_shore(px, py):
    """1 inside the grid of `shore`, 0 outside it."""
    s, (h, w) = SHORE, SHORE["shift"].shape
    return ((px > s["west"]) & (px < s["west"] + (w - 1) * s["cell"]) & (py > s["south"]) & (py < s["south"] + (h - 1) * s["cell"])) * 1.0


def today(x, t):
    """Height of today's ground."""
    p = world(x, t)
    return national(*p) + corrected(*p) + SEA_LEVEL


def away(x, t, box):
    x0, t0, x1, t1 = box
    return np.hypot(np.maximum(np.maximum(x0 - x, x - x1), 0), np.maximum(np.maximum(t0 - t, t - t1), 0))


ARRIVAL = nc.PLAN["arrival"]  # the path from the yard behind the cabin down to the front door
_run = np.array(ARRIVAL["run"], float)
_along = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(_run, axis=0).T))])
ARRIVAL_RISE = (float(today(*_run[-1])) - PAVING) / float(_along[-1])  # how steep it is


def _arrival(x, t):
    """How far a point is from the middle of that path, and how high the path is where it comes nearest."""
    off, high = np.full(np.shape(x), np.inf), np.zeros(np.shape(x))
    for (ax, at), (bx, bt), before in zip(_run, _run[1:], _along):
        long = math.hypot(bx - ax, bt - at)
        s = np.clip(((x - ax) * (bx - ax) + (t - at) * (bt - at)) / long**2, 0, 1)
        here = np.hypot(x - ax - s * (bx - ax), t - at - s * (bt - at))
        high = np.where(here < off, PAVING + ARRIVAL_RISE * (before + s * long), high)
        off = np.minimum(off, here)
    return off, high


def _by_the_boundary():
    """On a grid of 0.1 m round the cabin: how low the ground can go with a slope that starts just inside the boundary, and how far away the boundary is, less than 0 outside the plot."""
    ring = np.array([*PARCEL, PARCEL[0]])
    assert (np.hypot(*np.diff(ring, axis=0).T) > 0).all(), "the plot has a corner twice"
    x, t = own(*np.concatenate([a + (b - a) * np.arange(0, 1, 0.1 / max(np.hypot(*(b - a)), 0.1))[:, None] for a, b in zip(ring, ring[1:])]).T)
    close = (np.abs(x) < 16) & (t > -8) & (t < nc.LONG + 12)
    x, t = x[close], t[close]
    gx, gt = np.meshgrid(np.arange(-120, 121) / 10, np.arange(-40, round(nc.LONG * 10) + 81) / 10)
    high, low, far = today(x, t), [], []
    for px, pt in zip(gx, gt):
        off = np.hypot(px[:, None] - x, pt[:, None] - t)
        low.append((high - BANK["steepest"] * np.maximum(off - BANK["edge"], 0)).max(1))
        far.append(off.min(1))
    outside = beside(gx, gt, np.array(own(*np.array(PARCEL).T)).T) > 0
    return np.where(outside, 99, low), np.where(outside, -1, 1) * np.array(far)


FROM_BOUNDARY, TO_BOUNDARY = _by_the_boundary()


def to_boundary(x, t):
    """How far a point near the cabin is inside the boundary of the plot."""
    return _between(TO_BOUNDARY, -12, -4, 0.1, x, t)


_LONG, _WIDE, _TURN = CABIN[3] - CABIN[1], CABIN[2] - CABIN[0], math.pi / 2


def _round(x, t):
    """Where a point outside the cabin belongs on the way round it, from the front west corner. Along a wall it counts in metres, round a corner in radians."""
    x0, t0, x1, t1 = CABIN
    a, b = x - np.clip(x, x0, x1), t - np.clip(t, t0, t1)
    side, back = _LONG + _TURN, _LONG + 2 * _TURN + _WIDE
    return np.select([(a < 0) & (b == 0), (a < 0) & (b > 0), (a == 0) & (b > 0), (a > 0) & (b > 0), (a > 0) & (b == 0), (a > 0) & (b < 0), (a == 0) & (b < 0)],
                     [t - t0, _LONG + np.arctan2(b, -a), side + x - x0, side + _WIDE + np.arctan2(a, b), back + t1 - t, back + _LONG + np.arctan2(-b, a), back + side + x1 - x], back + side + _WIDE + np.arctan2(-a, -b))


def _out(u, off):
    """The other way: the point `off` metres straight out from there."""
    x0, t0, x1, t1 = CABIN
    ends = np.cumsum([0, _LONG, _TURN, _WIDE, _TURN, _LONG, _TURN, _WIDE, _TURN])
    k = np.clip(np.searchsorted(ends, u, "right") - 1, 0, 7)
    s = u - ends[k]
    angle = np.where(k % 2 == 1, s, 0) + k // 2 * _TURN  # 0 is straight out from the west wall
    x = np.select([k <= 1, k == 2, k <= 5, k == 6], [x0, x0 + s, x1, x1 - s], x0)
    t = np.select([k == 0, k <= 3, k == 4], [t0 + s, t1, t1 - s], t0)
    return x - np.cos(angle) * off, t + np.sin(angle) * off


def _beside_walls(t, off):
    """The level strip along the walls, with a little fall outward. It lies lower under the deck."""
    return np.interp(t, (-0.3, 2.0), (-0.57, GRADE)) - 0.02 * np.minimum(off, 1.0)


def _cut():
    """How deep the slope behind the cabin cuts into today's ground, by the way round the cabin and the distance from it."""
    u, off = np.meshgrid(np.arange(0, 2 * (_LONG + _WIDE) + 4 * _TURN + 0.05, 0.05), np.arange(0, 12.01, 0.05), indexing="ij")
    x, t = _out(np.minimum(u, 2 * (_LONG + _WIDE) + 4 * _TURN - 1e-6), off)
    old = today(x, t)
    cut = np.maximum(old - _beside_walls(t, off), 0)
    for k in range(round(BANK["strip"] / 0.05) + 1, off.shape[1]):
        up = old[:, k] - old[:, k - 1]
        rock = up > 1.1 * BANK["rise"] * 0.05  # what already stands steeper than the slope is taken for rock: a short face of 5:1 up to it
        cut[:, k] = np.maximum(cut[:, k - 1] + np.minimum(up - np.where(rock, 5, BANK["rise"]) * 0.05, 0), 0)
    return np.where(off > BANK["strip"], np.maximum(cut - 0.04, 0), cut)


CUT = _cut()


def _along_walk(x, t, old, new):
    """The ground by the path and the steps. East of them it is filled up or cut down to their edge. Between the steps and the storage it stays high, held by stones: lower ground there would count against the height of the cabin."""
    (x0, _, x1, _), first = WALK_BOX, STEPS[0][0]
    line = np.interp(t, *zip(*STEPS[::-1], (WALK["landing"][0], WALK["level"]), (WALK["start"], PAVING)))  # the path, and further down the front edges of the steps
    east, west = np.maximum(x - x1 - 0.18, 0), np.maximum(x0 - 0.08 - x, 0)
    bank = np.interp(t, (0.0, 1.0), (1.8, 0.6))  # stones by the landing and the steps, grass further up
    right = np.clip(old, line - 0.03 - bank * east, line + 0.02 + 2.2 * east)
    left = np.where(t > CABIN[1], np.maximum(new, line - 0.03 - west), np.minimum(new, line + 0.02 + 3.0 * west))
    return np.select([x > x1, x < x0], [right, left], line - np.where(t < first, STEP + 0.05, 0.10))


def _by_the_place(x, t, new):
    """Room for the roofed place, its deck and the stairs up to it. It stands in a cut in the slope: a ditch behind its back wall and in front of the glass leads the water off, and the stone
    wall stands right against the rock."""
    u, v = in_place(x, t)
    (u0, v0, u1, v1), ditch = PLACE_BOX, PLACE["ditch"]
    new = np.minimum(new, UP - 0.20 + 9.0 * np.maximum(away(u, v, PLACE_BOX) - 0.05, 0))
    low = UP - ditch["deep"]
    new = np.where(u < u0, np.minimum(new, low + 9.0 * away(u, v, (u0 - ditch["back"], v0 - ditch["glass"], u0, v1))), new)
    new = np.where(v < v0, np.minimum(new, low + 3.0 * away(u, v, (u0 - ditch["back"], v0 - ditch["glass"], u1, v0))), new)  # not as steep, for the light
    new = np.where(t > PLACE["as_today"], np.minimum(new, UP - 0.22 + 9.0 * np.maximum(beside(x, t, PLACE_DECK) - 0.05, 0)), new)
    line = DECK + CLIMB_STEP * (1 + (CLIMB["foot"] - x) / CLIMB_TREAD)  # the front edges of the steps
    return np.minimum(new, np.minimum(line - CLIMB_STEP - 0.22, UP - 0.22) + 4 * np.maximum(away(x, t, CLIMB_BOX) - 0.05, 0))


def surface(x, t):
    """What you stand on: the path and the steps on the east side, and the ground everywhere else."""
    level = np.interp(t, (WALK["landing"][0], WALK["start"]), (WALK["level"], PAVING))
    for edge, top in STEPS:
        level = np.where(np.asarray(t) < edge, top - STEP, level)
    return np.where(away(x, t, WALK_BOX) == 0, level, grade(x, t))


def grade(x, t):
    """The finished ground: a level strip round the cabin with a slope behind it, the lawn cut down in front of the storage doors."""
    x, t = np.asarray(x, float), np.asarray(t, float)
    old = today(x, t)
    off = away(x, t, CABIN)
    near = _beside_walls(t, off)
    down = np.where(off <= BANK["strip"], near, old - _between(CUT, 0, 0, 0.05, off, _round(x, t)))
    down = np.minimum(old, np.maximum(down, _between(FROM_BOUNDARY, -12, -4, 0.1, x, t)))
    new = np.where(old > near, down, np.where(t > -0.3, np.maximum(old, near - 0.5 * np.maximum(off - 1.0, 0)), old))
    for part in nc.PLAN["paving"]:
        new = np.minimum(new, PAVING - 0.07 + np.where(x < -nc.OUT, 9, 1) * away(x, t, part))  # the west side is rock, which can stand steep
    x0, t0, x1, t1 = STORAGE
    side = np.maximum(x0 - x, x - x1)  # filled up beside the storage to just under the beams of the deck
    fill = DECK - 0.53 - 0.02 * side - 0.5 * np.maximum(side - 1.2, 0) - 0.7 * np.maximum(t0 + 1.05 - t, 0)
    new = np.where((side > 0) & (t < CABIN[1]) & (t > t0) & (x < WALK["x"][0]), np.maximum(new, fill), new)
    new = np.minimum(new, DECK - 0.50 + np.where(x < STORAGE[0], 9, 4) * np.maximum(beside(x, t, DECK_RING) - 0.05, 0))  # room for the beams of the deck
    front, east = t0 - t, YARD[0] if _room else x1 + 0.10
    edge = np.interp(t, (t0 - 0.8, t0), (0.6, 2.2)) * np.maximum(x - east, 0)  # stones along the yard, grass further out
    lawn = LAWN - 0.02 * np.clip(front, 0, 2.2) + 0.35 * np.maximum(front - 2.2, 0) + 2.0 * np.maximum(front - 4.5, 0) + 3.0 * np.maximum(x0 - 0.10 - x, 0) + edge
    new = np.where(front > -0.05, np.minimum(new, lawn), new)
    if _room:  # by the door of the tank room, with a stone slope of 1:1 up to the lawn behind it
        new = np.where((x > x1 - 0.1) & (front <= -0.05), np.minimum(new, LAWN + np.hypot(edge, np.maximum(t - YARD[1], 0))), new)
    new = np.where((x > np.where(t > CABIN[1], CABIN[2], x1)) & (t > WALK_BOX[1]) & (t < _AT_THE_DOOR), _along_walk(x, t, old, new), new)
    new = np.where(x < CLIMB["foot"] + 1, _by_the_place(x, t, new), new)
    from_path, path = _arrival(x, t)
    beyond = np.maximum(from_path - ARRIVAL["wide"] / 2, 0)  # beside the path the ground goes up or down 1:1 to what is there
    free = (off > BANK["strip"]) & (np.minimum.reduce([away(x, t, part) for part in nc.PLAN["paving"]]) > 0) & (beyond < 3)
    return np.where(free, np.clip(new, path - beyond, path + beyond), new)


def stair():
    """The stair from the deck to the ground: its middle on the edge of the deck, the ways along and out, and (risers, height of one, whole height). There is one tread less than there are risers."""
    s = nc.PLAN["deck"]["stair"]
    a, b = np.array(DECK_RING[s["edge"]]), np.array(DECK_RING[(s["edge"] + 1) % len(DECK_RING)])
    along = (b - a) / np.linalg.norm(b - a)
    middle, out = a + along * s["at"], np.array([-along[1], along[0]])
    if beside(*(middle + out * 0.3), DECK_RING) == 0:
        out = -out
    drop = DECK - float(surface(*(middle + out * 1.4)))
    steps = max(1, math.ceil(drop / 0.19))
    return middle, along, out, steps, drop / steps, drop


def pipes():
    """The sewers as {name: (size, [(x, t, height of the inside of the bottom)])}. They fall evenly, and what is left over goes into the leg called `steep`. All but the main end in another pipe; the main ends in the tank."""
    plan, out = nc.PLAN["pipes"], {}
    for q in plan["runs"]:
        run, leg = [tuple(p) for p in q["run"]], lambda a, b: math.dist(a, b) / plan["fall"]
        if "into" in q:
            size, other = out[q["into"]]
            last = level_on(other, run[-1])
        else:
            last = STORE + _room["inlet"]
        z = [last]
        for a, b in zip(run[-2::-1], run[:0:-1]):
            z.append(z[-1] + leg(a, b))
        z = z[::-1]
        if "from" in q:
            z[0] = q["from"]
            for k in range(q["steep"]):
                z[k + 1] = z[k] - leg(run[k], run[k + 1])
        out[q["name"]] = q["size"], [(*p, round(h, 5)) for p, h in zip(run, z)]
    return out


def pump_pipe():
    """The pressure pipe from the pump to the road as [(x, t, height)]: over the tank and along the wall, then in the ground at the depth in the plan."""
    q = nc.PLAN["pipes"]["pump"]
    wall, high = STORAGE[2], STORE + _room["high"] + 0.10
    out = []
    for a, b in zip(q["run"], q["run"][1:]):
        if a[0] < wall < b[0]:
            out += [(*a, high), (*a, q["out"]), (wall + 0.4, a[1], q["out"])]
            continue
        inside = max(a[0], b[0]) < wall
        steps = 1 if inside else max(1, round(math.dist(a, b)))
        for k in range(steps):
            x, t = (a[i] + (b[i] - a[i]) * k / steps for i in (0, 1))
            out.append((x, t, high if inside else round(float(grade(x, t)) - q["depth"], 3)))
    x, t = q["run"][-1]
    return [*out, (x, t, round(float(grade(x, t)) - q["depth"], 3))]


def pipe_lines():
    """Every pipe as (kind, how thick it is drawn, [(x, t, height)]), with the ends that come down from the rooms. For the views that look through the ground."""
    plan, out = {q["name"]: q for q in nc.PLAN["pipes"]["runs"]}, []
    for name, (size, run) in pipes().items():
        (x, t, z), up = run[0], size / 2
        top = {"annex": ANNEX_FLOOR - FLOOR, "stack": 1.5}.get(name, 0.02)
        start = [(x, t, top + up)]
        if "under_floor" in plan[name]:  # from the toilet it hangs under the floor as far as the outer wall, and goes down there
            (x0, t0), (x1, t1) = plan[name]["under_floor"]
            high = plan[name]["hangs"] + up
            start = [(x0, t0, top + up), (x0, t0, high), (x1, t1, high - math.dist((x0, t0), (x1, t1)) / nc.PLAN["pipes"]["fall"])]
        out.append(("sewer", size * 0.9, [*start, *((a, b, c + up) for a, b, c in run)]))
    run = pump_pipe()
    out.append(("pressure", 0.075, run))
    dry = [(x + 0.30, t, z) for x, t, z in run if t > -0.5 and x > 4]  # the water comes in the same trench
    _, t, z = min(dry, key=lambda p: abs(p[1] - 8.6))
    out.append(("water pipe", 0.06, [q for q in dry[::-1] if q[1] >= t] + [(2.9, t, z), (2.9, t, 0.02)]))
    return out


def level_on(run, p):
    """The height of a pipe at the point of it nearest to p."""
    best = (9e9, 0.0)
    for a, b in zip(run, run[1:]):
        s = np.clip(((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / max((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2, 1e-9), 0, 1)
        best = min(best, (math.hypot(p[0] - a[0] - s * (b[0] - a[0]), p[1] - a[1] - s * (b[1] - a[1])), a[2] + s * (b[2] - a[2])))
    assert best[0] < 0.02, f"a pipe ends {best[0]:.2f} m beside the one it should go into, at {p}"
    return float(best[1])


def rails():
    """The railings of the deck as lines of corners, with a gap for the stair."""
    s, count = nc.PLAN["deck"]["stair"], len(DECK_RING)
    lines = []
    for run in nc.PLAN["deck"]["rails"]:
        line = [np.array(DECK_RING[run[0]])]
        for k, n in zip(run, run[1:]):
            a, b = np.array(DECK_RING[k]), np.array(DECK_RING[n])
            if k == s["edge"] and n == (k + 1) % count:
                u = (b - a) / np.linalg.norm(b - a)
                lines.append([*line, a + u * (s["at"] - s["width"] / 2)])
                line = [a + u * (s["at"] + s["width"] / 2)]
            line.append(b)
        lines.append(line)
    return [line for line in lines if len(line) > 2 or math.dist(*line) > 0.1]  # nothing where the stair is right by the corner
