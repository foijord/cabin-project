"""Pines and birches built from the twig and bark pictures of the dirtsim project. Without it the trees are left out.

The pictures' colours come from measurements by Hovi, Juola and Rautiainen (CC BY 4.0, Mendeley Data,
doi 10.17632/nvgjcn5nsx.1, 10.17632/pwfxgzz5fj.2 and 10.17632/bzwd9fx45s.1): name them where renders are published.
"""

import json
import math
import struct
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix

ASSETS = Path.home() / "Work/dirtsim/assets/trees"


def twig_cards(species):
    blob = (ASSETS / species / "twigs.bin").read_bytes()
    size = struct.unpack("<I", blob[4:8])[0]
    head, data = json.loads(blob[8 : 8 + size]), blob[8 + size :]
    cards = []
    for twig in head["twigs"]:
        if twig["kind"] == "bare":
            continue
        card = twig["cards"][1]
        at, count = card["corners"]
        corners = np.frombuffer(data, "<f4", count * 5, at).reshape(-1, 5).copy()
        corners[:, 4] = 1 - corners[:, 4]  # the file counts from the top of the picture, Blender from the bottom
        at, count = card["tri"]
        cards.append((corners, np.frombuffer(data, "<u4", count, at).reshape(-1, 3)))
    return cards


def leaf_material(species, tint):
    mat = bpy.data.materials.new(f"{species} twigs")
    mat.use_nodes = True
    tree = mat.node_tree
    image = tree.nodes.new("ShaderNodeTexImage")
    image.image = bpy.data.images.load(str(ASSETS / species / "twigs_colour.png"))
    bsdf = tree.nodes["Principled BSDF"]
    gain = tree.nodes.new("ShaderNodeHueSaturation")
    gain.inputs["Value"].default_value = 1.0
    gain.inputs["Saturation"].default_value = 1.05
    warm = tree.nodes.new("ShaderNodeMix")
    warm.data_type, warm.blend_type, warm.clamp_result = "RGBA", "MULTIPLY", False
    warm.inputs["Factor"].default_value = 1
    warm.inputs["B"].default_value = (*tint, 1)
    tree.links.new(image.outputs["Color"], warm.inputs["A"])
    tree.links.new(warm.outputs["Result"], gain.inputs["Color"])
    tree.links.new(gain.outputs["Color"], bsdf.inputs["Base Color"])
    tree.links.new(image.outputs["Alpha"], bsdf.inputs["Alpha"])
    bsdf.inputs["Roughness"].default_value = 0.6
    glow = tree.nodes.new("ShaderNodeBsdfTranslucent")
    both = tree.nodes.new("ShaderNodeMixShader")
    clear = tree.nodes.new("ShaderNodeBsdfTransparent")
    cut = tree.nodes.new("ShaderNodeMixShader")
    both.inputs[0].default_value = 0.42
    tree.links.new(gain.outputs["Color"], glow.inputs["Color"])
    bsdf.inputs["Alpha"].default_value = 1
    for link in list(bsdf.inputs["Alpha"].links):
        tree.links.remove(link)
    tree.links.new(bsdf.outputs[0], both.inputs[1])
    tree.links.new(glow.outputs[0], both.inputs[2])
    tree.links.new(image.outputs["Alpha"], cut.inputs[0])
    tree.links.new(clear.outputs[0], cut.inputs[1])
    tree.links.new(both.outputs[0], cut.inputs[2])
    tree.links.new(cut.outputs[0], tree.nodes["Material Output"].inputs["Surface"])
    return mat


def bark_material(species, tint):
    mat = bpy.data.materials.new(f"{species} bark")
    mat.use_nodes = True
    tree = mat.node_tree
    image = tree.nodes.new("ShaderNodeTexImage")
    image.image = bpy.data.images.load(str(ASSETS / species / "bark_colour.png"))
    gain = tree.nodes.new("ShaderNodeMix")
    gain.data_type, gain.blend_type = "RGBA", "MULTIPLY"
    gain.inputs["Factor"].default_value = 1
    gain.inputs["B"].default_value = (*tint, 1)
    tree.links.new(image.outputs["Color"], gain.inputs["A"])
    tree.links.new(gain.outputs["Result"], tree.nodes["Principled BSDF"].inputs["Base Color"])
    tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
    return mat


class Builder:
    def __init__(self):
        self.verts, self.uvs, self.faces, self.mats, self.count = [], [], [], [], 0

    def add(self, verts, uvs, faces, mat):
        self.verts.append(verts)
        self.uvs.append(uvs)
        self.faces.append(np.asarray(faces) + self.count)
        self.mats.append(np.full(len(faces), mat))
        self.count += len(verts)

    def limb(self, path, radii, sides=7):
        path = np.asarray(path, float)
        ring = np.linspace(0, 2 * math.pi, sides, endpoint=False)
        verts, uvs = [], []
        run = 0.0
        for i, (point, radius) in enumerate(zip(path, radii)):
            along = path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]
            along /= np.linalg.norm(along) + 1e-9
            side = np.cross(along, (0.0, 0.0, 1.0) if abs(along[2]) < 0.9 else (1.0, 0.0, 0.0))
            side /= np.linalg.norm(side)
            other = np.cross(along, side)
            run += np.linalg.norm(point - path[max(i - 1, 0)])
            for k, angle in enumerate(ring):
                verts.append(point + radius * (math.cos(angle) * side + math.sin(angle) * other))
                uvs.append((k / sides, run))
        faces = []
        for i in range(len(path) - 1):
            for k in range(sides):
                a, b = i * sides + k, i * sides + (k + 1) % sides
                faces += [(a, b, b + sides), (a, b + sides, a + sides)]
        self.add(np.array(verts), np.array(uvs), faces, 0)

    def twigs(self, cards, spots, faces, scales, rng):
        """One card per spot, its length along `faces`."""
        n = len(spots)
        x = faces / (np.linalg.norm(faces, axis=1, keepdims=True) + 1e-9)
        y = np.cross(np.column_stack([rng.normal(0, 0.35, n), rng.normal(0, 0.35, n), np.ones(n)]), x)
        y /= np.linalg.norm(y, axis=1, keepdims=True) + 1e-9
        frames, which = np.stack([x, y, np.cross(x, y)], 1), rng.integers(len(cards), size=n)
        for c, (corners, tris) in enumerate(cards):
            pick = np.where(which == c)[0]
            if len(pick):
                verts = spots[pick, None] + scales[pick, None, None] * np.einsum("vk,nkj->nvj", corners[:, :3], frames[pick])
                self.add(verts.reshape(-1, 3), np.tile(corners[:, 3:], (len(pick), 1)), (tris[None] + (np.arange(len(pick)) * len(corners))[:, None, None]).reshape(-1, 3), 1)

    def finish(self, name, materials):
        verts, uvs, faces = np.concatenate(self.verts), np.concatenate(self.uvs), np.concatenate(self.faces)
        mesh = bpy.data.meshes.new(name)
        mesh.vertices.add(len(verts))
        mesh.vertices.foreach_set("co", verts.astype("f4").ravel())
        mesh.loops.add(faces.size)
        mesh.loops.foreach_set("vertex_index", faces.astype("i4").ravel())
        mesh.polygons.add(len(faces))
        mesh.polygons.foreach_set("loop_start", np.arange(0, faces.size, 3, dtype="i4"))
        for mat in materials:
            mesh.materials.append(mat)
        mesh.polygons.foreach_set("material_index", np.concatenate(self.mats).astype("i4"))
        layer = mesh.uv_layers.new(name="uv")
        layer.data.foreach_set("uv", uvs[faces.ravel()].astype("f4").ravel())
        mesh.update(calc_edges=True)
        mesh.shade_smooth()
        return mesh


def along_path(t, along, path):
    return np.column_stack([np.interp(t, along, path[:, i]) for i in range(3)])


def pine(seed, cards, materials, talls=(9.5, 14), crown=(0.32, 0.46), wide=2.9):
    rng = np.random.default_rng(seed)
    tall = rng.uniform(*talls)
    build = Builder()
    steps = np.linspace(0, 1, 12)
    bend = np.cumsum(rng.normal(0, 0.09, (12, 2)), axis=0)
    trunk = np.column_stack([bend, steps * tall])
    trunk[0, :2] = 0
    build.limb(trunk, 0.17 * (1 - 0.85 * steps) + 0.012, 10)
    start = tall * rng.uniform(*crown)
    height = start
    while height < tall - 0.15:
        share = (height - start) / (tall - start)
        reach = wide * (1 - share) ** 0.75 * min(1, 0.45 + share * 2.2) + 0.25
        base = np.array([np.interp(height, trunk[:, 2], trunk[:, 0]), np.interp(height, trunk[:, 2], trunk[:, 1]), height])
        turn = rng.uniform(0, 6.28)
        for k in range(rng.integers(4, 6)):
            angle, length = turn + k * 1.3 + rng.normal(0, 0.2), reach * rng.uniform(0.6, 1.15)
            rise = 0.15 + 0.75 * share
            out = np.array([math.cos(angle), math.sin(angle), 0.0])
            along = np.linspace(0, 1, 6)
            path = base + np.outer(along * length, out) + np.outer(length * (rise * along - 0.25 * along + 0.28 * along**2), (0, 0, 1))
            build.limb(path, 0.035 * (1 - 0.8 * along) * (0.4 + length / 3), 4)
            n = int(16 + 34 * length)
            t = rng.uniform(0.35, 1.0, n) ** 0.8
            side = np.outer(rng.normal(0, 1, n) * 0.25 * length * (1.05 - 0.6 * t), np.cross(out, (0, 0, 1)))
            spots = along_path(t, along, path) + side + np.outer(rng.uniform(-0.02, 0.22, n), (0, 0, 1))
            faces = np.outer(rng.uniform(0.3, 1, n), out) + side * 1.2 + np.outer(rng.uniform(0.1, 0.9, n), (0, 0, 1))
            build.twigs(cards, spots, faces, rng.uniform(1.5, 2.3, n), rng)
        height += rng.uniform(0.32, 0.5)
    return build.finish(f"pine{seed}", materials)


def coast_pine(seed, cards, materials):
    """The low, broad pines on the headland by the annex."""
    return pine(seed + 50, cards, materials, (5.5, 7.8), (0.22, 0.36), 2.6)


def bush(seed, cards, materials):
    rng = np.random.default_rng(seed)
    build = Builder()
    for _ in range(26):
        angle, length = rng.uniform(0, 6.28), rng.uniform(0.7, 1.9)
        out = np.array([math.cos(angle), math.sin(angle), 0.0]) * rng.uniform(0.15, 0.8)
        along = np.linspace(0, 1, 5)
        path = np.outer(along * length, out) + np.outer(length * (along - 0.25 * along**2), (0, 0, 1))
        build.limb(path, 0.014 * (1 - 0.8 * along), 4)
        n = int(26 + 42 * length)
        spots = along_path(rng.uniform(0.15, 1.05, n), along, path) + rng.normal(0, 0.16, (n, 3))
        faces = out + rng.normal(0, 0.6, (n, 3)) + np.outer(rng.uniform(-0.3, 0.7, n), (0, 0, 1))
        build.twigs(cards, spots, faces, rng.uniform(0.9, 1.5, n), rng)
    return build.finish(f"bush{seed}", materials)


def birch(seed, cards, materials):
    rng = np.random.default_rng(seed)
    tall = rng.uniform(7, 11)
    build = Builder()
    steps = np.linspace(0, 1, 12)
    trunk = np.column_stack([np.cumsum(rng.normal(0, 0.1, (12, 2)), axis=0), steps * tall])
    build.limb(trunk, 0.10 * (1 - 0.92 * steps) + 0.006, 8)
    for _ in range(72):
        share = rng.uniform(0.0, 1.0)
        height = tall * (0.22 + 0.76 * share)
        base = np.array([np.interp(height, trunk[:, 2], trunk[:, 0]), np.interp(height, trunk[:, 2], trunk[:, 1]), height])
        angle, length = rng.uniform(0, 6.28), 2.3 * math.sin(math.pi * (0.15 + 0.8 * share)) ** 0.8 * rng.uniform(0.6, 1.1) + 0.2
        out = np.array([math.cos(angle), math.sin(angle), 0.0])
        along = np.linspace(0, 1, 6)
        path = base + np.outer(along * length, out) + np.outer(length * (0.9 * along - 0.55 * along**2), (0, 0, 1))
        build.limb(path, 0.022 * (1 - 0.85 * along) * (0.4 + length / 2), 4)
        n = int(28 + 58 * length)
        spots = along_path(rng.uniform(0.2, 1.05, n), along, path) + rng.normal(0, 0.22, (n, 3))
        faces = np.outer(rng.uniform(0.0, 0.8, n), out) + rng.normal(0, 0.45, (n, 3)) + np.outer(rng.uniform(-0.9, 0.35, n), (0, 0, 1))
        build.twigs(cards, spots, faces, rng.uniform(1.2, 1.9, n), rng)
    return build.finish(f"birch{seed}", materials)


def tall(kind, seed):
    """How high one of these trees is before it is scaled."""
    if kind == "bush":
        return 1.9
    low, high, first = {"pine": (9.5, 14, 0), "coast pine": (5.5, 7.8, 50), "birch": (7, 11, 0)}[kind]
    return float(np.random.default_rng(seed + first).uniform(low, high))


def plant(scene, spots):
    """spots: (kind, x, y, z, scale, seed)."""
    if not ASSETS.exists():
        print("NOTE no tree assets, trees left out")
        return 0
    makers = {"pine": (pine, "scots_pine"), "coast pine": (coast_pine, "scots_pine"), "birch": (birch, "silver_birch"), "bush": (bush, "silver_birch")}
    looks = {"scots_pine": ((0.75, 0.72, 0.72), (3.2, 3.1, 2.4)), "silver_birch": ((1.2, 1.25, 1.3), (2.7, 2.7, 2.1))}
    looks = {name: [bark_material(name, bark), leaf_material(name, leaf)] for name, (bark, leaf) in looks.items()}
    kinds = {}
    for kind, (make, species) in makers.items():
        cards, materials = twig_cards(species), looks[species]
        kinds[kind] = [make(seed, cards, materials) for seed in range(6)]
    for kind, x, y, z, scale, seed in spots:
        obj = bpy.data.objects.new(kind, kinds[kind][seed % 6])
        obj.matrix_world = Matrix.Translation((x, y, z - 0.1)) @ Matrix.Rotation(seed * 2.4, 4, "Z") @ Matrix.Scale(scale, 4)
        scene.collection.objects.link(obj)
    return len(spots)
