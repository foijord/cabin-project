"""Build and render Kalsneset 27 in Blender from the terrain model and the photo measurements.

blender -b --python blender/build_scene.py -- --view photo-0044 --out /tmp/out.png
blender -b --python blender/build_scene.py -- --view photo-0044,terrace --out /tmp/VIEW.png

X is east, Y north, Z up in metres. The origin is the address point at sea level.
site.json holds what was measured from the 2024 drone photos; the photos are not in the repository.
"""

import argparse
import datetime as dt
import json
import math
import sys
import time
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import new_cabin  # noqa: E402
import trees  # noqa: E402

args = argparse.ArgumentParser()
args.add_argument("--variant", choices=["existing", "cleared", "new"], default="existing", help="as it is, without the main cabin, or with the sketch of the new one")
args.add_argument("--view", default="photo-0044", help="photo-NNNN for a camera in site.json, or terrace; for the new cabin also storage, storage-inside, arrival, living, rooms, rooms-east, section, plan, plan-hems and plan-storage; several with commas, and VIEW in --out")
args.add_argument("--lift", type=float, default=new_cabin.PLAN["deck"]["lift"], help="how much higher than today's the deck of the new cabin is, in metres")
args.add_argument("--when", help="Norwegian summer time, such as 2024-07-21T13:20")
args.add_argument("--out", required=True)
args.add_argument("--save", help="also write a .blend file")
args.add_argument("--samples", type=int, default=96)
args.add_argument("--width", type=int, default=1600)
args = args.parse_args(sys.argv[sys.argv.index("--") + 1 :])

data = json.loads((ROOT / "web/public/data/scene.json").read_text())
site = json.loads((HERE / "site.json").read_text())
T = data["terrain"]
W, H, CELL = T["width"], T["height"], T["cellSizeM"]
OX, OY = data["property"]["x"], data["property"]["z"]
P = {name: np.array(at) for name, at in site["points"].items()}
raw = np.fromfile(ROOT / "web/public/data/terrain.bin", "<f4").reshape(H, W)[::-1]
rng = np.random.default_rng(27)
started = time.time()

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


# ---------- materials ----------
def srgb(code):
    channels = [int(code.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)


class Mat:
    def __init__(self, name, color=None, rough=0.7):
        self.mat = bpy.data.materials.new(name)
        self.mat.use_nodes = True
        self.tree = self.mat.node_tree
        self.bsdf = self.tree.nodes["Principled BSDF"]
        self.bsdf.inputs["Roughness"].default_value = rough
        if color:
            self.bsdf.inputs["Base Color"].default_value = (*srgb(color), 1)

    def link(self, a, b):
        self.tree.links.new(a, b)

    def node(self, kind, **inputs):
        made = self.tree.nodes.new(kind)
        for key, value in inputs.items():
            made.inputs[key.replace("_", " ")].default_value = value
        return made

    def math(self, op, a, b=0.0):
        made = self.tree.nodes.new("ShaderNodeMath")
        made.operation = op
        for slot, value in zip(made.inputs, (a, b)):
            if isinstance(value, (int, float)):
                slot.default_value = value
            else:
                self.link(value, slot)
        return made.outputs[0]

    def fade(self, source, low, high):
        """0 at `low`, 1 at `high`, smooth between; either way round."""
        made = self.tree.nodes.new("ShaderNodeMapRange")
        made.interpolation_type = "SMOOTHSTEP"
        made.inputs["From Min"].default_value, made.inputs["From Max"].default_value = low, high
        self.link(source, made.inputs["Value"])
        return made.outputs["Result"]

    def noise(self, scale, detail=6, rough=0.6, stretch=(1, 1, 1), uv=False, turn=None):
        source = self.tree.nodes.new("ShaderNodeTexCoord").outputs["UV"] if uv else self.tree.nodes.new("ShaderNodeNewGeometry").outputs["Position"]
        mapping = self.tree.nodes.new("ShaderNodeMapping")
        mapping.inputs["Scale"].default_value = stretch
        if turn is not None:  # turn first, then stretch
            mapping.vector_type = "TEXTURE"
            mapping.inputs["Rotation"].default_value = (0, 0, turn)
            mapping.inputs["Scale"].default_value = [1 / s for s in stretch]
        self.link(source, mapping.inputs["Vector"])
        tex = self.node("ShaderNodeTexNoise", Scale=scale, Detail=detail, Roughness=rough)
        self.link(mapping.outputs[0], tex.inputs["Vector"])
        return tex.outputs["Fac"]

    def ramp(self, source, *stops):
        made = self.tree.nodes.new("ShaderNodeValToRGB")
        elements = made.color_ramp.elements
        while len(elements) < len(stops):
            elements.new(0.5)
        for element, (pos, color) in zip(elements, stops):
            element.position = pos
            element.color = (*(srgb(color) if isinstance(color, str) else color), 1)
        self.link(source, made.inputs["Fac"])
        return made.outputs["Color"]

    def mix(self, factor, a, b, blend="MIX"):
        made = self.tree.nodes.new("ShaderNodeMix")
        made.data_type, made.blend_type = "RGBA", blend
        for slot, value in (("Factor", factor), ("A", a), ("B", b)):
            if isinstance(value, (int, float, tuple)):
                made.inputs[slot].default_value = value
            else:
                self.link(value, made.inputs[slot])
        return made.outputs["Result"]

    def attribute(self, name):
        made = self.tree.nodes.new("ShaderNodeAttribute")
        made.attribute_name = name
        return made.outputs["Fac"]

    def color(self, source):
        self.link(source, self.bsdf.inputs["Base Color"])
        return self

    def bump(self, height, strength, distance):
        made = self.node("ShaderNodeBump", Strength=strength, Distance=distance)
        self.link(height, made.inputs["Height"])
        self.link(made.outputs["Normal"], self.bsdf.inputs["Normal"])
        return self

    def uv(self, axis):
        split = self.tree.nodes.new("ShaderNodeSeparateXYZ")
        self.link(self.tree.nodes.new("ShaderNodeTexCoord").outputs["UV"], split.inputs[0])
        return split.outputs[axis]

    def seams(self, axis, every, gap):
        """0 in the gaps between boards, 1 on them."""
        return self.math("GREATER_THAN", self.math("PINGPONG", self.uv(axis), every / 2), gap)


def boards(name, dark, light, width=0.14, axis="X", gap=0.012, rough=0.75):
    """Painted or weathered boards. UV x runs along the wall or deck, y up or across, in metres."""
    m = Mat(name, rough=rough)
    grain = m.noise(3, 8, 0.65, (14, 0.8, 1) if axis == "X" else (0.8, 14, 1), uv=True)
    seam = m.seams(axis, width, gap)
    tone = m.ramp(grain, (0.3, dark), (0.7, light))
    m.color(m.mix(seam, tuple(c * 0.25 for c in srgb(dark)) + (1,), tone))
    return m.bump(m.math("ADD", seam, m.math("MULTIPLY", grain, 0.15)), 0.7, 0.02).mat


def roofing(name, dark, light, along, across):
    m = Mat(name, rough=0.95)
    tone = m.ramp(m.noise(1.1, 10, 0.75), (0.3, dark), (0.7, light))
    row = m.math("FLOOR", m.math("DIVIDE", m.uv("Y"), across))
    joint = m.math("PINGPONG", m.math("ADD", m.uv("X"), m.math("MULTIPLY", row, 0.37 * along)), along / 2)
    seam = m.math("MULTIPLY", m.math("GREATER_THAN", joint, 0.012), m.seams("Y", across, 0.012))
    m.color(m.mix(seam, tuple(c * 0.4 for c in srgb(dark)) + (1,), tone))
    return m.bump(m.math("ADD", seam, m.math("MULTIPLY", m.noise(160, 3), 0.4)), 0.5, 0.012).mat


def glass(name="glass"):
    m = Mat(name, "#0d1214", 0.03)
    m.bsdf.inputs["Specular IOR Level"].default_value = 0.9
    return m.mat


def rail_glass(name="rail glass", tint=(0.86, 0.92, 0.9)):
    m = Mat(name, rough=0.02)
    clear, shine = m.node("ShaderNodeBsdfTransparent", Color=(*tint, 1)), m.node("ShaderNodeBsdfGlossy", Roughness=0.02)
    facing, mixed = m.node("ShaderNodeLayerWeight", Blend=0.5), m.tree.nodes.new("ShaderNodeMixShader")
    m.link(m.math("ADD", 0.04, m.math("MULTIPLY", m.math("POWER", facing.outputs["Facing"], 5), 0.9)), mixed.inputs[0])
    m.link(clear.outputs[0], mixed.inputs[1])
    m.link(shine.outputs[0], mixed.inputs[2])
    m.link(mixed.outputs[0], m.tree.nodes["Material Output"].inputs["Surface"])
    return m.mat


def gneiss(m):
    """Colour and height of the weathered rock: foliation, joints that come and go, lichen."""
    strike = math.radians(38)
    grain = m.noise(1.7, 13, 0.72, (0.45, 2.0, 1.4), turn=strike)
    tone = m.ramp(grain, (0.26, "#6f6b63"), (0.41, "#9f9b92"), (0.56, "#c2beb5"), (0.74, "#e2dfd7"))
    stain = m.ramp(m.noise(0.45, 7, 0.66), (0.40, "#ffffff"), (0.58, "#e0d3bf"), (0.74, "#a5a198"))
    look = m.mix(1.0, tone, stain, "MULTIPLY")
    look = m.mix(1.0, look, m.ramp(m.noise(45, 3, 0.7), (0.35, "#c4c0b8"), (0.6, "#ffffff")), "MULTIPLY")
    look = m.mix(m.math("MULTIPLY", m.fade(m.noise(6.5, 5, 0.6), 0.62, 0.72), 0.7), look, (0.13, 0.125, 0.115, 1))
    look = m.mix(m.math("MULTIPLY", m.fade(m.noise(9, 4, 0.6), 0.64, 0.70), 0.6), look, (0.60, 0.60, 0.55, 1))
    # Joints: long, nearly straight, in two directions, open in some places and closed in others.
    place = m.tree.nodes.new("ShaderNodeNewGeometry").outputs["Position"]
    bend = m.node("ShaderNodeTexNoise", Scale=0.7, Detail=2)
    m.link(place, bend.inputs["Vector"])
    shifted = m.tree.nodes.new("ShaderNodeVectorMath")
    shifted.operation = "MULTIPLY_ADD"
    m.link(bend.outputs["Color"], shifted.inputs[0])
    shifted.inputs[1].default_value = (0.7, 0.7, 0.7)
    m.link(place, shifted.inputs[2])
    open_ = None
    for scale, stretch, wide, low in ((0.42, (0.35, 1.25, 1), 0.030, 0.46), (1.15, (0.45, 1.1, 1), 0.026, 0.52)):
        turned = m.tree.nodes.new("ShaderNodeMapping")
        turned.vector_type = "TEXTURE"
        turned.inputs["Rotation"].default_value, turned.inputs["Scale"].default_value = (0, 0, strike), [1 / s for s in stretch]
        m.link(shifted.outputs[0], turned.inputs["Vector"])
        cells = m.node("ShaderNodeTexVoronoi", Scale=scale)
        cells.feature = "DISTANCE_TO_EDGE"
        m.link(turned.outputs[0], cells.inputs["Vector"])
        crack = m.math("MULTIPLY", m.fade(cells.outputs["Distance"], wide, 0.0), m.fade(m.noise(0.5 * scale + 0.25, 3), low, low + 0.1))
        open_ = crack if open_ is None else m.math("MAXIMUM", open_, crack)
    look = m.mix(m.math("MULTIPLY", open_, 0.65), look, (0.055, 0.052, 0.032, 1))
    height = m.math("SUBTRACT", m.math("ADD", m.noise(3.2, 13, 0.74), m.math("MULTIPLY", grain, 0.5)), m.math("MULTIPLY", open_, 0.7))
    return look, height


def stone(name="stone"):
    m = Mat(name, rough=0.9)
    look, height = gneiss(m)
    shade = m.ramp(m.tree.nodes.new("ShaderNodeObjectInfo").outputs["Random"], (0.0, "#b9afa4"), (0.5, "#e0dad1"), (1.0, "#ffffff"))
    m.color(m.mix(1.0, look, shade, "MULTIPLY"))
    return m.bump(height, 0.6, 0.06).mat


def shore_stone():
    """Sea-worn stones in the wall along the beach, each its own colour."""
    m = Mat("shore stone", rough=0.8)
    kind = m.ramp(m.tree.nodes.new("ShaderNodeObjectInfo").outputs["Random"], (0.0, "#8d6650"), (0.18, "#a88f7c"), (0.4, "#8b867f"), (0.65, "#b3ada3"), (0.85, "#97918a"), (1.0, "#66635f"))
    m.color(m.mix(1.0, kind, m.ramp(m.noise(5, 9, 0.7), (0.3, "#9a9a9a"), (0.65, "#ffffff")), "MULTIPLY"))
    return m.bump(m.noise(9, 8, 0.65), 0.4, 0.02).mat


def flagstones():
    m = Mat("flagstones", rough=0.8)
    place = m.tree.nodes.new("ShaderNodeNewGeometry").outputs["Position"]
    edge, cell = (m.node("ShaderNodeTexVoronoi", Scale=1.7) for _ in range(2))
    edge.feature = "DISTANCE_TO_EDGE"
    for tex in (edge, cell):
        m.link(place, tex.inputs["Vector"])
    joint = m.fade(edge.outputs["Distance"], 0.008, 0.022)
    split = m.tree.nodes.new("ShaderNodeSeparateColor")
    m.link(cell.outputs["Color"], split.inputs[0])
    slab = m.mix(1.0, m.ramp(split.outputs[0], (0.0, "#474541"), (0.5, "#5b5752"), (1.0, "#746b61")), m.ramp(m.noise(4, 9, 0.7), (0.3, "#b0b0b0"), (0.7, "#ffffff")), "MULTIPLY")
    m.color(m.mix(joint, (0.26, 0.235, 0.19, 1), slab))
    return m.bump(m.math("ADD", joint, m.math("MULTIPLY", m.noise(7, 8, 0.7), 0.4)), 0.5, 0.02).mat


def ground():
    m = Mat("ground", rough=0.92)
    rock, relief = gneiss(m)
    height = m.tree.nodes.new("ShaderNodeSeparateXYZ")
    m.link(m.tree.nodes.new("ShaderNodeNewGeometry").outputs["Position"], height.inputs[0])
    level = m.math("ADD", height.outputs["Z"], m.math("MULTIPLY", m.math("SUBTRACT", m.noise(1.2, 6), 0.5), 0.35))
    rock = m.mix(m.fade(level, 0.12, 0.34), (0.060, 0.054, 0.036, 1), rock)
    heath = m.ramp(m.noise(1.7, 9, 0.72), (0.28, "#4d4c2b"), (0.45, "#6f7336"), (0.6, "#8c8746"), (0.75, "#a58d62"))
    lawn = m.ramp(m.noise(0.9, 8, 0.7), (0.3, "#5f7230"), (0.7, "#8a9a48"))
    road = m.ramp(m.noise(9, 8, 0.8), (0.3, "#6a6c70"), (0.7, "#94969a"))
    sand = m.ramp(m.noise(0.35, 6, 0.6), (0.36, "#5a5430"), (0.52, "#85774c"), (0.68, "#b5a27a"))
    sand = m.mix(m.math("MULTIPLY", m.fade(m.noise(0.21, 6, 0.62), 0.50, 0.60), m.fade(m.noise(1.6, 6, 0.7), 0.38, 0.58)), sand, (0.075, 0.125, 0.016, 1))
    weed = m.math("MULTIPLY", m.fade(m.noise(1.3, 7, 0.68), 0.50, 0.56), m.fade(m.noise(0.16, 4, 0.6), 0.40, 0.52))
    sand = m.mix(weed, sand, m.ramp(m.noise(5, 4, 0.6), (0.35, "#26250e"), (0.65, "#5d5220")))
    sand = m.mix(m.fade(height.outputs["Z"], -0.9, -0.35), sand, (0.36, 0.27, 0.16, 1))  # the bare sandy shallows
    ragged = m.math("MULTIPLY", m.math("SUBTRACT", m.noise(2.6, 9, 0.75), 0.5), 1.1)
    border = lambda name: m.fade(m.math("ADD", m.attribute(name), ragged), 0.42, 0.58)
    look = m.mix(border("green"), rock, heath)
    look = m.mix(border("lawn"), look, lawn)
    look = m.mix(border("road"), look, road)
    m.color(m.mix(border("seabed"), look, sand))
    return m.bump(relief, 0.7, 0.09).mat


def water():
    m = Mat("water", rough=0.02)
    m.bsdf.inputs["Base Color"].default_value = (1, 1, 1, 1)
    m.bsdf.inputs["IOR"].default_value = 1.333
    m.bsdf.inputs["Transmission Weight"].default_value = 1
    m.bump(m.math("ADD", m.noise(1.1, 4, 0.5), m.math("MULTIPLY", m.noise(4.2, 3, 0.5), 0.3)), 0.34, 0.12)
    # Light reaches the bottom: without this the surface would throw a full shadow on it.
    path, clear, pick = (m.tree.nodes.new(f"ShaderNode{n}") for n in ("LightPath", "BsdfTransparent", "MixShader"))
    m.link(path.outputs["Is Shadow Ray"], pick.inputs[0])
    m.link(m.bsdf.outputs[0], pick.inputs[1])
    m.link(clear.outputs[0], pick.inputs[2])
    m.link(pick.outputs[0], m.tree.nodes["Material Output"].inputs["Surface"])
    absorb = m.node("ShaderNodeVolumeAbsorption", Color=(0.0, 0.40, 0.47, 1), Density=0.46)
    m.link(absorb.outputs[0], m.tree.nodes["Material Output"].inputs["Volume"])
    return m.mat


M = {
    "grey boards": boards("grey boards", "#676159", "#8d867c", 0.13),
    "weathered": boards("weathered", "#756657", "#a08d78", 0.15, gap=0.003),
    "black boards": boards("black boards", "#1d1a18", "#2e2a27", 0.17),
    "white boards": boards("white boards", "#cfcdc6", "#e6e4de", 0.18, "Y"),
    "red boards": boards("red boards", "#6b1f1a", "#83302a", 0.16),
    "annex boards": boards("annex boards", "#24272c", "#34383e", 0.12),
    "deck": boards("deck", "#a29b90", "#cdc6bb", 0.125, "X", 0.006, 0.85),
    "terrace": boards("terrace", "#776d60", "#a79c8d", 0.125, "X", 0.005, 0.85),
    "tub": boards("tub", "#594d43", "#73665a", 0.09),
    "slats": boards("slats", "#79705f", "#a0967f", 0.10, "Y", 0.02),
    "felt": roofing("felt", "#50545b", "#686c74", 5.0, 1.0),
    "tiles": roofing("tiles", "#9b4038", "#b8594c", 0.30, 0.34),
    "shingle": roofing("shingle", "#38353a", "#57525a", 0.30, 0.16),
    "white": Mat("white", "#e9e9e6", 0.45).mat,
    "black": Mat("black", "#17181a", 0.55).mat,
    "red trim": Mat("red trim", "#7e3a34", 0.5).mat,
    "metal": Mat("metal", "#a9acae", 0.35).mat,
    "lid": Mat("lid", "#7f858c", 0.6).mat,
    "concrete": Mat("concrete", "#a09c94", 0.9).mat,
    "curtain": Mat("curtain", "#c3cdd0", 0.9).mat,
    "glass": glass(),
    "rail": rail_glass(),
    "stone": stone(),
    "flags": flagstones(),
    "shore stone": shore_stone(),
}
for name, made in new_cabin.materials(Mat, boards, rail_glass, srgb).items():
    assert name not in M, f"two materials are called {name}"
    M[name] = made


# ---------- geometry ----------
def add_mesh(name, verts, faces, mat, uvs=None, smooth=False):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(map(float, v)) for v in verts], [], faces)
    mesh.materials.append(M[mat] if isinstance(mat, str) else mat)
    if uvs is not None:
        layer = mesh.uv_layers.new(name="uv")
        for loop in mesh.loops:
            layer.data[loop.index].uv = uvs[loop.vertex_index]
    if smooth:
        mesh.shade_smooth()
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    return obj


def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


class Frame:
    """A building's own axes: x along `across`, y level and square to it, z up from sea level."""

    def __init__(self, origin, across):
        self.o = np.array([origin[0], origin[1], 0.0])
        self.x = unit([across[0], across[1], 0.0])
        self.y = np.array([-self.x[1], self.x[0], 0.0])

    def __call__(self, x, y, z):
        return self.o + self.x * x + self.y * y + np.array([0, 0, z])

    def local(self, point):
        d = np.append(np.asarray(point[:2]), 0) - self.o
        return float(d @ self.x), float(d @ self.y)

    def box(self, name, lo, hi, mat):
        (x0, y0, z0), (x1, y1, z1) = lo, hi
        quads = [
            [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], [(x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)],
            [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], [(x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)],
            [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], [(x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0)],
        ]
        verts, uvs, faces = [], [], []
        for quad in quads:
            a, b, d = (np.array(quad[i]) for i in (0, 1, 3))
            wide, tall = np.linalg.norm(b - a), np.linalg.norm(d - a)
            faces.append(tuple(range(len(verts), len(verts) + 4)))
            verts += [self(*p) for p in quad]
            uvs += [(0, 0), (wide, 0), (wide, tall), (0, tall)]
        return add_mesh(name, verts, faces, mat, uvs)

    def beam(self, name, a, b, wide, tall, mat):
        """A straight plank between two points of the frame, `tall` measured upward."""
        a, b = self(*a), self(*b)
        along = unit(b - a)
        side = unit(np.cross(along, (0, 0, 1))) * wide / 2
        up = np.cross(unit(side), along) * tall
        ring = [a - side, a + side, a + side + up, a - side + up, b - side, b + side, b + side + up, b - side + up]
        faces = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
        length = np.linalg.norm(b - a)
        return add_mesh(name, ring, faces, mat, [(0.03, 0), (0.11, 0), (0.11, tall), (0.03, tall), (0.03, length), (0.11, length), (0.11, length), (0.03, length)])

    def panel(self, name, corners, mat):
        """A flat wall or roof piece, UV in metres along its first edge and up."""
        world = [self(*c) for c in corners]
        u = unit(world[1] - world[0])
        normal = unit(np.cross(u, world[2] - world[0]))
        v = np.cross(normal, u)
        return add_mesh(name, world, [tuple(range(len(world)))], mat, [((p - world[0]) @ u, (p - world[0]) @ v) for p in world])

    def slab(self, name, corners, thick, mat):
        obj = self.panel(name, corners, mat)
        solid = obj.modifiers.new("thickness", "SOLIDIFY")
        solid.thickness, solid.offset = thick, 0
        return obj

    def window(self, face, x0, x1, z0, z1, at, frame="white", split=(), pane="glass", bar=0.07):
        """face 'y+', 'y-', 'x+' or 'x-': the way the window looks. `at` is where the wall stands."""
        sign, axis = (1 if face[1] == "+" else -1), face[0]

        def box(a0, a1, b0, b1, near, far, mat):
            lo, hi = sorted((at + sign * near, at + sign * far))
            if axis == "y":
                self.box("window", (a0, lo, b0), (a1, hi, b1), mat)
            else:
                self.box("window", (lo, a0, b0), (hi, a1, b1), mat)

        box(x0, x1, z0, z1, 0.0, 0.03, pane)
        for a0, a1, b0, b1 in ((x0 - bar, x0, z0 - bar, z1 + bar), (x1, x1 + bar, z0 - bar, z1 + bar), (x0, x1, z0 - bar, z0), (x0, x1, z1, z1 + bar)):
            box(a0, a1, b0, b1, 0.0, 0.07, frame)
        for s in split:
            box(s - bar / 2, s + bar / 2, z0, z1, 0.0, 0.06, frame)


def extrude(name, ring, low, high, top, side, along=None):
    """A flat platform with boards along `along`, and its edge."""
    ring = [np.asarray(p[:2], float) for p in ring]
    if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1])) < 0:
        ring = ring[::-1]
    u = unit(np.append(along if along is not None else ring[1] - ring[0], 0))[:2]
    across = np.array([-u[1], u[0]])
    add_mesh(name, [(*p, high) for p in ring], [tuple(range(len(ring)))], top, [(p @ across, p @ u) for p in ring])
    run = 0.0
    for a, b in zip(ring, ring[1:] + ring[:1]):
        length = np.linalg.norm(b - a)
        add_mesh(f"{name} edge", [(*a, low), (*b, low), (*b, high), (*a, high)], [(0, 1, 2, 3)], side, [(run, low), (run + length, low), (run + length, high), (run, high)])
        run += length


def inside(x, y, ring):
    hit = np.zeros(np.shape(x), bool)
    ring = [tuple(p[:2]) for p in ring]
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        with np.errstate(divide="ignore", invalid="ignore"):
            hit ^= ((y0 > y) != (y1 > y)) & (x < (x1 - x0) * (y - y0) / (y1 - y0) + x0)
    return hit


def gable(f, name, ridge_z, ridge_y, left, right, roof, trim, thick=0.10, board=0.24):
    """left/right: (x, z) of the eaves; ridge at x=0 from ridge_y[0] to ridge_y[1]."""
    y0, y1 = ridge_y
    for x, z in (left, right):
        order = [(x, y0, z), (x, y1, z), (0, y1, ridge_z), (0, y0, ridge_z)]
        f.slab(f"{name} roof", order if x > 0 else [order[1], order[0], order[3], order[2]], thick, roof)
        for y, trim_ in zip((y0, y1), trim if isinstance(trim, tuple) else (trim, trim)):
            shift = 0.03 if y == y1 else -0.03
            f.beam(f"{name} barge", (x, y + shift, z - board * 0.6), (0, y + shift, ridge_z - board * 0.6), 0.05, board, trim_)


# ---------- buildings ----------
DECK, FLOOR, PORCH = P["T1"][2], 3.62, P["PP"][2]
CABIN = Frame(P["MN"], P["MNE"] - P["MNW"])
EDGE = Frame(P["T3"], P["T2"] - P["T3"])  # x along the front of the deck, y out over the lawn
# The new cabin. Zoning plan 201108: ridge at most 5.0 m and eaves 3.5 m above the ground, 22-36 degrees.
NEW = args.variant == "new"
NEW_WIDE, NEW_LONG = new_cabin.OUT, new_cabin.LONG + 2 * new_cabin.WALL  # half the width, the length, both outside the walls: 75 m2 inside
LIFT = args.lift if NEW else 0.0
if NEW:
    DECK, FLOOR, STORE = new_cabin.levels(FLOOR, DECK, LIFT)  # STORE is the floor of the storage under the deck
CABIN_LENGTH = -CABIN.local(P["MSW"])[1]
PAVING = [(-6.4, -5.65, -NEW_WIDE, -1.95), (NEW_WIDE, -8.4, 5.3, -6.5)]  # by the west door, where the porch is today, and by the front door; in CABIN
PATH = [(4.6, -8.2), (4.7, -12.5), (3.2, -17.6)]  # from the front door to the parking, in CABIN


def main_cabin():
    f, wide = CABIN, 2.66
    ridge, eave = P["MN"][2], (P["MNE"][2] + P["MNW"][2]) / 2
    front, back = CABIN.local(P["FNE"])[1], -CABIN_LENGTH + 0.45
    slope = (ridge - eave) / 3.45
    roof_at = lambda x: ridge - slope * abs(x) - 0.12
    gable(f, "cabin", ridge, (-CABIN_LENGTH, 0.0), (-3.45, eave), (3.45, eave), "felt", "weathered")
    head = roof_at(wide)
    for x, mat in ((wide, "grey boards"), (-wide, "black boards")):
        order = [(x, back, 2.4), (x, front, 2.4), (x, front, head), (x, back, head)]
        f.panel("cabin side", order if x > 0 else [order[1], order[0], order[3], order[2]], mat)
    f.panel("cabin back", [(-wide, back, 2.4), (wide, back, 2.4), (wide, back, head), (0, back, roof_at(0)), (-wide, back, head)][::-1], "black boards")
    f.panel("cabin front", [(wide, front, 2.4), (-wide, front, 2.4), (-wide, front, head), (wide, front, head)], "weathered")
    f.panel("gable front", [(wide, front, head), (-wide, front, head), (0, front, roof_at(0))], "white")
    f.box("tie beam", (-wide - 0.75, front, head - 0.06), (wide + 0.75, front + 0.16, head + 0.13), "black")
    f.box("king post", (-0.09, front, head), (0.09, front + 0.16, roof_at(0) + 0.02), "black")
    z0, z1 = P["GBL"][2] + 0.03, 5.66
    f.window("y+", 1.62, 2.30, z0, z1, front)
    f.window("y+", 0.86, 1.52, z0, z1, front)
    f.window("y+", 0.12, 0.78, z0, z1, front)
    f.window("y+", -0.58, 0.04, z0, z1, front)
    f.window("y+", -2.27, -0.66, z0, z1, front)
    for x0, x1 in ((2.06, 2.29), (-2.26, -1.98)):
        f.box("curtain", (x0, front + 0.031, z0), (x1, front + 0.036, z1), "curtain")
    f.box("door panel", (0.13, front + 0.03, z0), (0.77, front + 0.06, z0 + 0.28), "white")
    f.box("door panel", (0.87, front + 0.03, z0), (1.51, front + 0.06, z0 + 0.28), "white")
    f.window("x+", -3.2, -1.9, 4.45, 5.55, wide, "black")
    f.window("x+", -6.75, -5.75, 4.75, 5.35, wide, "black")
    f.window("x+", -11.3, -10.5, 4.85, 5.4, wide, "black")
    f.box("back door", (0.55, back - 0.05, 3.5), (1.4, back, 5.5), "white")
    # chimney
    near, far = CABIN.local(P["CNE"]), CABIN.local(P["CNW"])
    f.box("chimney", (far[0], near[1] - 0.62, ridge - 1.2), (near[0], near[1], P["CNE"][2]), "white")
    f.box("chimney cap", (far[0] + 0.1, near[1] - 0.52, P["CNE"][2]), (near[0] - 0.1, near[1] - 0.1, P["CNE"][2] + 0.22), "black")
    # gutter
    f.beam("gutter", (3.5, -11.5, eave - 0.12), (3.5, 0, eave - 0.12), 0.10, 0.08, "black")
    f.box("downpipe", (wide + 0.01, front - 0.1, 2.6), (wide + 0.09, front - 0.02, eave - 0.3), "black")


def porch():
    f = Frame(P["PN"], P["MNE"] - P["MNW"])
    south = f.local(P["PS"])[1]
    ridge, west, east = P["PN"][2], (P["PNW"][2] + P["PSW"][2]) / 2, P["PSE"][2]
    gable(f, "porch", ridge, (south, 0.0), (-2.85, west), (2.15, east), "felt", ("white", "weathered"))
    front, back = f.local(P["PP"])[1], south + 0.45
    f.box("porch beam", (-2.6, front - 0.08, west - 0.12), (2.0, front + 0.08, west + 0.10), "black")
    f.box("porch post", (-0.07, front - 0.07, PORCH), (0.07, front + 0.07, ridge - 0.15), "black")
    f.box("porch corner", (-2.5, front - 0.06, PORCH + 1.3), (-2.38, front + 0.06, west), "white")
    f.panel("porch wall", [(2.0, back, 2.8), (-2.6, back, 2.8), (-2.6, back, west), (2.0, back, west)], "white boards")
    f.panel("porch wall outside", [(-2.6, back - 0.12, 2.4), (2.0, back - 0.12, 2.4), (2.0, back - 0.12, west), (-2.6, back - 0.12, west)], "black boards")
    for side in (-1, 1):
        f.slab("skylight", [(0, south + 1.3, ridge + 0.10), (0, south + 2.7, ridge + 0.10), (side * 0.75, south + 2.7, ridge - 0.14), (side * 0.75, south + 1.3, ridge - 0.14)], 0.05, "white")


def wing():
    f = Frame((P["WRW"] + P["WRE"]) / 2, P["WNE"] - P["WRE"])
    north, south = f.local(P["WNE"])[0], f.local(P["WSE"])[0]
    ridge, zn, zs = P["WRE"][2], P["WNE"][2], P["WSE"][2]
    end = f.local(P["WRE"])[1]
    ys = sorted((end, -end))
    gable(f, "wing", ridge, ys, (south, zs), (north, zn), "felt", "weathered")
    y0, y1 = ys[0] + 0.3, ys[1] - 0.3
    f.box("wing walls", (south + 0.35, y0, 2.9), (north - 0.45, y1, zs - 0.08), "black boards")
    for y in (y0, y1):
        f.panel("wing gable", [(south + 0.35, y, zs - 0.1), (north - 0.45, y, zs - 0.1), (0, y, ridge - 0.1)], "black boards")
    for s in (0.35, 0.62):
        centre = y0 + (y1 - y0) * (s if end > 0 else 1 - s) + 0.6
        f.box("shed door", (north - 0.45, centre - 0.42, 3.5), (north - 0.40, centre + 0.42, 5.15), "white")


def new_cabin_ring(out):
    f, front, wide = CABIN, CABIN.local(P["FNE"])[1], NEW_WIDE + out
    return [f(wide, front, 0), f(-wide, front, 0), f(-wide, front - NEW_LONG - out, 0), f(wide, front - NEW_LONG - out, 0)]


def added(build, *inputs):
    """What `build` adds to the scene."""
    old = set(bpy.data.objects)
    build(*inputs)
    return [obj for obj in bpy.data.objects if obj not in old]


def new_house(cut=None):
    """The new cabin, or with `cut` only what is below that height above its floor."""
    return added(new_cabin.Cabin(CABIN, CABIN.local(P["FNE"])[1] - new_cabin.WALL, FLOOR, (add_mesh, gable), cut).build)


def storage(ajar, cut=None):
    """The room under the deck, with its doors open or shut."""
    return added(new_cabin.Storage(EDGE, 0.0, STORE, (add_mesh, gable), cut).build, ajar)


def storage_yard():
    """Paving in front of the storage doors, and slats beside the storage."""
    f, (x0, t0, x1, _) = EDGE, new_cabin.STORAGE["walls"]
    f.box("paving", (0.9, -t0, 0.9), (6.3, 1.25, STORE - 0.05), "flags")
    if STORE > 1.70:  # the lawn is at about 1.5
        f.box("paving step", (0.9, 1.25, 0.9), (6.3, 1.62, STORE - 0.21), "flags")
    for a, b in (((0.02, -t0), (x0, -t0)), ((x1, -t0), f.local(P["T1"][:2] + unit(P["T3"][:2] - P["T1"][:2]) * 0.6))):
        a, b = f(*a, 0)[:2], f(*b, 0)[:2]
        length = np.linalg.norm(b - a)
        add_mesh("skirt", [(*a, 1.2), (*b, 1.2), (*b, DECK - 0.2), (*a, DECK - 0.2)], [(0, 1, 2, 3)], "slats", [(0, 1.2), (length, 1.2), (length, DECK - 0.2), (0, DECK - 0.2)])


def deck_body():
    """The beams and boards of the deck as one closed slab, so that it is solid where it is cut."""
    ring = [p[:2] for p in terrace_ring()]
    n = len(ring)
    add_mesh("deck body", [(*p, z) for z in (DECK - 0.198, DECK - 0.004) for p in ring],
             [tuple(range(n)), tuple(range(n, 2 * n))] + [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)], "cut")


def sliced(objects, x):
    """The objects west of `x` in the cabin's axes, with those that cross it cut off there and the cut filled in dark."""
    point, out = Vector(CABIN(x, 0, 0)), Vector((*CABIN.x[:2], 0))
    kept = []
    for obj in objects:
        side = [(v.co - point).dot(out) for v in obj.data.vertices]
        if min(side) > -1e-4:
            continue
        if max(side) < 1e-4:
            kept.append(obj)
            continue
        half = obj.copy()
        half.data = obj.data.copy()
        half.modifiers.clear()
        scene.collection.objects.link(half)
        half.data.materials.append(M["cut"])
        mesh = bmesh.new()
        mesh.from_mesh(half.data)
        bmesh.ops.remove_doubles(mesh, verts=mesh.verts, dist=1e-4)
        rim = bmesh.ops.bisect_plane(mesh, geom=[*mesh.verts, *mesh.edges, *mesh.faces], dist=1e-5, plane_co=point, plane_no=out, clear_outer=True)["geom_cut"]
        rim = [e for e in rim if isinstance(e, bmesh.types.BMEdge)]
        if rim:
            for face in bmesh.ops.holes_fill(mesh, edges=rim, sides=0)["faces"]:
                face.material_index, face.smooth = 1, False
        mesh.to_mesh(half.data)
        mesh.free()
        kept.append(half)
    return kept


def earth(x, y0, y1, low):
    """The ground where the slice goes through it."""
    ring = []
    for y in np.arange(y0, y1, 0.05):
        p = CABIN(x + 0.002, y, 0)
        (r, v), (c, u) = (divmod((p[k] - NEAR[k]) * 4 / CELL, 1) for k in (1, 0))
        corner = near_z[int(r) : int(r) + 2, int(c) : int(c) + 2]
        ring.append((p[0], p[1], float((1 - v) * ((1 - u) * corner[0, 0] + u * corner[0, 1]) + v * ((1 - u) * corner[1, 0] + u * corner[1, 1]))))
    ring += [(*p[:2], low) for p in ring[::-1]]
    add_mesh("earth", ring, [tuple(range(len(ring)))], "earth")


def boathouse():
    f = Frame((P["BNA"][0], P["BNA"][1]), P["BNW"] - P["BNE"])
    # x points west along the water gable, y towards the shed's back
    if f.local(P["BSA"])[1] > 0:
        f = Frame((P["BNA"][0], P["BNA"][1]), P["BNE"] - P["BNW"])
    deep = f.local(P["BSA"])[1]
    e = abs(f.local(P["BNE"])[0])
    ridge, eave = P["BNA"][2], (P["BNE"][2] + P["BSE"][2]) / 2
    ys = (min(deep, 0), max(deep, 0))
    gable(f, "boathouse", ridge, ys, (-e, eave), (e, eave), "shingle", "white", board=0.2)
    for x in (-e, e):
        f.beam("boathouse fascia", (x, ys[0], eave - 0.12), (x, ys[1], eave - 0.12), 0.04, 0.16, "white")
    wide = abs(f.local(P["BBN"])[0])
    front, back = f.local(P["BBN"])[1], f.local(P["BBE"])[1]
    base = 0.5
    head = eave + (ridge - eave) * (1 - wide / e) - 0.1
    lo, hi = sorted((front, back))
    f.box("boathouse walls", (-wide, lo, base), (wide, hi, head), "red boards")
    for y in (lo, hi):
        f.panel("boathouse gable", [(-wide, y, head - 0.02), (wide, y, head - 0.02), (0, y, ridge - 0.1)], "red boards")
    f.box("boathouse foot", (-wide - 0.06, lo - 0.06, -0.4), (wide + 0.06, hi + 0.06, base), "stone")
    face = "y+" if front > back else "y-"
    f.window(face, -0.70, 0.72, base + 0.1, base + 1.78, front, split=(0.01,), bar=0.09)
    lo, hi = sorted((front, front + (0.06 if face == "y+" else -0.06)))
    f.box("boathouse door panel", (-0.70, lo, base + 0.1), (0.72, hi, base + 0.42), "white")
    east = f.local(P["BBE"])[0]
    side = "x+" if east > 0 else "x-"
    step = -1 if front > back else 1
    for start in (1.45, 2.85):
        a = front + step * start
        f.window(side, min(a, a + step * 0.55), max(a, a + step * 0.55), 1.62, 2.12, math.copysign(wide, east))
    sill = 1 if front > back else -1
    lo, hi = sorted((front, front + sill * 0.75))
    f.box("boathouse sill", (-wide, lo, 0.34), (wide, hi, 0.46), "deck")


ANNEX = Frame(P["AEA"], P["ANE"] - P["AEA"])  # x north from the ridge, y west along it


def annex():
    f = ANNEX
    sign = 1 if f.local((-21.32, 14.36))[1] > 0 else -1
    run = lambda d: sign * d
    e, eave, ridge = f.local(P["ANE"])[0], P["ANE"][2], P["AEA"][2]
    ys = sorted((0, run(7.75)))
    gable(f, "annex", ridge, ys, (-e, eave), (e, eave), "shingle", "weathered")
    wall = e - 0.22
    floor, head = P["AWB"][2] + 0.02, eave - 0.05
    room = sorted((run(2.35), run(7.45)))
    f.box("annex walls", (-wall, room[0], floor - 0.35), (wall, room[1], head), "annex boards")
    for y in room:
        f.panel("annex gable", [(-wall, y, head), (wall, y, head), (0, y, ridge - 0.12)], "annex boards")
    porch = sorted((run(0.3), run(2.35)))
    f.box("annex porch floor", (-wall, porch[0], floor - 0.2), (wall, porch[1], floor), "deck")
    for x in (-wall + 0.06, wall - 0.06):
        f.box("annex post", (x - 0.06, run(0.36) - 0.06, floor), (x + 0.06, run(0.36) + 0.06, head), "annex boards")
    for z in (0.25, 0.5, 0.75, 0.95):
        f.box("annex rail", (wall - 0.08, porch[0], floor + z), (wall - 0.04, porch[1], floor + z + 0.11), "annex boards")
    a, b = (abs(f.local(P[n])[1]) for n in ("AW1", "AW3"))
    middle = (a + b) / 2
    for w0, w1 in ((a, middle - 0.09), (middle + 0.09, b)):
        ends = sorted((run(w0), run(w1)))
        f.window("x+", ends[0], ends[1], P["AW1"][2], P["AW2"][2], wall, "red trim")
    door = sorted((run(2.3), run(2.35)))
    f.box("annex door", (-0.2, door[0], floor), (0.75, door[1], floor + 2.0), "white")
    for d in (2.7, 4.8, 7.0):
        for x in (-wall + 0.25, wall - 0.25):
            f.box("annex pier", (x - 0.17, run(d) - 0.17, 1.6), (x + 0.17, run(d) + 0.17, floor - 0.3), "concrete")


def railing(points, low, high):
    for a, b in zip(points, points[1:]):
        a, b = np.asarray(a[:2], float), np.asarray(b[:2], float)
        f = Frame(a, b - a)
        length = float(np.linalg.norm(b - a))
        panes = max(1, round(length / 1.25))
        for i in range(panes):
            f.box("glass", (length * i / panes + 0.02, -0.006, low), (length * (i + 1) / panes - 0.02, 0.006, high), "rail")
        f.box("rail", (0, -0.02, high), (length, 0.02, high + 0.03), "metal")


def porch_ring():
    f = Frame(P["PN"], P["MNE"] - P["MNW"])
    back = f.local(P["PS"])[1] + 0.45
    return [f(-1.85, back - 0.3, 0), f(1.93, back - 0.3, 0), f(1.93, 0.15, 0), f(-1.6, 0.15, 0)]


def terrace_ring():
    f = CABIN
    wall = f.local(P["FNE"])[1]
    east, west = (NEW_WIDE, -NEW_WIDE) if NEW else (2.75, -2.66)
    return [f(east, wall, 0), P["T0"], P["T1"], P["T2"], P["T3"], *[np.array(p) for p in site["terrace_west"]], f(-6.3, wall - 1.3, 0), f(west, wall - 1.3, 0), f(west, wall, 0)]


def outdoors():
    f = CABIN
    ring = terrace_ring()
    extrude("terrace", ring, DECK - 0.26, DECK, "terrace", "weathered", along=f.x[:2])
    centre = np.mean([p[:2] for p in ring], axis=0)
    pull = lambda p, d: p[:2] + unit(centre - p[:2]) * d
    skirt = [pull(P[n], 0.3) for n in ("T2", "T3")]
    side = [pull(P["T1"], 0.9), skirt[0]]
    for a, b in () if NEW else ((skirt[0], skirt[1]), (side[0], side[1])):
        length = np.linalg.norm(b - a)
        add_mesh("skirt", [(*a, 0.9), (*b, 0.9), (*b, DECK - 0.2), (*a, DECK - 0.2)], [(0, 1, 2, 3)], "slats", [(0, 0.9), (length, 0.9), (length, DECK - 0.2), (0, DECK - 0.2)])
    f1 = Frame(P["T1"], (1, 0))
    f1.box("terrace post", (-0.06, -0.25, 1.0), (0.06, -0.13, DECK - 0.2), "weathered")
    for a, b in zip([P["T0"], P["T1"], P["T2"]], [P["T1"], P["T2"], P["T3"]]):
        edge = Frame(a, b - a)
        edge.box("terrace cap", (0, -0.07, DECK), (float(np.linalg.norm((b - a)[:2])), 0.07, DECK + 0.05), "white")
    railing([P["T0"], P["T1"], P["T2"], P["T3"]], DECK + 0.08, P["RT1"][2] + LIFT)
    wall = f.local(P["FNE"])[1]
    if args.variant == "existing":
        f.box("step", (-2.6, wall, DECK), (2.3, wall + 0.75, DECK + 0.17), "terrace")
        extrude("porch floor", porch_ring(), PORCH - 0.25, PORCH, "terrace", "terrace", along=f.x[:2])
    stairs = Frame(P["T0"], P["T1"] - P["T0"])
    steps = 7 if LIFT > 0.4 else 6
    if NEW:
        for x in (-0.88, 0.13):
            stairs.beam("stair side", (x, 0, DECK - 0.42), (x, -0.28 * steps, DECK - 0.42 - 0.2 * steps), 0.05, 0.24, "weathered")
        for x0, y0, x1, y1 in PAVING:
            f.box("paving", (x0, y0, FLOOR - 0.6), (x1, y1, FLOOR - 0.03), "flags")
        if FLOOR - DECK > 0.2:
            f.box("step", (-2.7, wall, DECK), (2.7, wall + 0.6, DECK + 0.15), "terrace")
    for i in range(steps):
        z = DECK - 0.2 * (i + 1)
        stairs.box("stair", (-0.9, -0.28 * (i + 1), z - 0.05), (0.15, -0.28 * i, z), "terrace")
    # decks by the annex, with the hot tub
    low, high = P["DE"][2], P["DU"][2]
    extrude("lower deck", site["lower_deck"], low - 0.55, low, "terrace", "slats", along=(P["DW"] - P["DE"])[:2])
    extrude("upper deck", site["upper_deck"], high - 0.5, high, "terrace", "slats", along=(P["DW"] - P["DE"])[:2])
    a, b, c, _ = (np.array(p) for p in site["hot_tub"])
    tub = Frame(a, b - a)
    size, depth = float(np.linalg.norm(b - a)), tub.local(c)[1]
    lo, hi = sorted((0, depth))
    tub.box("hot tub", (0.03, lo + 0.03, high), (size - 0.03, hi - 0.03, high + 0.82), "tub")
    tub.box("hot tub lid", (-0.03, lo - 0.03, high + 0.82), (size + 0.03, hi + 0.03, high + 0.95), "lid")
    foot, top = (np.array(site["tub_stairs"][n]) for n in ("foot", "top"))
    treads = max(2, round((low - DECK) / 0.17))
    for i in range(1, treads):
        a, b = (foot[k] + (top[k] - foot[k]) * i / treads for k in (0, 1))
        rise = np.append((top[0] - foot[0])[:2] / treads, 0)
        ring = [a - rise * 0.1, b - rise * 0.1, b + rise, a + rise]
        z = DECK + (low - DECK) * i / treads
        extrude("tub stair", ring, z - 0.05, z, "terrace", "terrace", along=(b - a)[:2])
    for k in (0, 1):
        line = Frame(foot[k], np.append((top[k] - foot[k])[:2], 0))
        line.beam("stair side", (0, 0, DECK - 0.05), (float(np.linalg.norm((top[k] - foot[k])[:2])), 0, low - 0.18), 0.05, 0.24, "weathered")


def jetty_ring():
    """The deck of the jetty, with a bay for the rock it is built around."""
    rock = [(-11.6, 27.3), (-12.4, 27.9), (-12.8, 28.9), (-12.3, 29.7), (-11.0, 30.5)]
    return [P["JSW"], P["JD"], P["J8"], P["J9"], P["J10"], *[np.array(p) for p in reversed(rock)], P["JSE"]]


def neighbour():
    """The red-roofed cabin next door: a simple stand-in, so the site is easy to recognise."""
    n = site["neighbour"]
    front, back = (np.array(p) for p in n["ridge"])
    d = unit((back - front)[:2])
    f, deep, ridge = Frame(front, (-d[1], d[0])), float(np.linalg.norm((back - front)[:2])), front[2]
    gable(f, "next door", ridge, (-deep, 0.0), (-3.3, 5.16), (3.3, 5.16), "tiles", "black")
    rear = Frame(f(-0.9, 0, 0), f.x)
    gable(rear, "next door rear", ridge - 0.3, (-deep - 4.4, -deep), (-2.9, 5.0), (2.9, 5.0), "tiles", "black")
    rear.box("next door rear walls", (-2.5, -deep - 4.1, 2.5), (2.5, -deep, 5.05), "black boards")
    wall = -1.5
    f.box("next door walls", (-2.9, -deep + 0.2, 2.4), (2.9, wall, 5.24), "black boards")
    f.panel("next door gable", [(2.9, wall + 0.02, 5.2), (-2.9, wall + 0.02, 5.2), (0, wall + 0.02, ridge - 0.12)], "glass")
    for x0, x1 in ((-2.65, -0.3), (0.3, 2.65)):
        f.window("y+", x0, x1, 3.6, 5.2, wall, "black")
    for x in (0, -2.8, 2.8):
        f.box("next door post", (x - 0.2, wall - 0.05, 3.4), (x + 0.2, wall + 0.25, ridge - 0.15 - abs(x) * 0.4), "black")
    f.box("next door chimney", (1.5, -5.2, 5.3), (2.0, -4.7, 7.1), "black")
    extrude("next door deck", n["deck"], 1.2, 3.45, "deck", "black boards")
    extrude("next door shed", n["shed"], 3.0, 5.45, "black", "black boards")
    extrude("next door jetty", n["jetty"], 0.0, 0.6, "deck", "slats")


def shore():
    z = P["J9"][2]
    extrude("jetty", jetty_ring(), z - 0.55, z, "deck", "slats", along=(P["J10"] - P["J9"])[:2])
    extrude("bridge", [P["JE"], P["JW"], P["JSW"], P["JSE"]], P["JE"][2] - 0.2, P["JE"][2] + 0.02, "deck", "weathered", along=(P["JW"] - P["JE"])[:2])
    extrude("stone terrace", site["stone_terrace"], -0.9, 0.20, "flags", "flags")
    for a, b in zip(site["fence"], site["fence"][1:]):
        length = math.dist(a[:2], b[:2])
        add_mesh("fence", [(*a[:2], a[2] - 0.6), (*b[:2], b[2] - 0.6), (*b[:2], b[3]), (*a[:2], a[3])], [(0, 1, 2, 3)], "grey boards", [(0, 0), (length, b[2] - a[2]), (length, b[3] - a[2] + 0.6), (0, a[3] - a[2] + 0.6)])
    (x0, y0, z0), (x1, y1, z1) = site["stone_steps"]
    way = Frame((x0, y0), (x1 - x0, y1 - y0))
    for i in range(6):
        s = i / 6 * math.hypot(x1 - x0, y1 - y0)
        top = z0 + (z1 - z0) * i / 6 + 0.1
        way.box("stone step", (s, -0.65, top - 0.3), (s + 0.5, 0.65, top), "stone")


def boulder(x, y, z, size, squash=None, turn=None, cuts=16, depth=(0.42, 0.80), mat="stone"):
    n, m = 22, 14
    u, v = np.meshgrid(np.linspace(0, 2 * math.pi, n, endpoint=False), np.linspace(0, math.pi, m))
    shape = np.stack([np.cos(u) * np.sin(v), np.sin(u) * np.sin(v), np.cos(v)], -1).reshape(-1, 3)
    for _ in range(cuts):  # knock flats off a ball
        way = unit(rng.normal(size=3))
        over = np.maximum(shape @ way - rng.uniform(*depth), 0)
        shape = shape - np.outer(over, way)
    shape = shape * (squash or (rng.uniform(0.8, 1.3), rng.uniform(0.8, 1.3), rng.uniform(0.55, 0.85))) * size
    turn = rng.uniform(0, 6.28) if turn is None else turn
    shape[:, :2] = shape[:, :2] @ np.array([[math.cos(turn), -math.sin(turn)], [math.sin(turn), math.cos(turn)]])
    faces = [(r * n + k, r * n + (k + 1) % n, (r + 1) * n + (k + 1) % n, (r + 1) * n + k) for r in range(m - 1) for k in range(n)]
    bumps = rng.normal(size=(m, n, 3))
    bumps[[0, -1]] = 0  # the points that meet at the top and the bottom stay together
    shape += 0.02 * size * bumps.reshape(-1, 3)
    add_mesh("boulder", shape + (x, y, z), faces, mat, smooth=True).data.set_sharp_from_angle(angle=math.radians(32))


# ---------- terrain ----------
def spread(mask, limit):
    out = np.where(mask, 0, limit).astype("f4")
    for _ in range(limit):
        pad = np.pad(out, 1, constant_values=limit)
        out = np.minimum(out, np.minimum.reduce([pad[:-2, 1:-1], pad[2:, 1:-1], pad[1:-1, :-2], pad[1:-1, 2:]]) + 1)
    return out


def soften(a, times):
    for _ in range(times):
        p = np.pad(a, 1, mode="edge")
        a = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:] + 4 * a) / 8
    return a


def finer(a):
    """Twice the points, Catmull-Rom between the old ones."""
    for axis in (0, 1):
        a = np.moveaxis(a, axis, 0)
        p = np.concatenate([a[:1], a, a[-1:]])
        middle = (-p[:-3] + 9 * p[1:-2] + 9 * p[2:-1] - p[3:]) / 16
        out = np.empty((2 * len(a) - 1, *a.shape[1:]), a.dtype)
        out[::2], out[1::2] = a, middle
        a = np.moveaxis(out, 0, axis)
    return a


def value_noise(x, y, size, seed):
    table = np.random.default_rng(seed).uniform(-1, 1, (256, 256)).astype("f4")
    u, v = x / size, y / size
    i, j = np.floor(u).astype(int), np.floor(v).astype(int)
    a, b = u - i, v - j
    a, b = a * a * (3 - 2 * a), b * b * (3 - 2 * b)
    at = lambda p, q: table[p & 255, q & 255]
    return (at(i, j) * (1 - a) + at(i + 1, j) * a) * (1 - b) + (at(i, j + 1) * (1 - a) + at(i + 1, j + 1) * a) * b


def rock_relief(x, y):
    """Ledges a few centimetres to a hand high, which the 0.5 m survey cannot show."""
    warp, out = 0.5 * value_noise(x, y, 3.1, 1), 0.0
    for turn, size, step, seed in ((38, 1.9, 0.27, 2), (121, 2.7, 0.24, 3), (75, 1.1, 0.12, 4)):
        way = math.radians(turn)
        along = (x * math.cos(way) + y * math.sin(way)) / size + warp + 0.6 * value_noise(x, y, 2.3, seed)
        saw = along - np.floor(along)
        out = out + step * (np.minimum(saw / 0.88, (1 - saw) / 0.12) - 0.5) * np.clip(value_noise(x, y, 4.7, seed + 10) + 0.6, 0, 1)
    return out + 0.05 * value_noise(x, y, 0.9, 5) + 0.03 * value_noise(x, y, 0.42, 6)


def lay(name, x, y, z, fields, mat, skip=None):
    h, w = z.shape
    index = np.arange(h * w).reshape(h, w)
    faces = np.stack([index[:-1, :-1], index[:-1, 1:], index[1:, 1:], index[1:, :-1]], -1)
    faces = faces.reshape(-1, 4) if skip is None else faces[~skip]
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(h * w)
    mesh.vertices.foreach_set("co", np.stack([x, y, z], -1).astype("f4").ravel())
    mesh.loops.add(faces.size)
    mesh.loops.foreach_set("vertex_index", faces.astype("i4").ravel())
    mesh.polygons.add(len(faces))
    mesh.polygons.foreach_set("loop_start", np.arange(0, faces.size, 4, dtype="i4"))
    mesh.update(calc_edges=True)
    mesh.shade_smooth()
    for field, values in fields.items():
        mesh.attributes.new(field, "FLOAT", "POINT").data.foreach_set("value", values.astype("f4").ravel())
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    return obj


NEAR = (-64.0, -46.0, 48.0, 52.0)  # the ground from here (x, y) to here is modelled at 12.5 cm
YARD = [(-17, -12), (8.5, -12), (8.5, 22), (2, 28), (-6, 27), (-17.5, 17)]  # where the photos show the ground without trees in the way


def build_terrain():
    sea = ~np.isfinite(raw)
    offshore = spread(~sea, 80) * CELL
    # The photos show the water further up the shore than the edge of the survey, so the lowest ground is let down.
    low = np.nan_to_num(raw)
    height = np.where(sea, -0.70 - 0.13 * offshore, low - 0.65 * np.clip(1 - low / 0.65, 0, 1)).astype("f4")
    height = np.where(sea, soften(height, 4), height)
    rows, cols = np.mgrid[0:H, 0:W]
    x, y = cols * CELL - OX, rows * CELL - OY
    seen = np.load(HERE / "ground_cover.npy").astype("f4")
    seen = np.where(inside(x, y, YARD), seen, np.nan)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(height, CELL))))
    patch = 0.6 * value_noise(x, y, 7.0, 21) + 0.4 * value_noise(x, y, 2.6, 22)
    guess = np.clip((height + 1.3 * patch - 1.0) / 0.7, 0, 1) * np.clip((62 - slope) / 14, 0, 1) * np.clip((0.42 - patch) / 0.25, 0, 1)
    green = soften(np.where(np.isfinite(seen), seen, guess), 1)
    yard = [(7.2, 7.5), (6.0, 14), (4.0, 20.5), (1.5, 23.6), (-6.5, 24.6), (-9.6, 20.2), (-12.0, 17.6), (-8.2, 12.6), (-3, 8), (3.5, -3.5), (5.5, -3)]
    lawn = inside(x, y, yard) * np.where(np.isfinite(seen), np.clip(seen * 1.6 - 0.2, 0, 1), (slope < 24) * 1.0)
    next_door = inside(x, y, [(20, 24), (34, 14), (40, -6), (22, -7), (22, 10)]) * (slope < 20) * (height > 1.2)
    lawn = soften(np.maximum(lawn, next_door), 1)
    f = CABIN
    wall = f.local(P["FNE"])[1]
    green = np.where(inside(x, y, site["heath"]), np.clip((0.45 - patch) / 0.2, 0, 1), green)
    green[inside(x, y, site["rock_face"])] = 0
    strip = [f(2.6, wall, 0), P["T0"], (2.3, 6.6), (3.6, 3.0), (5.2, -1.8), f(2.6, -9.5, 0)]  # grass right up to the east wall
    lawn = np.maximum(lawn, inside(x, y, strip))
    way = site["road"]
    off = np.full(x.shape, 99.0)
    for (ax, ay), (bx, by) in zip(way, way[1:]):
        t = np.clip(((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2), 0, 1)
        off = np.minimum(off, np.hypot(x - ax - t * (bx - ax), y - ay - t * (by - ay)))
    fields = {"green": green, "lawn": lawn, "road": np.maximum(np.clip((1.9 - off) / 0.5, 0, 1), soften(inside(x, y, site["parking"]) * 1.0, 1)), "seabed": soften(np.maximum(sea, (height < 0.12) & (slope < 20)) * 1.0, 1)}
    fields = {n: np.clip(finer(a.astype("f4")), 0, 1) for n, a in fields.items()}
    big, step = finer(height), CELL / 2
    fx, fy = np.meshgrid(np.arange(2 * W - 1) * step - OX, np.arange(2 * H - 1) * step - OY)
    c0, r0, c1, r1 = (round((v + o) / step) for v, o in zip(NEAR, (OX, OY, OX, OY)))
    skip = np.zeros((big.shape[0] - 1, big.shape[1] - 1), bool)
    skip[r0:r1, c0:c1] = True
    mat = ground()
    lay("terrain", fx, fy, big, fields, mat, skip)

    window = np.s_[r0 - 3 : r1 + 4, c0 - 3 : c1 + 4]
    inner = np.s_[6:-6, 6:-6]
    z = finer(big[window])[inner]
    fields = {n: np.clip(finer(a[window])[inner], 0, 1) for n, a in fields.items()}
    nx, ny = np.meshgrid(c0 * step - OX + np.arange(z.shape[1]) * step / 2, r0 * step - OY + np.arange(z.shape[0]) * step / 2)
    rim = np.clip(np.minimum.reduce([nx - NEAR[0], NEAR[2] - nx, ny - NEAR[1], NEAR[3] - ny]) / 3, 0, 1)
    soft = np.maximum(fields["lawn"], fields["road"])
    bare = (1 - fields["green"]) * (1 - soft)
    z = z + rim * (bare * (1 - 0.5 * fields["seabed"]) * rock_relief(nx, ny) + 0.07 * (1 - bare) * (1 - soft) * value_noise(nx, ny, 1.3, 8) + 0.012 * soft * value_noise(nx, ny, 1.7, 9))
    # Nothing of the ground may stand up through a floor or a deck.
    cabin = [([f(2.7, wall, 0), f(-2.7, wall, 0), f(-2.7, -CABIN_LENGTH + 0.4, 0), f(2.7, -CABIN_LENGTH + 0.4, 0)], FLOOR - 0.4),
             (porch_ring(), PORCH - 0.3)]
    if NEW:
        cabin = [(new_cabin_ring(0.0), FLOOR - 0.4)]
        across, along = ((nx - f.o[0]) * way[0] + (ny - f.o[1]) * way[1] for way in (f.x, f.y))
        off = np.hypot(np.maximum(np.abs(across) - NEW_WIDE, 0), np.maximum(np.maximum(along - wall, wall - NEW_LONG - along), 0))
        z = np.minimum(z, FLOOR - 0.22 + 1.1 * np.maximum(off - 1.0, 0))
        for x0, y0, x1, y1 in PAVING:
            beside = np.hypot(np.maximum(np.maximum(x0 - across, across - x1), 0), np.maximum(np.maximum(y0 - along, along - y1), 0))
            z = np.minimum(z, FLOOR - 0.33 + 2.2 * beside)
        walk = np.where(along < wall - 1.3, off - 0.8, 9.0)
        for (ax, ay), (bx, by) in zip(PATH, PATH[1:]):
            t = np.clip(((across - ax) * (bx - ax) + (along - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2), 0, 1)
            walk = np.minimum(walk, np.hypot(across - ax - t * (bx - ax), along - ay - t * (by - ay)) - 0.6)
        walk = np.clip(0.5 - walk / 0.25, 0, 1)
        fields = {n: np.maximum(a, walk) if n == "road" else a * (1 - walk) for n, a in fields.items()}
    rest = [(terrace_ring(), DECK - 0.3), (site["lower_deck"], P["DE"][2] - 0.25), (site["upper_deck"], P["DU"][2] - 0.25), (site["stone_terrace"], 0.05),
            ([P["BBE"], P["BBN"], P["BBW"], P["BBE"] + P["BBW"] - P["BBN"]], 0.4), ([P["JE"], P["JW"], P["JSW"], P["JSE"]], 0.25), (jetty_ring(), 0.0),
            (site["neighbour"]["deck"], 3.1), (site["neighbour"]["jetty"], 0.2)]
    if NEW:
        rest += [([f(x, y, 0) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))], FLOOR - 0.33) for x0, y0, x1, y1 in PAVING]
        rest += [([EDGE(x, y, 0) for x, y in ((0.72, near), (6.48, near), (6.48, far), (0.72, far))], STORE - low) for near, far, low in ((-3.4, 0.0, 0.3), (0.0, 1.2, 0.14))]
        # the lawn in front of the doors is cut down where it stands higher than the storage floor
        along, out = ((nx - EDGE.o[0]) * way[0] + (ny - EDGE.o[1]) * way[1] for way in (EDGE.x, EDGE.y))
        cut = STORE - 0.07 + 3.0 * np.maximum(0.6 - along, 0) + 0.6 * np.maximum(along - 6.6, 0) + 0.35 * np.maximum(out - 2.2, 0)
        z = np.where(out > -0.25, np.minimum(z, cut), z)
    a, b = P["BBE"][:2], P["BBN"][:2]  # level ground along the boathouse, as in the photos
    t = np.clip(((nx - a[0]) * (b - a)[0] + (ny - a[1]) * (b - a)[1]) / ((b - a) @ (b - a)), 0, 1)
    z = np.minimum(z, 0.50 + 0.45 * np.maximum(np.hypot(nx - a[0] - t * (b - a)[0], ny - a[1] - t * (b - a)[1]) - 0.35, 0))
    covered = np.zeros(nx.shape, bool)
    for number, (ring, top) in enumerate(cabin + rest):
        under = inside(nx, ny, ring)
        z = np.where(under, np.minimum(z, top), z)
        if args.variant != "cleared" or number >= len(cabin):
            covered |= under
    return lay("near ground", nx, ny, z, fields, mat), nx, ny, z, fields, covered, big


def tuft(name, blades, reach, tall, wide, colors, leafy=False):
    verts, faces = [], []
    for _ in range(blades):
        angle, r, turn = rng.uniform(0, 6.28), reach * math.sqrt(rng.uniform()), rng.uniform(0, 6.28)
        root = np.array([r * math.cos(angle), r * math.sin(angle), -0.01])
        top = rng.uniform(*tall)
        lean = np.array([math.cos(turn), math.sin(turn), 0]) * top * rng.uniform(0.1, 0.8)
        side = np.array([-math.sin(turn), math.cos(turn), 0]) * wide / 2
        s = len(verts)
        if leafy:
            at = root + np.array([0, 0, top]) + lean
            tip = unit(rng.normal(size=3)) * wide * 1.6
            across = unit(np.cross(tip, rng.normal(size=3))) * wide / 2
            verts += [at, at + tip * 0.5 + across, at + tip, at + tip * 0.5 - across]
            faces += [(s, s + 1, s + 2, s + 3)]
        else:
            verts += [root - side, root + side, root + lean * 0.4 + side * 0.7 + (0, 0, top * 0.6), root + lean * 0.4 - side * 0.7 + (0, 0, top * 0.6), root + lean + (0, 0, top)]
            faces += [(s, s + 1, s + 2, s + 3), (s + 3, s + 2, s + 4)]
    m = Mat(name, rough=0.6)
    m.color(m.ramp(m.tree.nodes.new("ShaderNodeObjectInfo").outputs["Random"], *[(i / (len(colors) - 1), c) for i, c in enumerate(colors)]))
    obj = add_mesh(name, verts, faces, m.mat)
    scene.collection.objects.unlink(obj)
    return obj


def scatter(terrain, name, objects, weight, count):
    group = bpy.data.collections.new(name)
    for obj in objects:
        group.objects.link(obj)
    vertices = terrain.vertex_groups.new(name=name)
    levels = np.round(weight.ravel() * 5).astype(int)
    for level in range(1, 6):
        vertices.add(np.where(levels == level)[0].tolist(), level / 5, "REPLACE")
    terrain.modifiers.new(name, "PARTICLE_SYSTEM")
    system = terrain.particle_systems[-1]
    s = system.settings
    s.type, s.count, s.use_advanced_hair, s.hair_length = "HAIR", count, True, 1.0
    s.distribution, s.use_emit_random, s.use_even_distribution = "RAND", True, True
    s.render_type, s.instance_collection, s.particle_size, s.size_random = "COLLECTION", group, 1.0, 0.5
    s.use_rotations, s.rotation_mode, s.phase_factor_random = True, "GLOB_Z", 2.0
    system.vertex_group_density = name
    system.seed = len(terrain.particle_systems)


# ---------- scene ----------
terrain, nx, ny, near_z, fine, covered, big = build_terrain()


def height_at(x, y):
    if NEAR[0] < x < NEAR[2] and NEAR[1] < y < NEAR[3]:
        return float(near_z[int(round((y - NEAR[1]) * 4 / CELL)), int(round((x - NEAR[0]) * 4 / CELL))])
    return float(big[int(np.clip(round((y + OY) * 2 / CELL), 0, big.shape[0] - 1)), int(np.clip(round((x + OX) * 2 / CELL), 0, big.shape[1] - 1))])


if args.variant == "existing":
    main_cabin()
    porch()
    wing()
PARTS = {}  # what only some views show: the new cabin whole or cut off at a height, the storage with its doors shut or open, the decks, and a slice through it all
if NEW:
    PARTS = {"whole": new_house(), "rooms": new_house(1.5), "hems": new_house(new_cabin.LOFT["floor"] + 0.85), "shut": storage(False), "open": storage(True), "low": storage(True, 1.5)}
    storage_yard()
annex()
boathouse()
decks = added(outdoors)
if NEW:
    PARTS["decks"] = decks + added(deck_body)
    PARTS["slice"] = sliced(PARTS["whole"] + PARTS["open"] + PARTS["decks"], new_cabin.SECTION[0]) + added(earth, new_cabin.SECTION[0], new_cabin.SECTION[1] - 1, new_cabin.SECTION[3] + 1, 0.0)
SHOW = {"plan": ("rooms", "shut", "decks"), "rooms": ("rooms", "shut", "decks"), "rooms-east": ("rooms", "shut", "decks"), "plan-hems": ("hems", "shut", "decks"),
        "plan-storage": ("low",), "section": ("slice",), "storage": ("whole", "open", "decks"), "storage-inside": ("whole", "open", "decks")}
shore()
neighbour()

near = np.clip((60 - np.hypot(nx + 5, ny - 4)) / 8, 0, 1) * ~covered * (near_z > 0.3)
scatter(terrain, "lawn tufts", [tuft(f"lawn{i}", 34, 0.07, (0.02, 0.055), 0.005, ["#677c33", "#839645", "#a2ab61"]) for i in range(3)], near * (fine["lawn"] > 0.5), 170000)
heath = near * np.clip(fine["green"] - fine["lawn"] - fine["road"], 0, 1)
scatter(terrain, "heath", [tuft("long grass", 34, 0.18, (0.10, 0.36), 0.007, ["#8b8c48", "#aaa25c", "#c2ad78"]), tuft("bilberry", 130, 0.28, (0.05, 0.32), 0.035, ["#567a30", "#6f8f3c", "#8f9447"], True),
                              tuft("heather", 150, 0.24, (0.04, 0.26), 0.018, ["#64623a", "#7b7548", "#94705f"], True)], heath, 110000)

# the stone wall along the shore, the rocky slope by the fence, and the stones under the terrace
row = [np.array(p) for p in site["boulders"]]
for part, (a, b) in enumerate(zip(row, row[1:])):
    inland = np.array([(b - a)[1], -(b - a)[0]]) / np.linalg.norm(b - a)
    inland = inland if inland @ (np.array([-3.0, 16.0]) - a) > 0 else -inland
    for out, up, low, high in ((0.0, 0.02, 0.26, 0.42), (0.38, 0.24, 0.18, 0.32), (0.68, 0.42, 0.14, 0.26), (0.95, 0.55, 0.12, 0.22))[: 4 if part < 3 else 2]:
        for t in np.arange(0, 1, 0.80 * (low + high) / max(np.linalg.norm(b - a), 0.1)):
            x, y = a + (b - a) * t + inland * out + rng.normal(0, 0.09, 2)
            size_ = rng.uniform(low, high)
            boulder(x, y, max(up, height_at(x, y) + 0.1 * size_) + rng.normal(0, 0.03), size_, cuts=9, depth=(0.64, 0.92), mat="shore stone")
slope = [(3.4, 20.0), (5.6, 14.0), (7.0, 8.0), (9.0, 2.5), (6.6, 1.0), (4.9, 6.5), (3.4, 12.0), (1.6, 18.5)]
done = []
while len(done) < 52:
    x, y, size_ = rng.uniform(1.4, 9.0), rng.uniform(1.0, 20.5), 0.28 + 0.95 * rng.uniform() ** 1.9
    if inside(np.array(x), np.array(y), slope) and all(math.hypot(x - a, y - b) > 0.75 * (size_ + s) for a, b, s in done):
        done.append((x, y, size_))
        boulder(x, y, height_at(x, y) - 0.05 * size_, size_, (rng.uniform(0.9, 1.4), rng.uniform(0.7, 1.0), rng.uniform(0.45, 0.7)))
a, b = P["T2"][:2], P["T3"][:2]
out = np.array([(b - a)[1], -(b - a)[0]]) / np.linalg.norm(b - a)
for t in np.linspace(-0.12, 1.02, 19):
    x, y = a + (b - a) * t + out * rng.uniform(0.1, 0.55) * (1 if out[1] > 0 else -1)
    cleared = NEW and -0.03 < t < 0.92  # not in front of the storage doors
    boulder(x, y, -50 if cleared else height_at(x, y) + 0.05, rng.uniform(0.18, 0.36), cuts=9, depth=(0.64, 0.92), mat="shore stone")
boulder(*site["jetty_rock"], 0.10, 1.62, (1.05, 0.95, 0.72), 0.4, 12, (0.62, 0.90))
boulder(*site["sea_rock"], -0.15, 1.45, (0.75, 1.25, 0.46), 0.15, 5, (0.74, 0.94))

spots = [("coast pine" if x < -18 and y > 0 else "pine", x, y, height_at(x, y), 0.95, i) for i, (x, y) in enumerate(site["pines"])]
spots += [(kind, x, y, height_at(x, y), scale, i) for i, (kind, x, y, scale) in enumerate(site["shrubs"]) if not (NEW and i in (7, 8))]  # two bushes stand where the storage goes
placed, count = np.full((1600, 2), 1e6), len(site["pines"])
placed[:count] = site["pines"]
clear = site["open_ground"]
houses = np.array([(b["x"] - OX, b["z"] - OY) for b in data["buildings"] if not b["onSubjectParcel"]])
for number in range(14000):
    x, y = rng.uniform(-124, 108), rng.uniform(-105, 124)
    z = height_at(x, y)
    if z < 1.5 or any(inside(np.array(x), np.array(y), ring) for ring in clear) or np.hypot(houses[:, 0] - x, houses[:, 1] - y).min() < 7:
        continue
    if NEAR[0] < x < NEAR[2] and NEAR[1] < y < NEAR[3] and fine["road"][int((y - NEAR[1]) * 4 / CELL), int((x - NEAR[0]) * 4 / CELL)] > 0:
        continue
    kind = rng.choice(["pine", "birch", "bush"], p=[0.40, 0.34, 0.26])
    if y > 45:  # the islets out in the bay have low trees
        kind = rng.choice(["coast pine", "bush"], p=[0.4, 0.6])
    if np.hypot(placed[:count, 0] - x, placed[:count, 1] - y).min() < (1.6 if kind == "bush" else 2.7):
        continue
    placed[count] = x, y
    count += 1
    spots.append((str(kind), x, y, z, rng.uniform(0.75, 1.15), number))
    if len(spots) > 1500:
        break


def far_ground(bearing, inland):
    """The land across the bay: 200 m off to the north by the photos, a stand-in everywhere else."""
    first = np.interp(np.degrees(bearing), (-180, -130, -100, -70, -25, -10, 35, 70, 100, 130, 180), (165, 165, 260, 250, 233, 217, 207, 215, 260, 165, 165))
    x, y = np.sin(bearing) * (first + inland), np.cos(bearing) * (first + inland)
    hill = 25 + 11 * value_noise(x, y, 95, 31)
    s = np.clip((inland + 4) / 120, 0, 1)
    return x, y, -1.5 + hill * s * s * (3 - 2 * s) + 3.2 * np.clip(inland / 5, 0, 1) + 2.0 * np.clip(inland / 15, 0, 1) * value_noise(x, y, 13, 33)


bearing, inland = np.meshgrid(np.linspace(-math.pi, math.pi, 361), np.array([-3, 0, 2, 5, 9, 15, 25, 40, 60, 85, 115, 150, 200, 260.0]), indexing="ij")
fx, fy, fz = far_ground(bearing, inland)
land = Mat("far land", rough=1.0)
split = land.tree.nodes.new("ShaderNodeSeparateXYZ")
land.link(land.tree.nodes.new("ShaderNodeNewGeometry").outputs["Position"], split.inputs[0])
land.color(land.mix(land.fade(split.outputs["Z"], 1.2, 2.6), land.ramp(land.noise(0.5, 8, 0.7), (0.3, "#4f4b45"), (0.7, "#8f8a80")), land.ramp(land.noise(0.3, 6, 0.7), (0.3, "#3c4a26"), (0.7, "#6d7440"))))
n, k = bearing.shape
add_mesh("far land", np.stack([fx, fy, fz], -1).reshape(-1, 3), [(i * k + j, i * k + j + 1, (i + 1) * k + j + 1, (i + 1) * k + j) for i in range(n - 1) for j in range(k - 1)], land.mat)
for number in range(5200):
    way = rng.uniform(-1.25, 1.25) if number < 3700 else rng.uniform(1.25, 2 * math.pi - 1.25)
    x, y, z = far_ground(np.array((way + math.pi) % (2 * math.pi) - math.pi), 3.5 + 150 * rng.uniform() ** 1.4)
    spots.append(("pine" if rng.uniform() < 0.6 else "birch", float(x), float(y), float(z), rng.uniform(0.85, 1.35), number))

built = time.time()
print("trees", trees.plant(scene, spots), f"site {built - started:.1f} s, trees {time.time() - built:.1f} s")

size = 3000
add_mesh("water", [(x, y, z) for z in (-60, 0) for x, y in ((-size, -size), (size, -size), (size, size), (-size, size))],
         [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], water())


def sun_position(local):
    n = (local - dt.timedelta(hours=2) - dt.datetime(2000, 1, 1, 12)).total_seconds() / 86400
    g = math.radians((357.528 + 0.9856003 * n) % 360)
    lam = math.radians((280.460 + 0.9856474 * n) % 360 + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g))
    tilt, lat = math.radians(23.439 - 4e-7 * n), math.radians(data["property"]["lat"])
    dec = math.asin(math.sin(tilt) * math.sin(lam))
    hour = math.radians(((18.697374558 + 24.06570982441908 * n) % 24) * 15 + data["property"]["lon"]) - math.atan2(math.cos(tilt) * math.sin(lam), math.cos(lam))
    up = math.asin(math.sin(lat) * math.sin(dec) + math.cos(lat) * math.cos(dec) * math.cos(hour))
    return math.degrees(math.atan2(-math.sin(hour), math.tan(dec) * math.cos(lat) - math.sin(lat) * math.cos(hour))) % 360, math.degrees(up)


lamp = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
lamp.data.energy, lamp.data.angle, lamp.data.color = 4.2, math.radians(0.53), (1.0, 0.94, 0.85)
scene.collection.objects.link(lamp)
world = bpy.data.worlds.new("sky")
world.use_nodes = True
scene.world = world
sky = world.node_tree.nodes.new("ShaderNodeTexSky")
sky.sky_type, sky.sun_disc = "NISHITA", False
sky.dust_density, sky.ozone_density = 0.4, 1.4
world.node_tree.links.new(sky.outputs[0], world.node_tree.nodes["Background"].inputs["Color"])
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.30

camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
camera.data.clip_end = 6000
scene.collection.objects.link(camera)
scene.camera = camera


def look(view):
    """Put the sun and the camera where they belong for this view."""
    when = args.when or site["photo_time"].get(view[-4:], {"section": "2024-07-21T09:30", "storage": "2024-07-21T19:30", "storage-inside": "2024-07-21T19:30"}.get(view, "2024-07-21T15:30"))
    azimuth, elevation = sun_position(dt.datetime.fromisoformat(when))
    a, e = math.radians(azimuth), math.radians(elevation)
    lamp.rotation_euler = Vector((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e))).to_track_quat("Z", "Y").to_euler()
    sky.sun_elevation, sky.sun_rotation = e, a
    camera.rotation_mode = "XYZ"
    lens = camera.data
    lens.type, lens.clip_start, wide, tall, scene.view_settings.exposure = "PERSP", 0.1, 16, 9, 0.40
    show = SHOW.get(view, ("whole", "shut", "decks"))
    shown = {obj for name in show if NEW for obj in PARTS[name]}
    for obj in {obj for objects in PARTS.values() for obj in objects}:
        obj.hide_render = obj not in shown
    lamp.data.angle = math.radians(0.53 if "whole" in show else 7)  # soft shadows where they fall across the rooms
    # eye, aim, lens and exposure; on the lawn at eye height, and for the new cabin in its own axes
    lawn = {"terrace": ((1.2, 20.5, 3.6), (-5.2, 5.0, 4.1), 25)}
    sea = CABIN.local(P["FNE"])[1] - new_cabin.WALL
    indoors = {"arrival": ((9.0, sea - 18.0, FLOOR + 3.2), (0.4, sea - 8.6, FLOOR + 1.2), 27, 0.40), "living": ((2.55, sea - 0.45, FLOOR + 1.6), (-1.3, sea - 5.6, FLOOR + 1.75), 17, 3.2),
               "rooms": ((3.4, sea - 20.5, FLOOR + 21.0), (-0.45, sea - 5.1, FLOOR), 40, 0.60), "rooms-east": ((12.0, sea - 8.4, FLOOR + 18.5), (0.1, sea - 5.0, FLOOR), 38, 0.60)}
    under = {"storage": ((5.6, 5.4, STORE + 1.6), (3.85, -0.3, STORE + 1.85), 22, 0.6), "storage-inside": ((1.62, -1.62, STORE + 1.55), (4.6, -1.55, STORE + 1.02), 15, 1.9)} if NEW else {}  # in the axes of the deck's front edge
    if view == "section":  # from the east, with the sea to the right; what is nearer than the slice is left out
        x, y0, z0, y1, z1 = new_cabin.SECTION
        wide, tall = y1 - y0, z1 - z0
        lens.type, lens.ortho_scale, lens.clip_start, scene.view_settings.exposure = "ORTHO", wide, 59.99, 0.55
        camera.location = CABIN(x + 60, (y0 + y1) / 2, (z0 + z1) / 2)
        camera.rotation_euler = Vector((*-CABIN.x[:2], 0)).to_track_quat("-Z", "Y").to_euler()
    elif view in new_cabin.PLANS:  # straight down, with the sea at the top
        x0, y0, x1, y1 = new_cabin.PLANS[view]
        wide, tall = x1 - x0, y1 - y0
        lens.type, lens.ortho_scale, scene.view_settings.exposure = "ORTHO", max(wide, tall), 0.65
        camera.location = CABIN((x0 + x1) / 2, (y0 + y1) / 2, FLOOR + 40)
        camera.rotation_euler = (0, 0, math.atan2(CABIN.x[1], CABIN.x[0]))
    elif view in lawn or view in indoors or view in under:
        place, spot = next((axes, spots[view]) for axes, spots in ((lambda *at: at, lawn), (CABIN, indoors), (EDGE, under)) if view in spots)
        eye, aim, lens.lens = Vector(place(*spot[0])), Vector(place(*spot[1])), spot[2]
        scene.view_settings.exposure = spot[3] if len(spot) > 3 else 0.40
        if "rooms" in show:
            wide, tall = 4, 3
        camera.location = eye
        camera.rotation_euler = (aim - eye).to_track_quat("-Z", "Y").to_euler()
    else:
        x, y, z, yaw, pitch, _ = site["cameras"][view[-4:]]
        camera.location, lens.lens = (x, y, z), site["focal_35mm"]
        camera.rotation_euler = (math.radians(90 + pitch), 0, math.radians(-yaw))
    scene.render.resolution_x, scene.render.resolution_y = args.width, round(args.width * tall / wide)
    return f"sun azimuth {azimuth:.0f} elevation {elevation:.0f}"


scene.render.engine = "CYCLES"
preferences = bpy.context.preferences.addons["cycles"].preferences
preferences.compute_device_type = "OPTIX"
preferences.get_devices()
for device in preferences.devices:
    device.use = device.type == "OPTIX"
scene.cycles.device, scene.cycles.samples, scene.cycles.use_denoising = "GPU", args.samples, True
scene.cycles.max_bounces, scene.cycles.transparent_max_bounces = 10, 40
scene.view_settings.view_transform, scene.view_settings.look = "Khronos PBR Neutral", "None"
scene.view_settings.gamma = 1.25
scene.render.use_persistent_data = True
for name, objects in PARTS.items():
    for obj in objects:
        obj["parts"] = f"{obj.get('parts', '')} {name}".strip()  # web_model.py picks the parts of the new cabin by this
if args.save:
    look(args.view.split(",")[0])
    bpy.ops.wm.save_as_mainfile(filepath=args.save, compress=True)
for view in args.view.split(","):
    light = look(view)
    scene.render.filepath = args.out.replace("VIEW", view)
    bpy.ops.render.render(write_still=True)
    print(f"SCENE ok {time.time() - started:.0f} s {args.variant} {view} {light}")
