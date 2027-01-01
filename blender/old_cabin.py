"""Today's cabin with its porch, woodshed and terrace, as the drone photos from July and October 2024 show them.

x is east from the middle of the front gable, y out to the sea from the edge of the roof there, z above the sea. The sizes were read off photos
flattened onto each wall and are good to a few centimetres, but only to about a decimetre along the east wall, which was seen at a slant.
What no photo shows is a guess: most of the front room, and the south and east side of the woodshed.
"""
import json
import math
from pathlib import Path

_site = json.loads((Path(__file__).resolve().parent / "site.json").read_text())
RIDGE, EAVE, WIDE = 7.07, 5.93, 3.49  # the top of the roof, and where it ends to the east and the west
SLOPE = (RIDGE - EAVE) / WIDE
ROOF, ROOF_BACK = 0.16, -13.78  # how thick it is, and how far back it goes
FRONT, BACK, EAST, WEST = -0.81, -13.40, 2.62, -2.60  # the outside of the walls
FLOOR, HIGH_FLOOR = _site["floor"], 4.09  # the front room; the rooms behind it lie two steps higher
DECK, KERB, LOW_STEP = _site["boards"], 3.45, 3.54  # the boards of the terrace, the top of the edge round it, and the step between it and the floor
PORCH_RIDGE, PORCH_TOP, VALLEY = -4.59, 6.93, -2.62  # the ridge of the porch roof, and where it meets the roof of the cabin
PORCH_FRONT, PORCH_BACK = -0.40, -5.73
SHED = {"ridge": (-13.65, 6.76), "north": (-11.62, 5.78), "south": (-16.10, 5.51), "x": (1.35, 7.85)}
TERRACE = [(2.62, 1.40), (2.57, 3.58), (1.55, 4.26), (-4.97, 4.18)]  # its edge under the glass, from the stair round to the rock
ROCK_SIDE = [(-5.22, 2.08), (-5.99, -0.02)]
STAIR = 0.20, 1.36, 2.64, 3.70, 2.56  # y from and to, x of the top and of the foot, height of the foot


def roof(x):
    return RIDGE - SLOPE * abs(x)


def porch_roof(x):
    return PORCH_TOP - SLOPE * abs(x - PORCH_RIDGE)


def materials(Mat, boards, roofing):
    """What only the old cabin is made of."""
    brick = Mat("old brick", rough=0.9)
    pattern = brick.node("ShaderNodeTexBrick", Scale=1.0, **{"Mortar Size": 0.010, "Brick Width": 0.23, "Row Height": 0.075, "Color1": (0.20, 0.055, 0.035, 1), "Color2": (0.30, 0.09, 0.055, 1), "Mortar": (0.55, 0.53, 0.48, 1)})
    brick.link(brick.tree.nodes.new("ShaderNodeUVMap").outputs[0], pattern.inputs["Vector"])
    brick.color(pattern.outputs["Color"])
    cloth = Mat("old curtain", rough=0.95)
    cloth.color(cloth.mix(cloth.fade(cloth.noise(8, 2, 0.5), 0.58, 0.62), (0.52, 0.60, 0.64, 1), (0.13, 0.20, 0.24, 1)))
    sheet = Mat("corrugated", rough=0.35)
    ridges = sheet.fade(sheet.math("ABSOLUTE", sheet.math("SUBTRACT", sheet.math("FRACT", sheet.math("MULTIPLY", sheet.uv("X"), 13.0)), 0.5)), 0.05, 0.45)
    sheet.color(sheet.ramp(ridges, (0.0, "#c9cdcd"), (1.0, "#eef0ef")))
    cane = Mat("wicker", rough=0.8)
    weave = cane.math("MULTIPLY", cane.fade(cane.math("PINGPONG", cane.noise(60, 2, 0.5, (1, 1, 4)), 0.25), 0.02, 0.12), 1.0)
    cane.color(cane.ramp(weave, (0.0, "#4f473d"), (1.0, "#91877a")))
    return {"plank": boards("plank", "#746c64", "#a49b91", 20.0, gap=0.0), "old felt": roofing("old felt", "#45484c", "#5f6367", 8.0, 1.0),
            "wicker": cane.mat, "old brick": brick.mat, "old curtain": cloth.mat, "corrugated": sheet.bump(ridges, 0.6, 0.02).mat, "pale boards": boards("pale boards", "#968f85", "#bdb6ab", 0.15, gap=0.006),
            "table top": Mat("table top", "#b3a49a", 0.6).mat, "cushion": Mat("cushion", "#8ea3b0", 0.9).mat, "white wall": boards("white wall", "#d6d4cd", "#e8e6e0", 0.26, "Y", 0.006), "laminate": boards("laminate", "#b9b6b0", "#d0cdc7", 0.19, gap=0.002, rough=0.4)}


class OldCabin:
    who = "old"  # what the names of all parts begin with

    def __init__(self, frame, add_mesh, tube):
        self.f, self.add_mesh, self._tube = frame, add_mesh, tube
        self.box = lambda name, x0, x1, y0, y1, z0, z1, mat: frame.box(f"{self.who} {name}", (x0, y0, z0), (x1, y1, z1), mat)

    def tube(self, name, points, r, mat, sides=14):
        self._tube(f"{self.who} {name}", [self.f(*p) for p in points], r, mat, sides)

    def plank(self, name, x0, x1, y0, y1, z0, z1, mat="plank", far=None):
        """A box whose grain runs along its longest side, or along the axis `far`."""
        size, low = (x1 - x0, y1 - y0, z1 - z0), (x0, y0, z0)
        far = size.index(max(size)) if far is None else far
        for normal in range(3):
            a, b = (k for k in range(3) if k != normal)
            long, short = (a, b) if a == far or (b != far and size[a] > size[b]) else (b, a)
            for side in (0, 1):
                corner = [list(low) for _ in range(4)]
                for n, (u, v) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
                    corner[n][normal] += side * size[normal]
                    corner[n][short] += u * size[short]
                    corner[n][long] += v * size[long]
                spot = [((u * size[short]) + 0.013 + 0.3 * normal, v * size[long] + low[long]) for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))]
                turned = (short + 1) % 3 == long  # whether short, long and normal turn the same way as x, y and z
                order = (0, 1, 2, 3) if turned == bool(side) else (3, 2, 1, 0)
                self.add_mesh(f"{self.who} {name}", [self.f(*corner[n]) for n in order], [(0, 1, 2, 3)], mat, [spot[n] for n in order])

    def solid(self, name, ring, thick, mat, long=False, f=None):
        """A flat piece with these corners, `thick` downward or, when it stands upright, backward. Closed all round. With `long` its grain runs along the first side. `f` is for corners given in the axes of something else."""
        f = f or self.f
        a, b, c = (f(*p) for p in ring[:3])
        u = (b - a) / math.dist(a, b)
        n = [u[1] * (c - a)[2] - u[2] * (c - a)[1], u[2] * (c - a)[0] - u[0] * (c - a)[2], u[0] * (c - a)[1] - u[1] * (c - a)[0]]
        size = math.sqrt(sum(q * q for q in n))
        n = [q / size for q in n]
        v = [n[1] * u[2] - n[2] * u[1], n[2] * u[0] - n[0] * u[2], n[0] * u[1] - n[1] * u[0]]
        top = [f(*p) for p in ring]
        low = [p - [q * thick for q in n] for p in top]
        flat = [(float((p - a) @ u), float((p - a) @ v)) for p in top]
        flat = [(q, p) for p, q in flat] if long else flat
        k = len(ring)
        faces = [tuple(range(k)), tuple(range(k, 2 * k))[::-1]] + [(i, k + i, k + (i + 1) % k, (i + 1) % k) for i in range(k)]
        return self.add_mesh(f"{self.who} {name}", top + low, faces, mat, flat + flat)

    def pane(self, side, at, a0, a1, z0, z1, glass, frame=0.055, color="white", split=(), panel=0.0):
        """A window or a glass door in a wall that looks to the sea ("y") or to the east ("x"): its frame, the glass, and a closed panel at the foot."""
        def piece(name, b0, b1, c0, c1, back, front, mat):
            if side == "y":
                self.box(name, b0, b1, at - back, at + front, c0, c1, mat)
            else:
                self.box(name, at - back, at + front, b0, b1, c0, c1, mat)
        for b0, b1, c0, c1 in ((a0, a0 + frame, z0, z1), (a1 - frame, a1, z0, z1), (a0 + frame, a1 - frame, z0, z0 + frame), (a0 + frame, a1 - frame, z1 - frame, z1)):
            piece("window frame", b0, b1, c0, c1, 0.09, 0.0, color)
        for s in split:
            piece("window frame", s - frame / 2, s + frame / 2, z0 + frame, z1 - frame, 0.08, -0.005, color)
        if panel:
            piece("door panel", a0 + frame, a1 - frame, z0 + frame, z0 + panel, 0.07, -0.02, color)
        piece("window glass", a0 + frame, a1 - frame, z0 + max(frame, panel), z1 - frame, 0.055, -0.045, glass)

    def cladding(self, name, side, at, a0, a1, z0, top, mat, out=1, every=0.215):
        """Boards nailed over the gaps of the ones behind them, standing up."""
        n = max(1, round((a1 - a0) / every))
        for k in range(n):
            a = a0 + (a1 - a0) * (k + 0.5) / n
            high = min(top(a - 0.06), top(a + 0.06))
            y0, y1 = sorted((at, at + 0.022 * out))
            if side == "y":
                self.box(name, a - 0.062, a + 0.062, y0, y1, z0, high, mat)
            else:
                self.box(name, y0, y1, a - 0.062, a + 0.062, z0, high, mat)

    def barge(self, name, y, x0, x1, top, mat, wide=0.21, out=1, second=True):
        """The boards along the edge of a roof, one under the other."""
        for drop, high, back in ((-0.012, wide, 0.0), (wide - 0.02, 0.10, 0.045)) if second else ((-0.012, wide, 0.0),):
            stops = sorted({x0, x1} | ({0.0} if x0 < 0 < x1 else set()) | ({PORCH_RIDGE} if x0 < PORCH_RIDGE < x1 else set()))
            for a, b in zip(stops, stops[1:]):
                if out > 0:
                    ring = [(a, y - back, top(a) - drop - high), (b, y - back, top(b) - drop - high), (b, y - back, top(b) - drop), (a, y - back, top(a) - drop)]
                    self.solid(name, ring, 0.045, mat, True)
                else:
                    ring = [(b, y + back, top(b) - drop - high), (a, y + back, top(a) - drop - high), (a, y + back, top(a) - drop), (b, y + back, top(b) - drop)]
                    self.solid(name, ring, 0.045, mat, True)

    def slope(self, name, corners, mat="old felt", under="black"):
        """A piece of roof with its lining underneath. The strips of felt run along its first side."""
        self.solid(name, corners, ROOF - 0.03, mat)
        low = [(x, y, z - ROOF + 0.028) for x, y, z in corners]
        self.solid(f"{name} lining", low, 0.02, under)

    # ---------- the cabin ----------
    def cabin(self):
        rise = lambda x: roof(x) - ROOF - 0.02
        self.slope("roof", [(WIDE, ROOF_BACK, EAVE), (WIDE, 0, EAVE), (0, 0, RIDGE), (0, ROOF_BACK, RIDGE)])
        for y0, y1, edge in ((ROOF_BACK, PORCH_BACK, -WIDE), (PORCH_BACK, PORCH_FRONT, VALLEY), (PORCH_FRONT, 0, -WIDE)):  # the porch roof lies over the middle
            self.slope("roof", [(0, y0, RIDGE), (0, y1, RIDGE), (edge, y1, roof(edge)), (edge, y0, roof(edge))])
        self.solid("ridge strip", [(0.42, ROOF_BACK, roof(0.42) + 0.012), (0.42, 0, roof(0.42) + 0.012), (0, 0, RIDGE + 0.012), (0, ROOF_BACK, RIDGE + 0.012)], 0.01, "old felt")
        self.solid("ridge strip", [(0, ROOF_BACK, RIDGE + 0.012), (0, 0, RIDGE + 0.012), (-0.42, 0, roof(0.42) + 0.012), (-0.42, ROOF_BACK, roof(0.42) + 0.012)], 0.01, "old felt")
        self.barge("barge", 0.045, -WIDE - 0.02, WIDE + 0.02, roof, "plank")
        self.barge("barge", ROOF_BACK - 0.045, -WIDE - 0.02, SHED["x"][0], roof, "plank", out=-1)
        for x, low in ((0.0, roof(0) - ROOF - 0.24), (2.57, roof(2.57) - ROOF - 0.19), (-2.57, roof(2.57) - ROOF - 0.19)):  # the beams that carry the edge of the roof
            self.box("purlin", x - 0.06, x + 0.06, FRONT - 0.02, -0.06, low, low + 0.20, "black")
            self.box("purlin end", x - 0.06, x + 0.06, -0.06, -0.055, low, low + 0.20, "weathered")

        # the front: the wide window, the double door, the narrow window, and the gable over them
        top, sill = 5.82, 3.76
        for x0, x1, z0 in ((2.39, EAST, 3.30), (WEST, -2.31, 3.30), (1.53, 1.66, 3.70)):
            self.box("corner boards", x0, x1, FRONT - 0.12, FRONT + 0.015, z0, 5.88, "weathered")
        for x in (2.44, 2.575, -2.36, -2.55):
            self.box("corner boards", x - 0.05, x + 0.05, FRONT + 0.015, FRONT + 0.035, 3.30, 5.86, "weathered")
        self.box("header", WEST, EAST, FRONT - 0.12, FRONT + 0.03, top, 5.88, "weathered")
        self.box("sill", 1.62, 2.39, FRONT - 0.10, FRONT + 0.02, 3.64, sill, "black")
        self.box("sill", -2.31, 1.53, FRONT - 0.10, FRONT + 0.02, 3.70, sill, "black")
        self.box("boards under the window", 1.66, 2.39, FRONT - 0.10, FRONT, 3.30, 3.64, "pale boards")
        self.pane("y", FRONT, -2.31, 0.08, sill, top, "clear")
        self.pane("y", FRONT, 1.66, 2.39, sill, top, "clear")
        for x0, x1 in ((0.10, 0.81), (0.82, 1.53)):
            self.pane("y", FRONT + 0.01, x0, x1, sill, top, "clear", frame=0.11, panel=0.40)
        self.box("handle", 0.745, 0.765, FRONT + 0.01, FRONT + 0.06, 4.70, 4.86, "metal")
        self.box("tie beam", -2.72, 2.72, FRONT - 0.10, FRONT + 0.06, 5.88, 6.07, "black")
        self.box("king post", -0.07, 0.07, FRONT - 0.09, FRONT + 0.05, 6.07, rise(0.07), "black")
        for s in (-1, 1):
            wide = [(s * 0.07, 6.07), (s * 2.32, 6.07), (s * 0.07, rise(0.07) - 0.10)]
            ring = [(x, FRONT, z) for x, z in (wide if s > 0 else [wide[1], wide[0], wide[2]])]
            self.solid("gable panel", ring, 0.03, "white")
            self.box("panel joint", *sorted((s * 1.24, s * 1.29)), FRONT, FRONT + 0.006, 6.08, rise(1.27) - 0.10, "pale boards")
            self.box("red edge", *sorted((s * 0.07, s * 2.30)), FRONT, FRONT + 0.012, 6.07, 6.085, "red trim")
            self.box("red edge", *sorted((s * 0.07, s * 0.085)), FRONT, FRONT + 0.012, 6.07, rise(0.07) - 0.10, "red trim")
            edge = [(s * 0.07, rise(0.07) - 0.12), (s * 2.32, 6.055), (s * 2.60, rise(2.60)), (s * 0.07, rise(0.07))]  # the black rafter in the gable
            self.solid("gable rafter", [(x, FRONT + 0.03, z) for x, z in (edge if s > 0 else [edge[1], edge[0], edge[3], edge[2]])], 0.10, "black")
        for x in (2.52, -2.50):  # the lamps by the corners
            self.tube("lamp arm", [(x, FRONT + 0.03, 5.44), (x, FRONT + 0.20, 5.44), (x, FRONT + 0.26, 5.36)], 0.018, "metal")
            self.tube("lamp", [(x, FRONT + 0.26, 5.40), (x, FRONT + 0.26, 5.30)], 0.055, "metal")
            self.tube("lamp shade", [(x, FRONT + 0.26, 5.315), (x, FRONT + 0.26, 5.300)], 0.145, "metal")

        # the other walls. The boards of the east wall end in the air; behind them the ground goes up
        eaves = rise(EAST) + 0.02
        holes = [(1.15, 2.42, 4.68, 5.76), (2.66, 3.95, 4.68, 5.76), (5.25, 6.85, 4.98, 5.45), (8.95, 10.05, 5.38, 5.82), (10.50, 11.85, 5.38, 5.82)]  # along the wall from the roof edge, and up
        at, foot = 0.81, lambda s: 3.55 if s < 4.1 else 3.80
        for a, b, c, d in holes:
            self.wall_piece(EAST, at, a, foot(a - 0.1), eaves)
            self.box("east wall", EAST - 0.10, EAST, -b, -a, foot(a), c, "pale boards")
            self.box("east wall", EAST - 0.10, EAST, -b, -a, d, eaves, "pale boards")
            at = b
        self.wall_piece(EAST, at, -BACK, foot(at), eaves)
        for a, b, c, d in holes[:2]:
            self.pane("x", EAST, -b, -a, c, d, "clear")
        for a, b, c, d in holes[2:]:
            self.pane("x", EAST, -b, -a, c, d, "glass", split=((-(a + b) / 2),) if a > 8 else ())
        for a, b, z in ((1.05, 4.05, 4.68), (5.10, 7.0, 4.98), (8.80, 10.2, 5.38), (10.35, 12.0, 5.38)):
            self.box("window sill", EAST, EAST + 0.07, -b, -a, z - 0.045, z, "black")
        for low, high in ((2.6, 2.95), (2.95, 3.15), (3.15, 3.35), (3.35, FLOOR - 0.10)):  # in bands, because only a strip of it shows over the ground
            self.box("foundation", WEST + 0.10, EAST - 0.12, BACK + 0.12, FRONT - 0.14, low, high, "concrete")
        self.box("foundation", WEST + 0.10, EAST - 0.12, BACK + 0.12, -5.0, FLOOR - 0.10, HIGH_FLOOR - 0.10, "concrete")
        self.box("west wall", WEST, WEST + 0.10, BACK, PORCH_BACK + 0.55, 3.55, eaves, "black boards")
        self.cladding("west board", "x", WEST, BACK + 0.05, PORCH_BACK + 0.45, 3.55, lambda s: eaves, "black boards", out=-1)
        self.box("west wall", WEST, WEST + 0.10, PORCH_BACK + 0.55, FRONT - 0.12, FLOOR, eaves, "grey boards")

        # the back, with its door on the level of the high floor
        door = 0.30, 1.00
        for x0, x1 in ((WEST, door[0]), (door[1], EAST)):
            ring = [(x1, BACK, 3.60), (x0, BACK, 3.60), (x0, BACK, rise(x0))] + ([(0, BACK, rise(0))] if x0 < 0 < x1 else []) + [(x1, BACK, rise(x1))]
            self.solid("back wall", ring, 0.10, "black boards")
        self.solid("back wall", [(door[1], BACK, 5.95), (door[0], BACK, 5.95), (door[0], BACK, rise(door[0])), (door[1], BACK, rise(door[1]))], 0.10, "black boards")
        self.box("back wall", *door, BACK, BACK + 0.10, 3.60, HIGH_FLOOR, "black boards")
        for x0, x1 in ((WEST + 0.02, door[0] - 0.03), (door[1] + 0.03, SHED["x"][0] + 0.1)):
            self.cladding("back board", "y", BACK, x0, x1, 3.62, rise, "black boards", out=-1)
        self.box("back door", door[0] + 0.02, door[1] - 0.02, BACK + 0.01, BACK + 0.06, HIGH_FLOOR + 0.02, 5.93, "white boards")
        self.box("handle", 0.92, 0.94, BACK - 0.05, BACK + 0.01, 5.02, 5.16, "black")
        self.box("handle", 0.83, 0.94, BACK - 0.05, BACK - 0.03, 5.02, 5.04, "black")

        # the chimney, and the gutters with their pipes down
        self.box("chimney", -2.62, -2.03, -4.98, -4.54, 6.0, 7.07, "white")
        self.box("chimney top", -2.65, -2.00, -5.01, -4.51, 7.07, 7.10, "metal")
        for x in (-2.52, -2.14):
            for y in (-4.88, -4.64):
                self.box("chimney hat", x - 0.012, x + 0.012, y - 0.012, y + 0.012, 7.10, 7.23, "black")
        peak = (-2.33, -4.76, 7.33)
        rim = [(-2.60, -4.96, 7.23), (-2.06, -4.96, 7.23), (-2.06, -4.56, 7.23), (-2.60, -4.56, 7.23)]
        self.add_mesh("old chimney hat", [self.f(*p) for p in (*rim, peak)], [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4), (3, 2, 1, 0)], "black")
        self.f.beam("old gutter", (WIDE + 0.05, SHED["north"][0], EAVE - 0.17), (WIDE + 0.05, 0.0, EAVE - 0.17), 0.11, 0.075, "black")
        self.f.beam("old gutter", (-WIDE - 0.05, PORCH_FRONT, EAVE - 0.17), (-WIDE - 0.05, 0.0, EAVE - 0.17), 0.11, 0.075, "black")
        for s, down in ((1, 3.30), (-1, FLOOR)):
            x = s * (WIDE + 0.05)
            near = s * 2.72 if s > 0 else -2.70
            self.tube("downpipe", [(x, -0.12, 5.77), (x, -0.12, 5.62), (x - s * 0.10, -0.20, 5.52), (near + s * 0.06, -0.72, 5.40), (near, -0.76, 5.32), (near, -0.76, down)], 0.042, "black")

    def wall_piece(self, x, a, b, z0, z1):
        if b - a > 0.01:
            self.box("east wall", x - 0.10, x, -b, -a, z0, z1, "pale boards")

    # ---------- what shows through the big windows ----------
    def front_room(self):
        back = -5.0
        x0, x1, y1, high = WEST + 0.10, EAST - 0.10, FRONT - 0.10, 5.90
        self.box("room floor", x0, x1, back, y1, FLOOR - 0.03, FLOOR, "laminate")
        self.box("room ceiling", x0, x1, back, y1, high, high + 0.02, "white")
        self.box("room wall", x0, x0 + 0.012, back, y1, FLOOR, high, "white wall")
        for a, b, c, d in ((0.91, 1.15, FLOOR, high), (1.15, 2.42, FLOOR, 4.68), (1.15, 2.42, 5.76, high), (2.42, 2.66, FLOOR, high), (2.66, 3.95, FLOOR, 4.68), (2.66, 3.95, 5.76, high), (3.95, 5.0, FLOOR, high)):
            self.box("room wall", x1 - 0.012, x1, -b, -a, c, d, "white wall")
        # the corridor, two steps up
        way = 0.20, 0.90
        for a, b in ((x0, way[0]), (way[1], x1)):
            self.box("room wall", a, b, back - 0.10, back, FLOOR, high, "white wall")
        self.box("room wall", *way, back - 0.10, back, 5.80, high, "white wall")
        self.box("inner step", way[0], way[1], back - 0.30, back + 0.02, FLOOR, FLOOR + 0.18, "white")
        self.box("corridor floor", way[0], way[1], back - 3.4, back - 0.28, HIGH_FLOOR - 0.05, HIGH_FLOOR, "laminate")
        for x in (way[0] - 0.02, way[1]):
            self.box("corridor wall", x, x + 0.02, back - 3.4, back - 0.10, FLOOR, high, "white wall")
        self.box("corridor end", way[0], way[1], back - 3.42, back - 3.4, FLOOR, high, "white wall")
        self.box("corridor ceiling", way[0], way[1], back - 3.4, back - 0.10, 5.88, high, "white")
        # the fireplace in the corner under the chimney
        self.f.box("old fireplace", (x0 + 0.01, back + 0.01, FLOOR), (-1.05, -4.42, 4.95), "old brick")
        self.box("fire", -2.05, -1.45, -4.425, -4.415, 3.98, 4.55, "black")
        self.box("mantel", x0 + 0.01, -0.98, back + 0.01, -4.34, 4.95, 5.03, "white")
        self.box("chimney breast", x0 + 0.01, -1.25, back + 0.01, -4.55, 5.03, high, "white")
        for k, (x, r) in enumerate(((-1.95, 0.05), (-1.75, 0.045), (-1.45, 0.06), (-1.2, 0.04))):
            self.tube("jar", [(x, -4.42, 5.035), (x, -4.42, 5.035 + 0.10 + 0.03 * (k % 2))], r, "grey boards")
        # the table by the east window, chairs, an armchair, and the curtains
        self.box("table", 1.15, 2.20, -3.10, -1.55, 4.42, 4.46, "white")
        for x in (1.22, 2.12):
            for y in (-3.02, -1.63):
                self.box("table leg", x - 0.03, x + 0.03, y - 0.03, y + 0.03, FLOOR, 4.42, "wood")
        for x, y, turn in ((0.92, -2.75, 1), (0.92, -1.95, 1), (1.68, -3.38, 0), (1.68, -1.28, 2)):
            self.box("chair", x - 0.22, x + 0.22, y - 0.22, y + 0.22, 4.14, 4.20, "lid")
            bx, by = {0: (0, -0.21), 1: (-0.21, 0), 2: (0, 0.21)}[turn]
            self.box("chair", x + bx - (0.02 if bx else 0.21), x + bx + (0.02 if bx else 0.21), y + by - (0.02 if by else 0.21), y + by + (0.02 if by else 0.21), 4.20, 4.58, "lid")
            for a in (-0.18, 0.18):
                for b in (-0.18, 0.18):
                    self.box("chair leg", x + a - 0.015, x + a + 0.015, y + b - 0.015, y + b + 0.015, FLOOR, 4.14, "wood")
        self.box("armchair", -1.75, -1.0, -3.1, -2.35, FLOOR + 0.12, 4.15, "lid")
        self.box("armchair", -1.75, -1.0, -3.22, -3.05, FLOOR + 0.12, 4.62, "lid")
        for x in (-1.80, -0.98):
            self.box("armchair", x - 0.05, x + 0.05, -3.1, -2.35, FLOOR + 0.12, 4.36, "lid")
        for a, b in ((-2.24, -1.78), (1.74, 2.26)):  # each in folds
            n = 9
            for k in range(n):
                x = a + (b - a) * k / n
                self.box("curtain", x, x + (b - a) / n * 0.86, FRONT - 0.20 - 0.03 * (k % 2), FRONT - 0.185 - 0.03 * (k % 2), FLOOR + 0.05, 5.80, "old curtain")

    # ---------- the porch ----------
    def porch(self):
        rise = lambda x: porch_roof(x) - ROOF - 0.02
        west = lambda y: -7.39 + (y - PORCH_FRONT) / (PORCH_BACK - PORCH_FRONT) * 0.70  # its edge follows the rock
        a, b = west(PORCH_BACK), west(PORCH_FRONT)
        self.slope("porch roof", [(PORCH_RIDGE, PORCH_BACK, PORCH_TOP), (PORCH_RIDGE, PORCH_FRONT, PORCH_TOP), (b, PORCH_FRONT, porch_roof(b)), (a, PORCH_BACK, porch_roof(a))], under="white wall")
        self.slope("porch roof", [(VALLEY, PORCH_BACK, porch_roof(VALLEY)), (VALLEY, PORCH_FRONT, porch_roof(VALLEY)), (PORCH_RIDGE, PORCH_FRONT, PORCH_TOP), (PORCH_RIDGE, PORCH_BACK, PORCH_TOP)], under="white wall")
        self.barge("porch barge", PORCH_FRONT + 0.045, b - 0.02, VALLEY - 0.05, porch_roof, "plank")
        self.barge("porch barge", PORCH_BACK - 0.045, a - 0.02, VALLEY + 0.02, porch_roof, "white", wide=0.24, out=-1, second=False)
        for k in range(8):  # the rafters underneath
            y = PORCH_BACK + 0.55 + 0.62 * k
            for x0, x1 in ((west(y) + 0.25, PORCH_RIDGE - 0.07), (PORCH_RIDGE + 0.07, VALLEY)):
                self.solid("porch rafter", [(x0, y, rise(x0) - 0.09), (x1, y, rise(x1) - 0.09), (x1, y, rise(x1)), (x0, y, rise(x0))], 0.045, "white")
        # the front: two posts, the beam over them and the clear gable
        front = -0.92
        self.box("porch post", -4.80, -4.67, front - 0.065, front + 0.065, FLOOR - 0.01, 5.83, "black")
        self.box("porch post", -4.67, -4.53, front - 0.06, front + 0.07, FLOOR - 0.01, 5.83, "weathered")
        self.box("porch beam", -6.95, WEST, front - 0.07, front + 0.07, 5.83, 6.05, "black")
        self.box("porch king post", -4.80, -4.63, front - 0.06, front + 0.06, 6.05, rise(-4.7), "black")
        self.box("porch ridge beam", PORCH_RIDGE - 0.06, PORCH_RIDGE + 0.06, PORCH_BACK + 0.45, -0.38, rise(PORCH_RIDGE) - 0.21, rise(PORCH_RIDGE) - 0.01, "black")
        self.box("porch side beam", -6.72, -6.60, PORCH_BACK + 0.45, -0.40, rise(-6.66) - 0.19, rise(-6.66) - 0.01, "black")
        for x0, x1 in ((-6.70, -4.80), (-4.63, -2.75)):
            top = lambda x: rise(x) - 0.01
            peak = x1 if x1 < -4.7 else x0
            foot = x0 if x1 < -4.7 else x1
            ring = [(x0, front, 6.05), (x1, front, 6.05), (peak, front, top(peak))] if peak == x1 else [(x0, front, 6.05), (x1, front, 6.05), (foot, front, max(top(foot), 6.06)), (peak, front, top(peak))]
            self.solid("porch gable glass", ring, 0.012, "clear")
        # the floor runs on past the door as the upper of two steps
        self.plank("porch floor", -6.05, WEST, -5.15, -0.33, FLOOR - 0.03, FLOOR - 0.005, "terrace", 0)
        self.plank("upper step", WEST, 1.70, FRONT + 0.02, -0.33, FLOOR - 0.06, FLOOR - 0.03, "terrace", 0)
        self.plank("upper step front", -6.05, 1.70, -0.36, -0.33, LOW_STEP, FLOOR - 0.03)
        self.plank("upper step side", 1.67, 1.70, FRONT + 0.02, -0.33, LOW_STEP, FLOOR - 0.06)
        self.plank("lower step", -6.0, 1.99, -0.36, 0.05, LOW_STEP - 0.03, LOW_STEP, "terrace", 0)
        self.plank("lower step", 1.70, 1.99, FRONT + 0.02, -0.36, LOW_STEP - 0.03, LOW_STEP, "terrace", 0)
        self.plank("lower step front", -6.0, 1.99, 0.02, 0.05, DECK, LOW_STEP - 0.03)
        self.plank("lower step side", 1.96, 1.99, FRONT + 0.02, 0.05, DECK, LOW_STEP - 0.03)
        # the low white wall on the rock to the west, with its post and the three birds
        self.solid("porch side wall", [(-6.55, -5.2, 4.0), (-6.55, -0.95, 4.0), (-6.55, -0.95, 5.32), (-6.55, -2.3, 5.66), (-6.55, -3.4, 5.90), (-6.55, -5.2, 5.90)], 0.17, "white")
        self.box("porch corner post", -6.78, -6.68, -1.02, -0.90, 5.32, 5.83, "black")
        self.box("porch corner post", -6.68, -6.60, -1.02, -0.90, 5.32, 5.83, "white")
        for y, z, size in ((-1.64, 5.36, 0.16), (-1.42, 5.24, 0.12), (-1.24, 5.13, 0.11)):
            bird = [(0.0, -0.5), (0.12, -0.05), (0.75, 0.25), (0.15, 0.22), (0.30, 0.95), (-0.12, 0.30), (-0.62, 0.05), (-0.15, -0.02)]
            self.solid("bird", [(-6.545, y - u * size, z + v * size) for u, v in bird], 0.006, "black")
        # the back wall: white boards inside, black outside, a clear gable, and the bricked-up niche beside the cabin
        x0, x1, back = -6.30, WEST, -5.25
        self.box("porch back wall", x0, x1, back + 0.02, back + 0.12, 3.50, 5.97, "white wall")
        self.box("porch back wall", x0, x1, back, back + 0.02, 3.55, 5.97, "black boards")
        self.cladding("porch back board", "y", back, x0 + 0.03, -3.64, 3.56, lambda x: 5.95, "black boards", out=-1)
        self.box("porch back beam", x0 - 0.1, x1, back - 0.01, back + 0.11, 5.97, 6.05, "black")
        self.box("porch back king post", -4.61, -4.50, back, back + 0.10, 6.05, rise(-4.55), "black")
        self.solid("porch gable glass", [(-4.61, back + 0.06, 6.05), (-6.35, back + 0.06, 6.05), (-4.61, back + 0.06, rise(-4.61))], 0.012, "clear")
        self.solid("porch gable glass", [(-2.85, back + 0.06, 6.05), (-4.50, back + 0.06, 6.05), (-4.50, back + 0.06, rise(-4.50))], 0.012, "clear")
        self.box("niche", -3.60, -3.45, back - 0.05, back, 3.60, 4.97, "white")
        self.box("niche", -3.45, WEST - 0.02, back - 0.05, back, 4.78, 4.97, "white")
        self.box("niche stone", -3.45, WEST - 0.02, back - 0.03, back, 4.37, 4.78, "white boards")
        self.f.box("old niche brick", (-3.45, back - 0.012, 3.60), (WEST - 0.02, back, 4.37), "old brick")
        self.tube("wall pipe", [(-6.2, back - 0.08, 3.57), (-3.05, back - 0.08, 3.55)], 0.035, "white")
        self.box("black board", -5.28, -4.74, back + 0.12, back + 0.17, 4.93, 5.50, "black")
        # on the roof: the corrugated skylight and a pipe
        y0, y1, over = -4.15, -2.15, 0.07
        self.solid("skylight", [(-5.27, y0, porch_roof(-5.27) + over), (PORCH_RIDGE, y0, PORCH_TOP + over), (PORCH_RIDGE, y1, PORCH_TOP + over), (-5.27, y1, porch_roof(-5.27) + over)], 0.05, "corrugated")
        self.solid("skylight", [(PORCH_RIDGE, y0, PORCH_TOP + over), (-3.91, y0, porch_roof(-3.91) + over), (-3.91, y1, porch_roof(-3.91) + over), (PORCH_RIDGE, y1, PORCH_TOP + over)], 0.05, "corrugated")
        self.tube("vent", [(-6.23, -5.23, 6.1), (-6.23, -5.23, 6.55)], 0.045, "black")
        self.tube("vent", [(-6.23, -5.23, 6.55), (-6.23, -5.23, 6.63)], 0.075, "black")
        # the table and chairs in there
        self.tube("porch table", [(-3.75, -3.0, 4.43), (-3.75, -3.0, 4.46)], 0.62, "wood")
        for s in (-1, 1):
            self.f.beam("old porch table leg", (-3.75 - 0.42 * s, -2.75, FLOOR), (-3.75 + 0.42 * s, -2.75, 4.42), 0.05, 0.05, "wood")
            self.f.beam("old porch table leg", (-3.75 - 0.42 * s, -3.25, FLOOR), (-3.75 + 0.42 * s, -3.25, 4.42), 0.05, 0.05, "wood")

    # ---------- the woodshed ----------
    def shed(self):
        (yr, zr), (yn, zn), (ys, zs), (x0, x1) = (SHED[k] for k in ("ridge", "north", "south", "x"))
        up = lambda y: zr - (zr - (zn if y > yr else zs)) * (y - yr) / ((yn if y > yr else ys) - yr)
        rise = lambda y: up(y) - ROOF - 0.02
        self.slope("shed roof", [(x0, yr, zr), (x1, yr, zr), (x1, yn, zn), (WIDE - 0.05, yn, zn)])
        self.slope("shed roof", [(x0, ys, zs), (x1, ys, zs), (x1, yr, zr), (x0, yr, zr)])
        for x, ends, out in ((x1 + 0.04, (ys, yn), True), (x0 - 0.04, (ys, yr + 0.02), False)):
            for a, b in ((ends[0], yr), (yr, ends[1])):
                if abs(b - a) > 0.1:
                    ring = [(x, a, up(a) - 0.20), (x, b, up(b) - 0.20), (x, b, up(b) + 0.025), (x, a, up(a) + 0.025)]
                    self.solid("shed barge", ring if out else [ring[k] for k in (1, 0, 3, 2)], 0.045, "plank", True)
        wall, plinth, left, right = -13.20, 4.14, 4.10, 7.45
        self.box("shed plinth", left + 0.05, right + 0.1, wall - 0.05, -12.20, 3.30, plinth, "flags")
        doors = (4.33, 5.12), (6.17, 6.92)
        z0, z1 = 4.35, 5.80
        for a, b in ((left, doors[0][0]), (doors[0][1], doors[1][0]), (doors[1][1], right)):
            self.box("shed wall", a, b, wall - 0.08, wall, plinth - 0.5, rise(wall), "annex boards")
        for n, (a, b) in enumerate(doors):
            self.box("shed wall", a, b, wall - 0.08, wall, plinth - 0.5, z0, "annex boards")
            self.box("shed wall", a, b, wall - 0.08, wall, z1, rise(wall), "annex boards")
            self.box("shed door", a + 0.01, b - 0.01, wall - 0.04, wall + 0.01, z0 + 0.01, z1 - 0.01, "white boards")
            hinge, way = (a, 1) if n == 0 else (b, -1)
            for z in (4.58, 5.68):
                self.box("hinge", *sorted((hinge - 0.03 * way, hinge + 0.24 * way)), wall + 0.01, wall + 0.02, z - 0.02, z + 0.02, "black")
            self.box("latch", *sorted(((b if n == 0 else a) - 0.08 * way, (b if n == 0 else a) + 0.03 * way)), wall + 0.01, wall + 0.04, 5.22, 5.28, "black")
        self.box("shed wall", left - 0.06, left, -15.70, -12.32, 3.60, 5.60, "annex boards")
        self.box("shed wall", EAST, right, -15.78, -15.70, 3.50, rise(-15.70), "black boards")
        ring = [(right, -15.70, 3.50), (right, wall, 3.50), (right, wall, rise(wall)), (right, yr, rise(yr)), (right, -15.70, rise(-15.70))]
        self.solid("shed end", ring, 0.08, "black boards")
        self.box("shed inner floor", EAST, left - 0.06, -15.70, -12.35, 3.90, 3.97, "wood")
        self.box("shed inner floor", EAST, left - 0.06, -12.37, -12.33, 3.62, 3.97, "wood")
        self.box("shed post", left + 0.02, left + 0.15, -12.36, -12.22, 3.90, rise(-12.3), "annex boards")
        self.box("shed beam", EAST, right + 0.05, -12.36, -12.24, rise(-12.3) - 0.16, rise(-12.3), "annex boards")
        # the stack of firewood in the opening
        for row in range(11):
            for k in range(4):
                x, z = left - 0.12 - 0.105 * k, 4.03 + 0.105 * row
                r = 0.044 + 0.006 * ((row * 7 + k * 3) % 3)
                self.tube("firewood", [(x, -12.95 + 0.02 * (k % 2), z), (x, -12.52 + 0.03 * ((row + k) % 3), z)], r, "wood")

    # ---------- the terrace ----------
    def terrace(self, extrude, railing):
        f = self.f
        ear = [(2.64, 0.18), (3.15, 0.15), (3.15, -0.45), (2.64, -0.45)]  # the bit of floor round the corner by the stair
        ring = [*TERRACE, *ROCK_SIDE, (-6.05, FRONT), (EAST, FRONT), *ear[::-1]]
        extrude("old terrace", [f(*p, 0) for p in ring], DECK - 0.03, DECK, "terrace", "weathered", f.x[:2], True)
        for a, b in zip(TERRACE, TERRACE[1:]):  # the kerb the glass stands against, and two wide boards under it
            for low, high, thick, mat, out in ((DECK - 0.002, KERB, 0.10, "metal", 0.02), (DECK - 0.15, DECK - 0.004, 0.035, "plank", 0.035), (DECK - 0.30, DECK - 0.154, 0.035, "plank", 0.035)):
                self.rail_box(a, b, low, high, thick, out, mat)
        out_ring = [f(*p, 0) for p in self.outside(TERRACE, 0.055)]
        railing(out_ring, DECK + 0.02, 4.335, "clear")
        # the slats that hide the space under it, down to the stones, and the posts on their white footings
        (x0, y0), (x1, y1) = TERRACE[3], TERRACE[2]
        along = lambda s: (x0 + (x1 - x0) * s / 6.52, y0 + (y1 - y0) * s / 6.52)
        for a, b, low in ((0.0, 2.90, 1.62), (2.90, 3.42, 1.88), (3.42, 6.30, 1.92), (6.30, 6.52, 2.02)):
            self.slats(along(b), along(a), low)
        side = (2.62, 1.40), (1.55, 4.26)
        for a, b, low in ((0.0, 0.34, 2.40), (0.34, 0.67, 2.15), (0.67, 1.0, 1.95)):
            p, q = ((side[0][0] + (side[1][0] - side[0][0]) * s, side[0][1] + (side[1][1] - side[0][1]) * s) for s in (a, b))
            self.slats(p, q, low)
        for x, y, foot in ((1.44, 4.14, 1.45), (-0.06, 4.13, 1.45), (-1.52, 4.12, 1.40), (2.50, 3.55, 1.60)):
            self.tube("footing", [(x, y, foot), (x, y, 2.04)], 0.125, "white")
            self.box("terrace post", x - 0.05, x + 0.05, y - 0.05, y + 0.05, 2.04, DECK - 0.03, "pale boards")
        self.box("terrace beam", -4.8, 1.5, 4.02, 4.12, DECK - 0.25, DECK - 0.03, "weathered")
        # the stair down to the grass
        y0, y1, top, foot, ground = STAIR
        for y in (y0 + 0.03, y1 - 0.03):
            f.beam("old stair side", (top, y, DECK - 0.26), (foot + 0.12, y, ground - 0.10), 0.045, 0.22, "weathered")
        for k in range(1, 5):
            x, z = top + (foot - top) * (k - 0.5) / 4.2, DECK - (DECK - ground) * k / 5
            self.box("stair", x - 0.02, x + 0.24, y0 + 0.055, y1 - 0.055, z - 0.04, z, "terrace")
        self.garden_set((-1.82, 0.05))

    def garden_set(self, grill):
        """The round table with its chairs, and the grill. They move to the new deck, the table to the place where it stands today."""
        self.tube("garden table", [(-0.55, 2.35, 4.105), (-0.55, 2.35, 4.13)], 0.74, "table top", 48)
        self.tube("garden table", [(-0.55, 2.35, 4.03), (-0.55, 2.35, 4.115)], 0.79, "wicker", 48)
        self.tube("garden table", [(-0.55, 2.35, DECK), (-0.55, 2.35, 4.04)], 0.30, "wicker", 24)
        for x, y, turn in ((0.80, 2.80, 0.35), (0.05, 3.62, 1.12), (-1.20, 3.58, 2.05), (-1.95, 2.45, 3.05)):
            self.wicker_chair(x, y, turn)
        x, y = grill
        self.box("grill", x - 0.30, x + 0.30, y - 0.27, y + 0.27, DECK + 0.10, 4.22, "black")
        self.tube("grill lid", [(x - 0.30, y, 4.26), (x + 0.30, y, 4.26)], 0.26, "black")
        for a, b in ((x - 0.73, x - 0.31), (x + 0.31, x + 0.72)):
            self.box("grill shelf", a, b, y - 0.23, y + 0.23, 4.17, 4.21, "metal")

    def outside(self, line, off):
        """The same line, moved `off` metres outward."""
        ways = [((b[0] - a[0]) / math.dist(a, b), (b[1] - a[1]) / math.dist(a, b)) for a, b in zip(line, line[1:])]
        out = []
        for k, (x, y) in enumerate(line):
            u, v = ways[max(k - 1, 0)], ways[min(k, len(ways) - 1)]
            nx, ny = u[1] + v[1], -(u[0] + v[0])
            half = (nx * u[1] - ny * u[0]) or 1
            out.append((x + nx / half * off, y + ny / half * off))
        return out

    def rail_box(self, a, b, low, high, thick, out, mat):
        """A board on edge from a to b, its outer face `out` metres outside that line."""
        (p, q), (r, s) = self.outside([a, b], out), self.outside([a, b], out - thick)
        ring = [p, q, s, r]
        verts = [self.f(x, y, z) for z in (low, high) for x, y in ring]
        long = math.dist(a, b)
        faces = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
        uv = [(0.02, 0), (0.02, long), (0.02 + thick, long), (0.02 + thick, 0), (0.02 + high - low, 0), (0.02 + high - low, long), (0.02 + high - low + thick, long), (0.02 + high - low + thick, 0)]
        self.add_mesh("old board", verts, faces, mat, uv)

    def slats(self, a, b, low, high=DECK - 0.32, every=0.067):
        for k in range(int((high - low) / every)):
            z = high - 0.045 - every * k
            self.rail_box(a, b, z, z + 0.045, 0.022, 0.01, "plank")
        for s in (0.02, 0.5, 0.98) if math.dist(a, b) > 1.5 else (0.1,):  # what they are nailed to
            x, y = a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s
            u = ((b[0] - a[0]) / math.dist(a, b), (b[1] - a[1]) / math.dist(a, b))
            x, y = x - u[1] * 0.045, y + u[0] * 0.045
            self.box("slat post", x - 0.024, x + 0.024, y - 0.024, y + 0.024, low, high, "black")

    def wicker_chair(self, x, y, turn):
        """A round armchair of cane, with its back away from the table."""
        n = 26
        verts, faces = [], []
        for k in range(n + 1):
            way = math.radians(-152 + 304 * k / n)
            high = 0.62 + 0.34 * max(0.0, math.cos(way * 0.92)) ** 1.6
            for r, z in ((0.33, 0.03), (0.33 + 0.05 * high, high), (0.285 + 0.05 * high, high), (0.285, 0.03)):
                a = way + turn
                verts.append(self.f(x + r * 1.05 * math.cos(a), y + r * 1.05 * math.sin(a), DECK + z))
        for k in range(n):
            faces += [(4 * k + i, 4 * k + 4 + i, 4 * k + 4 + (i + 1) % 4, 4 * k + (i + 1) % 4) for i in range(4)]
        self.add_mesh("old wicker chair", verts, [*faces, (0, 1, 2, 3), (4 * n + 3, 4 * n + 2, 4 * n + 1, 4 * n)], "wicker")
        self.tube("wicker seat", [(x, y, DECK + 0.08), (x, y, DECK + 0.38)], 0.29, "wicker", 24)
        self.tube("cushion", [(x, y, DECK + 0.38), (x, y, DECK + 0.46)], 0.275, "cushion", 24)
