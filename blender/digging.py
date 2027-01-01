"""What has to be dug and blasted for the new cabin, and what has to be filled up again. The 3D model, the web page and the drawings all use this.

Nobody has looked into the ground yet. It is taken for bedrock with a thin layer of soil: see `rock`. Test pits or a few holes with an iron bar will show how right that is.

Axes as in new_cabin.json: x across (east is plus), t inland from the inside of the sea front, heights above the finished floor.
"""
import numpy as np

import new_cabin as nc
from new_site import CABIN, CLIMB_BOX, FLOOR, GRADE, PLACE_BOX, PLACE_DECK, STORAGE, STORE, UP, away, beside, grade, own, pipes, pump_pipe, site, today, world

SOIL = 0.20  # soil and roots over the rock
GRAVEL = 0.30  # broken rock and gravel over it in the yard behind the cabin
ROCK_SIDE, SOIL_SIDE = 10.0, 1.0  # how steep the sides stand, in metres up for every metre out
PIT, FLOOR_LOW = -0.570, -0.370  # under the cabin: the bottom of the digging, and the top of the crushed stone on it
STRIP_LOW = -1.100  # the underside of the foundation of the cabin
STORE_PIT, STORE_LOW = STORE - 0.400, STORE - 0.250  # the same two under the storage
PLACE_PIT = UP - 0.30  # under the roofed place outdoors: 10 cm of crushed stone on the rock, and the slab on that
ROOM_CABIN, ROOM_STORE, ROOM_PLACE = 0.6, 0.8, 0.3  # space to work in beside the walls
RING_OUT = nc.OUT - 0.068  # the outside of the ring wall, flush with the wind barrier
THICKEST = 3.0  # what the darkest colour on the page stands for, in metres of rock
SWELL_ROCK, SWELL_SOIL, LORRY = 1.6, 1.25, 10.0  # how much more room it takes when it is loose, and what a lorry holds, m3

_yard = np.array(own(*np.array(site["back_yard"]["ring"], float).T)).T


def rock(x, t):
    """The top of the bedrock, as it is assumed to lie."""
    x, t = np.asarray(x, float), np.asarray(t, float)
    return today(x, t) - np.where(beside(x, t, _yard) == 0, GRAVEL, SOIL)


def _dug(x, t, bottom, off):
    """The side of a digging with this bottom, `off` metres outside it: steep in the rock, and a slope in the soil on top of it."""
    top = np.maximum(rock(x, t), bottom)
    out = (top - bottom) / ROCK_SIDE
    return np.where(off <= out, bottom + ROCK_SIDE * off, top + SOIL_SIDE * (off - out))


def pipe_floor(x, t):
    """The bottom of the trenches for the sewer from the annex and the pressure pipe to the road, half a metre wide with sides of 5:1. High where there is none."""
    x, t = np.asarray(x, float), np.asarray(t, float)
    out = np.full(np.broadcast(x, t).shape, 99.0)
    pump = pump_pipe()
    first = next(k for k, q in enumerate(pump) if q[0] > STORAGE[2])
    for run in (pipes()["annex"][1][1:], pump[first:]):  # the first leg from the annex hangs under its floor
        for (ax, at, az), (bx, bt, bz) in zip(run, run[1:]):
            s = np.clip(((x - ax) * (bx - ax) + (t - at) * (bt - at)) / ((bx - ax) ** 2 + (bt - at) ** 2), 0, 1)
            off = np.hypot(x - ax - s * (bx - ax), t - at - s * (bt - at))
            out = np.minimum(out, az + s * (bz - az) - 0.10 + 5 * np.maximum(off - 0.25, 0))
    return out


def pit(x, t, storage=True, trenches=True):
    """The bottom of the digging, with the trenches for the pipes or without them."""
    x, t = np.asarray(x, float), np.asarray(t, float)
    cabin = _dug(x, t, PIT, np.maximum(away(x, t, CABIN) - ROOM_CABIN, 0))
    rim = np.abs(np.maximum(np.maximum(-RING_OUT - x, x - RING_OUT), np.maximum(-nc.WALL + 0.068 - t, t - nc.LONG - nc.WALL + 0.068)) + 0.15)  # from the middle of the ring wall
    trench = _dug(x, t, STRIP_LOW - 0.15, np.maximum(rim - 0.50, 0))
    store = _dug(x, t, STORE_PIT, np.maximum(away(x, t, STORAGE) - ROOM_STORE, 0))
    place = _dug(x, t, PLACE_PIT, np.maximum(away(x, t, PLACE_BOX) - ROOM_PLACE, 0))
    return np.minimum.reduce([today(x, t), grade(x, t), cabin, trench, place, *([pipe_floor(x, t)] if trenches else []), *([store] if storage else [])])


UNDERCUT = ROOM_STORE + (STRIP_LOW - 0.15 - STORE_PIT) / ROCK_SIDE  # so far from the storage the foundation of the cabin stands on ground that is filled up again


def filled(x, t):
    """How high it is filled up again with crushed stone and earth, before anything is built on it."""
    x, t = np.asarray(x, float), np.asarray(t, float)
    return np.where(away(x, t, STORAGE) == 0, STORE_LOW, np.where(away(x, t, CABIN) == 0, FLOOR_LOW, grade(x, t)))


def dug(x, t):
    """How far under today's ground the bottom of the digging lies, measured straight into the slope. Without the trenches for the pipes."""
    e = 0.05
    steep = np.hypot(today(x + e, t) - today(x - e, t), today(x, t + e) - today(x, t - e)) / (2 * e)
    return (today(x, t) - pit(x, t, trenches=False)) / np.sqrt(1 + steep**2)


def amounts(step=0.05, trenches=True):
    """Cubic metres in the ground: rock and soil out, and what goes in again, with the loads for a lorry."""
    x, t = np.meshgrid(np.arange(-13, 12, step), np.arange(-13, nc.LONG + 7, step))
    old, hard, dug, new = today(x, t), rock(x, t), pit(x, t, trenches=trenches), filled(x, t)
    whole = lambda a: float(np.sum(np.maximum(a, 0)) * step * step)
    out = {"rock": whole(np.minimum(hard, old) - dug), "soil": whole(old - np.maximum(dug, np.minimum(hard, old))), "fill": whole(new - dug), "deepest": float(np.max(old - dug)), "area": float(np.sum(old - dug > 0.03) * step * step)}
    out["loads"] = (out["rock"] * SWELL_ROCK + out["soil"] * SWELL_SOIL) / LORRY
    return out


def shares(step=0.05):
    """The same for the storage with the tank room, for the cabin, and for the roofed place with its deck and stairs, without the trenches for the pipes. What is left over is by the deck, the path and the slope."""
    x, t = np.meshgrid(np.arange(-13, 12, step), np.arange(-13, nc.LONG + 7, step))
    old, low, new = today(x, t), pit(x, t, trenches=False), filled(x, t)
    hard = np.minimum(rock(x, t), old)
    store = away(x, t, STORAGE) <= ROOM_STORE + 0.4
    place = (np.minimum.reduce([away(x, t, PLACE_BOX), beside(x, t, PLACE_DECK), away(x, t, CLIMB_BOX)]) <= ROOM_PLACE + 0.3) & (x < CLIMB_BOX[2])
    out = {}
    for name, where in (("storage", store), ("cabin", (away(x, t, CABIN) <= ROOM_CABIN + 0.45) & ~store), ("place", place & ~store)):
        whole = lambda a: float(np.sum(np.maximum(a, 0)[where]) * step * step)
        out[name] = {"rock": whole(hard - low), "soil": whole(old - np.maximum(low, hard)), "fill": whole(new - low), "deepest": float(np.max((old - low)[where]))}
    return out


def cut_out(keep, values):
    """The part of a grid where `keep` is above 0, cut off along the line where it is 0: its points as rows of `values`, and its faces as lists of points, with what is up in x and t turned up in the world."""
    rows, cols = keep.shape
    points, faces, cuts = [list(v) for v in values.reshape(-1, values.shape[-1])], [], {}

    def between(i, j):
        key = i, j = min(i, j), max(i, j)
        if key not in cuts:
            share = keep.flat[i] / (keep.flat[i] - keep.flat[j])
            cuts[key] = len(points)
            points.append([a + (b - a) * share for a, b in zip(points[i], points[j])])
        return cuts[key]

    for r, c in np.argwhere(np.maximum.reduce([keep[:-1, :-1], keep[:-1, 1:], keep[1:, 1:], keep[1:, :-1]]) > 0):
        ring, kept = [r * cols + c, r * cols + c + 1, (r + 1) * cols + c + 1, (r + 1) * cols + c], []
        for i, j in zip(ring, ring[1:] + ring[:1]):
            if keep.flat[i] > 0:
                kept.append(i)
            if (keep.flat[i] > 0) != (keep.flat[j] > 0):
                kept.append(between(i, j))
        if len(kept) > 2:
            faces.append(kept[::-1])  # t goes the other way than north
    return np.array(points), faces


def blocks(step=0.2):
    """What goes out and what comes in, as closed bodies for the page: (points in metres east, north and above the sea with how thick it is there, triangles)."""
    x, t = np.meshgrid(np.arange(-12.6, 10 + step / 2, step), np.arange(-11, nc.LONG + 6, step))
    old, low, new = today(x, t), pit(x, t, trenches=False), filled(x, t)
    hard = np.minimum(rock(x, t), old)
    out = {}
    for name, top, bottom, least in (("soil", old, np.maximum(low, hard), 0.02), ("rock", hard, low, 0.03), ("fill", new, np.minimum(low, new), 0.05)):
        points, faces = cut_out(top - bottom - least, np.stack([x, t, top, bottom], -1))
        used, index = np.unique(np.concatenate(faces), return_inverse=True)
        ends = np.cumsum([len(q) for q in faces])[:-1]
        fans = np.array([(q[0], q[k], q[k + 1]) for q in np.split(index, ends) for k in range(1, len(q) - 1)])
        x_, t_, high, deep = points[used].T
        px, py = world(x_, t_)
        edges = np.sort(np.concatenate([fans[:, [0, 1]], fans[:, [1, 2]], fans[:, [2, 0]]]), 1)
        way = np.concatenate([fans[:, [0, 1]], fans[:, [1, 2]], fans[:, [2, 0]]])
        _, back, count = np.unique(edges, axis=0, return_inverse=True, return_counts=True)
        rim, n = way[count[back.ravel()] == 1], len(used)  # the sides, along the outer edge
        sides = np.concatenate([np.stack([rim[:, 1], rim[:, 0], rim[:, 0] + n], 1), np.stack([rim[:, 1], rim[:, 0] + n, rim[:, 1] + n], 1)])
        out[name] = np.concatenate([np.stack([px, py, level + FLOOR, high - deep], 1) for level in (high, deep)]).astype("f4"), np.concatenate([fans, fans[:, ::-1] + n, sides]).astype("u4")
    return out


assert GRADE > PIT
if __name__ == "__main__":
    for name, part in {"all, with the trenches for the pipes": amounts(), "all, without them": amounts(trenches=False), **shares()}.items():
        print(f"{name:36s}", ", ".join(f"{k} {v:.1f}" for k, v in part.items()))
