"""The cabin next door with its terrace, stairs and jetties, and the roofs behind it on the same headland. The sizes are in next_door.json, which also says how they were measured.

x is east along the gable towards the sea, y out to the sea from the edge of the roof there, z above the sea. Only what can be seen from our own plot and from the water
is made with care, in flat pieces and without small parts: this is looked at from 10 to 60 m away.
"""
import json
import math
from pathlib import Path

import numpy as np

import old_cabin
from new_site import _sheet, _sheet_at, beside, corrected, national, shore, site, sure_of_shore

HERE = Path(__file__).resolve().parent
N, PLACE = json.loads((HERE / "next_door.json").read_text()), site["neighbour"]
ROOF, WALLS, GABLE, DECK, STAIRS = (N[k] for k in ("roof", "walls", "gable", "deck", "stairs"))
SLOPE = math.tan(math.radians(ROOF["pitch"]))
THICK = 0.20  # the roof under the tiles
START = np.array(PLACE["ridge"][0][:2])
BACK = (np.array(PLACE["ridge"][1][:2]) - START) / math.dist(PLACE["ridge"][0][:2], PLACE["ridge"][1][:2])


def world(x, y):
    """Metres east and north of a point in the cabin's own axes."""
    return float(START[0] - BACK[1] * x - BACK[0] * y), float(START[1] + BACK[0] * x - BACK[1] * y)


def own(east, north):
    dx, dy = np.asarray(east, float) - START[0], np.asarray(north, float) - START[1]
    return dy * BACK[0] - dx * BACK[1], -(dx * BACK[0] + dy * BACK[1])


def top(x):
    """Height of the tiles on the large roof."""
    return ROOF["ridge"] - SLOPE * abs(x)


def low_top(x):
    """The same on the lower roof behind. Its west side is in one with the large one."""
    return top(ROOF["low ridge"][0]) - SLOPE * abs(x - ROOF["low ridge"][0])


def steps_down():
    """The stair from the landing to the water: for every step where its front edge is, and its height."""
    front, level, down = STAIRS["landing"]["front"], STAIRS["landing"]["level"], STAIRS["down"]
    return [(front + down["going"] * k, level - down["rise"] * k) for k in range(1, down["treads"] + 1)]


def upper(along, out):
    """A point on the upper terrace east of the cabin, given along its fence and out from it."""
    (ax, ay), (bx, by) = N["upper terrace"]["fence"]
    long = math.dist((ax, ay), (bx, by))
    u, v = (bx - ax) / long, (by - ay) / long
    return ax + u * along - v * out, ay + v * along + u * out


# ---------- the ground ----------
def under():
    """What the ground has to stay below, as (outline in metres east and north, height): the floors, the decks and the stairs. Two more numbers say how high it may come beside an outline, and how steeply it goes up from there."""
    w, s, t = WALLS, STAIRS, N["upper terrace"]
    box = lambda x0, y0, x1, y1: [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    landing, foot, rise, up = s["landing"], s["foot"], s["down"]["rise"], s["up"]
    behind = [(x, min(y, up["y"][0] - 0.5) if y == up["y"][0] else y) for x, y in landing["ring"]]  # a little in behind the wall, or the ground would come up along it
    level, low, depth = t["level"], t["walk level"], t["depth"]
    steps, (x0, x1, end) = depth + 3 * t["going"], t["walk"]
    east = lambda x0, x1, y0, y1: [upper(x0, y0), upper(x1, y0), upper(x1, y1), upper(x0, y1)]
    mine = [(box(w["west"], w["wide"][1], w["east"], w["front"]), 3.0), (box(w["wide"][0], w["back"], w["east"], w["wide"][1]), 3.0), (box(w["low"][0], w["low"][2], w["low"][1], w["back"]), 3.0),
            (behind, landing["level"] - 0.25), (foot["ring"], foot["level"] - 0.2), (box(up["x"][1], up["y"][0] - 0.5, s["rail"][0], up["y"][1] + 0.05), landing["level"] - 0.3), (N["second jetty"]["ring"], 0.2), (N["quay"]["ring"], N["quay"]["level"] - 0.15),
            (east(-0.2, 5.9, -0.1, depth), level - 0.3, level - 0.05, 1.0), (east(*t["steps"], depth, steps), low - 0.1, low, 1.0), (east(x0, x1, steps, end), low - 0.3, low - 0.05, 0.8)]
    (wide, near, far), before = s["down"]["x"], landing["front"]
    for k, (y, z) in enumerate(steps_down()):
        mine.append((box(wide, before, near if k < 2 else far, y), z - 0.2))
        before = y
    mine += [((*p, *q[::-1]), foot["level"] - rise * (k + 1) - 0.2) for k, (p, q) in enumerate(zip(s["turned"], s["turned"][1:]))]
    return [(PLACE["deck"], DECK["level"] - 0.3, DECK["level"] - 0.05, 1.0), (PLACE["jetty"], 0.2), (N["boathouse quay"]["ring"], N["boathouse quay"]["level"] - 0.25), *(([world(*p) for p in ring], *heights) for ring, *heights in mine)]


LOWER = [([world(*p) for p in part["ring"]], part["side"], *_sheet([(*world(x, y), z) for x, y, z in part["heights"]])) for part in N["ground"]["lower"]]
BARE, GREEN = ([[world(*p) for p in ring] for ring in N["ground"][kind]] for kind in ("bare", "green"))  # rock and stones without anything growing on them, and tall grass


def ground(px, py):
    """How much lower the ground next door lies than the surveys have it, and where that is known. In place of the garden terrace that was there then, rock now comes up to the foot of the black wall, and the old scan took the jetties for ground.
    Spots on the rock that both photos show say how high it is."""
    px, py = np.asarray(px, float), np.asarray(py, float)
    out, known = np.zeros(px.shape), np.zeros(px.shape)
    for ring, side, spots, weights in LOWER:
        (x0, y0), (x1, y1) = np.min(ring, 0) - 2, np.max(ring, 0) + 2
        near = (px > x0) & (px < x1) & (py > y0) & (py < y1)
        x, y = px[near], py[near]
        off, now = beside(x, y, ring), national(x, y) + corrected(x, y) * (1 - sure_of_shore(x, y)) + shore(x, y)
        out[near] = np.minimum(out[near], _sheet_at(spots, weights, x, y) + side * off - now)
        known[near] = np.maximum(known[near], np.clip(1 - off / 0.5, 0, 1))
    return out, known


# ---------- what it is made of ----------
def materials(Mat, boards):
    """What only the cabin next door is made of."""
    def tiles():
        """Concrete tiles with two waves each. Every row throws a shadow on the next, darkest under the crests."""
        m, (wide, tall) = Mat("red tiles", rough=0.75), ROOF["tile"]
        wave = m.math("MULTIPLY", m.math("PINGPONG", m.uv("X"), wide / 4), 4 / wide)
        row = m.math("FRACT", m.math("DIVIDE", m.uv("Y"), tall))
        lip = m.math("MULTIPLY", m.fade(row, 0.90, 0.96), m.math("ADD", 0.35, m.math("MULTIPLY", wave, 0.55)))
        side = m.math("LESS_THAN", m.math("PINGPONG", m.uv("X"), wide / 2), 0.010)
        tone = m.ramp(m.noise(0.9, 8, 0.7), (0.3, "#a55545"), (0.7, "#bb6d5a"))
        m.color(m.mix(m.math("MAXIMUM", lip, m.math("MULTIPLY", side, 0.10)), tone, (0.085, 0.025, 0.018, 1)))
        return m.bump(m.math("ADD", wave, m.math("MULTIPLY", m.math("SUBTRACT", 1.0, row), 0.7)), 0.7, 0.03).mat

    def caps():
        m = Mat("ridge tiles", rough=0.75)
        joint = m.fade(m.math("FRACT", m.math("DIVIDE", m.uv("Y"), ROOF["cap"][1])), 0.88, 0.95)
        return m.color(m.mix(m.math("MULTIPLY", joint, 0.85), m.ramp(m.noise(0.9, 8, 0.7), (0.3, "#ad5d4b"), (0.7, "#c27562")), (0.10, 0.03, 0.025, 1))).mat

    def laid():
        """Round stones side by side in mortar, washed pale by the sea."""
        m = Mat("laid stones", rough=0.9)
        place = m.tree.nodes.new("ShaderNodeNewGeometry").outputs["Position"]
        edge, cell = (m.node("ShaderNodeTexVoronoi", Scale=3.5) for _ in range(2))
        edge.feature = "DISTANCE_TO_EDGE"
        for tex in (edge, cell):
            m.link(place, tex.inputs["Vector"])
        split, joint = m.tree.nodes.new("ShaderNodeSeparateColor"), m.fade(edge.outputs["Distance"], 0.02, 0.10)
        m.link(cell.outputs["Color"], split.inputs[0])
        m.color(m.mix(joint, (0.13, 0.115, 0.09, 1), m.ramp(split.outputs[0], (0.0, "#8d8478"), (0.5, "#aaa194"), (1.0, "#c8c0b3"))))
        return m.bump(joint, 0.6, 0.06).mat

    plain = {"red frame": ("#6b3733", 0.55), "pale edge": ("#c1c4c6", 0.45), "roof strip": ("#77736f", 0.6), "pergola": ("#3c3f45", 0.5), "pergola screen": ("#3f4045", 0.85), "far roof": ("#85878a", 0.85), "chimney black": ("#2a2a2b", 0.5), "weathered black": ("#484440", 0.85)}
    wood = {"stained boards": ("#3d3936", "#55504c", 0.15, "X"), "slatted fence": ("#636261", "#787674", 0.135, "Y"), "jetty boards": ("#a09b90", "#c0bbb0", 0.13, "Y"), "dark planks": ("#5a544d", "#79726a", 0.14, "X"), "grey steps": ("#7b7671", "#a19c96", 0.125, "X"), "step boards": ("#7b7671", "#a19c96", 0.125, "Y")}
    made = {"red tiles": tiles(), "ridge tiles": caps(), "laid stones": laid(), "louvres": boards("louvres", "#4f5258", "#5d6167", 0.20, "Y", 0.006, 0.5)}
    made |= {name: Mat(name, color, rough).mat for name, (color, rough) in plain.items()}
    made |= {name: boards(name, dark, light, width, axis, 0.008, 0.85) for name, (dark, light, width, axis) in wood.items()}
    for name in ("weathered black", *wood):  # stain and old wood hardly shine. Dark boards in the shade would take the blue of the sky if they did
        made[name].node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0.15
    return made


# ---------- the buildings ----------
class NextDoor(old_cabin.OldCabin):
    who = "next door"

    def __init__(self, Frame, add_mesh, tube, extrude):
        self.Frame, self._extrude = Frame, extrude
        super().__init__(Frame((*START, 0), (-BACK[1], BACK[0])), add_mesh, tube)

    def build(self):
        self.roofs()
        self.walls()
        self.sea_gable()
        self.terrace()
        self.pergola()
        self.stairs()
        self.by_the_water()
        self.upper_terrace()
        self.behind()

    def deck(self, name, ring, high, low, mat="deck", side="stained boards", along=None):
        """A floor of boards with its edge, closed underneath. Its corners are (x, y)."""
        self._extrude(f"next door {name}", [self.f(*p, 0) for p in ring], low, high, mat, side, (self.f.x if along is None else along)[:2], True)

    def board(self, name, ring, y0, y1, mat):
        """One plank with the outline `ring` of (x, z), from y0 to y1."""
        self.f.upright(f"next door {name}", ring, y0, y1, mat)

    def boarded(self, name, ring, y0, y1, mat="stained boards"):
        """A wall across the cabin of upright boards. The first side of its outline is level."""
        self.solid(name, [(x, y0, z) for x, z in ring], y1 - y0, mat)

    def roofs(self):
        r = ROOF
        (x0, _, b), (x1, _, c), (x2, _, _) = r["west"]
        low, east, near = r["low ridge"][0], r["east"], r["low east"]
        front, back, end = -0.02, r["back"] + 0.02, r["low ridge"][1] + 0.02  # the boards at the gables cover the edge
        west = [(x1, b), (x1, c), (x2, c), (x2, end), (low, end), (low, back), (0, back), (0, front), (x0, front), (x0, b)]  # the whole west side, from the sea to the back of the lower roof
        for ring, high in ((west, top), ([(east, back), (east, front), (0, front), (0, back)], top), ([(near, end), (near, back), (low, back), (low, end)], low_top)):
            self.solid("roof", [(x, y, high(x)) for x, y in ring], 0.05, "red tiles")
            self.solid("roof lining", [(x, y, high(x) - 0.055) for x, y in ring], THICK - 0.055, "black")
        for x, high, y0, y1 in ((0, top(0), back, front), (low, low_top(low), end, back + 0.05)):
            self.caps(x, high + 0.03, y0, y1)
        self.barges()
        # the gutters, and the pipes down at the two corners by the terrace
        for x, y0, y1, way in ((x0, b, 0, -1), (x1, c, b - 0.1, -1), (east, back, 0, 1)):
            self.box("gutter", *sorted((x, x + 0.10 * way)), y0 + 0.04, y1 - 0.06, top(x) - 0.10, top(x) - 0.02, "black")
        for x, wall in ((x0 - 0.05, WALLS["west"] - 0.07), (east + 0.05, WALLS["east"] + 0.07)):
            self.tube("downpipe", [(x, -0.45, top(x) - 0.08), (x, -0.45, top(x) - 0.20), (wall, WALLS["front"] - 0.05, top(x) - 0.45), (wall, WALLS["front"] - 0.05, DECK["level"])], 0.04, "black", 6)
        (x0, y0, x1, y1), c = N["chimney"]["box"], N["chimney"]
        self.box("chimney", x0, x1, y0, y1, top(x1) - 0.1, c["top"], "chimney black")
        mid, half, rise = (x0 + x1) / 2, (x1 - x0) / 2 - 0.05, c["cowl"] - c["top"]
        self.board("chimney cowl", [(mid + half * math.cos(k * math.pi / 6), c["top"] + rise * math.sin(k * math.pi / 6)) for k in range(7)], (y0 + y1) / 2 - 0.20, (y0 + y1) / 2 + 0.20, "chimney black")
        (x, y), (wide, tall) = N["vent"]["at"], N["vent"]["sheet"]
        self.solid("vent sheet", [(x - wide, y + tall / 2, top(x - wide) + 0.015), (x - wide, y - tall / 2, top(x - wide) + 0.015), (x + 0.05, y - tall / 2, top(x + 0.05) + 0.015), (x + 0.05, y + tall / 2, top(x + 0.05) + 0.015)], 0.01, "pale edge")
        self.tube("vent", [(x, y, top(x) - 0.05), (x, y, N["vent"]["top"])], 0.055, "black", 8)
        self.tube("vent hat", [(x, y, N["vent"]["top"]), (x, y, N["vent"]["top"] + 0.05)], 0.09, "black", 8)

    def caps(self, x, high, y0, y1, sides=6):
        """The round tiles along a ridge."""
        r, verts, uvs, faces = ROOF["cap"][0], [], [], []
        for k in range(sides + 1):
            turn = math.pi * k / sides
            spot = x + r * math.cos(turn), high - 0.10 + 0.10 * math.sin(turn)
            verts += [self.f(spot[0], y, spot[1]) for y in (y0, y1)]
            uvs += [(r * turn, 0.0), (r * turn, y1 - y0)]
            if k:
                faces.append((2 * k - 2, 2 * k - 1, 2 * k + 1, 2 * k))
        self.add_mesh("next door ridge", verts, faces + [tuple(range(0, 2 * sides + 2, 2)), tuple(range(2 * sides + 1, 0, -2))], "ridge tiles", uvs)

    def barges(self):
        """The boards along the edges of the roofs, two over each other, with a pale strip of metal on top."""
        r, tall, over = ROOF, ROOF["board"], 0.03
        west, east = r["barge"]
        low, end = r["low ridge"]
        runs = [(0, 1, 0, west, top), (0, 1, 0, east, top), (r["back"], -1, 0, east, top), (r["back"], -1, 0, low - 0.10, top), (end, -1, low, r["west"][2][0] - 0.05, low_top), (end, -1, low, r["low east"] + 0.05, low_top), (r["west"][0][2], 1, *r["cross"], top)]
        for y, out, a, b, high in runs:
            way = math.copysign(1, b - a)
            cut = tall * SLOPE / (1 + SLOPE**2) * way  # the end is sawn square to the slope
            for z0, z1, back in ((0.0, 0.53, 0.0), (0.47, 1.0, 0.025)):
                edge = lambda x, z: (x, high(x) + over - z * tall)
                ring = [edge(b - cut * z1, z1), edge(a, z1), edge(a, z0), edge(b - cut * z0, z0)]
                self.board("barge", ring, *sorted((y - back * out, y - (back + 0.045) * out)), "weathered black")
            ring = [(b, high(b) + over), (a, high(a) + over), (a, high(a) + over + 0.015), (b, high(b) + over + 0.015)]
            self.board("barge strip", ring, *sorted((y + 0.015 * out, y - 0.055 * out)), "roof strip")

    def walls(self):
        w, rise = WALLS, lambda x: top(x) - THICK - 0.01
        foot, (wide, step) = w["foot"], w["wide"]
        front = w["front"] - 0.50  # behind the glass
        for x, y0, y1 in ((w["west"], step, front), (wide, w["back"], step), (w["east"], w["back"], front)):
            self.box("wall", *sorted((x, x + 0.10 * (1 if x < 0 else -1))), y0, y1, foot, rise(x) + 0.03, "stained boards")
        self.boarded("wall", [(wide, foot), (w["west"] + 0.1, foot), (w["west"] + 0.1, rise(w["west"] + 0.1)), (wide, rise(wide))], step - 0.1, step)
        self.boarded("back wall", [(wide, foot), (w["east"], foot), (w["east"], rise(w["east"])), (0, rise(0)), (wide, rise(wide))], w["back"], w["back"] + 0.1)
        x0, x1, end = w["low"]
        under = lambda x: low_top(x) - THICK - 0.01
        mid = ROOF["low ridge"][0]
        for x in (x0, x1):
            self.box("wall", *sorted((x, x + 0.10 * (1 if x == x0 else -1))), end, w["back"], foot, under(x) + 0.03, "stained boards")
        self.boarded("back wall", [(x0, foot), (x1, foot), (x1, under(x1)), (mid, under(mid)), (x0, under(x0))], end, end + 0.1)
        for x, y0, y1, z0, z1 in N["west openings"]:
            t = GABLE["frame"]
            self.box("west glass", x - 0.012, x, y0 + t, y1 - t, z0 + t, z1 - t, "glass")
            for a, b, c, d in ((y0, y0 + t, z0, z1), (y1 - t, y1, z0, z1), (y0 + t, y1 - t, z0, z0 + t), (y0 + t, y1 - t, z1 - t, z1)):
                self.box("west frame", x - 0.04, x, a, b, c, d, "red frame")
        x0, y0, x1, y1, z = N["door step"]
        self.box("door step", x0, x1, y0, y1, DECK["level"], z, "deck")

    def sea_gable(self):
        """Two tall windows with a wide black panel between them that stands a little in front."""
        w, g = WALLS, GABLE
        rise, face, glass = lambda x: top(x) - THICK - 0.01, w["front"], g["glass"]
        corner, head = g["corner"]
        line = lambda x: head + SLOPE * (corner - abs(x))  # the upper edge of the glass follows the roof
        for x0, x1 in ((w["west"], g["windows"][0][0]), (g["windows"][1][1], w["east"])):
            self.boarded("gable post", [(x0, w["foot"]), (x1, w["foot"]), (x1, rise(x1)), (x0, rise(x0))], glass - 0.05, face)
        self.box("gable foot", g["windows"][0][0], g["windows"][1][1], glass - 0.05, face, w["foot"], g["sill"] - 0.04, "stained boards")
        x0, x1, out = g["panel"]
        self.boarded("gable panel", [(x0, g["sill"] - 0.04), (x1, g["sill"] - 0.04), (x1, rise(x1)), (0, rise(0)), (x0, rise(x0))], glass - 0.05, out)
        t = g["frame"]
        for x0, x1 in g["windows"]:
            ring = [(x0, g["sill"]), (x1, g["sill"]), (x1, line(x1)), (x0, line(x0))]
            self.f.panel("next door gable glass", [(x, glass, z) for x, z in ring[::-1]], "glass")
            self.board("over the window", [(x0, line(x0)), (x1, line(x1)), (x1, rise(x1)), (x0, rise(x0))], glass - 0.05, glass + 0.20, "stained boards")
            for bar in ([(x0, g["sill"]), (x1, g["sill"]), (x1, g["sill"] + t), (x0, g["sill"] + t)], [(x0, line(x0) - t), (x1, line(x1) - t), (x1, line(x1)), (x0, line(x0))], *([(x, g["sill"] + t), (x + t, g["sill"] + t), (x + t, line(x + t) - t), (x, line(x) - t)] for x in (x0, x1 - t))):
                self.board("gable frame", bar, glass, glass + 0.05, "red frame")
        for x0, x1, low in g["beams"]:  # they carry the edge of the roof
            self.box("beam", x0, x1, face, -0.06, low, min(rise(x0), rise(x1)) + 0.02, "weathered black")

    def terrace(self):
        d = DECK
        level, edge = d["level"], d["edge"]
        self.deck("deck", [own(*p) for p in PLACE["deck"]], level, level - 0.16)
        for ax, ay, bx, by, low in d["walls"]:  # the black wall it stands on, down into the rock
            a = self.f(ax, ay, 0)
            self.Frame(a, self.f(bx, by, 0) - a).box("next door wall", (0, -0.05, low), (math.dist((ax, ay), (bx, by)), 0.05, level - 0.08), "stained boards")
        for ax, ay, bx, by, wide in d["kerbs"]:  # a strip of pale metal round the edge; its outer face is the line in the list
            a, b = self.f(ax, ay, 0), self.f(bx, by, 0)
            line, long = self.Frame(a, b - a), math.dist((ax, ay), (bx, by))
            inward = math.copysign(wide, line.local(self.f(-4.5, 0, 0))[1])
            line.box("next door kerb", (0, min(0, inward), edge - 0.13), (long, max(0, inward), edge), "pale edge")
        for line in N["rails"]["lines"]:
            for a, b in zip(line, line[1:]):
                f, long = self.Frame(self.f(*a, 0), self.f(*b, 0) - self.f(*a, 0)), math.dist(a, b)
                panes = max(1, round(long / N["rails"]["pane"]))
                for k in range(panes):
                    f.box("next door rail glass", (long * k / panes + 0.012, -0.006, edge + 0.04), (long * (k + 1) / panes - 0.012, 0.006, N["rails"]["top"] - 0.03), "rail")
                f.box("next door rail", (0, -0.02, N["rails"]["top"] - 0.03), (long, 0.02, N["rails"]["top"]), "pale edge")

    def pergola(self):
        """A frame of dark aluminium with a roof of louvres, closed with screens of cloth."""
        p, ring = N["pergola"], [own(*q) for q in PLACE["shed"]]
        (x0, y0), (x1, y1) = np.min(ring, 0), np.max(ring, 0)
        low, high, t = DECK["level"], p["top"], p["post"]
        for x in (x0, x1 - t):
            for y in (y0, y1 - t):
                self.box("pergola post", x, x + t, y, y + t, low, high - p["beam"], "pergola")
        for a, b, c, d in ((x0, x1, y0, y0 + t), (x0, x1, y1 - t, y1), (x0, x0 + t, y0 + t, y1 - t), (x1 - t, x1, y0 + t, y1 - t)):
            self.box("pergola beam", a, b, c, d, high - p["beam"], high, "pergola")
        self.solid("pergola roof", [(x0 + t, y0 + t, high - 0.03), (x1 - t, y0 + t, high - 0.03), (x1 - t, y1 - t, high - 0.03), (x0 + t, y1 - t, high - 0.03)], 0.06, "louvres")
        for a, b, c, d in ((x0 + t, x1 - t, y0 + 0.04, y0 + 0.06), (x0 + t, x1 - t, y1 - 0.06, y1 - 0.04), (x0 + 0.04, x0 + 0.06, y0 + t, y1 - t), (x1 - 0.06, x1 - 0.04, y0 + t, y1 - t)):
            self.box("pergola screen", a, b, c, d, low, high - p["beam"], "pergola screen")

    def stairs(self):
        s = STAIRS
        level = s["landing"]["level"]
        self.deck("landing", s["landing"]["ring"], level, level - 0.20, "grey steps", "black", self.f.y)
        rise, going = s["down"]["rise"], s["down"]["going"]
        wide, near, far = s["down"]["x"]
        for k, (y, z) in enumerate(steps_down()):
            self.step(wide, near if k < 2 else far, y - going, y, z, rise + 0.1)
        foot = s["foot"]["level"]
        self.deck("lower landing", s["foot"]["ring"], foot, foot - 0.2, "grey steps", "black")
        for k, (p, q) in enumerate(zip(s["turned"], s["turned"][1:])):  # these turn towards the other jetty
            z = foot - rise * (k + 1)
            self.deck("step", (*p, *q[::-1]), z, z - 0.2, "grey steps", "black", self.f(*p[1], 0) - self.f(*p[0], 0))
        # the closed rail beside them, and the wall under the stair that goes on up to the terrace
        x, (a, b), (c, d) = s["rail"]
        low = s["foot"]["level"] - 0.2
        self.solid("stair rail", [(x + 0.03, a, low), (x + 0.03, c, low), (x + 0.03, c, d), (x + 0.03, a, b)], 0.06, "stained boards")
        (x0, x1), (y0, y1), n = (s["up"][k] for k in ("x", "y", "risers"))
        high = (DECK["level"] - level) / n
        for k in range(1, n):
            a, b = (x0 + (x1 - x0) * (k + q) / (n - 1) for q in (-1, 0))
            self.box("step", b, a, y0, y1, level + high * k - 0.04, level + high * k, "step boards")
            self.box("riser", a - 0.02, a, y0, y1, level + high * (k - 1), level + high * k - 0.04, "black")
        self.boarded("stair wall", [(x1, s["up"]["foot"]), (x, s["up"]["foot"]), (x, level - 0.03), (x0, level - 0.03), (x0, level + high), (x1, DECK["level"])], y1, y1 + 0.05)
        boxes = s["boxes"]
        for k in range(boxes["count"]):  # for flowers, one for every step
            x0, x1, z = (v + (boxes["step"][1] if n == 2 else boxes["step"][0]) * k for n, v in enumerate(boxes["first"]))
            self.box("flower box", x0, x1, *boxes["y"], z, z + boxes["tall"], "black")

    def step(self, x0, x1, y0, y1, z, tall):
        """One step of a closed stair: a pale board on a black front."""
        self.box("step", x0, x1, y0 - 0.02, y1, z - 0.04, z, "step boards")
        self.box("riser", x0, x1, y0, y1 - 0.02, z - tall, z - 0.04, "black")

    def by_the_water(self):
        j = N["jetty"]
        self.deck("jetty", [own(*p) for p in PLACE["jetty"]], j["level"], j["level"] - 3 * j["board"], "deck", "jetty boards", self.f.y)
        for x, y, high in j["posts"]:
            self.box("jetty post", x - 0.05, x + 0.05, y - 0.05, y + 0.05, -0.8, high, "deck")
        k, q = N["second jetty"], N["quay"]
        self.deck("second jetty", k["ring"], k["level"], -0.4, "deck", "dark planks")
        self.deck("quay", q["ring"], q["level"], -0.6, "laid stones", "laid stones")
        q = N["boathouse quay"]
        self._extrude("next door boathouse quay", q["ring"], -0.6, q["level"], "deck", "grey boards", (1, 0), True)

    def upper_terrace(self):
        """East of the cabin, and higher: a place to sit in front of a slatted fence, with wide steps up to it from the deck."""
        t = N["upper terrace"]
        a, b = (self.f(*p, 0) for p in t["fence"])
        f, long = self.Frame(a, b - a), math.dist(*t["fence"])
        level, depth, going = t["level"], t["depth"], t["going"]
        s0, s1 = t["steps"]
        quad = lambda x0, x1, y0, y1: [f(x0, y0, 0), f(x1, y0, 0), f(x1, y1, 0), f(x0, y1, 0)]
        self._extrude("next door upper terrace", quad(-0.2, long, 0, depth), level - 0.5, level, "deck", "grey boards", f.x[:2], True)
        rise = (level - t["walk level"]) / 4
        for k in range(1, 4):
            y = depth + going * (k - 1)
            f.box("next door wide step", (s0, y, level - rise * k - 0.5), (s1, y + going, level - rise * k), "step boards")
        x0, x1, far = t["walk"]
        self._extrude("next door walk", quad(x0, x1, depth + 3 * going, far), t["walk level"] - 0.25, t["walk level"], "deck", "grey boards", f.x[:2], True)
        count, rise = t["walk down"]
        for k in range(1, count + 1):
            y = far + going * (k - 1)
            f.box("next door wide step", (x0, y, t["walk level"] - rise * k - 0.4), (x1, y + going, t["walk level"] - rise * k), "step boards")
        low, high = t["slats"]
        f.box("next door slatted fence", (-0.1, -0.05, low), (long, 0.0, high), "slatted fence")
        for k in range(4):
            x = long * k / 3
            f.box("next door fence post", (x - 0.05, -0.15, level - 0.5), (x + 0.05, -0.05, high), "black")
        start, under, seat = t["bench"]
        f.box("next door bench back", (start, 0.02, under), (long, 0.06, low + 0.02), "weathered")
        f.box("next door bench", (start, 0.06, seat - 0.05), (long, 0.50, seat), "weathered")
        f.box("next door bench", (start, 0.40, level), (long, 0.44, seat - 0.05), "black")

    def behind(self):
        """The next buildings on the headland: a roof and plain walls each."""
        for name, h in N["behind"].items():
            (ax, ay), (bx, by) = h["ridge"]
            f, long = self.Frame((ax, ay), (ay - by, bx - ax)), math.dist((ax, ay), (bx, by))  # x across the ridge, y out from its first end
            pitch, over, thick = math.tan(math.radians(h["pitch"])), h["over"], 0.16
            high = lambda x: h["high"] - pitch * abs(x)
            *middles, back = h.get("set back", (0, 0, 0))  # the boathouse is shorter at the sides than in the middle
            for way, half, middle in zip((-1, 1), h["halves"], middles):
                for near, far, front in ((0, middle, 0), (middle, half, -back)):
                    if near == far:
                        continue
                    a, b, (y0, y1) = way * near, way * far, (-long, front)[::way]
                    f.slab(f"next door {name} roof", [(x, y, high(x) - thick / 2) for x, y in ((b, y0), (b, y1), (a, y1), (a, y0))], thick, h["roof"])
                    for y, out in ((front, 1), (-long, -1)):
                        f.upright(f"next door {name} barge", [(b, high(b) - 0.20), (a, high(a) - 0.20), (a, high(a) + 0.03), (b, high(b) + 0.03)], *sorted((y, y + 0.04 * out)), h["trim"])
            x0, x1 = over - h["halves"][0], h["halves"][1] - over
            for a, b, y0, y1 in ((x0, x1, over - long, -over - back), *([(0.1 - middles[0], middles[1] - 0.1, -over - back, -over)] if back else [])):
                foot, roof = h["foot"], lambda x: high(x) - thick
                self.solid(f"{name} walls", [(a, y0, foot), (b, y0, foot), (b, y0, roof(b)), (0, y0, roof(0)), (a, y0, roof(a))], y1 - y0, h["walls"], f=f)
                for x in (a, b):  # the joints between the boards on the long sides
                    f.box(f"next door {name} side", (min(x, x * 1.01), y0, foot), (max(x, x * 1.01), y1, roof(x * 1.01)), h["walls"])
            if "chimney" in h:
                x, y, z = h["chimney"]
                x, y = f.local((x, y))
                f.box(f"next door {name} chimney", (x - 0.28, y - 0.28, high(x) - 0.2), (x + 0.28, y + 0.28, z), "white")
