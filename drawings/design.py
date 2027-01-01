"""The new cabin as something to build: the plan of the 3D model, plus the structure, the layers and the digging that the model does not have.

Sizes that can be seen in the model are read from ../blender/new_cabin.json and must be changed there, not here.

Axes as in ../blender/new_cabin.json: x across (east is plus), t inland from the inside of the sea front. Heights are above the finished floor.
Metres. `world(x, t)` gives metres east and north of the address point; add E0 and N0 for EUREF89 UTM 32.
"""
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "blender"))
import new_cabin as nc  # noqa: E402
from digging import PIT, RING_OUT, STORE_PIT, STRIP_LOW, UNDERCUT, amounts, pipe_floor, pit, rock  # noqa: E402, F401
from new_site import ACROSS, ARRIVAL_RISE, CLIMB, CLIMB_BOX, CLIMB_STEP, CLIMB_TREAD, CORNER, DECK, DECK_RING, E0, GRADE, LAWN, N0, P, PARCEL, PAVING, PLACE, PLACE_RING, by_place, place_at, PLACE_BOX, PLACE_DECK, PLACE_EAVE, PLACE_RIDGE, pump_pipe, ROOM, ROOM_DOOR, SEA_LEVEL, STEP, STORAGE, STORE, STORE_DOORS, TANK, TO_SEA, UP, WALK, WALK_BOX, YARD, away, beside, grade, own, pipes, rails, scene, site, stair, to_boundary, today, world, BANK, SURVEY  # noqa: E402, F401

PLAN = nc.PLAN
HALF, LONG, WALL, OUT, SLOPE, CEILING = nc.HALF, nc.LONG, nc.WALL, nc.OUT, nc.SLOPE, nc.CEILING
LOFT_T, LOFT = PLAN["loft"]["from"], PLAN["loft"]["floor"]
COS = math.cos(math.atan(SLOPE))

LOFT_WINDOW = dict(zip(("from", "to", "sill", "head"), PLAN["loft"]["window"]), code=PLAN["loft"]["code"], name=PLAN["loft"]["name"])
OPENINGS = [(side, h) for side in ("west", "east", "back") for h in PLAN["openings"][side]] + [("loft", LOFT_WINDOW)]
BEARING = [q["box"] for q in PLAN["partitions"] if q.get("bearing")]
WEST_WALL, EAST_WALL = (next(q for q in BEARING if q[3] - q[1] > q[2] - q[0] and (q[0] < 0) == west) for west in (True, False))  # the two inner walls along the cabin that carry the loft
FLUE = (PLAN["stove"][0] + PLAN["stove"][2]) / 2, (PLAN["stove"][1] + PLAN["stove"][3]) / 2
CUTS = {"A": 0.05, "B": LONG - 1.10, "C": LOFT_T * 0.54, "D": 9.05}  # where the sections go

# ---- layers: name, millimetres, heat conductivity, share of timber ----
WALL_LAYERS = [("Stående kledning", 22, None, 0), ("Lekter 23x48 c/c 600", 23, None, 0), ("Sløyfer 23x48", 23, None, 0), ("Vindsperre, GU-X gips", 9, 0.21, 0),
               ("Stender 48x198 c/c 600 + 200 mm isolasjon kl. 34", 198, 0.034, 0.12), ("Dampsperre 0,2 mm PE", 0, None, 0), ("OSB/3", 11, 0.13, 0), ("Innvendig panel", 14, 0.12, 0)]
ROOF_LAYERS = [("Taktekking", 5, None, 0), ("Taktro, kryssfiner", 15, None, 0), ("Sløyfer 36x48, lufting", 36, None, 0), ("Avstivende diffusjonsåpent undertak", 9, None, 0),
               ("Sperrer 48x198 c/c 600 (hems 400) + 200 mm isolasjon kl. 34", 198, 0.034, 0.10), ("Dampsperre 0,2 mm PE", 0, None, 0), ("Lekter 48x48 + 50 mm isolasjon kl. 34", 48, 0.034, 0.08), ("Himlingspanel", 14, 0.12, 0)]
FLOOR_LAYERS = [("Parkett 14 mm + underlag", 20, 0.15, 0), ("Betong B30 M60, nett K189", 100, 2.0, 0), ("EPS S150 / S200 under bærevegg, radonsperre mellom lagene", 250, 0.037, 0), ("Avrettet pukk 8-22 / 22-32", 200, None, 0)]
assert sum(layer[1] for layer in WALL_LAYERS) == round(WALL * 1000), "the layers of the wall do not add up to its thickness in the model"
ROOF_THICK = sum(layer[1] for layer in ROOF_LAYERS) / 1000
assert abs(ROOF_THICK - PLAN["roof"]) < 1e-9, "the layers of the roof do not add up to its thickness in the model"


def lining(x):  # the sloping ceiling, as in the model
    return nc.lining(x)


RIDGE, EAVE = nc.RIDGE, nc.EAVE


def roof_top(x):
    return RIDGE - SLOPE * abs(x)


OVER_SIDE, OVER_FRONT, OVER_BACK = (PLAN["overhang"][k] for k in ("side", "front", "back"))

# ---- heights above the finished floor ----
SLAB, SLAB_LOW, EPS_LOW = -0.020, -0.120, -0.370
STRIP_TOP = -0.900
LINTEL = (-0.150, -0.330)
RING = 0.200, 0.050  # the ring wall and the insulation outside it

# ---- the storage under the deck ----
JOINED = STORAGE[3] > -WALL  # it reaches the cabin, so its back wall is the foundation of the cabin there
STORE_WALL = PLAN["storage"]["wall"]
STORE_LINING = PLAN["storage"].get("lining", 0.0) if JOINED else 0.0  # insulation and a board on the storage side of that wall
assert not JOINED or abs(STORAGE[3] - (0.318 - WALL)) < 1e-6, "the back wall of the storage has to stand right under the front wall of the cabin: the last number of its walls is then 5.468"
STORE_SLAB = 0.200
assert abs(STORE - STORE_SLAB - 0.050 - 0.150 - STORE_PIT) < 1e-9 and abs(EPS_LOW - 0.200 - PIT) < 1e-9 and abs(STRIP_TOP - 0.200 - STRIP_LOW) < 1e-9, "the digging does not fit the layers"
STORE_ROOF = PLAN["storage"]["roof"]  # the concrete slab over it
ROOF_HIGH = DECK - PLAN["deck"]["thick"] + STORE_ROOF  # top of that slab at the back wall. The membrane, the rails and the boards lie on it
FALL = round(max(0.050, 0.01 * (STORAGE[3] - STORAGE[1])), 3)  # how much it drops towards the front, at least 1:100
STORE_TOP = ROOF_HIGH - STORE_ROOF  # top of its concrete walls at the back, but the wall under the cabin goes up to the floor of the cabin
STORE_FRONT, STORE_BACK = STORAGE[1] + STORE_WALL, STORAGE[3] - STORE_WALL - STORE_LINING  # the room inside
STEEL_T = SB1 = None  # no steel beam since the roof became concrete. The sheets still ask

# ---- the tank room in its front east corner ----
_room = PLAN["storage"]["room"]
ROOM_WALL, ROOM_LINING = _room["wall"], _room["lining"]
ROOM_OUT = (ROOM[0] - ROOM_WALL, STORAGE[1], STORAGE[2], ROOM[3] + ROOM_WALL)  # outside its walls
SILL = STORE + _room["sill"]  # the threshold of its door, which keeps a leak inside
TANK_LOW, TANK_TOP, INLET = STORE + 0.020, STORE + _room["high"], STORE + _room["inlet"]
TANK_WALL = 0.010
TANK_M3 = (TANK[2] - TANK[0] - 2 * TANK_WALL) * (TANK[3] - TANK[1] - 2 * TANK_WALL) * (INLET - TANK_LOW - TANK_WALL)  # what it holds up to the inlet
TANK_START = 0.30  # m above the bottom of the tank: the pump starts here, so what is above it is the reserve in a power cut
TANK_RESERVE = TANK_M3 * (1 - TANK_START / (INLET - TANK_LOW - TANK_WALL))
PIPES = pipes()
PUMP = PLAN["pipes"]["pump"]["size"], pump_pipe()  # the pressure pipe from the tank to the road
SURGE_FUTURE = 2.08  # m above NN2000: the storm surge of the year 2100 in the municipality's rules for water and sewers, 3.5


def store_ceiling(t):
    """The underside of the roof over the storage."""
    return ROOF_HIGH - FALL * (STORAGE[3] - t) / (STORAGE[3] - STORAGE[1]) - STORE_ROOF


# ---- the posts and beams of the deck; they have to be moved by hand when its outline changes, and `rules` below says so ----
POSTS = [tuple(q) for q in PLAN["deck"]["posts"]]
NUMBERED = [(f"{name}.{sum(q[0] == name for q in POSTS[: k + 1])}", x, t) for k, (name, x, t) in enumerate(POSTS)]
_ROWS = [("TD1", -0.75, -5.93, 3.2), ("TD2", 0.80, -5.97, -3.55), ("TD2", -3.00, -5.15, -1.3), ("TD2", -5.25, -4.88, -1.3), ("TD2", -2.90, -1.3, 2.62), ("TD2", -4.80, -1.3, 2.60)]  # name, t, from x to x


def _beams():
    """The beams of the deck. Where the storage is in the way they rest on its walls instead."""
    out = []
    for name, t, a, b in _ROWS:
        pieces = [(a, min(b, STORAGE[0])), (max(a, STORAGE[2]), b)] if STORAGE[1] < t < STORAGE[3] else [(a, b)]
        out += [(name, (p, t), (q, t)) for p, q in pieces if q - p > 0.05]
    return out


BEAMS = _beams()


def _carried(beam):
    """The longest way between the supports of a deck beam, the width of deck it carries, and how far its joists reach."""
    _, (a, t), (b, _) = beam
    stops = sorted([x for _, x, q in POSTS if abs(q - t) < 0.1 and a - 0.05 <= x <= b + 0.05] + [x for x in (a, b) if min(abs(x - STORAGE[0]), abs(x - STORAGE[2])) < 0.01])
    rows = [q[1][1] for q in BEAMS if min(b, q[2][0]) - max(a, q[1][0]) > 0.3]
    before, after = max((q for q in rows if q < t), default=None), min((q for q in rows if q > t), default=None)
    ways = [abs(q - t) for q in (before, after) if q is not None]
    return max((q - p for p, q in zip(stops, stops[1:])), default=b - a), sum(q / 2 for q in ways) + 0.42 * (2 - len(ways)), max(ways, default=0.0)

# ---- glass front: a post of 140 in the middle and 100 elsewhere, four equal openings ----
FRONT_POSTS = [tuple(q) for q in PLAN["front"]["posts"]]
FRONT, FRONT_HEAD, FRONT_BAND = PLAN["front"]["half"], PLAN["front"]["doors"], PLAN["front"]["band"]
crown = lambda x: lining(x) - 0.06

# ---- main structure ----
RIDGE_BEAM = (0.140, 0.405)
BEAM_LOW = lining(0) - 0.32
HEADER = (0.140, 0.225)
POST_T = LOFT_T + 0.05
LOFT_LOW = LOFT - 0.203  # the ceiling under the loft

CABIN = (-OUT, -WALL, OUT, LONG + WALL)


# ---- limits in the zoning plan ----
LINE = [(6.32, 15.81), (-5.87, 12.01), (-18.02, 5.21), (-22.67, -3.04)]  # the building line, read off the map of the plan to about 0.1 m


def mean_grade(with_storage):
    """The average finished ground along the outside of the building. A storage that reaches the cabin is one building with it."""
    x0, t0, x1, t1 = CABIN
    runs = [((x0, t0), (x1, t0)), ((x1, t0), (x1, t1)), ((x1, t1), (x0, t1)), ((x0, t1), (x0, t0))]
    if with_storage and JOINED:
        from shapely.geometry import box

        ring = box(*CABIN).union(box(*STORAGE)).buffer(0.05, join_style=2).exterior.coords
        runs = list(zip(ring, ring[1:]))
    elif with_storage:
        a0, b0, a1, b1 = STORAGE
        runs += [((a0, b0 - 0.05), (a1, b0 - 0.05)), ((a0 - 0.05, b0), (a0 - 0.05, b1)), ((a1 + 0.05, b0), (a1 + 0.05, b1))]
    total = length = 0.0
    for a, b in runs:
        n = math.dist(a, b)
        s = (np.arange(400) + 0.5) / 400
        total += n * float(np.mean(grade(a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s)))
        length += n
    return total / length


# ---- heat loss, upper and lower limit as in NS-EN ISO 6946 ----
def u_value(layers, inside, outside):
    timber = max(layer[3] for layer in layers)
    lam = lambda layer, wood: 0.13 if wood and layer[3] else layer[2]
    known = [layer for layer in layers if layer[2] and layer[1]]
    paths = [(timber, True), (1 - timber, False)]
    upper = 1 / sum(share / (inside + outside + sum(layer[1] / 1000 / lam(layer, wood) for layer in known)) for share, wood in paths)
    lower = inside + outside + sum(1 / ((layer[3] * 0.13 + (1 - layer[3]) * layer[2]) / (layer[1] / 1000)) for layer in known)
    return 2 / (upper + lower)


def u_ground():
    """Slab on the ground, NS-EN ISO 13370."""
    area, edge = (2 * OUT) * (LONG + 2 * WALL), 2 * (2 * OUT + LONG + 2 * WALL)
    wide = area / (0.5 * edge)
    resist = sum(layer[1] / 1000 / layer[2] for layer in FLOOR_LAYERS if layer[2])
    d = 0.3 + 2.0 * (0.17 + resist + 0.04)
    return 2.0 / (0.457 * wide + d) if d >= wide else 2 * 2.0 / (math.pi * wide + d) * math.log(math.pi * wide / d + 1)


U = {"Yttervegg": (u_value(WALL_LAYERS, 0.13, 0.13), 0.22), "Tak": (u_value(ROOF_LAYERS, 0.10, 0.10), 0.18), "Gulv på grunn": (u_ground(), 0.18)}

# ---- loads (characteristic, kN/m2) and a rough check of the main parts ----
SNOW_GROUND, SNOW = 3.5, 3.5 * 0.8
DEAD_ROOF, DEAD_LOFT, DEAD_DECK = 0.80, 0.50, 0.60
LIVE_LOFT, LIVE_DECK = 2.0, 4.0
WIND = 1.1


def timber(b, h, grade_, kmod):
    """Design strengths in N/mm2 and stiffness, NS-EN 1995-1-1."""
    if grade_ == "C24":
        f, v, e, gamma, k = 24.0, 4.0, 11000, 1.25, min(1.3, (150 / h) ** 0.2) if h < 150 else 1.0
    else:  # GL30c
        f, v, e, gamma, k = 30.0, 3.5, 13000, 1.15, min(1.1, (600 / h) ** 0.1)
    return kmod * f * k / gamma, kmod * v / gamma, e


def beam(name, size, grade_, span, wide, dead, live, kmod, limit, kcr=0.67, number=1):
    """A beam on two supports. `wide` is the width it carries. Bending, shear and sag."""
    b, h = size[0] * number, size[1]
    fm, fv, e = timber(b, h, grade_, kmod)
    design, usual = (1.2 * dead + 1.5 * live) * wide, (dead + live) * wide
    bend = design * span**2 / 8 * 1e6 / (b * h**2 / 6) / fm
    shear = 1.5 * design * span / 2 * 1e3 / (b * kcr * h) / fv
    sag = 5 * usual * (span * 1e3) ** 4 / (384 * e * b * h**3 / 12)
    text = f"{number}x{size[0]}x{size[1]} {grade_}" if number > 1 else f"{size[0]}x{size[1]} {grade_}"
    return {"name": name, "size": text, "span": span, "load": design, "bend": bend, "shear": shear, "sag": sag, "limit": span * 1e3 / limit, "ratio": span * 1e3 / sag}


EDGES = [((-4.82, -5.25), (-5.12, -3.00)), ((-5.12, -3.00), (-5.85, -0.75))]  # doubled edge beams between the outer posts
JOISTS = [*np.arange(LOFT_T + 0.15, LONG - 0.1, 0.4), LONG - 0.03]  # the loft, with a pair of rafters over each
RAFTERS = [*np.arange(-0.17, LOFT_T - 0.15, 0.6), *JOISTS, LONG + 0.17]
RISE = OUT * SLOPE

# spans, from the plan
RIDGE_SPAN = POST_T + 0.10  # from the post in the glass front to the one at the edge of the loft
LOFT_SPAN = max(HALF + WEST_WALL[2], HALF - EAST_WALL[0]) + 0.20
STORE_SPAN, STORE_LONG = STORAGE[3] - STORAGE[1] - STORE_WALL, STORAGE[2] - STORAGE[0] - STORE_WALL  # the roof of the storage, from middle to middle of the walls
DOOR_SPAN = max(b - a for a, b in STORE_DOORS) + 0.10
DECK_BEAMS = [_carried(q) for q in BEAMS]
POST_GAP = max(q[0] for q in DECK_BEAMS)
DECK_SPAN = max(q[2] for q in DECK_BEAMS)
EDGE_SPAN = max(math.dist(a, b) for a, b in EDGES)
HEADER_SPAN = EAST_WALL[0] - WEST_WALL[2] + 0.10  # over the opening between the living room and the corridor
STEM = (EPS_LOW if JOINED else STORE_TOP) - STORE  # so high the earth stands behind the back wall of the storage


def slab(name, short, long, thick, dead, live, steel):
    """A concrete slab in B30 on walls all round, with `steel` in mm2/m at its underside. Moment and sag from the tables for elastic plates, as if the walls of the tank room were not there. Twice the sag, for cracks and creep."""
    side = (1.0, 1.2, 1.4, 1.6, 1.8, 2.0)
    moment, curve = np.interp(long / short, side, (0.0479, 0.0627, 0.0755, 0.0862, 0.0948, 0.1017)), np.interp(long / short, side, (0.0443, 0.0616, 0.0770, 0.0906, 0.1017, 0.1106))
    design, usual, deep = 1.2 * dead + 1.5 * live, dead + 0.6 * live, thick * 1e3 - 41
    bend = moment * design * short**2 * 1e6 / (steel * 434 * 0.92 * deep)
    shear = design * short / 2 / (0.035 * min(2.0, 1 + math.sqrt(200 / deep)) ** 1.5 * math.sqrt(30) * deep)
    sag = 2 * curve * usual * short**4 / (11e6 * thick**3) * 1e3
    return {"name": name, "size": f"{thick * 1e3:.0f} mm B30, Ø12 c200", "span": short, "load": design, "bend": bend, "shear": shear, "sag": sag, "limit": short * 1e3 / 250, "ratio": short * 1e3 / sag}


def strip(name, span, wide, thick, load, steel):
    """A strip of the slab that works as a beam over an opening. `load` is in kN/m, `steel` the whole of it in mm2."""
    deep = thick * 1e3 - 41
    sag = 2 * 5 * load / 1.35 * (span * 1e3) ** 4 / (384 * 11000 * wide * 1e3 * (thick * 1e3) ** 3 / 12)
    return {"name": name, "size": f"{wide * 1e3:.0f} x {thick * 1e3:.0f} mm, 4 Ø12", "span": span, "load": load, "bend": load * span**2 / 8 * 1e6 / (steel * 434 * 0.90 * deep), "shear": load * span / 2 / (0.035 * min(2.0, 1 + math.sqrt(200 / deep)) ** 1.5 * math.sqrt(30) * deep * wide),
            "sag": sag, "limit": span * 1e3 / 300, "ratio": span * 1e3 / sag}


_worst = max((beam("Terrassedrager TD1/TD2", (48, 198), "C24", span, wide, DEAD_DECK, LIVE_DECK, 0.8, 250, number=2) for span, wide, _ in DECK_BEAMS), key=lambda c: max(c["bend"], c["shear"], c["sag"] / c["limit"]))
DEAD_SLAB = 25 * STORE_ROOF + 0.5  # the slab with the deck on it
CHECKS = [
    beam("Sperre, stue (veggsvill - mønedrager)", (48, 198), "C24", OUT - 0.10, 0.6, DEAD_ROOF, SNOW, 0.9, 200),
    beam("Mønedrager stue", (140, 405), "GL30c", RIDGE_SPAN, OUT, DEAD_ROOF + 0.1, SNOW, 0.9, 300, 0.8),
    beam("Bjelkelag hems", (48, 148), "C24", LOFT_SPAN, 0.4, DEAD_LOFT, LIVE_LOFT, 0.8, 250),
    slab("Betongdekke over boden", STORE_SPAN, STORE_LONG, STORE_ROOF, DEAD_SLAB, LIVE_DECK, 565),
    strip("Stripe i dekket over boddører", DOOR_SPAN, 0.6, STORE_ROOF, (1.2 * DEAD_SLAB + 1.5 * LIVE_DECK) * 0.4 * STORE_SPAN, 452),
    beam("Terrassebjelker ellers", (48, 148), "C24", DECK_SPAN, 0.6, DEAD_DECK, LIVE_DECK, 0.8, 250),
    _worst,
    beam("Kantbjelke mellom ytre stolper", (48, 198), "C24", EDGE_SPAN, 0.80, DEAD_DECK, LIVE_DECK, 0.8, 250, number=2),
]
ROOF_DESIGN = 1.2 * DEAD_ROOF + 1.5 * SNOW
POST_FRONT = ROOF_DESIGN * OUT * (RIDGE_SPAN / 2 + OVER_FRONT)  # kN on the post in the glass front
POST_LOFT = ROOF_DESIGN * OUT * RIDGE_SPAN / 2
_near = min(max(-(WEST_WALL[0] + WEST_WALL[2]) / 2, 0.0), HEADER_SPAN / 2)  # how far the post on the header stands from its nearest support
HEADER_BEND = POST_LOFT * _near * (HEADER_SPAN - _near) / HEADER_SPAN
HEADER_END = POST_LOFT * (HEADER_SPAN - _near) / HEADER_SPAN
THRUST = ROOF_DESIGN * 0.4 * (2 * OUT) ** 2 / (8 * RISE)  # kN in every pair of rafters over the hems
_fm, _fv, _ = timber(140, 225, "GL30c", 0.9)
HEADER_USE = max(HEADER_BEND * 1e6 / (140 * 225**2 / 6) / _fm, 1.5 * HEADER_END * 1e3 / (140 * 0.8 * 225) / _fv)


def column(b, h, high, load, grade_="GL30c", kmod=0.9):
    """Axial force in kN on a post, buckling the weak way."""
    fc, e, gamma, beta = (24.5, 10800, 1.15, 0.1) if grade_ == "GL30c" else (21.0, 7400, 1.25, 0.2)
    slender = high * 1e3 / (min(b, h) / math.sqrt(12)) / math.pi * math.sqrt(fc / e)
    k = 0.5 * (1 + beta * (slender - 0.3) + slender**2)
    kc = min(1.0, 1 / (k + math.sqrt(max(k * k - slender * slender, 0))))
    return load * 1e3 / (b * h) / (kc * kmod * fc / gamma)


COLUMNS = [("Stolpe P1 i glassfront", "140x140 GL30c", POST_FRONT, column(140, 140, BEAM_LOW, POST_FRONT)),
           ("Stolpe P2 på hemskant", "115x115 GL30c", POST_LOFT, column(115, 115, BEAM_LOW - LOFT, POST_LOFT)),
           ("Stolpe P3 under bjelke HB1", "90x90 GL30c", HEADER_END, column(90, 90, CEILING, HEADER_END))]


UPLIFT = 10.0 * max(SURGE_FUTURE + SEA_LEVEL - TANK_LOW, 0) * (TANK[2] - TANK[0]) * (TANK[3] - TANK[1])  # kN on an empty tank when the sea stands at that level in the room
POST_WALL = POST_FRONT / (2 * (SLAB - STORE) + 0.14) / 0.7 + 1.2 * 25 * (STORE_WALL * (SLAB - STORE) / 0.7 + STORE_SLAB)  # kPa under the storage where the post P1 stands on its back wall


def retaining():
    """The back wall of the storage, standing up on its own: bending at the foot in kNm/m, and the steel it needs in mm2/m."""
    high, soil, rest, extra = STEM, 19.0, 0.5, 10.0
    moment = 1.35 * rest * soil * high**3 / 6 + 1.5 * rest * extra * high**2 / 2
    return moment, moment * 1e6 / (0.9 * 144 * 434)


STEM_MOMENT, STEM_STEEL = retaining()
STEM_CHOSEN = 565  # mm2/m, Ø12 c200
STRIP_LOAD = ROOF_DESIGN * (OUT / 2 + OVER_SIDE) + 1.2 * 2.0 + (1.2 * DEAD_LOFT + 1.5 * LIVE_LOFT) * 1.6 + 1.2 * 25 * (0.2 * 0.88 + 0.5 * 0.2)


# ---- sizes the sheets write as text ----
GROUND = "innmålt" if SURVEY else "2013 og 2026"  # where today's ground comes from
GROUND_SURE = "innmålt terreng" if SURVEY else "terreng fra laser i 2013 og flybilder i 2026 (±0,1 m på åpen mark, mer i bratt fjell)"
def ring_area(ring):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, [*ring[1:], ring[0]]))) / 2


AREA = {"inside": 2 * HALF * LONG, "outside": 2 * OUT * (LONG + 2 * WALL), "deck": ring_area(DECK_RING), "loft": 2 * HALF * (LONG - LOFT_T),
        "storage": (STORAGE[2] - STORAGE[0] - 2 * STORE_WALL) * (STORAGE[3] - STORAGE[1] - 2 * STORE_WALL - STORE_LINING) - (ROOM[2] - ROOM[0] + ROOM_WALL) * (ROOM[3] - ROOM[1] + ROOM_WALL),
        "tank room": (ROOM[2] - ROOM[0] - 2 * ROOM_LINING) * (ROOM[3] - ROOM[1] - 2 * ROOM_LINING), "storage outside": (STORAGE[2] - STORAGE[0]) * (STORAGE[3] - STORAGE[1])}
STORE_HIGH = (store_ceiling(STORE_FRONT) - STORE, store_ceiling(STORE_BACK) - STORE)  # headroom at the front and at the back


def way_out(hole):
    """Width and height of the free opening when the opening part of a window is wide open."""
    split = hole.get("split")
    wide = max(b - a for a, b in zip([hole["from"], *split], [*split, hole["to"]])) - 0.12 if split else hole["to"] - hole["from"] - 0.14
    return wide, hole["head"] - hole["sill"] - 0.14


def is_way_out(hole, floor=0.0):
    wide, high = way_out(hole)
    return hole["sill"] < 0.05 or (wide >= 0.5 and high >= 0.6 and wide + high >= 1.5 and hole["sill"] - floor <= 1.0)


def openings_of(room):
    """The openings in the outer walls of a room."""
    xs, ts = [q[0] for q in room["ring"]], [q[1] for q in room["ring"]]
    sides = {"west": (min(xs) <= -HALF, min(ts), max(ts)), "east": (max(xs) >= HALF, min(ts), max(ts)), "back": (max(ts) >= LONG, min(xs), max(xs))}
    return [h for side, (outer, lo, hi) in sides.items() if outer for h in PLAN["openings"][side] if h["from"] >= lo - 0.01 and h["to"] <= hi + 0.01]


STANDING = 46.0  # m2 of the annex with its covered porch and the boathouse, which both stay; off the model from the photos, not surveyed


def place_edges():
    """The edges of the deck round the roofed place without a railing where the drop is more than 0.5 m."""
    from shapely.geometry import LineString, box

    safe, found = [LineString(PLACE["rails"]), box(*CLIMB_BOX)], []
    for k, (a, b) in enumerate(zip(PLACE_DECK, [*PLACE_DECK[1:], PLACE_DECK[0]])):
        edge = LineString([a, b])
        for s in np.arange(0.1, edge.length, 0.1):
            p = edge.interpolate(s)
            side = np.array([b[1] - a[1], a[0] - b[0]]) / edge.length * 0.3
            x, t = max(((p.x + side[0] * w, p.y + side[1] * w) for w in (1, -1)), key=lambda q: float(beside(*q, PLACE_DECK)))
            if float(by_place(x, t)) > 0 and min(q.distance(p) for q in safe) > 0.3 and UP - float(grade(x, t)) > 0.5:
                found.append(f"corner {k} to {(k + 1) % len(PLACE_DECK)}, {UP - float(grade(x, t)):.2f} m down")
                break
    return found


def open_edges():
    """The edges of the deck without a railing where the drop is more than 0.5 m."""
    from shapely.geometry import LineString, box

    middle, along, out, *_ = stair()
    half = along * PLAN["deck"]["stair"]["width"] / 2
    climb = [(CLIMB["foot"], CLIMB["from"]), (CLIMB["foot"], CLIMB["to"])]
    safe = [LineString(run) for run in rails()] + [LineString([middle - half, middle + half]), LineString(climb)]  # railings and stairs
    found = []
    for k, (a, b) in enumerate(zip(DECK_RING, [*DECK_RING[1:], DECK_RING[0]])):
        edge = LineString([a, b])
        for s in np.arange(0.1, edge.length, 0.1):
            p = edge.interpolate(s)
            side = np.array([b[1] - a[1], a[0] - b[0]]) / edge.length * 0.3
            ways = [(p.x + side[0] * w, p.y + side[1] * w) for w in (1, -1)]
            x, t = max(ways, key=lambda q: float(beside(*q, DECK_RING)))
            if box(*CABIN).buffer(0.05).contains(p) or min(q.distance(p) for q in safe) < 0.55:
                continue
            if DECK - float(grade(x, t)) > 0.5:
                found.append(f"corner {k} to {(k + 1) % len(DECK_RING)}, {DECK - float(grade(x, t)):.2f} m down")
                break
    return found


BANK_FROM = [max((q[3] for q in PLAN["paving"] if (q[0] < 0) == west), default=0.0) for west in (True, False)]  # the slope starts behind the paving by the doors, on the west and the east side


def bank_lines(step=0.1):
    """The slope behind the cabin, as lines straight out from the walls: ((x, t) of its foot, (x, t) of its top, height of the foot, height of the top)."""
    x0, _, x1, t1 = CABIN
    turn = np.arange(0, math.pi / 2, step / 3)
    west, east = BANK_FROM
    ways = [(x0, t, -1.0, 0.0) for t in np.arange(west + 0.2, t1, step)] + [(x0, t1, -math.cos(a), math.sin(a)) for a in turn]
    ways += [(x, t1, 0.0, 1.0) for x in np.arange(x0, x1, step)] + [(x1, t1, math.sin(a), math.cos(a)) for a in turn] + [(x1, t, 1.0, 0.0) for t in np.arange(t1, east + 0.2, -step)]
    off, out = np.arange(0.0, 8.0, 0.02), []
    for x, t, a, b in ways:
        px, pt = x + a * off, t + b * off
        z = grade(px, pt)
        cut = today(px, pt) - z > 0.03
        if cut[0]:
            foot, top = int(np.argmax(z > z[0] + 0.05)), int(np.argmin(cut))
            out.append(((px[foot], pt[foot]), (px[top], pt[top]), z[foot], z[top]))
    return out


def bank():
    """The level strip in front of the slope where it is narrowest, how high the slope rises, how far from the wall it ends and how close to the boundary."""
    lines = bank_lines()
    off = lambda q: float(away(*q, CABIN))
    return {"level strip": min(off(foot) for foot, *_ in lines), "bank height": float(max(b - a for *_, a, b in lines)), "bank height behind": float(max(b - a for _, top, a, b in lines if top[1] > LONG + WALL)),
            "bank width": max(off(top) for _, top, *_ in lines), "bank to boundary": min(float(to_boundary(*top)) for _, top, *_ in lines)}


def move_for(out, strip=0.6):
    """How far the cabin would have to move towards the sea for a slope that goes back `out` metres for every metre up and still ends inside the plot."""
    ring = np.array([*PARCEL, PARCEL[0]])
    x, t = own(*np.concatenate([a + (b - a) * np.arange(0, 1, 0.1 / max(np.hypot(*(b - a)), 0.1))[:, None] for a, b in zip(ring, ring[1:])]).T)
    near = (np.abs(x) < 16) & (t > 5) & (t < LONG + 12)
    x, t = x[near], t[near]
    need = strip + BANK["edge"] + out * (today(x, t) - GRADE)
    return next((float(s) for s in np.arange(0, 10, 0.05) if (away(x, t + s, CABIN) >= need).all()), 10.0)


def pipe_legs(name):
    """Each leg of a pipe: its length, how many metres it goes for every metre down, and the least cover over it in finished ground outside the buildings."""
    from shapely.geometry import Point, Polygon, box

    size, run = PIPES[name]
    indoors = box(*CABIN).union(box(*STORAGE)).union(Polygon(annex_ring()).buffer(0.2))
    out = []
    for a, b in zip(run, run[1:]):
        n = math.dist(a[:2], b[:2])
        s = np.linspace(0, 1, 60)
        x, t, z = (a[k] + (b[k] - a[k]) * s for k in range(3))
        free = np.array([not indoors.contains(Point(p, q)) for p, q in zip(x, t)])
        cover = grade(x, t) - z - size
        out.append((n, n / (a[2] - b[2]), float(cover[free].min()) if free.any() else None))
    return out


def annex_ring():
    """The outline of the annex, from the photo model."""
    a, n = P["AEA"][:2], P["ANE"][:2]
    e = n - a
    u = np.array([-e[1], e[0]]) / np.linalg.norm(e)
    u = u if u @ (np.array([-21.32, 14.36]) - a) > 0 else -u
    return [tuple(float(v) for v in own(*q)) for q in (a + e, a - e, a - e + u * 7.75, a + e + u * 7.75)]


def survey():
    """Distances on the plot and volumes of earth. Takes a second or two."""
    from shapely.geometry import LineString, Point, Polygon
    from shapely.ops import unary_union

    box = lambda b: [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])]
    here = lambda ring: Polygon([tuple(float(v) for v in world(*q)) for q in ring])
    parcel, line = Polygon(PARCEL), LineString(LINE)
    cabin, store, deck = here(box(CABIN)), here(box(STORAGE)), here(DECK_RING)
    boat = Polygon([P["BBN"][:2], P["BBE"][:2], P["BBE"][:2] + P["BBW"][:2] - P["BBN"][:2], P["BBW"][:2]])
    sea = Polygon([*LINE, (-40, 10), (-20, 60), (30, 60)])  # the side of the building line where nothing may be built
    place = here(PLACE_RING)
    over = PLACE["over"]
    its_roof = here([place_at(*q) for q in box((PLACE_BOX[0] - over["back"], PLACE_BOX[1] - over["glass"], PLACE_BOX[2] + over["open"], PLACE_BOX[3] + over["stone"]))])
    ridge, eave = P["AEA"][:2], P["ANE"][:2]  # the roof of the annex: its gable towards the decks, and how far it goes in from there
    half, far = eave - ridge, P["AW3"][:2] - ridge
    back = np.array([-half[1], half[0]]) / np.linalg.norm(half)
    back = back * np.sign(far @ back) * 7.75
    annex = Polygon([ridge - half, ridge + half, ridge + half + back, ridge - half + back])
    new = unary_union([cabin, store, deck, place])
    s = 0.1
    xs, ts = np.meshgrid(np.arange(-20, 12, s), np.arange(-13, LONG + 7, s))
    old, dug, done = today(xs, ts), pit(xs, ts), grade(xs, ts)
    kept = unary_union([boat, annex.buffer(-0.6)])
    open_pit = [Point(*world(a, b)) for a, b in zip(xs[old - dug > 0.05][::3], ts[old - dug > 0.05][::3])]
    slope = (old - done > 0.03) & (away(xs, ts, CABIN) > BANK["strip"]) & (ts > np.where(xs < 0, *BANK_FROM))
    outside = np.array([[not parcel.contains(Point(*world(a, b))) for a in xs[0, ::5]] for b in ts[::5, 0]])
    x0, t0, x1, t1 = PLACE_BOX
    rim = [(x0 - 0.2, t) for t in np.arange(t0, t1, 0.1)] + [(x1 + 0.2, t) for t in np.arange(t0, t1, 0.1)] + [(x, t0 - 0.2) for x in np.arange(x0, x1, 0.1)] + [(x, t1 + 0.2) for x in np.arange(x0, x1, 0.1)]
    return {
        "place to boundary": parcel.exterior.distance(place), "place to building line": line.distance(place), "place to annex": annex.distance(its_roof), "place over average ground": UP - float(np.mean(grade(*place_at(*np.array(rim).T)))),
        "cabin to boundary": parcel.exterior.distance(cabin), "deck to boundary": parcel.exterior.distance(deck), "cabin to building line": line.distance(cabin),
        "storage to building line": line.distance(store), "deck to building line": line.distance(deck), "storage to boathouse": boat.distance(store), "inside the plot": parcel.contains(new), "over the building line": sea.intersection(new).area,
        "dug m3": float(np.sum(old - dug) * s * s), "dug outside the plot m2": float(np.sum((old - dug)[::5, ::5][outside] > 0.05) * (5 * s) ** 2), "deepest dig": float(np.max(old - dug)), "digging to what stays": min(kept.distance(q) for q in open_pit), "refill under the floor m3": float(np.sum((pit(xs, ts, False) - dug)[(away(xs, ts, CABIN) == 0) & (away(xs, ts, STORAGE) > 0)]) * s * s), "ground lowered m3": float(np.sum(np.maximum(old - done, 0)) * s * s), "bank area m2": float(np.sum(np.hypot(1, np.hypot(*np.gradient(done, s)))[slope]) * s * s), "move for a slope of 1:1.5": move_for(1.5)} | bank()


def facts():
    """The numbers that describe this version, to compare it with the one before."""
    g0, g1 = mean_grade(False), mean_grade(True)
    out = {"ground": GROUND, "length outside": LONG + 2 * WALL, "width outside": 2 * OUT, "floor area m2": AREA["inside"], "footprint m2": AREA["outside"], "deck m2": AREA["deck"], "storage m2": AREA["storage"], "storage headroom": STORE_HIGH[0], "tank room m2": AREA["tank room"], "tank m3": TANK_M3, "tank reserve m3": TANK_RESERVE, "room height": CEILING, "hems m2": AREA["loft"], "hems height": lining(0) - LOFT,
           "floor above sea": -SEA_LEVEL, "deck above sea": DECK - SEA_LEVEL, "storage floor above sea": STORE - SEA_LEVEL, "ridge above sea": RIDGE - SEA_LEVEL, "eaves above sea": EAVE - SEA_LEVEL,
           "ridge height, cabin alone": RIDGE - g0, "ridge height, with storage": RIDGE - g1, "eaves height, cabin alone": EAVE - g0, "eaves height, with storage": EAVE - g1, "roof pitch": PLAN["pitch"]}
    out |= {f"room: {room['name']} m2": ring_area(room["ring"]) for room in PLAN["rooms"]}
    out |= {f"opening {code}": " and ".join(sorted({f"{h['to'] - h['from']:.2f} x {h['head'] - h['sill']:.2f}, sill {h['sill'] - (LOFT if side == 'loft' else 0):.2f}" for side, h in OPENINGS if h["code"] == code})) + f", {sum(h['code'] == code for _, h in OPENINGS)} pcs" for code in sorted({h["code"] for _, h in OPENINGS})}
    out |= {f"U {k}": v[0] for k, v in U.items()}
    out |= {f"use: {c['name']}": max(c["bend"], c["shear"], c["sag"] / c["limit"]) for c in CHECKS} | {f"use: {c[0]}": c[3] for c in COLUMNS} | {"use: Bjelke HB1": HEADER_USE, "use: Bakvegg i bod": STEM_STEEL / STEM_CHOSEN}
    return {k: round(v, 3) if isinstance(v, float) else v for k, v in (out | survey()).items()}


def rules(f):
    """What the design has to meet: (name, met, what it is against what it may be, how sure the limit is). `f` comes from facts()."""
    from shapely.geometry import LineString, Point, Polygon, box

    out = []
    most = lambda name, value, limit, note="", unit=" m": out.append((name, value <= limit + 1e-6, f"{value:.2f}{unit}, at most {limit:.2f}{unit}", note))
    least = lambda name, value, limit, note="", unit=" m": out.append((name, value >= limit - 1e-6, f"{value:.2f}{unit}, at least {limit:.2f}{unit}", note))
    most("Ridge over average ground, cabin alone", f["ridge height, cabin alone"], 5.0, "zoning plan")
    most("Ridge over average ground, storage counted", f["ridge height, with storage"], 5.0, "zoning plan; the municipality decides if the storage counts")
    most("Eaves over average ground, cabin alone", f["eaves height, cabin alone"], 3.5, "zoning plan")
    most("Eaves over average ground, storage counted", f["eaves height, with storage"], 3.5, "zoning plan; the municipality decides if the storage counts")
    out.append(("Roof pitch", 22 <= PLAN["pitch"] <= 36, f"{PLAN['pitch']} degrees, 22 to 36 allowed", "zoning plan"))
    most("Floor area of the cabin", AREA["inside"], 75.1, "working number: 120 m2 on the plot with one cabin; the municipality has to confirm", " m2")
    most("Deck", AREA["deck"], 50.0, "zoning plan", " m2")
    out.append(("Everything inside the plot", f["inside the plot"], "", "boundary from the map, not surveyed"))
    most("Digging outside the plot", f["dug outside the plot m2"], 0.0, "", " m2")
    least("Digging to the boathouse and the annex", f["digging to what stays"], 0.30, "both stay")
    most("Slope of the path to the front door", 100 * ARRIVAL_RISE, 12.5, "1:8, easy to walk", " %")
    least("Level strip between the cabin and the slope behind it", f["level strip"], 0.55, "room for a ditch and to work on the wall")
    most("Built over the building line", f["over the building line"], 0.0, "line read off the map to about 0.1 m", " m2")
    x0, t0, x1, t1 = PLACE_BOX
    most("Roofed place outdoors", (x1 - x0) * (t1 - t0), 15.0, "zoning plan, 2.3: a shed of at most 15 m2, built and floor area both. Out to the posts; up to 1 m of roof outside them does not count", " m2")
    most("Roofed place, ridge over average ground", PLACE_RIDGE + f["place over average ground"], 3.0, "zoning plan, 2.3")
    most("Roofed place, eaves over average ground", PLACE_EAVE + f["place over average ground"], 2.5, "zoning plan, 2.3")
    out.append(("Roofed place, its roof like the cabin's", PLACE["pitch"] == PLAN["pitch"], f"{PLACE['pitch']} degrees", "zoning plan, 2.3"))
    most("Roofed place, top below the ridge of the cabin", UP + PLACE_RIDGE, RIDGE, "the user wants everything low")
    least("Roofed place to the boundary", f["place to boundary"], 4.0, "boundary from the map, not surveyed")
    least("Roofed place to the annex, roof to roof", f["place to annex"], 1.0, "SAK10 § 4-1, to build it without an application; the municipality decides if that goes")
    least("Roofed place, under the front beam", PLACE["clear"], 2.0, "")
    most("Everything built on the plot", AREA["inside"] + STANDING + (x1 - x0) * (t1 - t0), 200.0, "the zoning plan's number for this plot without parking; only 120 if the limit for a single cabin applies. The municipality has to answer", " m2")
    out.append(("Railing wherever it is needed by the roofed place", not place_edges(), "; ".join(place_edges()), "TEK17 § 12-15: where the drop is more than 0.5 m"))
    out.append(("Stairs up to it, easy to walk", CLIMB_STEP <= 0.17 and CLIMB_TREAD >= 0.279 and 0.60 <= 2 * CLIMB_STEP + CLIMB_TREAD <= 0.66, f"{CLIMB['risers']} steps of {CLIMB_STEP:.3f} m, {CLIMB_TREAD:.2f} m deep", "rule of thumb"))
    most("Storage headroom", STORE_HIGH[1], 1.90, "from 1.90 m it counts as floor area")
    most("Hems height", lining(0) - LOFT, 1.90, "from 1.90 m it counts as floor area")
    least("Room height, main floor", CEILING, 2.20, "TEK17 § 12-7")
    least("Railings", nc.RAIL, 1.0, "TEK17 § 12-15")
    for name, (value, limit) in U.items():
        most(f"U-value, {name}", value, limit, "TEK17 § 14-3", "")
    for room in PLAN["rooms"]:
        if room["name"].startswith("Bedroom"):
            out.append((f"Way out in a fire, {room['name']}", any(is_way_out(h) for h in openings_of(room)), "a window at least 0.5 wide, 0.6 high, 1.5 together, at most 1.0 m up", "TEK17 § 11-13"))
    out.append(("Way out in a fire, hems", is_way_out(LOFT_WINDOW, LOFT), "a window at least 0.5 wide, 0.6 high, 1.5 together, at most 1.0 m up", "TEK17 § 11-13"))
    for name, value in f.items():
        if name.startswith("use: "):
            most(f"Strength, {name[5:]}", value, 1.0, "rough check, not the engineer's", "")
    out.append(("Railing wherever it is needed", not open_edges(), "; ".join(open_edges()), "TEK17 § 12-15: where the drop is more than 0.5 m"))
    sizes = {}
    for _, h in OPENINGS:
        sizes.setdefault(h["code"], set()).add((round(h["to"] - h["from"], 3), round(h["head"] - h["sill"], 3)))
    out.append(("Each window code is one size", all(len(q) == 1 for q in sizes.values()), ", ".join(k for k, q in sizes.items() if len(q) > 1), ""))
    deck = Polygon(DECK_RING).buffer(0.01)
    lost = [f"{name} at {x}, {t}" for name, x, t in POSTS if not deck.contains(Point(x, t))] + [f"beam {name}" for name, *ends in BEAMS if not all(deck.contains(Point(*q)) for q in ends)]
    out.append(("Posts and beams under the deck", not lost, "; ".join(lost), "posts are in the plan file, beams in drawings/design.py"))
    store = box(*STORAGE)
    clash = [f"{name} at {x}, {t}" for name, x, t in POSTS if store.buffer(-0.05).contains(Point(x, t))]
    out.append(("Posts beside the storage, not in it", not clash, "; ".join(clash), ""))
    out.append(("Storage under the deck and the cabin", deck.union(box(*CABIN)).contains(store), "", ""))
    legs = {name: pipe_legs(name) for name in PIPES}
    flat = max((q[1] for run in legs.values() for q in run))
    out.append(("Sewage runs to the tank by itself", 0 < min(q[1] for run in legs.values() for q in run) and flat <= 60.5, f"flattest 1:{flat:.0f}, at least 1:60", "common practice for 110 mm pipes"))
    least("Cover over the pipe from the annex", min(q[2] for q in legs["annex"][1:] if q[2] is not None), 0.20, "insulated and with a heating cable")
    least("Reserve in the sewage tank", TANK_RESERVE, 0.5, "Kristiansand's rules for water and sewers, 3.2.8", " m3")
    least("Lid of the sewage tank above the sea", TANK_TOP - SEA_LEVEL, SURGE_FUTURE, "storm surge of 2100, Kristiansand's rules 3.5")
    least("Water traps above the sea", -SEA_LEVEL, SURGE_FUTURE + 0.90, "Kristiansand's rules 3.5")
    least("Door of the tank room, wider than the tank", ROOM_DOOR[1] - ROOM_DOOR[0] - 0.05, TANK[3] - TANK[1])
    # the path and the steps down the east side
    most("A step on the east side", STEP, 0.17, "easy to walk outdoors")
    least("Depth of a step on the east side", WALK["tread"], 0.28, "TEK17 § 8-9 asks for it only with universal design")
    out.append(("Stride on the east side", 0.60 <= 2 * STEP + WALK["tread"] <= 0.66, f"{2 * STEP + WALK['tread']:.2f} m for twice the height and the depth of a step, 0.60 to 0.66", "rule of thumb"))
    most("Slope of the path on the east side", 100 * (PAVING - WALK["level"]) / (WALK["start"] - WALK["landing"][0]), 10.0, "easy to walk", " %")
    least("Free width of the path on the east side", WALK_BOX[2] - WALK_BOX[0] - 0.10, 0.90)
    least("Room to walk past the open door of the tank room", YARD[0] - STORAGE[2] - (ROOM_DOOR[1] - ROOM_DOOR[0]), 0.90)
    middle, _, ahead, risers, *_ = stair()
    least("Path past the foot of the stair from the deck", WALK_BOX[2] - (middle + ahead * 0.28 * (risers - 1))[0], 0.90)
    fits = ROOM[0] + ROOM_LINING < TANK[0] and TANK[2] < ROOM[2] - ROOM_LINING and TANK[3] < ROOM[3] - ROOM_LINING and TANK[1] - ROOM[1] - ROOM_LINING >= 1.0
    out.append(("Tank inside its room, with a metre in front of it", fits, "", ""))
    faults = [name for name, x, t in NUMBERED if LineString([q[:2] for q in PUMP[1]]).distance(Point(x, t)) < 0.3]
    out.append(("Pressure pipe clear of the posts", not faults, ", ".join(faults), ""))
    near = min((math.hypot(x - a[0] - q * (b[0] - a[0]), t - a[1] - q * (b[1] - a[1])), name) for name, x, t in NUMBERED for a, b in zip(PIPES["annex"][1], PIPES["annex"][1][1:]) for q in np.linspace(0, 1, 50))
    least(f"Pipe from the annex to the post {near[1]}", near[0] - 0.15 - PIPES["annex"][0] / 2, 0.10, "clear of its foundation")
    least("Room under the roof of the storage, where it is lowest", STORE_HIGH[0], 1.80)
    faults = [f"{side} {h['code']}" for side, h in OPENINGS if h["head"] - h["sill"] < 0.3 or h["to"] - h["from"] < 0.4 or (side in ("west", "east") and not -0.0 <= h["from"] < h["to"] <= LONG) or (side == "back" and not -HALF <= h["from"] < h["to"] <= HALF)]
    for side in ("west", "east", "back"):
        row = sorted(PLAN["openings"][side], key=lambda h: h["from"])
        faults += [f"{side} {a['code']} and {b['code']} overlap" for a, b in zip(row, row[1:]) if a["to"] > b["from"] - 0.10]
    for q in PLAN["partitions"]:
        x0, t0, x1, t1 = q["box"]
        for side, h in OPENINGS:
            if side in ("west", "east") and t1 - t0 < x1 - x0 and (x0 <= -HALF if side == "west" else x1 >= HALF) and h["from"] < t1 and h["to"] > t0:
                faults.append(f"inner wall at {t0} meets {h['code']}")
            if side == "back" and t1 - t0 > x1 - x0 and t1 >= LONG and h["from"] < x1 and h["to"] > x0:
                faults.append(f"inner wall at {x0} meets {h['code']}")
    out.append(("Windows and inner walls do not collide", not faults, "; ".join(faults), ""))
    faults = []
    walls = [box(*q["box"]) for q in PLAN["partitions"]]
    for q in PLAN["furniture"]:
        x0, t0, x1, t1 = q["box"]
        name = f"{q['kind']} at {(x0 + x1) / 2:.1f}, {(t0 + t1) / 2:.1f}"
        shape = box(x0, t0, x1, t1)
        if min(x0 + HALF, HALF - x1, t0, LONG - t1) < -0.01:
            faults.append(f"{name} stands outside the room")
        if any(shape.intersection(w).area > 0.002 for w in walls):
            faults.append(f"{name} stands in an inner wall")
        for w in PLAN["partitions"]:
            a, b, c, e = w["box"]
            for leaf in w.get("doors", []) if q["kind"] != "rug" else []:
                size = leaf["to"] - leaf["from"]
                if c - a < e - b:
                    swing = box(c, leaf["from"], c + size, leaf["to"]) if leaf["into"] > 0 else box(a - size, leaf["from"], a, leaf["to"])
                else:
                    swing = box(leaf["from"], e, leaf["to"], e + size) if leaf["into"] > 0 else box(leaf["from"], b - size, leaf["to"], b)
                if shape.intersection(swing).area > 0.01:
                    faults.append(f"{name} stops a door")
    out.append(("Furniture clear of walls and doors", not faults, "; ".join(faults), ""))
    return out


if __name__ == "__main__":
    f = facts()
    for name, value in f.items():
        print(f"{name:45s} {value}")
    print()
    for name, met, text, note in rules(f):
        print("ok   " if met else "FAILS", name + (f": {text}" if text else "") + (f"  ({note})" if note else ""))
