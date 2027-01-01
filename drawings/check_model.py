"""Measures the 3D model and compares it with the plan, so the pictures and the drawings show the same cabin.

`make.py --pictures` runs this in Blender, after build_scene.py --variant new has made the scene. It prints one line for every size that is wrong.
"""
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "blender"))
import new_cabin as nc  # noqa: E402
import new_site as ns  # noqa: E402

OUT, LONG, WALL, HALF = nc.OUT, nc.LONG, nc.WALL, nc.HALF
faults, count = [], 0


def reaches(obj, box):
    """Whether an object comes into a box on the plan, given as x0, t0, x1, t1."""
    x, t = ns.own(*np.array([obj.matrix_world @ Vector(c) for c in obj.bound_box]).T[:2])
    return x.min() < box[2] and x.max() > box[0] and t.min() < box[3] and t.max() > box[1]


def solid(wanted, box=None):
    """Everything of one kind, or what of it comes into a box, as one thing to measure against. Asking the whole scene takes minutes, because of the trees."""
    graph, verts, faces = bpy.context.evaluated_depsgraph_get(), [], []
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH" or not wanted(obj.name.split(".")[0], obj.get("parts", "").split()) or (box and not reaches(obj, box)):
            continue
        shape = obj.evaluated_get(graph)
        mesh, first = shape.to_mesh(), len(verts)
        verts += [obj.matrix_world @ v.co for v in mesh.vertices]
        faces += [[first + k for k in f.vertices] for f in mesh.polygons]
        shape.to_mesh_clear()
    return BVHTree.FromPolygons(verts, faces) if faces else None


def reach(x, t, z, way, kind):
    """How far it is from a point to the first surface of that kind. Everything is in the axes of the plan."""
    here, ahead = ns.world(x, t), ns.world(x + way[0], t + way[1])
    along = Vector((float(ahead[0] - here[0]), float(ahead[1] - here[1]), way[2]))
    gone = kind.ray_cast(Vector((float(here[0]), float(here[1]), z + ns.FLOOR)), along, 40)[3] if kind else None
    return float("nan") if gone is None else gone


def height(x, t, z, kind):
    return z - reach(x, t, z, (0, 0, -1), kind)


def compare(name, model, plan, near=0.02):
    global count
    count += 1
    if not abs(model - plan) <= near:  # also when nothing was found
        faults.append(f"{name}: {model:.2f} m in the model, {plan:.2f} m in the plan")


house, deck, store = (solid(lambda name, parts, part=part: part in parts) for part in ("whole", "decks", "shut"))
ground = solid(lambda name, parts: name in ("near ground", "walk bed"))

for x in (-2.5, -0.5, 0.5, 2.5):
    for t in (1.0, LONG - 1.0):
        # the steel pans have waves and rows, and the plan gives the top of them: the highest place within one wave and one row
        top = max(height(x + a, t + b, 9.0, house) + abs(x + a) * nc.SLOPE for a in np.arange(0, 0.34, 0.04) for b in np.arange(0, 0.19, 0.02))
        compare(f"roof at {x}, {t:.1f}", top - abs(x) * nc.SLOPE, nc.RIDGE - abs(x) * nc.SLOPE)
compare("deck", height(0.0, -1.5, 0.5, deck), ns.DECK)
place = solid(lambda name, parts: "place" in parts)
compare("floor of the roofed place", height(*ns.place_at(1.25, 0.16), ns.UP + 1, place), ns.UP)
compare("deck by the roofed place", height(-7.3, -6.0, ns.UP + 1, place), ns.UP)
compare("first step up to it", height(ns.CLIMB["foot"] - 0.15, -4.0, ns.DECK + 1, place), ns.DECK + ns.CLIMB_STEP)
middle, fall = (ns.PLACE_BOX[0] + ns.PLACE_BOX[2]) / 2, np.tan(np.radians(ns.PLACE["pitch"]))
for x in (-1.0, 1.0):
    top = max(height(*ns.place_at(middle + x + a, 0.26 + b), ns.UP + 9, place) + abs(x + a) * fall for a in np.arange(0, 0.34, 0.04) for b in np.arange(0, 0.19, 0.02))
    compare(f"roof of the roofed place at {x}", top - abs(x) * fall, ns.UP + ns.PLACE_RIDGE - abs(x) * fall)
compare("floor", min(height(x, t, 0.3, house) for x in np.arange(-HALF + 0.2, HALF, 0.3) for t in np.arange(0.2, LONG, 0.3)), 0.0)
x0, t0, x1, t1 = ns.STORAGE
compare("west side of the storage", reach(x0 - 0.05, t0 + 0.1, ns.STORE + 1.0, (1, 0, 0), store), 0.05)
compare("east side of the storage", reach(x1 + 0.5, t1 - 0.6, ns.STORE + 1.0, (-1, 0, 0), store), 0.5)
compare("floor of the storage", min(height(x, t, ns.STORE + 1.0, store) for x in np.arange(x0 + 0.4, x1 - 0.3, 0.3) for t in np.arange(t0 + 0.4, t1 - 0.3, 0.3)), ns.STORE)

if ns.STORAGE and nc.STORAGE.get("room"):  # the room for the sewage tank
    room, wall = nc.STORAGE["room"], nc.STORAGE["room"]["wall"]
    a0, b0, a1, b1 = ns.ROOM
    compare("west wall of the tank room", reach(a0 - wall - 0.8, b0 + 0.25, ns.STORE + 1.70, (1, 0, 0), store), 0.8)
    compare("back wall of the tank room", reach(a0 + 0.8, b1 + wall + 0.8, ns.STORE + 1.70, (0, -1, 0), store), 0.8)
    k0, h0, k1, h1 = ns.TANK
    compare("top of the tank", height((k0 + k1) / 2 + 0.05, (h0 + h1) / 2 + 0.18, ns.STORE + 1.5, store) - ns.STORE, room["high"], 0.03)
    compare("front of the tank", h0 - (b0 + 0.8) - reach((k0 + k1) / 2 + 0.07, b0 + 0.8, ns.STORE + 0.6, (0, 1, 0), store), 0.0, 0.03)
    p, q = ns.ROOM_DOOR
    opened = solid(lambda name, parts: "open" in parts)
    count += 1
    if not reach(x1 + 0.1, p + 0.3, ns.STORE + 1.4, (-1, 0, 0), opened) > 0.8:
        faults.append("the door of the tank room is not open where the plan has it")
    pipe = solid(lambda name, parts: name == "sewer")
    for name, (size, run) in ns.pipes().items():  # the pipes are drawn 1.8 times as thick as they are, round the same middle
        (x, t, z), (u, v, w) = run[-2], run[-1]
        compare(f"{name} pipe", height((x + u) / 2, (t + v) / 2, 0.5, pipe) - size * 0.9, (z + w) / 2 + size / 2, 0.04)

# down the east side, from the front door to the yard
(a, foot, b, start), mid = ns.WALK_BOX, sum(ns.WALK["x"]) / 2
paved = solid(lambda name, parts: name in ("walk", "walk step", "paving"))
for t in (start - 1.0, ns.WALK["landing"][1] + 0.5):
    compare(f"path on the east side at {t:.2f}", height(mid, t, 1.5, paved), float(ns.surface(mid, t)), 0.01)
for number, (edge, top) in enumerate(ns.STEPS, 1):
    compare(f"foot of step {number} on the east side", height(mid, edge - 0.15, 1.5, paved), top - ns.STEP, 0.01)
trip = [height(mid, t, 1.5, paved) for t in np.arange(start + 0.5, foot - 1.2, -0.05)]
compare("highest step down the east side", max(abs(p - q) for p, q in zip(trip, trip[1:])), ns.STEP, 0.02)
kinds = ("pine", "birch", "coast pine", "near ground", "terrain", "water", "far land")
things = solid(lambda name, parts: name not in kinds and not {"open", "low", "rooms", "hems", "slice", "body", "pipes"} & set(parts), (a, foot - 1.3, b, start))
narrow = min((min(reach(a + 0.14, t, float(ns.surface(mid, t)) + up, (1, 0, 0), things) for up in (0.3, 0.8, 1.4, 1.9)), t) for t in np.arange(start, foot - 1.2, -0.05))
count += 1
if narrow[0] < b - a - 0.20:
    faults.append(f"something stands in the way on the east side at {narrow[1]:.2f}: only {narrow[0] + 0.14:.2f} m free")

# the outside of the walls, in the widest piece without a window, and that there is a hole where every window and door should be
for side, end in (("west", LONG), ("east", LONG), ("back", HALF)):
    start = -HALF if side == "back" else 0.0
    look = {"west": lambda s, z: reach(-OUT - 0.8, s, z, (1, 0, 0), house), "east": lambda s, z: reach(OUT + 0.8, s, z, (-1, 0, 0), house), "back": lambda s, z: reach(s, LONG + WALL + 0.8, z, (0, -1, 0), house)}[side]
    holes = sorted(nc.PLAN["openings"][side], key=lambda h: h["from"])
    stops = [start, *[s for h in holes for s in (h["from"], h["to"])], end]
    a, b = max(zip(stops[::2], stops[1::2]), key=lambda q: q[1] - q[0])
    compare(f"outside of the {side} wall", look((a + b) / 2, 1.0) - 0.8, 0.0)
    for h in holes:
        count += 1
        if not look((h["from"] + h["to"]) / 2 + 0.07, (h["sill"] + h["head"]) / 2) > 0.8 + 0.03:
            faults.append(f"{h['code']} in the {side} wall is not where the plan has it")
for x in (-1, 1):
    compare("outside of the front", reach(x * (OUT - 0.25), -WALL - 0.4, 1.0, (0, 1, 0), house) - 0.4, 0.0)

# the finished ground on the level strip, on the slope behind it and in front of the storage, except under something that is built
built = [ns.STORAGE, *nc.PLAN["paving"]]
boat = [ns.own(*q) for q in (ns.P["BBE"][:2], ns.P["BBN"][:2], ns.P["BBW"][:2], ns.P["BBE"][:2] + ns.P["BBW"][:2] - ns.P["BBN"][:2])]
spots = [(s * (OUT + d), t) for s in (-1, 1) for d in (0.3, 0.8, 1.4, 1.8) for t in np.arange(0.5, LONG, 0.5)] + [(x, LONG + WALL + d) for d in (0.3, 0.8, 1.4, 1.8) for x in np.arange(-3, 3.1, 0.5)] + [(x, t0 - d) for d in (2.2, 3.0, 4.0) for x in np.arange(x0, x1, 0.5)]
off = []
for x, t in spots:
    if ns.beside(x, t, ns.DECK_RING) > 0.3 and ns.beside(x, t, boat) > 1.0 and min(ns.away(x, t, box) for box in built) > 0.3:
        off.append((abs(height(x, t, 6.0, ground) - float(ns.grade(x, t))), x, t))
count += 1
bad = [q for q in off if not q[0] <= 0.12]
# and that no earth stands up through the floor or the paving by the doors
paved = (x0, t0 - 1.30, x1, t0 - 0.02), (x1 + 0.02, t0 - 1.30, ns.YARD[0] - 0.20, ns.YARD[1] - 0.10)
count += 1
stands = [(x, t) for (a, b, c, e), top in [((x0 + 0.22, t0 + 0.22, x1 - 0.22, t1 - 0.28), ns.STORE), *((box, ns.STORE - 0.05) for box in paved)] for x in np.arange(a, c, 0.1) for t in np.arange(b, e, 0.1) if height(x, t, 6.0, ground) > top]
if stands:
    faults.append(f"the ground stands up through the floor or the paving under the deck in {len(stands)} places, such as at {stands[0][0]:.1f}, {stands[0][1]:.1f}")
if len(bad) > 0.02 * len(off):
    worst = max(bad)
    faults.append(f"the ground differs in {len(bad)} of {len(off)} places round the cabin, by up to {worst[0]:.2f} m, at {worst[1]:.1f}, {worst[2]:.1f}")

print(f"MEASURED {count} sizes in the 3D model, {len(faults)} of them wrong")
for q in faults:
    print("MODEL", q)
