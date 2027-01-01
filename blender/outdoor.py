"""The roofed place outdoors, parallel to the annex: open along one side, towards the sea, with glass at one end and a stone wall with a fireplace at the other. Its sizes are `place` in
new_cabin.json, and new_site.py knows where it stands and how high it lies.

Axes of its own, from its middle: x across, with the open side at the plus end, and t from the glass to the stone wall. Heights here are above its floor.
"""
import math
import random

import new_cabin as nc
from new_site import PLACE, PLACE_BOX, PLACE_RIDGE

X0, T0, X1, T1 = PLACE_BOX
MID, HALF, SLOPE = (X0 + X1) / 2, (X1 - X0) / 2, math.tan(math.radians(PLACE["pitch"]))
TILT = math.sqrt(1 + SLOPE**2)
CLEAR, TOP = PLACE["clear"], PLACE["clear"] + PLACE["beam"]
SHELL, PANS = 0.022, 0.054  # the boards of the roof, and the steel pans on them
INNER = T1 - PLACE["stone"]  # the inside of the stone wall


def lining(x):
    """The underside of the roof boards."""
    return PLACE_RIDGE - SLOPE * abs(x - MID) - (SHELL + PANS + 0.018) * TILT


class Outdoor(nc.Cabin):
    def __init__(self, frame, sea, floor, tools):
        super().__init__(frame, sea, floor, tools)
        self.chance = random.Random(21)

    def stones(self, x0, x1, low, top, t0, t1, course=(0.15, 0.24), long=(0.24, 0.55), gap=0.012):
        """Natural stone laid in rough courses between x0 and x1, through the whole thickness t0 to t1. `top` can be a height or follow x."""
        full, chance, z = top if callable(top) else lambda x: top, self.chance, low
        peak = max(full(x0), full(x1), full(min(max(MID, x0), x1)))
        while z < peak - 0.02:
            high = z + chance.uniform(*course)
            high = peak if peak - high < 0.09 else high
            x = x0
            while x < x1 - 0.02:
                end = x + chance.uniform(*long)
                end = x1 if x1 - end < 0.16 else end
                tilt, lean = (chance.uniform(-0.012, 0.012) for _ in range(2))
                ring = [(x + gap / 2, z + gap / 2), (end - gap / 2 + (lean if end < x1 else 0), z + gap / 2), (end - gap / 2, high - gap / 2 + tilt), (x + gap / 2 + (lean if x > x0 else 0), high - gap / 2)]
                ring = self.under(ring, full)
                if len(ring) > 2:
                    a, b = (chance.uniform(0, 0.02) for _ in range(2))
                    self.worn("fire stone", ring, t0 + a, t1 - b)
                x = end
            z = high

    @staticmethod
    def under(ring, full):
        """The part of a ring of (x, z) that lies below a roof."""
        kept, room = [], lambda p: full(p[0]) - 0.005 - p[1]
        for a, b in zip(ring, ring[1:] + ring[:1]):
            p, q = room(a), room(b)
            if p >= 0:
                kept.append(a)
            if p * q < 0:
                s = p / (p - q)
                kept.append((a[0] + s * (b[0] - a[0]), a[1] + s * (b[1] - a[1])))
        return kept

    def worn(self, name, ring, t0, t1, r=0.016):
        """A stone with the outline `ring` of (x, z), its edges worn round."""
        n = len(ring)
        verts = [self.f(*self.at(x, t, z)) for t in (t1, t0) for x, z in ring]
        obj = self.add_mesh(name, verts, [tuple(range(n)), tuple(range(n, 2 * n))[::-1]] + [(k, n + k, n + (k + 1) % n, (k + 1) % n) for k in range(n)], "stone")
        edge = obj.modifiers.new("worn", "BEVEL")
        edge.width, edge.segments = r, 1

    def walls(self):
        foot, ground = PLACE["foot"], -0.45
        self.box("place foot", X0, T0 + 0.145, X0 + 0.20, INNER, ground, foot, "concrete")
        self.column("place back wall", [(X0 + 0.01, T0 + 0.02), (X0 + 0.07, T0 + 0.02), (X0 + 0.07, INNER), (X0 + 0.01, INNER)], foot, lining(X0 + 0.01) - 0.005, "weathered")
        self.column("place lining", [(X0 + 0.10, T0 + 0.14), (X0 + 0.14, T0 + 0.14), (X0 + 0.14, INNER), (X0 + 0.10, INNER)], foot, lining(X0 + 0.10) - 0.005, "pine")
        self.box("place sill", X0 + 0.005, T0 + 0.02, X0 + 0.20, INNER, foot, foot + 0.025, "black")
        # the stone wall, all through, and against the rock on its outer side
        self.stones(X0, X1 - 0.02, -0.30, lining, INNER, T1)
        low = lambda x: lining(x) - 0.03
        self.prism("fire mortar", [(X0 + 0.03, -0.30), (X1 - 0.05, -0.30), (X1 - 0.05, low(X1 - 0.05)), (MID, low(MID)), (X0 + 0.03, low(X0 + 0.03))], INNER + 0.035, T1 - 0.035, "mortar")
        # the end with the glass: posts, a low sill and glass all the way up
        for a, b in ((X0 + 0.02, X0 + 0.14), (X1 - 0.14, X1 - 0.02)):
            self.box("place post", a, T0 + 0.02, b, T0 + 0.14, -0.10, TOP, "black")
        self.box("place mullion", MID - 0.035, T0 + 0.04, MID + 0.035, T0 + 0.11, 0.08, TOP, "black")
        self.box("place mullion", MID - 0.035, T0 + 0.04, MID + 0.035, T0 + 0.11, TOP, lining(MID) - 0.19, "black")
        for z0, z1 in ((-0.10, 0.08), (CLEAR, TOP)):
            self.box("place beam", X0 + 0.14, T0 + 0.03, X1 - 0.14, T0 + 0.13, z0, z1, "black")
        for a, b in ((X0 + 0.14, MID - 0.035), (MID + 0.035, X1 - 0.14)):
            self.box("place pane", a, T0 + 0.072, b, T0 + 0.080, 0.08, CLEAR, "clear")
        crown = lambda x: lining(x) - 0.01
        self.f.panel("place gable glass", [self.at(x, T0 + 0.076, z) for x, z in ((X1 - 0.14, TOP), (X0 + 0.14, TOP), (X0 + 0.14, crown(X0 + 0.14)), (MID, crown(MID)), (X1 - 0.14, crown(X1 - 0.14)))], "clear")
        # one beam over the whole opening, from the post by the glass into the stone wall
        self.box("place beam", X1 - 0.13, T0 + 0.14, X1 - 0.03, INNER + 0.05, CLEAR, TOP, "black")

    def roof(self):
        out, top = PLACE["over"], self.floor + PLACE_RIDGE - (PANS + SHELL / 2) * TILT
        own = type(self.f)(self.f(MID, 0, 0), self.f.x)  # the same axes with the ridge at x = 0
        left, right = -HALF - out["back"], HALF + out["open"]
        down = [(1, self.sea - T1 + 0.10, HALF + 0.03, self.floor), (-1, self.sea - T1 - 0.16, -HALF - 0.06, self.floor + PLACE["foot"])]
        self.gable(own, "place", top, (self.sea - T1 - out["stone"], self.sea - T0 + out["glass"]), (left, top + left * SLOPE), (right, top - right * SLOPE), "black", "black", thick=SHELL, board=0.20, under="pine", steel=down)
        self.box("place ridge beam", MID - 0.045, T0 + 0.13, MID + 0.045, INNER + 0.05, lining(MID) - 0.20, lining(MID) - 0.02, "wood")
        count = round((T1 - T0 + out["glass"] + out["stone"] - 0.30) / 0.60)
        first, last = T0 - out["glass"] + 0.16, T1 + out["stone"] - 0.16
        for k in range(count + 1):
            t = first + (last - first) * k / count
            if INNER - 0.03 < t < T1 + 0.03 or abs(t - T0 - 0.076) < 0.05:
                continue
            for end in (left + 0.06, right - 0.06):
                ring = [(0, self.floor + lining(MID) - 0.106), (end, self.floor + lining(MID + end) - 0.106), (end, self.floor + lining(MID + end)), (0, self.floor + lining(MID))]
                own.upright("place rafter", ring if end > 0 else ring, self.sea - t - 0.024, self.sea - t + 0.024, "wood")

    def fireplace(self):
        x0, t0, x1, t1 = PLACE["fire"]
        a, b, deep = x0 + 0.30, x1 - 0.30, t0 + 0.02
        hearth, head, shelf = 0.45, 1.05, 1.50
        for x, y in ((x0, a), (b, x1)):  # the two sides, and the base with a niche for wood in it
            self.stones(x, y, 0.0, hearth - 0.05, t0, t1, (0.17, 0.22), (0.2, 0.34))
            self.stones(x, y, hearth, head + 0.17, t0, t1, (0.16, 0.22), (0.2, 0.34))
        for x, y, z0, z1 in ((x0, a, 0.0, shelf), (b, x1, 0.0, shelf), (a - 0.05, b + 0.05, head + 0.17, shelf)):
            self.box("fire mortar", x + 0.03, t0 + 0.04, y - 0.03, t1, z0, z1, "mortar")
        self.box("fire niche", a - 0.03, t1 - 0.16, b + 0.03, t1, 0.0, hearth - 0.05, "slate")
        self.box("hearth", x0 - 0.05, t0 - 0.12, x1 + 0.05, t1, hearth - 0.05, hearth, "slate")
        self.box("fire back", a, t1 - 0.14, b, t1, hearth, head, "firebrick")
        for x, y in ((a, a + 0.04), (b - 0.04, b)):
            self.box("fire side", x, deep + 0.03, y, t1 - 0.14, hearth, head, "firebrick")
        self.box("fire roof", a, deep + 0.03, b, t1, head - 0.02, head, "black")
        self.worn("fire stone", [(x0 + 0.30, head), (x1 - 0.30, head), (x1 - 0.30, head + 0.17), (x0 + 0.30, head + 0.17)], t0, t1, 0.012)  # one long stone over the opening
        self.stones(x0, x1, head + 0.17, shelf, t0, t1, (0.14, 0.16), (0.28, 0.5))
        self.box("mantel", x0 - 0.05, t0 - 0.05, x1 + 0.05, t1, shelf, shelf + 0.05, "slate")
        # wood in the niche, and a fire
        for row in range(3):
            for k in range(7 - row % 2):
                u = a + 0.06 + 0.045 * (row % 2) + 0.092 * k
                if u < b - 0.04:
                    self.tube("fire log", [(u, t0 + 0.05 + 0.02 * ((k + row) % 3), 0.05 + 0.084 * row), (u, t1 - 0.20, 0.05 + 0.084 * row)], 0.041 + 0.004 * ((3 * row + k) % 2), "wood")
        mid, back = (a + b) / 2, (t0 + t1) / 2 + 0.06
        self.box("embers", mid - 0.24, back - 0.13, mid + 0.24, back + 0.12, hearth, hearth + 0.03, "embers")
        for (u, v, w), (p, q, r) in (((-0.28, -0.09, 0.07), (0.20, 0.07, 0.07)), ((-0.18, 0.10, 0.07), (0.28, -0.08, 0.08)), ((-0.22, -0.02, 0.16), (0.22, 0.03, 0.15))):
            self.tube("burning log", [(mid + u, back + v, hearth + w), (mid + p, back + q, hearth + r)], 0.042, "firebrick")
        for u, v, tall, wide, mat in ((-0.13, 0.00, 0.20, 0.040, "flame"), (-0.03, -0.02, 0.33, 0.055, "flame"), (0.08, 0.02, 0.27, 0.050, "flame"), (0.02, 0.05, 0.24, 0.050, "embers"), (-0.08, 0.05, 0.26, 0.045, "embers"), (0.16, -0.01, 0.15, 0.035, "flame"), (-0.19, 0.03, 0.12, 0.030, "flame")):
            self.lathe("flame", mid + u, back + v, hearth + 0.13, [(wide * r, tall * h) for r, h in ((0.3, 0.0), (0.85, 0.10), (1.0, 0.24), (0.85, 0.42), (0.55, 0.62), (0.25, 0.82), (0.0, 1.0))], mat, 12)
        # a flue of black steel up through the ridge
        self.pipe("flue", mid, t1 - 0.28, shelf + 0.05, lining(MID) + 0.02, 0.10, "black")
        self.pipe("flue collar", mid, t1 - 0.28, shelf + 0.05, shelf + 0.09, 0.135, "black")
        chimney(self, mid, t1 - 0.28, lining(MID), PLACE_RIDGE, PLACE_RIDGE + PLACE["chimney"])

    def inside(self):
        self.box("place floor", X0 + 0.20, T0 + 0.01, X1, INNER, -0.16, 0.0, "flags")
        x0, t0, x1, t1 = PLACE["benches"][0]
        for k in range(5):
            u = x0 + k * (x1 - x0) / 5
            self.soft("bench", u + 0.006, t0, u + (x1 - x0) / 5 - 0.006, t1, 0.37, 0.41, "wood", 0.008)
        self.box("bench front", x1 - 0.06, t0, x1 - 0.03, t1, 0.05, 0.37, "pine")
        self.box("bench end", x0, t1 - 0.05, x1 - 0.03, t1 - 0.02, 0.0, 0.37, "pine")
        seats = 3
        for k in range(seats):
            a, b = t0 + (t1 - t0) * k / seats + 0.01, t0 + (t1 - t0) * (k + 1) / seats - 0.01
            self.soft("bench cushion", x0 + 0.02, a, x1 - 0.01, b, 0.41, 0.50, "sofa", 0.03)
            self.soft("bench cushion", x0, a + 0.03, x0 + 0.13, b - 0.03, 0.49, 0.90, "sofa", 0.05)
        a0, b0, a1, b1 = PLACE["benches"][1]
        for k in range(5):
            v = b0 + k * (b1 - b0) / 5
            self.soft("bench", a0, v + 0.006, a1, v + (b1 - b0) / 5 - 0.006, 0.37, 0.41, "wood", 0.008)
        self.box("bench front", a0, b1 - 0.06, a1 - 0.03, b1 - 0.03, 0.05, 0.37, "pine")
        self.box("bench end", a1 - 0.05, b0, a1 - 0.02, b1 - 0.03, 0.0, 0.37, "pine")
        self.soft("bench cushion", a0 + 0.01, b0 + 0.01, a1 - 0.01, b1 - 0.01, 0.41, 0.50, "sofa", 0.03)
        for x, t, color in ((x0 + 0.20, t0 + 0.62, "mustard"), (x0 + 0.20, t0 + 1.75, "teal"), (x0 + 0.21, t1 - 0.35, "linen")):
            self.decorate({"kind": "cushion", "at": [x, t, 0.50], "color": color})
        self.soft("throw", x0 + 0.10, t1 - 0.62, x1 + 0.005, t1 - 0.10, 0.495, 0.525, "linen", 0.012)
        for item in PLACE["furniture"]:
            self.furnish(item)
        table = PLACE["furniture"][0]
        x, t, high = (table["box"][0] + table["box"][2]) / 2, (table["box"][1] + table["box"][3]) / 2, table["height"]
        self.decorate({"kind": "bowl", "at": [x, t + 0.18, high]})
        for u, v, mat in ((-0.18, -0.42, "ceramic"), (0.20, -0.30, "teal"), (0.19, 0.48, "ceramic")):
            self.lathe("mug", x + u, t + v, high, [(0.0, 0.0), (0.034, 0.0), (0.038, 0.085), (0.032, 0.085), (0.03, 0.01), (0.0, 0.01)], mat, 16)
        self.lathe("place lamp", x, t, 1.72, [(0.19, 0.0), (0.05, 0.15), (0.02, 0.19), (0.0, 0.19), (0.0, 0.185), (0.04, 0.145), (0.18, 0.0), (0.19, 0.0)], "black", 32)
        self.lathe("place bulb", x, t, 1.74, [(0.0, 0.0), (0.035, 0.02), (0.045, 0.05), (0.03, 0.09), (0.0, 0.10)], "lamp", 16)
        self.pipe("cord", x, t, 1.90, lining(x) - 0.02, 0.005, "black", 8)
        # by the fire: an easy chair, more wood, and a lantern
        a, b = X1 - 0.94, INNER - 1.62
        self.soft("easy chair", a, b, a + 0.64, b + 0.66, 0.27, 0.34, "wood", 0.015)
        for v in (b, b + 0.61):
            self.soft("easy chair", a - 0.02, v, a + 0.68, v + 0.05, 0.53, 0.57, "wood", 0.015)
            for u in (a + 0.02, a + 0.60):
                self.box("easy chair leg", u, v, u + 0.05, v + 0.05, 0.0, 0.53, "wood")
        self.soft("easy cushion", a + 0.01, b + 0.06, a + 0.60, b + 0.60, 0.34, 0.45, "linen", 0.04)
        self.soft("easy cushion", a + 0.50, b + 0.06, a + 0.64, b + 0.60, 0.42, 0.88, "linen", 0.05)
        self.decorate({"kind": "logs", "at": [X1 - 0.45, INNER - 0.32]})
        for u, v in ((PLACE["fire"][0] - 0.25, INNER - 0.25), (X1 - 0.30, T0 + 0.35)):
            self.box("lantern", u - 0.07, v - 0.07, u + 0.07, v + 0.07, 0.0, 0.02, "black")
            self.box("lantern", u - 0.07, v - 0.07, u + 0.07, v + 0.07, 0.23, 0.26, "black")
            for p in (-0.065, 0.055):
                for q in (-0.065, 0.055):
                    self.box("lantern", u + p, v + q, u + p + 0.01, v + q + 0.01, 0.02, 0.23, "black")
            self.pipe("candle", u, v, 0.02, 0.13, 0.028, "lit shade", 14)
            self.tube("lantern grip", [(u - 0.05, v, 0.26), (u - 0.03, v, 0.33), (u + 0.03, v, 0.33), (u + 0.05, v, 0.26)], 0.005, "black")

    def build(self):
        self.walls()
        self.roof()
        self.fireplace()
        self.inside()


def chimney(made, x, t, low, skin, top, r=0.14):
    """A chimney of black steel through a roof: a collar where it comes out at the height `skin`, and a hat against the rain."""
    made.pipe("chimney", x, t, low, top, r, "steel trim")
    made.pipe("chimney collar", x, t, skin - 0.16, skin + 0.10, r + 0.035, "steel trim")
    made.pipe("chimney hat", x, t, top + 0.09, top + 0.105, r + 0.06, "steel trim")
    for k in range(3):
        a, b = x + (r - 0.01) * math.cos(k * math.tau / 3), t + (r - 0.01) * math.sin(k * math.tau / 3)
        made.pipe("chimney hat", a, b, top - 0.03, top + 0.09, 0.008, "steel trim", 6)
