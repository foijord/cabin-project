"""The forest round the bay: every tree where the survey of 2026 has one, as high and as wide as it is there.

trees.py grows the single pines, birches and bushes near the cabin. Here are the kinds that are only needed further off, and what chooses a kind, a shape and a size for
every measured tree. They are made of the same twig and bark pictures, see trees.py for where those come from.
"""
import math

import bpy
import numpy as np
from mathutils import Matrix

import trees


def _unit(v):
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-9)


def _clumps(build, cards, rng, spots, size, count, scales, lift=0.35):
    """Twigs on the outside of round clumps, the way leaves sit where the light is."""
    for middle, radius in zip(spots, size):
        n = max(8, int(count * radius**2))
        way = _unit(rng.normal(size=(n, 3)) + (0, 0, lift))
        at = middle + way * (radius * rng.uniform(0.72, 1.05, n))[:, None] * (1, 1, 0.8)
        build.twigs(cards, at, way + rng.normal(0, 0.35, (n, 3)), rng.uniform(*scales, n), rng)


def _limb(build, rng, a, b, thick, bend=0.12, sides=5):
    t = np.linspace(0, 1, 6)
    path = np.outer(1 - t, a) + np.outer(t, b) + np.outer(np.sin(t * math.pi), rng.normal(0, bend, 3) * np.linalg.norm(b - a))
    build.limb(path, thick * (1 - 0.75 * t), sides)


def _broad(seed, cards, materials, talls, share, low, clumps, dense, name):
    """A broadleaf tree with a round crown. `share` is half its width next to its height, `low` where the crown begins."""
    rng = np.random.default_rng(seed)
    tall = rng.uniform(*talls)
    wide, build = tall * rng.uniform(*share), trees.Builder()
    foot, middle = tall * low, tall * (0.5 + low / 2)
    deep = (tall - foot) / 2
    fork = np.array([*rng.normal(0, 0.25, 2), tall * (low + 0.16)])
    _limb(build, rng, np.zeros(3), fork, 0.022 * tall, 0.03, 9)
    n = rng.integers(*clumps)
    way = _unit(rng.normal(size=(n, 3)) + (0, 0, 0.25))
    way[0] = 0, 0, 1
    size = wide * rng.uniform(0.34, 0.50, n)
    spots = way * (wide, wide, deep) * (1 - size / wide * 0.75)[:, None] * rng.uniform(0.85, 1.0, (n, 1)) + (fork[0], fork[1], middle)
    for spot in spots:
        _limb(build, rng, fork * (1, 1, rng.uniform(0.75, 1.0)), spot, 0.008 * tall)
    _clumps(build, cards, rng, spots, size, dense, (1.7, 2.7))
    return build.finish(f"{name}{seed}", materials)


def oak(seed, cards, materials):
    return _broad(seed, cards, materials, (9, 12), (0.36, 0.44), 0.20, (17, 23), 78, "oak")


def aspen(seed, cards, materials):
    return _broad(seed + 20, cards, materials, (12, 16), (0.21, 0.27), 0.24, (20, 27), 130, "aspen")


def spruce(seed, cards, materials):
    """A cone down to the ground, its boughs hanging."""
    rng = np.random.default_rng(seed + 40)
    tall = rng.uniform(13, 18)
    wide, build = tall * rng.uniform(0.13, 0.16), trees.Builder()
    steps = np.linspace(0, 1, 10)
    build.limb(np.column_stack([np.zeros(10), np.zeros(10), steps * tall]), 0.011 * tall * (1 - 0.95 * steps) + 0.01, 8)
    height = 0.05 * tall
    while height < tall - 0.2:
        share = 1 - height / tall
        reach, turn = wide * share**0.85 + 0.12, rng.uniform(0, 6.28)
        for k in range(rng.integers(5, 8)):
            angle, length = turn + k * 1.05 + rng.normal(0, 0.15), reach * rng.uniform(0.8, 1.15)
            out = np.array([math.cos(angle), math.sin(angle), 0.0])
            along = np.linspace(0, 1, 5)
            path = np.outer(along * length, out) + np.outer(height - length * (0.45 * along - 0.18 * along**2), (0, 0, 1))
            build.limb(path, 0.02 * (1 - 0.8 * along) * (0.3 + length / 3), 4)
            n = int(9 + 34 * length)
            t = rng.uniform(0.15, 1.05, n)
            side = np.outer(rng.normal(0, 0.16, n) * length * (1.1 - 0.7 * t), np.cross(out, (0, 0, 1)))
            spots = trees.along_path(t, along, path) + side + np.outer(rng.uniform(-0.20, 0.03, n), (0, 0, 1))
            build.twigs(cards, spots, out + side * 1.5 + np.outer(rng.uniform(-0.7, 0.05, n), (0, 0, 1)), rng.uniform(2.0, 3.0, n), rng)
        height += rng.uniform(0.34, 0.52) * (0.6 + 0.6 * share)
    return build.finish(f"spruce{seed}", materials)


def juniper(seed, cards, materials):
    rng = np.random.default_rng(seed + 60)
    tall, build = rng.uniform(1.6, 2.6), trees.Builder()
    wide = tall * rng.uniform(0.20, 0.30)
    n = 900
    high = rng.uniform(0.03, 1, n)
    angle, r = rng.uniform(0, 6.28, n), wide * np.sin(np.pi * np.clip(0.12 + 0.86 * high, 0, 1)) ** 0.6 * rng.uniform(0.6, 1.05, n)
    out = np.column_stack([np.cos(angle), np.sin(angle), np.zeros(n)])
    build.limb(np.array([[0, 0, 0], [0, 0, tall * 0.9]]), np.array([0.05, 0.01]), 5)
    build.twigs(cards, out * r[:, None] + np.outer(high * tall, (0, 0, 1)), out * 0.5 + (0, 0, 1.0), rng.uniform(1.6, 2.6, n), rng)
    return build.finish(f"juniper{seed}", materials)


def far_pine(seed, cards, materials):
    return trees.pine(seed + 70, cards, materials, (9.5, 13), (0.16, 0.34), 3.0)


def tall_pine(seed, cards, materials):
    return trees.pine(seed + 80, cards, materials, (15, 19), (0.32, 0.50), 3.3)


# the maker, whose twigs, and how many different ones there are
KINDS = {"far pine": (far_pine, "scots_pine", 4), "tall pine": (tall_pine, "scots_pine", 4), "low pine": (trees.coast_pine, "scots_pine", 3), "spruce": (spruce, "norway_spruce", 3),
         "oak": (oak, "grey_alder", 4), "aspen": (aspen, "grey_alder", 3), "far birch": (trees.birch, "silver_birch", 3), "far bush": (trees.bush, "silver_birch", 3), "juniper": (juniper, "juniper", 2)}
LOOKS = {"scots_pine": ((0.75, 0.72, 0.72), (2.7, 2.5, 1.45)), "silver_birch": ((1.2, 1.25, 1.3), (1.75, 1.75, 1.15)), "grey_alder": ((0.8, 0.8, 0.8), (2.3, 2.2, 1.3)), "norway_spruce": ((0.8, 0.75, 0.7), (1.6, 1.6, 1.1)), "juniper": ((0.8, 0.8, 0.8), (2.6, 2.5, 1.7))}


def own_tone(mat):
    """Every tree in a tone of its own: the colour of its object is laid over that of its leaves."""
    tree = mat.node_tree
    source = next(n for n in tree.nodes if n.type == "HUE_SAT").outputs["Color"]
    info, over = tree.nodes.new("ShaderNodeObjectInfo"), tree.nodes.new("ShaderNodeMix")
    over.data_type, over.blend_type, over.clamp_result = "RGBA", "MULTIPLY", False
    over.inputs["Factor"].default_value = 1
    ends = [link.to_socket for link in source.links]
    tree.links.new(source, over.inputs["A"])
    tree.links.new(info.outputs["Color"], over.inputs["B"])
    for end in ends:
        tree.links.new(over.outputs["Result"], end)
    return mat


def choose(rows, leaf, tone, by_eye=False):
    """A kind, a shape, two scales and a tone for every tree. Rows are x, y, foot, height and half width; `leaf` is how green it was in the spring, when broadleaf trees are bare."""
    rng = np.random.default_rng(31)
    height, wide = rows[:, 3], rows[:, 4]
    chance, green = rng.uniform(size=len(rows)), leaf > 0.05
    slim = wide / np.maximum(height, 0.1)
    light = tone @ np.array([0.2126, 0.7152, 0.0722])
    kind = np.select(
        [green & (height < 3.2) & (slim < 0.55), green & (height < 8.5), green & (light < 0.050) & (slim < 0.27) & (height > 9), green & (height < 14.5), green,
         height < 3.6, slim > 0.37, (height > 12) & (chance < 0.65), chance < 0.40],
        ["juniper", "low pine", "spruce", "far pine", "tall pine", "far bush", "oak", "aspen", "far birch"], "oak")
    usual = np.median(light[green & (height > 5)]) if (green & (height > 5)).any() else 0.05
    shade = np.where(green, np.clip(light / usual, 0.5, 2.0) ** 0.45, rng.uniform(0.82, 1.18, len(rows)))
    warm = np.where(green, np.clip((tone[:, 0] / tone[:, 1]) / np.median((tone[:, 0] / tone[:, 1])[green]), 0.8, 1.25) ** 0.7, rng.uniform(0.86, 1.14, len(rows)))
    if by_eye:
        shade, warm = rng.uniform(0.85, 1.15, len(rows)), rng.uniform(0.92, 1.08, len(rows))
    return kind, np.column_stack([shade * warm, shade, shade / warm**0.5])


def plant(scene, rows, leaf, tone, by_eye=False, finish=None, more=()):
    """Puts them up. `finish` is done to every material once, and `more` are single ones whose kind is known: kind, x, y, foot, height and half width. Returns how many there are of each kind."""
    if not trees.ASSETS.exists():
        print("NOTE no tree assets, the forest round the bay is left out")
        return {}
    kind, colour = choose(rows, leaf, tone, by_eye)
    if more:
        kind, rows = np.concatenate([kind, [q[0] for q in more]]), np.concatenate([rows, np.array([q[1:] for q in more], "f4")])
        colour = np.concatenate([colour, np.ones((len(more), 3))])
    looks = {name: [trees.bark_material(name, bark), own_tone(trees.leaf_material(name, leaf_))] for name, (bark, leaf_) in LOOKS.items()}
    for name, pair in looks.items():
        for mat, what in zip(pair, ("bark", "twigs")):
            mat.name = f"far {name} {what}"
            if finish:
                finish(mat)
    rng, made = np.random.default_rng(32), {}
    for name, (make, species, count) in KINDS.items():
        shapes = []
        for seed in range(count):
            mesh = make(seed, trees.twig_cards(species), looks[species])
            at = np.empty(len(mesh.vertices) * 3, "f4")
            mesh.vertices.foreach_get("co", at)
            at = at.reshape(-1, 3)
            shapes.append((mesh, float(at[:, 2].max()), float(np.quantile(np.hypot(at[:, 0], at[:, 1]), 0.97))))
        for i in np.flatnonzero(kind == name):
            x, y, foot, height, wide = (float(v) for v in rows[i])
            mesh, tall, reach = shapes[min(range(count), key=lambda k: abs(math.log(shapes[k][2] / shapes[k][1] * height / wide)) + 0.5 * rng.uniform())]
            up = height / tall
            out = min(max(wide / reach, 0.70 * up), 1.40 * up)
            obj = bpy.data.objects.new(name, mesh)
            obj.matrix_world = Matrix.Translation((x, y, foot - 0.1)) @ Matrix.Rotation(float(rng.uniform(0, 6.28)), 4, "Z") @ Matrix.Diagonal((out, out, up, 1))
            obj.color = (*colour[i].tolist(), 1)
            scene.collection.objects.link(obj)
        made[name] = int((kind == name).sum())
    return made
