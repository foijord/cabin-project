"""The new cabin, built from the rooms in new_cabin.json: walls with real openings, floors, furniture and the loft.

x runs across the cabin and t along it, from the sea front to the back. d is how far something stands out from the
outer face of a wall: -0.30 is the inside face. All heights are above the floor.
"""
import json
import math
import os
import random
from pathlib import Path

PLAN = json.loads(Path(os.environ.get("CABIN_PLAN") or Path(__file__).resolve().parent / "new_cabin.json").read_text())  # CABIN_PLAN: another file, to try something out
HALF, LONG, WALL, CEILING, LOFT, STORAGE = (PLAN[k] for k in ("half", "long", "wall", "ceiling", "loft", "storage"))
OUT, SLOPE, EAVE = HALF + WALL, math.tan(math.radians(PLAN["pitch"])), PLAN["eave"]
RIDGE = EAVE + OUT * SLOPE
PLANS = {"plan": (-7.4, -15.6, 6.2, 5.6), "plan-hems": (-4.4, -14.6, 4.4, -2.4), "plan-storage": (-6.3, -1.3, 6.2, 5.75)}  # x0, y0, x1, y1 of the floor plans, in the axes of today's cabin
SECTION = (-0.201, -17.6, 0.3, 9.6, 9.0)  # the slice: x of the plane, then y0, z0, y1, z1 of the picture, z above the sea
GLASS, DOORS, BAND, POSTS = (PLAN["front"][k] for k in ("half", "doors", "band", "posts"))  # half the width of the glass front, the top of its doors, the foot of the gable glass, its posts
ROOF, OVER, RAIL = PLAN["roof"], PLAN["overhang"], PLAN["rail"]
PANS = 0.054  # how thick the steel pans on the roof are, with the lip of every row
HEAD = 1.80  # the top of the doors in the storage, and the underside of its roof there


def roof(x):
    """The underside of the roof slab, where the walls end."""
    return RIDGE - SLOPE * abs(x) - 0.10


def lining(x):
    """The sloping ceiling inside, below the whole thickness of the roof."""
    return RIDGE - SLOPE * abs(x) - ROOF / math.cos(math.radians(PLAN["pitch"]))


def levels(boards):
    """Heights above the sea of the deck, the cabin floor and the storage floor, from the boards of today's terrace. They go up and down together: there is no step out to the deck, and the storage keeps its height."""
    deck = boards + PLAN["deck"]["lift"]
    return deck, deck + 0.03, deck - PLAN["deck"]["thick"] - STORAGE["height"]


def materials(Mat, boards, rail_glass, srgb):
    def flat(name, color, rough=0.6):
        return Mat(name, color, rough).mat

    def cloth(name, dark, light):
        m = Mat(name, rough=0.95)
        weave = m.noise(260, 2, 0.6)
        return m.color(m.ramp(weave, (0.3, dark), (0.7, light))).bump(weave, 0.25, 0.004).mat

    def tiles():
        m = Mat("bath tiles", rough=0.35)
        joint = m.math("MULTIPLY", m.seams("X", 0.30, 0.0025), m.seams("Y", 0.30, 0.0025))
        return m.color(m.mix(joint, (*srgb("#c9c9c4"), 1), m.ramp(m.noise(2.2, 6), (0.3, "#6f7779"), (0.7, "#848c8d")))).bump(joint, 0.4, 0.004).mat

    lamp = Mat("lamp", "#ffffff")
    lamp.bsdf.inputs["Emission Color"].default_value, lamp.bsdf.inputs["Emission Strength"].default_value = (1.0, 0.86, 0.68, 1), 6.0
    shade = Mat("lit shade", "#efe2c8", 0.9)
    shade.bsdf.inputs["Emission Color"].default_value, shade.bsdf.inputs["Emission Strength"].default_value = (1.0, 0.78, 0.52, 1), 2.2
    glow = {}
    for name, color, strength in (("embers", (1.0, 0.16, 0.02, 1), 2.6), ("flame", (1.0, 0.36, 0.06, 1), 3.2)):
        glow[name] = Mat(name, "#200a04", 0.9)
        glow[name].bsdf.inputs["Emission Color"].default_value, glow[name].bsdf.inputs["Emission Strength"].default_value = color, strength
    soil = Mat("earth", "#000000", 1.0)  # lit from within, since the ground in front of a slice keeps the daylight away
    soil.bsdf.inputs["Emission Color"].default_value, soil.bsdf.inputs["Emission Strength"].default_value = (*srgb("#7b6a55"), 1), 1.0
    return {
        "lamp": lamp.mat, "lit shade": shade.mat, **{name: m.mat for name, m in glow.items()}, "firebrick": flat("firebrick", "#39312b", 0.9), "mortar": flat("mortar", "#55524c", 0.95),
        "oak": boards("oak", "#b3956d", "#cdb38c", 0.18, "X", 0.0015, 0.45),
        "panel": boards("panel", "#e4e0d6", "#efece4", 0.14, "X", 0.0018, 0.6),
        "pine": boards("pine", "#dccaa9", "#e9dbc0", 0.12, "X", 0.002, 0.55),
        "wood": flat("wood", "#d2b68e", 0.5), "cabinet": flat("cabinet", "#59675f", 0.45), "worktop": flat("worktop", "#cbc5b9", 0.3), "slate": flat("slate", "#3b3c3d", 0.4),
        "wardrobe": flat("wardrobe", "#dcd8cd", 0.5), "ceramic": flat("ceramic", "#f1f1ee", 0.12), "steel": flat("steel", "#8d9194", 0.3), "mirror": flat("mirror", "#a3aaad", 0.05),
        "sofa": cloth("sofa", "#66757a", "#7d8c90"), "linen": cloth("linen", "#dedad0", "#f0ede6"), "duvet": cloth("duvet", "#8fa3ad", "#a9bac2"),
        "rug": cloth("rug", "#b9ad98", "#d3c9b6"), "bath tiles": tiles(), "cut": flat("cut", "#2a2d31", 0.9),
        "teal": flat("teal", "#2f7f95", 0.4), "coral": flat("coral", "#c4483e", 0.5), "mustard": flat("mustard", "#d3a32f", 0.6), "crate": flat("crate", "#5f6a70", 0.6),
        "earth": soil.mat, "fibre cement": flat("fibre cement", "#c3c2bc", 0.8), "tank": flat("tank", "#a7b4b8", 0.4),
        "sewer": flat("sewer", "#c25a1c", 0.5), "pressure": flat("pressure", "#7d35b5", 0.5), "water pipe": flat("water pipe", "#1f86d6", 0.5),
        "clear": rail_glass("clear glass", (0.97, 0.985, 0.98)),
    }


class Builder:
    """Shapes in the axes of a building, with t = 0 at y = `sea`. With `cut`, everything above that height is left out."""

    def __init__(self, frame, sea, floor, tools, cut=None):
        self.f, self.sea, self.floor, self.cut = frame, sea, floor, cut
        self.add_mesh, self.gable, self._tube = tools

    def at(self, x, t, z):
        return x, self.sea - t, self.floor + z

    def box(self, name, x0, t0, x1, t1, z0, z1, mat, cap=False):
        if self.cut is not None and z0 >= self.cut - 1e-6:
            return
        top = z1 if self.cut is None else min(z1, self.cut)
        self.f.box(name, self.at(x0, t1, z0), self.at(x1, t0, top), mat)
        if cap and top < z1:
            self.f.box("cut", self.at(x0, t1, top), self.at(x1, t0, top + 0.004), "cut")

    def soft(self, name, x0, t0, x1, t1, z0, z1, mat, r=0.03):
        """A box with rounded edges."""
        if self.cut is not None and z0 >= self.cut - 1e-6:
            return
        z1 = z1 if self.cut is None else min(z1, self.cut)
        ring = (x0, t1), (x1, t1), (x1, t0), (x0, t0)
        obj = self.add_mesh(name, [self.f(*self.at(x, t, z)) for z in (z0, z1) for x, t in ring],
                            [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], mat, smooth=True)
        edge = obj.modifiers.new("round", "BEVEL")
        edge.width, edge.segments, edge.harden_normals = min(r, 0.49 * min(x1 - x0, t1 - t0, z1 - z0)), 3, True

    def pipe(self, name, x, t, z0, z1, r, mat, sides=20):
        ring = [(x + r * math.cos(k * math.tau / sides), t - r * math.sin(k * math.tau / sides)) for k in range(sides)]
        if self.cut is not None:
            if z0 >= self.cut:
                return
            z1 = min(z1, self.cut)
        faces = [tuple(range(sides))[::-1], tuple(range(sides, 2 * sides))] + [(k, (k + 1) % sides, sides + (k + 1) % sides, sides + k) for k in range(sides)]
        self.add_mesh(name, [self.f(*self.at(a, b, z)) for z in (z0, z1) for a, b in ring], faces, mat)

    def tube(self, name, points, r, mat):
        """A round pipe with its middle along these points (x, t, z)."""
        if self.cut is None or max(z for _, _, z in points) + r < self.cut:
            self._tube(name, [self.f(*self.at(*p)) for p in points], r, mat)

    def prism(self, name, ring, t0, t1, mat):
        """A piece of a gable wall: a ring of (x, z), counter-clockwise from behind, between t0 and t1."""
        if self.cut is not None:
            kept = []
            for a, b in zip(ring, ring[1:] + ring[:1]):
                if a[1] <= self.cut:
                    kept.append(a)
                if (a[1] - self.cut) * (b[1] - self.cut) < 0:
                    s = (self.cut - a[1]) / (b[1] - a[1])
                    kept.append((a[0] + s * (b[0] - a[0]), self.cut))
            ring = kept
        if len(ring) < 3:
            return
        n, verts, uvs, faces = len(ring), [], [], []
        for t, order in ((t1, ring), (t0, ring[::-1])):
            faces.append(tuple(range(len(verts), len(verts) + n)))
            verts += [self.f(*self.at(x, t, z)) for x, z in order]
            uvs += order
        for a, b in zip(ring, ring[1:] + ring[:1]):
            faces.append(tuple(range(len(verts), len(verts) + 4)))
            verts += [self.f(*self.at(*p)) for p in ((a[0], t0, a[1]), (b[0], t0, b[1]), (b[0], t1, b[1]), (a[0], t1, a[1]))]
            uvs += [(t0, a[1]), (t0, b[1]), (t1, b[1]), (t1, a[1])]
        self.add_mesh(name, verts, faces, mat, uvs)

    def column(self, name, ring, z0, z1, mat, cap=False):
        """An upright piece with the outline `ring` of (x, t). In one piece, so that no joint shows round a corner. Its foot and its top can follow t."""
        foot, full = (z if callable(z) else lambda t, z=z: z for z in (z0, z1))
        cut, n = 99 if self.cut is None else self.cut, len(ring)
        if min(foot(t) for _, t in ring) >= cut - 1e-6:
            return
        top = lambda t: min(full(t), cut)
        verts, uvs, faces, run = [], [], [], 0.0
        for z, order in ((foot, ring), (top, ring[::-1])):
            faces.append(tuple(range(len(verts), len(verts) + n)))
            verts += [self.f(*self.at(x, t, z(t))) for x, t in order]
            uvs += order
        for a, b in zip(ring, ring[1:] + ring[:1]):
            long, corners = math.dist(a, b), ((a, foot, 0), (b, foot, 1), (b, top, 1), (a, top, 0))
            faces.append(tuple(range(len(verts), len(verts) + 4)))
            verts += [self.f(*self.at(*p, z(p[1]))) for p, z, _ in corners]
            uvs += [(run + long * far, z(p[1])) for p, z, far in corners]
            run += long
        self.add_mesh(name, verts, faces, mat, uvs)
        if cap and any(full(t) > cut for _, t in ring):
            self.add_mesh("cut", [self.f(*self.at(x, t, cut + 0.004)) for x, t in ring], [tuple(range(n))], "cut")

    def lathe(self, name, x, t, z, profile, mat, sides=24):
        """Something round: a line of (radius, height) turned about the upright line through x, t."""
        if self.cut is not None and z + max(h for _, h in profile) > self.cut:
            return
        turn = [(math.cos(k * math.tau / sides), math.sin(k * math.tau / sides)) for k in range(sides)]
        verts = [self.f(*self.at(x + max(r, 0.001) * a, t + max(r, 0.001) * b, z + h)) for r, h in profile for a, b in turn]
        faces = [(i * sides + k, i * sides + (k + 1) % sides, (i + 1) * sides + (k + 1) % sides, (i + 1) * sides + k) for i in range(len(profile) - 1) for k in range(sides)]
        self.add_mesh(name, verts, faces, mat, smooth=True)

    def leaves(self, name, x, t, z, long, count, wide, mat, seed, droop=1.0):
        """Leaves that grow from one place and bend over, more so with more `droop`."""
        if self.cut is not None and z + long > self.cut:
            return
        chance = random.Random(seed)
        verts, faces = [], []
        for k in range(count):
            way, up, far = 2.4 * k + chance.uniform(-0.3, 0.3), chance.uniform(0.75, 1.25), long * chance.uniform(0.65, 1.0)
            a, b, r, h, first = math.cos(way), math.sin(way), 0.01, 0.0, len(verts)
            for n in range(6):
                half = wide / 2 * (0.35, 0.8, 1.0, 0.9, 0.6, 0.05)[n]
                verts += [self.f(*self.at(x + r * a - s * half * b, t + r * b + s * half * a, z + h)) for s in (-1, 1)]
                lean = up - droop * 0.42 * n
                r, h = r + far / 5 * math.cos(lean), h + far / 5 * math.sin(lean)
            faces += [(first + 2 * n, first + 2 * n + 1, first + 2 * n + 3, first + 2 * n + 2) for n in range(5)]
        self.add_mesh(name, verts, faces, mat, smooth=True)

    def place(self, box, back):
        """Boxes given as u from the back edge outward and v along it."""
        x0, t0, x1, t1 = box

        def spot(u0, u1, v0, v1):
            if back[0] == "t":
                a, b = (t0 + u0, t0 + u1) if back[1] == "-" else (t1 - u1, t1 - u0)
                return x0 + v0, a, x0 + v1, b
            a, b = (x0 + u0, x0 + u1) if back[1] == "-" else (x1 - u1, x1 - u0)
            return a, t0 + v0, b, t0 + v1

        deep, wide = (t1 - t0, x1 - x0) if back[0] == "t" else (x1 - x0, t1 - t0)
        return spot, deep, wide

    def hull(self, name, box, low, high, mat, power):
        """A kayak or a board along x: pointed ends, round sides."""
        x0, t0, x1, t1 = box
        rings, sides = 29, 16
        verts, faces = [], []
        for i in range(rings):
            s = 2 * i / (rings - 1) - 1
            full = max(0.02, 1 - abs(s) ** power) ** 0.75
            for k in range(sides):
                a = k * math.tau / sides
                tall = (high - low) / 2 * full**0.5
                verts.append(self.f(*self.at((x0 + x1) / 2 + s * (x1 - x0) / 2, (t0 + t1) / 2 + (t1 - t0) / 2 * full * math.cos(a), (low + high) / 2 + tall * math.sin(a) + 0.06 * abs(s) ** 3)))
        for i in range(rings - 1):
            faces += [(i * sides + k, i * sides + (k + 1) % sides, (i + 1) * sides + (k + 1) % sides, (i + 1) * sides + k) for k in range(sides)]
        faces += [tuple(range(sides))[::-1], tuple(range((rings - 1) * sides, rings * sides))]
        self.add_mesh(name, verts, faces, mat, smooth=True)


class Cabin(Builder):
    """The cabin itself. With `cut` the roof is left out too."""

    def wall_spot(self, side, a0, a1, d0, d1):
        """x0, t0, x1, t1 of a stretch a0 to a1 along a wall, from d0 to d1 out."""
        if side == "west":
            return -OUT - d1, a0, -OUT - d0, a1
        if side == "east":
            return OUT + d0, a0, OUT + d1, a1
        return (a0, LONG + WALL + d0, a1, LONG + WALL + d1) if side == "back" else (a0, -WALL - d1, a1, -WALL - d0)

    # ---- the shell ----
    def long_wall(self, side):
        holes = PLAN["openings"][side]
        for d0, d1, a, b, foot, top, mat in ((-0.15, 0.0, -WALL, LONG + WALL, -0.20, roof(OUT), "weathered"), (-WALL, -0.15, 0.0, LONG, 0.0, lining(HALF) + 0.02, "panel")):
            for hole in holes + [{"from": b, "to": b}]:
                self.box("wall", *self.wall_spot(side, a, hole["from"], d0, d1), foot, top, mat, True)
                if hole["to"] > hole["from"]:
                    self.box("wall", *self.wall_spot(side, hole["from"], hole["to"], d0, d1), foot, hole["sill"], mat)
                    self.box("wall", *self.wall_spot(side, hole["from"], hole["to"], d0, d1), hole["head"], top, mat, True)
                a = hole["to"]

    def end_wall(self, t0, t1, mat, foot, top, holes):
        """A gable wall as upright strips, open where the holes are."""
        edges = sorted({-OUT + 0.15, OUT - 0.15, 0.0, *[h[k] for h in holes for k in (0, 1)]})
        for a, b in zip(edges, edges[1:]):
            low = foot
            for sill, head in [*sorted(h[2:] for h in holes if h[0] <= a and h[1] >= b), (None, None)]:
                left, right = (sill, sill) if sill is not None else (top(a), top(b))
                self.prism("gable wall", [(a, low), (b, low), (b, right), (a, left)], t0, t1, mat)
                if self.cut is not None and low < self.cut < min(left, right):
                    self.f.box("cut", self.at(a, t1, self.cut), self.at(b, t0, self.cut + 0.004), "cut")
                low = head

    def window(self, side, hole):
        a, b, low, high = hole["from"], hole["to"], hole["sill"], hole["head"]
        for u0, u1, z0, z1 in ((a - 0.03, a + 0.02, low - 0.03, high + 0.03), (b - 0.02, b + 0.03, low - 0.03, high + 0.03), (a, b, low - 0.03, low + 0.02), (a, b, high - 0.02, high + 0.03)):
            self.box("casing", *self.wall_spot(side, u0, u1, -0.17, 0.03), z0, z1, "black")
        if hole.get("door"):
            self.box("front door", *self.wall_spot(side, a + 0.02, b - 0.02, -0.12, -0.06), low + 0.02, high - 0.02, "cabinet")
            self.box("grip", *self.wall_spot(side, b - 0.14, b - 0.11, -0.06, 0.0), 0.85, 1.25, "steel")
            self.box("front door inside", *self.wall_spot(side, a + 0.02, b - 0.02, -0.135, -0.12), low + 0.02, high - 0.02, "white")
            for u0, u1, z0, z1, out in ((a + 0.14, b - 0.14, 0.20, 0.92, 0.004), (a + 0.14, b - 0.14, 1.10, 1.92, 0.004)):  # two raised panels
                self.box("front door inside", *self.wall_spot(side, u0, u1, -0.135 - out, -0.135), z0, z1, "white")
            self.box("handle", *self.wall_spot(side, b - 0.13, b - 0.10, -0.185, -0.135), 1.0, 1.02, "steel")
            self.box("handle", *self.wall_spot(side, b - 0.24, b - 0.10, -0.185, -0.170), 1.0, 1.02, "steel")
            self.box("lock", *self.wall_spot(side, b - 0.135, b - 0.095, -0.145, -0.135), 1.14, 1.18, "steel")
            return
        stops = [a + 0.02, *hole.get("split", []), b - 0.02]
        for p, q in zip(stops, stops[1:]):
            for u0, u1, z0, z1 in ((p, p + 0.05, low + 0.02, high - 0.02), (q - 0.05, q, low + 0.02, high - 0.02), (p, q, low + 0.02, low + 0.07), (p, q, high - 0.07, high - 0.02)):
                self.box("sash", *self.wall_spot(side, u0, u1, -0.13, -0.07), z0, z1, "black")
            self.box("pane", *self.wall_spot(side, p + 0.05, q - 0.05, -0.104, -0.096), low + 0.07, high - 0.07, "clear")
        if low > 0.3:
            self.box("sill", *self.wall_spot(side, a, b, -WALL - 0.03, -0.17), low - 0.01, low + 0.02, "wood")

    def shell(self):
        whole = self.cut is None
        for low, high in ((-1.42, -0.45), (-0.45, -0.18)):  # what shows above the ground is a piece of its own, or web_model.py may take it for hidden
            self.box("foundation", -OUT + 0.06, -WALL + 0.06, OUT - 0.06, LONG + WALL - 0.06, low, high, "concrete")
        self.box("floor", -HALF - 0.1, -0.1, HALF + 0.1, LONG + 0.1, -0.18, 0.0, "oak")
        for side in ("west", "east"):
            self.long_wall(side)
            for hole in PLAN["openings"][side]:
                self.window(side, hole)
        back = [(h["from"], h["to"], h["sill"], h["head"]) for h in PLAN["openings"]["back"]] + [tuple(LOFT["window"])]
        self.end_wall(LONG + 0.15, LONG + WALL, "weathered", -0.20, roof, back)
        self.end_wall(LONG, LONG + 0.15, "panel", 0.0, lining, back)
        for a, b, low, high in back:
            self.window("back", {"from": a, "to": b, "sill": low, "head": high})
        # the glass front: four doors, and the gable open above them
        crown = lambda x: lining(x) - 0.06
        for t0, t1, mat, foot, top in ((-WALL, -0.15, "weathered", -0.20, roof), (-0.15, 0.0, "panel", 0.0, lining)):
            for a, b in ((-OUT + 0.15, -GLASS - 0.05), (GLASS + 0.05, OUT - 0.15)):
                self.prism("front wall", [(a, foot), (b, foot), (b, top(b)), (a, top(a))], t0, t1, mat)
                if self.cut is not None:
                    self.f.box("cut", self.at(a, t1, self.cut), self.at(b, t0, self.cut + 0.004), "cut")
            for a, b in ((-GLASS - 0.05, 0.0), (0.0, GLASS + 0.05)):
                self.prism("front wall", [(a, crown(a)), (b, crown(b)), (b, top(b)), (a, top(a))], t0, t1, mat)
        self.box("front sill", *self.wall_spot("front", -GLASS - 0.05, GLASS + 0.05, -WALL, 0.0), -0.20, 0.0, "weathered")
        for x, wide in POSTS:
            self.box("post", *self.wall_spot("front", x - wide / 2, x + wide / 2, -0.20, 0.02), 0.0, crown(x) + 0.02, "black", True)
        self.box("band", *self.wall_spot("front", -GLASS, GLASS, -0.18, 0.02), DOORS, BAND, "black")
        for (a, u), (b, w) in zip(POSTS, POSTS[1:]):
            a, b = a + u / 2, b - w / 2
            for u0, u1, z0, z1 in ((a, a + 0.06, 0.02, DOORS), (b - 0.06, b, 0.02, DOORS), (a, b, 0.02, 0.10), (a, b, DOORS - 0.06, DOORS)):
                self.box("sash", *self.wall_spot("front", u0, u1, -0.13, -0.07), z0, z1, "black")
            self.box("pane", *self.wall_spot("front", a + 0.06, b - 0.06, -0.104, -0.096), 0.10, DOORS - 0.06, "clear")
            if whole:
                t = -WALL + 0.10
                self.f.panel("gable glass", [self.at(b, t, BAND), self.at(a, t, BAND), self.at(a, t, crown(a)), self.at(b, t, crown(b))], "clear")
                self.f.beam("gable frame", self.at(a - 0.05, t - 0.05, crown(a - 0.05) - 0.03), self.at(b + 0.05, t - 0.05, crown(b + 0.05) - 0.03), 0.16, 0.07, "black")
        if whole:
            over = OUT + OVER["side"]
            top = self.floor + RIDGE - (PANS + 0.025) / math.cos(math.radians(PLAN["pitch"]))  # the middle of the 5 cm roof shell, so that the steel pans on it reach up to RIDGE
            low = top - over * SLOPE
            self.gable(self.f, "new cabin", top, (self.sea - LONG - WALL - OVER["back"], self.sea + WALL + OVER["front"]), (-over, low), (over, low), "black", "black", thick=0.05, board=0.26, under="weathered",
                       walls=(OUT - 0.10, self.sea - LONG - WALL + 0.10, self.sea + WALL - 0.10),
                       steel=[(way, self.sea - t, way * (OUT + 0.045), self.floor + foot) for way, t, foot in ((1, LONG + 0.1, -0.30), (-1, LONG + 0.1, -0.30), (1, 0.05, -0.55))])
            for s in (-1, 1):
                corners = (0, 0), (s * (HALF + 0.05), 0), (s * (HALF + 0.05), LONG), (0, LONG)
                self.f.panel("ceiling", [self.at(x, t, lining(x)) for x, t in corners], "pine")
                body = [(0, lining(0) + 0.01), (s * (OUT - 0.15), lining(OUT - 0.15) + 0.01), (s * (OUT - 0.15), roof(OUT - 0.15) - 0.01), (0, roof(0) - 0.01)]
                self.prism("insulation", body[:: s], -0.14, LONG + 0.14, "panel")
            self.box("ridge beam", -0.07, 0, 0.07, LOFT["from"], lining(0) - 0.32, lining(0) + 0.02, "wood")

    # ---- inside ----
    def partitions(self):
        for wall in PLAN["partitions"]:
            x0, t0, x1, t1 = wall["box"]
            across = x1 - x0 < t1 - t0  # the wall runs along t
            lo, hi, near, far = (t0, t1, x0, x1) if across else (x0, x1, t0, t1)
            spot = (lambda a, b, c, d: (c, a, d, b)) if across else (lambda a, b, c, d: (a, c, b, d))
            for door in [*wall.get("doors", []), {"from": hi, "to": hi}]:
                a, b = door["from"], door["to"]
                self.box("partition", *spot(lo, a, near, far), 0.0, CEILING, "panel", True)
                if b > a:
                    self.box("partition", *spot(a, b, near, far), 2.04, CEILING, "panel", True)
                    for u0, u1, z0, z1 in ((a - 0.05, a + 0.01, 0, 2.09), (b - 0.01, b + 0.05, 0, 2.09), (a, b, 2.03, 2.09)):
                        self.box("door frame", *spot(u0, u1, near - 0.012, far + 0.012), z0, z1, "white")
                    hinge, wide = (a + 0.01, a + 0.05) if door["hinge"] == "from" else (b - 0.05, b - 0.01), b - a - 0.02
                    c, d = (far, far + wide) if door["into"] > 0 else (near - wide, near)
                    self.box("door", *spot(*hinge, c, d), 0.01, 2.02, "white")
                    grip = d - 0.09 if door["into"] > 0 else c + 0.09
                    self.box("handle", *spot(hinge[0] - 0.04, hinge[1] + 0.04, grip - 0.06, grip + 0.06), 1.0, 1.02, "steel")
                lo = b
        bath = next(room["ring"] for room in PLAN["rooms"] if room["name"] == "Bathroom")
        x0, t0, x1, t1 = (pick(p[k] for p in bath) for pick, k in ((min, 0), (min, 1), (max, 0), (max, 1)))
        self.box("bathroom floor", x0, t0, x1, t1, 0.0, 0.006, "bath tiles")

    def loft(self):
        t = LOFT["from"]
        self.box("loft floor", -HALF, t, HALF, LONG, CEILING, LOFT["floor"] - 0.02, "panel")
        self.box("loft floor", -HALF, t - 0.02, HALF, LONG, LOFT["floor"] - 0.02, LOFT["floor"], "oak")
        self.box("loft edge", -HALF, t - 0.02, HALF, t, CEILING - 0.02, LOFT["floor"] - 0.02, "wood")
        gap, step = (PLAN["ladder"][0] - 0.02, PLAN["ladder"][2] + 0.02), 0.11
        for k in range(-round(2.9 / step), round(2.9 / step) + 1):  # upright bars, too close together to climb or fall through
            x = k * step
            if not gap[0] < x < gap[1]:
                self.box("bar", x - 0.012, t, x + 0.012, t + 0.024, LOFT["floor"], min(LOFT["floor"] + RAIL - 0.04, lining(x) - 0.02), "wood")
        reach = (lining(0) - LOFT["floor"] - RAIL - 0.01) / SLOPE
        for a, b in ((-reach, gap[0]), (gap[1], reach)):
            self.box("rail", a, t - 0.01, b, t + 0.035, LOFT["floor"] + RAIL - 0.04, LOFT["floor"] + RAIL, "wood")
        for x0, t0, x1, t1 in PLAN["loft_mattresses"]:
            self.soft("mattress", x0, t0, x1, t1, LOFT["floor"], LOFT["floor"] + 0.14, "linen", 0.04)
            inner = x1 > 0
            a, b = (x0 + 0.62, x1 - 0.02) if inner else (x0 + 0.02, x1 - 0.62)
            self.soft("duvet", a, t0 + 0.02, b, t1 - 0.02, LOFT["floor"] + 0.12, LOFT["floor"] + 0.21, "duvet", 0.04)
            a = x0 + 0.08 if inner else x1 - 0.50
            self.soft("pillow", a, t0 + 0.12, a + 0.42, t1 - 0.12, LOFT["floor"] + 0.13, LOFT["floor"] + 0.24, "linen", 0.05)
        if self.cut is None:  # the hall, the corridor and the bathroom get little daylight, so their lamps are on
            self.box("hems lamp", -0.025, LOFT["lamp"][0], 0.025, LOFT["lamp"][1], lining(0) - 0.034, lining(0) - 0.014, "lamp")
            for x, t in PLAN["ceiling_lamps"]:
                self.pipe("ceiling lamp", x, t, CEILING - 0.05, CEILING, 0.17, "lamp", 24)
        x0, foot, x1, top = PLAN["ladder"]
        rise = LOFT["floor"] + 0.75
        lean = lambda z: foot + (top - 0.02 - foot) * z / LOFT["floor"]
        if self.cut is None or self.cut > LOFT["floor"]:
            for x in (x0 + 0.02, x1 - 0.02):
                self.f.beam("ladder", self.at(x, lean(0), 0), self.at(x, lean(rise), rise), 0.035, 0.09, "wood")
        else:
            for x in (x0 + 0.02, x1 - 0.02):
                self.f.beam("ladder", self.at(x, lean(0), 0), self.at(x, lean(self.cut), self.cut), 0.035, 0.09, "wood")
        for k in range(1, 10):
            z = LOFT["floor"] * k / 10
            self.box("tread", x0 + 0.03, lean(z) - 0.03, x1 - 0.03, lean(z) + 0.09, z - 0.025, z, "wood")

    def fire(self):
        x0, t0, x1, t1 = PLAN["stove"]
        x, t = (x0 + x1) / 2, (t0 + t1) / 2
        self.box("hearth", x0 - 0.25, t0 - 0.50, x1 + 0.25, 5.65, 0.0, 0.012, "slate")
        self.box("fire wall", x0 - 0.25, 5.60, x1 + 0.25, 5.65, 0.0, 1.9, "slate")
        self.soft("stove", x0, t0, x1, t1, 0.14, 1.02, "black", 0.015)
        self.box("stove foot", x0 + 0.08, t0 + 0.08, x1 - 0.08, t1 - 0.06, 0.0, 0.15, "black")
        self.box("stove window", x0 + 0.075, t0 - 0.016, x1 - 0.09, t0 - 0.012, 0.50, 0.84, "glass")
        self.box("stove door", x0 + 0.03, t0 - 0.012, x1 - 0.03, t0, 0.44, 0.90, "slate")
        self.tube("stove grip", [(x1 - 0.055, t0 - 0.012, 0.62), (x1 - 0.055, t0 - 0.05, 0.62), (x1 - 0.055, t0 - 0.05, 0.76), (x1 - 0.055, t0 - 0.012, 0.76)], 0.006, "steel")
        self.pipe("flue", x, t, 1.0, roof(x) + 0.05, 0.075, "black")
        if self.cut is None:
            high = RIDGE + PLAN["chimney"]
            self.pipe("chimney", x, t, roof(x) - 0.05, high, 0.14, "steel trim")
            self.pipe("chimney collar", x, t, roof(x) + 0.02, RIDGE - SLOPE * (abs(x) - 0.18) + 0.06, 0.175, "steel trim")
            self.pipe("chimney hat", x, t, high + 0.09, high + 0.105, 0.20, "steel trim")
            for k in range(3):
                self.pipe("chimney hat", x + 0.13 * math.cos(k * math.tau / 3), t + 0.13 * math.sin(k * math.tau / 3), high - 0.03, high + 0.09, 0.008, "steel trim", 6)

    def furnish(self, item):
        kind, box = item["kind"], item["box"]
        spot, deep, wide = self.place(box, item.get("back", "t-"))
        put = lambda name, u0, u1, v0, v1, z0, z1, mat: self.box(name, *spot(u0, u1, v0, v1), z0, z1, mat)
        pad = lambda name, u0, u1, v0, v1, z0, z1, mat, r=0.04: self.soft(name, *spot(u0, u1, v0, v1), z0, z1, mat, r)
        if kind == "counter":
            put("plinth", 0, deep - 0.06, 0, wide, 0, 0.10, "black")
            put("cabinet", 0, deep - 0.02, 0, wide, 0.10, 0.87, "cabinet")
            for k in range(1, round(wide / 0.6)):
                put("seam", deep - 0.02, deep - 0.017, wide * k / round(wide / 0.6) - 0.002, wide * k / round(wide / 0.6) + 0.002, 0.10, 0.87, "black")
            put("worktop", 0, deep, 0, wide, 0.87, 0.91, "worktop")
        elif kind == "tall":
            put("tall cabinet", 0, deep, 0, wide, 0.0, 2.10, "cabinet")
            put("seam", deep, deep + 0.002, 0.0, wide, 0.78, 0.784, "black")
        elif kind == "sink":
            self.box("sink", *box, 0.905, 0.913, "steel")
            self.box("sink bowl", box[0] + 0.03, box[1] + 0.03, box[2] - 0.03, box[3] - 0.03, 0.912, 0.914, "slate")
            a, b = box[0] + 0.02, (box[1] + box[3]) / 2
            self.tube("tap", [(a, b, 0.91), (a, b, 1.17), (a + 0.05, b, 1.21), (a + 0.15, b, 1.21), (a + 0.18, b, 1.15)], 0.012, "steel")
        elif kind == "hob":
            self.box("hob", *box, 0.91, 0.916, "black")
        elif kind == "table":
            high = item["height"]
            self.soft("table top", *box, high - 0.035, high, "wood", 0.008)
            for x in (box[0] + 0.04, box[2] - 0.09):
                for t in (box[1] + 0.06, box[3] - 0.11):
                    self.box("leg", x, t, x + 0.05, t + 0.05, 0, high - 0.03, "wood")
        elif kind == "pendant":
            x, t = box[:2]
            self.pipe("lamp", x, t, 1.55, 1.72, 0.15, "black")
            self.pipe("cord", x, t, 1.72, lining(x), 0.006, "black", 8)
        elif kind == "chair":
            pad("seat", 0.02, deep, 0, wide, 0.42, 0.465, "wood", 0.012)
            pad("chair back", 0.0, 0.025, 0.02, wide - 0.02, 0.62, 0.84, "wood", 0.01)
            for v in (0.02, wide - 0.05):
                put("leg", 0.0, 0.03, v, v + 0.03, 0, 0.84, "black")
                put("leg", deep - 0.05, deep - 0.02, v, v + 0.03, 0, 0.43, "black")
        elif kind == "rug":
            self.box("rug", *box, 0.0, 0.012, "rug")
        elif kind == "sofa":
            pad("sofa", 0, deep - 0.02, 0, wide, 0.10, 0.40, "sofa", 0.05)
            pad("sofa back", 0, 0.24, 0, wide, 0.30, 0.76, "sofa", 0.07)
            for v in (0.0, wide - 0.15):
                pad("arm", 0, deep - 0.02, v, v + 0.15, 0.30, 0.58, "sofa", 0.05)
            seat = (wide - 0.30) / item["seats"]
            for k in range(item["seats"]):
                pad("cushion", 0.22, deep, 0.155 + k * seat, 0.145 + (k + 1) * seat, 0.38, 0.51, "sofa", 0.05)
                pad("cushion", 0.18, 0.36, 0.17 + k * seat, 0.13 + (k + 1) * seat, 0.48, 0.86, "sofa", 0.07)
        elif kind == "bed":
            put("bed", 0, deep, 0, wide, 0.10, 0.30, "wood")
            put("headboard", 0, 0.04, 0, wide, 0.10, 0.98, "wood")
            pad("mattress", 0.05, deep - 0.01, 0.01, wide - 0.01, 0.28, 0.48, "linen", 0.05)
            half = wide / 2
            for v in (0, half):
                pad("duvet", 0.60, deep + 0.01, v - 0.01, v + half + 0.01, 0.42, 0.57, "duvet", 0.06)
                pad("pillow", 0.08, 0.50, v + 0.07, v + half - 0.07, 0.47, 0.61, "linen", 0.06)
        elif kind == "bunk":
            for v1, z in ((wide, 0.22), (0.90, 1.24)):
                put("bunk", 0, deep, 0, v1, z - 0.08, z + 0.03, "wood")
                pad("mattress", 0.03, deep - 0.03, 0.02, v1 - 0.03, z + 0.02, z + 0.16, "linen", 0.04)
                pad("duvet", 0.58, deep - 0.03, 0.03, v1 - 0.02, z + 0.11, z + 0.21, "duvet", 0.05)
                pad("pillow", 0.07, 0.47, 0.12, min(v1, 0.90) - 0.12, z + 0.14, z + 0.25, "linen", 0.05)
            for u in (0.0, deep - 0.05):
                for v in (0.0, 0.86):
                    put("bunk post", u, u + 0.05, v, v + 0.05, 0, 1.62, "wood")
            put("bunk rail", 0, deep - 0.45, 0.88, 0.905, 1.42, 1.60, "wood")
        elif kind == "wardrobe":
            put("wardrobe", 0, deep - 0.02, 0, wide, 0.0, 2.10, "wardrobe")
            step = wide / item["doors"]
            for k in range(item["doors"]):
                put("wardrobe door", deep - 0.02, deep, k * step + 0.004, (k + 1) * step - 0.004, 0.06, 2.09, "wardrobe")
        elif kind == "nightstand":
            self.soft("nightstand", *box, 0.12, 0.46, "wood", 0.01)
        elif kind == "bench":
            put("bench", 0, deep, 0, wide, 0.42, 0.46, "wood")
            put("shoes", 0, deep - 0.03, 0.02, wide - 0.02, 0.14, 0.17, "wood")
            for v in (0.0, wide - 0.03):
                put("bench end", 0, deep, v, v + 0.03, 0, 0.43, "wood")
            put("hook board", 0, 0.02, 0, wide, 1.62, 1.72, "wood")
            for k in range(6):
                put("hook", 0.02, 0.07, 0.08 + k * 0.16, 0.10 + k * 0.16, 1.64, 1.67, "black")
        elif kind == "basin":
            put("basin cabinet", 0, deep, 0, wide, 0.30, 0.80, "wood")
            pad("basin", 0, deep, 0, wide, 0.80, 0.88, "ceramic", 0.02)
            put("mirror", 0, 0.02, 0.05, wide - 0.05, 1.10, 1.95, "mirror")
        elif kind == "toilet":
            put("cistern", 0, 0.14, -0.10, wide + 0.10, 0, 1.05, "panel")
            pad("toilet", 0.12, deep, 0.0, wide, 0.16, 0.42, "ceramic", 0.12)
            pad("lid", 0.16, deep, 0.005, wide - 0.005, 0.41, 0.45, "ceramic", 0.018)
        elif kind == "shower":
            x0, t0, x1, t1 = box
            self.box("shower floor", *box, 0.006, 0.014, "slate")
            self.box("shower glass", x0, t0, x0 + 0.01, t1, 0.02, 2.0, "clear")
            self.box("shower glass", x0, t0, x1 - 0.55, t0 + 0.01, 0.02, 2.0, "clear")
            for a, b in ((x0 - 0.01, t0 - 0.01), (x1 - 0.56, t0 - 0.01), (x0 - 0.01, t1 - 0.02)):
                self.box("shower post", a, b, a + 0.02, b + 0.02, 0.0, 2.0, "steel")
            self.pipe("shower pipe", x1 - 0.06, t1 - 0.45, 0.9, 2.1, 0.012, "steel")
        elif kind == "washer":
            pad("washer", 0, deep, 0, wide, 0.01, 0.85, "ceramic", 0.015)
            put("washer door", deep, deep + 0.012, 0.15, wide - 0.15, 0.30, 0.60, "slate")
        else:
            raise ValueError(kind)

    def decorate(self, item):
        """Loose things, so that the rooms look lived in and their size is easy to judge. They are on no drawing."""
        kind, x, t = item["kind"], *item["at"][:2]
        z = item["at"][2] if len(item["at"]) > 2 else 0.0
        ball = lambda r: [(r * math.sin(k * math.pi / 8), r - r * math.cos(k * math.pi / 8)) for k in range(9)]
        if kind == "bowl":
            self.lathe("bowl", x, t, z, [(0.0, 0.0), (0.07, 0.0), (0.12, 0.035), (0.15, 0.085), (0.143, 0.085), (0.11, 0.04), (0.06, 0.012), (0.0, 0.012)], "slate")
            for a, b, h, mat in ((0.05, 0.02, 0.02, "coral"), (-0.045, 0.04, 0.02, "mustard"), (-0.01, -0.06, 0.02, "coral"), (0.0, 0.0, 0.075, "mustard")):
                self.lathe("fruit", x + a, t + b, z + h, ball(0.038), mat, 14)
        elif kind == "vase":
            self.lathe("vase", x, t, z, [(0.0, 0.0), (0.04, 0.0), (0.055, 0.05), (0.045, 0.12), (0.022, 0.17), (0.028, 0.19), (0.02, 0.19)], "ceramic")
            self.leaves("twigs", x, t, z + 0.18, 0.26, 15, 0.028, "leaves", 5, 0.5)
        elif kind == "plant":
            self.lathe("pot", x, t, z, [(0.0, 0.0), (0.12, 0.0), (0.16, 0.30), (0.145, 0.30), (0.14, 0.26), (0.0, 0.26)], "ceramic")
            self.leaves("plant", x, t, z + 0.26, 0.62, 21, 0.075, "leaves", 3, 0.8)
        elif kind == "books":
            for k, (a, b, thick, mat) in enumerate(((0.21, 0.29, 0.030, "teal"), (0.19, 0.26, 0.022, "linen"), (0.15, 0.21, 0.026, "coral"))):
                h = z + (0.0, 0.030, 0.052)[k]
                self.box("book", x - a / 2 + 0.01 * k, t - b / 2 + 0.012 * k, x + a / 2 + 0.01 * k, t + b / 2 + 0.012 * k, h, h + thick, mat)
        elif kind == "cushion":
            self.soft("loose cushion", x - 0.07, t - 0.21, x + 0.07, t + 0.21, z, z + 0.40, item["color"], 0.065)
        elif kind == "throw":  # over the foot of a bed, or an arm of the sofa
            x1, t1 = item["to"]
            self.soft("throw", x, t, x1, t1, z, z + item.get("high", 0.03), item["color"], 0.012)
        elif kind == "bedside lamp":
            self.lathe("lamp foot", x, t, z, [(0.0, 0.0), (0.055, 0.0), (0.055, 0.012), (0.009, 0.02), (0.009, 0.20)], "black")
            self.lathe("lamp shade", x, t, z + 0.17, [(0.085, 0.0), (0.06, 0.14), (0.0, 0.14), (0.0, 0.134), (0.054, 0.134), (0.079, 0.0), (0.085, 0.0)], "lit shade")
        elif kind == "floor lamp":
            self.lathe("lamp foot", x, t, z, [(0.0, 0.0), (0.13, 0.0), (0.13, 0.015), (0.011, 0.025), (0.011, 1.42)], "black")
            self.lathe("lamp shade", x, t, z + 1.32, [(0.19, 0.0), (0.13, 0.23), (0.0, 0.23), (0.0, 0.222), (0.122, 0.222), (0.182, 0.0), (0.19, 0.0)], "linen")
        elif kind == "picture":  # the sea, a skerry and the boathouse
            wide, high, side = item["wide"], item["high"], item["wall"]
            spot = {"east": lambda a, b, d0, d1: (x - d1, t + a, x - d0, t + b), "t-": lambda a, b, d0, d1: (x + a, t + d0, x + b, t + d1)}[side]
            self.box("frame", *spot(0, wide, 0, 0.02), z, z + high, "black")
            for a, b, c, d, out, mat in ((0.02, 0.98, 0.03, 0.97, 0.021, "ceramic"), (0.10, 0.90, 0.13, 0.87, 0.022, "duvet"), (0.10, 0.90, 0.13, 0.45, 0.023, "teal"), (0.22, 0.42, 0.36, 0.60, 0.024, "coral"), (0.60, 0.84, 0.40, 0.50, 0.024, "slate")):
                self.box("print", *spot(a * wide, b * wide, 0.02, out), z + c * high, z + d * high, mat)
        elif kind == "curtains":  # drawn aside, in folds
            for a, b in item["runs"]:
                if self.cut is not None and self.cut < 2.2:
                    continue
                n, spots = max(8, round((b - a) / 0.012)), []
                for back in (0.0, 0.008):  # both sides of the cloth
                    for k in range(n + 1):
                        u, d = a + (b - a) * k / n, -WALL - 0.075 + back + 0.026 * math.sin(k * 0.012 * math.tau / 0.085)
                        x0, t0, _, _ = self.wall_spot(item["wall"], u, u, d, d)
                        spots.append((x0, t0))
                m = n + 1
                verts = [self.f(*self.at(x, t, z)) for z in (item["foot"], 2.14) for x, t in spots]
                faces = [(k, k + 1, 2 * m + k + 1, 2 * m + k) for k in range(n)] + [(m + k + 1, m + k, 3 * m + k, 3 * m + k + 1) for k in range(n)]
                faces += [(m + k, m + k + 1, k + 1, k) for k in range(n)] + [(2 * m + k, 2 * m + k + 1, 3 * m + k + 1, 3 * m + k) for k in range(n)] + [(0, 2 * m, 3 * m, m), (n, m + n, 3 * m + n, 2 * m + n)]
                self.add_mesh("curtain", verts, faces, item["color"], smooth=True)
                self.box("curtain rail", *self.wall_spot(item["wall"], a - 0.03, b + 0.03, -WALL - 0.075, -WALL - 0.055), 2.145, 2.16, "black")
        elif kind == "hood":
            self.box("hood", x - 0.30, t - 0.34, x + 0.30, t, z, z + 0.05, "steel")
            self.box("hood", x - 0.13, t - 0.24, x + 0.13, t, z + 0.05, 2.19, "steel")
        elif kind == "oven":
            self.box("oven", x - 0.285, t - 0.016, x + 0.285, t, 0.13, 0.71, "black")
            self.box("oven window", x - 0.21, t - 0.020, x + 0.21, t - 0.016, 0.24, 0.56, "slate")
            self.box("oven panel", x - 0.285, t - 0.018, x + 0.285, t, 0.73, 0.855, "steel")
            for k in (-0.21, -0.13, 0.13, 0.21):
                self.tube("knob", [(x + k, t - 0.018, 0.79), (x + k, t - 0.045, 0.79)], 0.018, "black")
            self.tube("oven grip", [(x - 0.22, t - 0.05, 0.64), (x + 0.22, t - 0.05, 0.64)], 0.008, "steel")
        elif kind == "grips":  # of the fridge and the drawers
            for x0, t0, x1, t1, z0, z1 in item["boxes"]:
                self.box("cabinet grip", x0, t0, x1, t1, z0, z1, "black")
        elif kind == "kettle":
            self.lathe("kettle", x, t, z, [(0.0, 0.0), (0.085, 0.0), (0.09, 0.05), (0.07, 0.13), (0.03, 0.155), (0.012, 0.175), (0.0, 0.18)], "steel")
            self.tube("kettle grip", [(x - 0.07, t, z + 0.12), (x - 0.06, t, z + 0.22), (x + 0.06, t, z + 0.22), (x + 0.07, t, z + 0.12)], 0.007, "black")
        elif kind == "pan":
            self.lathe("pan", x, t, z, [(0.0, 0.0), (0.10, 0.0), (0.105, 0.11), (0.098, 0.11), (0.095, 0.02), (0.0, 0.02)], "coral")
        elif kind == "shelf":  # plates, glasses and jars over the worktop
            for h in (0.0, 0.32):
                self.box("wall shelf", x, t - 0.21, x + item["wide"], t, z + h, z + h + 0.022, "wood")
            for k in range(6):
                self.lathe("plate", x + 0.14, t - 0.11, z + 0.022 + 0.011 * k, [(0.0, 0.0), (0.06, 0.0), (0.095, 0.014), (0.0, 0.010)], "ceramic")
            for k in range(3):
                self.lathe("mug", x + 0.31 + 0.10 * (k % 2), t - 0.07 - 0.075 * (k // 2 + k % 2), z + 0.022, [(0.0, 0.0), (0.034, 0.0), (0.038, 0.085), (0.032, 0.085), (0.03, 0.01), (0.0, 0.01)], ("ceramic", "teal", "mustard")[k], 16)
            for k in range(4):
                self.lathe("jar", x + 0.08 + 0.115 * k, t - 0.10, z + 0.342, [(0.0, 0.0), (0.045, 0.0), (0.045, 0.12 + 0.03 * (k % 2)), (0.03, 0.14 + 0.03 * (k % 2)), (0.0, 0.14 + 0.03 * (k % 2))], ("wood", "linen", "coral", "wood")[k], 16)
        elif kind == "board":  # a chopping board that leans on the wall
            self.soft("chopping board", x, t, x + 0.022, t + 0.26, z, z + 0.36, "wood", 0.008)
        elif kind == "logs":
            for x0, x1 in ((x - 0.21, x - 0.19), (x + 0.19, x + 0.21)):
                self.box("log rack", x0, t, x1, t + 0.30, 0.012, 0.62, "black")
            self.box("log rack", x - 0.21, t, x + 0.21, t + 0.30, 0.012, 0.03, "black")
            for row in range(5):
                for k in range(4 - row % 2):
                    r = 0.043 + 0.005 * ((3 * row + k) % 2)
                    self.tube("log", [(x - 0.137 + 0.046 * (row % 2) + 0.091 * k, t + 0.01 + 0.012 * (k % 2), 0.078 + 0.082 * row), (x - 0.137 + 0.046 * (row % 2) + 0.091 * k, t + 0.29 - 0.01 * (row % 2), 0.078 + 0.082 * row)], r, "wood")
        elif kind == "coats":
            for a, wide, low, mat in ((0.09, 0.27, 0.84, "mustard"), (0.41, 0.26, 0.92, "slate"), (0.72, 0.22, 1.08, "coral")):
                self.soft("coat", x + a, t - 0.16, x + a + wide, t - 0.05, low, 1.60, mat, 0.045)
                for u in (x + a - 0.035, x + a + wide - 0.045):
                    self.soft("sleeve", u, t - 0.15, u + 0.08, t - 0.06, low + 0.10, 1.56, mat, 0.035)
        elif kind == "shoes":
            for k, mat in enumerate(("slate", "linen", "teal")):
                for side in (0, 0.115):
                    u = x + 0.06 + 0.29 * k + side
                    self.soft("shoe", u, t - 0.30, u + 0.095, t - 0.03, 0.17, 0.235, mat, 0.03)
                    self.soft("shoe", u + 0.005, t - 0.14, u + 0.09, t - 0.03, 0.20, 0.275, mat, 0.03)
            for side in (0, 0.13):  # rubber boots on the floor
                self.soft("boot", x - 0.02 + side, t - 0.62, x + 0.085 + side, t - 0.36, 0.0, 0.09, "mustard", 0.035)
                self.soft("boot", x - 0.02 + side, t - 0.475, x + 0.085 + side, t - 0.36, 0.05, 0.33, "mustard", 0.035)
        elif kind == "mat":
            x1, t1 = item["to"]
            self.box("door mat", x, t, x1, t1, 0.0, 0.014, "slate")
        elif kind == "towels":
            self.tube("towel rail", [(x, t - 0.05, 1.40), (x + 0.52, t - 0.05, 1.40)], 0.008, "steel")
            for u in (x, x + 0.52):
                self.tube("towel rail", [(u, t, 1.40), (u, t - 0.05, 1.40)], 0.007, "steel")
            for a, low, mat in ((0.03, 0.72, "ceramic"), (0.275, 0.84, "teal")):
                self.soft("towel", x + a, t - 0.075, x + a + 0.215, t - 0.025, low, 1.415, mat, 0.012)
        elif kind == "wash bowl":
            self.lathe("wash bowl", x, t, z, [(0.0, 0.0), (0.12, 0.0), (0.185, 0.06), (0.205, 0.125), (0.197, 0.125), (0.17, 0.065), (0.10, 0.02), (0.0, 0.016)], "ceramic", 36)
            self.tube("basin tap", [(x + 0.27, t - 0.06, z), (x + 0.27, t - 0.06, z + 0.24), (x + 0.16, t - 0.03, z + 0.24), (x + 0.16, t - 0.03, z + 0.215)], 0.011, "steel")
            self.lathe("soap", x - 0.30, t - 0.04, z, [(0.0, 0.0), (0.032, 0.0), (0.032, 0.12), (0.012, 0.135), (0.012, 0.17), (0.0, 0.17)], "teal", 16)
        else:
            raise ValueError(kind)

    def build(self):
        self.shell()
        self.partitions()
        self.fire()
        self.loft()
        for item in PLAN["furniture"]:
            self.furnish(item)
        for item in PLAN["decor"]:
            self.decorate(item)


class Storage(Builder):
    """The room under the deck, too low by 2 cm to count as floor area, with the room for the sewage tank in its corner."""

    @staticmethod
    def reaches_in():
        """Whether its back wall stands under the front of the cabin."""
        return STORAGE["walls"][3] + PLAN["deck"]["ring"][PLAN["deck"]["front"][0]][1] > -WALL

    def low(self, t):
        """The underside of the concrete roof, which falls 1:100 towards the sea."""
        return STORAGE["height"] - (STORAGE["walls"][3] - t) / 100

    def build(self, ajar):
        x0, t0, x1, t1 = STORAGE["walls"]
        w, doors, room, low = STORAGE["wall"], STORAGE["doors"], STORAGE.get("room"), self.low
        back = t1 - w - (STORAGE.get("lining", 0) if self.reaches_in() else 0)
        self.box("storage floor", x0, t0, x1, t1, -0.40, 0.0, "concrete")
        self.box("storage wall", x0, t1 - w, x1, t1, 0, 2.02, "concrete", True)
        self.column("storage lining", [(x0 + w, back), (x1 - w, back), (x1 - w, t1 - w), (x0 + w, t1 - w)], 0, low, "fibre cement", True)
        p, q, sill = (*room["door"], room["sill"]) if room else (t0 + w + 0.5, t0 + w + 0.5, 0)
        stops = [x0, *[v for door in doors for v in door], x1]
        for a, b in list(zip(stops[::2], stops[1::2]))[1:-1]:  # between the doors
            self.column("storage wall", [(a, t0), (b, t0), (b, t0 + w), (a, t0 + w)], 0, low, "concrete", True)
        a, b = stops[1], stops[-2]  # both front corners, each in one piece with the wall behind it
        self.column("storage wall", [(x0, t0), (a, t0), (a, t0 + w), (x0 + w, t0 + w), (x0 + w, t1 - w), (x0, t1 - w)], 0, low, "concrete", True)
        self.column("storage wall", [(b, t0), (x1, t0), (x1, p), (x1 - w, p), (x1 - w, t0 + w), (b, t0 + w)], 0, low, "concrete", True)
        for a, b, z0, z1 in ((p, q, 0, sill), (p, q, HEAD, low), (q, t1 - w, 0, low)):  # under and over the door of the tank room, and behind it
            if b > a:
                self.column("storage wall", [(x1 - w, a), (x1, a), (x1, b), (x1 - w, b)], z0, z1, "concrete", z1 != sill)
        for b, c in doors:
            for u0, u1, z0, z1 in ((b, b + 0.05, 0, HEAD), (c - 0.05, c, 0, HEAD), (b + 0.05, c - 0.05, HEAD - 0.05, HEAD)):
                self.box("storage frame", u0, t0 - 0.02, u1, t0 + 0.10, z0, z1, "black", True)
            leaf = (c - b) / 2 - 0.06
            if ajar:
                for u, grip in ((b, 0.05), (c - 0.05, -0.04)):
                    self.box("storage door", u, t0 - 0.04 - leaf, u + 0.05, t0 - 0.04, 0.02, HEAD - 0.05, "grey boards")
                    self.box("grip", u + grip, t0 - leaf + 0.04, u + grip + 0.04, t0 - leaf + 0.07, 0.85, 1.10, "metal")
            else:
                for u, grip in ((b + 0.05, leaf - 0.10), (c - 0.05 - leaf, 0.07)):
                    self.box("storage door", u, t0 - 0.02, u + leaf, t0 + 0.03, 0.02, HEAD - 0.05, "grey boards")
                    self.box("grip", u + grip, t0 - 0.06, u + grip + 0.03, t0 - 0.02, 0.85, 1.10, "metal")
        if self.cut is None:
            self.column("storage roof", [(x0, t0), (x1, t0), (x1, t1 - w), (x0, t1 - w)], low, lambda t: low(t) + STORAGE["roof"], "concrete")
            for x, t in STORAGE["lamps"]:
                self.box("storage lamp", x - 0.6, t - 0.04, x + 0.6, t + 0.04, low(t) - 0.03, low(t), "lamp")
        if room:
            self.tank_room(room, ajar)
        if ajar:
            for item in STORAGE["furniture"]:
                self.stow(item)

    def tank_room(self, room, ajar):
        """The room for the sewage tank: closed off from the storage, with its own door to the east."""
        _, t0, x1, t1 = STORAGE["walls"]
        w, c, e, low = STORAGE["wall"], room["wall"], room["lining"], self.low
        (x_out, t_out), (p, q), sill = room["walls"], room["door"], room["sill"]
        a0, b0, a1, b1 = x_out + c, t0 + w, x1 - w, t_out - c  # inside the concrete
        self.column("tank room wall", [(x_out, b0), (a0, b0), (a0, b1), (a1, b1), (a1, t_out), (x_out, t_out)], 0, low, "concrete", True)
        top = low(b0) - 0.05  # insulation under the concrete, so that the room keeps free of frost
        for box in ((a0, b0, a0 + e, b1), (a0 + e, b1 - e, a1, b1), (a0 + e, b0, a1, b0 + e), (a1 - e, b0 + e, a1, p), (a1 - e, q, a1, b1 - e)):
            self.box("tank room lining", *box, 0, top, "fibre cement", True)
        self.box("tank room ceiling", a0, b0, a1, b1, top, top + 0.012, "fibre cement")
        self.box("storage lamp", a0 + 0.5, b0 + 0.75, a1 - 0.5, b0 + 0.83, top - 0.03, top, "lamp")
        # the door
        for v0, v1, z0, z1 in ((p, p + 0.05, sill, HEAD), (q - 0.05, q, sill, HEAD), (p + 0.05, q - 0.05, HEAD - 0.05, HEAD), (p + 0.05, q - 0.05, sill, sill + 0.03)):
            self.box("storage frame", x1 - 0.12, v0, x1 + 0.01, v1, z0, z1, "black", True)
        z0, z1, wide = sill + 0.03, HEAD - 0.05, q - p - 0.10
        first = room["hinge"] == "from"
        if ajar:
            v = p + 0.05 if first else q - 0.10
            face, grip = (v + 0.05, v + 0.05) if first else (v - 0.01, v - 0.05)
            self.box("storage door", x1 + 0.02, v, x1 + 0.02 + wide, v + 0.05, z0, z1, "grey boards")
            self.box("grille", x1 + 0.27, face, x1 + 0.72, face + 0.01, 0.24, 0.36, "black")
            self.box("grip", x1 + wide - 0.08, grip, x1 + wide - 0.05, grip + 0.05, 0.90, 1.10, "metal")
        else:
            grip = q - 0.13 if first else p + 0.10
            self.box("storage door", x1 - 0.05, p + 0.05, x1, q - 0.05, z0, z1, "grey boards")
            self.box("grille", x1, p + 0.25, x1 + 0.01, q - 0.25, 0.24, 0.36, "black")
            self.box("grip", x1, grip, x1 + 0.05, grip + 0.03, 0.90, 1.10, "metal")
        # the tank with its lid, straps and pipes
        k0, h0, k1, h1 = room["tank"]
        high, pump = room["high"], (k0 + 0.42, (h0 + h1) / 2)
        self.soft("tank", k0, h0, k1, h1, 0.02, high, "tank", 0.03)
        for k in range(1, 5):
            x = k0 + (k1 - k0) * k / 5
            self.box("tank rib", x - 0.02, h0 - 0.02, x + 0.02, h0 + 0.01, 0.08, high - 0.10, "tank")
        for x in (k0 + 0.30, k1 - 0.30):
            for v0, v1, z0, z1 in ((h0 - 0.026, h0 - 0.020, 0.0, high + 0.006), (h0 - 0.026, h1 + 0.006, high, high + 0.006), (h1, h1 + 0.006, 0.0, high + 0.006), (h0 - 0.10, h0 - 0.026, 0.0, 0.008)):
                self.box("strap", x - 0.03, v0, x + 0.03, v1, z0, z1, "steel")
        self.pipe("tank lid", *pump, high, high + 0.04, 0.30, "black", 40)
        self.tube("pressure pipe", [(*pump, high + 0.03), (*pump, high + 0.10), (pump[0], 2.35, high + 0.10), (7.50, 2.35, high + 0.10), (7.85, 2.70, high + 0.10)], 0.025, "black")
        for x in (6.80, 7.10):  # the check valve and the gate valve
            self.box("valve", x, 2.31, x + 0.12, 2.39, high + 0.06, high + 0.14, "steel")
        self.pipe("valve wheel", 7.16, 2.35, high + 0.14, high + 0.18, 0.05, "coral")
        # the control cabinet with its alarm lamp, the tap, the sump and the air
        x = a0 + e
        self.soft("control cabinet", x, 0.70, x + 0.21, 1.20, 1.15, 1.75, "ceramic", 0.01)
        self.box("display", x + 0.21, 0.86, x + 0.213, 1.04, 1.52, 1.62, "slate")
        self.box("alarm lamp", x + 0.21, 1.08, x + 0.23, 1.13, 1.54, 1.59, "coral")
        self.tube("cable", [(x + 0.10, 1.10, 1.16), (x + 0.10, 1.10, 1.06), (x + 0.10, h0 - 0.05, 1.06), (x + 0.14, h0 + 0.10, high + 0.02), (pump[0] - 0.28, pump[1], high + 0.02)], 0.009, "black")
        self.box("tap", 7.60, b0 + e, 7.64, b0 + e + 0.10, 0.98, 1.02, "steel")
        for k in range(3):
            ring = [(7.62 + 0.15 * math.cos(n * math.tau / 24), b0 + e + 0.03 + 0.025 * k, 0.72 + 0.17 * math.sin(n * math.tau / 24)) for n in range(25)]
            self.tube("hose", ring, 0.011, "teal")
        self.box("sump", 6.95, 0.75, 7.25, 1.05, 0.0, 0.005, "slate")
        if self.cut is None:
            self.pipe("air filter", 7.72, 2.15, 1.36, top, 0.09, "steel")
            self.tube("air pipe", [(7.72, 2.15, 1.61), (x1 + 0.04, 2.15, 1.61)], 0.055, "steel")
            self.tube("air hood", [(x1 + 0.005, 2.15, 1.61), (x1 + 0.07, 2.15, 1.61)], 0.075, "steel")
        # on the storage side: the box round the pipes along the east wall
        self.box("pipe box", x1 - w - 0.42, t_out, x1 - w, t1 - w, 0.87, 1.42, "fibre cement", True)

    def stow(self, item):
        kind, box = item["kind"], item["box"]
        x0, t0, x1, t1 = box
        if kind == "hull":
            self.hull(item["name"], box, *item["z"], item["color"], item["power"])
            if item["name"] == "kayak":
                self.hull("cockpit", ((x0 + x1) / 2 - 0.35, t0 + 0.10, (x0 + x1) / 2 + 0.45, t1 - 0.10), item["z"][1] - 0.06, item["z"][1] + 0.015, "black", 2.0)
        elif kind == "brackets":
            for z in item["z"]:
                for x in (x0, x1):
                    self.box("bracket", x, t0, x + 0.04, t1, z - 0.04, z, "black")
        elif kind == "crate":
            self.soft("crate", *box, 0.0, 0.40, "crate", 0.02)
            self.soft("crate lid", x0 - 0.01, t0 - 0.01, x1 + 0.01, t1 + 0.01, 0.39, 0.44, "slate", 0.015)
        elif kind == "shelves":
            for t in (t0, t1 - 0.03):
                self.box("shelf end", x0, t, x1, t + 0.03, 0, 1.62, "wood")
            for k, z in enumerate((0.12, 0.50, 0.88, 1.26, 1.60)):
                self.box("shelf", x0, t0, x1, t1, z, z + 0.022, "wood")
                for n in range(3) if k < 4 else ():
                    t = t0 + 0.07 + 0.37 * n
                    self.soft("box", x0 + 0.04, t, x1 - 0.03, t + 0.31, z + 0.022, z + 0.20 + 0.03 * ((n + k) % 3), ("crate", "teal", "wood", "mustard")[(2 * k + n) % 4], 0.015)
        elif kind == "bench":
            spot, deep, wide = self.place(box, item["back"])
            for name, u0, u1, v0, v1, z0, z1 in (("bench top", 0, deep, 0, wide, 0.86, 0.92), ("bench shelf", 0.02, deep - 0.05, 0.05, wide - 0.05, 0.24, 0.27),
                                                 *[("bench leg", u, u + 0.08, v, v + 0.08, 0.0, 0.86) for u in (0.03, deep - 0.11) for v in (0.05, wide - 0.13)]):
                self.box(name, *spot(u0, u1, v0, v1), z0, z1, "wood")
            self.soft("tool box", *spot(0.10, deep - 0.22, 0.16, 0.62), 0.92, 1.13, "coral", 0.02)
            self.soft("crate", *spot(0.06, deep - 0.10, wide - 0.80, wide - 0.20), 0.27, 0.55, "crate", 0.02)
        elif kind == "bike":  # along x
            t, r = (t0 + t1) / 2, 0.34
            hubs = [(x, t, r) for x in (x0 + r, x1 - r)]
            for x, _, z in hubs:
                turn = [(math.cos(n * math.tau / 28), math.sin(n * math.tau / 28)) for n in range(29)]
                self.tube("tyre", [(x + (r - 0.02) * a, t, z + (r - 0.02) * b) for a, b in turn], 0.02, "black")
                for a, b in turn[:14:2]:
                    self.tube("spoke", [(x - (r - 0.03) * a, t, z - (r - 0.03) * b), (x + (r - 0.03) * a, t, z + (r - 0.03) * b)], 0.003, "steel")
            crank, seat, head = ((x0 + x1) / 2 - 0.08, t, 0.30), ((x0 + x1) / 2 - 0.24, t, 0.80), (hubs[1][0] - 0.20, t, 0.80)
            for a, b in ((crank, seat), (seat, head), (crank, head), (crank, hubs[0]), (seat, hubs[0]), (head, hubs[1])):
                self.tube("bike frame", [a, b], 0.017, item["color"])
            self.tube("bike post", [seat, (seat[0] - 0.04, t, 0.93)], 0.013, "steel")
            self.soft("saddle", seat[0] - 0.18, t - 0.07, seat[0] + 0.10, t + 0.07, 0.92, 0.97, "black", 0.02)
            self.tube("bike post", [head, (head[0] - 0.05, t, 1.00)], 0.014, "steel")
            self.tube("handlebar", [(head[0] - 0.09, t0, 1.02), (head[0] - 0.05, t - 0.08, 1.00), (head[0] - 0.05, t + 0.08, 1.00), (head[0] - 0.09, t1, 1.02)], 0.013, "black")
        elif kind == "chairs":  # folded garden chairs, on edge against the end wall
            for k in range(4):
                x = x1 - 0.09 * (k + 1)
                for t in (t0, t1 - 0.04):
                    self.box("chair side", x, t, x + 0.05, t + 0.04, 0.0, 1.12, "wood")
                for n in range(9):
                    self.box("chair slat", x + 0.012, t0 + 0.04, x + 0.032, t1 - 0.04, 0.14 + 0.108 * n, 0.22 + 0.108 * n, "wood")
        elif kind == "jackets":
            self.box("hook board", x1 - 0.02, t0, x1, t1, 1.58, 1.66, "wood")
            for k, mat in enumerate(("coral", "mustard", "coral")):
                t = t0 + 0.02 + 0.30 * k
                for a, b in ((0.0, 0.125), (0.135, 0.26)):
                    self.soft("life jacket", x0 - 0.01, t + a, x1 - 0.02, t + b, 1.06, 1.42, mat, 0.035)
                for a, b in ((0.01, 0.075), (0.185, 0.25)):
                    self.soft("life jacket", x0 + 0.02, t + a, x1 - 0.02, t + b, 1.36, 1.58, mat, 0.025)
                for z in (1.14, 1.27):
                    self.box("strap", x0 - 0.015, t - 0.003, x1 - 0.02, t + 0.263, z, z + 0.03, "black")
        else:
            raise ValueError(kind)
