"""The land, the trees and the houses round the bay, where they really are. build_scene.py puts them round the ground that it has itself.

Everything comes from surroundings.npz, which scripts/make_surroundings.py makes from open map data: ground and surfaces (c) Kartverket (CC BY 4.0), outlines of
houses (c) OpenStreetMap contributors (ODbL). Metres east and north of the address point, heights in NN2000, like everywhere else.

Three kinds of land, from near to far:
  close   all that can be seen from the plot, also if nothing on our headland were in the way: the ground every half metre, and every tree by itself
  cloth   the rest of a square of 2.5 km, seen only from the air: one surface that lies over the treetops, every 5 m
  round   and out to 14 km, coarser the further off; finer where a gap between the islands lets you see so far
"""
import math
from pathlib import Path

import bpy
import numpy as np

import forest
import new_site
from surroundings_air import AIR, AIRLIGHT

# "measured": every spot of ground, every roof and every tree has the colour that the survey of 2026 saw there. "by eye": only the colours that the model had before.
COLOURS = "measured"
WATER, ROCK, PLANTS, GRASS, GRAVEL = range(5)
BOX = (-126.75, -107.75, 110.25, 130.25)  # the ground that build_scene.py makes, x0, y0, x1, y1
BEND = 14650000.0  # how much the far land sinks behind the curve of the sea: distance squared through this

raw = dict(np.load(Path(__file__).resolve().parent / "surroundings.npz"))
X0, Y0, SIDE = (float(v) for v in raw["square"])
SIDE = int(SIDE)


def _heights(a, step):
    return np.cumsum(a.astype("i4"), 0) * step


def _light(a):
    return (a.astype("f4") / 255) ** 2


def _mask(name):
    return np.unpackbits(raw[name])[: SIDE * SIDE].reshape(SIDE, SIDE).astype(bool)


def _spread(a):
    """Cells of 1 m, four values each, back on a grid of half metres."""
    keep = _mask("keep")
    out = np.zeros((SIDE, SIDE, 2, 2), a.dtype)
    out[keep] = a.reshape(-1, 2, 2)
    return out.swapaxes(1, 2).reshape(2 * SIDE, 2 * SIDE)


def _between(a, west, south, cell, x, y):
    return new_site._between(a, west, south, cell, x, y)


# ---------- what the ground that the model has already gets from here ----------
ISLETS = (-44.0, 46.0, 33.0, 86.0)  # x0, y0, x1, y1: in here both islets in front of the plot are made by islet_land(), finer than the ground round them


def _on_islets(x, y):
    return (x > ISLETS[0]) & (x < ISLETS[2]) & (y > ISLETS[1]) & (y < ISLETS[3])


def without_islets(ground, sea, x, y):
    """The ground without the two islets, which the laser of 2013 rounds off. Returns it, and where the sea is."""
    here = _on_islets(x, y)
    inside = np.minimum.reduce([x - ISLETS[0], ISLETS[2] - x, y - ISLETS[1], ISLETS[3] - y])  # metres from the edge of that place, which the islets keep 4.8 m away from
    deep = np.clip(inside / 4, 0, 1)
    deep = deep * deep * (3 - 2 * deep)  # a slope and not a step, which would show from the air
    return np.minimum(ground, ground + (-2.5 - ground) * deep).astype(ground.dtype), None if sea is None else sea | here


def growth(x, y, guess):
    """Where plants grow and where the rock is bare, outside what the photos show: 1 and 0, as the colours of 2026 have it."""
    west, south, cell = raw["near_at"]
    kind = raw["near_kind"]
    i, j = np.round((x - west) / cell).astype(int), np.round((y - south) / cell).astype(int)
    ok = (i >= 0) & (i < kind.shape[1]) & (j >= 0) & (j < kind.shape[0])
    found = kind[np.clip(j, 0, kind.shape[0] - 1), np.clip(i, 0, kind.shape[1] - 1)]
    return np.where(ok & (found != WATER), np.isin(found, (PLANTS, GRASS)) * 1.0, guess)


LONE_PINE = (2.2, 71.7, 7.3, 3.3)  # at the left end of the islet: place, height and half width in the photo over the bay. The survey from above cuts a metre off its narrow top


def _rows():
    t = raw["trees"].astype("f4")
    rows = np.column_stack([t[:, 0] / 10, t[:, 1] / 10, t[:, 2] / 20, t[:, 3] / 20, t[:, 4] / 50])
    rows[np.hypot(rows[:, 0] - LONE_PINE[0], rows[:, 1] - LONE_PINE[1]).argmin(), 3:] = LONE_PINE[2:]
    return rows, raw["trees_leaf"] / 250, _light(raw["trees_tone"])


def near_trees():
    """The trees on the ground that the model has already, as (kind, x, y, height, number) for trees.py. Each keeps its number, and so its place and its shape, in every stage."""
    rows, leaf, _ = _rows()
    out = []
    for number, ((x, y, _, high, wide), green) in enumerate(zip(rows.tolist(), (leaf > 0.05).tolist())):
        if BOX[0] + 1 < x < BOX[2] - 1 and BOX[1] + 1 < y < BOX[3] - 1 and not _on_islets(x, y):
            kind = "bush" if high < 3.2 else "birch" if not green else "coast pine" if high < 8.5 else "pine"
            out.append((kind, x, y, high, number))
    return out


# ---------- materials ----------
def air(mat):
    """Lays the air between the camera and the far land over a material."""
    tree = mat.node_tree
    end = tree.nodes["Material Output"].inputs["Surface"]
    source = end.links[0].from_socket
    far, strength = tree.nodes.new("ShaderNodeCameraData"), tree.nodes.new("ShaderNodeCombineColor")
    clear = tree.nodes.new("ShaderNodeCombineColor")
    for k, (loss, light) in enumerate(zip(AIR, AIRLIGHT)):
        lose, left, add, give = (tree.nodes.new("ShaderNodeMath") for _ in range(4))
        lose.operation, left.operation, add.operation, give.operation = "MULTIPLY", "EXPONENT", "SUBTRACT", "MULTIPLY"
        tree.links.new(far.outputs["View Distance"], lose.inputs[0])
        lose.inputs[1].default_value, lose.label = -loss, "air"
        tree.links.new(lose.outputs[0], left.inputs[0])
        add.inputs[0].default_value = 1
        tree.links.new(left.outputs[0], add.inputs[1])
        tree.links.new(add.outputs[0], give.inputs[0])
        give.inputs[1].default_value = light
        tree.links.new(give.outputs[0], strength.inputs[k])
        tree.links.new(left.outputs[0], clear.inputs[k])
    # how much of the surface still shows is taken as one number, the middle of the three colours: a shader cannot be multiplied by a colour
    split = tree.nodes.new("ShaderNodeSeparateColor")
    tree.links.new(clear.outputs[0], split.inputs[0])
    veil, glow, both, seen, pick = (tree.nodes.new(f"ShaderNode{n}") for n in ("MixShader", "Emission", "AddShader", "LightPath", "MixShader"))
    dark = tree.nodes.new("ShaderNodeBsdfTransparent")
    dark.inputs["Color"].default_value = (0, 0, 0, 1)
    tree.links.new(split.outputs[1], veil.inputs[0])
    tree.links.new(dark.outputs[0], veil.inputs[1])
    tree.links.new(source, veil.inputs[2])
    tree.links.new(strength.outputs[0], glow.inputs["Color"])
    tree.links.new(veil.outputs[0], both.inputs[0])
    tree.links.new(glow.outputs[0], both.inputs[1])
    tree.links.new(seen.outputs["Is Camera Ray"], pick.inputs[0])
    tree.links.new(source, pick.inputs[1])
    tree.links.new(both.outputs[0], pick.inputs[2])
    tree.links.new(pick.outputs[0], end)
    return mat


def air_on_leaves(mat):
    """The same for leaves, which are cut out of a picture: no air where the picture is clear."""
    tree = mat.node_tree
    end = tree.nodes["Material Output"].inputs["Surface"]
    cut = end.links[0].from_node
    if cut.type != "MIX_SHADER":
        return air(mat)
    solid, clear_ = cut.inputs[2].links[0].from_socket, cut.inputs[2]
    far, seen = tree.nodes.new("ShaderNodeCameraData"), tree.nodes.new("ShaderNodeLightPath")
    lose, left, on = (tree.nodes.new("ShaderNodeMath") for _ in range(3))
    lose.operation, left.operation, on.operation = "MULTIPLY", "EXPONENT", "SUBTRACT"
    lose.inputs[1].default_value, lose.label, on.inputs[0].default_value = -AIR[1], "air", 1
    tree.links.new(far.outputs["View Distance"], lose.inputs[0])
    tree.links.new(lose.outputs[0], left.inputs[0])
    tree.links.new(left.outputs[0], on.inputs[1])
    share, glow, mixed = tree.nodes.new("ShaderNodeMath"), tree.nodes.new("ShaderNodeEmission"), tree.nodes.new("ShaderNodeMixShader")
    share.operation = "MULTIPLY"
    tree.links.new(on.outputs[0], share.inputs[0])
    tree.links.new(seen.outputs["Is Camera Ray"], share.inputs[1])
    blue = [light * loss / AIR[1] for loss, light in zip(AIR, AIRLIGHT)]  # over a short way the air is bluer than the sky at the horizon
    glow.inputs["Color"].default_value = (*blue, 1)
    tree.links.new(share.outputs[0], mixed.inputs[0])
    tree.links.new(solid, mixed.inputs[1])
    tree.links.new(glow.outputs[0], mixed.inputs[2])
    tree.links.new(mixed.outputs[0], clear_)
    return mat


def clear_air():
    """Takes the air away again, for the pictures of the page, which lays it over them itself."""
    for mat in bpy.data.materials:
        for node in mat.node_tree.nodes if mat.use_nodes else ():
            if node.label == "air":
                node.inputs[1].default_value = 0


def _attribute(m, name):
    made = m.tree.nodes.new("ShaderNodeAttribute")
    made.attribute_name = name
    return made.outputs["Color"]


def _close_material(Mat, gneiss, name="far land"):
    """Rock, heath, grass and gravel as near the cabin, each spot lighter, darker, warmer or colder as it is there."""
    m = Mat(name, rough=0.92)
    rock, relief = gneiss(m)
    place = m.tree.nodes.new("ShaderNodeNewGeometry").outputs["Position"]
    split = m.tree.nodes.new("ShaderNodeSeparateXYZ")
    m.link(place, split.inputs[0])
    # joints and blocks that still show across the bay. They run steeply, and come and go
    bend = m.node("ShaderNodeTexNoise", Scale=0.35, Detail=3)
    m.link(place, bend.inputs["Vector"])
    bent = m.tree.nodes.new("ShaderNodeVectorMath")
    bent.operation = "MULTIPLY_ADD"
    m.link(bend.outputs["Color"], bent.inputs[0])
    bent.inputs[1].default_value = (1.6, 1.6, 1.6)
    m.link(place, bent.inputs[2])
    cracks = None
    for scale, stretch, wide in ((0.30, (1.0, 1.0, 0.30), 0.020), (0.85, (1.0, 1.0, 0.36), 0.020)):
        turned = m.tree.nodes.new("ShaderNodeMapping")
        turned.inputs["Scale"].default_value = stretch
        m.link(bent.outputs[0], turned.inputs["Vector"])
        cells = m.node("ShaderNodeTexVoronoi", Scale=scale)
        cells.feature = "DISTANCE_TO_EDGE"
        m.link(turned.outputs[0], cells.inputs["Vector"])
        crack = m.math("MULTIPLY", m.fade(cells.outputs["Distance"], wide, 0.0), m.fade(m.noise(0.5 * scale + 0.1, 3), 0.55, 0.68))
        cracks = crack if cracks is None else m.math("MAXIMUM", cracks, crack)
    rock = m.mix(1.0, rock, (0.74, 0.725, 0.70, 1), "MULTIPLY")
    rock = m.mix(1.0, rock, m.ramp(m.noise(0.55, 8, 0.7, (1.0, 1.0, 0.30)), (0.32, "#9a9a9c"), (0.60, "#ffffff")), "MULTIPLY")  # darker streaks down the faces
    level = m.math("ADD", split.outputs["Z"], m.math("MULTIPLY", m.math("SUBTRACT", m.noise(0.8, 6, 0.65), 0.5), 1.1))
    washed = m.math("MULTIPLY", m.fade(level, 1.75, 0.65), m.fade(m.noise(0.30, 3), 0.25, 0.45))
    rock = m.mix(washed, rock, m.mix(1.0, rock, (1.68, 1.38, 1.15, 1), "MULTIPLY"))  # the waves keep it clean: no lichen, and the pale red of the stone shows
    rock = m.mix(m.math("MULTIPLY", cracks, 0.50), rock, (0.055, 0.050, 0.042, 1))
    wet = m.fade(m.math("ADD", split.outputs["Z"], m.math("MULTIPLY", m.math("SUBTRACT", m.noise(1.2, 6), 0.5), 0.30)), 0.05, 0.22)
    plants = m.ramp(m.noise(0.9, 9, 0.72), (0.28, "#353c22"), (0.48, "#4f5a2e"), (0.66, "#68693a"), (0.80, "#7f714d"))
    grass = m.ramp(m.noise(0.9, 8, 0.7), (0.3, "#64763a"), (0.7, "#8a9a4c"))
    gravel = m.ramp(m.noise(9, 8, 0.8), (0.3, "#7f7b75"), (0.7, "#a39d94"))
    shade = m.mix(m.attribute("woods"), (1, 1, 1, 1), (0.30, 0.31, 0.27, 1))
    plants = m.mix(1.0, plants, shade, "MULTIPLY")
    ragged = m.math("MULTIPLY", m.math("SUBTRACT", m.noise(1.9, 9, 0.75), 0.5), 1.0)
    look = plants
    for field, what in (("rock", rock), ("grass", grass), ("gravel", gravel)):
        look = m.mix(m.fade(m.math("ADD", m.attribute(field), ragged), 0.42, 0.58), look, what)
    look = m.mix(1.0, look, _attribute(m, "own tone"), "MULTIPLY")
    look = m.mix(wet, (0.050, 0.046, 0.034, 1), look)  # the dark band that the tide leaves
    m.color(look)
    return air(m.bump(m.math("SUBTRACT", m.math("MULTIPLY", relief, 1.5), m.math("MULTIPLY", cracks, 1.3)), 0.85, 0.22).mat)


def _washed(Mat, gneiss):
    """The stones at the water: pale red where the waves reach, grey on top."""
    m = Mat("washed stone", rough=0.9)
    look, height = gneiss(m)
    split = m.tree.nodes.new("ShaderNodeSeparateXYZ")
    m.link(m.tree.nodes.new("ShaderNodeNewGeometry").outputs["Position"], split.inputs[0])
    level = m.math("ADD", split.outputs["Z"], m.math("MULTIPLY", m.math("SUBTRACT", m.noise(0.9, 6, 0.65), 0.5), 1.0))
    look = m.mix(m.fade(level, 1.9, 0.9), m.mix(1.0, look, (0.90, 0.90, 0.90, 1), "MULTIPLY"), m.mix(1.0, look, (1.46, 1.33, 1.22, 1), "MULTIPLY"))
    m.color(m.mix(m.fade(split.outputs["Z"], 0.02, 0.16), (0.055, 0.050, 0.036, 1), look))
    return m.bump(height, 0.6, 0.06).mat


def _cloth_material(Mat):
    """Woods, fields and roofs from far above: the colour that was measured, in crowns."""
    m = Mat("far cloth", rough=1.0)
    place = m.tree.nodes.new("ShaderNodeNewGeometry").outputs["Position"]
    crowns = m.node("ShaderNodeTexVoronoi", Scale=0.19)
    m.link(place, crowns.inputs["Vector"])
    round_ = m.fade(crowns.outputs["Distance"], 0.75, 0.0)
    wood = m.attribute("wood")
    shade = m.ramp(round_, (0.0, "#8a8a8a"), (0.7, "#ffffff"))
    look = m.mix(1.0, _attribute(m, "own tone"), m.mix(wood, (1, 1, 1, 1), shade), "MULTIPLY")
    m.color(look)
    return air(m.bump(m.math("MULTIPLY", round_, wood), 1.0, 2.2).mat)


# ---------- shapes ----------
def _mesh(name, points, faces, mat, fields=None, colours=None):
    """A mesh from arrays, with numbers and colours kept with its points."""
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(len(points))
    mesh.vertices.foreach_set("co", points.astype("f4").ravel())
    mesh.loops.add(faces.size)
    mesh.loops.foreach_set("vertex_index", faces.astype("i4").ravel())
    mesh.polygons.add(len(faces))
    mesh.polygons.foreach_set("loop_start", np.arange(0, faces.size, faces.shape[1], dtype="i4"))
    mesh.update(calc_edges=True)
    mesh.shade_smooth()
    for field, values in (fields or {}).items():
        mesh.attributes.new(field, "FLOAT", "POINT").data.foreach_set("value", values.astype("f4").ravel())
    if colours is not None:
        mesh.attributes.new("own tone", "FLOAT_COLOR", "POINT").data.foreach_set("color", np.column_stack([colours, np.ones(len(colours))]).astype("f4").ravel())
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _squares(index):
    """The faces between the points of a grid, where all four are there."""
    faces = np.stack([index[:-1, :-1], index[:-1, 1:], index[1:, 1:], index[1:, :-1]], -1).reshape(-1, 4)
    return faces[(faces >= 0).all(1)]


def _sunk(x, y):
    return (x * x + y * y) / BEND


def close_ground():
    """x, y, height, what it is made of and its tone, for every half metre of the land that is seen from the plot, on a grid; and where there is any."""
    there = np.repeat(np.repeat(_mask("keep"), 2, 0), 2, 1)
    low, kind = _spread(_heights(raw["low"], 0.02).astype("f4")), _spread(raw["kind"])
    tone = np.zeros((SIDE, SIDE, 3), "f4")
    tone[_mask("keep")] = _light(raw["tone"])
    c = X0 + (np.arange(2 * SIDE) + 0.5) / 2, Y0 + (np.arange(2 * SIDE) + 0.5) / 2
    return *c, low, kind, tone, there


def met(gx, gy, low):
    """The same heights, led over to the ground that the model has already where they meet, and a little way in under it."""
    z = low.copy()
    near = np.flatnonzero((gx > BOX[0] - 9) & (gx < BOX[2] + 9)), np.flatnonzero((gy > BOX[1] - 9) & (gy < BOX[3] + 9))
    cut = np.ix_(near[1], near[0])
    x, y = np.meshgrid(gx[near[0]], gy[near[1]])
    ex, ey = np.clip(x, BOX[0], BOX[2]), np.clip(y, BOX[1], BOX[3])
    off = np.hypot(x - ex, y - ey)
    edge, mine = new_site.national(ex, ey), _between(low, gx[0], gy[0], 0.5, ex, ey)
    both = (edge > 0) & (z[cut] > 0) & (mine > 0) & (off < 8)
    z[cut] += np.where(both, np.clip(edge - mine, -1.5, 1.5) * (1 - off / 8), 0) - 0.12 * (off == 0)
    return z


USUAL = {ROCK: (0.315, 0.253, 0.195), PLANTS: (0.149, 0.127, 0.100), GRASS: (0.138, 0.135, 0.092), GRAVEL: (0.298, 0.289, 0.284)}  # what the survey of 2026 saw of each, in the middle


def ground_tone(kind, tone):
    """How much lighter, darker, warmer or colder every square metre is than is usual for what it is made of."""
    if COLOURS == "by eye":
        return np.ones((SIDE, SIDE, 3), "f4")
    kind = kind.reshape(SIDE, 2, SIDE, 2).max((1, 3))
    shade = np.ones((SIDE, SIDE, 3), "f4")
    for k, middle in USUAL.items():
        here = kind == k
        shade[here] = np.clip(tone[here] / middle, 0.45, 1.9) ** 0.85
    plants = kind == PLANTS
    shade[plants] = shade[plants].mean(1, keepdims=True) ** 0.7  # brown in the spring, green in July: only how light it is counts
    return shade


def close_land(mat):
    gx, gy, low, kind, tone, there = close_ground()
    low = met(gx, gy, low)
    row, column = np.nonzero(there)
    x, y, z, what = gx[column], gy[row], low[row, column], kind[row, column]
    shade, woods = ground_tone(kind, tone), np.zeros((SIDE, SIDE), "f4")
    woods[_mask("keep")] = raw["woods"] / 15
    index = np.full(there.shape, -1, "i4")
    index[row, column] = np.arange(len(x))
    at = lambda a: _between(a, X0 + 0.5, Y0 + 0.5, 1.0, x, y)
    fields = {"rock": what == ROCK, "grass": what == GRASS, "gravel": what == GRAVEL, "woods": at(woods)}
    return _mesh("far land", np.column_stack([x, y, z - _sunk(x, y)]), _squares(index), mat, fields, np.stack([at(shade[..., k]) for k in range(3)], -1))


# The stones along the south side of the larger islet, measured in the photo that looks out over the bay, where the survey from above only shows a slope:
# the middle of their foot at the water, how wide, how deep and how high they are, and how far they are turned.
STONES = [(7.01, 54.47, 3.30, 2.3, 1.43, 8), (9.70, 55.59, 1.00, 0.9, 0.81, 30), (9.57, 55.22, 0.95, 0.7, 0.39, -5), (10.42, 54.21, 1.55, 0.9, 0.46, 5), (12.55, 52.80, 3.63, 1.7, 1.13, 6), (16.35, 54.80, 1.45, 1.6, 1.93, 20),
          (18.01, 54.65, 1.95, 1.7, 1.46, -12), (22.46, 57.71, 1.75, 1.5, 1.37, 15), (24.50, 58.58, 2.20, 1.7, 1.47, 0), (27.24, 59.71, 1.90, 1.8, 1.60, -20), (11.33, 55.63, 2.30, 1.3, 1.34, 4), (11.89, 56.51, 2.90, 1.6, 2.03, 8)]


# What grows on it, from the same photo: kind, place, height and half width. What stands higher is in the survey itself.
SHRUBS = [("juniper", 9.0, 58.7, 2.5, 1.3), ("oak", 10.3, 57.0, 2.6, 1.6), ("oak", 14.5, 55.5, 2.0, 0.9), ("far bush", 7.7, 64.0, 2.4, 1.4), ("far bush", 8.9, 63.5, 2.4, 1.3), ("oak", 20.6, 57.6, 3.4, 1.5), ("aspen", 21.3, 58.9, 3.6, 1.3), ("oak", 22.3, 60.2, 3.0, 1.5),
          ("low pine", 24.3, 58.9, 2.4, 1.2), ("low pine", 26.1, 61.0, 1.6, 0.7), ("far bush", 9.7, 56.6, 1.4, 0.8), ("far bush", 8.3, 58.5, 0.9, 0.7), ("juniper", 5.6, 66.0, 1.5, 0.7), ("far bush", 4.2, 68.5, 1.2, 0.8)]


def _finer(a):
    """Twice the points, a smooth curve between the old ones."""
    for axis in (0, 1):
        a = np.moveaxis(a, axis, 0)
        p = np.concatenate([a[:1], a, a[-1:]])
        out = np.empty((2 * len(a) - 1, *a.shape[1:]), a.dtype)
        out[::2], out[1::2] = a, (-p[:-3] + 9 * p[1:-2] + 9 * p[2:-1] - p[3:]) / 16
        a = np.moveaxis(out, 0, axis)
    return a


def _blocks(x, y, size, seed):
    """Rock that has split along its joints: for every point how much its block lies higher or lower, each block a little askew, and how near the joint is, 1 in it."""
    table = np.random.default_rng(seed).uniform(size=(64, 64, 5)).astype("f4")
    turn = math.radians(34)  # the joints follow the grain of the rock
    u, v = (x * math.cos(turn) + y * math.sin(turn)) / size, (-x * math.sin(turn) + y * math.cos(turn)) / (1.7 * size)
    i, j = np.floor(u).astype(int), np.floor(v).astype(int)
    near, next_, lift = np.full(x.shape, 9.0, "f4"), np.full(x.shape, 9.0, "f4"), np.zeros(x.shape, "f4")
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            cell = table[(j + b) & 63, (i + a) & 63]
            dx, dy = i + a + cell[..., 0] - u, j + b + cell[..., 1] - v
            d = np.hypot(dx, dy)
            first = d < near
            next_ = np.where(first, near, np.minimum(next_, d))
            lift = np.where(first, cell[..., 2] - 0.5 - 0.7 * ((cell[..., 3] - 0.5) * dx + (cell[..., 4] - 0.5) * dy), lift)
            near = np.where(first, d, near)
    gap = np.clip(1 - (next_ - near) * size / 0.34, 0, 1)
    return lift, gap * gap * (3 - 2 * gap)


def _islet_ground():
    """The ground of the islets every 12.5 cm, a smooth surface through the heights of the laser, and where its points are. Under water it falls away."""
    (x0, y0, x1, y1), cell = ISLETS, 0.5
    columns, rows = np.arange(round((x0 - new_site.W0) / cell), round((x1 - new_site.W0) / cell)), np.arange(round((y0 - new_site.S0) / cell), round((y1 - new_site.S0) / cell))
    low = new_site.LAND[np.ix_(rows, columns)].astype("f4")
    z = _finer(_finer(np.maximum(low, -0.7)))
    y, x = np.mgrid[0 : z.shape[0], 0 : z.shape[1]]
    return new_site.W0 + columns[0] * cell + x * cell / 4, new_site.S0 + rows[0] * cell + y * cell / 4, z


def islet_tone(rock):
    """In the photo the islets' rock is this much lighter than the model's own."""
    return 1 + 0.6 * rock


def islet_land(mat, boulder, washed, noise):
    """The two islets in front of the plot, every 12.5 cm: their shape from the laser, which sees the ground through the bushes, split into blocks, and the big stones at the water.
    Seen from the plot the larger one is a dome at its south-east end and a lower, green part behind it and to the left; its outline lies within 0.3 m of the one in the photo over the bay."""
    west, south, cell = raw["islets_at"]
    kind = raw["islets_kind"]
    x, y, z = _islet_ground()
    at = lambda k: _between((kind == k).astype("f4"), west + cell / 2, south + cell / 2, cell, x, y)
    rock, dry = np.clip(at(ROCK) * 1.4, 0, 1), z > -0.25
    wide, wide_gap = _blocks(x + 0.5 * noise(x, y, 2.3, 71), y + 0.5 * noise(x, y, 2.3, 72), 3.3, 73)
    small, small_gap = _blocks(x + 0.25 * noise(x, y, 1.1, 74), y + 0.25 * noise(x, y, 1.1, 75), 1.15, 76)
    below = np.clip((2.2 - z) / 1.2, 0, 1)  # the dome is split by a few long joints, the rock at the water into many blocks
    z = z + dry * rock * (0.42 * wide - 0.08 * wide_gap + (0.06 + 0.38 * below) * small - 0.15 * below * small_gap + 0.05 * noise(x, y, 0.5, 77) + 0.02 * noise(x, y, 0.2, 78))
    z = z + dry * (1 - rock) * 0.07 * noise(x, y, 0.8, 79)
    z = np.where(dry, np.maximum(z, -0.25), np.minimum(z, -0.5) - 1.2 * np.clip(-0.3 - z, 0, 1))
    keep = _on_islets(x, y)
    pad = np.pad(dry, 6)
    near_land = np.zeros(dry.shape, bool)
    for a in range(-6, 7, 2):
        for b in range(-6, 7, 2):
            near_land |= pad[6 + a : 6 + a + dry.shape[0], 6 + b : 6 + b + dry.shape[1]]
    use = keep & near_land
    index = np.full(z.shape, -1, "i4")
    index[use] = np.arange(use.sum())
    obj = _mesh("far islets", np.column_stack([x[use], y[use], z[use]]), _squares(index), mat, {"rock": rock[use], "grass": np.zeros(use.sum()), "gravel": np.zeros(use.sum()), "woods": np.zeros(use.sum())}, np.repeat(islet_tone(rock[use])[:, None], 3, 1))
    obj.data.set_sharp_from_angle(angle=math.radians(40))
    for k, (x0, y0, wide, deep, top, turn) in enumerate(STONES):
        way = np.array([x0 + 8.7, y0 - 12.1])
        way /= np.linalg.norm(way)  # away from where the photo was taken
        high = (top if k < 10 else 1.0) + 0.55
        before = set(bpy.data.objects)
        boulder(x0 + way[0] * deep * 0.5, y0 + way[1] * deep * 0.5, top - high / 2, 1, (wide / 2 * 1.10, deep / 2 * 1.20, high / 2 * 1.12), math.radians(turn), 13, (0.62, 0.90), washed, True, True)
        for made in set(bpy.data.objects) - before:
            made.name = "far stone"
    return obj


SUMMER = np.array([0.050, 0.075, 0.020])  # a wood of broadleaf trees from above in July


def _from_above(tone, naked):
    """The colours from the air in the spring, with leaves on the trees that were bare."""
    if COLOURS == "by eye":
        light = tone @ np.array([0.2126, 0.7152, 0.0722])
        return np.where((light < 0.11)[..., None], np.array([0.045, 0.062, 0.022]), np.array([0.20, 0.19, 0.14]))
    light = (tone @ np.array([0.2126, 0.7152, 0.0722]))[..., None]
    return np.where(naked[..., None], SUMMER * np.clip(light / 0.11, 0.6, 1.5), tone * (0.92, 1.0, 0.80))


def cloth(mat):
    """The land in the square that is not seen from the plot, every 5 m, with the trees on it."""
    high, wet = _heights(raw["cloth"], 0.1).astype("f4"), raw["cloth_wet"]
    n = len(high)
    naked = np.unpackbits(raw["cloth_naked"])[: n * n].reshape(n, n).astype(bool)
    keep = _mask("keep").reshape(n, 5, n, 5).sum((1, 3))
    gx, gy, low, kind, _, there = close_ground()
    sums = np.where(there & (kind != WATER), low, 0).reshape(n, 10, n, 10).sum((1, 3)), (there & (kind != WATER)).reshape(n, 10, n, 10).sum((1, 3))
    ground = sums[0] / np.maximum(sums[1], 1)
    x, y = np.meshgrid(X0 + 5 * np.arange(n) + 2.5, Y0 + 5 * np.arange(n) + 2.5)
    inner = (x > BOX[0] + 5) & (x < BOX[2] - 5) & (y > BOX[1] + 5) & (y < BOX[3] - 5)
    rim = ~inner & (x > BOX[0] - 5) & (x < BOX[2] + 5) & (y > BOX[1] - 5) & (y < BOX[3] + 5)
    z = np.where(wet > 150, -2.0, np.maximum(high, 0.1))
    z = np.where((keep > 0) & (sums[1] > 0), ground - 0.5, z)  # at the edge of the land that is made closely it goes down to the ground
    z = np.where(rim, np.where(new_site.national(x, y) > 0, new_site.national(x, y) - 0.5, -2.0), z)
    land = wet <= 150
    pad = np.pad(land, 1)
    shore = land | pad[:-2, 1:-1] | pad[2:, 1:-1] | pad[1:-1, :-2] | pad[1:-1, 2:] | pad[:-2, :-2] | pad[2:, 2:] | pad[:-2, 2:] | pad[2:, :-2]  # and one more square out into the water
    use = (keep < 25) & ~inner & shore
    index = np.full((n, n), -1, "i4")
    index[use] = np.arange(use.sum())
    tone = _light(raw["cloth_tone"])
    light = tone @ np.array([0.2126, 0.7152, 0.0722], "f4")
    wood = np.clip((0.13 - light) / 0.03, 0, 1)
    return _mesh("far cloth", np.column_stack([x[use], y[use], z[use] - _sunk(x[use], y[use])]), _squares(index), mat, {"wood": wood[use]}, _from_above(tone, naked)[use])


def round_land(mat):
    """Everything beyond the square."""
    made = []
    for name in ("round", "gap"):
        xy, wet, tone = raw[f"{name}_xy"], raw[f"{name}_wet"], _light(raw[f"{name}_tone"])
        z = _heights(raw[f"{name}_z"], 0.25)
        land = wet < 190
        pad = np.pad(land, 1, mode="edge")
        use = np.logical_or.reduce([pad[a : a + land.shape[0], b : b + land.shape[1]] for a in range(3) for b in range(3)])
        index = np.full(land.shape, -1, "i4")
        index[use] = np.arange(use.sum())
        x, y = xy[use].T
        z = np.where(land[use], np.maximum(z[use], 0.5), -3.0)
        green = (2 * tone[..., 1] - tone[..., 0] - tone[..., 2]) / tone.sum(-1)
        light = tone @ np.array([0.2126, 0.7152, 0.0722], "f4")
        made.append(_mesh(f"far {name}", np.column_stack([x, y, z - _sunk(x, y)]), _squares(index)[:, ::-1], mat, {"wood": np.clip((0.13 - light) / 0.03, 0, 1)[use]}, _from_above(tone, (green < 0.06) & (light < 0.13))[use]))
    return made


# ---------- houses ----------
WALLS = ["#e8e6e0", "#e8e6e0", "#8c3b30", "#c9a24a", "#6b6f70", "#3a3836", "#dcd3b8", "#4c5a63"]  # what houses on this coast are painted; only their roofs are measured


class Blocks:
    """Many small boxes and roofs in one mesh, every face with a colour of its own, and whether it can show from the plot. The page takes the light on the side that a face looks to,
    so they all have to look outwards: away from `inside`, a place in the house."""

    def __init__(self):
        self.verts, self.faces, self.tones, self.seen, self.now, self.inside = [], [], [], [], True, None

    def face(self, corners, tone):
        n = len(self.verts)
        if self.inside is not None:
            p = np.array(corners, float)
            if np.cross(p, np.roll(p, -1, 0)).sum(0) @ (p.mean(0) - self.inside) < 0:
                corners = corners[::-1]
        self.verts += [tuple(float(v) for v in c) for c in corners]
        self.faces.append(tuple(range(n, n + len(corners))))
        self.tones.append(tone)
        self.seen.append(self.now)

    def prism(self, ring, low, high, side, top=None):
        """Walls round a ring of corners, and a lid. The ring may run either way round."""
        ring = [np.asarray(p, float) for p in ring]
        if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1])) < 0:
            ring = ring[::-1]
        high, self.inside = high if callable(high) else (lambda p, h=high: h), None  # a ring is turned the right way already
        for a, b in zip(ring, ring[1:] + ring[:1]):
            self.face([(*a, low), (*b, low), (*b, high(b)), (*a, high(a))], side)
        self.face([(*p, high(p)) for p in ring], top if top is not None else side)

    def build(self, name, mat):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.verts, [], self.faces)
        tones = mesh.attributes.new("own tone", "FLOAT_COLOR", "FACE")
        tones.data.foreach_set("color", np.array([(*t, 1) for t in self.tones], "f4").ravel())
        mesh.attributes.new("seen", "FLOAT", "FACE").data.foreach_set("value", np.array(self.seen, "f4"))
        mesh.materials.append(mat)
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        return obj


def _house(blocks, panes, h, srgb, number, plain=False, wall=None):
    """One house from the map: its rectangle, its roof as measured, and walls and windows that are guessed. A `plain` one, which is only seen from the air, has neither windows nor boards along its roof.
    With a colour for its walls, its windows are left to somebody else."""
    x, y, ux, uy, a, b, low, eave, ridge, kind, *_ = h
    u, v = np.array([ux, uy]), np.array([-uy, ux])
    at = lambda s, t, z: (*(np.array([x, y]) + u * s + v * t), z)
    chance = np.random.default_rng(int(number))
    known, wall = wall is not None, wall or srgb(WALLS[chance.integers(len(WALLS))])
    roof = np.clip(h[12:15], 0.02, 0.6) if np.isfinite(h[12]) and COLOURS == "measured" else np.array(srgb("#55565a"))
    out, top = 0.35, max(eave, low + 1.9)
    blocks.inside = panes.inside = np.array([x, y, (low + top) / 2])
    along = kind != 2
    if not along:  # the ridge across the longer side: turn everything a quarter
        u, v, a, b = v, -u, b, a
    sa, sb = max(a - out, 0.8), max(b - out, 0.8)
    if kind in (1, 2):
        ridge = max(ridge, top + 0.3)
        fall = (ridge - top) / b
        peak = ridge - 0.12
        for s in (-1, 1):
            blocks.face([at(-s * sa, s * sb, low - 1), at(s * sa, s * sb, low - 1), at(s * sa, s * sb, top + fall * (b - sb) - 0.12), at(-s * sa, s * sb, top + fall * (b - sb) - 0.12)], wall)
            e = s * sa
            blocks.face([at(e, -s * sb, low - 1), at(e, s * sb, low - 1), at(e, s * sb, top + fall * (b - sb) - 0.12), at(e, 0, peak), at(e, -s * sb, top + fall * (b - sb) - 0.12)], wall)
            blocks.face([at(-s * a, s * b, top), at(s * a, s * b, top), at(s * a, 0, ridge), at(-s * a, 0, ridge)], roof)
            if plain:
                continue
            blocks.face([at(s * a, s * b, top - 0.18), at(-s * a, s * b, top - 0.18), at(-s * a, s * b, top), at(s * a, s * b, top)][::-1], srgb("#dddad2"))
            for w, q in ((-s * b, s), (s * b, s)):  # boards along the gables
                blocks.face([at(q * a, w, top - 0.2), at(q * a, 0, ridge - 0.2), at(q * a, 0, ridge), at(q * a, w, top)], srgb("#dddad2"))
    else:
        flat = {3: lambda s, t: ridge, 0: lambda s, t: top, 4: lambda s, t: eave + (ridge - eave) * (t / b + 1) / 2, 6: lambda s, t: ridge - (ridge - eave) * (t / b + 1) / 2, 5: lambda s, t: eave + (ridge - eave) * (s / a + 1) / 2, 7: lambda s, t: ridge - (ridge - eave) * (s / a + 1) / 2}[int(kind)]
        corners = [(-a, -b), (a, -b), (a, b), (-a, b)]
        for (s0, t0), (s1, t1) in zip(corners, corners[1:] + corners[:1]):
            k = (a - out) / a, (b - out) / b
            blocks.face([at(s0 * k[0], t0 * k[1], low - 1), at(s1 * k[0], t1 * k[1], low - 1), at(s1 * k[0], t1 * k[1], flat(s1, t1) - 0.15), at(s0 * k[0], t0 * k[1], flat(s0, t0) - 0.15)], wall)
            if not plain:
                blocks.face([at(s0, t0, flat(s0, t0) - 0.25), at(s1, t1, flat(s1, t1) - 0.25), at(s1, t1, flat(s1, t1)), at(s0, t0, flat(s0, t0))], srgb("#8a8884"))
        blocks.face([at(s, t, flat(s, t)) for s, t in corners], roof)
    if plain or known:
        return
    storey, white = min(top - low, 2.9), srgb("#e6e4de")
    for s in (-1, 1):  # windows along the long sides
        count = max(1, int(sa / 1.7))
        for k in range(count):
            m, w = (k + 0.5) / count * 2 * sa - sa, 0.55 if sa > 1.6 else 0.3
            z0, z1 = low + storey * 0.36, low + storey * 0.80
            for grow, far, into, tone in ((0.10, 0.03, blocks, white), (0.0, 0.05, panes, (0.02, 0.025, 0.03))):
                t = s * (sb + far)
                into.face([at(s * (-w - grow) + m, t, z0 - grow), at(s * (w + grow) + m, t, z0 - grow), at(s * (w + grow) + m, t, z1 + grow), at(s * (-w - grow) + m, t, z1 + grow)][:: 1 if s < 0 else -1], tone)


def _yellow_cabin(blocks, panes, srgb):
    """The yellow cabin straight across the bay, as the photo from July 2024 shows it: two houses with gables, white windows, a door with a white railing, and a wooden jetty. Its roofs are measured in the
    surface of 2023. By 2026 a new house stood there."""
    yellow, white, grey, glass = srgb("#dd9a22"), srgb("#eceae4"), (0.155, 0.16, 0.17), (0.03, 0.04, 0.05)
    for x0, y0, x1, y1, low, eave, ridge in ((39.9, 205.6, 48.6, 214.2, 6.9, 9.45, 10.78), (32.6, 214.3, 43.7, 219.2, 7.3, 9.95, 10.85)):
        _house(blocks, panes, np.array([(x0 + x1) / 2, (y0 + y1) / 2, 1, 0, (x1 - x0) / 2, (y1 - y0) / 2, low, eave, ridge, 1, 1, 0, *grey]), srgb, 0, wall=yellow)
    front, back, gable = 205.95, 214.65, 40.25  # the walls that face the bay, and the gable to the west
    blocks.inside = panes.inside = np.array([44.0, 217.0, 8.5])  # behind all three
    for y, x0, x1, z0, z1, parts in ((front, 40.9, 42.9, 7.35, 9.15, 2), (front, 43.9, 45.3, 8.0, 9.15, 2), (front, 46.2, 47.6, 8.0, 9.15, 2), (back, 33.5, 34.6, 8.80, 9.72, 1), (back, 34.95, 36.05, 8.80, 9.72, 1)):
        blocks.face([(x0 - 0.1, y - 0.03, z0 - 0.1), (x1 + 0.1, y - 0.03, z0 - 0.1), (x1 + 0.1, y - 0.03, z1 + 0.1), (x0 - 0.1, y - 0.03, z1 + 0.1)], white)
        for k in range(parts):
            a, b = x0 + (x1 - x0) * k / parts + 0.04 * (k > 0), x0 + (x1 - x0) * (k + 1) / parts - 0.04 * (k < parts - 1)
            panes.face([(a, y - 0.05, z0), (b, y - 0.05, z0), (b, y - 0.05, z1), (a, y - 0.05, z1)], glass)
    blocks.face([(37.1, back - 0.03, 7.62), (38.9, back - 0.03, 7.62), (38.9, back - 0.03, 9.72), (37.1, back - 0.03, 9.72)], white)  # the door, half of it open
    panes.face([(38.0, back - 0.05, 7.66), (38.75, back - 0.05, 7.66), (38.75, back - 0.05, 9.62), (38.0, back - 0.05, 9.62)], glass)
    for grow, out, into, tone in ((0.09, 0.03, blocks, white), (0.0, 0.05, panes, glass)):
        into.face([(gable - out, 209.75 + grow, 8.05 - grow), (gable - out, 208.85 - grow, 8.05 - grow), (gable - out, 208.85 - grow, 9.05 + grow), (gable - out, 209.75 + grow, 9.05 + grow)], tone)
    blocks.prism([(36.7, 213.3), (39.8, 213.3), (39.8, 214.7), (36.7, 214.7)], 7.0, 7.6, white, srgb("#9a8a74"))
    for z in (7.72, 7.98, 8.24, 8.50):  # the railing
        blocks.prism([(36.7, 213.28), (39.8, 213.28), (39.8, 213.34), (36.7, 213.34)], z, z + 0.14, white)
        blocks.prism([(36.68, 213.3), (36.74, 213.3), (36.74, 214.6), (36.68, 214.6)], z, z + 0.14, white)
    wood = srgb("#b08a5e")
    blocks.prism([(25.8, 181.4), (34.1, 181.2), (34.1, 183.3), (25.8, 183.5)], 0.12, 0.62, wood)
    blocks.prism([(29.3, 183.3), (30.7, 183.3), (30.7, 189.0), (29.3, 189.0)], 0.35, 0.60, wood)


OURS = {936839960, 936839961, 936840733, 936839959, 936840644, 936839965, 936839940, 936840959}  # on the headland: our own three, and those that next_door.py builds


def _white_house(blocks, panes, h, srgb, number):
    """The house up on the headland behind our cabin: two wings at right angles in the survey of 2026, white with a row of windows in the gable towards the bay in the photos."""
    for x, y, u, v, a, b in ((30.0, -55.1, 0.591, 0.807, 6.5, 3.5), (26.9, -52.8, 0.807, -0.591, 3.9, 3.6)):
        wing = h.copy()
        wing[:10] = x, y, u, v, a, b, 12.3, 14.95, 16.25, 1
        _house(blocks, panes, wing, srgb, number, wall=srgb("#e9e7e1"))
    place = lambda t, out, z: (24.03 + 0.591 * t - 0.807 * out, -50.70 + 0.807 * t + 0.591 * out, z)
    for t0, t1, grow, out, into, tone in ((-1.3, 1.73, 0.09, 0.03, blocks, srgb("#e9e7e1")), (-1.3, -0.35, 0, 0.05, panes, (0.03, 0.04, 0.05)), (-0.25, 0.68, 0, 0.05, panes, (0.03, 0.04, 0.05)), (0.78, 1.73, 0, 0.05, panes, (0.03, 0.04, 0.05))):
        into.face([place(t0 - grow, out, 13.65 - grow), place(t1 + grow, out, 13.65 - grow), place(t1 + grow, out, 14.4 + grow), place(t0 - grow, out, 14.4 + grow)], tone)


def houses(Mat, srgb):
    """All buildings but those that the model has already."""
    m = Mat("far houses", rough=0.75)
    m.color(_attribute(m, "own tone"))
    blocks, panes, count = Blocks(), Blocks(), 0
    for h, number, seen in zip(raw["houses"], raw["houses_id"], raw["houses_seen"]):
        if int(number) in OURS:
            continue
        h = h.copy()
        h[6:9] -= _sunk(h[0], h[1])
        blocks.now = panes.now = bool(seen)
        if number == 936840857:
            _white_house(blocks, panes, h, srgb, number)
            count += 1
            continue
        if number == 936840848:  # the cabin on the island in the north-east has two wings round a terrace
            u, v, (a, b) = h[2:4], np.array([-h[3], h[2]]), h[4:6]
            for (s, t, p, q, kind) in ((0.0, 0.55 * b, a, 0.45 * b, 1), (0.60 * a, -0.28 * b, 0.40 * a, 0.72 * b, 2)):
                wing = h.copy()
                wing[:2], wing[4], wing[5], wing[9] = h[:2] + u * s + v * t, max(p, q), min(p, q), 1
                if q > p:
                    wing[2:4] = v
                _house(blocks, panes, wing, srgb, number)
            count += 1
            continue
        ours = BOX[0] < h[0] < BOX[2] and BOX[1] < h[1] < BOX[3]  # on our headland a wall of a made-up colour would be too easy to see
        _house(blocks, panes, h, srgb, number, not seen, srgb("#bdb8ad") if ours else None)
        count += 1
    blocks.now = panes.now = True
    _yellow_cabin(blocks, panes, srgb)
    panes_ = Mat("far panes", "#0d1214", 0.05)
    return blocks.build("far houses", air(m.mat)), panes.build("far panes", air(panes_.mat)), count + 1


def _on_the_islets():
    """The shrubs from the photo, and low heather on the green parts."""
    west, south, cell = raw["islets_at"]
    kind = raw["islets_kind"]
    foot = lambda x, y: float(np.min(new_site.national(x + np.array([0, 0.45, -0.45, 0, 0]), y + np.array([0, 0, 0, 0.45, -0.45]))))  # on a steep place as low as the ground beside it
    out = [(name, x, y, foot(x, y), high, wide) for name, x, y, high, wide in SHRUBS]
    rng = np.random.default_rng(81)
    green = np.argwhere(kind == PLANTS)
    for j, i in green[rng.permutation(len(green))[:70]]:
        x, y = west + (i + rng.uniform()) * cell, south + (j + rng.uniform()) * cell
        if _on_islets(x, y) and foot(x, y) > 0.8 and all(math.hypot(x - q[1], y - q[2]) > 0.9 for q in out):
            size = rng.uniform(0.35, 0.95)
            out.append(("juniper" if rng.uniform() < 0.2 else "far bush", x, y, foot(x, y), size, size * rng.uniform(0.6, 1.0)))
    return out


def build(scene, Mat, gneiss, srgb, boulder, noise):
    """Everything outside the ground that build_scene.py makes, and the islets in it."""
    rough, shore = _cloth_material(Mat), _close_material(Mat, gneiss)
    made = [close_land(shore), cloth(rough), *round_land(rough), islet_land(shore, boulder, _washed(Mat, gneiss), noise)]
    *_, count = houses(Mat, srgb)
    rows, leaf, tone = _rows()
    rows[:, 2] -= _sunk(rows[:, 0], rows[:, 1])
    far = ~((rows[:, 0] > BOX[0]) & (rows[:, 0] < BOX[2]) & (rows[:, 1] > BOX[1]) & (rows[:, 1] < BOX[3])) | _on_islets(rows[:, 0], rows[:, 1])
    kinds = forest.plant(scene, rows[far], leaf[far], tone[far], COLOURS == "by eye", air_on_leaves, _on_the_islets())
    print("surroundings:", ", ".join(f"{o.name} {len(o.data.polygons)} faces" for o in made), f"{count} houses, trees {kinds}")
