"""The cabin drawn from the numbers in design.py: plans in (t, x), sections and fronts. Every scale uses the same shapes."""
import math

import numpy as np

import design as d
from sheet import BLUE, num

STEEL = "#5b6770"  # steel beams and posts

HALF, OUT, LONG, WALL, COS, SLOPE = d.HALF, d.OUT, d.LONG, d.WALL, d.COS, d.SLOPE
ROOMS = {"Living room and kitchen": "Stue / kjøkken", "Hall": "Entré", "Bathroom": "Bad / vask", "Bedroom 1": "Soverom 1", "Bedroom 2": "Soverom 2", "Bedroom 3": "Soverom 3", "Corridor": "Gang"}
FIXED = {"counter", "tall", "sink", "hob", "basin", "toilet", "shower", "washer", "wardrobe"}


def room_name(name):
    """The Norwegian name on the drawings. A name that is not in the list is written as it is."""
    return ROOMS.get(name, name)


area = d.ring_area
F = d.FRONT


def above(z, n=2):
    """A height as metres above the sea."""
    return "c+" + num(z - d.SEA_LEVEL, n)


def swings(h):
    """A door goes down to the floor."""
    return h["sill"] < 0.05


def along_walls(x):
    """Where a line along the cabin at x meets the inner walls, with both ends."""
    return sorted({0.0, LONG, *[q for w in d.PLAN["partitions"] if w["box"][0] <= x <= w["box"][2] for q in (w["box"][1], w["box"][3]) if q < LONG]})


def across_walls(t):
    return sorted({-HALF, HALF, *[q for w in d.PLAN["partitions"] if w["box"][1] <= t <= w["box"][3] for q in (w["box"][0], w["box"][2])]})


def plain(side, lo=0.0, hi=LONG):
    """The middle of the longest piece of a wall without a window or a door."""
    edges = [lo, *[q for h in sorted(holes(side), key=lambda h: h["from"]) for q in (h["from"], h["to"]) if lo < q < hi], hi]
    free = [(a, b) for a, b in zip(edges, edges[1:]) if not any(h["from"] < (a + b) / 2 < h["to"] for h in holes(side))]
    a, b = max(free, key=lambda q: q[1] - q[0])
    return (a + b) / 2


def room_at(x, t):
    from shapely.geometry import Point, Polygon

    return next((q for q in d.PLAN["rooms"] if Polygon(q["ring"]).contains(Point(x, t))), None)


flip = lambda ring: [(t, x) for x, t in ring]  # (x, t) as in the model to (t, x) as on the sheet

# ---- plans ----


def holes(side):
    return d.PLAN["openings"][side]


def outer_walls(v, level="ground", tags=True, tint="insulation"):
    """The outer walls cut 1.2 m above the floor, with windows and doors. `v` has t to the right and x up."""
    runs = {"west": (-OUT, 1, -WALL, LONG + WALL), "east": (OUT, -1, -WALL, LONG + WALL), "back": (LONG + WALL, -1, -HALF, HALF)}

    def spot(side, along, deep):
        face, s = runs[side][0], runs[side][1]
        return (along, face + s * deep) if side != "back" else (face + s * deep, along)

    for side in runs:
        a, b = runs[side][2:]
        gaps = sorted((h["from"], h["to"]) for h in holes(side)) if level == "ground" else ([d.LOFT_WINDOW["from"], d.LOFT_WINDOW["to"]],) if side == "back" else []
        at = a
        for g0, g1 in [*gaps, (b, None)]:
            v.shape([spot(side, q, e) for q, e in ((at, 0), (g0, 0), (g0, WALL), (at, WALL))], "cut", tint)
            for e in (0.068, WALL - 0.025):
                v.line([spot(side, at, e), spot(side, g0, e)], "faint")
            at = g1
        for h in (holes(side) if level == "ground" else [d.LOFT_WINDOW] if side == "back" else []):
            p, q = h["from"], h["to"]
            v.shape([spot(side, *c) for c in ((p, 0), (q, 0), (q, WALL), (p, WALL))], "thin", "white")
            if not swings(h):
                v.shape([spot(side, *c) for c in ((p, 0.075), (q, 0.075), (q, 0.175), (p, 0.175))], "thin", "white")
                v.line([spot(side, p, 0.125), spot(side, q, 0.125)], "edge")
            else:
                leaves = [(p, 1, q - p)] if h.get("door") else [(p, 1, (q - p) / 2), (q, -1, (q - p) / 2)]
                inward = 1 if h.get("door") else -1
                for hinge, way, wide in leaves:
                    depth = 0.175 if inward == 1 else 0.075
                    tip = spot(side, hinge, depth + inward * wide)
                    v.line([spot(side, hinge, depth), tip], "edge")
                    pts = [spot(side, hinge + way * wide * math.sin(k * math.pi / 24), depth + inward * wide * math.cos(k * math.pi / 24)) for k in range(13)]
                    v.line(pts, "thin")
            if tags:
                c = spot(side, (p + q) / 2, -0.42)
                v.circle(c, 3.0 / v.k, "thin", "white")
                v.text(c, h["code"], 1.9, face="B")
    if level != "ground":
        v.shape(flip([(-OUT, -WALL), (OUT, -WALL), (OUT, 0), (-OUT, 0)]), "cut", tint)
        return
    for s in (-1, 1):
        v.box(-WALL, F if s > 0 else -OUT, 0, OUT if s > 0 else -F, "cut", tint)
    v.box(-0.20, -F, -0.06, F, "thin", "white")
    for x, wide in d.FRONT_POSTS:
        v.box(-0.20, x - wide / 2, -0.06, x + wide / 2, "edge", "timber")
    v.line([(-0.13, -F), (-0.13, F)], "edge")
    if tags:
        c = (-0.62, 0.66)
        v.circle(c, 3.0 / v.k, "thin", "white")
        v.text(c, "GF", 1.9, face="B")


def inner_walls(v, tint="wall", doors=True, bearing=("wall", "tile")):
    """Partitions; those that carry the loft are darker."""
    for q in d.PLAN["partitions"]:
        x0, t0, x1, t1 = q["box"]
        tone = bearing[0] if q.get("bearing") else bearing[1]
        lengthwise = t1 - t0 > x1 - x0
        a, b = (t0, t1) if lengthwise else (x0, x1)
        at = a
        gaps = q.get("doors", []) if doors else []
        put = (lambda p, r: v.box(p, x0, r, x1, "edge", tone)) if lengthwise else (lambda p, r: v.box(t0, p, t1, r, "edge", tone))
        for g in gaps:
            put(at, g["from"])
            at = g["to"]
            hinge, other = g[g["hinge"]], g["to" if g["hinge"] == "from" else "from"]
            face = (x1 if g["into"] > 0 else x0) if lengthwise else (t1 if g["into"] > 0 else t0)
            wide, way = abs(other - hinge), 1 if other > hinge else -1
            pts = [(hinge + way * wide * math.sin(k * math.pi / 24), face + g["into"] * wide * math.cos(k * math.pi / 24)) for k in range(13)]
            if not lengthwise:
                pts = [(y, x) for x, y in pts]
            first = (hinge, face) if lengthwise else (face, hinge)
            v.line([first, pts[0]], "edge")
            v.line(pts, "thin")
        put(at, b)


def furniture(v, kinds=None, pen="faint"):
    for q in d.PLAN["furniture"]:
        if q["kind"] in ("pendant", "rug") or (kinds and q["kind"] not in kinds):
            continue
        x0, t0, x1, t1 = q["box"]
        fixed = q["kind"] in FIXED
        v.box(t0, x0, t1, x1, "thin" if fixed else pen, "soft" if fixed and q["kind"] not in ("sink", "hob") else None)
        if q["kind"] == "shower":
            v.line([(t0, x0), (t1, x1)], "faint")
            v.line([(t0, x1), (t1, x0)], "faint")
        if q["kind"] in ("bed", "bunk"):
            v.line([(t0 + 0.0, x0), (t1, x1)], "faint")
    x0, t0, x1, t1 = d.PLAN["stove"]
    v.box(t0, x0, t1, x1, "edge", "steel")


def deck_plan(v, boards=True, fill="deck", pen="edge"):
    from shapely.geometry import LineString, Polygon

    ring = flip(d.DECK_RING)
    v.shape(ring, pen, fill)
    if boards:
        shape = Polygon(ring)
        for t in np.arange(min(q[0] for q in ring) + 0.05, max(q[0] for q in ring), 0.145 * 2):
            cut = shape.intersection(LineString([(t, -8), (t, 5)]))
            for part in getattr(cut, "geoms", [cut]):
                if part.geom_type == "LineString" and part.length > 0.05:
                    v.line(part.coords, "faint")


def storage_plan(v, pen="cut", fill="concrete", doors=True, steel=True):
    """The storage and the tank room in its corner. With `doors` also the insulation, the door leaves and the tank."""
    x0, t0, x1, t1 = d.STORAGE
    w, c, e = d.STORE_WALL, d.ROOM_WALL, d.ROOM_LINING
    a0, b0, a1, b1 = d.ROOM
    hall = [(t0 + w, x0 + w), (t1 - w, x0 + w), (t1 - w, x1 - w), (b1 + c, x1 - w), (b1 + c, a0 - c), (t0 + w, a0 - c)]
    tank = [(b0, a0), (b1, a0), (b1, a1), (b0, a1)]
    v.shape([(t0, x0), (t1, x0), (t1, x1), (t0, x1)], pen, fill, True, [hall, tank])
    if doors:
        if d.STORE_LINING:
            v.box(t1 - w - d.STORE_LINING, x0 + w, t1 - w, x1 - w, "thin", "eps")
        v.shape(tank, "thin", "eps", True, [[(b0 + e, a0 + e), (b1 - e, a0 + e), (b1 - e, a1 - e), (b0 + e, a1 - e)]])
    if d.STEEL_T is not None and steel:
        for off in (-d.HEB["wide"] / 2, d.HEB["wide"] / 2):
            v.line([(d.STEEL_T + off, x0 + w), (d.STEEL_T + off, a0 - c)], "hidden")
    p, q = d.ROOM_DOOR
    v.box(p, a1 - (e if doors else 0), q, x1, "edge", "white")
    if doors:
        hinge, way = (p, 1) if d.nc.STORAGE["room"]["hinge"] == "from" else (q, -1)
        v.line([(hinge, x1), (hinge, x1 + q - p)], "edge")
        v.line([(hinge + way * (q - p) * math.sin(k * math.pi / 24), x1 + (q - p) * math.cos(k * math.pi / 24)) for k in range(13)], "thin")
        v.box(d.TANK[1], d.TANK[0], d.TANK[3], d.TANK[2], "edge", "soft")
    for a, b in d.STORE_DOORS:
        v.box(t0, a, t0 + w, b, "edge", "white")
        if doors:
            half = (b - a) / 2
            for hinge, way in ((a, 1), (b, -1)):
                pts = [(t0 - half * math.cos(k * math.pi / 24), hinge + way * half * math.sin(k * math.pi / 24)) for k in range(13)]
                v.line([(t0, hinge), pts[0]], "edge")
                v.line(pts, "thin")


# ---- sections ----


def under(x):
    """The underside of the rafters."""
    return d.lining(x) + 0.062 / COS


ROOF_PARTS = [(0.0, 0.014, "board", HALF), (0.014, 0.062, "insulation", HALF), (0.062, 0.260, "insulation", OUT - 0.077), (0.260, 0.269, "board", None), (0.269, 0.305, "white", None), (0.305, 0.320, "board", None), (0.320, 0.325, "wall", None)]


def roof_across(v, beam=True, fine=False):
    end = OUT + d.OVER_SIDE
    z = lambda off, x: d.lining(x) + off / COS
    for s in (-1, 1):
        band = lambda a, b, x0, x1: [(s * x0, z(a, x0)), (s * x1, z(a, x1)), (s * x1, z(b, x1)), (s * x0, z(b, x0))]
        v.shape(band(0.062, 0.260, OUT - 0.077, end - 0.022), "edge", "timber")  # the rafter tail
        for a, b, tone, reach in ROOF_PARTS:
            v.shape(band(a, b, 0, reach or end), "thin", tone)
        if fine:
            v.line([(s * 0, z(0.062, 0)), (s * HALF, z(0.062, HALF))], "membrane")
            zig(v, [(s * 0.1, z(0.161, 0.1)), (s * (OUT - 0.1), z(0.161, OUT - 0.1))], 0.198)
        v.shape([(s * (end - 0.022), z(0.050, end)), (s * end, z(0.050, end)), (s * end, z(0.325, end)), (s * (end - 0.022), z(0.325, end))], "edge", "clad")
        v.line([(s * x, z(0.325, x)) for x in (0, end)], "cut")
        v.line([(s * x, z(0.0, x)) for x in (0, HALF)], "cut")
        v.line([(s * end, z(0.05, end)), (s * end, z(0.325, end))], "cut")
    if fine:
        v.shape([(-0.15, d.RIDGE - 0.03), (0, d.RIDGE + 0.05), (0.15, d.RIDGE - 0.03), (0.15, d.RIDGE - 0.01), (0, d.RIDGE + 0.07), (-0.15, d.RIDGE - 0.01)], "edge", "wall")
    if beam:
        w, h = d.RIDGE_BEAM
        v.box(-w / 2, d.BEAM_LOW, w / 2, d.BEAM_LOW + h, "cut", "timber")
        v.line([(-w / 2, d.BEAM_LOW), (w / 2, d.BEAM_LOW + h)], "thin")
        v.line([(w / 2, d.BEAM_LOW), (-w / 2, d.BEAM_LOW + h)], "thin")


def zig(v, run, tall, pen="faint", gap=2.2):
    """The zigzag for insulation, along a line and `tall` metres high."""
    (x0, y0), (x1, y1) = run
    long = math.hypot(x1 - x0, y1 - y0)
    ux, uy = (x1 - x0) / long, (y1 - y0) / long
    n = max(2, int(long * v.k / gap))
    pts = [(x0 + ux * long * k / n - uy * tall / 2 * (1 if k % 2 else -1), y0 + uy * long * k / n + ux * tall / 2 * (1 if k % 2 else -1)) for k in range(n + 1)]
    v.line(pts, pen)


WALL_PARTS = [(0.0, 0.022, "clad"), (0.022, 0.068, "white"), (0.068, 0.077, "board"), (0.077, 0.275, "insulation"), (0.275, 0.286, "board"), (0.286, 0.300, "board")]


def wall_cut(v, face, s, top, hole=None, fine=False, low=0.028):
    """An outer wall cut through; `s` is +1 if outside is towards larger numbers. `top(e)` is its height e metres in from the face."""
    at = lambda e: face - s * e
    parts = [(None, None)] if hole is None else [(None, hole["sill"]), (hole["head"], None)]
    for a, b in parts:
        for e0, e1, tone in WALL_PARTS:
            foot = a if a is not None else (-0.030 if e1 <= 0.077 else low if e1 <= 0.275 else 0.0)
            if b is not None and b <= foot + 0.01:
                continue
            up = lambda e: b if b is not None else top(e)
            v.shape([(at(e0), foot), (at(e1), foot), (at(e1), up(e1)), (at(e0), up(e0))], "thin", tone)
        foot = a if a is not None else 0.0
        if fine and (b is None or b > foot + 0.1):
            high = b if b is not None else top(0.17)
            zig(v, [(at(0.176), foot + 0.05), (at(0.176), high - 0.05)], 0.198)
            v.line([(at(0.275), foot), (at(0.275), high)], "membrane")
        for e in (0.0, WALL):
            v.line([(at(e), foot if e else (a if a is not None else -0.030)), (at(e), b if b is not None else top(e))], "cut")
    if hole is None or hole["sill"] > 0.05:
        v.shape([(at(0.077), -0.020), (at(0.275), -0.020), (at(0.275), low), (at(0.077), low)], "edge", "timber")
        v.shape([(at(0.077), top(0.077) - 0.0), (at(0.275), top(0.275)), (at(0.275), top(0.275) - 0.096), (at(0.077), top(0.275) - 0.096)], "edge", "timber")
    if hole:
        z0, z1 = max(hole["sill"], 0.0), hole["head"]
        v.shape([(at(0.077), z1), (at(0.275), z1), (at(0.275), z1 + 0.198), (at(0.077), z1 + 0.198)], "edge", "timber")
        for a, b in ((z0, z0 + 0.06), (z1 - 0.06, z1)):
            v.shape([(at(0.075), a), (at(0.175), a), (at(0.175), b), (at(0.075), b)], "edge", "timber")
        v.shape([(at(0.110), z0 + 0.06), (at(0.140), z0 + 0.06), (at(0.140), z1 - 0.06), (at(0.110), z1 - 0.06)], "thin", "glass")
        if z0 > 0.05:
            v.line([(at(-0.035), z0 - 0.02), (at(0.075), z0 + 0.012)], "edge")


def foot_cut(v, face, s, fine=False, drain=True):
    """Ring wall, strip footing, edge insulation and drain below an outer wall."""
    at = lambda e: face - s * e
    ring = lambda e0, e1, z0, z1: [(at(e0), z0), (at(e1), z0), (at(e1), z1), (at(e0), z1)]
    v.shape(ring(-0.032, 0.468, d.STRIP_LOW, d.STRIP_TOP), "cut", "concrete")
    v.shape(ring(0.118, 0.318, d.STRIP_TOP, d.SLAB), "cut", "concrete")
    if fine:
        v.hatch(ring(-0.032, 0.468, d.STRIP_LOW, d.STRIP_TOP), gap=2.6)
        v.hatch(ring(0.118, 0.318, d.STRIP_TOP, d.SLAB), gap=2.6)
        for e in (0.04, 0.159, 0.277, 0.396):
            v.circle((at(e), d.STRIP_LOW + 0.06), 0.006, "steel", BLUE, 10)
        for z in (-0.84, -0.09):
            for e in (0.155, 0.281):
                v.circle((at(e), z), 0.006, "steel", BLUE, 10)
        v.line([(at(0.155), d.STRIP_LOW + 0.05), (at(0.155), -0.06), (at(0.281), -0.06), (at(0.281), d.STRIP_LOW + 0.05)], "steel")
    v.shape(ring(0.068, 0.118, d.STRIP_TOP, d.SLAB), "thin", "eps")
    v.shape(ring(0.318, 0.368, d.EPS_LOW, d.SLAB), "thin", "eps")
    v.line([(at(0.060), d.STRIP_TOP), (at(0.060), d.GRADE - 0.02)], "membrane")
    if drain:
        v.circle((at(-0.17), d.STRIP_LOW + 0.055), 0.055, "edge", "white", 20)


def slab_cut(v, a, b, fine=False):
    """The slab with its insulation and gravel between two outer faces a < b."""
    a, b = a + 0.368, b - 0.368
    v.box(a - 0.05, d.PIT, b + 0.05, d.EPS_LOW, "thin", "gravel")
    v.box(a, d.EPS_LOW, b, d.SLAB_LOW, "thin", "eps")
    v.box(a, d.SLAB_LOW, b, d.SLAB, "edge", "concrete")
    v.box(a - 0.068, d.SLAB, b + 0.068, 0, "thin", "board")
    v.line([(a - 0.068, 0), (b + 0.068, 0)], "cut")
    mid = (d.EPS_LOW + d.SLAB_LOW) / 2
    v.line([(a, mid), (b, mid)], "membrane")
    if fine:
        v.hatch([(a, d.SLAB_LOW), (b, d.SLAB_LOW), (b, d.SLAB), (a, d.SLAB)], gap=2.6)
        v.line([(a + 0.03, (d.SLAB + d.SLAB_LOW) / 2), (b - 0.03, (d.SLAB + d.SLAB_LOW) / 2)], "steel")


def ground(v, along, a, b, low, name=True, old=True):
    """Earth, backfill and the lines of the ground along a section. `along(u)` gives (x, t)."""
    us = np.linspace(a, b, 700)
    x, t = along(us)
    dug, new, now = d.pit(x, t), d.grade(x, t), d.today(x, t)
    v.shape([(a, low), *zip(us, dug), (b, low)], None, "earth")
    v.shape([*zip(us, dug), *zip(us[::-1], np.maximum(new, dug)[::-1])], None, "gravel")
    v.line(list(zip(us, dug)), "digline")
    return us, dug, new, now


def ground_lines(v, us, new, now, skip=()):
    """Drawn last. `skip` are stretches where there is no open ground (inside the buildings)."""
    v.line(list(zip(us, now)), "old")
    run = []
    for u, z in zip(us, new):
        if any(p < u < q for p, q in skip):
            if len(run) > 1:
                v.line(run, "new")
            run = []
        else:
            run.append((u, z))
    if len(run) > 1:
        v.line(run, "new")


def loft_floor(v, a, b, across, fine=False):
    """The loft floor from a to b. `across` if the joists are cut through (they run across the cabin)."""
    low, top = d.LOFT_LOW, d.LOFT
    v.box(a, low, b, low + 0.012, "thin", "board")
    v.box(a, low + 0.012, b, low + 0.035, "thin", "white")
    v.box(a, low + 0.035, b, top - 0.020, "thin", "insulation" if across else "timber")
    if across:
        for t in d.JOISTS:
            v.box(t - 0.024, low + 0.035, t + 0.024, top - 0.020, "thin", "timber")
    v.box(a, top - 0.020, b, top, "thin", "board")
    v.line([(a, top), (b, top)], "cut")
    v.line([(a, low), (b, low)], "cut")


def section_across(v, t, low, fine=False, labels=True):
    """A cut at t, seen towards the sea: x to the right."""
    v_all = ground(v, lambda u: (u, np.full_like(u, t)), v.bounds[0] if v.window is not None else -7.2, v.bounds[2] if v.window is not None else 6.2, low)
    v.shape([(-OUT + 0.02, d.SLAB), (OUT - 0.02, d.SLAB), (OUT - 0.02, under(OUT)), (0, under(0)), (-OUT + 0.02, under(OUT))], None, "white")
    slab_cut(v, -OUT, OUT, fine)
    loft = t > d.LOFT_T
    for s, side in ((-1, "west"), (1, "east")):
        foot_cut(v, s * OUT, s, fine)
        hole = next((h for h in holes(side) if h["from"] < t < h["to"]), None)
        wall_cut(v, s * OUT, s, lambda e: under(OUT - max(e, 0.275)) if e > 0.07 else under(OUT - e), hole, fine)
    roof_across(v, beam=not loft, fine=fine)
    if loft:
        loft_floor(v, -HALF, HALF, False, fine)
        for q in d.PLAN["partitions"]:
            x0, t0, x1, t1 = q["box"]
            if t0 < t < t1:
                door = next((g for g in q.get("doors", []) if g["from"] < t < g["to"]), None)
                v.box(x0, 0, x1, d.LOFT_LOW, "edge", "white" if door else "wall")
                if door:
                    v.box(x0, 2.10, x1, d.LOFT_LOW, "edge", "wall")
    us, _, new, now = v_all
    ground_lines(v, us, new, now, [(-OUT, OUT)])


PIPE_BOX = d.STORAGE[2] - d.STORE_WALL - 0.42, d.STORAGE[2] - d.STORE_WALL, d.PIPES["main"][1][-1][2] - 0.10, d.PUMP[1][0][2] + 0.10  # the pipes along the east wall of the storage: x from and to, height from and to


def storage_cut(v, fine=False, door=True):
    """The storage and the deck above it, cut lengthwise through a door. Where it reaches the cabin, its back wall goes up to the slab as the ring wall does elsewhere."""
    x0, t0, x1, t1 = d.STORAGE
    w, heel = d.STORE_WALL, 0.30
    v.box(t0 - 0.02, d.STORE_PIT, t1 + heel + 0.05, d.STORE - 0.25, "thin", "gravel")
    v.box(t0, d.STORE - 0.25, t1 + heel, d.STORE - 0.20, "thin", "eps")
    v.box(t0, d.STORE - 0.20, t1 + heel, d.STORE, "cut", "concrete")
    v.box(t0 - 0.02, d.STORE, t1 - w, d.JOIST_HIGH - 0.148, None, "white")
    v.box(t0 + w, d.STORE, d.ROOM_OUT[3], d.JOIST_HIGH - 0.148, "faint", "soft")  # the wall of the tank room, seen behind the cut
    v.box(d.ROOM_OUT[3], PIPE_BOX[2], t1 - w - d.STORE_LINING, PIPE_BOX[3], "faint", "white")
    top = d.SLAB if d.JOINED else d.STORE_TOP
    v.box(t1 - w, d.STORE, t1, top, "cut", "concrete")
    if fine:
        v.hatch([(t0, d.STORE - 0.20), (t1 + heel, d.STORE - 0.20), (t1 + heel, d.STORE), (t0, d.STORE)], gap=2.6)
        v.hatch([(t1 - w, d.STORE), (t1, d.STORE), (t1, top), (t1 - w, top)], gap=2.6)
        v.line([(t1 - 0.04, top - 0.04), (t1 - 0.04, d.STORE - 0.16), (t1 - 1.0, d.STORE - 0.16)], "steel")
        v.line([(t1 - w + 0.04, top - 0.04), (t1 - w + 0.04, d.STORE - 0.05), (t1 + heel - 0.04, d.STORE - 0.05)], "steel")
        v.line([(t0 + 0.04, d.STORE - 0.05), (t1 + heel - 0.04, d.STORE - 0.05)], "steel")
        v.line([(t0 + 0.04, d.STORE - 0.16), (t1 + heel - 0.04, d.STORE - 0.16)], "steel")
        for z in np.arange(d.STORE + 0.15, top - 0.05, 0.2):
            v.circle((t1 - 0.055, z), 0.005, "steel", BLUE, 8)
            v.circle((t1 - w + 0.055, z), 0.005, "steel", BLUE, 8)
    v.box(t1, d.STORE - 0.0, t1 + 0.05, top, "thin", "eps")
    v.line([(t1 + 0.004, d.STORE - 0.10), (t1 + 0.004, d.EPS_LOW + 0.02 if d.JOINED else top + 0.02)], "membrane")
    v.circle((t1 + heel + 0.12, d.STORE - 0.20), 0.055, "edge", "white", 20)
    fall = lambda t: d.joist_low(t) + 0.148
    band = lambda a, b, z0, z1: [(a, fall(a) + z0), (b, fall(b) + z0), (b, fall(b) + z1), (a, fall(a) + z1)]
    a, b = d.STORE_FRONT, d.STORE_BACK
    if d.JOINED:  # a beam bolted to the wall carries the joists, with insulation above and below it
        b = t1 - w - 0.050
        v.box(b, d.STORE, t1 - w, d.JOIST_HIGH - 0.148, "thin", "eps")
        v.box(t1 - w - d.STORE_LINING, d.STORE + 0.01, b, d.JOIST_HIGH - 0.150, "thin", "board")
        v.box(b, d.JOIST_HIGH, t1 - w, d.SLAB, "thin", "eps")
        v.box(d.STORE_BACK, d.JOIST_HIGH - 0.148, t1 - w, d.JOIST_HIGH, "edge", "timber")
        if fine:
            v.line([(d.STORE_BACK - 0.012, d.JOIST_HIGH - 0.074), (t1 - w + 0.11, d.JOIST_HIGH - 0.074)], "steel")
    else:
        v.box(t1 - 0.148, top, t1, top + 0.048, "edge", "timber")
    end = b if d.JOINED else b + 0.03  # the membrane turns up under the sill of the glass front, or down behind the wall
    v.shape(band(a, d.STORE_BACK, -0.148, 0), "edge", "timber")
    v.shape(band(t0 - 0.02, end - 0.01, 0, 0.018), "thin", "board")
    v.shape([(t0, fall(t0) + 0.020), (b, fall(b) + 0.020), (b, d.DECK - 0.028), (t0, d.DECK - 0.028)], "thin", "timber")
    v.line([(t0 - 0.05, fall(t0) - 0.02), (t0 - 0.03, fall(t0) + 0.020), (end, fall(end) + 0.020), (end, -0.022 if d.JOINED else fall(b) - 0.25)], "membrane")
    if d.STEEL_T is not None:
        steel_beam(v, d.STEEL_T, d.STEEL_LOW)
    v.box(t0 + 0.055, d.LINTEL[1], t0 + 0.145, d.LINTEL[0], "cut", "timber")
    v.shape([(t0 - 0.02, d.LINTEL[1]), (t0 + 0.055, d.LINTEL[1]), (t0 + 0.055, fall(t0)), (t0 - 0.02, fall(t0))], "thin", "clad")
    if door:
        v.box(t0 + 0.03, d.STORE + 0.02, t0 + 0.09, d.LINTEL[1] - 0.01, "edge", "clad")
    v.shape([(t0 - 0.14, d.DECK - 0.17), (t0 - 0.03, d.DECK - 0.17), (t0 - 0.03, d.DECK - 0.10), (t0 - 0.04, d.DECK - 0.10), (t0 - 0.04, d.DECK - 0.16), (t0 - 0.13, d.DECK - 0.16), (t0 - 0.13, d.DECK - 0.08), (t0 - 0.14, d.DECK - 0.08)], "edge", "steel")
    v.box(t0 - 0.10, d.DECK - 0.028, -0.315 if d.JOINED else t1, d.DECK, "edge", "deck")
    v.box(t0 + 0.005, d.DECK, t0 + 0.055, d.DECK + 1.0, "edge", "steel")
    v.box(t0 - 0.02, d.DECK + 1.0, t0 + 0.08, d.DECK + 1.03, "edge", "steel")


def steel_beam(v, t, z):
    """The steel beam cut across, with its underside at z."""
    b, h, w, f = d.HEB["wide"] / 2, d.HEB["high"], d.HEB["web"] / 2, d.HEB["flange"]
    v.shape([(t - b, z), (t + b, z), (t + b, z + f), (t + w, z + f), (t + w, z + h - f), (t + b, z + h - f), (t + b, z + h), (t - b, z + h), (t - b, z + h - f), (t - w, z + h - f), (t - w, z + f), (t - b, z + f)], "thin", STEEL)


def deck_cut(v, fine=False):
    """The deck between the storage and the cabin, lengthwise, if there is any."""
    if d.JOINED:
        return
    t1 = d.STORAGE[3]
    v.box(t1, d.DECK - 0.028 - 0.148, -0.33, d.DECK - 0.028, "edge", "timber")
    v.box(t1, d.DECK - 0.028, -0.315, d.DECK, "edge", "deck")
    v.box(-0.80, d.DECK - 0.176 - 0.198, -0.70, d.DECK - 0.176, "edge", "timber")
    z = float(d.grade(0.05, -0.75))
    v.box(-0.81, d.DECK - 0.394, -0.69, d.DECK - 0.374, "thin", "steel")
    v.box(-0.90, z - 1.1, -0.60, z + 0.05, "edge", "concrete")
    v.box(-0.80, z + 0.05, -0.70, d.DECK - 0.394, "edge", "timber") if z + 0.05 < d.DECK - 0.40 else None


def section_long(v, low, fine=False, x=0.05):
    """The cut along the middle of the cabin, seen towards the east: t to the right."""
    u0, u1 = (v.bounds[0], v.bounds[2]) if v.window is not None else (-8.6, 15.6)
    us, _, new, now = ground(v, lambda u: (np.full_like(u, x), u), u0, u1, low)
    v.box(-WALL + 0.02, d.SLAB, LONG + WALL - 0.02, d.lining(x), None, "white")
    slab_cut(v, -WALL, LONG + WALL, fine)
    if not (d.JOINED and d.STORAGE[0] < x < d.STORAGE[2]):
        foot_cut(v, -WALL, -1, fine)
    foot_cut(v, LONG + WALL, 1, fine)
    storage_cut(v, fine)
    deck_cut(v, fine)
    # what is seen behind the cut
    for h in holes("east"):
        if h["to"] < d.LOFT_T:
            v.box(h["from"], max(h["sill"], 0), h["to"], h["head"], "faint", "glass")
    v.box(d.LOFT_T, 0, LONG, d.LOFT_LOW, "faint", "white")
    behind = [q for q in d.PLAN["partitions"] if q["box"][3] - q["box"][1] > q["box"][2] - q["box"][0] and q["box"][0] > x]
    for q in sorted(behind, key=lambda q: -q["box"][0]):
        _, w0, _, w1 = q["box"]
        v.box(w0, 0, w1, d.LOFT_LOW, "faint", "soft")
        for door in q.get("doors", []):
            v.box(door["from"], 0, door["to"], 2.10, "thin", "white")
    # the roof
    z = lambda off: d.lining(x) + off / COS
    a, b = -WALL - d.OVER_FRONT, LONG + WALL + d.OVER_BACK
    for lo, hi, tone, reach in ROOF_PARTS:
        inside = reach is not None and reach <= HALF
        v.box(0 if inside else a if reach is None else -WALL + 0.077, z(lo), LONG if inside else b if reach is None else LONG + WALL - 0.077, z(hi), "thin", tone)
    for p, q in ((a + 0.022, -WALL + 0.077), (LONG + WALL - 0.077, b - 0.022)):
        v.box(p, z(0.162), q, z(0.260), "edge", "timber")
    if fine:
        zig(v, [(0, z(0.161)), (LONG, z(0.161))], 0.198)
    for p, q in ((a, a + 0.022), (b - 0.022, b)):
        v.box(p, z(0.10), q, z(0.325), "edge", "clad")
    v.line([(a, z(0.325)), (b, z(0.325))], "cut")
    v.line([(0, z(0)), (LONG, z(0))], "cut")
    # the back wall
    wall_cut(v, LONG + WALL, 1, lambda e: under(0.0), d.LOFT_WINDOW, fine)
    # glass front, ridge beam and posts
    bh = d.RIDGE_BEAM[1]
    v.box(-0.20, 0.0, -0.06, d.BEAM_LOW, "cut", "timber")
    v.box(a + 0.10, d.BEAM_LOW, d.POST_T + 0.07, d.BEAM_LOW + bh, "cut", "timber")
    v.box(-0.23, -0.02, -0.03, 0.03, "edge", "board")
    v.box(-0.310, d.DECK - 0.025, -0.240, d.DECK, "edge", "white")  # the grate in the gap in front of the sill
    if fine:
        for u in np.arange(-0.300, -0.244, 0.010):
            v.line([(u, d.DECK - 0.025), (u, d.DECK)], "thin")
    # loft
    loft_floor(v, d.LOFT_T, LONG, True, fine)
    v.box(d.POST_T - d.HEADER[0] / 2, d.LOFT - 0.02 - d.HEADER[1], d.POST_T + d.HEADER[0] / 2, d.LOFT - 0.02, "cut", "timber")
    v.box(d.POST_T - 0.0575, d.LOFT, d.POST_T + 0.0575, d.BEAM_LOW, "cut", "timber")
    v.box(d.LOFT_T + 0.01, d.LOFT + 0.97, d.POST_T - 0.0575, d.LOFT + 1.0, "edge", "timber")
    for q in d.PLAN["partitions"]:
        w0, a0, w1, a1 = q["box"]
        if w0 < x < w1 and a0 > d.LOFT_T:
            door = any(g["from"] < x < g["to"] for g in q.get("doors", []))
            v.box(a0, 0, a1, d.LOFT_LOW, "edge", "white" if door else "wall")
            if door:
                v.box(a0, 2.10, a1, d.LOFT_LOW, "edge", "wall")
    ground_lines(v, us, new, now, [(-WALL, LONG + WALL), (d.STORAGE[1], d.STORAGE[3])])


# ---- the fronts ----


def boards(v, ring, gap=0.15, skip=()):
    from shapely.geometry import LineString, Polygon

    shape = Polygon(ring)
    for hole in skip:
        shape = shape.difference(Polygon(hole))
    a, z0, b, z1 = shape.bounds
    for u in np.arange(math.ceil(a / gap) * gap, b, gap):
        cut = shape.intersection(LineString([(u, z0 - 1), (u, z1 + 1)]))
        for part in getattr(cut, "geoms", [cut]):
            if part.geom_type == "LineString" and part.length > 0.02:
                v.line(part.coords, "faint")


def pane(v, u0, u1, h):
    a, b = sorted((u0, u1))
    z0 = max(h["sill"], 0.0)
    v.box(a, z0, b, h["head"], "edge", "clad" if h.get("door") else "glass")
    if not h.get("door"):
        v.box(a + 0.07, z0 + 0.07, b - 0.07, h["head"] - 0.07, "faint")
    else:
        v.box(a + 0.15, 1.1, b - 0.15, h["head"] - 0.15, "thin", "glass")
    stops = sorted(u0 + (u1 - u0) * (q - h["from"]) / (h["to"] - h["from"]) for q in (h["from"], *h.get("split", []), h["to"]))
    for u in stops[1:-1]:
        v.line([(u, z0), (u, h["head"])], "edge")
    p, q = max(zip(stops, stops[1:]), key=lambda s: s[1] - s[0])
    v.text(((p + q) / 2, (z0 + h["head"]) / 2 - (0.45 if h.get("door") else 0)), h["code"], 1.8, face="B")


def soil(v, line, low, a, b):
    """The finished ground in front of a facade: solid, so that it hides what is below it."""
    us = np.linspace(a, b, 500)
    zs = [float(line(u)) for u in us]
    v.shape([(a, low), *zip(us, zs), (b, low)], None, "earth")
    v.line(list(zip(us, zs)), "cut")


CHIMNEY = d.RIDGE + d.PLAN["chimney"]  # its top


def chimney(v, u, z):
    v.box(u - 0.14, z, u + 0.14, CHIMNEY, "edge", "wall")


def gable(v, sign, front):
    """The sea front or the back; `sign` turns x into the right hand of the picture."""
    end = OUT + d.OVER_SIDE
    chimney(v, sign * d.FLUE[0], d.roof_top(d.FLUE[0]) - 0.1)
    ring = [(-OUT, -0.03), (OUT, -0.03), (OUT, under(OUT)), (0, under(0)), (-OUT, under(OUT))]
    v.shape(ring, "edge", "clad")
    if front:
        glass = [(-F, 0), (F, 0), (F, d.crown(F)), (0, d.crown(0)), (-F, d.crown(F))]
        boards(v, ring, skip=[glass])
        v.shape(glass, "edge", "glass")
        v.box(-F, d.FRONT_HEAD, F, d.FRONT_BAND, "edge", "clad")
        for x, wide in d.FRONT_POSTS:
            v.shape([(x - wide / 2, 0), (x + wide / 2, 0), (x + wide / 2, d.crown(abs(x) + 0.05)), (x - wide / 2, d.crown(abs(x) + 0.05))], "thin", "timber")
        v.text((0.65, 1.6), "GF", 1.8, face="B")
    else:
        skip = [[(h["from"], h["sill"]), (h["to"], h["sill"]), (h["to"], h["head"]), (h["from"], h["head"])] for h in [*holes("back"), d.LOFT_WINDOW]]
        boards(v, ring, skip=skip)
        for h in [*holes("back"), d.LOFT_WINDOW]:
            pane(v, sign * h["from"], sign * h["to"], h)
    low = lambda x: d.RIDGE - SLOPE * abs(x) - 0.275 / COS
    for s in (-1, 1):
        v.shape([(0, low(0)), (s * end, low(end)), (s * end, d.roof_top(end)), (0, d.RIDGE)], "edge", "roof")


def long_side(v, side, sign):
    """The west or east front; `sign` turns t into the right hand of the picture."""
    end = OUT + d.OVER_SIDE
    a, b = -WALL - d.OVER_FRONT, LONG + WALL + d.OVER_BACK
    near = (d.FLUE[0] > 0) == (side == "east")
    chimney(v, sign * d.FLUE[1], d.roof_top(d.FLUE[0]) if near else d.RIDGE - 0.02)
    top = under(OUT)
    ring = [(sign * -WALL, -0.03), (sign * (LONG + WALL), -0.03), (sign * (LONG + WALL), top), (sign * -WALL, top)]
    v.shape(ring, "edge", "clad")
    boards(v, ring, skip=[[(sign * h["from"], max(h["sill"], 0)), (sign * h["to"], max(h["sill"], 0)), (sign * h["to"], h["head"]), (sign * h["from"], h["head"])] for h in holes(side)])
    for h in holes(side):
        pane(v, sign * h["from"], sign * h["to"], h)
    v.box(min(sign * a, sign * b), d.roof_top(end), max(sign * a, sign * b), d.RIDGE, "edge", "roof")
    v.box(min(sign * a, sign * b), d.roof_top(end) - 0.29, max(sign * a, sign * b), d.roof_top(end), "edge", "clad")


def rail(v, a, b, step=1.2):
    a, b = sorted((a, b))
    v.box(a, d.DECK + 0.08, b, d.DECK + 0.97, "faint", "glass")
    n = max(1, round((b - a) / step))
    for k in range(n + 1):
        u = a + (b - a) * k / n
        v.box(u - 0.025, d.DECK, u + 0.025, d.DECK + 1.0, "thin", "steel")
    v.box(a - 0.03, d.DECK + 0.97, b + 0.03, d.DECK + 1.0, "edge", "steel")


def deck_side(v, a, b):
    a, b = sorted((a, b))
    v.box(a, d.DECK - 0.24, b, d.DECK, "edge", "deck")
