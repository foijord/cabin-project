"""The sheets for the sewage: the way from the annex and the cabin to the tank, the pipes under the floor, and the room with the tank and the pump."""
import math

import numpy as np
from contourpy import contour_generator
from shapely.geometry import LineString, Polygon

import design as d
import ground_sheets as g
import parts as p
from parts import above
from sheet import BLUE, GREY, RED, mm, num

SEA, OUT, HALF, LONG, WALL = d.SEA_LEVEL, d.OUT, d.HALF, d.LONG, d.WALL
X0, T0, X1, T1 = d.STORAGE
MAIN, ANNEX = d.PIPES["main"][1], d.PIPES["annex"][1]
SURGE = d.SURGE_FUTURE + SEA  # over the floor of the cabin
BROWN = "#7a4b1f"
START, STOP, ALARM = d.TANK_START, 0.12, 0.45  # m above the bottom of the tank
KITCHEN = d.PIPES["kitchen"][1][0]


def at(run, s):
    """The point s metres along a pipe."""
    for a, b in zip(run, run[1:]):
        n = math.dist(a[:2], b[:2])
        if s <= n:
            return tuple(a[k] + (b[k] - a[k]) * s / n for k in range(3))
        s -= n
    return run[-1]


def crossing(run, axis, value):
    """Where a pipe passes the line x = value (axis 0) or t = value (axis 1)."""
    for a, b in zip(run, run[1:]):
        if min(a[axis], b[axis]) <= value <= max(a[axis], b[axis]) and a[axis] != b[axis]:
            q = (value - a[axis]) / (b[axis] - a[axis])
            return tuple(a[k] + (b[k] - a[k]) * q for k in range(3))
    raise ValueError(value)


def way(run):
    return [0.0, *np.cumsum([math.dist(a[:2], b[:2]) for a, b in zip(run, run[1:])])]


def drawn(v, run, size, flow=True):
    """A pipe in a plan at its real width, with arrows the way the water runs. The plan has t to the right and x up."""
    line = LineString([(t, x) for x, t, *_ in run])
    v.shape(line.buffer(size / 2, cap_style=2, join_style=1).exterior.coords[:-1], "thin", "#d9bd96")
    v.line(line.coords, "sewer" if size > 0.1 else "thin")
    for a, b in zip(run, run[1:]) if flow else []:
        n = math.dist(a[:2], b[:2])
        if n * v.k > 14:
            m = [(a[k] + b[k]) / 2 for k in (0, 1)]
            u = [(b[k] - a[k]) / n * 1.6 / v.k for k in (0, 1)]
            v.arrow((m[1] - u[1], m[0] - u[0]), (m[1] + u[1], m[0] + u[0]), "sewer", 2.6)


def fall(a, b):
    return f"1:{math.dist(a[:2], b[:2]) / (a[2] - b[2]):.0f}"


def overview(book):
    s = book.sheet("V-10", "Spillvann: oversikt og lengdeprofil", "1:200 / 1:100", units="m")
    v = s.view(200, (94.75, 213), (-4.75, 2.0), g.utm)
    v.look(-20.5, -12.0, 11.0, 16.0)
    v.box(*v.bounds, None, "#fbfaf3")
    for ring in contour_generator(g.XS, g.YS, g.OLD).lines(0.0):
        v.line(ring, "faint")
    marks = g.contours(v, g.NEW, 0.5, "contour", 1.0, label=3.0, low=0.5)
    v.shape(LineString(d.site["road"]).buffer(1.65).exterior.coords[:-1], "faint", "soft")
    v.shape(g.BOAT.exterior.coords[:-1], "edge", "#e7c9c9")
    v.shape(g.ANNEX.exterior.coords[:-1], "edge", "roof")
    for q in ("upper_deck", "lower_deck"):
        v.shape(d.site[q], "thin", "deck")
    v.shape(g.W(d.DECK_RING), "hidden", None)
    v.shape(g.W(g.CABIN), "cut", "#e9edf0")
    v.shape(g.W(g.STORE), "cut", "soft")
    v.shape(d.PARCEL, "limit", None)
    v.line(g.W([q[:2] for q in d.PUMP[1]]), "press")
    water = [(x + 0.18, t) for x, t, _ in d.PUMP[1] if x > X1 + 0.5 and t > 0.5]
    v.line(g.W([*water[::-1], (water[0][0], 0.6)]), "water")
    tap = 9.62  # the water comes in by the shower
    v.line(g.W([(water[0][0], tap), (HALF - 0.15, tap)]), "water")
    for run in (q for name, (_, q) in d.PIPES.items() if name in ("main", "annex", "kitchen")):
        v.line(g.W([q[:2] for q in run]), "sewer")
    v.shape(g.W([(d.TANK[0], d.TANK[1]), (d.TANK[2], d.TANK[1]), (d.TANK[2], d.TANK[3]), (d.TANK[0], d.TANK[3])]), "edge", BROWN)
    v.open("thin")
    g.label_contours(v, [m for m in marks if v.bounds[0] + 2 < m[0].interpolate(0.5, True).x < v.bounds[2] - 2], "#7a5c2f", 1.4, avoid=[Polygon(g.W(g.CABIN)), Polygon(g.W(d.DECK_RING)), g.ANNEX.buffer(1), g.BOAT.buffer(1)])
    v.text(g.W([(-0.6, 6.3)])[0], "HYTTE", 2.2, face="B", back=True)
    v.text(g.W([(-12.4, -11.6)])[0], "Anneks", 1.8)
    c = g.BOAT.centroid
    v.text((c.x, c.y), "Naust", 1.8)
    v.text(g.W([(-1.9, -3.4)])[0], "bod", 1.6, back=True)
    v.text((-15.5, -10.2), "privat vei", 1.7, angle=-28, color=GREY)
    ends = [("A1", ANNEX[1]), ("A2", ANNEX[2]), ("A3", ANNEX[3]), ("A4", ANNEX[4]), ("A5", ANNEX[5]), ("T", MAIN[-1]), ("P", d.PUMP[1][-1])]
    shifts = {"A1": (-3, 2.4), "A2": (3.4, 0.6), "A3": (3.4, 0.8), "A4": (-3.4, -1.4), "A5": (2.6, 2.8), "T": (3.6, 1.5), "P": (3.4, 0.4)}
    for name, q in ends:
        v.circle(g.W([q[:2]])[0], 0.14, "edge", "white", 14)
        v.text(g.W([q[:2]])[0], name, 1.8, shift=shifts[name], face="B", color=BROWN, back=True)
    s.north(24, 272, 0, 5)
    s.bar(20, 146.5, 200, 1, 5)
    low = s.legend(180, 283, [("sewer", "Spillvann Ø110, renner selv til tanken"), ("press", f"Pumpeledning PE {mm(d.PUMP[0])} PN 10 fra tanken til veien, {num(d.PLAN['pipes']['pump']['depth'], 1)} m dypt"), ("water", "Vann PE 32 i samme grøft"), ("limit", "Eiendomsgrense (ikke innmålt)")])
    rows = [["Punkt", "Hva", "Øst", "Nord", "Bunn rør", "Terreng"]]
    what = {"A1": "stakekum ved annekset", "A2": "bend foran terrassen", "A3": "bend under terrassen", "A4": "stakekum bak boden", "A5": "grenrør mot hovedledningen", "T": "innløp i tanken", "P": "mot veien, tilkobling ukjent"}
    for name, q in ends:
        e, n = g.utm(*d.world(*q[:2]))
        ground = "–" if name in ("A5", "T") else above(float(d.grade(*q[:2])))
        rows.append([name, what[name], f"{e:.2f}".replace(".", ","), f"{n:.2f}".replace(".", ","), above(q[2]), ground])
    low = s.table(180, low - 2, [11, 38, 20, 22, 17, 17], rows, 1.7, 4.0, align="llrrrr")
    s.notes(180, low - 4, 125, "Annekset", [
        "Røret går ut under gulvet i annekset. Hvor toalettet og vasken i annekset skal stå er antatt.",
        f"Fall minst 1:60, og {fall(ANNEX[1], ANNEX[2])} ned skråningen. Grøfta er 0,5 m bred og går gjennom kollen, der det trolig er fjell.",
        f"Overdekningen er bare {num(min(q[2] for q in d.pipe_legs('annex')[1:] if q[2] is not None), 1)}–0,8 m. Røret legges i 50 mm XPS på tre sider med varmekabel.",
        "Bak boden, under stua, klamres røret til bodveggen, så det ikke synker med fyllinga.",
        "Røret går gjennom stripefundamentet i vestveggen (V-11, G5). Fundamentet senkes 0,3 m der."], 1.75)
    s.notes(313, 284, 92, "Må avklares før det graves", [
        ("Reguleringsplanen for Kalsneset sier at kommunen har lagt offentlig vann og avløp fram til alle hyttene. Kommunen må vise hvor ledningen ligger, hvilket trykk den har, og om annekset kan kobles på.", RED),
        ("Dagens rør på tomta er ikke kjent. De må finnes og kobles fra før riving.", RED),
        ("Søknad om sanitæranlegg sendes av godkjent rørlegger. Kommunen krever situasjonsplan 1:500 og bunnledningsplan (V-11).", RED),
        "Tegnet etter Kristiansand kommunes bestemmelser fra 1. august 2024: minst 0,5 m³ reserve (3.2.8), høyeste stormflo i 2100 c+2,08 og vannlåser over c+2,98 (3.5), stakerør i grunnen minst Ø200 (3.2.5), og høyst 5 m fra tankbunn opp til slamsugebilen (3.7).",
        f"Fra veien (c+{num(float(d.grade(*d.PUMP[1][-1][:2])) - SEA, 1)}) ned til bunnen av tanken (c+{num(d.TANK_LOW - SEA, 1)}) er det {num(float(d.grade(*d.PUMP[1][-1][:2])) - d.TANK_LOW, 1)} m."], 1.75)
    profile(s)
    return s


def profile(s):
    """The sewer from the annex to the tank unrolled: metres along it to the right, heights twice as large."""
    joined = [*ANNEX[1:], *[q for q in MAIN if q[1] < ANNEX[-1][1] - 0.01]]
    first = math.dist(ANNEX[0][:2], ANNEX[1][:2])
    run = [ANNEX[0], *joined]
    marks = way(run)
    total, up = marks[-1], 2.0
    low, high = -2.45, 1.15
    v = s.view(100, (52, 134), (0, high * up), lambda u, z: (d.E0 + 14 + u, d.N0 - 24 + z))
    z_ = lambda z: z * up
    us = np.linspace(0, total, 1000)
    pts = np.array([at(run, u) for u in us])
    x, t, bottom = pts.T
    indoors = d.away(x, t, d.CABIN) == 0
    store = d.away(x, t, d.STORAGE) == 0
    new, now = d.grade(x, t), d.today(x, t)
    under_annex, deck = us < first - 0.05, (d.beside(x, t, d.DECK_RING) == 0) & ~indoors & ~store
    open_ = ~indoors & ~store & ~under_annex
    v.shape([(us[0], z_(low)), *zip(us, z_(np.where(store, d.STORE - 0.2, np.where(indoors, d.PIT, new)))), (us[-1], z_(low))], None, "earth")
    dug = ~store & ~under_annex
    v.shape([*zip(us[dug], z_(bottom[dug] - 0.10)), *zip(us[dug][::-1], z_(np.where(indoors, d.PIT, new))[dug][::-1])], None, "gravel")
    v.line(list(zip(us[dug], z_(bottom[dug] - 0.10))), "digline")
    v.line(list(zip(us[~store], z_(now[~store]))), "old")
    v.box(us[deck].min(), z_(d.DECK - 0.20), us[deck].max(), z_(d.DECK), "thin", "deck")
    v.text(((us[deck].min() + us[deck].max()) / 2, z_(d.DECK - 0.10)), "terrassen", 1.7)
    v.line(list(zip(us[open_], z_(new[open_]))), "new")
    a, b = us[indoors & ~store].min(), us[store].min()
    v.box(a, z_(d.PIT), b, z_(0), "thin", "white")
    v.text(((a + b) / 2, z_(d.PIT / 2)), "gulvet i stua", 1.8)
    v.box(a, z_(d.STRIP_LOW - 0.30), a + 0.37, z_(d.SLAB), "edge", "concrete")
    v.box(b, z_(d.STORE - 0.2), total + 0.75, z_(d.STORE), "edge", "concrete")
    v.box(b, z_(d.STORE), total + 0.75, z_(-0.10), None, "white")
    v.box(b, z_(d.STORE), b + 0.2, z_(d.SLAB), "edge", "concrete")
    wall = b + 0.2 + (T1 - d.STORE_WALL - d.ROOM_OUT[3])
    v.box(wall, z_(d.STORE), wall + d.ROOM_WALL, z_(-0.30), "edge", "concrete")
    v.box(b, z_(-0.10), total + 0.75, z_(d.DECK), "thin", "deck")
    v.box(total - 0.02, z_(d.TANK_LOW), total + 0.75, z_(d.TANK_TOP), "edge", "white")
    v.box(total - 0.02, z_(d.TANK_LOW), total + 0.75, z_(d.TANK_LOW + START), None, "#d9bd96")
    v.box(0, z_(0.30), first - 0.05, z_(0.49), "edge", "roof")
    v.text((first / 2, z_(0.72)), "gulv i annekset", 1.7)
    knots = [q for q in run]
    v.shape([*[(u, z_(q[2])) for u, q in zip(marks, knots)], *[(u, z_(q[2] + 0.11)) for u, q in list(zip(marks, knots))[::-1]]], "edge", "#d9bd96")
    v.text(((b + wall) / 2 + 0.1, z_(-1.75)), "bod", 1.8)
    v.text((total + 0.36, z_(-1.45)), "tank", 1.8)
    v.line([(b + 0.2, z_(SURGE)), (total + 0.75, z_(SURGE))], "pipe")
    v.text((total + 0.95, z_(SURGE)), f"c+{num(d.SURGE_FUTURE)}\nstormflo 2100", 1.6, "l", color=BLUE)
    for (u0, q0), (u1, q1) in zip(zip(marks, knots), list(zip(marks, knots))[1:]):
        if u1 - u0 > 1.5:
            slope = math.degrees(math.atan2((q1[2] - q0[2]) * up, u1 - u0))
            v.text(((u0 + u1) / 2, z_((q0[2] + q1[2]) / 2)), fall(q0, q1), 1.7, angle=slope, shift=(0, -3.4), face="B", color=BROWN, back=True)
    # the band of numbers below it
    names = ["", "A1", "A2", "A3", "A4", "A5", "", "T"]
    y0 = z_(low)
    rows = [("Punkt", lambda k: names[k]), ("Meter fra annekset", lambda k: num(marks[k], 1)), ("Bunn rør, c+", lambda k: num(knots[k][2] - SEA)), ("Ferdig terreng, c+", lambda k: num(float(d.grade(*knots[k][:2])) - SEA) if 0 < k < 5 else "–")]
    for r, (label, _) in enumerate(rows):
        y = y0 - 0.45 * (r + 1)
        v.line([(-3.6, y), (total + 0.75, y)], "faint")
        v.text((-3.5, y + 0.13), label, 1.7, "l", middle=False)
    for k, u in enumerate(marks):
        if names[k] == "" and k > 0:
            continue
        v.line([(u, y0 - 0.45 * len(rows)), (u, z_(knots[k][2]))], "faint")
        for r, (_, value) in enumerate(rows):
            v.text((u, y0 - 0.45 * (r + 1) + 0.13), value(k), 1.7, "l", middle=False, shift=(0.8, 0))
    v.title((-3.6, z_(high)), "Lengdeprofil anneks – tank, lengder 1:100, høyder 1:50", False, shift=(0, 0))


def sleeves():
    """What has to be cast into the concrete: name, what, where, height of the middle of the hole, size of the hole."""
    lane = d.PUMP[1][0][2]
    out = d.PLAN["pipes"]["pump"]["out"]
    a, b, c, e = (crossing(MAIN, 1, T1 - d.STORE_WALL / 2), crossing(MAIN, 1, d.ROOM_OUT[3] - d.ROOM_WALL / 2), next(q for q in d.PUMP[1] if q[0] > d.ROOM[2] - 0.2), crossing(ANNEX, 0, -OUT + 0.218))
    leaves = next(q for q in d.PUMP[1] if q[0] > X1)
    return [("G1", "hovedledning gjennom bakveggen i boden", f"x = {mm(a[0])}", a[2] + 0.055, "Ø160", a),
            ("G2", "hovedledning inn i pumperommet, gasstett", f"x = {mm(b[0])}", b[2] + 0.055, "Ø160", b),
            ("G3", "pumpeledning og vann ut av pumperommet", f"x = {mm(c[0])}", lane, "Ø125", (c[0], d.ROOM_OUT[3] - d.ROOM_WALL / 2)),
            ("G4", "pumpeledning og vann ut av boden", f"t = {mm(leaves[1])}".replace("-", "−"), out, "Ø160", (X1 - d.STORE_WALL / 2, leaves[1])),
            ("G5", "rør fra annekset gjennom fundamentet i vest", f"t = {mm(e[1])}", e[2] + 0.055, "Ø200", e),
            ("G6", "avtrekk fra pumperommet, i østveggen", f"t = {mm(-3.3)}".replace("-", "−"), -0.52, "Ø125", (X1 - d.STORE_WALL / 2, -3.3))]


def under_floor(book):
    s = book.sheet("V-11", "Bunnledninger", "1:50")
    v = s.view(50, (200, 192), (3.62, 0.0))
    p.outer_walls(v, tags=False, tint="soft")
    p.inner_walls(v, doors=True, bearing=("soft", "white"))
    p.furniture(v, {"sink", "basin", "toilet", "shower", "washer", "counter"})
    p.storage_plan(v, "thin", "soft", False, False)
    v.box(d.TANK[1], d.TANK[0], d.TANK[3], d.TANK[2], "edge", "white")
    v.text(((d.TANK[1] + d.TANK[3]) / 2, (d.TANK[0] + d.TANK[2]) / 2 - 0.2), "tank, se V-20", 1.7)
    v.box(d.ROOM_OUT[3], p.PIPE_BOX[0], T1 - d.STORE_WALL - d.STORE_LINING, p.PIPE_BOX[1], "hidden", None)
    v.line([(-WALL, -OUT), (-WALL, OUT)], "hidden")
    for name in ("kitchen", "toilet", "stack", "washer", "basin", "annex", "main"):
        size, run = d.PIPES[name]
        if name == "annex":  # only the part near the cabin
            start = crossing(run, 1, -4.6)
            run = [start, *[q for q in run if q[1] > start[1]]]
        drawn(v, run, size)
    v.line([(t, x) for x, t, _ in d.PUMP[1] if t < 6.5], "press")
    v.text((3.2, d.PUMP[1][-1][0] - 0.24), "pumpeledning PE 50 og vann PE 32 til veien, se V-10", 1.7, color="#7d3aa8", back=True)
    v.text((-2.75, ANNEX[3][0] - 0.26), "fra annekset, se V-10", 1.7, color=BROWN, back=True)
    shaft = d.PIPES["stack"][1][0]
    v.circle((shaft[1], shaft[0]), 0.055, "edge", "white")
    v.backed = True
    v.leader((shaft[1], shaft[0]), (shaft[1] - 1.55, shaft[0] - 0.62), "lufting Ø110 over tak,\nlufter også tanken", 1.7, "l")
    v.leader((KITCHEN[1], KITCHEN[0]), (KITCHEN[1] + 0.5, KITCHEN[0] + 0.55), "kjøkken Ø75, stakeluke i skapet", 1.7, "l")
    w = d.PIPES["washer"][1][0]
    v.leader((w[1], w[0]), (w[1] + 0.45, w[0] - 0.42), "vaskemaskin Ø75", 1.7, "l")
    v.circle((3.0, 0.9), 0.20, "pipe", "white")
    v.line([(3.2, 0.9), (g.SHAFT[1] - 0.12, 0.9), (g.SHAFT[1] - 0.12, g.SHAFT[0])], "pipe")
    v.text((4.6, 0.68), "radonbrønn og Ø110 til sjakta", 1.6, color=BLUE, back=True)
    # numbered points
    order = [("1", "sluk i dusjen", MAIN[0], (0, 3.2)), ("2", "WC Ø110", d.PIPES["toilet"][1][0], (0, 3.4)), ("3", "vask Ø75", d.PIPES["basin"][1][0], (0, -3.6)), ("4", "lufterør og stakepunkt Ø110", shaft, (3.4, 0)), ("5", "vaskemaskin Ø75", w, (3.2, 1.6)),
             ("6", "kjøkken Ø75", KITCHEN, (0, -3.4)), ("7", "knekk, herfra 1:4 ned", MAIN[1], (0, 3.4)), ("8", "bunn av fallet", MAIN[2], (0, -3.6)), ("9", "bend mot veggen", MAIN[3], (3.0, 2.4)), ("10", "grenrør fra annekset", ANNEX[-1], (3.6, 1.6)), ("11", "stakekum Ø200 under terrassen", ANNEX[4], (-1.5, -3.6)), ("12", "innløp i tanken", MAIN[-1], (-3.6, 0.6))]
    rows = [["Nr.", "Hva", "Langs t", "Tvers x", "Bunn rør", "c+"]]
    for name, what, q, shift in order:
        v.circle((q[1], q[0]), 0.045, "edge", "white", 14)
        v.text((q[1], q[0]), name, 1.9, shift=shift, face="B", color=RED, back=True)
        rows.append([name, what, mm(q[1]).replace("-", "−"), mm(q[0]).replace("-", "−"), mm(q[2]).replace("-", "−"), num(q[2] - SEA)])
    for name, _, _, _, _, q in sleeves():
        v.text((q[1], q[0]), name, 1.7, shift={"G1": (-3.6, -2.4), "G2": (0, -4.2), "G3": (-2.6, 2.8), "G4": (3.4, 2.4), "G5": (4.6, -2.6), "G6": (0, 3.2)}[name], face="B", color=BLUE, back=True)
    for q in d.PLAN["rooms"]:
        x, t = q.get("sheet", q["label"])
        v.text((t, x), p.room_name(q["name"]).lower(), 1.8, color=GREY, back=True)
    v.text((-2.9, -1.4), "bod", 2.2, color=GREY)
    v.text((-4.4, 1.9), "pumperom", 1.8, color=GREY)
    s.north(26, 272, math.degrees(math.atan2(float(d.ACROSS[1]), -float(d.TO_SEA[1]))) - 90)
    s.bar(20, 14, 50, 1, 5)
    s.table(16, 86, [9, 50, 16, 16, 18, 13], rows, 1.7, 4.0, align="llrrrr")
    low = s.table(146, 86, [9, 62, 19, 22, 16], [["Hull", "Støpes inn", "Sted", "Midt i hullet", "Hull"], *[[name, what, where, f"{mm(z)} (c+{num(z - SEA)})".replace("-", "−"), size] for name, what, where, z, size, _ in sleeves()]], 1.7, 4.0, align="lllrr")
    s.notes(146, low - 3, 78, None, ["t måles fra innsiden av glassfronten, minus er mot sjøen. x måles fra midten av hytta, pluss er mot øst. Høyder i mm fra ferdig gulv."], 1.7, "")
    s.notes(282, 86, 124, "Merknader", [
        "Rør: PVC-U eller PP SN8 i pukk 8–22, minst 100 mm under og rundt. Fall minst 1:60, fallstrekket 7–8 er 1:4.",
        "Bend høyst 45°. Grenrør 45° med strømmen. Ingen skjøter i fundament.",
        "Rørene ligger under EPS og radonsperre. Hver gjennomføring i radonsperra har mansjett.",
        "Pukken under strekket 7–10 er dyp fylling: komprimeres i lag før røret legges.",
        "Tetthetsprøving før gulvet støpes, og bilder med mål av alle rør."], 1.75)
    return s


def tank_room(book):
    s = book.sheet("V-20", "Pumperom med tank", "1:25")
    a0, b0, a1, b1 = d.ROOM
    k0, h0, k1, h1 = d.TANK
    e = d.ROOM_LINING
    lo, hi = T0 - 0.55, d.ROOM_OUT[3] + 0.55
    bottom, side = 0.80, 4.36
    left = 26 + (hi - lo) * 20
    pump = (k0 + 0.42, (h0 + h1) / 2)
    # ---- plan ----
    v = s.view(25, (left, 209), ((lo + hi) / 2, (bottom + side) / 2))
    v.look(lo, bottom, hi, side)
    v.box(*v.bounds, None, "white")
    v.box(lo, X1, d.YARD[1] - 0.05, d.YARD[0], "thin", "tile")
    v.box(lo, 0, T0, X1, "thin", "tile")
    p.storage_plan(v, steel=False)
    for y in (0.0, 0.14, 0.28):  # the foot of the stone slope
        v.line([(d.YARD[1] + y, X1), (d.YARD[1] + y, side)], "slope")
    v.box(d.ROOM_OUT[3], p.PIPE_BOX[0], hi, p.PIPE_BOX[1], "thin", "white")
    drawn(v, MAIN[-2:], 0.11, False)
    v.circle((pump[1], pump[0]), 0.30, "edge", "white", 40)
    v.circle((pump[1], pump[0]), 0.11, "thin", "steel", 24)
    v.line([(t, x) for x, t, _ in [(*pump, 0), *d.PUMP[1][:5]]], "press")
    v.box(-4.75, a0 + e, -4.25, a0 + e + 0.21, "edge", "steel")
    v.box(b0 + e, 2.62, b0 + e + 0.12, 2.82, "edge", "white")
    v.box(-4.70, 2.05, -4.40, 2.35, "hidden", None)
    for x in (k0 + 0.30, k1 - 0.30):
        v.box(h0 - 0.02, x - 0.03, h1 + 0.02, x + 0.03, "hidden", None)
    v.open("thin")
    for name, ends, look in (("E", ((lo + 0.12, 2.1), (hi - 0.12, 2.1)), (0, 1)), ("F", ((sum(d.ROOM_DOOR) / 2, bottom + 0.10), (sum(d.ROOM_DOOR) / 2, side - 0.12)), (1, 0))):
        for q in ends:
            along = 0.09 if look[1] else 0.0
            v.line([(q[0] - along, q[1] - (0.09 - along)), (q[0] + along, q[1] + (0.09 - along))], "section")
            v.arrow(q, (q[0] + look[0] * 0.16, q[1] + look[1] * 0.16), "steel")
            v.text((q[0] + look[0] * 0.25, q[1] + look[1] * 0.25), name, 2.8, face="B", color=BLUE)
    v.title((lo, side), "Plan", shift=(0, 2))
    v.backed = True
    v.text(((h0 + h1) / 2 - 0.12, k1 - 0.52), f"tank\n{mm(k1 - k0)} x {mm(h1 - h0)}", 1.7)
    v.text((h1 - 0.03, MAIN[-1][0] + 0.02), "innløp Ø110", 1.6, "r")
    v.leader((pump[1] - 0.26, pump[0]), (h0 - 0.12, pump[0] + 0.22), "tett lokk Ø600\nover pumpa", 1.7, "r")
    v.text((-4.5, a0 + e + 0.27), "styreskap", 1.7)
    v.text((b0 + e + 0.16, 2.72), "spylekran", 1.7, "l")
    v.text((-4.36, 2.20), "sump 300 x 300", 1.6, "l")
    v.text((-4.95, 3.95), "plass foran\ndøra", 1.7)
    v.text((d.YARD[1] + 0.95, 3.85), "steinsatt\nskråning opp", 1.7, back=True)
    v.text((hi - 0.28, (p.PIPE_BOX[0] + a0) / 2 - 0.2), "bod", 2.0, face="B", angle=90)
    v.chain([(t, bottom) for t in (T0, b0, h0, h1, b1, d.ROOM_OUT[3])], -5, 1.8, -1)
    v.chain([(lo, x) for x in (d.ROOM_OUT[0], a0, a1, X1)], 5, 1.8)
    v.chain([(t, X1 + 0.02) for t in d.ROOM_DOOR], 6, 1.8)
    # ---- lengthwise, seen towards the east ----
    top, low = 0.12, d.STORE_PIT - 0.05
    w = s.view(25, (left, 68), ((lo + hi) / 2, (top + low) / 2))
    w.look(lo, low, hi, top)
    shell(w, lo, hi, low, lambda u: d.grade(np.full_like(u, 2.1), u))
    w.box(d.ROOM_OUT[3], d.STORE, hi, d.joist_low(-2.4), None, "white")
    w.box(b0, d.STORE, b1, d.joist_low(-4), "thin", "white")
    q, r = d.ROOM_DOOR
    w.box(q, d.SILL, r, d.LINTEL[1], "thin", "clad")
    w.text(((q + r) / 2, -0.62), "dør", 1.7)
    for t in (T0, b1):
        thick = d.STORE_WALL if t == T0 else d.ROOM_WALL
        w.box(t, d.STORE, t + thick, d.LINTEL[1] if t == T0 else d.joist_low(d.STEEL_T) - 0.048, "cut", "concrete")
    w.box(b0, d.STORE, b0 + e, d.LINTEL[1], "thin", "eps")
    w.box(b1 - e, d.STORE, b1, d.joist_low(b1) - 0.02, "thin", "eps")
    roof(w, lo, hi, True)
    w.box(d.STEEL_T - 0.074, d.joist_low(d.STEEL_T) - 0.048, d.STEEL_T + 0.074, d.joist_low(d.STEEL_T), "edge", "timber")
    w.box(T0 + 0.055, d.LINTEL[1], T0 + 0.145, d.LINTEL[0], "cut", "timber")
    tank_cut(w, h0, h1)
    w.box(h0 + 0.14, d.TANK_LOW + 0.05, h0 + 0.50, d.TANK_LOW + 0.52, "edge", "steel")
    w.text((h0 + 0.32, d.TANK_LOW + 0.42), "pumpe", 1.6)
    w.line([(h0 + 0.32, d.TANK_LOW + 0.52), (h0 + 0.32, d.TANK_TOP + 0.10), (hi, d.TANK_TOP + 0.10)], "press")
    a = MAIN[-1]
    w.shape([(a[1], a[2]), (hi, a[2] + (hi - a[1]) / 60), (hi, a[2] + 0.11 + (hi - a[1]) / 60), (a[1], a[2] + 0.11)], "thin", "#d9bd96")
    w.line([(lo, SURGE), (hi, SURGE)], "pipe")
    w.open("thin")
    w.backed = True
    w.title((lo, top), "Snitt E–E, langs, sett mot øst", shift=(0, 2))
    w.text((T0 - 0.27, SURGE), f"c+{num(d.SURGE_FUTURE)}", 1.7, color=BLUE, shift=(0, 2.2), back=True)
    w.level((b0 + 0.62, d.STORE), d.STORE, "", 1.7, sea=SEA)
    for z, name in ((d.TANK_LOW + STOP, "stopp"), (d.TANK_LOW + START, "start"), (d.TANK_LOW + ALARM, "alarm")):
        w.line([(h0 + 0.02, z), (h1 - 0.02, z)], "dim")
        w.text((h1 - 0.04, z), name, 1.5, "r", shift=(0, 1.4), color=BLUE)
    w.dim((h0 - 0.10, d.TANK_LOW), (h0 - 0.10, d.TANK_TOP), 0, None, 1.7, False)
    w.dim((h0 - 0.10, d.TANK_TOP), (h0 - 0.10, d.joist_low(h0)), 0, None, 1.7, False)
    w.dim((b0 + e, d.STORE + 0.30), (h0, d.STORE + 0.30), 0, None, 1.7, False)
    # ---- across, through the door, seen towards the cabin ----
    cut = (q + r) / 2
    x_lo, x_hi = 0.45, 4.95
    u = s.view(25, (296, 110), ((x_lo + x_hi) / 2, (top + low) / 2))
    u.look(x_lo, low, x_hi, top)
    shell(u, x_lo, x_hi, low, lambda x: d.grade(x, np.full_like(x, cut)))
    behind = np.linspace(X1, x_hi, 60)
    u.shape([(X1, d.LAWN), *zip(behind, d.grade(behind, np.full_like(behind, -2.0))), (x_hi, d.LAWN)], "thin", "gravel")
    u.text((4.15, -1.25), "steinsatt skråning bak,\nopp mot trappa til terrassen", 1.7)
    u.box(x_lo, d.STORE, d.ROOM_OUT[0], d.joist_low(cut), None, "white")
    u.box(a0, d.STORE, X1, d.joist_low(cut), None, "white")
    u.line([(a0, d.joist_low(cut) - 0.012), (a1, d.joist_low(cut) - 0.012)], "thin")
    u.box(d.ROOM_OUT[0], d.STORE, a0, d.STORE_TOP - 0.04, "cut", "concrete")
    u.box(a0, d.STORE, a0 + e, d.joist_low(cut) - 0.02, "thin", "eps")
    u.box(a1, d.STORE, X1, d.SILL, "cut", "concrete")
    u.box(X1 - 0.11, d.SILL, X1 - 0.03, d.LINTEL[1], "edge", "clad")
    roof(u, x_lo, 3.40, False)
    tank_cut(u, k0, k1, front=True)
    u.box(k0 + 0.12, d.TANK_TOP, k0 + 0.72, d.TANK_TOP + 0.04, "edge", "steel")
    u.line([(k0 + 0.42, d.TANK_TOP + 0.04), (k0 + 0.42, d.TANK_TOP + 0.10), (2.95, d.TANK_TOP + 0.10)], "press")
    u.box(a0 + e, d.STORE + 1.15, a0 + e + 0.21, d.STORE + 1.75, "edge", "steel")
    u.circle((MAIN[-1][0], d.INLET + 0.055), 0.055, "hidden", None, 20)
    u.line([(x_lo, SURGE), (x_hi, SURGE)], "pipe")
    u.open("thin")
    u.backed = True
    u.title((x_lo, top), "Snitt F–F, gjennom døra, sett mot hytta", shift=(0, 2))
    u.text((x_hi - 0.62, SURGE), f"høyeste stormflo 2100, c+{num(d.SURGE_FUTURE)}", 1.6, color=BLUE, shift=(0, 2.0), back=True)
    u.dim((X1 + 0.16, d.SILL), (X1 + 0.16, d.LINTEL[1]), 0, None, 1.7, False)
    u.leader((a0 + e + 0.1, d.STORE + 1.45), (a0 + 0.55, d.STORE + 1.62), f"styreskap, underkant {above(d.STORE + 1.15)}", 1.7, "l")
    u.text(((k0 + k1) / 2 + 0.1, d.TANK_LOW + 0.36), "tank bak snittet", 1.8)
    u.leader((MAIN[-1][0], d.INLET + 0.055), (MAIN[-1][0] - 0.95, d.INLET + 0.10), f"innløp {above(d.INLET)}", 1.7, "l")
    u.level((X1 + 0.75, d.LAWN), d.LAWN, "", 1.7, sea=SEA)
    u.leader((X1 - 0.1, d.SILL), (X1 + 0.35, d.SILL - 0.32), f"terskel {mm(d.SILL - d.STORE)} over gulvet", 1.7, "l")
    # ---- words ----
    s.notes(190, 284, 216, "Utstyr og krav", [
        f"Tank: sveist PE eller PP, utvendig {mm(k1 - k0)} x {mm(h1 - h0)} x {mm(d.TANK_TOP - d.TANK_LOW)} mm, gasstett, med tett lokk Ø600. Går inn gjennom døra (lysåpning ca. {num(d.ROOM_DOOR[1] - d.ROOM_DOOR[0] - 0.05)} m).",
        f"Volum: {num(d.TANK_M3)} m³ under innløpet, {num(d.TANK_RESERVE)} m³ over startnivået. Kommunen krever minst 0,5 m³ reserve ved strømstans.",
        "Pumpe: nedsenkbar kvernpumpe for avløp fra WC, på løfterør med hurtigkobling. Løftehøyde velges når trykket i kommunens ledning er kjent.",
        "Tilbakeslagsventil, stengeventil og spylestuss på trykkrøret over lokket.",
        f"Nivåer over tankbunnen: stopp {num(STOP)}, start {num(START)}, alarm {num(ALARM)}, innløp {num(d.INLET - d.TANK_LOW)} m.",
        "Styreskap med timeteller, og alarm med batteri, lyd og lys inne i hytta.",
        "Tanken luftes gjennom hovedledningen og lufterøret over taket på hytta.",
        f"Rommet: 50 mm XPS og 12 mm fibersement på vegger, isolert himling, frostvakt, lys og stikk over {above(d.STORE + 1.15, 1)}. Tilluft lavt i døra, avtrekk Ø110 med kullfilter gjennom østveggen (G6).",
        "Spylekran med brutt vannspeil (tilbakestrømningssikring). Gulvet faller til sumpen, som tømmes med lensepumpe til tanken. Ikke sluk til drenet.",
        (f"Oppdrift: {num(d.UPLIFT, 1)} kN når tanken er tom og sjøen står i c+{num(d.SURGE_FUTURE)}. Fire beslag i syrefast stål, 5 kN hver, boltet i bunnplata.", RED),
        ("Ventiler rommet og bruk gassmåler før lokket åpnes. Aldri alene.", RED),
        "Service minst en gang i året. Slamsuging gjennom lokket fra plassen utenfor døra."], 1.95, "1", columns=2, gutter=8)
    s.bar(206, 47, 25, 0.5, 2)
    return s


def shell(v, a, b, low, line):
    """Earth, gravel and the concrete plate under the room; `line` is the finished ground."""
    along = v.middle[0] < 0  # the section along t
    us = np.linspace(a, b, 400)
    out = us < T0 if along else us > X1
    v.shape([(a, low), *zip(us, np.where(out, line(us), d.STORE - 0.2)), (b, low)], None, "earth")
    v.line(list(zip(us[out], line(us[out]))), "new")
    x0, x1 = (T0, b) if along else (a, X1)
    v.box(x0 - (0.02 if along else 0), d.STORE_PIT, x1 + (0 if along else 0.02), d.STORE - 0.25, "thin", "gravel")
    v.box(x0, d.STORE - 0.25, x1, d.STORE - 0.20, "thin", "eps")
    v.box(x0, d.STORE - 0.20, x1, d.STORE, "cut", "concrete")


def roof(v, a, b, along):
    """The joists, the membrane and the deck over the room."""
    if along:
        lie = lambda t: d.joist_low(t)
        v.shape([(d.STORE_FRONT, lie(d.STORE_FRONT)), (b, lie(b)), (b, lie(b) + 0.148), (d.STORE_FRONT, lie(d.STORE_FRONT) + 0.148)], "edge", "timber")
        v.shape([(T0 - 0.02, lie(T0) + 0.148), (b, lie(b) + 0.148), (b, lie(b) + 0.166), (T0 - 0.02, lie(T0) + 0.166)], "thin", "board")
        v.line([(T0 - 0.05, lie(T0) + 0.168), (b, lie(b) + 0.168)], "membrane")
        v.box(T0 - 0.10, d.DECK - 0.028, b, d.DECK, "edge", "deck")
        v.box(d.ROOM[1], lie(d.ROOM[1]) - 0.02, d.ROOM[3], lie(d.ROOM[1]) - 0.008, "thin", "board")
    else:
        z = d.joist_low(sum(d.ROOM_DOOR) / 2)
        v.box(d.ROOM[0], z, d.ROOM[2], z + 0.148, None, "insulation")
        for x in np.arange(X0 + 0.024, X1, 0.3):
            if x > a:
                v.box(x - 0.024, z, x + 0.024, z + 0.148, "thin", "timber")
        v.box(X1 - 0.10, z, X1, z + 0.148, "edge", "timber")
        v.box(a, z + 0.148, X1 + 0.02, z + 0.166, "thin", "board")
        v.line([(a, z + 0.168), (X1 + 0.05, z + 0.168)], "membrane")
        v.box(a, d.DECK - 0.028, b, d.DECK, "edge", "deck")
        v.box(d.ROOM[0], z - 0.012, d.ROOM[2], z, "thin", "board")


def tank_cut(v, a, b, front=False):
    v.shape([(a, d.STORE), (b, d.STORE), (b, d.TANK_LOW), (a, d.TANK_LOW)], "thin", "gravel")
    v.box(a, d.TANK_LOW, b, d.TANK_TOP, "edge", "soft" if front else "white")
    if not front:
        w = d.TANK_WALL
        v.box(a + w, d.TANK_LOW + w, b - w, d.TANK_TOP - w, "thin", "white")
        v.box(a + w, d.TANK_LOW + w, b - w, d.TANK_LOW + d.TANK_START, None, "#e6d6bd")
        v.box((a + b) / 2 - 0.30, d.TANK_TOP, (a + b) / 2 + 0.30, d.TANK_TOP + 0.04, "edge", "steel")
    for x in (a, b):
        s = 1 if x == a else -1
        v.line([(x - s * 0.04, d.STORE + 0.01), (x - s * 0.004, d.STORE + 0.01), (x - s * 0.004, d.TANK_TOP + 0.004)], "steel")
