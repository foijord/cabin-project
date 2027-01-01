"""The sheets for the ground: site, digging, foundations, sections, drains."""
import math

import numpy as np
from contourpy import contour_generator
from shapely.geometry import LineString, Point, Polygon

import design as d
import parts as p
from parts import above as sea_height
from sheet import BLUE, GREY, RED, height, mm, num

SEA = d.SEA_LEVEL
utm = lambda x, y: (d.E0 + x, d.N0 + y)
W = lambda pts: [tuple(float(q) for q in d.world(*c)) for c in pts]  # cabin axes to metres east and north
UP = math.degrees(math.atan2(d.ACROSS[1], d.ACROSS[0]))  # the direction of x on a map with north up
above = lambda z: z - SEA

XS, YS = np.arange(-32, 24, 0.25), np.arange(-20, 36, 0.25)
GX, GY = np.meshgrid(XS, YS)
AX, AT = d.own(GX, GY)
OLD, NEW, DUG = above(d.today(AX, AT)), above(d.grade(AX, AT)), above(d.pit(AX, AT))
FXS, FYS = np.arange(-14, 12, 0.08), np.arange(-14, 18, 0.08)
FX, FT = d.own(*np.meshgrid(FXS, FYS))
F_OLD, F_NEW, F_DUG = above(d.today(FX, FT)), above(d.grade(FX, FT)), above(d.pit(FX, FT))

CABIN = [(-d.OUT, -d.WALL), (d.OUT, -d.WALL), (d.OUT, d.LONG + d.WALL), (-d.OUT, d.LONG + d.WALL)]
x0, t0, x1, t1 = d.STORAGE
STORE = [(x0, t0), (x1, t0), (x1, t1), (x0, t1)]
ROOF = [(-d.OUT - d.OVER_SIDE, -d.WALL - d.OVER_FRONT), (d.OUT + d.OVER_SIDE, -d.WALL - d.OVER_FRONT), (d.OUT + d.OVER_SIDE, d.LONG + d.WALL + d.OVER_BACK), (-d.OUT - d.OVER_SIDE, d.LONG + d.WALL + d.OVER_BACK)]
FACTS = d.facts()
PAVED = [[(a, max(b, max(q[1] for q in d.DECK_RING)) if a < 0 else b), (c, max(b, max(q[1] for q in d.DECK_RING)) if a < 0 else b), (c, e), (a, e)] for a, b, c, e in d.PLAN["paving"]]
P = d.P


def strip(a, b, wide):
    q = LineString([P[a][:2], P[b][:2]]).buffer(wide / 2, cap_style=2)
    return q


def buildings():
    """Outlines on the plot from the photo model, in metres east and north."""
    from shapely.ops import unary_union

    today = unary_union([strip("MN", "MS", 6.95), strip("WRW", "WRE", 4.33), strip("PN", "PS", 5.0)]).buffer(0.02)
    b = [P[k][:2] for k in ("BBN", "BBE", "BBW")]
    boat = Polygon([b[0], b[1], b[1] + b[2] - b[0], b[2]])
    a, n = P["AEA"][:2], P["ANE"][:2]
    e = n - a
    u = np.array([-e[1], e[0]]) / np.linalg.norm(e)
    if u @ (np.array([-21.32, 14.36]) - a) < 0:
        u = -u
    annex = Polygon([a + e, a - e, a - e + u * 7.75, a + e + u * 7.75])
    return today, boat, annex


TODAY, BOAT, ANNEX = buildings()


def contours(v, z, step, pen, bold=None, label=None, inside=None, low=0.01, high=9):
    g = contour_generator(FXS, FYS, z) if z.shape == F_OLD.shape else contour_generator(XS, YS, z)
    marks = []
    for level in np.arange(math.ceil(low / step) * step, high, step):
        strong = bold and abs(level / bold - round(level / bold)) < 1e-6
        for c in g.lines(level):
            if len(c) < 6:
                continue
            line = LineString(c).simplify(0.03)
            if inside is not None:
                line = line.intersection(inside)
            for part in getattr(line, "geoms", [line]):
                if part.geom_type != "LineString" or part.length < 0.8:
                    continue
                v.line(part.coords, bold and strong and pen + "5" or pen)
                if label and strong and part.length > label:
                    marks.append((part, level))
    return marks


def label_contours(v, marks, color, size=1.6, avoid=()):
    placed = []
    for part, level in marks:
        for s in (0.5, 0.3, 0.7, 0.15, 0.85):
            q = part.interpolate(s, normalized=True)
            u0, v0, u1, v1 = v.bounds
            if not (u0 + 0.8 < q.x < u1 - 0.8 and v0 + 0.8 < q.y < v1 - 0.8):
                continue
            if all(q.distance(o) > 9 / v.k * 1.0 for o in placed) and all(not a.contains(q) for a in avoid):
                r = part.interpolate(min(s * part.length + 0.2, part.length))
                angle = math.degrees(math.atan2(r.y - q.y, r.x - q.x))
                angle = angle - 180 if angle > 90 else angle + 180 if angle < -90 else angle
                v.text((q.x, q.y), f"{level:.1f}".replace(".", ",").replace(",0", ""), size, angle=angle, color=color, back=True)
                placed.append(q)
                break


def grid_crosses(v, inside, step=10):
    e0, n0 = math.ceil((d.E0 + inside[0]) / step) * step, math.ceil((d.N0 + inside[1]) / step) * step
    e = e0
    while e < d.E0 + inside[2]:
        n = n0
        while n < d.N0 + inside[3]:
            x, y = e - d.E0, n - d.N0
            v.line([(x - 0.4, y), (x + 0.4, y)], "faint")
            v.line([(x, y - 0.4), (x, y + 0.4)], "faint")
            n += step
        e += step


def base_map(v, frame, sea=True, neighbours=True):
    """Sea, road, plot and the buildings that stay."""
    fx0, fy0, fx1, fy1 = frame
    if sea:
        v.box(fx0, fy0, fx1, fy1, None, "sea")
        g = contour_generator(XS, YS, OLD)
        for ring in g.lines(0.0):
            pass
        filled = contour_generator(XS, YS, OLD, fill_type="OuterOffset").filled(0.0, 50)
        for pts, offs in zip(*filled):
            rings = [pts[a:b] for a, b in zip(offs[:-1], offs[1:])]
            v.shape(rings[0], None, "#f6f4ee", True)
        v.shape(d.PARCEL, None, "#fbfaf3")
        for ring in g.lines(0.0):
            v.line(ring, "faint")
    v.shape(LineString(d.site["road"]).buffer(1.65).union(LineString(d.site["road_south"]).buffer(1.65)).buffer(1.5).buffer(-1.5).exterior.coords[:-1], "faint", "soft")


G = {}
TERRAIN_NOTE = "Terrenget er målt inn." if d.SURVEY else "Terrenget er bare kjent på ±0,1–0,2 m på åpen mark, og dårligere i bratt fjell. Det må måles inn."
WEST_X, EAST_X = ((q[0] + q[2]) / 2 for q in (d.WEST_WALL, d.EAST_WALL))
_bath = next(q["ring"] for q in d.PLAN["rooms"] if q["name"] == "Bathroom")
SHAFT = min(q[0] for q in _bath) + 0.25, (min(q[1] for q in _bath) + max(q[1] for q in _bath)) / 2 + 0.075  # pipes up to the roof, in a corner of the bathroom
_s = np.meshgrid(np.linspace(x0 - 0.6, x1 + 0.6, 30), np.linspace(t0 - 0.6, t1 + 0.6, 20))
STORE_DEEP = float(np.max(d.today(*_s) - d.STORE_PIT))
_deep = np.where((FX > -7) & (FT > 4), F_OLD - F_DUG, 0)
DEEPEST = float(np.max(_deep))
ratio = lambda rise: "1:" + num(1 / rise, 1).removesuffix(",0")
BANK_LINES = d.bank_lines(0.05)


def slope_marks(v, gap=0.45):
    """The usual sign for a slope: strokes down from its top, every other one short."""
    last, k = None, 0
    for foot, top, *_ in BANK_LINES:
        if math.dist(foot, top) > 0.25 and (last is None or math.dist(top, last) >= gap):
            a, b = np.array(top), np.array(foot)
            v.line(W([a, a + (b - a) * (1 if k % 2 == 0 else 0.5)]), "slope")
            last, k = top, k + 1
    v.line(W([top for _, top, *_ in BANK_LINES]), "slope")


def situation(book):
    s = book.sheet("G-10", "Situasjonsplan", "1:200", units="m")
    v = s.view(200, (121.5, 146), (-4.5, 7.5), utm)
    v.look(-26.4, -18.6, 17.4, 34.0)
    base_map(v, v.bounds)
    marks = contours(v, NEW, 0.5, "contour", 1.0, label=3.0, low=0.5)
    today, boat, annex = TODAY, BOAT, ANNEX
    for part in getattr(today, "geoms", [today]):
        v.shape(part.exterior.coords[:-1], "gone", None)
    v.shape(boat.exterior.coords[:-1], "edge", "#e7c9c9")
    v.shape(annex.exterior.coords[:-1], "edge", "roof")
    x0, t0, x1, t1 = d.PLACE_BOX
    v.shape(W(d.PLACE_DECK), "thin", "deck")
    a, b, c, e = d.CLIMB_BOX
    v.shape(W([(a, b), (c, b), (c, e), (a, e)]), "thin", "white")
    v.shape(W([(x0, t0), (x1, t0), (x1, t1), (x0, t1)]), "edge", "#c9d3dc")
    for ring in PAVED:
        v.shape(W(ring), "thin", "tile")
    v.shape(W(d.DECK_RING), "edge", "deck")
    v.shape(W(ROOF), "hidden", None)
    v.shape(W(CABIN), "cut", "#c9d3dc")
    v.shape(W(STORE), "hidden", None)
    slope_marks(v, 0.7)
    v.shape(d.PARCEL, "limit", None)
    v.line(d.LINE, "line")
    v.open("thin")
    label_contours(v, [m for m in marks if v.bounds[0] + 2 < m[0].interpolate(0.5, True).x < v.bounds[2] - 2 and v.bounds[1] + 2 < m[0].interpolate(0.5, True).y < v.bounds[3] - 2], "#7a5c2f", avoid=[Polygon(W(CABIN)), Polygon(W(d.DECK_RING)), annex.buffer(1), boat.buffer(1.5)])
    v.text(W([(0.6, 6.5)])[0], f"NY HYTTE\nBYA vegger {num(d.AREA['outside'], 1)} m²\ngulv {sea_height(0)}\nmøne {sea_height(d.RIDGE)}", 1.9, face="B", back=True)
    v.text(W([(-1.9, -2.9)])[0], f"bod under terrasse\ngulv {sea_height(d.STORE)}", 1.6, back=True)
    c = boat.centroid
    v.text((c.x, c.y), "Naust\nbeholdes", 1.7, back=False)
    c = annex.centroid
    v.text((c.x - 0.3, c.y), "Anneks\nbeholdes", 1.7)
    v.text(W([((x0 + x1) / 2, (t0 + t1) / 2)])[0], f"uteplass med tak\n{num((x1 - x0) * (t1 - t0), 1)} m²", 1.5)
    v.text((-20.5, 29.5), "SJØ", 3.0, color=BLUE, face="B")
    v.text((-16.5, -9.6), "Privat vei", 2.0, angle=-28, color=GREY)
    v.text((14.6, 2.0), "Nabo", 2.2, color=GREY, back=True)
    v.text((-22.0, 1.4), "Byggegrense i plan 201108", 1.7, color="#c2157a", angle=61, back=True)
    parcel = Polygon(d.PARCEL).exterior
    for corner in ((-d.OUT, d.LONG + d.WALL), (d.OUT, d.LONG + d.WALL), (d.OUT, -d.WALL)):
        a = Point(*d.world(*corner))
        b = parcel.interpolate(parcel.project(a))
        v.dim((a.x, a.y), (b.x, b.y), 0, f"{a.distance(b):.2f}".replace(".", ",") + " m", 1.8, False)
    a, line = Polygon(W(STORE)), LineString(d.LINE)
    from shapely.ops import nearest_points

    u, w = nearest_points(a, line)
    v.dim((u.x, u.y), (w.x, w.y), 0, f"{u.distance(w):.2f}".replace(".", ",") + " m", 1.8, False)
    u, w = nearest_points(a, boat)
    v.dim((u.x, u.y), (w.x, w.y), 0, f"{u.distance(w):.2f}".replace(".", ",") + " m", 1.8, False, -1)
    grid_crosses(v, v.bounds)
    s.north(222, 264, 0)
    s.bar(20, 22, 200, 5, 4)
    s.write(20, 16.5, "Kryss for hver 10 m i EUREF89 UTM sone 32", 1.6, color=GREY)
    top = s.legend(246, 284, [("limit", "Eiendomsgrense 437/109 (fra kartet, ikke innmålt)"), ("line", "Byggegrense mot sjø, plan 201108 (lest av kart)"), ("gone", "Bygning som rives"), ("hidden", "Takutstikk og bod under terrasse"), ("contour", "Ferdig terreng, 0,5 m mellom kurvene (NN2000)"), ("slope", f"Ny skråning, {ratio(d.BANK['rise'])} (strekene går ned fra toppen)")])
    g0, g1 = d.mean_grade(False), d.mean_grade(True)
    rows = [["Kontroll mot plan 201108", "Krav", "Tegnet"],
            ["Mønehøyde over snitt terreng, bare hytta", "5,0 m", f"{height(d.RIDGE - g0, False)} m"],
            ["Mønehøyde når boden regnes med", "5,0 m", f"{height(d.RIDGE - g1, False)} m"],
            ["Gesimshøyde, bare hytta", "3,5 m", f"{height(d.EAVE - g0, False)} m"],
            ["Gesimshøyde når boden regnes med", "3,5 m", f"{height(d.EAVE - g1, False)} m"],
            ["Takvinkel", "22–36°", f"{d.PLAN['pitch']}°"],
            ["Avstand bod – byggegrense", "over 0", f"{num(FACTS['storage to building line'])} m"],
            ["Hyttas bruksareal (BRA) i hovedplan", "ca. 75 m²*", f"{num(d.AREA['inside'], 1)} m²"]]
    low = s.table(246, top - 4, [98, 24, 24], rows, align="lrr")
    s.notes(246, low - 5, 150, "Merknader", [
        (f"Margin når boden regnes med: {100 * (5.0 - d.RIDGE + g1):.0f} cm på mønet og {100 * (3.5 - d.EAVE + g1):.0f} cm på gesimsen. {TERRAIN_NOTE} Kommunens syn på boden avgjør om hytta må senkes.", RED),
        "* 120 m² til sammen på tomta er arbeidstallet for én hytte. Om planen gir 120 eller 200 m² må kommunen svare på.",
        "Snitt terreng er regnet langs ytterveggene etter ferdig planering: " + f"c+{height(above(g0), False)} for hytta alene, c+{height(above(g1), False)} med boden.",
        "Naust, anneks og badestampterrasse er vist fra dronebilder og kan ligge 10–20 cm feil.",
        "DXF-fila til denne tegningen ligger i EUREF89 UTM 32 og kan legges rett på kartet. Planen krever situasjonsplan i 1:500 med byggesøknaden."], 1.8)
    return s


def digging(book):
    s = book.sheet("G-20", "Riving og graveplan", "1:100", units="m")
    v = s.view(100, (121.5, 152), (-1.6, 1.0), utm)
    v.look(-12.5, -12.6, 9.3, 14.2)
    base_map(v, v.bounds, sea=False)
    dug = Polygon(max(contour_generator(FXS, FYS, F_OLD - F_DUG).lines(0.04), key=len)).simplify(0.04)
    v.shape(dug.exterior.coords[:-1], "digline", "#f7ecd9")
    marks = contours(v, OLD, 0.5, "contour", 1.0, label=2.0, low=0.5)
    contours(v, F_DUG, 0.5, "dig", None, inside=dug.buffer(-0.05), low=0.5)
    v.shape(TODAY.exterior.coords[:-1], "gone", None)
    v.shape(W(CABIN), "edge", None)
    v.shape(W(STORE), "edge", None)
    slope_marks(v)
    v.shape(BOAT.exterior.coords[:-1], "edge", "#e7c9c9")
    v.shape(ANNEX.exterior.coords[:-1], "edge", "roof")
    v.shape(W(d.PLACE_DECK), "faint", "deck")
    v.shape(d.PARCEL, "limit", None)
    v.line(d.LINE, "line")
    v.open("thin")
    label_contours(v, marks, "#7a5c2f", avoid=[Polygon(W(CABIN)).buffer(0.6), Polygon(W(STORE)).buffer(0.4), TODAY, ANNEX.buffer(1), BOAT.buffer(1)])
    pit_level = lambda x, t: v.spot(W([(x, t)])[0], f"c+{height(above(float(d.pit(x, t))), False)}", 1.8, RED)
    for x, t in ((-1.2, 2.6), (1.2, 6.3), (-1.6, 10.8), (3.18, 3.8), (-3.18, 8.4), (-1.6, -4.2), (4.4, 6.0), d.PIPES["annex"][1][2][:2]):
        pit_level(x, t)
    v.text(W([(0, 4.0)])[0], f"HYTTE\ntraubunn {sea_height(d.PIT)}\ngrøft under vegg {sea_height(d.STRIP_LOW - 0.15)}", 2.0, face="B", color=RED, back=True)
    v.text(W([(-1.3, -2.8)])[0], f"BOD traubunn {sea_height(d.STORE_PIT)}", 1.9, face="B", color=RED, back=True)
    c = BOAT.centroid
    v.text((c.x, c.y), "Naust\nbeholdes", 1.9)
    v.text((-7.0, -2.3), "Dagens hytte rives", 1.9, color=RED, angle=24.8, back=True)
    ends = {"A": (W([(d.CUTS["A"], -8.0)])[0], W([(d.CUTS["A"], d.LONG + 3.1)])[0]), "B": (W([(-6.4, d.CUTS["B"])])[0], W([(5.6, d.CUTS["B"])])[0])}
    for name, (a, b) in ends.items():
        v.cutmark(a, b, name, tuple(d.ACROSS) if name == "A" else tuple(d.TO_SEA))
    s.north(224, 60, 0)
    s.bar(20, 16.5, 100, 1, 5)
    out = (d.away(FX, FT, d.CABIN) > 0) & (d.away(FX, FT, d.STORAGE) > 0)
    V = {"dig": FACTS["dug m3"], "back": float(np.sum(np.maximum(F_NEW - F_DUG, 0)[out])) * 0.0064, "under": FACTS["refill under the floor m3"]}
    top = s.legend(243, 284, [("digline", "Ytterkant graving, med side 1:1 (5:1 i fjellet i vest, også ved badestampen, og nær grensa)"), ("dig", "Gravebunn og skråning, også rørgrøftene til annekset og veien, 0,5 m mellom kurvene"), ("contour", f"Dagens terreng ({d.GROUND}), 0,5 m mellom kurvene (NN2000)"), ("gone", "Bygning som rives"), ("slope", "Ferdig skråning")])
    rows = [["Masser (teoretisk, i fast mål)", "m³"], ["Graving i alt", f"{V['dig']:.0f}"], ["Tilbakefylling rundt hytta og boden", f"{V['back']:.0f}"], *([["Tilbakefylling under stua, komprimert pukk", f"{V['under']:.0f}"]] if V["under"] > 1 else []), ["Overskudd om gravemassen kan brukes som fyll rundt bygget", f"{V['dig'] - V['back']:.0f}"]]
    low = s.table(243, top - 3, [116, 24], rows, align="lr")
    low = s.notes(243, low - 5, 160, "Rekkefølge", [
        "Landmåler setter ut eiendomsgrensa mot veien, hyttehjørnene og boden, og måler dagens terreng.",
        "Kartlegg farlig avfall i dagens hytte, koble fra strøm og vann, riv, og kjør bort med sortering.",
        "Prøvegrop ved hvert hjørne og ved boden: dybde til fjell, jordart, vannstand. Resultatet går til konstruktøren før det graves mer.",
        f"Grav boden ({sea_height(d.STORE_PIT)}) først og støp den. " + (f"Gropa går {num(d.UNDERCUT, 1)} m inn under stua. Den fylles med pukk i lag på høyst 200 mm, komprimert, før ringmur og gulv støpes." if d.JOINED else "Fyll tilbake inntil den før hytta graves mot sjøen. Hyttas fundament må ikke undergraves."),
        *(["Bakveggen i boden holdes av jorda bak. Den stives av under fyllingen, og det brukes bare lett utstyr nærmere enn 1 m."] if d.JOINED else []),
        "Grav grøfta til annekset og til veien (V-10) samtidig, så det ikke graves ved ferdige vegger.",
        "Grav skråningen mot veien ovenfra og ned i felt på høyst 3 m, og sikre hvert felt før det neste åpnes."], 1.8, mark="1")
    s.notes(243, low - 2, 160, "Stopp og spør", [
        (f"Skråningen mot veien stiger {ratio(d.BANK['rise'])}, og {ratio(d.BANK['steepest'])} ved bakhjørnet, der den slutter {num(FACTS['bank to boundary'], 1)} m fra eiendomsgrensa. Så bratt står bare fjell eller fast grunn med stein utenpå. Løs jord trenger ca. 1:1,5. Da må hytta {num(FACTS['move for a slope of 1:1.5'], 1)} m nærmere sjøen, og byggegrensa gir plass til {num(min(FACTS['deck to building line'], FACTS['storage to building line']), 1)} m. Prøvegropa her avgjør.", RED),
        ("Støttemur er ikke et alternativ her: kommuneplanen (§ 14) tillater høyst 1,5 m.", RED),
        (f"Gravingen er opptil {height(DEEPEST, False)[:-1]} m dyp. Ingen graving mot veien før grensa er påvist.", RED),
        *([] if d.SURVEY else [("Terrenget er fra flybilder i 2026 der bakken er synlig, og ellers fra 2013. Mengdene må regnes på nytt etter innmåling.", RED)]),
        ("Sprenging så nær naboen, nausten og veien krever egen plan og tilstandskontroll av nabobygg.", RED)], 1.8)
    G.update(V)
    return s


def foundations(book):
    s = book.sheet("G-30", "Fundamentplan med utsetting", "1:50", units="m", shown="mm (DXF i m)")
    place = lambda t, x: utm(*d.world(x, t))
    v = s.view(50, (214, 203), (d.LONG / 2 - 1.8, 0.0), place)
    ring = lambda e: [(-d.WALL + e, -d.OUT + e), (d.LONG + d.WALL - e, -d.OUT + e), (d.LONG + d.WALL - e, d.OUT - e), (-d.WALL + e, d.OUT - e)]

    def frame(a, b, pen, fill):
        """What lies between a and b metres in from the outside of the walls, except where the storage takes its place."""
        shape = Polygon(ring(a), [ring(b)]).difference(Polygon([(t0, x0), (t1, x0), (t1, x1), (t0, x1)]))
        for part in getattr(shape, "geoms", [shape]):
            v.shape(part.exterior.coords[:-1], pen, fill, True, [q.coords[:-1] for q in part.interiors])

    frame(-0.032, 0.468, "hidden", "soft")
    frame(0.068, 0.118, "thin", "eps")
    frame(0.118, 0.318, "cut", "concrete")
    frame(0.318, 0.368, "thin", "eps")
    for t, x, a, b, name in (*([] if d.JOINED else [(-0.13, 0.0, 0.8, 0.8, "F1")]), (d.POST_T, WEST_X, 0.6, 0.6, "F2"), (d.POST_T, EAST_X, 0.6, 0.6, "F2")):
        v.box(t - a / 2 if name != "F1" else -0.45, x - b / 2, t + a / 2 if name != "F1" else 0.45, x + b / 2, "hidden", None)
        v.text((t + 0.42 if name != "F1" else 0.62, x + 0.08), name, 2.0, "l", face="B", color=BLUE, back=True)
    for x in (WEST_X, EAST_X):  # thicker slab under the partitions that carry the loft
        v.box(d.POST_T + 0.25, x - 0.25, d.LONG - 0.07, x + 0.25, "hidden", None)
    v.text((9.2, 0.4), "Gulv på grunn 100 mm B30 M60, nett K189\nEPS 250, radonsperre, pukk 200\noverkant betong " + f"{num(d.SLAB, 3)} ({sea_height(d.SLAB)})", 1.9, back=True)
    v.text((8.4, -0.62), "fortykket plate 200 x 500 mm under bærende innervegg", 1.6, back=True)
    # storage
    v.box(t0 - 0.0, x0, t1 + 0.30, x1, "hidden", None if d.JOINED else "soft")
    p.storage_plan(v, doors=False)
    v.text(((d.ROOM[1] + d.ROOM[3]) / 2, (d.ROOM[0] + d.ROOM[2]) / 2), f"Pumperom, vegger {mm(d.ROOM_WALL)} mm\nsamme støp og plate", 1.7, back=True)
    if d.JOINED:
        v.box(-0.20, -0.07, -0.06, 0.07, "edge", "timber")
        v.leader((-0.13, 0.07), (0.62, 0.62), f"P1 ({d.POST_FRONT:.0f} kN) står på bakveggen i boden", 1.8)
    v.text(((t0 + t1) / 2, (x0 + d.ROOM_OUT[0]) / 2), f"Bunnplate 200 mm B35 M45\nØ12 c200 begge veier, OK + UK\noverkant {num(d.STORE, 3)} ({sea_height(d.STORE)})", 1.8, back=True)
    # posts
    for name, x, t in d.NUMBERED:
        size = 0.15
        v.circle((t, x), size, "edge", "concrete", 24)
        v.text((t, x), name, 1.5, shift=(0, 3.6 if x < 3 else -5.2), face="B", color=BLUE, back=True)
    # radon well and pipes
    v.circle((3.0, 0.9), 0.20, "pipe", "white")
    v.line([(3.2, 0.9), (SHAFT[1], 0.9), (SHAFT[1], SHAFT[0])], "pipe")
    v.leader((3.0, 1.1), (3.6, 1.85), "Radonbrønn i pukken, Ø110 til sjakt på badet", 1.8)
    # measures
    T = [-d.WALL + 0.068, d.LONG + d.WALL - 0.068]
    X = [-d.OUT + 0.068, d.OUT - 0.068]
    v.dim((T[0], X[1]), (T[1], X[1]), 9, None, 2.1)
    v.dim((T[1], X[0]), (T[1], X[1]), -9, None, 2.1)
    v.dim((t0, x0), (t0, x1), 7, None, 2.1)
    if d.JOINED:
        v.dim((t0, x1), (t1, x1), 6, None, 2.1)
        v.dim((T[0], x0), (t1, x0), -6, None, 1.9)
    else:
        v.dim((t0, x1), (t1, x1), 6, None, 2.1)
        v.dim((t1, x1), (T[0], x1), 6, None, 1.9)
    v.chain([(t0, x) for x in (x0, *[q for door in d.STORE_DOORS for q in door], d.ROOM_OUT[0], x1)], 2.6, 1.6)
    v.chain([(t, x1) for t in (t0, *d.ROOM_DOOR, d.ROOM_OUT[3])], 2.6, 1.6)
    corners = [("H1", X[0], T[0]), ("H2", X[1], T[0]), ("H3", X[1], T[1]), ("H4", X[0], T[1]), ("B1", x0, t0), ("B2", x1, t0), ("B3", x1, t1), ("B4", x0, t1)]
    for name, x, t in corners:
        v.circle((t, x), 0.05, "edge", RED, 12)
        for a, b in ((0.14, 0), (0, 0.14)):  # a cross with a corner in the point itself, to snap to in the CAD file
            v.line([(t - a, x - b), (t, x), (t + a, x + b)], "thin")
        dx = {"H1": (-4.6, -2.2), "H2": (-4, 2.6), "H3": (4, 2.5), "H4": (4, -4.4), "B1": (-4.5, -4), "B2": (-4.5, 3), "B3": (3.5, 2.6), "B4": (3.5, -4)}[name]
        v.text((t, x), name, 2.1, shift=dx, face="B", color=RED, back=True)
    s.north(150, 30, math.degrees(math.atan2(*[float(q) for q in (d.ACROSS[1], -d.TO_SEA[1])])) - 90)
    s.bar(20, 14, 50, 1, 4)
    rows = [["Punkt", "Øst", "Nord", "Høyde NN2000"]]
    levels = {"H": f"ok ringmur {num(above(d.SLAB))}", "B": f"ok plate {num(above(d.STORE))}"}
    for name, x, t in corners:
        e, n = utm(*d.world(x, t))
        rows.append([name, f"{e:.3f}".replace(".", ","), f"{n:.3f}".replace(".", ","), levels[name[0]]])
    s.table(16, 77, [13, 26, 28, 30], rows, 1.7, 3.9, align="lrrl")
    rows = [["Stolpe", "Øst", "Nord", "OK fundament"]]
    for name, x, t in d.NUMBERED:
        e, n = utm(*d.world(x, t))
        rows.append([name, f"{e:.2f}".replace(".", ","), f"{n:.2f}".replace(".", ","), f"c+{height(above(float(d.grade(x, t))) + 0.05, False)}"])
    s.table(117, 77, [14, 24, 25, 24], rows, 1.7, 3.9, align="lrrl")
    s.notes(216, 88, 194, "Fundamenter", [
        "Mål går til utside betong for boden, og til utside av isolasjonen i ringmuren (H1–H4) for hytta. Utside kledning ligger 68 mm lenger ut.",
        f"Ringmur 200 mm på stripefundament 500 x 200, underkant {num(d.STRIP_LOW, 3)} ({sea_height(d.STRIP_LOW)}), på fjell eller komprimert pukk. 4 Ø12 langs i fundamentet, 2+2 Ø12 i ringmuren, bøyler Ø10 c300.",
        ("Bakveggen i boden er også ringmur for hytta og går opp til " + f"{num(d.SLAB, 3)}. Fram til {num(d.UNDERCUT, 1)} m fra boden står stripefundamentet på tilbakefylt pukk: ringmuren armeres der med 2 Ø16 oppe og nede, og støpes sammen med bodveggen." if d.JOINED else f"F1 800 x 900 x 300 under glassfronten ({d.POST_FRONT:.0f} kN).") + f" F2 600 x 600 x 300 under stolpene ved gangen (inntil {d.COLUMNS[2][2]:.0f} kN).",
        "S1/S2: borede stag i fjell eller rør Ø300 til frostfri dybde (1,1 m, antatt), stolpesko i varmforsinket stål.",
        "Hull for rør som støpes inn: se V-11. Stripefundamentet i vestveggen senkes 0,3 m den første meteren bak boden, der røret fra annekset går igjennom.",
        f"Antatt bæreevne 150 kPa. Største beregnede trykk under stripene er ca. {d.STRIP_LOAD / 0.5:.0f} kPa."], 1.7)
    return s


def ground_sections(book):
    s = book.sheet("G-40", "Snitt i grunnen", "1:100 / 1:50", units="mm")
    v = s.view(100, (148, 226), (3.6, 0.0))
    v.look(-9.0, -4.0, d.LONG + 4.1, 5.2)
    p.section_long(v, -4.0)
    v.open("thin")
    v.title((-9.0, 5.2), "Snitt A–A, langs midten av hytta", shift=(0, 2.4))
    v.level((8.8, 0), 0.0, "ferdig gulv", 1.8, sea=SEA)
    v.level((-4.9, d.STORE), d.STORE, "", 1.5, sea=SEA)
    v.level((-7.9, float(d.grade(0.05, -7.9))), float(d.grade(0.05, -7.9)), "plen", 1.7, sea=SEA)
    back = d.LONG + 0.9
    v.level((back, float(d.grade(0.05, back))), float(d.grade(0.05, back)), "", 1.7, sea=SEA)
    for z, name in ((0.87, "20-års stormflo i dag: c+0,87"), (d.SURGE_FUTURE, f"høyeste stormflo 2100: c+{num(d.SURGE_FUTURE)}")):
        v.line([(-9.0, z + SEA), (-5.4, z + SEA)], "pipe")
        v.text((-9.0, z + SEA), name, 1.5, "l", color=BLUE, shift=(-1 + 2, 2.0), back=True)
    w = s.view(50, (140, 98), (-1.8, 0.6))
    w.look(-8.2, -2.0, 4.6, 3.2)
    p.section_across(w, d.CUTS["B"], -2.0)
    w.open("thin")
    w.title((-8.2, 3.2), f"Snitt B–B, {num(d.CUTS['B'], 1)} m fra glassfronten, sett mot sjøen", shift=(0, 2.4))
    w.level((0.6, 0), 0.0, "", 1.8, sea=SEA)
    w.level((0.9, d.PIT), d.PIT, "traubunn", 1.8, sea=SEA, under=True)
    foot, top, low_z, high_z = min(BANK_LINES, key=lambda q: abs(q[0][1] - d.CUTS["B"]) + 9 * (q[0][0] > -d.OUT))
    w.dim((foot[0], -0.75), (-d.OUT, -0.75), 0, None, 1.8, False)
    w.dim((top[0], -0.75), (foot[0], -0.75), 0, None, 1.8, False)
    w.text(((foot[0] + top[0]) / 2, (low_z + high_z) / 2), f"skråning {ratio(d.BANK['rise'])}", 2.0, angle=-math.degrees(math.atan2(high_z - low_z, foot[0] - top[0])), shift=(1.4, 1.4), face="B")
    w.text((4.05, 1.2), "dagens\nterreng", 1.6, color="#9a7b4f")
    low = s.legend(276, 272, [("old", f"Dagens terreng ({d.GROUND})"), ("new", "Ferdig terreng"), ("digline", "Gravebunn"), ("earth", "Urørt grunn, jord eller fjell"), ("gravel", "Drenerende tilbakefylling og pukk"), ("concrete", "Betong"), ("eps", "Trykkfast isolasjon, EPS / XPS"), ("membrane", "Radonsperre, membran")])
    low = s.notes(276, low - 3, 132, "Oppbygging nedenfra", [
        "Fiberduk på avrettet bunn. Pukk 200 mm, komprimert i to lag, med radonbrønn.",
        "125 mm EPS S150, radonsperre, 125 mm EPS S150. Under bærende innervegger EPS S200.",
        "100 mm betong B30 M60 med nett K189." + (" Over den fylte gropa bak boden: nett i over- og underkant." if d.JOINED else ""),
        "Ringmuren isoleres 50 mm utvendig og 50 mm innvendig. Grunnmursplast til 20 mm under terreng.",
        "Markisolasjon XPS 50 x 600 mm rundt hytta, 300 mm under terreng, der fundamentet ikke står på fjell."], 1.8)
    low = s.notes(276, low - 2, 132, "Sikring", [
        ((f"Boden graves inntil {num(STORE_DEEP, 1)} m under dagens terreng, og gropa går {num(d.UNDERCUT, 1)} m inn under stua. Setninger i fyllinga der gir sprekker i gulv og ringmur: komprimer i lag på høyst 200 mm og kontroller hvert lag." if d.JOINED else
          f"Boden graves inntil {num(STORE_DEEP, 1)} m under dagens terreng. Bunnplata ligger {num(-d.WALL + 0.032 - 0.064 - t1 - 0.30, 1)} m foran hyttas fundament, og gropa går {num(d.STRIP_LOW - d.STORE_PIT, 1)} m dypere enn dette. Boden må støpes og fylles inntil før hytta belastes."), RED),
        (f"Bakveggen i boden er regnet som fri støttemur: {d.STEM_MOMENT:.0f} kNm/m. Konstruktøren må kontrollere velting, glidning og sprekkvidde" + (", og lasta fra hytta oppå." if d.JOINED else "."), RED),
        (f"Skråningen er {ratio(d.BANK['rise'])}, inntil {num(FACTS['bank height behind'], 1)} m høy mot veien og {num(FACTS['bank height'], 1)} m mot kollen i vest. Geotekniker må vurdere den med trafikklast. Fjell renskes. Jord dekkes med ordnet stein og plantes til.", RED)], 1.8)
    return s


def drains(book):
    s = book.sheet("G-50", "Drenering og overvann", "1:100", units="m")
    v = s.view(100, (121.5, 152), (-2.6, 2.3), utm)
    v.look(-13.5, -11.3, 8.3, 15.5)
    v.box(*v.bounds, None, "#fbfaf3")
    marks = contours(v, NEW, 0.25, "contour", 1.0, label=2.0, low=0.25)
    v.shape(BOAT.exterior.coords[:-1], "edge", "#e7c9c9")
    v.shape(ANNEX.exterior.coords[:-1], "edge", "roof")
    v.shape(W(d.DECK_RING), "hidden", None)
    v.shape(W(ROOF), "hidden", None)
    v.shape(W(CABIN), "cut", "#e9edf0")
    v.shape(W(STORE), "cut", "soft")
    v.shape(W([(d.ROOM_OUT[0], d.ROOM_OUT[1]), (d.ROOM_OUT[2], d.ROOM_OUT[1]), (d.ROOM_OUT[2], d.ROOM_OUT[3]), (d.ROOM_OUT[0], d.ROOM_OUT[3])]), "thin", None)
    slope_marks(v)
    v.shape(d.PARCEL, "limit", None)
    v.line(d.LINE, "line")
    for name, (_, run) in d.PIPES.items():
        v.line(W([q[:2] for q in run]), "old")
    v.line(W([q[:2] for q in d.PUMP[1]]), "old")
    o, back, top = d.OUT + 0.17, d.LONG + d.WALL + 0.17, -0.97
    west, east, front, behind = x0 - 0.18, x1 + 0.18, t0 - 0.55, t1 + 0.54  # the pipe round the storage, at the level of its floor
    meet, low = (-1.0, front - 2.4, -2.62), -2.42
    corner = low + (behind - front) / 150
    drain = [(-o, back, top), (-o, behind + 1.0, top - (back - behind - 1.0) / 200), (west, behind, top - (back - behind + 0.4) / 200)]
    other = [(-o, back, top), (o, back, top - 2 * o / 200), (o, behind + 0.2, top - (2 * o + back - behind - 0.2) / 200), (east, behind, top - (2 * o + back - behind) / 200)]
    store = [[((west + east) / 2, behind, corner + (east - west) / 300), (x, behind, corner), (x, front, low), meet] for x in (west, east)]
    out = [meet, (0.9, -10.2, -2.71), (0.7, -11.7, -2.77)]
    OUTLET = sea_height(out[-1][2])
    run = lambda pts: sum(math.dist(p[:2], q[:2]) for p, q in zip(pts, pts[1:]))
    G["drain"] = sum(run(q) for q in (drain, other, *store, out))
    for q in (drain, other, *store, out):
        v.line(W([c[:2] for c in q]), "pipe")
    v.arrow(W([out[1][:2]])[0], W([out[2][:2]])[0], "pipe")
    said = lambda z: f"c+{height(above(z), False)}"
    for (x, t, z), text, shift, align in ((drain[0], said(top), (-2.6, 1), "r"), (other[1], said(other[1][2]), (2.2, 0.6), "l"), (drain[2], f"inn {said(drain[2][2])}\nut {said(corner)}", (-5.5, 3.0), "r"), (other[3], f"inn {said(other[3][2])}\nut {said(corner)}", (7.5, 3.0), "l"),
                                          (store[0][2], said(low), (-2.4, -1.5), "r"), (store[1][2], said(low), (2.4, -1.5), "l"), (meet, said(meet[2]), (-2.4, -3.5), "r"), (out[2], said(out[2][2]), (2.5, 0.5), "l")):
        v.circle(W([(x, t)])[0], 0.12, "edge", BLUE, 14)
        v.text(W([(x, t)])[0], text, 1.8, align, color=BLUE, shift=shift, back=True)
    for x, t in ((-o, back), (o, back), (west, behind), (east, behind), (west, front), (east, front)):
        v.box(*(np.array(W([(x, t)])[0]) - 0.18), *(np.array(W([(x, t)])[0]) + 0.18), "edge", None)
    # rain water in pipes of its own, one on each side, so that they do not cross the drains
    r = d.OUT + d.OVER_SIDE
    rain = [(-r, d.LONG), (-r, behind + 1.6), (west - 0.19, behind + 0.5), (west - 0.19, front), (-1.45, front - 2.5), (0.40, -10.25), (0.25, -11.7)], [(r, d.LONG), (r, front), (1.55, -10.1), (1.15, -11.7)]
    G["rain"] = sum(run(q) for q in rain)
    for q in rain:
        v.line(W(q), "rain")
    # the water that runs down the slope
    ditch = [q[0] for q in d.bank_lines(0.3)]
    ditch = [tuple(np.array(q) + 0.12 * np.sign([np.clip(q[0], -d.OUT, d.OUT) - q[0], np.clip(q[1], None, d.LONG + d.WALL) - q[1]])) for q in ditch]  # just inside the foot
    G["ditch"] = run(ditch)
    v.line(W(ditch), "ditch")
    for q, side in ((ditch[0], -1), (ditch[-1], 1)):
        v.line(W([q, (side * r, q[1] - 0.3)]), "rain")
        v.box(*(np.array(W([q])[0]) - 0.18), *(np.array(W([q])[0]) + 0.18), "edge", None)
    v.open("thin")
    label_contours(v, marks, "#7a5c2f", avoid=[Polygon(W(CABIN)), Polygon(W(d.DECK_RING)), ANNEX.buffer(0.6), BOAT.buffer(1)])
    v.text(W([(0, 6.2)])[0], "HYTTE", 2.6, face="B")
    v.text(W([(-1.7, -3.9)])[0], f"BOD\nsluk {sea_height(d.STORE - 0.10)}", 1.9, face="B", back=True)
    v.text(W([((d.ROOM[0] + d.ROOM[2]) / 2, (d.ROOM[1] + d.ROOM[3]) / 2)])[0], "pumpe-\nrom", 1.7, back=True)
    c = BOAT.centroid
    v.text((c.x, c.y), "Naust", 1.9)
    s.north(222, 268, 0)
    s.bar(20, 16.5, 100, 1, 5)
    low = s.legend(243, 284, [("pipe", "Drensrør Ø110 med fall, stake- og spylekum (firkant)"), ("rain", "Takvann og vann fra renna, tett rør Ø110, eget løp på hver side"), ("ditch", "Steinfylt renne ved foten av skråningen"), ("slope", f"Ny skråning, {ratio(d.BANK['rise'])}"), ("old", "Spillvann og pumpeledning, se V-10"), ("contour", "Ferdig terreng, 0,25 m mellom kurvene (NN2000)")])
    low = s.notes(243, low - 4, 160, "Drenering", [
        "Drensrør Ø110 rundt fundamentet, fall minst 1:200, omfylt 200 mm pukk 8–22 og fiberduk. Høydene gjelder bunn innvendig rør.",
        "Røret langs hytta faller ned i det dype røret rundt boden i kummene ved bakhjørnene av boden (inn og ut er skrevet på). Det høyeste punktet bak boden, under stua, spyles fra de samme kummene.",
        "Terrenget faller minst 1:50 fra veggen den første meteren. Renna ved foten av skråningen faller 1:100 fra midt bak hytta mot begge sider, og går gjennom sandfang (firkant) til overvannsrøret.",
        "Takvann skal aldri kobles på drensrøret. Begge deler har utløp i steinfylling ved " + OUTLET + ", med rist og tilbakeslagsventil.",
        "Renne med rist foran portene i boden, og sluk i gulvet med fall 1:100. Pumperommet har ikke sluk til drenet.",
        "Rør med mindre enn 0,3 m overdekning foran boden: SN8, med 50 mm XPS over."], 1.8)
    s.notes(243, low - 2, 160, "Boden og stormflo", [
        (f"Bodgulvet ({sea_height(d.STORE)}) ligger {'over' if above(d.STORE) > 1.03 else 'UNDER'} en 200-års stormflo i dag (c+1,03) og {num(d.SURGE_FUTURE - above(d.STORE), 1)} m {'under' if above(d.STORE) < d.SURGE_FUTURE else 'over'} den høyeste i 2100, som kommunen setter til c+{num(d.SURGE_FUTURE)}. Bygg under c+3 skal tåle stormflo (kommuneplanen § 13). Bruk materialer som tåler vann, og legg alt elektrisk over {sea_height(d.STORE + 0.8, 1)} i boden og over c+{num(d.SURGE_FUTURE + 0.5, 1)} i pumperommet.", RED),
        ("Når sjøen står over " + OUTLET + " kan ikke vannet renne ut med selvfall. Pumpekum for drensvann må vurderes.", RED)], 1.8)
    return s
