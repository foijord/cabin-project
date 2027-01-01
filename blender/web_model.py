"""Turn the saved scene into a model for the browser: shapes, and pictures with the daylight baked in.

blender -b SITE.blend --python-exit-code 3 --python blender/web_model.py -- --job cabin,site --out DIR

SITE.blend comes from build_scene.py --variant new --save. Each job writes raw files into DIR; web_pack.py makes the
files the page loads from them. Jobs: the names in GROUPS, and ground, above, cover, plants, trees and horizon, and for the land across the bay
far, far-wide and far-trees, see far_model.py. `stand` only writes
down again where the trees and bushes stand, and keeps the pictures of them that are in DIR.

The page also shows the place as it is today, and dug out. Those two scenes come from --variant existing and --variant dig,
and only what is different there is made from them: --stage today --job stand,ground,above-near,house, and --stage dig with
`pit` instead of `house`. First `list` has to be run once for each of the three scenes, to find out what they have in common.
"""
import argparse
import json
import math
import random
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import bmesh
import bpy
import numpy as np
from bpy_extras.mesh_utils import mesh_linked_uv_islands
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import digging  # noqa: E402
import far_model  # noqa: E402
import forest  # noqa: E402
import new_cabin  # noqa: E402
import new_site  # noqa: E402
import plant  # noqa: E402

args = argparse.ArgumentParser()
args.add_argument("--job", required=True)
args.add_argument("--out", required=True)
args.add_argument("--piece", help="bake only this part of a group, for instance cabin-out when cabin-in is done")
args.add_argument("--size", type=int, default=4096)
args.add_argument("--samples", type=int, default=768)
args.add_argument("--stage", choices=["new", "today", "dig"], default="new", help="which of the three scenes this is")
args.add_argument("--cpu", action="store_true", help="leave the graphics card alone")
args = args.parse_args(sys.argv[sys.argv.index("--") + 1 :])
OUT = Path(args.out)
OUT.mkdir(parents=True, exist_ok=True)
NEW, MARK = args.stage == "new", "" if args.stage == "new" else f"{args.stage}-"  # what the names of the files begin with
scene, started = bpy.context.scene, time.time()
scene.render.use_persistent_data = False
scene.tool_settings.use_uv_select_sync = True

parts = {}
for obj in scene.objects:
    for name in obj.get("parts", "").split():
        parts.setdefault(name, []).append(obj)
TREES = [o for o in scene.objects if o.type == "MESH" and o.name.split(".")[0] in ("pine", "coast pine", "birch", "bush")]
GROUND = [scene.objects["near ground"], scene.objects["terrain"]]
WATER = scene.objects["water"]
FAR = [o for o in scene.objects if o.type == "MESH" and (o.name.startswith("far ") or o.name.split(".")[0] in forest.KINDS)]  # the land across the bay with its trees and houses: see far_model.py
SPECIAL = {*TREES, *GROUND, WATER, *FAR}
tagged = {o for objects in parts.values() for o in objects}
others = [o for o in scene.objects if o.type == "MESH" and o not in SPECIAL and o not in tagged]
NEXT_DOOR = [o for o in others if o.name.startswith("next door")]
WALK = [o for o in others if o.name.startswith("walk")]  # the path and the steps on the east side, painted as finely as the deck


def about(obj):
    """What tells one thing from another in all three scenes: its name, how many corners it has, and where it lies."""
    corners = np.array([obj.matrix_world @ Vector(c) for c in obj.bound_box])
    return f"{obj.name.split('.')[0]} {len(obj.data.vertices)} " + " ".join(f"{v:.2f}" for v in (corners.min(0) + corners.max(0)) / 2 + 0.0)


def in_all(objects):
    """Those that are there in every stage, and those that are only in this one or in two of them."""
    lists = [set(json.loads(file.read_text())) for file in (OUT / f"list-{name}.json" for name in ("new", "today", "dig")) if file.exists()]
    same = [all(about(obj) in one for one in lists) for obj in objects]
    return [o for o, s in zip(objects, same) if s], [o for o, s in zip(objects, same) if not s]


points = {k: np.array(v) for k, v in json.loads((HERE / "site.json").read_text())["points"].items()} | new_site.corners()
across = (points["MNE"] - points["MNW"])[:2] / np.linalg.norm((points["MNE"] - points["MNW"])[:2])
out_to_sea = np.array([-across[1], across[0]])
SEA = float((points["FNE"] - points["MN"])[:2] @ out_to_sea) - new_cabin.WALL
edge = (points["T2"] - points["T3"])[:2] / np.linalg.norm((points["T2"] - points["T3"])[:2])  # along the front of the deck
DECK, FLOOR, STORE = new_cabin.levels(new_site.site["boards"])
# what each group is made of, and which version of the new cabin stands there while its light is worked out
always, only_here = in_all([o for o in others if o not in NEXT_DOOR + WALK])
if NEW:
    GROUPS = {
        "cabin": (parts["whole"], "whole"), "yard": (parts["open"] + parts["decks"] + WALK + only_here, "whole"), "site": (always, "whole"), "neighbour": (NEXT_DOOR, "whole"),
        "hems": (parts["hems"], "hems"), "rooms": (parts["rooms"], "rooms"), "place": (parts["place"], "whole"),
    }
else:
    GROUPS = {"house": (parts["old"] + only_here, "old")} if args.stage == "today" else {"pit": (parts["pit"] + only_here, "pit")}
    GROUPS = {MARK + name: group for name, group in GROUPS.items()}
SEE_THROUGH, DARK_GLASS = ("clear glass", "rail glass"), ("glass",)
WEIGHT = {"felt": 0.45, "steel pans": 0.45, "steel trim": 0.6, "concrete": 0.5, "shingle": 0.6, "tiles": 0.6, "red tiles": 0.8, "far roof": 0.3, "cut": 0.4}  # how finely some surfaces are painted, next to 1 for the rest


def stage(version):
    """Show one version of the new cabin, with the storage open and the decks in place; or today's cabin, or the pit."""
    for obj in scene.objects:
        if "parts" in obj:
            obj.hide_render = not {version, "open", "decks", "place"} & set(obj["parts"].split())
    scene.objects["sun"].data.angle = math.radians(7 if version in ("hems", "rooms") else 0.53)


def use_gpu(samples):
    """Work on the graphics card, or on the processor alone with --cpu. Then the card is not even asked what it is."""
    scene.render.engine = "CYCLES"
    if not args.cpu:
        preferences = bpy.context.preferences.addons["cycles"].preferences
        preferences.compute_device_type = "OPTIX"
        preferences.get_devices()
        for device in preferences.devices:
            device.use = device.type == "OPTIX"
    scene.cycles.device, scene.cycles.denoising_use_gpu = ("CPU", False) if args.cpu else ("GPU", True)
    scene.cycles.samples, scene.cycles.use_adaptive_sampling = samples, False


def pixels(image):
    out = np.empty(image.size[0] * image.size[1] * image.channels, "f4")
    image.pixels.foreach_get(out)
    return out.reshape(image.size[1], image.size[0], image.channels)[::-1]  # the top row first


def picture(name, wide, tall, samples, alpha=False):
    """Render what the camera sees and keep it as light, not as colours for a screen."""
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = wide, tall, 100
    scene.render.film_transparent = alpha
    scene.render.image_settings.file_format, scene.render.image_settings.color_depth = "OPEN_EXR", "16"
    scene.render.image_settings.color_mode, scene.render.image_settings.exr_codec = "RGBA", "ZIP"
    scene.render.filepath = str(OUT / f"{name}.exr")
    scene.cycles.samples, scene.cycles.use_denoising = samples, True
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(scene.render.filepath)
    image.colorspace_settings.name = "Non-Color"
    out = pixels(image)
    bpy.data.images.remove(image)
    Path(scene.render.filepath).unlink()
    return out


def keep_shade_of_each_stone(objects):
    """Stones take their shade from a number per object; joining would make them all alike, so it moves onto their points."""
    rng = np.random.default_rng(5)
    for obj in objects:
        spread = obj.data.attributes.new("own shade", "FLOAT", "POINT")
        spread.data.foreach_set("value", np.full(len(obj.data.vertices), rng.uniform(), "f4"))
    for mat in bpy.data.materials:
        if mat.use_nodes:
            for node in [n for n in mat.node_tree.nodes if n.type == "OBJECT_INFO"]:
                for link in list(node.outputs["Random"].links):
                    stand_in = mat.node_tree.nodes.new("ShaderNodeAttribute")
                    stand_in.attribute_name = "own shade"
                    mat.node_tree.links.new(stand_in.outputs["Fac"], link.to_socket)


def join(name, objects):
    for obj in objects:
        obj.data = obj.data.copy()
    keep_shade_of_each_stone(objects)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.hide_set(False)
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.convert(target="MESH")
    bpy.ops.object.join()
    one = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    one.name = name
    return one


def split(obj, wanted, name):
    """Move the faces for which `wanted` is true to an object of their own."""
    wanted = np.asarray(wanted, bool)
    if not wanted.any():
        return None
    copy = obj.copy()
    copy.data = obj.data.copy()
    copy.name = name
    scene.collection.objects.link(copy)
    for which, drop in ((obj, wanted), (copy, ~wanted)):
        mesh = bmesh.new()
        mesh.from_mesh(which.data)
        mesh.faces.ensure_lookup_table()
        bmesh.ops.delete(mesh, geom=[mesh.faces[i] for i in np.where(drop)[0]], context="FACES")
        mesh.to_mesh(which.data)
        mesh.free()
    return copy


ROOMS = [Vector((*(points["MN"][:2] + across * x + out_to_sea * (SEA - t)), FLOOR + high)) for x, t, high in
         [(*room["label"], 1.5) for room in new_cabin.PLAN["rooms"]] + [(0, 9, new_cabin.LOFT["floor"] + 0.7), (0, 3, 3.0)]]
_store, _tank = new_cabin.STORAGE, new_cabin.STORAGE["room"]
_middle = (_store["walls"][1] + _store["wall"] + _tank["walls"][1]) / 2  # and under the deck: both sides of the big room, the part behind the tank room, and the tank room
ROOMS += [Vector((*(points["T3"][:2] + edge * x + np.array([edge[1], -edge[0]]) * t), STORE + 1.4)) for x, t in
          ((2.2, _middle), (4.6, _middle), (3.4, 3.9), (6.7, 3.75), ((_tank["walls"][0] + _store["walls"][2]) / 2, 1.1))]
if not NEW:  # today only the front room is seen into, through its windows
    ROOMS = [Vector((*(points["MN"][:2] + across * x + out_to_sea * y), 5.0)) for x, y in ((-1.0, -2.2), (1.2, -3.4), (0.5, -6.0))] if args.stage == "today" else []


def tidy(obj):
    """Drop the faces nobody can see, such as the insides of walls, and turn the rest towards the side that is seen.

    That side is found by walking: from both sides of a face, go off in some direction, turn at whatever is in the way, and see from which side
    you end up under the open sky. From inside a wall or a stone you never do. Which way the faces happen to point does not matter for this.
    """
    mesh = obj.data
    points_ = np.empty(len(mesh.vertices) * 3, "f4")
    mesh.vertices.foreach_get("co", points_)
    points_ = points_.reshape(-1, 3)
    land = GROUND[0].data
    earth = np.empty(len(land.vertices) * 3, "f4")
    land.vertices.foreach_get("co", earth)
    earth = earth.reshape(-1, 3)
    wide = int(np.argmax(np.diff(earth[:, 0]) < 0)) + 1  # the ground is a grid, row by row; every other point will do, set lower, because the page has fewer points still
    earth = earth.reshape(-1, wide, 3)[::2, ::2] - (0, 0, 0.25)
    count = np.arange(earth.shape[0] * earth.shape[1]).reshape(earth.shape[:2]) + len(points_)
    squares = np.stack([count[:-1, :-1], count[:-1, 1:], count[1:, 1:], count[1:, :-1]], -1).reshape(-1, 4)
    there, corners = np.zeros(len(land.vertices), bool), np.empty(len(land.loops), "i4")
    land.loops.foreach_get("vertex_index", corners)
    there[corners] = True  # where the pit is, the ground has a hole
    there = there.reshape(-1, wide)[::2, ::2]
    squares = squares[(there[:-1, :-1] & there[:-1, 1:] & there[1:, 1:] & there[1:, :-1]).ravel()]
    # in triangles, because a face with four corners can be bent, and then its middle does not lie on it
    mesh.calc_loop_triangles()
    shapes = [tuple(t.vertices) for t in mesh.loop_triangles]
    parts = [[] for _ in mesh.polygons]
    for number, t in enumerate(mesh.loop_triangles):
        if t.area > 1e-9:
            parts[t.polygon_index].append((number, t.area))
    tree = BVHTree.FromPolygons(points_.tolist() + earth.reshape(-1, 3).tolist(), shapes + squares.tolist(), epsilon=0)
    rng = random.Random(1)
    chance = rng.random
    ways = np.random.default_rng(1).normal(size=(40000, 3))
    ways = [Vector(w) for w in ways / np.linalg.norm(ways, axis=1)[:, None]]
    drop = np.zeros(len(mesh.polygons), bool)

    def gets_out(spot, normal, turns=10):
        """How directly you come out under the sky, or in sight of the middle of a room: 1 at once, less for every turn on the way, and 0 if you do not."""
        at, n = spot, normal
        for turn in range(turns):
            start = at + n * 0.0015
            for room in ROOMS:
                to_room = room - start
                far = to_room.length
                if far < 7 and to_room.dot(n) > 0 and tree.ray_cast(start, to_room, far)[0] is None:
                    return (turn + 1) ** -2
            way = ways[int(chance() * 40000)] + n * 1.001
            hit, facing, _, _ = tree.ray_cast(start, way, 90)
            if hit is None:
                return (turn + 1) ** -2 if way.z > 0 else 0
            at, n = hit, facing if way.dot(facing) < 0 else -facing
        return 0

    def look(i, least=16):
        """How often you get out from the front and from the back of a face, with `least` tries before it counts as hidden, and from which of them it goes more directly."""
        numbers, areas = zip(*parts[i])
        front = back = tries = 0
        direct = [0.0, 0.0]
        most = max(least, min(400, sum(areas) / 0.004))  # so that a strip of a wall that shows beside a door is found too
        enough, limit = (4, 300) if sum(areas) > 0.05 else (1, 80)  # a large face on the wrong side is a black wall on the page
        # You may get out from both sides, as through a slit under a wall. From the outer side it goes at once, from the inner one after many turns. So a way out with many turns says little, and then it
        # takes more tries to be sure.
        while tries < 5 or (front == back and tries < 16) or (front == back == 0 and tries < most) or (front + back and tries < limit and (sum(direct) < enough or max(direct) < 3 * min(direct))):
            a, b, c = (Vector(points_[v]) for v in shapes[rng.choices(numbers, areas)[0]])
            u, v = chance(), chance()
            if u + v > 1:
                u, v = 1 - u, 1 - v
            spot, normal = a + (b - a) * u + (c - a) * v, (b - a).cross(c - a).normalized()
            ways_out = gets_out(spot, normal), gets_out(spot, -normal)
            front, back = front + (ways_out[0] > 0), back + (ways_out[1] > 0)
            direct = [direct[0] + ways_out[0], direct[1] + ways_out[1]]
            tries += 1
        sure[i] = abs(direct[0] - direct[1]) / max(sum(direct), 1e-9) * min(1, (front + back) / 3)  # not by the tries that led nowhere: a wall can be hidden behind its door for the most part
        return front, back, direct[1] > direct[0]

    sure, turned = np.zeros(len(mesh.polygons)), np.zeros(len(mesh.polygons), bool)
    for i in range(len(mesh.polygons)):
        front, back, turned[i] = look(i) if parts[i] else (0, 0, False)  # none: no wider than a line
        drop[i] = front == back == 0
    # Under a stair or in a corner it takes long to find the way out. So where a hidden face lies against one that is seen, it gets more tries, and then those next to it.
    beside = {}
    for face in mesh.polygons:
        for key in face.edge_keys:
            beside.setdefault(key, []).append(face.index)
    edge_of = [face.edge_keys for face in mesh.polygons]
    tried, found = set(), 0
    for _ in range(6):
        again = {i for i in np.flatnonzero(drop).tolist() if i not in tried and parts[i] and any(not drop[j] for key in edge_of[i] for j in beside[key])}
        tried |= again
        for i in again:
            front, back, other = look(i, 120)
            if front or back:
                drop[i], turned[i] = False, other
                found += 1
    # And where it is not clear which side is seen, as on crushed stone under a stair, a face goes with those it is joined to.
    ring = [list(zip(face.vertices, [*face.vertices[1:], face.vertices[0]])) for face in mesh.polygons]
    way = [set(edges) for edges in ring]
    open_, settled = [i for i in np.flatnonzero(~drop).tolist() if sure[i] < 0.7], set(np.flatnonzero(sure >= 0.7).tolist())
    for _ in range(12):
        votes = {}
        for i in open_:
            for a, b in ring[i]:
                for j in beside[(min(a, b), max(a, b))]:
                    if j != i and j in settled and not drop[j]:
                        votes[i] = votes.get(i, 0) + (1 if turned[j] ^ ((a, b) in way[j]) else -1)  # two faces that look the same way go along their common edge in opposite directions
        for i, vote in votes.items():
            if vote:
                turned[i] = vote > 0
                settled.add(i)
        open_ = [i for i in open_ if i not in settled]
    # A stone or a bowl has its outside out, whatever was found for a single face of it, and no small face goes missing between others that stay.
    shell = bmesh.new()
    shell.from_mesh(mesh)
    number = shell.faces.layers.int.new("number")  # which face of `mesh` it is, whatever happens to the others
    for face in shell.faces:
        face[number] = face.index
    for part in closed_shapes(shell):
        if len(part) < 50:
            continue
        was = {face[number]: face.normal.copy() for face in part}
        bmesh.ops.recalc_face_normals(shell, faces=part)
        small = 0.02 * sum(face.calc_area() for face in part)
        for face in part:
            turned[face[number]] = face.normal.dot(was[face[number]]) < 0
        for _ in range(3):
            for face in part:
                if drop[face[number]] and face.calc_area() < small and sum(not drop[other[number]] for edge_ in face.edges for other in edge_.link_faces) >= 2:
                    drop[face[number]] = False
    shell.free()
    for i in np.flatnonzero(turned).tolist():
        mesh.polygons[i].flip()
    split(obj, drop, "hidden faces") and bpy.data.objects.remove(bpy.data.objects["hidden faces"])
    print(f"  {obj.name}: {drop.sum()} of {len(drop)} faces hidden, {found} found on second sight, {turned.sum()} turned, {time.time() - started:.0f} s")
    # a check: a closed shape, such as a stone, should now face outward, so that what it encloses counts as positive
    shell = bmesh.new()
    shell.from_mesh(mesh)
    inside_out = [sum(f.calc_center_median().dot(f.normal) * f.calc_area() for f in part) < 0 for part in closed_shapes(shell)]
    shell.free()
    print(f"  {obj.name}: {len(inside_out)} closed shapes, {sum(inside_out)} of them inside out")


def closed_shapes(mesh):
    """The faces of every shape without a hole, as lists. Points in the same place count as one, such as the many that meet at the top of a stone; `mesh` is changed for that."""
    bmesh.ops.remove_doubles(mesh, verts=mesh.verts, dist=1e-5)
    left = set(mesh.faces)
    while left:
        part, queue = [], [left.pop()]
        while queue:
            face = queue.pop()
            part.append(face)
            for edge_ in face.edges:
                for other in edge_.link_faces:
                    if other in left:
                        left.remove(other)
                        queue.append(other)
        if all(len(e.link_faces) == 2 for f in part for e in f.edges):
            yield part


def unfold(obj, size):
    """Give every face its own place in the picture, in proportion to its size and WEIGHT."""
    mesh = obj.data
    layer = mesh.uv_layers.new(name="bake")
    mesh.uv_layers.active = layer
    if "uv" in mesh.uv_layers:
        mesh.uv_layers["uv"].active_render = True
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    wide = 72 if obj.name.startswith(("cabin", "hems", "rooms", "yard-in")) else 50  # furniture keeps its rounded edges in one piece with its sides
    bpy.ops.uv.smart_project(angle_limit=math.radians(wide), margin_method="FRACTION", rotate_method="AXIS_ALIGNED", island_margin=0.0, area_weight=0.0, correct_aspect=True, scale_to_bounds=False)
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode="OBJECT")
    layer = mesh.uv_layers["bake"]
    uv = np.empty(len(mesh.loops) * 2, "f4")
    layer.uv.foreach_get("vector", uv)
    weight = np.array([WEIGHT.get(m.name if m else "", 1.0) for m in mesh.materials])
    slots = np.empty(len(mesh.polygons), "i4")
    mesh.polygons.foreach_get("material_index", slots)
    totals = np.empty(len(mesh.polygons), "i4")
    mesh.polygons.foreach_get("loop_total", totals)
    uv = uv.reshape(-1, 2) * np.repeat(weight[slots], totals)[:, None]
    layer.uv.foreach_set("vector", uv.ravel())
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(rotate=True, rotate_method="AXIS_ALIGNED", scale=True, margin_method="FRACTION", margin=2.4 / size, shape_method="AABB")
    bpy.ops.object.mode_set(mode="OBJECT")
    layer = mesh.uv_layers["bake"]
    layer.uv.foreach_get("vector", (uv := np.empty(len(mesh.loops) * 2, "f4")))
    uv = uv.reshape(-1, 2)
    starts = np.cumsum(totals) - totals
    ends = np.roll(np.arange(len(uv)), -1)
    ends[starts + totals - 1] = starts
    painted = np.abs(np.add.reduceat(uv[:, 0] * uv[ends, 1] - uv[ends, 0] * uv[:, 1], starts)) / 2
    area = np.array([p.area for p in mesh.polygons])
    fine = math.sqrt(np.median((painted / np.maximum(area, 1e-9))[area > 0.05])) * size
    print(f"  {obj.name}: {area.sum():.0f} m2, {painted.sum() * 100:.0f} % of the picture used, {fine:.0f} pixels per metre, {time.time() - started:.0f} s")


def paint(obj, kind, size, samples, what):
    image = bpy.data.images.new(f"{obj.name} {kind}", size, size, float_buffer=True, alpha=False)
    image.colorspace_settings.name = "Non-Color"
    for mat in obj.data.materials:
        nodes = mat.node_tree.nodes
        target = nodes.get("bake target") or nodes.new("ShaderNodeTexImage")
        target.name, target.image = "bake target", image
        nodes.active = target
    scene.cycles.samples, scene.cycles.use_denoising = samples, False
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.bake(type="EMIT" if kind == "glow" else "DIFFUSE", pass_filter=what, uv_layer="bake", margin=20 if kind == "colour" else 10, margin_type="EXTEND", use_clear=True)
    print(f"  {obj.name}: {kind} painted, {time.time() - started:.0f} s")
    return image


def pieces_of(obj, size):
    """A picture with a colour of its own for every piece of the surface, so that smooth() can tell where one ends and the next begins."""
    mesh = obj.data
    uv = np.empty(len(mesh.loops) * 2, "f4")
    mesh.uv_layers["bake"].uv.foreach_get("vector", uv)
    uv = uv.reshape(-1, 2) * size
    starts, totals = (np.empty(len(mesh.polygons), "i4") for _ in range(2))
    mesh.polygons.foreach_get("loop_start", starts)
    mesh.polygons.foreach_get("loop_total", totals)
    picture_, rng = np.ones((size, size, 4), "f4"), np.random.default_rng(3)
    for island in mesh_linked_uv_islands(mesh):
        spots = uv[np.concatenate([np.arange(starts[k], starts[k] + totals[k]) for k in island])]
        (x0, y0), (x1, y1) = np.floor(spots.min(0) - 1).clip(0).astype(int), np.ceil(spots.max(0) + 1).astype(int)
        picture_[y0:y1, x0:x1, :3] = rng.uniform(0.15, 0.95, 3)
    image = bpy.data.images.new(f"{obj.name} pieces", size, size, float_buffer=True, alpha=False)
    image.colorspace_settings.name = "Non-Color"
    image.pixels.foreach_set(picture_.ravel())
    return image


def smooth(image, guide):
    """Take the grain out of the light. `guide` shows where the pieces of the surface are."""
    room = bpy.data.scenes.new("smooth")
    room.camera = bpy.data.objects.new("smooth camera", bpy.data.cameras.new("smooth camera"))
    room.collection.objects.link(room.camera)
    room.render.engine, room.cycles.samples = "CYCLES", 1
    if args.cpu:
        room.cycles.device, room.render.compositor_device, room.render.compositor_denoise_device = "CPU", "CPU", "CPU"
    room.render.resolution_x, room.render.resolution_y = image.size
    room.use_nodes = True
    tree = room.node_tree
    tree.nodes.clear()
    source, pieces, clean, end = (tree.nodes.new(f"CompositorNode{n}") for n in ("Image", "Image", "Denoise", "Composite"))
    source.image, pieces.image = image, guide
    clean.use_hdr = True
    tree.links.new(source.outputs[0], clean.inputs["Image"])
    tree.links.new(pieces.outputs[0], clean.inputs["Albedo"])
    tree.links.new(clean.outputs[0], end.inputs[0])
    room.render.image_settings.file_format, room.render.image_settings.color_depth = "OPEN_EXR", "32"
    room.render.filepath = str(OUT / f"{image.name.replace(' ', '-')}-smooth.exr")
    bpy.ops.render.render(write_still=True, scene=room.name)
    done = bpy.data.images.load(room.render.filepath)
    done.colorspace_settings.name = "Non-Color"
    out = pixels(done)[..., :3].copy()
    Path(room.render.filepath).unlink()
    return out


def halved(a):
    """Half the size, every point the middle of four."""
    return (a[::2, ::2] + a[1::2, ::2] + a[::2, 1::2] + a[1::2, 1::2]) / 4


# what the page shows from close by, when the picture gets coarse: see grain.py. The number is kept with every corner.
GRAIN = {"wood": 1, "painted": 2, "rock": 3, "gravel": 4, "cloth": 5, "felt": 6, "cast": 7, "steel": 8}  # steel pans have no grain, but the page has to know which way up they lie
MADE_OF = {**dict.fromkeys(("old planks", "grey boards", "weathered", "deck", "terrace", "slats", "oak", "pine", "wood", "plank", "tub", "jetty boards", "dark planks", "grey steps", "step boards"), "wood"),
           **dict.fromkeys(("black boards", "white boards", "red boards", "annex boards", "panel", "white wall", "pale boards", "laminate", "red paint", "stained boards", "slatted fence"), "painted"),
           **dict.fromkeys(("stone", "bedrock", "shore stone", "slab stone", "granite", "flagstones", "cut rock", "laid stones"), "rock"), "gravel": "gravel", "steel pans": "steel", "mortar": "cast", "concrete": "cast", "fibre cement": "cast",
           **dict.fromkeys(("sofa", "linen", "duvet", "rug", "curtain", "old curtain", "cushion"), "cloth"), **dict.fromkeys(("felt", "old felt", "shingle", "tiles", "red tiles", "ridge tiles"), "felt")}
LEVEL_BOARDS = ("white boards", "slats", "white wall", "jetty boards", "step boards", "slatted fence")  # their joints run along the first side of a surface, not up from it


def grain(mesh):
    """For every face the way its grain runs, and what kind it is. Boards know it from how they are laid, furniture is taken to be sawn along its longest side."""
    names = [m.name if m else "" for m in mesh.materials]
    laid = mesh.uv_layers.get("uv")
    out = np.zeros((len(mesh.polygons), 4), "f4")
    out[:, 2] = 1
    for face in mesh.polygons:
        name = names[face.material_index]
        kind = MADE_OF.get(name)
        if not kind:
            continue
        out[face.index, 3] = GRAIN[kind]
        if kind not in ("wood", "painted"):
            continue
        spots, way = [mesh.vertices[v].co for v in face.vertices], None
        if laid and name != "wood":
            (a, b, c), (p, q, r) = spots[:3], (laid.data[i].uv for i in face.loop_indices[:3])
            (u1, v1), (u2, v2) = q - p, r - p
            det = u1 * v2 - u2 * v1
            if abs(det) > 1e-7:
                way = ((c - a) * v1 - (b - a) * v2) / -det if name in LEVEL_BOARDS else ((c - a) * u1 - (b - a) * u2) / det
        if way is None or way.length < 1e-6:
            way = max((b - a for a, b in zip(spots, spots[1:] + spots[:1])), key=lambda e: e.length)
        if way.length > 1e-6:
            way = way.normalized()
            out[face.index, :3] = way if (abs(way.z) > 0.7 and way.z > 0) or (abs(way.z) <= 0.7 and way.x > 0) else -way
    return out


def shape(obj, uv=True, normal=False):
    """Triangles, with every corner that differs in place or picture kept apart."""
    mesh = obj.data
    mesh.calc_loop_triangles()
    corner = np.empty(len(mesh.loop_triangles) * 3, "i4")
    mesh.loop_triangles.foreach_get("loops", corner)
    vertex = np.empty(len(mesh.loops), "i4")
    mesh.loops.foreach_get("vertex_index", vertex)
    place = np.empty(len(mesh.vertices) * 3, "f4")
    mesh.vertices.foreach_get("co", place)
    columns = [place.reshape(-1, 3)[vertex[corner]]]
    if uv:
        spot = np.empty(len(mesh.loops) * 2, "f4")
        mesh.uv_layers["bake"].uv.foreach_get("vector", spot)
        owner = np.empty(len(mesh.loop_triangles), "i4")
        mesh.loop_triangles.foreach_get("polygon_index", owner)
        columns += [spot.reshape(-1, 2)[corner], np.round(np.repeat(grain(mesh)[owner], 3, axis=0), 2)]
    if normal:
        faces = np.empty(len(mesh.loop_triangles) * 3, "f4")
        mesh.loop_triangles.foreach_get("normal", faces)
        columns.append(np.repeat(faces.reshape(-1, 3), 3, axis=0))
    rows = np.concatenate(columns, 1).astype("f4")
    _, first, index = np.unique(np.round(rows * 20000).astype("i8"), axis=0, return_index=True, return_inverse=True)
    return {"rows": rows[first], "index": index.ravel().astype("u4")}


def bake_group(name):
    name = MARK + name
    objects, version = GROUPS[name]
    stage(version)
    use_gpu(args.samples)
    WATER.hide_render = True  # it takes long and changes little
    for modifier in list(GROUND[0].modifiers):  # the grass
        GROUND[0].modifiers.remove(modifier)
    size = args.size // {"neighbour": 4}.get(name, 1)
    one = join(name, objects)
    for kind, materials in (("clear", SEE_THROUGH), ("dark", DARK_GLASS if version in ("whole", "old") and name != "cabin" else ()), ("mirror", ("mirror",) if name == "cabin" else ())):
        slots = np.empty(len(one.data.polygons), "i4")
        one.data.polygons.foreach_get("material_index", slots)
        pane = split(one, np.isin(np.array([m.name if m else "" for m in one.data.materials])[slots], materials), f"{name} {kind} glass")
        if pane:
            np.savez(OUT / f"{name}-{kind}.npz", **shape(pane, uv=False, normal=True))
    tidy(one)
    pieces = [one]
    if name in ("cabin", "yard"):  # what is inside the rooms, and inside the storage, gets a picture of its own
        centres = np.empty(len(one.data.polygons) * 3, "f4")
        normals = np.empty(len(one.data.polygons) * 3, "f4")
        one.data.polygons.foreach_get("center", centres)
        one.data.polygons.foreach_get("normal", normals)
        at = centres.reshape(-1, 3) + normals.reshape(-1, 3) * 0.03
        if name == "cabin":
            x, t, z = (at[:, :2] - points["MN"][:2]) @ across, SEA - (at[:, :2] - points["MN"][:2]) @ out_to_sea, at[:, 2] - FLOOR
            within = (abs(x) < new_cabin.HALF + 0.02) & (t > -0.02) & (t < new_cabin.LONG + 0.02) & (z > -0.02) & (z < new_cabin.lining(0) - new_cabin.SLOPE * abs(x) + 0.05)
        else:
            (x0, t0, x1, t1), w = new_cabin.STORAGE["walls"], new_cabin.STORAGE["wall"]
            x, t, z = (at[:, :2] - points["T3"][:2]) @ edge, (at[:, :2] - points["T3"][:2]) @ np.array([edge[1], -edge[0]]), at[:, 2] - STORE
            within = (x > x0 + w - 0.02) & (x < x1 - w + 0.02) & (t > t0 + 0.05) & (t < t1 - w + 0.02) & (z > -0.02) & (z < new_cabin.STORAGE["height"] + 0.02)
        pieces = [split(one, within, f"{name}-in"), one]
        one.name = f"{name}-out"
    sizes = {piece: size // 2 if piece.name == "yard-in" else size for piece in pieces}
    for piece, size in sizes.items():
        unfold(piece, size)
    everything = [o for o in scene.objects if o.type == "MESH" and not o.hide_render]
    rest = [o for o in everything if o not in SPECIAL and o not in sizes]
    if rest:  # one shape instead of a thousand: the graphics card gets ready much sooner
        everything = [o for o in everything if o not in rest] + [join("the rest", rest)]
    for piece, size in sizes.items():
        if args.piece and piece.name != args.piece:
            continue
        for obj in everything:
            obj.hide_render = obj != piece
        colour = halved(pixels(paint(piece, "colour", size * 2, 6, {"COLOR"}))[..., :3]).astype("f2")  # painted twice as fine, or a joint between two boards comes out as a row of dots
        glow = pixels(paint(piece, "glow", size // 2, 2, {"EMIT"}))[..., :3].astype("f2")
        for obj in everything:
            obj.hide_render = False
        fine, samples = (size, args.samples // 2) if piece.name == "cabin-in" else (size // 2, args.samples)  # in the rooms you come closest
        light = smooth(paint(piece, "light", fine, samples, {"DIRECT", "INDIRECT"}), pieces_of(piece, fine)).astype("f2")
        np.savez(OUT / f"{piece.name}.npz", colour=colour, light=light, glow=glow, **shape(piece))
        print(f"PIECE {piece.name} {len(piece.data.polygons)} faces, {time.time() - started:.0f} s")


def by_an_edge(x, t):
    """Where the ground meets the walls, the paving, the path and the steps, and the crushed stone beside them. Fewer points there would let it through."""
    (x0, t0, x1, _), (east, back), (_, foot, b, start) = new_site.STORAGE, new_site.YARD, new_site.WALK_BOX
    paved = [*new_cabin.PLAN["paving"], (x0 + 0.2, t0 - 1.35, east, t0), (x1, t0 - 1.35, east, back), (new_site.CABIN[2], foot, b, start)]
    close = np.minimum.reduce([new_site.away(x, t, box) for box in paved]) < 0.35
    for a0, b0, a1, b1 in (new_site.CABIN, new_site.STORAGE):  # under these only a strip along the walls
        close |= (new_site.away(x, t, (a0, b0, a1, b1)) < 0.35) & (np.maximum.reduce([a0 - x, x - a1, b0 - t, t - b1]) > -0.35)
    return close


def by_the_old_walls(x, t):
    """Where the ground meets the walls of today's cabin and the edge of its yard."""
    px, py = new_site.world(x, t)
    a, b = ((px - points["MN"][0]) * way[0] + (py - points["MN"][1]) * way[1] for way in (across, out_to_sea))
    walls = ((-2.6, -13.4, 2.62, -0.81), (2.62, -15.78, 7.45, -13.2), (-6.3, -5.25, -2.6, -0.8))
    off = np.minimum.reduce([np.hypot(np.maximum(np.maximum(x0 - a, a - x1), 0), np.maximum(np.maximum(y0 - b, b - y1), 0)) for x0, y0, x1, y1 in walls])
    return ((off > 0) & (off < 0.3)) | (np.abs(new_site.beside(px, py, new_site.site["back_yard"]["ring"]) - 0.12) < 0.119)


def by_the_pit(x, t):
    """Along the edge of the pit, where the ground has a hole."""
    dug = digging.dug(x, t) > 0.06
    wide = int(np.argmax(np.diff(new_site.world(x, t)[0]) < 0)) + 1  # the ground is a grid, row by row
    near = dug.reshape(-1, wide)
    for _ in range(4):
        grown = near.copy()
        grown[1:] |= near[:-1]
        grown[:-1] |= near[1:]
        grown[:, 1:] |= near[:, :-1]
        grown[:, :-1] |= near[:, 1:]
        near = grown
    return near.ravel()


def pokes_through(mesh):
    """How far the ground with fewer points comes up through the crushed stone, the path with its steps, and the paving, at the most. Less than 0 is under them."""
    tree = BVHTree.FromPolygons([tuple(v.co) for v in mesh.vertices], [tuple(p.vertices) for p in mesh.polygons])
    (x0, t0, x1, _), (east, back), (a, foot, b, start) = new_site.STORAGE, new_site.YARD, new_site.WALK_BOX
    paving = lambda x, t: new_site.STORE - 0.05
    places = {"stone by the wall": ((new_site.CABIN[2], new_site.CABIN[1], a, start), lambda x, t: float(new_site.grade(x, t)) + 0.02), "stone by the steps": ((x1, foot, a, new_site.CABIN[1]), lambda x, t: float(new_site.grade(x, t)) + 0.02),
              "path": ((a + 0.10, foot, b - 0.10, start), lambda x, t: float(new_site.surface(x, t))), "yard": ((x1, t0 - 1.20, east - 0.10, back), paving), "paving": ((x0 + 0.35, t0 - 1.20, x1, t0), paving)}
    out = {}
    for name, ((u0, v0, u1, v1), top) in places.items():
        for x in np.arange(u0 + 0.05, u1, 0.1):
            for t in np.arange(v0 + 0.05, v1, 0.1):
                px, py = new_site.world(x, t)
                hit = tree.ray_cast(Vector((float(px), float(py), 40)), Vector((0, 0, -1)))[0]
                over = hit.z - FLOOR - top(x, t) if hit else -9.0
                out[name] = max(out.get(name, (-9.0, 0, 0)), (over, round(float(x), 2), round(float(t), 2)))
    return out


def ground():
    """The shape of the ground with fewer points: about as many as a phone can draw."""
    for obj, share, name in ((GROUND[0], 0.14, "near"), (GROUND[1], 0.035, "wide"))[: 2 if NEW else 1]:
        for modifier in list(obj.modifiers):
            obj.modifiers.remove(modifier)
        fewer = obj.modifiers.new("fewer", "DECIMATE")
        fewer.ratio = share
        if name == "near":
            at = np.empty(len(obj.data.vertices) * 3, "f4")
            obj.data.vertices.foreach_get("co", at)
            free = obj.vertex_groups.new(name="may go")
            keep = {"new": by_an_edge, "today": by_the_old_walls, "dig": by_the_pit}[args.stage](*new_site.own(*at.reshape(-1, 3)[:, :2].T))
            free.add(np.flatnonzero(~keep).tolist(), 1.0, "REPLACE")
            fewer.vertex_group, fewer.vertex_group_factor = free.name, 1000
        less = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = less.to_mesh()
        mesh.calc_loop_triangles()
        place, index = np.empty(len(mesh.vertices) * 3, "f4"), np.empty(len(mesh.loop_triangles) * 3, "i4")
        mesh.vertices.foreach_get("co", place)
        mesh.loop_triangles.foreach_get("vertices", index)
        np.savez(OUT / f"{MARK}ground-{name}.npz", rows=place.reshape(-1, 3), index=index.astype("u4"))
        print(f"PIECE {MARK}ground-{name} {len(mesh.vertices)} points, {len(mesh.loop_triangles)} triangles, {time.time() - started:.0f} s")
        if name == "near" and NEW:
            high = pokes_through(mesh)
            print("GROUND over what lies on it:", ", ".join(f"{name} {v:.2f} m at {x}, {t}" for name, (v, x, t) in high.items()))
            assert max(high.values())[0] < 0, "the ground comes up through the path or the paving"
        less.to_mesh_clear()


ABOVE = {"near": (-27.0, -24.0, 15.0, 36.0, 68, 96), "wide": (-119.0, -106.0, 111.0, 128.0, 16, 48)}  # x0, y0, x1, y1, pixels per metre, samples


def above(names=("near", "wide")):
    """The ground from straight above, with its grass, and with the shadows of everything that stands on it."""
    stage({"new": "whole", "today": "old", "dig": "pit"}[args.stage])
    use_gpu(32)
    for obj in scene.objects:
        if obj.type == "MESH" and obj not in GROUND + parts.get("pit", []):
            obj.visible_camera = False
    WATER.hide_render = True
    for name in names:
        *window, fine, samples = ABOVE[name]
        if name == "wide":  # too far away to see blades of grass; web_pack.py matches the colour to the near picture
            for obj in GROUND:
                obj.modifiers.clear()
        light = picture(f"{MARK}above-{name}", *look_down(window, fine), samples)[..., :3]
        np.savez(OUT / f"{MARK}above-{name}.npz", light=light.astype("f2"), window=np.array(window))
        print(f"PIECE {MARK}above-{name} {light.shape}, {time.time() - started:.0f} s")


def look_down(window, fine):
    """The camera straight above x0, y0, x1, y1. How many pixels wide and tall that is."""
    (x0, y0, x1, y1), camera = window, scene.camera
    camera.data.type, camera.data.clip_start, camera.data.clip_end = "ORTHO", 1, 400
    camera.rotation_euler, camera.location = (0, 0, 0), ((x0 + x1) / 2, (y0 + y1) / 2, 150)
    camera.data.ortho_scale = max(x1 - x0, y1 - y0)
    return round((x1 - x0) * fine), round((y1 - y0) * fine)


def cover():
    """What lies on the ground near the cabin: lawn in red, heath in green, crushed stone in blue. Half as strong where something stands or lies on it, so that nothing grows there."""
    stage({"new": "whole", "today": "old", "dig": "pit"}[args.stage])
    use_gpu(16)
    for obj in GROUND:
        obj.modifiers.clear()
    tree = GROUND[0].data.materials[0].node_tree
    green, lawn, road, seabed = (tree.nodes[f"share of {name}"].outputs["Result"] for name in ("green", "lawn", "road", "seabed"))
    left, parts_ = 1.0, []
    for share in (seabed, road, lawn, green):  # the first of them lies on top
        parts_.append(_math(tree, "MULTIPLY", share, left))
        left = _math(tree, "MULTIPLY", _math(tree, "SUBTRACT", 1.0, share), left)
    join_, glow = tree.nodes.new("ShaderNodeCombineColor"), tree.nodes.new("ShaderNodeEmission")
    for slot, part in zip(join_.inputs, (parts_[2], parts_[3], parts_[1])):
        tree.links.new(part, slot)
    tree.links.new(join_.outputs[0], glow.inputs["Color"])
    tree.links.new(glow.outputs[0], tree.nodes["Material Output"].inputs["Surface"])
    *window, _, _ = ABOVE["near"]
    size, seen, hidden = look_down(window, 16), [], {*TREES, *FAR, WATER}
    for free in (False, True):
        for obj in scene.objects:
            if obj in hidden:
                obj.hide_render = True
            elif obj.type == "MESH" and obj not in GROUND:
                obj.visible_camera, obj.is_holdout = free, True
        seen.append(picture(f"{MARK}cover", *size, 16, alpha=True)[..., :3].clip(0, 1))
    seen = (seen[0] + np.minimum(*seen)) / 2
    np.savez(OUT / f"{MARK}cover.npz", seen=seen.astype("f2"))
    print(f"PIECE {MARK}cover {seen.shape}, lawn {(seen[..., 0] > 0.75).mean():.2f}, heath {(seen[..., 1] > 0.75).mean():.2f}, crushed stone {(seen[..., 2] > 0.3).mean():.2f}, {time.time() - started:.0f} s")


def _math(tree, op, a, b):
    made = tree.nodes.new("ShaderNodeMath")
    made.operation = op
    for slot, value in zip(made.inputs, (a, b)):
        if isinstance(value, float):
            slot.default_value = value
        else:
            tree.links.new(value, slot)
    return made.outputs[0]


# what grows round your feet: which plant, how many of them in how wide and deep a row, and how wide and high the picture is
PLANTS = [("lawn0", 5, 0.025, 0.03, 0.20, 0.075), ("lawn1", 4, 0.02, 0.03, 0.19, 0.075), ("lawn2", 5, 0.03, 0.03, 0.21, 0.075),
          ("long grass", 3, 0.14, 0.10, 0.70, 0.42), ("long grass", 2, 0.08, 0.06, 0.60, 0.42), ("bilberry bush", 3, 0.11, 0.07, 0.82, 0.41), ("bilberry bush", 2, 0.06, 0.05, 0.70, 0.41), ("heather bush", 3, 0.10, 0.07, 0.74, 0.38)]


def plants():
    """Tufts of grass and heath from the side, for the page to put up round your feet."""
    use_gpu(96)
    for obj in scene.objects:
        if obj.type == "MESH":
            obj.hide_render = True
    scene.objects["sun"].data.angle = math.radians(25)
    camera, chance, sheet = scene.camera, random.Random(4), []
    camera.data.type, camera.data.clip_start, camera.data.clip_end = "ORTHO", 0.1, 50
    size = 512
    for kind, count, wide, deep, across_, high in PLANTS:
        made = []
        for _ in range(count):
            obj = bpy.data.objects.new("one tuft", plant.bush(kind, chance) if "bush" in kind else bpy.data.objects[kind].data)
            obj.location, obj.rotation_euler, obj.scale = (chance.uniform(-wide, wide), chance.uniform(-deep, deep), 500), (0, 0, chance.uniform(0, 6.28)), [chance.uniform(0.8, 1.05)] * 3
            scene.collection.objects.link(obj)
            made.append(obj)
        tilt = math.radians(8)
        camera.location = (0, -10 * math.cos(tilt), 500 + high / 2 + 10 * math.sin(tilt))
        camera.rotation_euler = (math.pi / 2 - tilt, 0, 0)
        camera.data.ortho_scale = across_
        scene.render.pixel_aspect_x = across_ / high  # every kind fills its square, whatever its shape
        seen = picture("one plant", 2 * size, 2 * size, 96, alpha=True)
        sheet.append((seen[::2, ::2] + seen[1::2, ::2] + seen[::2, 1::2] + seen[1::2, 1::2]) / 4)
        for obj in made:
            bpy.data.objects.remove(obj)
    np.savez(OUT / "plants.npz", sheet=np.concatenate(sheet, 1).astype("f2"), sizes=np.array([p[-2:] for p in PLANTS], "f4"))
    print(f"PIECE plants {len(sheet)} kinds, {time.time() - started:.0f} s")


def write_list():
    (OUT / f"list-{args.stage}.json").write_text(json.dumps([about(o) for o in others]))
    print(f"PIECE list {len(others)} things")


KINDS = (("pine", 0), ("pine", 1), ("pine", 2), ("coast pine", 0), ("coast pine", 1), ("birch", 0), ("birch", 1), ("bush", 0), ("bush", 1))
TILE, TURNS = (448, 512), 8


def standing():
    """Where the trees stand, as rows of x, y, z, size and which of KINDS, and the shapes of every kind."""
    stand, own = [], {}
    for obj in TREES:
        kind, number = obj.name.split(".")[0], obj.data.name
        own.setdefault(kind, {}).setdefault(number, obj.data)
        x, y, z = obj.matrix_world.translation
        if math.hypot(x, y) < 165:
            stand.append((kind, number, x, y, z, obj.matrix_world.to_scale().x))
    first = {kind: next(i for i, k in enumerate(KINDS) if k[0] == kind) for kind, _ in KINDS}
    count = {kind: sum(k[0] == kind for k in KINDS) for kind, _ in KINDS}
    names = {kind: sorted(own[kind]) for kind in own}
    rows = [(x, y, z, s, first[kind] + names[kind].index(number) % count[kind]) for kind, number, x, y, z, s in stand]
    return np.array(rows, "f4"), {kind: [own[kind][k] for k in names[kind]] for kind in own}


def stand_again():
    if not NEW:
        rows, _ = standing()
        np.savez(OUT / f"{MARK}stand.npz", stand=rows)
        return print(f"PIECE {MARK}stand {len(rows)} trees")
    old, (rows, _) = dict(np.load(OUT / "trees.npz")), standing()  # all of it read before it is written over
    np.savez(OUT / "trees.npz", sheet=old["sheet"], sizes=old["sizes"], stand=rows)
    print(f"PIECE trees {len(rows)} trees, {len(old['stand'])} before, {time.time() - started:.0f} s")


def floor_of_grass():
    """What a tree stands on while its picture is taken: it is not in the picture, but it throws its light up under the crown."""
    floor = bpy.data.objects.new("floor", bpy.data.meshes.new("floor"))
    floor.data.from_pydata([(-60, -60, 0), (60, -60, 0), (60, 60, 0), (-60, 60, 0)], [], [(0, 1, 2, 3)])
    grass = bpy.data.materials.new("grass")
    grass.use_nodes = True
    grass.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.10, 0.12, 0.045, 1)
    floor.data.materials.append(grass)
    floor.visible_camera = False
    scene.collection.objects.link(floor)
    return floor


def trees():
    """Every kind of tree from eight sides, and where the trees stand. Several processes can share this: each takes a picture nobody has begun."""
    use_gpu(48)
    stand, sorted_ = standing()
    for obj in scene.objects:
        if obj.type == "MESH":
            obj.hide_render = True
    floor_of_grass()
    camera = scene.camera
    camera.data.type, camera.data.clip_start, camera.data.clip_end = "ORTHO", 1, 400
    chosen, sizes = [], []
    for kind, number in KINDS:
        mesh = sorted_[kind][number % len(sorted_[kind])]
        spread = np.array([v.co for v in mesh.vertices])
        reach, tall = float(np.quantile(np.hypot(spread[:, 0], spread[:, 1]), 0.9995)), float(spread[:, 2].max())
        wide = max(2 * reach, tall * TILE[0] / TILE[1]) * 1.02
        chosen.append(mesh)
        sizes.append((wide, wide * TILE[1] / TILE[0]))
    tile = lambda column, row: OUT / f"tree-{column}-{row}.npy"
    tree = None
    for column, row in np.ndindex(len(KINDS), TURNS):
        if tile(column, row).exists():
            continue
        try:
            tile(column, row).with_suffix(".begun").touch(exist_ok=False)
        except FileExistsError:
            continue
        if tree is None or tree.data != chosen[column]:
            if tree:
                bpy.data.objects.remove(tree)
            tree = bpy.data.objects.new("one tree", chosen[column])
            scene.collection.objects.link(tree)
        wide, high = sizes[column]
        angle = row * math.tau / TURNS  # the camera stands on this side, counted from east towards north
        camera.location = (60 * math.cos(angle), 60 * math.sin(angle), high / 2)
        camera.rotation_euler = (math.pi / 2, 0, angle + math.pi / 2)
        camera.data.ortho_scale = max(wide, high)
        np.save(tile(column, row), picture(f"tree-{column}-{row}", TILE[0], TILE[1], 48, alpha=True).astype("f2"))
    while any(not tile(column, row).exists() for column, row in np.ndindex(len(KINDS), TURNS)):
        time.sleep(1)  # another process has the last ones
    time.sleep(1)
    sheet = np.concatenate([np.concatenate([np.load(tile(column, row)) for row in range(TURNS)]) for column in range(len(KINDS))], axis=1)
    np.savez(OUT / "trees.npz", sheet=sheet, sizes=np.array(sizes, "f4"), stand=stand)
    print(f"PIECE trees {len(stand)} trees, {time.time() - started:.0f} s")


for job in args.job.split(","):
    {"ground": ground, "above": above, "above-near": lambda: above(["near"]), "above-wide": lambda: above(["wide"]), "trees": trees, "stand": stand_again, "list": write_list, "cover": cover, "plants": plants,
     **{name: lambda make=make: make(SimpleNamespace(**globals())) for name, make in (("far", far_model.far), ("far-wide", far_model.far_wide), ("far-trees", far_model.far_trees), ("horizon", far_model.horizon))}}.get(job, lambda: bake_group(job))()
print(f"DONE {args.job} {time.time() - started:.0f} s")
