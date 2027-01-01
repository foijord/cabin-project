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
import random
import sys
import time
from pathlib import Path

import bmesh
import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import digging  # noqa: E402
import new_cabin  # noqa: E402
import old_cabin  # noqa: E402
import outdoor  # noqa: E402
import new_site  # noqa: E402
import plant  # noqa: E402
import trees  # noqa: E402

args = argparse.ArgumentParser()
args.add_argument("--variant", choices=["existing", "cleared", "dig", "new"], default="existing", help="as it is, without the main cabin, dug out for the new one, or with the new one")
args.add_argument("--view", default="photo-0044", help="photo-NNNN for a camera in site.json, or terrace; for the new cabin also storage, storage-inside, tank-room, tank-inside, pipes, arrival, east-side, living, rooms, rooms-east, section, plan, plan-hems and plan-storage; several with commas, and VIEW in --out")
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


def stone(name="stone", shaded=True):
    """Gneiss. With `shaded` every stone gets its own tone; without, it looks like the rock in the ground."""
    m = Mat(name, rough=0.9)
    look, height = gneiss(m)
    if not shaded:
        return m.color(look).bump(height, 0.6, 0.06).mat
    shade = m.ramp(m.tree.nodes.new("ShaderNodeObjectInfo").outputs["Random"], (0.0, "#b9afa4"), (0.5, "#e0dad1"), (1.0, "#ffffff"))
    m.color(m.mix(1.0, look, shade, "MULTIPLY"))
    return m.bump(height, 0.6, 0.06).mat


def shore_stone():
    """Sea-worn stones in the wall along the beach, each its own colour."""
    m = Mat("shore stone", rough=0.8)
    kind = m.ramp(m.tree.nodes.new("ShaderNodeObjectInfo").outputs["Random"], (0.0, "#8d6650"), (0.18, "#a88f7c"), (0.4, "#8b867f"), (0.65, "#b3ada3"), (0.85, "#97918a"), (1.0, "#66635f"))
    m.color(m.mix(1.0, kind, m.ramp(m.noise(5, 9, 0.7), (0.3, "#9a9a9a"), (0.65, "#ffffff")), "MULTIPLY"))
    return m.bump(m.noise(9, 8, 0.65), 0.4, 0.02).mat


def slab_stone():
    """The dark split stones the steps are made of."""
    m = Mat("slab stone", rough=0.85)
    m.color(m.mix(1.0, m.ramp(m.noise(1.1, 8, 0.7), (0.3, "#43443f"), (0.55, "#5e5e58"), (0.75, "#7c7a72")), m.ramp(m.noise(30, 5, 0.7), (0.35, "#c0c0c0"), (0.6, "#ffffff")), "MULTIPLY"))
    return m.bump(m.noise(7, 9, 0.7), 0.5, 0.02).mat


def granite():
    """Cut blocks of light grey granite."""
    m = Mat("granite", rough=0.85)
    grain = m.noise(170, 3, 0.6)
    tone = m.ramp(m.tree.nodes.new("ShaderNodeObjectInfo").outputs["Random"], (0.0, "#8d8b87"), (1.0, "#a5a39d"))
    m.color(m.mix(1.0, m.mix(1.0, tone, m.ramp(m.noise(2.2, 7, 0.65), (0.3, "#d8d8d8"), (0.7, "#ffffff")), "MULTIPLY"), m.ramp(grain, (0.38, "#b4b4b4"), (0.55, "#ffffff")), "MULTIPLY"))
    return m.bump(grain, 0.2, 0.004).mat


def gravel():
    """Crushed stone, two or three centimetres across."""
    m = Mat("gravel", rough=0.95)
    place = m.tree.nodes.new("ShaderNodeNewGeometry").outputs["Position"]
    edge, cell = (m.node("ShaderNodeTexVoronoi", Scale=44) for _ in range(2))
    edge.feature = "DISTANCE_TO_EDGE"
    for tex in (edge, cell):
        m.link(place, tex.inputs["Vector"])
    split = m.tree.nodes.new("ShaderNodeSeparateColor")
    m.link(cell.outputs["Color"], split.inputs[0])
    height = m.fade(edge.outputs["Distance"], 0.0, 0.22)
    m.color(m.mix(1.0, m.ramp(split.outputs[0], (0.0, "#807e79"), (0.5, "#9c9992"), (1.0, "#b9b5ab")), m.ramp(height, (0.0, "#707070"), (1.0, "#ffffff")), "MULTIPLY"))
    return m.bump(height, 0.6, 0.012).mat


def cut_rock():
    """Newly broken rock, lighter than the weathered one, with half the drill holes down its sides. Brown soil where the attribute `soil` is 1."""
    m = Mat("cut rock", rough=0.92)
    place = m.tree.nodes.new("ShaderNodeNewGeometry")
    warp = m.node("ShaderNodeTexNoise", Scale=1.6, Detail=4)  # so that no crack runs quite straight
    m.link(place.outputs["Position"], warp.inputs["Vector"])
    bent = m.tree.nodes.new("ShaderNodeVectorMath")
    bent.operation = "MULTIPLY_ADD"
    m.link(warp.outputs["Color"], bent.inputs[0])
    bent.inputs[1].default_value = (0.55, 0.55, 0.55)
    m.link(place.outputs["Position"], bent.inputs[2])
    tone = m.ramp(m.noise(1.3, 11, 0.72, (1, 1, 2.2)), (0.28, "#8a8581"), (0.46, "#aaa39d"), (0.62, "#c1b8b1"), (0.78, "#d6cfc8"))
    tone = m.mix(m.math("MULTIPLY", m.fade(m.noise(0.8, 5, 0.6), 0.50, 0.68), 0.35), tone, (0.42, 0.29, 0.23, 1))  # reddish bands
    height, open_ = m.math("MULTIPLY", m.noise(4.2, 12, 0.76), 0.8), None
    for scale, wide, dark in ((1.1, 0.020, 0.16), (3.1, 0.014, 0.10)):  # faces that broke off, each at its own angle and in its own shade
        edge, block = (m.node("ShaderNodeTexVoronoi", Scale=scale) for _ in range(2))
        edge.feature = "DISTANCE_TO_EDGE"
        for tex in (edge, block):
            m.link(bent.outputs[0], tex.inputs["Vector"])
        split = m.tree.nodes.new("ShaderNodeSeparateColor")
        m.link(block.outputs["Color"], split.inputs[0])
        shade = m.ramp(split.outputs[0], (0.0, (1 - 2 * dark,) * 3), (1.0, (1.0, 1.0, 1.0)))
        tone = m.mix(1.0, tone, shade, "MULTIPLY")
        height = m.math("ADD", height, m.math("MULTIPLY", split.outputs[1], 0.5))
        crack = m.math("MULTIPLY", m.fade(edge.outputs["Distance"], wide, 0.0), m.fade(m.noise(0.9 * scale, 3), 0.48, 0.60))
        open_ = crack if open_ is None else m.math("MAXIMUM", open_, crack)
    split = m.tree.nodes.new("ShaderNodeSeparateXYZ")
    m.link(place.outputs["Normal"], split.inputs[0])
    steep = m.fade(m.math("ABSOLUTE", split.outputs["Z"]), 0.55, 0.35)
    hole = m.math("MULTIPLY", m.fade(m.math("PINGPONG", m.uv("X"), 0.35), 0.026, 0.0), m.math("MULTIPLY", steep, m.fade(m.noise(1.1, 3), 0.40, 0.52)))
    look = m.mix(m.math("MULTIPLY", open_, 0.55), tone, (0.10, 0.088, 0.076, 1))
    look = m.mix(m.math("MULTIPLY", hole, 0.45), look, (0.17, 0.15, 0.135, 1))
    earth_ = m.mix(m.fade(m.noise(21, 4, 0.6), 0.62, 0.68), m.ramp(m.noise(5, 9, 0.72), (0.3, "#443221"), (0.55, "#6b5238"), (0.75, "#8a7050")), (0.36, 0.33, 0.29, 1))
    ragged = m.math("ADD", m.attribute("soil"), m.math("MULTIPLY", m.math("SUBTRACT", m.noise(7, 5, 0.7), 0.5), 0.9))
    m.color(m.mix(m.fade(ragged, 0.42, 0.58), look, earth_))
    return m.bump(m.math("SUBTRACT", m.math("SUBTRACT", height, m.math("MULTIPLY", open_, 0.35)), m.math("MULTIPLY", hole, 0.7)), 0.8, 0.08).mat


def concrete():
    """Cast concrete: a little uneven in colour, with small pores."""
    m = Mat("concrete", rough=0.9)
    pores = m.noise(55, 6, 0.7)
    m.color(m.mix(1.0, m.ramp(m.noise(1.3, 8, 0.65), (0.3, "#8e8a82"), (0.7, "#aaa69e")), m.ramp(pores, (0.30, "#b9b9b9"), (0.42, "#ffffff")), "MULTIPLY"))
    return m.bump(pores, 0.15, 0.004).mat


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
    slab = m.mix(1.0, m.ramp(split.outputs[0], (0.0, "#56544f"), (0.5, "#6d6963"), (1.0, "#867d73")), m.ramp(m.noise(4, 9, 0.7), (0.3, "#b0b0b0"), (0.7, "#ffffff")), "MULTIPLY")
    m.color(m.mix(joint, (0.26, 0.235, 0.19, 1), slab))
    return m.bump(m.math("ADD", joint, m.math("MULTIPLY", m.noise(7, 8, 0.7), 0.4)), 0.5, 0.02).mat


def ground():
    m = Mat("ground", rough=0.92)
    rock, relief = gneiss(m)
    height = m.tree.nodes.new("ShaderNodeSeparateXYZ")
    m.link(m.tree.nodes.new("ShaderNodeNewGeometry").outputs["Position"], height.inputs[0])
    level = m.math("ADD", height.outputs["Z"], m.math("MULTIPLY", m.math("SUBTRACT", m.noise(1.2, 6), 0.5), 0.35))
    rock = m.mix(m.fade(level, 0.12, 0.34), (0.060, 0.054, 0.036, 1), rock)
    # where the sun seldom comes the rock is darker, with streaks down its sides
    streaks = m.ramp(m.noise(1.3, 9, 0.7, (1.0, 1.0, 0.25)), (0.3, "#6f7476"), (0.5, "#a3a8aa"), (0.7, "#c9cccb"))
    rock = m.mix(m.math("MULTIPLY", m.attribute("shaded"), 0.85), rock, m.mix(1.0, rock, streaks, "MULTIPLY"))
    heath = m.ramp(m.noise(1.7, 9, 0.72), (0.28, "#4d4c2b"), (0.45, "#6f7336"), (0.6, "#8c8746"), (0.75, "#a58d62"))
    heath = m.mix(m.math("MULTIPLY", m.attribute("wooded"), 0.85), heath, m.ramp(m.noise(1.4, 9, 0.72), (0.28, "#35331f"), (0.45, "#4f4d2b"), (0.6, "#66633a"), (0.75, "#7d6e4a")))
    lawn = m.ramp(m.noise(0.9, 8, 0.7), (0.3, "#71853a"), (0.7, "#9fb056"))
    road = m.mix(1.0, m.ramp(m.noise(9, 8, 0.8), (0.3, "#7d7974"), (0.7, "#aea89e")), m.ramp(m.noise(48, 5, 0.75), (0.36, "#8a8a8a"), (0.52, "#e2e2e2"), (0.68, "#ffffff")), "MULTIPLY")
    sand = m.ramp(m.noise(0.35, 6, 0.6), (0.36, "#3b3822"), (0.52, "#5b5438"), (0.68, "#80755b"))
    sand = m.mix(m.math("MULTIPLY", m.fade(m.noise(0.21, 6, 0.62), 0.50, 0.60), m.fade(m.noise(1.6, 6, 0.7), 0.38, 0.58)), sand, (0.075, 0.125, 0.016, 1))
    weed = m.math("MULTIPLY", m.fade(m.noise(1.3, 7, 0.68), 0.50, 0.56), m.fade(m.noise(0.16, 4, 0.6), 0.40, 0.52))
    sand = m.mix(weed, sand, m.ramp(m.noise(5, 4, 0.6), (0.35, "#26250e"), (0.65, "#5d5220")))
    sandy = m.attribute("sandy")
    sand = m.mix(m.math("MULTIPLY", m.fade(height.outputs["Z"], -1.5, -0.6), sandy), sand, m.ramp(m.noise(2.2, 8, 0.7), (0.3, (0.13, 0.105, 0.068)), (0.7, (0.24, 0.19, 0.125))))  # the bare sandy shallows
    sand = m.mix(m.math("MULTIPLY", m.fade(height.outputs["Z"], 0.02, 0.22), sandy), sand, m.ramp(m.noise(3.5, 8, 0.7), (0.3, (0.42, 0.31, 0.21)), (0.7, (0.60, 0.46, 0.33))))  # and the beach above the water
    ragged = m.math("MULTIPLY", m.math("SUBTRACT", m.noise(2.6, 9, 0.75), 0.5), 1.1)
    border = lambda name: m.fade(m.math("ADD", m.attribute(name), ragged), 0.42, 0.58)
    look = rock
    for name, what in (("green", heath), ("lawn", lawn), ("road", road), ("seabed", sand)):
        share = border(name)
        share.node.name = f"share of {name}"  # web_model.py finds it by this
        look = m.mix(share, look, what)
    m.color(look)
    return m.bump(m.math("MULTIPLY", relief, m.math("SUBTRACT", 1.0, m.math("MAXIMUM", m.attribute("seabed"), m.math("MULTIPLY", m.attribute("road"), 0.93)))), 0.7, 0.09).mat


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
    "old planks": boards("old planks", "#5f5d5b", "#8b8987", 20.0, gap=0.0),
    "slab": slab_stone(), "leaves": Mat("leaves", "#6d8440", 0.8).mat,
    "grey boards": boards("grey boards", "#676159", "#8d867c", 0.13),
    "weathered": boards("weathered", "#756657", "#a08d78", 0.15, gap=0.003),
    "black boards": boards("black boards", "#1d1a18", "#2e2a27", 0.17),
    "white boards": boards("white boards", "#cfcdc6", "#e6e4de", 0.18, "Y"),
    "red boards": boards("red boards", "#66302b", "#80443d", 0.16),
    "annex boards": boards("annex boards", "#24272c", "#34383e", 0.12),
    "deck": boards("deck", "#a29b90", "#cdc6bb", 0.125, "X", 0.006, 0.85),
    "terrace": boards("terrace", "#776d60", "#a79c8d", 0.125, "X", 0.005, 0.85),
    "tub": boards("tub", "#7b7066", "#988d82", 0.09, gap=0.004),
    "slats": boards("slats", "#79705f", "#a0967f", 0.10, "Y", 0.02),
    "felt": roofing("felt", "#6a6d71", "#85888b", 5.0, 1.0),
    "tiles": roofing("tiles", "#9b4038", "#b8594c", 0.30, 0.34),
    "shingle": roofing("shingle", "#5f5a58", "#807a76", 0.30, 0.16),
    "white": Mat("white", "#e9e9e6", 0.45).mat,
    "black": Mat("black", "#17181a", 0.55).mat, "groove": Mat("groove", "#8d8c88", 0.8).mat,
    "red trim": Mat("red trim", "#7e3a34", 0.5).mat, "red paint": Mat("red paint", "#733a34", 0.6).mat,
    "metal": Mat("metal", "#a9acae", 0.35).mat,
    "steel pans": Mat("steel pans", "#1d1f22", 0.36).mat, "steel trim": Mat("steel trim", "#1d1f22", 0.40).mat,
    "lid": Mat("lid", "#7f858c", 0.6).mat,
    "concrete": concrete(),
    "granite": granite(),
    "gravel": gravel(),
    "cut rock": cut_rock(),
    "curtain": Mat("curtain", "#c3cdd0", 0.9).mat,
    "glass": glass(),
    "rail": rail_glass(),
    "stone": stone(), "bedrock": stone("bedrock", False),
    "flags": flagstones(),
    "shore stone": shore_stone(),
}
for name, made in (new_cabin.materials(Mat, boards, rail_glass, srgb) | old_cabin.materials(Mat, boards, roofing)).items():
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

    def box(self, name, lo, hi, mat, start=(0, 0)):
        """`start` is where in the pattern of its material it begins, so that two planks need not look the same."""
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
            uvs += [(start[0] + u, start[1] + v) for u, v in ((0, 0), (wide, 0), (wide, tall), (0, tall))]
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

    def upright(self, name, ring, y0, y1, mat):
        """A flat piece with the outline `ring` of (x, z), from y0 to y1. Its grain runs along the first side."""
        ring = [np.asarray(p, float) for p in ring]
        u = unit(ring[1] - ring[0])
        high = [float((p - ring[0]) @ (-u[1], u[0])) for p in ring]
        low, wide, n = min(high), max(high) - min(high), len(ring)
        uvs = [(0.03 + 0.08 * (h - low) / wide, float((p - ring[0]) @ u)) for h, p in zip(high, ring)]  # within one board of the pattern
        faces = [tuple(range(n)), tuple(range(n, 2 * n))[::-1]] + [(k, n + k, n + (k + 1) % n, (k + 1) % n) for k in range(n)]
        return add_mesh(name, [self(x, y, z) for y in (y0, y1) for x, z in ring], faces, mat, uvs + uvs)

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


def extrude(name, ring, low, high, top, side, along=None, closed=False):
    """A flat platform with boards along `along`, and its edge. One that can be seen from below has to be `closed`, or web_model.py cannot tell which side is up."""
    ring = [np.asarray(p[:2], float) for p in ring]
    if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1])) < 0:
        ring = ring[::-1]
    u = unit(np.append(along if along is not None else ring[1] - ring[0], 0))[:2]
    across = np.array([-u[1], u[0]])
    add_mesh(name, [(*p, high) for p in ring], [tuple(range(len(ring)))], top, [(p @ across, p @ u) for p in ring])
    if closed:
        add_mesh(f"{name} underside", [(*p, low) for p in ring[::-1]], [tuple(range(len(ring)))], "black")
    run = 0.0
    for a, b in zip(ring, ring[1:] + ring[:1]):
        length = np.linalg.norm(b - a)
        add_mesh(f"{name} edge", [(*a, low), (*b, low), (*b, high), (*a, high)], [(0, 1, 2, 3)], side, [(run, low), (run + length, low), (run + length, high), (run, high)])
        run += length


def tube(name, points, r, mat, sides=14):
    """A round pipe with its middle along these points, mitred where it turns."""
    points = [np.asarray(p, float) for p in points]
    ways = [unit(b - a) for a, b in zip(points, points[1:])]
    side = unit(np.cross(ways[0], (0, 0, 1) if abs(ways[0][2]) < 0.9 else (1, 0, 0)))
    verts, faces, n = [], [], len(points)
    for k, p in enumerate(points):
        a, b = ways[max(k - 1, 0)], ways[min(k, n - 2)]
        plane, up = unit(a + b), np.cross(a, side)
        for i in range(sides):
            out = r * (math.cos(i * math.tau / sides) * side + math.sin(i * math.tau / sides) * up)
            verts.append(p + out - a * (out @ plane) / (a @ plane))
        side = unit(side - b * (side @ b))
    for k in range(n - 1):
        faces += [(k * sides + i, k * sides + (i + 1) % sides, (k + 1) * sides + (i + 1) % sides, (k + 1) * sides + i) for i in range(sides)]
    faces += [tuple(range(sides))[::-1], tuple(range((n - 1) * sides, n * sides))]
    return add_mesh(name, verts, faces, mat)


def inside(x, y, ring):
    hit = np.zeros(np.shape(x), bool)
    ring = [tuple(p[:2]) for p in ring]
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        with np.errstate(divide="ignore", invalid="ignore"):
            hit ^= ((y0 > y) != (y1 > y)) & (x < (x1 - x0) * (y - y0) / (y1 - y0) + x0)
    return hit


WAVE, ROW = 0.183, 0.35  # steel roofing pressed like pans: how wide a pan is, and how far it is from one row to the next. WAVE is in looks.ts too


def pans(f, name, ridge_z, y0, y1, eave):
    """Steel pans on the slope from the ridge at x = 0 down to `eave` (x, z). They are laid as they should be: whole rows from the eave up, every row with its lip over the one below.
    The waves are counted from the same place in the whole scene, because the page works out how each of them shines."""
    x, z = eave
    way, long = math.copysign(1, x), math.hypot(x, ridge_z - z)
    up, out = np.array([-x, ridge_z - z]) / long, np.array([way * (ridge_z - z), abs(x)]) / long  # along the slope and square to it, in x and z

    def at(far, lift, y):
        p = np.array([x, z]) + up * far + out * lift
        return f(p[0], y, p[1])

    first = float(f.o @ f.y)
    stops = [y0, *(k * WAVE / 4 - first for k in range(math.ceil((y0 + first) * 4 / WAVE), math.floor((y1 + first) * 4 / WAVE) + 1)), y1]
    wave, n = [0.036 * (0.5 + 0.5 * math.cos(math.tau * (y + first) / WAVE)) ** 1.7 for y in stops], len(stops)
    turned = lambda faces: faces if way > 0 else [face[::-1] for face in faces]
    for k in range(math.ceil((long + 0.03) / ROW)):
        low, high = k * ROW - 0.03, min((k + 1) * ROW - 0.01, long - 0.02)
        if high - low < 0.05:
            continue
        lip = 0.018, 0.018 * (1 - (high - low) / ROW)
        add_mesh(f"{name} pans", [at(far, lift + h, y) for far, lift in zip((low, high), lip) for h, y in zip(wave, stops)], turned([(i, i + 1, n + i + 1, n + i) for i in range(n - 1)]), "steel pans", smooth=True)
        add_mesh(f"{name} pan lips", [at(low, lift + h, y) for lift in (lip[0], -0.012) for h, y in zip(wave, stops)], turned([(i + 1, i, n + i, n + i + 1) for i in range(n - 1)]), "steel pans")


def steel_trim(f, name, ridge_z, y0, y1, eaves, down):
    """What belongs to a roof of steel pans: caps along the ridge, flashings over the boards at the gables, gutters, and on a large roof a rail that holds the snow. `ridge_z` and the eaves are the surface the pans lie on.
    `down` are the pipes from the gutters as (way, y, x of the pipe along the wall, z of its foot)."""
    mat = "steel trim"
    for k in range(math.ceil((y1 - y0) / 0.40)):  # each cap reaches a little over the next
        a, b = y0 - 0.02 + k * 0.40, min(y0 + 0.01 + (k + 1) * 0.40, y1 + 0.02)
        tube(f"{name} ridge cap", [f(0, a, ridge_z + 0.052), f(0, b, ridge_z + 0.044)], 0.078, mat, 18)
    for x, z in eaves:
        way, long, fall = math.copysign(1, x), math.hypot(x, ridge_z - z), (ridge_z - z) / abs(x)
        up, out = np.array([-x, ridge_z - z]) / long, np.array([way * (ridge_z - z), abs(x)]) / long
        edge = x + way * 0.02
        for y, turn in ((y0, -1), (y1, 1)):  # over the boards at the gable, with a fold down their outer face
            for lift, tall, a, b in ((0.104, 0.012, y - turn * 0.10, y + turn * 0.065), (0.036, 0.080, y + turn * 0.057, y + turn * 0.065)):
                foot = z + lift - 0.02 * fall
                f.upright(f"{name} flashing", [(edge, foot), (0, ridge_z + lift), (0, ridge_z + lift + tall), (edge, foot + tall)], *sorted((a, b)), mat)
        gx, gz, r = x + way * 0.075, z + 0.018, 0.062  # a half-round gutter under the lip of the first row
        ring = [(gx - q * math.cos(a), gz - q * math.sin(a)) for q, arc in ((r, range(11)), (r - 0.005, range(10, -1, -1))) for a in (math.pi * k / 10 for k in arc)]
        ends, m = (y0 + 0.02, y1 - 0.02), len(ring)
        add_mesh(f"{name} gutter", [f(px, y, pz) for y in ends for px, pz in ring], [(k, (k + 1) % m, m + (k + 1) % m, m + k) for k in range(m)], mat)
        for y in ends:
            add_mesh(f"{name} gutter end", [f(px, y + s * 0.003, pz) for s in (-1, 1) for px, pz in ring[:11]], [tuple(range(11)), tuple(range(11, 22))[::-1], *((k, k + 1, k + 12, k + 11) for k in range(10)), (10, 0, 11, 21)], mat)
        if long > 3:  # a small roof throws its snow where nobody stands
            spot = lambda far, lift: np.array([x, z]) + up * far + out * lift
            for lift in (0.11, 0.18):
                p = spot(0.52, lift)
                tube(f"{name} snow rail", [f(p[0], y0 + 0.25, p[1]), f(p[0], y1 - 0.25, p[1])], 0.014, mat, 10)
            for y in np.arange(y0 + 0.45, y1 - 0.3, 1.1):
                p, q = spot(0.52, 0.02), spot(0.52, 0.20)
                f.beam(f"{name} snow bracket", (p[0], y, p[1]), (q[0], y, q[1]), 0.012, 0.03, mat)
    for way, y, wall, foot in down:
        x, z = next(q for q in eaves if q[0] * way > 0)
        x += way * 0.075
        tube(f"{name} downpipe", [f(x, y, z - 0.04), f(x, y, z - 0.13), f(wall, y, z - 0.15 - 0.6 * abs(x - wall)), f(wall, y, foot + 0.12), f(wall + way * 0.09, y, foot + 0.04)], 0.038, mat, 12)


def gable(f, name, ridge_z, ridge_y, left, right, roof, trim, thick=0.10, board=0.24, under=None, walls=None, steel=None):
    """left/right: (x, z) of the eaves; ridge at x=0 from ridge_y[0] to ridge_y[1]. The boards along the gables meet in a mitre, a strip covers the ridge, and `under` is what the overhang is lined with: all of the roof, or only what reaches out over `walls`, given as half their width and y from and to.
    With `steel`, a list of downpipes as steel_trim() takes them, steel pans lie on top of it."""
    y0, y1 = ridge_y
    for x, z in (left, right):
        way = 1 if x > 0 else -1
        tilt = math.hypot(x, ridge_z - z) / abs(x)  # how much further it is straight up through something than square through it
        turned = lambda q: q if x > 0 else [q[1], q[0], q[3], q[2]]
        flat = lambda x_, lift: turned([(x_, y0, ridge_z + lift - (ridge_z - z) * x_ / x), (x_, y1, ridge_z + lift - (ridge_z - z) * x_ / x), (0, y1, ridge_z + lift), (0, y0, ridge_z + lift)])
        f.slab(f"{name} roof", flat(x, 0), thick, roof)
        if steel is None:
            f.slab(f"{name} ridge", flat(0.17 * way, (thick / 2 + 0.006) * tilt), 0.012, roof)
        else:
            pans(f, name, ridge_z + thick / 2 * tilt, y0, y1, (x, z + thick / 2 * tilt))
        if under:
            low, edge = ridge_z - (thick / 2 + 0.008) * tilt, x - 0.01 * way
            at = lambda x_: low - (ridge_z - z) * x_ / x
            half, a, b = walls or (0, y0, y0)
            for x0, x1, a0, a1 in ((half * way, edge, y0, y1), (0, half * way, y0, a), (0, half * way, b, y1)):
                if abs(x1 - x0) > 0.02 and a1 - a0 > 0.02:
                    f.slab(f"{name} soffit", turned([(x1, a0, at(x1)), (x1, a1, at(x1)), (x0, a1, at(x0)), (x0, a0, at(x0))]), 0.014, under)
        for y, trim_ in zip((y0, y1), trim if isinstance(trim, tuple) else (trim, trim)):
            middle = y + (0.03 if y == y1 else -0.03)
            low, square = -0.6 * board, np.array([way * (ridge_z - z), abs(x)]) / math.hypot(x, ridge_z - z) * board  # square to the slope
            f.upright(f"{name} barge", [(x, z + low), (0, ridge_z + low), (0, ridge_z + low + board * tilt), (x + square[0], z + low + square[1])], middle - 0.025, middle + 0.025, trim_)
    if steel is not None:
        top = thick / 2 * tilt
        steel_trim(f, name, ridge_z + top, y0, y1, [(x, z + top) for x, z in (left, right)], steel)


# ---------- buildings ----------
DECK, FLOOR = old_cabin.DECK, site["floor"]
CABIN = Frame(P["MN"], P["MNE"] - P["MNW"])
# The new cabin. Zoning plan 201108: ridge at most 5.0 m and eaves 3.5 m above the ground, 22-36 degrees.
NEW, DIG = args.variant == "new", args.variant == "dig"
CLEARED = NEW or DIG  # what is in the way for the new cabin is gone
if NEW:
    P.update(new_site.corners())
EDGE = Frame(P["T3"], P["T2"] - P["T3"])  # x along the front of the deck, y out over the lawn
NEW_WIDE, NEW_LONG = new_cabin.OUT, new_cabin.LONG + 2 * new_cabin.WALL  # half the width, the length, both outside the walls: 75 m2 inside
if NEW:
    DECK, FLOOR, STORE = (new_site.FLOOR + z for z in (new_site.DECK, 0, new_site.STORE))  # STORE is the floor of the storage under the deck
CABIN_LENGTH = -CABIN.local(P["MSW"])[1]
SEA = CABIN.local(P["FNE"])[1] - new_cabin.WALL  # where t is 0 in new_cabin.json: a point (x, t) there is (x, SEA - t) in CABIN
PAVING = [(x0, SEA - t1, x1, SEA - t0) for x0, t0, x1, t1 in new_cabin.PLAN["paving"]]  # by the west door, where the porch is today, and by the front door; in CABIN
PATH = [(x, SEA - t) for x, t in new_site.ARRIVAL["run"]]  # from the front door to the yard behind, in CABIN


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
    return added(new_cabin.Cabin(CABIN, CABIN.local(P["FNE"])[1] - new_cabin.WALL, FLOOR, (add_mesh, gable, tube), cut).build)


def storage(ajar, cut=None):
    """The room under the deck, with its doors open or shut."""
    return added(new_cabin.Storage(EDGE, 0.0, STORE, (add_mesh, gable, tube), cut).build, ajar)


def yard_paving():
    """The paving in front of the storage and by the door of the tank room, as x0, t0, x1, t1 like the rooms."""
    x0, t0, x1, _ = new_site.STORAGE
    return (x0 + 0.2, t0 - 1.35, x1, t0), (x1, t0 - 1.35, new_site.YARD[0] - 0.03, new_site.YARD[1] + 0.05)


def storage_yard():
    """Paving by the doors under the deck, and slats beside the storage."""
    for x0, t0, x1, t1 in yard_paving():
        CABIN.box("paving", (x0, SEA - t1, 0.9), (x1, SEA - t0, STORE - 0.05), "flags")
    a, b = (EDGE(x, -new_cabin.STORAGE["walls"][1], 0)[:2] for x in (0.02, new_cabin.STORAGE["walls"][0]))
    length = np.linalg.norm(b - a)
    add_mesh("skirt", [(*a, 1.2), (*b, 1.2), (*b, DECK - 0.2), (*a, DECK - 0.2)], [(0, 1, 2, 3)], "slats", [(0, 1.2), (length, 1.2), (length, DECK - 0.2), (0, DECK - 0.2)])


# crushed stone beside the path and the steps, between them and the wall, as x0, t0, x1, t1. Along the cabin it goes in under the boards, which stand out over the foundation
WALK_BEDS = (new_site.CABIN[2] - 0.20, new_site.CABIN[1], new_site.WALK_BOX[0], new_site.WALK_BOX[3]), (new_site.STORAGE[2], new_site.WALK_BOX[1], new_site.WALK_BOX[0], new_site.CABIN[1])


def garden_walk():
    """The path along the east side, the steps from it down to the yard, and their handrail. What a step is made of reaches in under the one above."""
    (x0, _, x1, start), steps, plan = new_site.WALK_BOX, new_site.STEPS, new_cabin.PLAN["walk"]
    line = [(start + 0.05, new_site.PAVING), (plan["landing"][0], plan["level"]), (steps[0][0] + 0.30, plan["level"])]
    corners = [on_site(x, t, FLOOR + z - down) for t, z in line for x, down in ((x0, 0), (x1, 0), (x1, 0.16), (x0, 0.16))]
    add_mesh("walk", corners, [(0, 1, 2, 3), (11, 10, 9, 8)] + [(4 * i + a, 4 * i + 4 + a, 4 * i + 4 + b, 4 * i + b) for i in range(2) for a, b in ((0, 1), (1, 2), (2, 3), (3, 0))], "flags")
    uneven = np.random.default_rng(11)
    for u0, v0, u1, v1 in WALK_BEDS:  # a surface of its own: the ground is too coarse so close by
        x, t = np.meshgrid(np.linspace(u0, u1, 13), np.linspace(v0, v1, round((v1 - v0) / 0.06) + 1))
        z = FLOOR + new_site.grade(np.minimum(x, x0 - 0.01), np.minimum(t, start - 0.01)) + 0.02 + uneven.normal(0, 0.003, x.shape)  # right up to the path, without a groove beside it
        n, k = x.shape
        add_mesh("walk bed", [on_site(*p) for p in zip(x.ravel(), t.ravel(), z.ravel())], [(i * k + j, (i + 1) * k + j, (i + 1) * k + j + 1, i * k + j + 1) for i in range(n - 1) for j in range(k - 1)], "gravel", smooth=True)  # facing up
    for t, z in steps:
        top = [on_site(x, v, FLOOR + z) + uneven.normal(0, 0.003, 3) for x, v in ((x0, t), (x1, t), (x1, t + 0.35), (x0, t + 0.35))]
        block = add_mesh("walk step", [p - (0, 0, new_site.STEP + 0.03) for p in top] + top, [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "granite", smooth=True)
        edge = block.modifiers.new("worn", "BEVEL")
        edge.width, edge.segments, edge.harden_normals = 0.010, 2, True
    x, (first, high), (last, low), up = x0 + 0.06, steps[0], steps[-1], plan["rail"]
    tube("walk rail", [on_site(x, t, FLOOR + z + up) for t, z in ((first + 0.28, high - 0.10), (first + 0.24, high), (first, high), (last, low), (last - 0.20, low - 0.07), (last - 0.24, low - 0.17))], 0.021, "black")
    for t, z in (steps[0], steps[len(steps) // 2], steps[-1]):
        tube("walk rail", [on_site(x, t + 0.06, FLOOR + z - 0.02), on_site(x, t + 0.06, FLOOR + z + up + 0.06 * new_site.STEP / plan["tread"])], 0.019, "black")


def yard_stones():
    """The stones that hold the ground beside the steps and round the yard of the tank room, and a few bushes towards the rock. Returns the bushes."""
    (x0, foot, x1, _), wall, laid = new_site.WALK_BOX, new_site.STORAGE[2], []
    level = new_site.grade
    for low, high, tries in ((0.24, 0.30, 5000), (0.15, 0.21, 9000), (0.09, 0.13, 12000)):  # the big ones first, then what fits between them
        size = rng.uniform(low, high, tries)
        x, t = np.where(rng.uniform(size=tries) < 0.6, rng.uniform(wall, x0, tries), rng.uniform(x1, x1 + 1.0, tries)), rng.uniform(foot - 1.7, 0.9, tries)
        steep = np.hypot(level(x + 0.12, t) - level(x - 0.12, t), level(x, t + 0.12) - level(x, t - 0.12)) / 0.24
        beside = np.where(x < x0, (x - wall > 0.9 * size) & (x0 - x > size) & (t - foot > size) & (t < -1.4), x - x1 > size * np.where(t < foot, 0.8, 1.0))
        high = level(x, t) + 0.10 * size
        for i in np.flatnonzero(beside & (steep > 0.65)):
            spot = on_site(x[i], t[i], FLOOR + high[i])
            if all(np.linalg.norm(spot - other) > (0.80 if x[i] < x0 else 0.88) * (size[i] + r) for other, r in laid):
                laid.append((spot, size[i]))
                boulder(*spot, size[i], (1.05, 1.0, rng.uniform(0.75, 0.9)), cuts=9, depth=(0.64, 0.92), mat="shore stone", lying=True)
    return [("bush", *(float(v) for v in on_site(x, t, FLOOR + float(level(x, t)))), scale, 9100 + k) for k, (x, t, scale) in enumerate(((x1 + 0.95, 0.35, 0.34), (x1 + 1.05, -0.55, 0.40), (x1 + 0.90, -1.35, 0.32), (wall + 0.32, -1.65, 0.24)))]


def pipework():
    """The pipes in the ground, for the view that looks through it. They are drawn thicker than they are."""
    for kind, thick, run in new_site.pipe_lines():
        tube(kind, [on_site(x, t, FLOOR + z) for x, t, z in run], thick, kind)
    k0, h0, k1, h1 = new_site.TANK
    CABIN.box("tank seen through", (k0, SEA - h1, STORE + 0.02), (k1, SEA - h0, STORE + new_cabin.STORAGE["room"]["high"]), "tank")


def deck_body():
    """The boards and rails of the deck as one closed piece, so that it is solid where it is cut."""
    ring = [p[:2] for p in terrace_ring()]
    n = len(ring)
    add_mesh("deck body", [(*p, z) for z in (DECK - new_cabin.PLAN["deck"]["thick"] + new_cabin.STORAGE["roof"], DECK - 0.004) for p in ring],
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
    gable(f, "boathouse", ridge, ys, (-e, eave), (e, eave), "shingle", "white", board=0.2, under="white boards")
    for x in (-e, e):
        f.beam("boathouse fascia", (x, ys[0], eave - 0.12), (x, ys[1], eave - 0.12), 0.04, 0.16, "white")
    wide = abs(f.local(P["BBN"])[0])
    front, back = f.local(P["BBN"])[1], f.local(P["BBE"])[1]
    base = P["BBE"][2]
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
        f.window(side, min(a, a + step * 0.55), max(a, a + step * 0.55), base + 1.10, base + 1.60, math.copysign(wide, east))
    rear, out = back, 1 if back > front else -1  # the white door in the gable towards the garden
    d0, d1 = sorted((math.copysign(wide - 0.30, east), math.copysign(wide - 1.20, east)))
    for x0, x1, z1, deep in ((d0, d1, 1.86, 0.03), (d0 + 0.07, d1 - 0.07, 1.79, 0.05)):
        y0, y1 = sorted((rear, rear + out * deep))
        f.box("boathouse back door", (x0, y0, base + 0.02), (x1, y1, base + z1), "white")
    f.box("boathouse handle", (math.copysign(wide - 1.06, east) - 0.02, *sorted((rear + out * 0.05, rear + out * 0.09))[:1], base + 0.95), (math.copysign(wide - 1.06, east) + 0.02, max(rear + out * 0.05, rear + out * 0.09), base + 1.07), "black")
    sill = 1 if front > back else -1
    lo, hi = sorted((front, front + sill * 0.75))
    f.box("boathouse sill", (-wide, lo, base - 0.16), (wide, hi, base - 0.04), "deck")


ANNEX = Frame(P["AEA"], P["ANE"] - P["AEA"])  # x north from the ridge, y west along it
ANNEX_WALLS = (-1.96, 0.66, 1.96, 7.45)  # south, the front of the toilet room and of the posts of the porch, north, and the back; the second and the last in from the edge of the roof


def annex():
    """Red with white trim, as it was painted between July and October 2024. Under the overhang of the roof a room with the toilet takes the south half, and the porch the other. The west side is a
    guess."""
    f = ANNEX
    sign = 1 if f.local((-21.32, 14.36))[1] > 0 else -1

    def box(name, x0, d0, x1, d1, z0, z1, mat):  # d is in from the edge of the roof on the east side
        y0, y1 = sorted((sign * d0, sign * d1))
        f.box(name, (x0, y0, z0), (x1, y1, z1), mat)

    e, eave, ridge = f.local(P["ANE"])[0], P["ANE"][2], P["AEA"][2]
    gable(f, "annex", ridge, sorted((0, sign * 7.75)), (-e, eave), (e, eave), "shingle", "white", under="white boards")
    slope = (ridge - eave) / e
    under = lambda x: ridge - slope * abs(x) - 0.066  # the lining under the roof, without a slit: through one the bake can look into a closed room and paint its walls from inside
    for side in (-1, 1):
        f.beam("annex fascia", (side * (e - 0.03), 0, eave - 0.20), (side * (e - 0.03), sign * 7.75, eave - 0.20), 0.03, 0.17, "white")
    south, edge, north, back = ANNEX_WALLS
    front = 2.35  # the wall behind the porch
    room = -0.20  # the wall between the toilet room and the porch
    foot, porch, deck = P["AWB"][2], new_site.ANNEX_FLOOR, P["DE"][2]
    outline = [(north, front), (north, back), (south, back), (south, edge), (room, edge), (room, front)]
    for (x0, d0), (x1, d1) in zip(outline, outline[1:] + outline[:1]):  # from the left end to the right one as you see the wall from outside
        ring = [(x0, sign * d0, foot), (x1, sign * d1, foot), (x1, sign * d1, under(x1)), *([(0, sign * d0, under(0))] if x0 * x1 < 0 else []), (x0, sign * d0, under(x0))]
        f.panel("annex wall" if x0 == x1 else "annex gable", ring[::sign], "red boards")
    for x0, x1 in ((south - 0.015, south + 0.10), (room - 0.10, room + 0.015)):
        box("annex corner", x0, edge - 0.015, x1, edge + 0.10, deck, under(max(abs(x0), abs(x1))) - 0.02, "red paint")
    box("annex floor", south, front, north, back, foot - 0.02, foot + 0.02, "black")
    # the porch: two posts, and a rail of three boards with a cap towards the water and beside the toilet room, open towards the deck in between
    box("annex porch floor", room, edge, north, front, porch - 0.26, porch - 0.025, "red boards")
    box("annex porch boards", room, edge - 0.02, north, front, porch - 0.025, porch, "weathered")
    posts = (0.11, north - 0.06)
    for x in posts:
        box("annex post", x - 0.05, 0.67, x + 0.05, 0.77, porch, under(x), "red paint")
    box("annex post", north - 0.08, 1.47, north - 0.01, 1.54, porch, porch + 0.89, "red paint")
    for z in (0.16, 0.41, 0.66):
        box("annex rail", north - 0.01, 0.67, north + 0.015, front, porch + z, porch + z + 0.14, "red paint")
        box("annex rail", room, 0.645, posts[0] + 0.05, 0.67, porch + z, porch + z + 0.14, "red paint")
    box("annex rail cap", north - 0.10, 0.77, north + 0.03, front, porch + 0.89, porch + 0.93, "red paint")
    box("annex rail cap", room, 0.63, posts[0] - 0.05, 0.75, porch + 0.89, porch + 0.93, "red paint")
    box("annex beam", room, edge, north + 0.18, 0.78, under(north) - 0.02, under(north) + 0.14, "red paint")
    # the toilet room: a white plank door on the deck, and a window over it under the slope of the roof
    flat = lambda name, ring, d0, d1, mat: f.upright(name, ring, *sorted((sign * d0, sign * d1)), mat)
    box("annex door trim", -1.55, edge - 0.03, -0.56, edge, deck + 0.01, deck + 2.08, "white")
    box("annex door trim", -1.58, edge - 0.05, -0.53, edge, deck + 2.08, deck + 2.16, "white")
    def planks(x0, x1, d, z0, z1, n, deep=0.015):
        """Upright boards side by side with a groove between them, `deep` thick in front of a darker ground."""
        box("annex door", x0, d - deep * 0.4, x1, d, z0, z1, "groove")
        for k in range(n):
            a, b = (x0 + (x1 - x0) * (k + q) / n for q in (0, 1))
            box("annex door", a + 0.002 * (k > 0), d - deep, b - 0.002 * (k < n - 1), d - deep * 0.3, z0, z1, "white")

    planks(-1.43, -0.68, edge - 0.03, deck + 0.08, deck + 2.04, 7)
    box("annex handle", -0.86, edge - 0.09, -0.74, edge - 0.045, deck + 1.08, deck + 1.11, "metal")
    box("annex handle", -0.775, edge - 0.055, -0.745, edge - 0.045, deck + 1.00, deck + 1.03, "metal")
    sill, x0, x1 = deck + 2.34, -1.56, -0.34
    for name, inside, out, mat in (("annex window trim", 0, 0.03, "white"), ("annex glass", 0.075, 0.036, "glass")):
        flat(name, [(x0 + inside, sill + inside), (x1 - inside, sill + inside), (x1 - inside, under(x1 - inside) - 0.04 - inside), (x0 + inside, under(x0 + inside) - 0.04 - inside)], edge - out, edge, mat)
    # two glass doors on the porch, and the lamp beside them
    box("annex lamp", 1.82, front - 0.07, 1.92, front, porch + 1.42, porch + 1.61, "white")
    low, top = porch + 0.10, porch + 2.05
    box("annex door trim", 0.36, front - 0.03, 1.78, front, low - 0.06, top + 0.08, "white")
    for x0, x1 in ((0.44, 1.06), (1.08, 1.70)):
        box("annex glass", x0 + 0.09, front - 0.045, x1 - 0.09, front - 0.035, low + 0.52, top - 0.09, "glass")
        for u0, u1, z0, z1 in ((x0, x0 + 0.09, low, top), (x1 - 0.09, x1, low, top), (x0 + 0.09, x1 - 0.09, top - 0.09, top), (x0 + 0.09, x1 - 0.09, low, low + 0.09), (x0 + 0.09, x1 - 0.09, low + 0.45, low + 0.52)):
            box("annex sash", u0, front - 0.06, u1, front - 0.03, z0, z1, "white")
        planks(x0 + 0.09, x1 - 0.09, front - 0.03, low + 0.09, low + 0.45, 5)
    # the window towards the water: two casements, each with a vent on top
    a, b = (abs(f.local(P[n])[1]) for n in ("AW1", "AW3"))
    middle, vent = (a + b) / 2, P["AW1"][2] + 1.03
    for w0, w1 in ((a, middle - 0.05), (middle + 0.05, b)):
        ends = sorted((sign * w0, sign * w1))
        f.window("x+", *ends, P["AW1"][2], vent - 0.03, north, "white", bar=0.05)
        f.window("x+", *ends, vent + 0.03, P["AW2"][2], north, "white", bar=0.05)
    for d in (1.1, 2.75, 4.8, 7.0):
        for x in (south + 0.25, north - 0.22):
            box("annex pier", x - 0.17, d - 0.17, x + 0.17, d + 0.17, 1.6, foot, "concrete")


def railing(points, low, high, glass="rail"):
    for a, b in zip(points, points[1:]):
        a, b = np.asarray(a[:2], float), np.asarray(b[:2], float)
        f = Frame(a, b - a)
        length = float(np.linalg.norm(b - a))
        panes = max(1, round(length / 1.25))
        for i in range(panes):
            f.box("glass", (length * i / panes + 0.02, -0.006, low), (length * (i + 1) / panes - 0.02, 0.006, high), glass)
        f.box("rail", (0, -0.02, high), (length, 0.02, high + 0.03), "metal")


def on_site(x, t, z=0.0):
    """A point given as in new_cabin.json, with z above the sea."""
    return CABIN(x, SEA - t, z)


def terrace_ring():
    if NEW:
        return [on_site(*p) for p in new_site.DECK_RING]
    return [CABIN(*p, 0) for p in ((old_cabin.EAST, old_cabin.FRONT), *old_cabin.TERRACE, *old_cabin.ROCK_SIDE, (-6.05, old_cabin.FRONT))]


def new_deck():
    """What stands round the new deck: posts, railing, the stair to the garden and the paving."""
    for _, x, t in new_cabin.PLAN["deck"]["posts"]:
        a = on_site(x, t)
        Frame(a, CABIN.x).box("terrace post", (-0.049, -0.049, FLOOR + float(new_site.grade(x, t)) - 0.2), (0.049, 0.049, DECK - 0.2), "weathered")
    for line in new_site.rails():
        line = [on_site(*p) for p in line]
        for a, b in zip(line, line[1:]):
            Frame(a, b - a).box("terrace cap", (0, -0.07, DECK), (float(np.linalg.norm((b - a)[:2])), 0.07, DECK + 0.05), "white")
        railing(line, DECK + 0.08, DECK + new_cabin.RAIL - 0.03)
    middle, _, out, risers, rise, _ = new_site.stair()
    foot = on_site(*middle)
    away = on_site(*(middle + out)) - foot
    f, half = Frame(foot, (away[1], -away[0])), new_cabin.PLAN["deck"]["stair"]["width"] / 2  # y is out from the deck
    for x in (-half + 0.03, half - 0.03):
        f.beam("stair side", (x, 0, DECK - 0.30), (x, 0.28 * (risers - 1), DECK - 0.30 - rise * (risers - 1)), 0.05, 0.24, "weathered")
    for i in range(1, risers):
        f.box("stair", (-half + 0.056, 0.28 * (i - 1), DECK - rise * i - 0.05), (half - 0.056, 0.28 * i, DECK - rise * i), "terrace")
    for x0, y0, x1, y1 in PAVING:
        CABIN.box("paving", (x0, y0, FLOOR - 0.6), (x1, y1, FLOOR + new_site.PAVING), "flags")
    f = Frame(CABIN.o, CABIN.x)
    f.o[2] = DECK - old_cabin.DECK  # what stands on today's terrace, on the boards of this one
    old_cabin.OldCabin(f, add_mesh, tube).garden_set((-5.0, 0.45))


def outdoors():
    if NEW:  # the old deck comes with the old cabin
        extrude("terrace", terrace_ring(), DECK - 0.26, DECK, "terrace", "weathered", along=CABIN.x[:2])
        new_deck()
    if not CLEARED:
        tub_stair()


def outdoor_place():
    """The roofed place by the annex, the deck round it, and the stairs up to it from the deck of the cabin. Where the hot tub stands today."""
    up, plan, step = FLOOR + new_site.UP, new_site.PLACE, new_site.CLIMB_STEP
    extrude("place deck", [on_site(*p) for p in new_site.PLACE_DECK], up - 0.45, up, "terrace", "slats", along=CABIN.x[:2], closed=True)
    outdoor.Outdoor(CABIN, SEA, up, (add_mesh, gable, tube)).build()
    line = [on_site(*p) for p in plan["rails"]]
    for a, b in zip(line, line[1:]):
        Frame(a, b - a).box("place cap", (0, -0.07, up), (float(np.linalg.norm((b - a)[:2])), 0.07, up + 0.05), "white")
    railing(line, up + 0.08, up + new_cabin.RAIL - 0.03)
    # the plant boxes along the edge towards the water, as today
    corner, far = (on_site(*plan["boxes"][k]) for k in (0, -1))
    chance = random.Random(8)
    for n, spot in enumerate(plan["boxes"]):
        edge = Frame(on_site(*spot), far - corner)
        edge.box("plant box", (-0.40, -0.17, up), (0.40, 0.17, up + 0.32), "black")
        for k in range(4):
            bloom = bpy.data.objects.new("box flowers", plant.flowers(((0.72, 0.17, 0.02), (0.55, 0.28, 0.02)) if (k + n) % 2 else ((0.42, 0.06, 0.20), (0.60, 0.42, 0.05)), chance))
            bloom.location = edge(-0.28 + 0.187 * k, 0, up + 0.31)
            scene.collection.objects.link(bloom)
    # the stairs, with closed steps, and a handrail on the side where it is steep
    climb, tread = new_site.CLIMB, new_site.CLIMB_TREAD
    t0, t1, foot = climb["from"], climb["to"], climb["foot"]
    for k in range(1, climb["risers"] + 1):
        x, z = foot - tread * (k - 1), DECK + step * k
        if k < climb["risers"]:
            CABIN.box("place step", (x - tread - 0.01, SEA - t1 + 0.03, z - 0.045), (x + 0.025, SEA - t0 - 0.03, z), "terrace", (0.3 * k, 0))
        CABIN.box("place riser", (x - 0.03, SEA - t1 + 0.03, z - step), (x - 0.005, SEA - t0 - 0.03, z - 0.045), "weathered", (0.7 * k, 0))
    for t in (t0 + 0.005, t1 - 0.005):
        ring = [(foot + 0.02, DECK - 0.02), (foot + 0.02, DECK + step + 0.03), (climb["top"], up + 0.03), (climb["top"], up - 0.34)]
        CABIN.upright("place stringer", ring[::-1], SEA - t - 0.025, SEA - t + 0.025, "weathered")
    at = lambda x, lift: CABIN(x, SEA - t0 + 0.035, DECK + step * (1 + (foot - x) / tread) + lift)
    low, high = foot - 0.02, climb["top"] + 0.10
    tube("place handrail", [at(low + 0.20, climb["rail"] - 0.12), at(low + 0.16, climb["rail"] - 0.02), at(low, climb["rail"]), at(high, climb["rail"])], 0.021, "black")
    for x in (low - 0.02, (low + high) / 2, high + 0.02):
        tube("place handrail", [at(x, -0.22), at(x, climb["rail"])], 0.017, "black")


def hot_tub():
    """The decks by the annex."""
    low, high = P["DE"][2], P["DU"][2]
    extrude("lower deck", site["lower_deck"], low - 0.55, low, "terrace", "slats", (P["DW"] - P["DE"])[:2], True)
    extrude("upper deck", site["upper_deck"], high - 0.5, high, "terrace", "slats", (P["DW"] - P["DE"])[:2], True)
    extrude("deck step", site["deck_step"], low, (low + high) / 2, "terrace", "weathered", (np.array(site["deck_step"][2]) - site["deck_step"][1]), True)
    a, b, c, _ = (np.array(p) for p in site["hot_tub"])
    tub = Frame(a, b - a)
    size, depth = float(np.linalg.norm(b - a)), tub.local(c)[1]
    lo, hi = sorted((0, depth))
    for name, x0, y0, x1, y1, z0, z1, r, mat in (("hot tub", 0.03, lo + 0.03, size - 0.03, hi - 0.03, 0, 0.82, 0.22, "tub"), ("hot tub rim", 0.0, lo, size, hi, 0.80, 0.84, 0.24, "black"),
                                                 ("hot tub lid", -0.03, lo - 0.03, size + 0.03, (lo + hi) / 2 - 0.008, 0.84, 0.95, 0.25, "lid"), ("hot tub lid", -0.03, (lo + hi) / 2 + 0.008, size + 0.03, hi + 0.03, 0.84, 0.95, 0.25, "lid")):
        ring, run = [], 0.0
        for x, y, turn in ((x1, y1, 0), (x0, y1, 1), (x0, y0, 2), (x1, y0, 3)):
            round_ = 0.0 if name == "hot tub lid" and abs(y - (lo + hi) / 2) < 0.01 else r  # square where the two halves of the lid meet
            u, v = (1 if x == x1 else -1), (1 if y == y1 else -1)
            ring += [(x - u * round_ + round_ * math.cos(w), y - v * round_ + round_ * math.sin(w)) for w in np.linspace(turn * math.pi / 2, (turn + 1) * math.pi / 2, 7 if round_ else 1)]
        n, sides = len(ring), []
        for p, q in zip(ring, ring[1:] + ring[:1]):
            sides.append((run, run + math.dist(p, q)))
            run += math.dist(p, q)
        verts = [tub(x, y, high + z) for z in (z0, z1) for x, y in ring] + [tub(*q, high + z) for p in zip(ring, ring[1:] + ring[:1]) for q, z in ((p[0], z0), (p[1], z0), (p[1], z1), (p[0], z1))]
        uvs = [(0, 0)] * (2 * n) + [spot for u0, u1 in sides for spot in ((u0, z0), (u1, z0), (u1, z1), (u0, z1))]
        add_mesh(name, verts, [tuple(range(n))[::-1], tuple(range(n, 2 * n))] + [tuple(range(2 * n + 4 * k, 2 * n + 4 * k + 4)) for k in range(n)], mat, uvs)
    # the plant boxes along the edge towards the water
    edge = Frame(P["DE"], P["DW"] - P["DE"])
    length, inward = float(np.linalg.norm((P["DW"] - P["DE"])[:2])), math.copysign(1, edge.local(P["DU"])[1])
    chance = random.Random(8)
    for share in (0.62, 0.75, 0.88):
        y0, y1 = sorted((inward * 0.06, inward * 0.40))
        s = length * share
        edge.box("plant box", (s - 0.40, y0, low), (s + 0.40, y1, low + 0.32), "black")
        for k in range(4):
            bloom = bpy.data.objects.new("box flowers", plant.flowers(((0.72, 0.17, 0.02), (0.55, 0.28, 0.02)) if (k + share * 8) % 2 < 1 else ((0.42, 0.06, 0.20), (0.60, 0.42, 0.05)), chance))
            bloom.location = edge(s - 0.28 + 0.187 * k, (y0 + y1) / 2, low + 0.31)
            scene.collection.objects.link(bloom)


def tub_stair():
    """The stair from the terrace up to the decks by the annex."""
    low = P["DE"][2]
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
    gable(f, "next door", ridge, (-deep, 0.0), (-3.3, ridge - 1.37), (3.3, ridge - 1.37), "tiles", "black")
    rear = Frame(f(-0.9, 0, 0), f.x)
    gable(rear, "next door rear", ridge - 0.3, (-deep - 4.4, -deep), (-2.9, ridge - 1.53), (2.9, ridge - 1.53), "tiles", "black")
    rear.box("next door rear walls", (-2.5, -deep - 4.1, 2.5), (2.5, -deep, ridge - 1.48), "black boards")
    wall = -1.5
    f.box("next door walls", (-2.9, -deep + 0.2, 2.4), (2.9, wall, ridge - 1.29), "black boards")
    f.panel("next door gable", [(2.9, wall + 0.02, ridge - 1.33), (-2.9, wall + 0.02, ridge - 1.33), (0, wall + 0.02, ridge - 0.12)], "glass")
    for x0, x1 in ((-2.65, -0.3), (0.3, 2.65)):
        f.window("y+", x0, x1, ridge - 2.93, ridge - 1.33, wall, "black")
    for x in (0, -2.8, 2.8):
        f.box("next door post", (x - 0.2, wall - 0.05, ridge - 3.13), (x + 0.2, wall + 0.25, ridge - 0.15 - abs(x) * 0.4), "black")
    f.box("next door chimney", (1.5, -5.2, ridge - 1.23), (2.0, -4.7, ridge + 0.57), "black")
    extrude("next door deck", n["deck"], 1.2, ridge - 3.08, "deck", "black boards")
    extrude("next door shed", n["shed"], 3.0, ridge - 1.08, "black", "black boards")
    extrude("next door jetty", n["jetty"], 0.0, 0.6, "deck", "slats")


def stone_steps():
    """The front edge of every step from the lawn down to the stone terrace, as (east end, west end)."""
    a, b, c, d = (np.array(p) for p in site["stone_steps"])
    return [(a + (c - a) * k / 7, b + (d - b) * k / 7) for k in range(8)]


def fence():
    """The fence towards the neighbour: grey planks, every other one laid over the gap between two, uneven at the top. A stone wall carries its lower end, and poles and a white trellis lean on it."""
    line = np.array(site["fence"], float)
    run = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(line[:, :2], axis=0).T))])
    at, uneven, wall = lambda s: np.array([np.interp(s, run, line[:, k]) for k in range(4)]), np.random.default_rng(6), 1.0
    for out, first in ((-0.016, 0.08), (0.012, 0.205)):  # towards the garden, and behind
        for s in np.arange(first, run[-1], 0.25):
            (x, y, low, high), ahead = at(s), at(min(s + 0.1, run[-1])) - at(max(s - 0.1, 0))
            half = uneven.uniform(0.072, 0.083)
            Frame((x, y), ahead[:2]).box("fence", (-half, out - 0.011, max(low - 0.25, wall)), (half, out + 0.011, high + uneven.normal(0, 0.02)), "old planks", uneven.uniform(0, 9, 2))
    a, b = at(0), at(np.interp(wall + 0.1, line[:, 2], run))
    Frame(a, (b - a)[:2]).box("fence wall", (0, -0.15, -0.3), (float(math.dist(a[:2], b[:2])), 0.15, wall + 0.01), "stone")
    for top, foot in site["fence_props"]:
        tube("fence prop", [top, foot], 0.032, "old planks", 8)
    a = at(run[5] + 0.05)
    f = Frame(a, (at(run[5] + 0.3) - a)[:2])
    for k in range(3):
        f.box("trellis", (0.19 * k, -0.05, 2.35), (0.19 * k + 0.03, -0.03, 3.42), "white")
    for k in range(9):
        f.box("trellis", (-0.02, -0.06, 2.45 + 0.115 * k), (0.43, -0.05, 2.48 + 0.115 * k), "white")


def shore():
    z = P["J9"][2]
    extrude("jetty", jetty_ring(), z - 0.55, z, "deck", "slats", along=(P["J10"] - P["J9"])[:2])
    extrude("bridge", [P["JE"], P["JW"], P["JSW"], P["JSE"]], P["JE"][2] - 0.2, P["JE"][2] + 0.02, "deck", "weathered", along=(P["JW"] - P["JE"])[:2])
    extrude("stone terrace", site["stone_terrace"], -0.9, 0.16, "flags", "flags")
    fence()
    uneven = np.random.default_rng(5)  # so that the stones further on lie the same whatever is done here
    edges = stone_steps()
    down = unit((edges[-1][0] + edges[-1][1] - edges[0][0] - edges[0][1]) * (1, 1, 0))
    for east, west in edges:
        corners = [p + (0, 0, 0.07) + uneven.normal(0, 0.035, 3) * (1, 1, 0.3) for p in (west, east, east - down * 0.40, west - down * 0.40)]
        obj = add_mesh("stone step", [p - (0, 0, 0.19) for p in corners] + corners, [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "slab", smooth=True)
        edge = obj.modifiers.new("worn", "BEVEL")
        edge.width, edge.segments, edge.harden_normals = 0.022, 2, True


def boulder(x, y, z, size, squash=None, turn=None, cuts=16, depth=(0.42, 0.80), mat="stone", fine=False, lying=False):
    """A stone. Its faces meet in two points, on top and below, or with `lying` at the sides, where they are not seen."""
    n, m = (44, 28) if fine else (22, 14)
    u, v = np.meshgrid(np.linspace(0, 2 * math.pi, n, endpoint=False), np.linspace(0, math.pi, m))
    shape = np.stack([np.cos(u) * np.sin(v), np.sin(u) * np.sin(v), np.cos(v)], -1).reshape(-1, 3)
    for _ in range(cuts):  # knock flats off a ball
        way = unit(rng.normal(size=3))
        over = np.maximum(shape @ way - rng.uniform(*depth), 0)
        shape = shape - np.outer(over, way)
    shape = np.sign(shape) * np.abs(shape) ** 0.8 if fine else shape[:, [1, 2, 0]] if lying else shape  # the big ones are more like blocks
    squash = squash or (rng.uniform(0.8, 1.3), rng.uniform(0.8, 1.3), rng.uniform(0.55, 0.85))
    shape = shape * squash * size
    turn = rng.uniform(0, 6.28) if turn is None else turn
    shape[:, :2] = shape[:, :2] @ np.array([[math.cos(turn), -math.sin(turn)], [math.sin(turn), math.cos(turn)]])
    faces = [(r * n + k, r * n + (k + 1) % n, (r + 1) * n + (k + 1) % n, (r + 1) * n + k) for r in range(m - 1) for k in range(n)]
    bumps = rng.normal(size=(m, n, 3))
    bumps *= np.sin(v)[..., None] if fine else 1  # less towards the top and the bottom, where the faces are so narrow that they would fold over
    bumps[[0, -1]] = 0  # the points that meet there stay together
    shape += (0.006 if fine else 0.02) * size * min(squash) * bumps.reshape(-1, 3)
    if fine:  # a big rock: uneven, with a few open joints
        a, b = shape[:, 0] + x, shape[:, 1] + y
        shape[:, 2] += 0.05 * value_noise(a, b, 0.7, 41) + 0.025 * value_noise(a, b, 0.24, 42) - 0.10 * np.clip(1 - np.abs(value_noise(a, b, 1.5, 43)) / 0.05, 0, 1)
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


def height_of(x, y):
    """Height of today's ground above the sea at one place."""
    return float(new_site.national(x, y) + new_site.corrected(x, y))


def changed_ground(x, y):
    """How much the ground of the new cabin is lifted, minus where it is cut down, at points given in metres east and north."""
    x, t = new_site.own(x, y)
    return new_site.grade(x, t) - new_site.today(x, t)


def in_the_way(x, y, room=0.5):
    """Whether something that grows or lies here has to go for the new cabin."""
    if not CLEARED:
        return False
    if DIG:
        a, b = (float(v) for v in new_site.own(x, y))
        around = np.array([[a + u * room, b + v * room] for u, v in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1))]).T
        return bool((digging.dug(*around) > 0.05).any())
    middle, _, out, risers, *_ = new_site.stair()
    x, t = (float(v) for v in new_site.own(x, y))
    foot = (middle + out * 0.28 * (risers - 1), middle)
    boxes = [new_site.CABIN, new_site.STORAGE, new_site.WALK_BOX, new_site.PLACE_BOX, new_site.CLIMB_BOX, *new_cabin.PLAN["paving"], *yard_paving()]
    a, b = (np.array(p, float) for p in foot)
    near_stair = float(np.hypot(*((x, t) - a - np.clip(((x, t) - a) @ (b - a) / max((b - a) @ (b - a), 1e-9), 0, 1) * (b - a))))
    return abs(float(changed_ground(*new_site.world(x, t)))) > 0.10 or min(float(new_site.beside(x, t, ring)) for ring in (new_site.DECK_RING, new_site.PLACE_DECK)) < room or min(float(new_site.away(x, t, b)) for b in boxes) < room or near_stair < room + 0.3


def build_terrain():
    sea = ~np.isfinite(raw)
    offshore = spread(~sea, 80) * CELL
    # At steep rock the grid of the survey reaches half a metre further out than the rock does in the photos, so the lowest ground is let down a little.
    low = np.nan_to_num(raw) - new_site.TOO_HIGH
    height = np.where(sea, -0.70 - 0.13 * offshore, low - (0.22 - new_site.TOO_HIGH) * np.clip(1 - low / 0.6, 0, 1)).astype("f4")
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
    porch = [CABIN(*p, 0) for p in ((-2.6, -0.3), (-2.6, -5.2), (-7.0, -5.2), (-7.4, -0.3))]
    for ring in (site["rock_face"], porch, *site["bare_rock"]):
        green[inside(x, y, ring)] = 0
    bed = inside(x, y, site["deck_bed"])
    green[bed] = 1
    strip = [f(2.6, wall, 0), P["T0"], (2.3, 6.6), (3.6, 3.0), (5.2, -1.8), f(2.6, -9.5, 0)]  # grass right up to the east wall
    lawn = np.maximum(lawn, inside(x, y, strip) | inside(x, y, site["deck_lawn"]) | inside(x, y, site["boathouse_lawn"]["ring"])) * ~bed
    off = np.full(x.shape, 99.0)
    for way in (site["road"], site["road_south"]):
        for (ax, ay), (bx, by) in zip(way, way[1:]):
            t = np.clip(((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2), 0, 1)
            off = np.minimum(off, np.hypot(x - ax - t * (bx - ax), y - ay - t * (by - ay)))
    green[inside(x, y, site["beach"])] = 0
    lawn = lawn * ~inside(x, y, site["beach"])
    fields = {"green": green, "lawn": lawn, "road": np.maximum(np.clip((1.85 - off) / 0.5, 0, 1), soften((inside(x, y, site["parking"]) | inside(x, y, site["back_yard"]["ring"])) * 1.0, 1)), "seabed": soften(np.maximum.reduce([sea * 1.0, (height < 0.12) & (slope < 20), inside(x, y, site["beach"]) * 1.0]), 1),
              "wooded": soften(inside(x, y, site["undergrowth"]) * 1.0, 3),
              "shaded": soften(inside(x, y, site["dome"]) * 1.0, 2),
              "sandy": soften(np.maximum.reduce([inside(x, y, ring) * 1.0 for ring in (site["beach"], *site["sand"])]), 3)}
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
    z = flat = finer(big[window])[inner]
    fields = {n: np.clip(finer(a[window])[inner], 0, 1) for n, a in fields.items()}
    nx, ny = np.meshgrid(c0 * step - OX + np.arange(z.shape[1]) * step / 2, r0 * step - OY + np.arange(z.shape[0]) * step / 2)
    rim = np.clip(np.minimum.reduce([nx - NEAR[0], NEAR[2] - nx, ny - NEAR[1], NEAR[3] - ny]) / 3, 0, 1)
    soft = np.maximum(fields["lawn"], fields["road"])
    bare = (1 - fields["green"]) * (1 - soft)
    known = np.clip(new_site._between(new_site.SHORE["sure"] / 250, float(new_site.SHORE["west"]), float(new_site.SHORE["south"]), float(new_site.SHORE["cell"]), nx, ny) * new_site.within_shore(nx, ny) * 1.2, 0, 1)
    z = z + rim * (bare * (1 - 0.85 * known) * (1 - 0.5 * fields["seabed"]) * rock_relief(nx, ny) + 0.07 * (1 - bare) * (1 - soft) * value_noise(nx, ny, 1.3, 8) + 0.012 * soft * value_noise(nx, ny, 1.7, 9))
    (cx, cy), wide, high = site["dome_top"]  # the rock behind the boathouse is rounder than the survey has it
    round_ = high * np.clip(1 - np.hypot(nx - cx, ny - cy) / wide, 0, 1)
    lifted = new_site.corrected(nx, ny) * (1 - new_site.sure_of_shore(nx, ny)) + new_site.shore(nx, ny) + round_ * (2 - round_ / high) * np.clip(np.hypot(nx - cx, ny - cy) < wide, 0, 1)
    z, flat = z + lifted, flat + lifted
    sure, grass = (new_site._between(new_site.SHORE[k] / 250, float(new_site.SHORE["west"]), float(new_site.SHORE["south"]), float(new_site.SHORE["cell"]), nx, ny) * new_site.within_shore(nx, ny) for k in ("sure", "grass"))
    for name in ("green", "lawn"):  # grass where the photos show it from close by
        fields[name] = fields[name] * (1 - sure) + grass * sure
    steps = stone_steps()
    ring = [steps[0][0] + (0, 0.3, 0), steps[0][1] + (0, 0.3, 0), *(s[1] for s in steps[1:]), *(s[0] for s in steps[:0:-1])]
    treads = inside(nx, ny, ring)
    z = np.where(treads, z - 0.12, z)
    fields = {n: np.where(treads, 0, a) for n, a in fields.items()}
    # Nothing of the ground may stand up through a floor or a deck: under each of these it stays below `top`. It is let down first some way inside the
    # edge, where nobody sees it, so that it meets a wall in a clean line and not in the squares of the grid. Beside a deck that is built against
    # rock or grass, `rise` says how steep it goes up from the boards; without it there is a wall, or nothing that is higher.
    box = lambda x0, x1, y0, y1: [f(x1, y1, 0), f(x0, y1, 0), f(x0, y0, 0), f(x1, y0, 0)]
    old = old_cabin
    cabin = [(box(old.WEST, old.EAST, -5.3, old.FRONT), FLOOR - 0.4), (box(old.WEST, old.EAST, old.BACK, -4.7), old.HIGH_FLOOR - 0.4), (box(-6.05, -2.3, -5.15, wall), FLOOR - 0.3), (box(-6.05, -2.3, -6.2, wall + 0.6), 99.0, FLOOR - 0.04, 2.2), (box(2.5, 7.45, -15.78, -13.2), 3.8), (box(2.3, 4.04, -13.4, -12.3), 3.8)]
    if DIG:  # bare gravel is left where the old buildings stood
        gone = np.logical_or.reduce([inside(nx, ny, ring) for ring, top, *_ in cabin if top < 90])
        fields = {n: np.where(gone, 0.9 if n == "road" else 0, a) for n, a in fields.items()}
        cabin = []
    if NEW:
        # the finished ground, the same as on the drawings: smooth where it is made, as it was elsewhere
        change = changed_ground(nx, ny)
        made = np.clip(np.abs(change) / 0.12, 0, 1)
        steep = np.hypot(*np.gradient(flat + change, step / 2))
        z = flat + (z - flat) * (1 - made) + change
        rocky = np.less(new_site.own(nx, ny)[0], -new_cabin.OUT - 0.2) & np.greater(new_site.own(nx, ny)[1], new_site.CORNER[1] + 0.3)  # west of the cabin it is rock that is cut
        grown = made * np.clip((1.3 - steep) / 0.3, 0, 1) * ~rocky  # grass, but not on what is steeper than 1:1
        fields = {n: np.maximum(a, grown) if n in ("lawn", "green") else a * (1 - made) for n, a in fields.items()}  # nothing else grows or lies there
        x, t = new_site.own(nx, ny)
        _, foot, x1, _ = new_site.WALK_BOX
        z = np.where(np.minimum.reduce([new_site.away(x, t, bed) for bed in WALK_BEDS]) == 0, z - 0.15, z)  # crushed stone lies on top there
        planted = made * ((x > x1) & (x < x1 + 0.45) & (t > foot - 1.5) & (t < 0.9))  # heather and long grass between the stones by the steps, not lawn
        fields["lawn"], fields["green"] = fields["lawn"] * (1 - planted), np.maximum(fields["green"], planted)
        cabin = [(new_cabin_ring(0.0), FLOOR - 0.4)]
        across, along = ((nx - f.o[0]) * way[0] + (ny - f.o[1]) * way[1] for way in (f.x, f.y))
        off = np.hypot(np.maximum(np.abs(across) - NEW_WIDE, 0), np.maximum(np.maximum(along - wall, wall - NEW_LONG - along), 0))
        walk = np.where(along < wall - np.where(across > 0, 0.05, 1.3), off - 0.8, 9.0)
        for (ax, ay), (bx, by) in zip(PATH, PATH[1:]):
            t = np.clip(((across - ax) * (bx - ax) + (along - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2), 0, 1)
            walk = np.minimum(walk, np.hypot(across - ax - t * (bx - ax), along - ay - t * (by - ay)) - 0.6)
        walk = np.clip(0.5 - walk / 0.25, 0, 1)
        fields = {n: np.maximum(a, walk) if n == "road" else a * (1 - walk) for n, a in fields.items()}
    by_the_annex = [] if CLEARED else [(site["lower_deck"], P["DE"][2] - 0.25, P["DE"][2] - 0.03, 0.5), (site["upper_deck"], P["DU"][2] - 0.25, P["DU"][2] - 0.03, 0.5)]
    rest = [*([] if DIG else [(terrace_ring(), DECK - 0.3, *([] if NEW else [DECK - 0.04, 2.5]))]), *by_the_annex, (site["stone_terrace"], 0.02),
            ([ANNEX(x, math.copysign(d, ANNEX.local((-21.32, 14.36))[1]), 0) for x in ANNEX_WALLS[::2] for d in ANNEX_WALLS[1::2][::1 if x < 0 else -1]], P["AWB"][2] - 0.05),
            ([P["BBE"], P["BBN"], P["BBW"], P["BBE"] + P["BBW"] - P["BBN"]], P["BBE"][2] - 0.1), ([P["JE"], P["JW"], P["JSW"], P["JSE"]], 0.25), (jetty_ring(), 0.0),
            (site["neighbour"]["deck"], site["neighbour"]["ridge"][0][2] - 3.4), (site["neighbour"]["jetty"], 0.2)]
    if NEW:
        corners = lambda box: [on_site(x, t) for x, t in ((box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3]))]
        up = FLOOR + new_site.UP
        rest += [([on_site(*p) for p in new_site.PLACE_DECK], up - 0.16, up - 0.04, 9.0), (corners(new_site.PLACE_BOX), up - 0.17), (corners(new_site.CLIMB_BOX), FLOOR + 1)]
        rest += [([f(x, y, 0) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))], FLOOR - 0.33) for x0, y0, x1, y1 in PAVING]
        x0, t0, x1, t1 = new_cabin.STORAGE["walls"]
        rest += [([EDGE(x, y, 0) for x, y in ((x0 + 0.02, -t1 + 0.02), (x1 - 0.02, -t1 + 0.02), (x1 - 0.02, -t0), (x0 + 0.02, -t0))], STORE - 0.3)]
        rest += [([on_site(x, t) for x, t in ((x0, t0), (x1, t0), (x1, t1), (x0, t1))], FLOOR + 1) for x0, t0, x1, t1 in (new_site.WALK_BOX, *WALK_BEDS)]  # only so that no grass grows there
        rest += [([on_site(x, t) for x, t in ((x0 - into, t0 + 0.04), (x1 - 0.04, t0 + 0.04), (x1 - 0.04, t1 + deep), (x0 - into, t1 + deep))], STORE - 0.14) for (x0, t0, x1, t1), into, deep in zip(yard_paving(), (0.0, 0.10), (0.10, 0.0))]
    a, b = P["BBE"][:2], P["BBN"][:2]  # level ground along the boathouse, as in the photos
    t = np.clip(((nx - a[0]) * (b - a)[0] + (ny - a[1]) * (b - a)[1]) / ((b - a) @ (b - a)), 0, 1)
    z = np.minimum(z, P["BBE"][2] - 0.02 + 0.45 * np.maximum(np.hypot(nx - a[0] - t * (b - a)[0], ny - a[1] - t * (b - a)[1]) - 0.35, 0))
    covered = np.zeros(nx.shape, bool)
    for number, (ring, top, *edge) in enumerate(cabin + rest):
        ring = [tuple(float(v) for v in p[:2]) for p in ring]
        if edge:
            z = np.minimum(z, edge[0] + edge[1] * new_site.beside(nx, ny, ring))
        z = np.where(new_site.deep_in(nx, ny, ring) > (0.20 if edge or number < len(cabin) else 0.0), np.minimum(z, top), z)
        if args.variant != "cleared" or number >= len(cabin):
            covered |= inside(nx, ny, ring)
    hole = None
    if DIG:  # the pit is a surface of its own, see diggings()
        dug = being_dug(*new_site.own(nx, ny))
        hole = dug[:-1, :-1] | dug[:-1, 1:] | dug[1:, 1:] | dug[1:, :-1]
        away = spread(dug, 3)
        covered |= away < 3
        z = np.where((away > 0) & (away < 1.5), z - 0.07, z)  # so that nothing of it comes up through the edge of the pit
    fields["covered"] = covered * 1.0  # nothing grows there; web_model.py asks
    return lay("near ground", nx, ny, z, fields, mat, hole), nx, ny, z, fields, covered, big


def being_dug(x, t):
    return digging.dug(x, t) > 0.06


def diggings(step=0.1):
    """The open pit: sides of newly broken rock with soil on top, crushed stone on the bottom, and a ragged edge of bare soil that lies on the ground round it."""
    x, t = np.meshgrid(np.arange(-12.8, 9.0 + step / 2, step), np.arange(-10.0, 18.0 + step / 2, step))
    px, py = new_site.world(x, t)
    low, hard, dug = digging.pit(x, t, trenches=False), digging.rock(x, t), being_dug(x, t)
    ground_ = new_site._between(near_z, nx[0, 0], ny[0, 0], CELL / 4, px, py) - new_site.FLOOR  # as it is drawn, with all its bumps
    edge = 0.34 + 0.09 * value_noise(px, py, 0.55, 51) + 0.05 * value_noise(px, py, 0.17, 52) - spread(dug, 9) * step  # the pit ends where this is 0. Never less than the 0.18 m that the hole in the ground can reach outside it
    near_ = spread(dug, 9) * step
    z = np.where(dug, np.minimum(low, ground_), ground_ + 0.015 + 0.08 * np.clip(1.5 - near_ / 0.125, 0, 1))
    down, back = np.gradient(low, step)[::-1]
    slope = np.hypot(down, back)
    rough = np.clip((slope - 1.5) / 2, 0, 1) * dug * (0.05 * value_noise(x + t, z, 0.55, 53) + 0.035 * value_noise(x + t, z, 0.19, 54))
    x, t = x + rough * down / np.maximum(slope, 1e-6), t + rough * back / np.maximum(slope, 1e-6)
    level = np.select([np.abs(low - high) < 0.004 for high in (digging.PIT, digging.STRIP_LOW - 0.15, digging.STORE_PIT, digging.PLACE_PIT)], [1, 2, 3, 4], 0)
    soil = np.where(dug, np.clip((z - hard) / 0.08 + 0.5, 0, 1), 1.0)
    points, all_faces = digging.cut_out(edge, np.stack([x, t, z, soil], -1))
    faces = {"cut rock": [], "gravel": []}
    for q in all_faces:
        on = level.flat[q] if max(q) < level.size else np.zeros(1)  # crushed stone lies where a whole face is on one of the bottoms
        faces["gravel" if on.min() == on.max() > 0 else "cut rock"].append(q)
    for mat, all_ in faces.items():
        used, index = np.unique(np.concatenate(all_), return_inverse=True)
        ends = np.cumsum([len(q) for q in all_])[:-1]
        x, t, z, soil = points[used].T
        made = add_mesh(f"pit {mat}", np.stack([*new_site.world(x, t), z + new_site.FLOOR], -1), [tuple(q.tolist()) for q in np.split(index, ends)], mat, np.stack([x + t, z], -1).tolist(), smooth=True)
        made.data.set_sharp_from_angle(angle=math.radians(38))
        made.data.attributes.new("soil", "FLOAT", "POINT").data.foreach_set("value", soil.astype("f4"))
        print(f"{made.name}: {len(all_)} faces")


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


PARTS = {}  # what only some views show: the new cabin whole or cut off at a height, the storage with its doors shut or open, the decks, and a slice through it all
if NEW:
    PARTS = {"whole": new_house(), "rooms": new_house(1.5), "hems": new_house(new_cabin.LOFT["floor"] + 0.85), "shut": storage(False), "open": storage(True), "low": storage(True, 1.5)}
    storage_yard()
    garden_walk()
if args.variant == "existing":
    old = old_cabin.OldCabin(CABIN, add_mesh, tube)
    PARTS["old"] = [obj for part in (old.cabin, old.front_room, old.porch, old.shed) for obj in added(part)] + added(old.terrace, extrude, railing)
if DIG:
    PARTS["pit"] = added(diggings)
annex()
boathouse()
decks = added(outdoors)
if NEW:
    PARTS["place"] = added(outdoor_place)
elif not DIG:
    PARTS["tub"] = added(hot_tub)
if args.variant == "existing":
    PARTS["old"] += decks + PARTS.pop("tub")
if NEW:
    PARTS["decks"], PARTS["body"] = decks, added(deck_body)  # the body only shows where the slice cuts it
    PARTS["pipes"] = added(pipework)
    PARTS["slice"] = sliced(PARTS["whole"] + PARTS["open"] + decks + PARTS["body"], new_cabin.SECTION[0]) + added(earth, new_cabin.SECTION[0], new_cabin.SECTION[1] - 1, new_cabin.SECTION[3] + 1, 0.0)
SHOW = {"plan": ("rooms", "shut", "decks"), "rooms": ("rooms", "shut", "decks"), "rooms-east": ("rooms", "shut", "decks"), "plan-hems": ("hems", "shut", "decks"),
        "plan-storage": ("low",), "section": ("slice",), **{view: ("whole", "open", "decks") for view in ("storage", "storage-inside", "tank-room", "tank-inside")}, "pipes": ("rooms", "low", "decks")}
shore()
neighbour()

near = np.clip((60 - np.hypot(nx + 5, ny - 4)) / 8, 0, 1) * ~covered * (near_z > 0.3)
scatter(terrain, "lawn tufts", [tuft(f"lawn{i}", 34, 0.07, (0.02, 0.055), 0.005, ["#758b3a", "#93a74d", "#b0ba6a"]) for i in range(3)], near * (fine["lawn"] > 0.5), 170000)
heath = near * np.clip(fine["green"] - fine["lawn"] - fine["road"], 0, 1)
chance = random.Random(12)
bushes = [bpy.data.objects.new(f"{kind} {n}", plant.bush(kind, chance)) for n, kind in enumerate(("bilberry bush", "heather bush", "bilberry bush", "heather bush", "bilberry bush"))]
scatter(terrain, "heath", [tuft(name, 34, 0.18, (0.08, 0.34), 0.007, colors) for name, colors in (("long grass", ["#8b8c48", "#aaa25c", "#c2ad78"]), ("green grass", ["#64803a", "#829a48", "#a3a95a"]))] + bushes, heath, 170000)

rng = np.random.default_rng(28)  # from here on the same stones and trees whatever stands here
# the planted beds beside the steps and on the rock
for name, colors, tall, wide, bed, count in site["beds"]:
    clump = tuft(name, 150, 0.17, (0.4 * tall, tall), wide, colors, True).data
    (x0, y0), (x1, y1) = bed
    for k in range(count):
        s = rng.uniform()
        x, y = x0 + (x1 - x0) * s + rng.normal(0, 0.11), y0 + (y1 - y0) * s + rng.normal(0, 0.11)
        plant = bpy.data.objects.new(name, clump)
        plant.location, plant.rotation_euler = (x, y, height_at(x, y) - 0.03), (0, 0, rng.uniform(0, 6.28))
        scene.collection.objects.link(plant)
# the stone wall along the shore, the rocky slope by the fence, and the stones under the terrace
for x, y, wide, tall in site["stones"]:  # each one measured: by the steps, in the front of the stone slope and on the beach
    large = wide > 0.8
    garden = x > -5  # by the steps they are split rock, set into the ground; the others are worn by the sea
    boulder(x, y, height_at(x, y) + (0.10 if garden else 0.24) * tall, 1, (wide / 2 * 1.12, wide / 2 * rng.uniform(0.85, 1.0), min(tall * 0.56, wide * 0.46)), rng.uniform(-0.3, 0.3), 13, (0.55, 0.86) if garden else (0.64, 0.92), "bedrock" if garden else "shore stone", large)
laid = [(x, y, wide / 2) for x, y, wide, _ in site["stones"]]  # the slope between the lawn and the water is laid with smaller stones, side by side
ring = site["stone_slope"]
for _ in range(6000):
    x, y, size_ = rng.uniform(-8.8, -5.6), rng.uniform(21.8, 25.4), rng.uniform(0.11, 0.24)
    if inside(np.array(x), np.array(y), ring) and all(math.hypot(x - a, y - b) > 0.90 * (size_ + s) for a, b, s in laid):
        laid.append((x, y, size_))
        boulder(x, y, height_at(x, y) + 0.02, size_, (rng.uniform(1.0, 1.35), rng.uniform(0.85, 1.05), rng.uniform(0.6, 0.8)), None, 10, (0.62, 0.92), "shore stone")
for x, y, wide, deep, *more in site["rocks"]:  # the big smooth blocks along the fence and the stones on the knoll, turned as they lie in the photos from above
    low = min(wide, deep)
    turn, sunk = more or (28, 0.12)
    way = math.radians(turn)
    rim = [(0.45 * wide * math.cos(a), 0.45 * deep * math.sin(a)) for a in np.arange(0, 6.28, 0.7)]
    here = height_at(x, y)
    under = max(0.0, here - min(height_at(x + u * math.cos(way) - v * math.sin(way), y + u * math.sin(way) + v * math.cos(way)) for u, v in rim))  # on a slope it reaches further down
    boulder(x, y, -50 if in_the_way(x, y, low / 3) else here - sunk * low - under / 2, 1, (wide / 2 * 1.10, deep / 2 * 1.15, 0.36 * low + under / 2), way, 12, (0.66, 0.92), "bedrock", True)
a, b = P["T2"][:2], P["T3"][:2]
out = np.array([(b - a)[1], -(b - a)[0]]) / np.linalg.norm(b - a)
for t in np.linspace(-0.12, 1.02, 19):
    x, y = a + (b - a) * t + out * rng.uniform(0.1, 0.55) * (1 if out[1] > 0 else -1)
    if NEW and t >= 0.92 or args.variant == "cleared":  # not in front of the doors under the deck
        boulder(x, y, height_at(x, y) + 0.05, rng.uniform(0.18, 0.36), cuts=9, depth=(0.64, 0.92), mat="shore stone")
if args.variant == "existing":  # these are measured
    for x, y, wide, tall in site["deck_stones"]:
        PARTS["old"] += added(boulder, x, y, height_at(x, y) + 0.32 * tall, 1, (wide / 2 * 1.1, wide / 2 * rng.uniform(0.8, 1.0), tall * 0.62), rng.uniform(-0.5, 0.5), 12, (0.60, 0.90), "bedrock", True)
rng = np.random.default_rng(29)
boulder(*site["jetty_rock"], 0.10, 1.62, (1.05, 0.95, 0.72), 0.4, 12, (0.66, 0.92), "bedrock", True)
boulder(*site["sea_rock"], -0.15, 1.45, (0.75, 1.25, 0.46), 0.15, 8, (0.74, 0.94), "bedrock", True)

rng = np.random.default_rng(30)
spots = [("coast pine" if x < -18 and y > 0 else "pine", x, y, height_at(x, y), 0.82 if y > 0 else 0.95, i) for i, (x, y) in enumerate(site["pines"]) if not in_the_way(x, y, 1.0)]
spots += [(kind, x, y, height_at(x, y), scale, i) for i, (kind, x, y, scale) in enumerate(site["shrubs"]) if not in_the_way(x, y, 0.8)]  # some bushes stand where the storage goes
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
    size_ = rng.uniform(0.75, 1.15)
    if not in_the_way(x, y, 1.5):  # the others keep their places, so that the forest is the same before and after
        spots.append((str(kind), x, y, z, size_, number))
    if count > 1450:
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
for number in range(6400):
    way = rng.uniform(-1.25, 1.25) if number < 4900 else rng.uniform(1.25, 2 * math.pi - 1.25)
    x, y, z = far_ground(np.array((way + math.pi) % (2 * math.pi) - math.pi), 3.5 + 150 * rng.uniform() ** 1.4)
    spots.append(("pine" if rng.uniform() < 0.6 else "birch", float(x), float(y), float(z), rng.uniform(0.85, 1.35), number))

if NEW:
    spots += yard_stones()
for number in range(1500):  # low growth along the edge of the wood, which hides the trunks
    way = rng.uniform(-1.25, 1.25)
    x, y, z = far_ground(np.array((way + math.pi) % (2 * math.pi) - math.pi), 2.5 + 9 * rng.uniform() ** 1.3)
    spots.append(("bush", float(x), float(y), float(z), rng.uniform(1.6, 3.2), number))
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
    when = args.when or site["photo_time"].get(view[-4:], {"section": "2024-07-21T09:30", "storage": "2024-07-21T19:30", "storage-inside": "2024-07-21T19:30", "tank-room": "2024-07-21T11:00", "tank-inside": "2024-07-21T11:00"}.get(view, "2024-07-21T15:30"))
    azimuth, elevation = sun_position(dt.datetime.fromisoformat(when))
    a, e = math.radians(azimuth), math.radians(elevation)
    lamp.rotation_euler = Vector((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e))).to_track_quat("Z", "Y").to_euler()
    sky.sun_elevation, sky.sun_rotation = e, a
    camera.rotation_mode = "XYZ"
    lens = camera.data
    lens.type, lens.clip_start, wide, tall, scene.view_settings.exposure = "PERSP", 0.1, 16, 9, 0.65
    show = SHOW.get(view, ("whole", "shut", "decks"))
    shown = {obj for name in ((*show, "place") if NEW and view != "section" else show if NEW else PARTS) for obj in PARTS[name]}
    for obj in {obj for objects in PARTS.values() for obj in objects}:
        obj.hide_render = obj not in shown
    lamp.data.angle = math.radians(0.53 if "whole" in show else 7)  # soft shadows where they fall across the rooms
    # eye, aim, lens and exposure; on the lawn at eye height, and for the new cabin in its own axes
    lawn = {"terrace": ((1.2, 20.5, 3.6), (-5.2, 5.0, 4.1), 25), "sea": ((-15.0, 46.0, 9.0), (-6.0, 4.0, 3.6), 36), "air": ((9.0, 33.0, 21.0), (-6.5, 4.0, 2.8), 34)}
    sea = CABIN.local(P["FNE"])[1] - new_cabin.WALL
    indoors = {"arrival": ((9.0, sea - 18.0, FLOOR + 3.2), (0.4, sea - 8.6, FLOOR + 1.2), 27, 0.40), "living": ((2.55, sea - 0.45, FLOOR + 1.6), (-1.3, sea - 5.6, FLOOR + 1.75), 17, 3.2),
               "pipes": ((18.0, sea + 3.5, FLOOR + 27.0), (-2.6, sea - 1.6, FLOOR), 30, 0.60), "rooms": ((3.4, sea - 20.5, FLOOR + 21.0), (-0.45, sea - 5.1, FLOOR), 40, 0.60), "rooms-east": ((12.0, sea - 8.4, FLOOR + 18.5), (0.1, sea - 5.0, FLOOR), 38, 0.60),
               "place": ((-6.1, sea + 6.6, FLOOR + 2.75), (-9.9, sea + 1.9, FLOOR + 1.9), 21, 0.55), "place-inside": ((-10.8, sea + 1.45, FLOOR + 2.35), (-7.2, sea + 4.2, FLOOR + 1.75), 17, 1.1),
               "place-fire": ((-8.35, sea + 4.1, FLOOR + 2.5), (-10.0, sea + 0.5, FLOOR + 1.75), 19, 1.2), "place-air": ((1.5, sea + 16.0, FLOOR + 10.5), (-7.6, sea + 1.8, FLOOR + 0.6), 33, 0.45), "roof": ((12.5, sea + 9.0, FLOOR + 9.5), (0.5, sea - 3.0, FLOOR + 2.5), 32, 0.45),
               "east-side": ((4.75, sea - 4.9, FLOOR + 1.55), (4.35, sea + 4.4, FLOOR - 1.75), 24, 0.6)}
    under = {"storage": ((8.6, 6.6, STORE + 1.7), (4.4, -0.3, STORE + 1.8), 21, 0.6), "storage-inside": ((1.45, -0.62, STORE + 1.55), (5.3, -4.4, STORE + 0.9), 15, 1.9),
             "tank-room": ((11.9, -0.35, STORE + 1.85), (8.15, -1.5, STORE + 0.95), 21, 0.6), "tank-inside": ((8.05, -0.62, STORE + 1.55), (6.5, -2.2, STORE + 0.85), 15, 2.2)} if NEW else {}  # in the axes of the deck's front edge
    boards = P["DE"][2]  # the deck by the annex; these two in the axes of the annex: from that deck, and along the line of sight of the photo its front was measured in
    entry = {"annex": ((0.55, -3.5, boards + 1.62) if NEW else (-0.35, -5.6, boards + 2.05), (-0.05, 1.2, boards + 1.05), 18 if NEW else 23, 0.55), "annex-far": ((-8.56, -26.04, 10.82), (0.2, 0.4, boards + 1.15), 125, 0.55)}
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
    elif view in lawn or view in indoors or view in under or view in entry:
        place, spot = next((axes, spots[view]) for axes, spots in ((lambda *at: at, lawn), (CABIN, indoors), (EDGE, under), (ANNEX, entry)) if view in spots)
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


def through_the_ground(picture):
    """Beside the view of the pipes: the pipes alone on nothing, and where in the picture some things are. label_plan.py puts them together."""
    hidden = {obj: obj.hide_render for obj in scene.objects}
    for obj in hidden:
        obj.hide_render = obj.type == "MESH" and obj not in PARTS["pipes"]
    scene.render.film_transparent, scene.render.filepath = True, str(picture.with_name(f"{picture.stem}-only.png"))
    bpy.ops.render.render(write_still=True)
    scene.render.film_transparent = False
    for obj, was in hidden.items():
        obj.hide_render = was
    runs, tank, store = new_site.pipes(), new_site.TANK, new_site.STORAGE
    road = new_site.pump_pipe()[-1]
    spots = {"annex": runs["annex"][1][0], "tank": ((tank[0] + tank[2]) / 2, tank[1], new_site.STORE + 0.9), "door": (store[2], sum(new_site.ROOM_DOOR) / 2, new_site.STORE + 1.0), "road": road, "annex pipe": runs["annex"][1][2],
             "kitchen": runs["kitchen"][1][0], "bath": (2.0, 8.4, 0.0), "main": (2.5, 5.0, 0.0), "storage": (-1.2, -2.6, new_site.STORE)}
    at = {name: world_to_camera_view(scene, camera, Vector(on_site(x, t, FLOOR + z))) for name, (x, t, z) in spots.items()}
    picture.with_suffix(".json").write_text(json.dumps({name: (round(float(v[0]), 4), round(1 - float(v[1]), 4)) for name, v in at.items()}))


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
    if view == "pipes" and NEW:
        through_the_ground(Path(scene.render.filepath))
    print(f"SCENE ok {time.time() - started:.0f} s {args.variant} {view} {light}")
