"""The sheets for the building: plans, sections, fronts, details, structure, checks and quantities."""
import math

import numpy as np

import design as d
import ground_sheets as g
import parts as p
from parts import above
from sheet import BLUE, GREY, RED, height, mm, num

SEA, OUT, HALF, LONG, WALL = d.SEA_LEVEL, d.OUT, d.HALF, d.LONG, d.WALL
X0, T0, X1, T1 = d.STORAGE
STORE_PART = 25 if T1 - T0 > 3.4 else 20  # the scale of the section through the storage on A-61
FLUE_X, FLUE_T = d.FLUE
WEST_X, EAST_X = ((q[0] + q[2]) / 2 for q in (d.WEST_WALL, d.EAST_WALL))
STAIR, STAIR_ALONG, STAIR_OUT, STEPS, STEP, DROP = d.stair()
SLOPE_TEXT = f"{d.PLAN['pitch']:g}°"
RIDGE_MM, BEAM_MM = mm(d.RIDGE_BEAM[1]), f"{mm(d.RIDGE_BEAM[0])} x {mm(d.RIDGE_BEAM[1])}"
SIZES = {}  # one of each window and door
for _side, _h in d.OPENINGS:
    SIZES.setdefault(_h["code"], (_side, _h))
CODES = sorted(SIZES, key=lambda c: (c[0] == "D", int(c[1:])))
INNER_DOORS = sum(len(q.get("doors", [])) for q in d.PLAN["partitions"])
LOADS = {name: f"{load:.0f}" for name, (_, _, load, _) in zip(("P1", "P2", "P3"), d.COLUMNS)}
JOINT = f"{math.ceil(d.THRUST - 0.05):.0f}"  # kN
NORTH = math.degrees(math.atan2(float(d.ACROSS[1]), -float(d.TO_SEA[1]))) - 90
CONTENTS = [("A-00", "Forside, forutsetninger og avklaringer", "–"), ("G-10", "Situasjonsplan", "1:200"), ("G-20", "Riving og graveplan", "1:100"), ("G-30", "Fundamentplan med utsetting", "1:50"), ("G-40", "Snitt i grunnen", "1:100 / 1:50"),
            ("G-50", "Drenering og overvann", "1:100"), ("V-10", "Spillvann: oversikt og lengdeprofil", "1:200 / 1:100"), ("V-11", "Bunnledninger", "1:50"), ("V-20", "Pumperom med tank", "1:25"), ("A-10", "Plan hovedetasje", "1:50"), ("A-11", "Plan hems", "1:50"), ("A-12", "Plan bod og terrasse", "1:50"), ("A-20", "Snitt A–A", "1:50"), ("A-21", "Snitt C–C og D–D", "1:50"),
            ("A-30", "Fasader", "1:100"), ("A-40", "Takplan", "1:50"), ("A-50", "Vinduer og dører", "1:50"), ("A-60", "Detaljer: fundament, raft og møne", "1:10"), ("A-61", "Detaljer: bod og terrassekant", f"1:{STORE_PART} / 1:10"),
            ("K-10", "Bjelkelag hems og bærende vegger", "1:50"), ("K-20", "Takkonstruksjon", "1:50"), ("K-30", "Terrassebjelker og tak over bod", "1:50"), ("B-10", "Beregninger, foreløpig kontroll", "–"), ("M-10", "Mengder", "–")]


def front(book):
    s = book.sheet("A-00", "Forside, forutsetninger og avklaringer")
    s.write(18, 268, "Ny hytte, Kalsneset 27", 7.0, face="B")
    s.write(18, 259.5, f"Tegninger for grunnarbeid og bygg. {book.info['edition']}.", 2.6, color=GREY)
    rows = [["Nr.", "Tegning", "Målestokk"], *[list(q) for q in CONTENTS]]
    low = s.table(18, 252, [14, 68, 24], rows, 1.9, 4.5)
    g1 = d.mean_grade(True)
    rows = [["Nøkkeltall", ""], ["Utvendig mål", f"{num(2 * OUT)} x {num(LONG + 2 * WALL)} m"], ["Innvendig hovedplan", f"{num(2 * HALF)} x {num(LONG)} m, {num(d.AREA['inside'], 1)} m²"], ["Hems (under 1,90 m, ikke måleverdig)", f"ca. {num(d.AREA['loft'], 0)} m²"], ["Bod under terrasse, innvendig", f"{num(d.AREA['storage'], 1)} m²"], ["Pumperom med tank", f"{num(d.AREA['tank room'], 1)} m², tank {num(d.TANK_M3)} m³"], ["Terrasse", f"{num(p.area(d.DECK_RING), 1)} m²"],
            ["Gulv / terrasse / bodgulv", f"{above(0)} / {above(d.DECK)} / {above(d.STORE)}"], ["Møne / gesims", f"{above(d.RIDGE)} / {above(d.EAVE)}"]]
    s.table(18, low - 6, [62, 44], rows, 1.9, 4.5)
    x = 134
    low = s.notes(x, 270, 268, "Må være avklart før det graves eller bygges", [
        (f"Landmåler: grensene (særlig mot veien), dagens terreng, naust og anneks må måles inn i NN2000. Tegningene bygger på dronebilder (±0,15 m), {d.GROUND_SURE} og eiendomskartet.", RED),
        ("Grunnen: prøvegroper ved alle hjørner og ved boden. Dybde til fjell og jordart er ikke kjent. Alt under gulvet er tegnet på antakelser.", RED),
        ("Konstruktør: laster, fundamenter, glassfront, avstivning, tak og bodvegger må kontrolleres og signeres. B-10 er bare et overslag.", RED),
        (f"Kommunen: 120 eller 200 m² på tomta, om terrassen og boden regnes med, og om annekset kan stå. Når boden regnes med er mønet {num(d.RIDGE - g1)} av 5,0 m og gesimsen {num(d.EAVE - g1)} av 3,5 m.", RED),
        (f"Skråningen bak hytta: {g.ratio(d.BANK['rise'])}, inntil {num(g.FACTS['bank height behind'], 1)} m høy mot veien og {num(g.FACTS['bank height'], 1)} m mot kollen i vest. Ved bakhjørnet slutter den {num(g.FACTS['bank to boundary'], 1)} m fra grensa. Den kan bare stå så bratt i fjell eller fast grunn. Geotekniker må vurdere den før det graves, og kommunen må godta inngrepet i terrenget.", RED),
        ("Vann og avløp: reguleringsplanen sier at kommunen har lagt vann og avløp fram til alle hyttene. Hvor ledningen ligger, trykket i den og om hytta og annekset kan kobles på med pumpe, må kommunen og rørlegger svare på.", RED),
        (f"Stormflo: bodgulvet ({above(d.STORE)}) ligger {'under' if d.STORE - SEA < d.SURGE_FUTURE else 'over'} den høyeste stormfloa i 2100, som kommunen setter til c+{num(d.SURGE_FUTURE)}. Lokket på tanken ligger over ({above(d.TANK_TOP)}). Kommunen må godta løsningen for boden og pumperommet.", RED),
        ("Ansvarlig søker og prosjekterende: tiltaket er søknadspliktig, og ingen har tatt ansvar for disse tegningene ennå.", RED)], 2.2, mark="1", columns=2, gutter=8)
    y = low - 4
    a = s.notes(x, y, 130, "Forutsetninger", [
        "Regler: TEK17 for fritidsbolig med én boenhet, reguleringsplan 201108, felt BFR1.",
        "Energi: over 70 og opp til 150 m² oppvarmet BRA. Minstekrav vegg 0,22, tak 0,18, gulv 0,18, vindu og dør 1,2 W/m²K, lekkasje 1,5 ved 50 Pa.",
        f"Beregnet: vegg {num(d.U['Yttervegg'][0])}, tak {num(d.U['Tak'][0])}, gulv {num(d.U['Gulv på grunn'][0])}.",
        f"Snø på mark {num(d.SNOW_GROUND, 1)} kN/m² (veiledende tabell for Søgne). Kontrolleres mot nasjonalt tillegg i NS-EN 1991-1-3.",
        f"Vind {num(d.WIND, 1)} kN/m² og frostfri dybde 1,1 m er antakelser. Ingen kilde er funnet.",
        "Betong B30 M60 i hytta, B35 M45 XC4/XS1 i boden (sjøluft). Stål B500NC. Trelast C24, limtre GL30c. Skruer og beslag ute i syrefast stål A4.",
        "Alt treverk i bakken eller mot betong: trykkimpregnert, med membran under svill."], 2.2)
    b = s.notes(x + 138, y, 130, book.info["changes title"], book.info["changes"], 2.2)
    s.notes(x, min(a, b) - 4, 268, "Slik leses høydene", ["3D-modellen og tegningene er laget av de samme målene. ±0,000 er ferdig gulv i hytta. c+ er høyde over havet i NN2000. Snitt merket A, B, C og D er vist på planene. Mål på tegningen gjelder foran det som måles på papiret."], 2.2)
    return s


def cuts(v, marks):
    for name, a, b, look in marks:
        v.cutmark(a, b, name, look)


def main_floor(book):
    s = book.sheet("A-10", "Plan hovedetasje", "1:50")
    v = s.view(50, (200, 188), (LONG / 2 - 2.5, 0.0))
    for x0, t0, x1, t1 in d.PLAN["paving"]:  # only the part nearest the cabin
        v.box(t0, max(x0, -OUT - 1.15), t1, min(x1, OUT + 1.15), "thin", "tile")
    p.deck_plan(v, boards=False)
    p.furniture(v)
    p.outer_walls(v)
    p.inner_walls(v)
    lx0, lt0, lx1, lt1 = d.PLAN["ladder"]
    v.box(lt0, lx0, lt1, lx1, "thin", "white")
    for t in np.arange(lt0 + 0.1, lt1, 0.14):
        v.line([(t, lx0), (t, lx1)], "thin")
    v.text((lt0 - 0.30, (lx0 + lx1) / 2), "stige", 1.6)
    v.circle((FLUE_T, FLUE_X), 0.075, "thin")
    v.line([(d.LOFT_T, -HALF), (d.LOFT_T, HALF)], "hidden")
    v.line([(-0.2, 0), (d.POST_T, 0)], "hidden")
    v.text((1.35, 0.2), f"mønedrager {BEAM_MM} over", 1.5, color=GREY)
    for q in d.PLAN["rooms"]:
        x, t = q.get("sheet", q["label"])
        v.text((t, x), f"{p.room_name(q['name'])}\n{num(p.area(q['ring']), 1)} m²", 2.0 if q["name"] != "Corridor" else 1.8, face="B", back=True)
    v.text((-2.6, -1.0), f"Terrasse\n{height(d.DECK)} ({above(d.DECK)})", 2.2, face="B")
    for x0, t0, x1, t1 in d.PLAN["paving"]:
        stops = sorted({t0, t1, *[q for h in p.holes("west" if x0 < 0 else "east") for q in (h["from"], h["to"]) if t0 < q < t1], *([max(q[1] for q in d.DECK_RING)] if x0 < 0 else [])})
        a, b = max([(a, b) for a, b in zip(stops, stops[1:]) if a >= t0 and not any(h["from"] <= (a + b) / 2 <= h["to"] for h in p.holes("west" if x0 < 0 else "east"))], key=lambda q: q[1] - q[0])
        v.text(((a + b) / 2, -OUT - 0.18 if x0 < 0 else OUT + 0.18), f"heller {height(d.PAVING)}", 1.7, back=True)
    v.level((3.6, -1.75), 0.0, "", 1.8, sea=SEA)
    top = OUT
    east = sorted({-WALL, LONG + WALL, *[q for h in p.holes("east") for q in (h["from"], h["to"])]})
    west = sorted({-WALL, LONG + WALL, *[q for h in p.holes("west") for q in (h["from"], h["to"])]})
    v.chain([(t, top) for t in east], 13, 1.8)
    v.dim((-WALL, top), (LONG + WALL, top), 20, None, 2.1)
    v.chain([(t, -top) for t in west], -13, 1.8, -1)
    v.dim((-WALL, -top), (LONG + WALL, -top), -20, None, 2.1, side=-1)
    back = sorted({-OUT, OUT, *[q for h in p.holes("back") for q in (h["from"], h["to"])]})
    v.chain([(LONG + WALL, x) for x in back], -12, 1.8, -1)
    v.dim((LONG + WALL, -OUT), (LONG + WALL, OUT), -19, None, 2.1, side=-1)
    v.chain([(t, HALF - 0.38) for t in p.along_walls(HALF - 0.38)], 0, 1.7)
    v.chain([(t, -HALF + 0.24) for t in p.along_walls(-HALF + 0.24)], 0, 1.7)
    u = d.CUTS["D"] + 0.83
    v.chain([(u, x) for x in p.across_walls(u)], 0, 1.7)
    v.chain([(-0.13, x) for x in (-d.FRONT, 0, d.FRONT)], 5.2, 1.8)
    a, c, e = (d.CUTS[k] for k in "ACD")
    cuts(v, [("A", (T0 - 0.30, a), (LONG + 1.55, a), (0, 1)), ("C", (c, -4.6), (c, 4.65), (-1, 0)), ("D", (e, -4.6), (e, 4.65), (-1, 0))])
    s.north(30, 262, NORTH)
    s.bar(20, 16, 50, 1, 5)
    s.legend(18, 50, [("insulation", f"Yttervegg {mm(WALL)} mm, U = {num(d.U['Yttervegg'][0])}"), ("wall", "Innervegg 100 mm, bærende for hems"), ("tile", "Innervegg 100 mm, lett"), ("hidden", "Over snittet")])
    s.notes(152, 86, 122, "Merknader", [
        "Snittet er lagt 1,2 m over gulvet. Mål i mm til ferdig vegg.",
        "Vinduer, ytterdører og GF: se A-50. Innerdører 8 x 21, terskelfri.",
        "Røykvarslere på strøm med batteri: gang, stue og hems, sammenkoblet.",
        "Bad: membran på gulv og vegg etter våtromsnormen, fall til sluk 1:50 i dusj, 25 mm høyde fra sluk til membran ved dør."], 1.75)
    s.notes(284, 80, 122, None, [
        "Ovn: avstand til brennbart, brannmur og pipe etter produktets godkjenning. Tilluft utenfra gjennom plata.",
        "Balansert ventilasjon er ikke tegnet. Alternativt avtrekk fra bad og kjøkken med veggventiler i oppholdsrom.",
        "Varmtvannsbereder 120–200 l og sikringsskap er foreløpig tenkt i vaskehjørnet på badet og i entreen. Må tegnes inn av rørlegger og elektriker."], 1.75)
    return s


def loft(book):
    s = book.sheet("A-11", "Plan hems", "1:50")
    v = s.view(50, (212, 187), (LONG / 2 - 2.5, 0.0))
    v.box(-WALL - d.OVER_FRONT, -OUT - d.OVER_SIDE, LONG + WALL + d.OVER_BACK, OUT + d.OVER_SIDE, "hidden", None)
    p.outer_walls(v, "loft", False)
    v.box(d.LOFT_T, -HALF, LONG, HALF, "edge", "#f4e9d5")
    for x in np.arange(-3.0, 3.1, 0.2):
        v.line([(d.LOFT_T, x), (LONG, x)], "faint")
    v.box(0, -HALF, d.LOFT_T, HALF, "thin", None)
    v.line([(0, -HALF), (d.LOFT_T, HALF)], "faint")
    v.line([(0, HALF), (d.LOFT_T, -HALF)], "faint")
    v.box(-0.2, -0.07, d.POST_T + 0.07, 0.07, "edge", "timber")
    v.text((2.9, 0.62), f"Åpent ned til stua\nmønedrager {BEAM_MM}", 2.0, back=True)
    lx0, lt0, lx1, lt1 = d.PLAN["ladder"]
    rail = d.LOFT_T
    v.box(rail - 0.03, -HALF, rail + 0.03, lx0 - 0.05, "edge", "steel")
    v.box(rail - 0.03, lx1 + 0.05, rail + 0.03, HALF, "edge", "steel")
    v.box(lt0, lx0, lt1, lx1, "thin", "white")
    v.box(d.POST_T - 0.0575, -0.0575, d.POST_T + 0.0575, 0.0575, "cut", "timber")
    for x0, t0, x1, t1 in d.PLAN["loft_mattresses"]:
        v.box(t0, x0, t1, x1, "faint", "white")
    for high in (1.0, 1.4):
        x = (d.lining(0) - d.LOFT - high) / d.SLOPE
        for q in (-1, 1):
            v.line([(d.LOFT_T, q * x), (LONG, q * x)], "axis")
            v.text((11.0, q * x), f"høyde {num(high)} m", 1.6, color=RED, back=True)
    v.leader((rail, 2.2), (rail - 1.35, 2.6), f"rekkverk {num(d.nc.RAIL)} m, åpninger maks 100 mm", 1.8)
    v.leader((lt0 + 0.45, lx0 + 0.1), (lt0 - 0.65, lx0 - 0.8), f"stige {mm(lx1 - lx0)} mm, feste i topp og bunn,\nselvlukkende grind i rekkverket", 1.8)
    h = d.LOFT_WINDOW
    c = (LONG + WALL + 0.42, 0)
    v.circle(c, 3.0 / v.k, "thin", "white")
    v.text(c, h["code"], 1.9, face="B")
    v.text((8.4, 0.0), f"Hems {num(d.AREA['loft'], 1)} m² gulvflate\n{height(d.LOFT)}, takhøyde høyst {num(d.lining(0) - d.LOFT)} m", 2.2, face="B", back=True)
    v.dim((d.LOFT_T, OUT), (LONG, OUT), 15, None, 2.0)
    v.dim((0, OUT), (d.LOFT_T, OUT), 15, None, 2.0)
    v.chain([(LONG + WALL, x) for x in (-OUT, h["from"], h["to"], OUT)], -13, 1.8, -1)
    v.chain([(d.LOFT_T, x) for x in (-HALF, lx0 - 0.05, lx1 + 0.05, HALF)], 5, 1.7)
    wide, high = d.way_out(h)
    down = h["sill"] - float(d.grade(0, LONG + WALL + 0.1))
    s.north(30, 262, NORTH)
    s.bar(20, 16, 50, 1, 5)
    s.notes(20, 84, 200, "Merknader", [
        "Hemsen er under 1,90 m overalt og regnes ikke som måleverdig areal. Den er tegnet som soveplass, ikke som soverom.",
        f"Rømning: vinduet {h['code']} har lysåpning ca. {num(wide)} x {num(high)} m og {num(h['sill'] - d.LOFT)} m brystning over hemsgulvet. Kravet er 0,5 x 0,6 m og sum 1,5 m. Utvendig høyde til terreng ca. {num(down, 1)} m.",
        "Bjelkelag: se K-10. Gulv 20 mm furu, himling under 12 mm panel på 23 mm lekter, 150 mm isolasjon for lyd.",
        "Gulvet stopper 20 mm fra yttervegg, listes."], 1.85)
    return s


def store(book):
    s = book.sheet("A-12", "Plan bod og terrasse", "1:50")
    v = s.view(50, (102, 156), (-2.3, -1.4))
    v.shape([(q[1], q[0]) for q in d.DECK_RING], "hidden", None)
    v.box(T0 - 1.35, X0 + 0.2, T0, X1 - 0.2, "thin", "tile")
    v.box(T0 - 1.35, X1 - 0.2, d.YARD[1] - 0.05, d.YARD[0] - 0.15, "thin", "tile")
    v.box(T0 - 0.16, X0 + 0.4, T0 - 0.04, d.ROOM_OUT[0], "thin", "steel")
    p.storage_plan(v)
    x0, t0, x1, t1 = d.STORAGE
    mid = (x0 + x1) / 2
    deep = t1 - t0
    v.text((t0 + 0.75 * deep, mid - 0.4), f"Bod {num(d.AREA['storage'], 1)} m²\n{height(d.STORE)} ({above(d.STORE)})\ninnvendig {num(t1 - t0 - 2 * d.STORE_WALL - d.STORE_LINING)} x {num(x1 - x0 - 2 * d.STORE_WALL)} m\nhøyde {num(d.STORE_HIGH[0])}–{num(d.STORE_HIGH[1])} m", 2.0, face="B", back=True)
    v.text((t0 - 0.72, mid), "heller, fall 1:50 ut, renne med rist", 1.7, angle=90)
    if d.JOINED:
        v.line([(-WALL, x) for x in (-OUT, OUT)], "hidden")
        v.leader((-WALL, x0 + 2.3), (t0 + 0.58 * deep, x0 + 1.75), "yttervegg i hytta over", 1.6, "l")
    if d.STEEL_T is not None:
        v.leader((d.STEEL_T, x0 + 1.9), (d.STEEL_T - 0.22, x0 + 1.35), f"SB1 {d.HEB_NAME} over,\nfri høyde {num(d.STEEL_LOW - d.STORE)} m", 1.7, "r")
    a0, b0, a1, b1 = d.ROOM
    v.text(((b0 + d.TANK[1]) / 2 + 0.18, (a0 + a1) / 2 + 0.1), f"Pumperom\n{num(d.AREA['tank room'], 1)} m²\nterskel {height(d.SILL)}\nse V-20", 1.9, face="B")
    v.text(((d.TANK[1] + d.TANK[3]) / 2, (d.TANK[0] + d.TANK[2]) / 2), f"tank\n{num(d.TANK_M3)} m³", 1.8)
    v.box(b1 + d.ROOM_WALL, p.PIPE_BOX[0], t1 - d.STORE_WALL - d.STORE_LINING, p.PIPE_BOX[1], "thin", "white")
    v.leader((-1.4, (p.PIPE_BOX[0] + p.PIPE_BOX[1]) / 2), (-1.95, p.PIPE_BOX[0] - 0.42), "innkasset rør til tanken", 1.6, "l")
    inner = t0 + d.STORE_WALL, t1 - d.STORE_WALL - d.STORE_LINING
    v.chain([(t, x0 + 0.55) for t in (inner[0], *([d.STEEL_T] if d.STEEL_T is not None else []), inner[1])], 0, 1.9)
    drain = (t0 + 0.25 * deep, mid - 0.75)
    v.circle(drain, 0.08, "edge", "white")
    v.leader(drain, (drain[0] + 0.3, mid - 0.45), "sluk, fall 1:100", 1.7, "l")
    v.chain([(t0 + 0.38, x) for x in (x0, *[q for door in d.STORE_DOORS for q in door], d.ROOM_OUT[0], x1)], 0, 1.7, -1)
    v.dim((t1, x1), (t1, x0), 14, None, 2.0)
    v.dim((t0, x1), (t1, x1), 24, None, 2.0)
    v.chain([(t, x1) for t in (t0, *d.ROOM_DOOR, b1, b1 + d.ROOM_WALL, t1)], 5, 1.7)
    v.chain([(t1, x1), (t1, x1 - d.STORE_WALL), (t1, x0 + d.STORE_WALL), (t1, x0)], 6, 1.8)
    v.title((-6.6, 3.4), "Bod", shift=(0, 27))
    w = s.view(50, (242, 156), (-2.2, -1.4))
    p.deck_plan(w)
    w.box(-0.3, -OUT, 1.0, OUT, "cut", "soft")
    w.text((0.35, 0.6), "hytte", 2.2, angle=90)
    for run in d.rails():
        w.line([(q[1], q[0]) for q in run], "steel")
    half = d.PLAN["deck"]["stair"]["width"] / 2
    for k in range(STEPS - 1):
        ring = [STAIR + STAIR_ALONG * a + STAIR_OUT * 0.28 * b for a, b in ((-half, k), (half, k), (half, k + 1), (-half, k + 1))]
        w.shape([(q[1], q[0]) for q in ring], "thin", "white")
    front = d.DECK_RING[d.PLAN["deck"]["front"][0]][1]
    w.backed = True
    w.leader((front, -0.5), (front + 1.2, 0.4), f"rekkverk {num(d.nc.RAIL)} m,\nglass, se A-61", 1.8)
    w.text((-2.4, -2.0), f"Terrasse {num(d.AREA['deck'], 1)} m²\n{height(d.DECK)} ({above(d.DECK)})\nvannrett", 2.2, face="B", back=True)
    foot = STAIR + STAIR_OUT * 0.8
    w.leader((foot[1], foot[0]), (foot[1] + 0.9, foot[0] + 0.35), f"trapp til terreng,\n{STEPS} opptrinn à {mm(STEP)} mm", 1.7)
    tub = [d.own(*q[:2]) for q in d.site["tub_stairs"]["foot"]]
    w.leader((sum(float(q[1]) for q in tub) / 2, sum(float(q[0]) for q in tub) / 2), (front + 0.35, -5.95), "åpning ved trappa til badestampen", 1.7, "l")
    corners = [(q[1], q[0]) for q in d.DECK_RING]
    own = [k for k, q in enumerate(d.DECK_RING) if abs(q[0]) > OUT + 0.01 or q[1] < -WALL - 0.01 or k == 0]  # the others are at the wall of the cabin
    middle = np.mean([corners[k] for k in own], axis=0)
    for n, k in enumerate(own):
        out = (np.array(corners[k]) - middle) / np.linalg.norm(np.array(corners[k]) - middle)
        w.circle(corners[k], 0.05, "edge", RED, 10)
        w.text(corners[k], f"T{n + 1}", 1.8, shift=tuple(out * 3.8), face="B", color=RED, back=True)
    w.title((-5.5, 3.4), "Terrasse", shift=(0, 27))
    rows = [["Hjørne", "Langs t", "Tvers x"]]
    for n, k in enumerate(own):
        x, t = d.DECK_RING[k]
        rows.append([f"T{n + 1}", f"{t * 1000:+.0f}".replace("-", "−"), f"{x * 1000:+.0f}".replace("-", "−")])
    s.table(318, 280, [18, 30, 30], rows, 1.9, 4.4, align="lrr")
    s.notes(318, 236, 89, None, ["t måles fra innsiden av glassfronten, minus er mot sjøen. x måles fra midten av hytta, pluss er mot øst (mm)."], 1.75, "")
    s.notes(318, 222, 89, "Bod", [
        f"Vegger {mm(d.STORE_WALL)} mm vanntett betong B35 M45, plate 200 mm. Utvendig membran, 50 mm XPS og knasteplast mot fylling." + (" Bakveggen er også hyttas fundament og isoleres innvendig med 50 mm XPS bak 12 mm fibersement." if d.JOINED else ""),
        f"{len(d.STORE_DOORS)} par tette, isolerte porter {num(d.STORE_DOORS[0][1] - d.STORE_DOORS[0][0])} x {num(d.LINTEL[1] - d.STORE)} m, ventilert med rist oppe og nede.",
        "Uoppvarmet. Ventilasjon 2 x Ø160 gjennom frontveggen. Rørene til tanken går i isolert kasse med varmekabel langs østveggen.",
        f"Pumperommet er støpt tett mot boden. Egen dør {num(d.ROOM_DOOR[1] - d.ROOM_DOOR[0])} x {num(d.LINTEL[1] - d.SILL)} m mot øst, tett og isolert, slår ut, med lås. Kanten over plassen utenfor sikres med rekkverk eller tett beplantning.",
        f"Alt elektrisk minst 0,8 m over gulvet (over {above(d.STORE + 0.8, 1)})."], 1.75)
    s.notes(318, 158, 89, "Terrasse", [
        "Bord 28 x 120 med 5 mm mellomrom, på tvers av bjelkene. Skruer i A4.",
        f"Over boden: tett membran under bordene, fall 1:{round((t1 - t0) / d.FALL, -1):.0f} til renne i forkant. Se A-61.",
        "Rekkverk der fallet er over 0,5 m. Åpninger høyst 100 mm, og høyst 50 mm vannrett.",
        "Dagens badestampterrasse blir stående. Trappa ned må tilpasses det nye gulvet på stedet."], 1.75)
    s.north(30, 40, NORTH)
    s.bar(60, 16, 50, 1, 5)
    return s


def section_a(book):
    s = book.sheet("A-20", "Snitt A–A", "1:50")
    v = s.view(50, (211, 168), (LONG / 2 - 2.45, 0.3))
    v.look(-6.25, -3.25, LONG + 1.4, 5.0)
    p.section_long(v, -3.25, fine=False)
    v.open(None)
    v.line([(-6.25, -3.25), (LONG + 1.4, -3.25)], "thin")
    for t, z, text in ((3.0, 0.0, "ferdig gulv"), (d.LOFT_T + 3.25, d.LOFT, "hemsgulv"), (-4.6, d.STORE, ""), (-1.9, d.DECK, "")):
        v.level((t, z), z, text, 1.8, sea=SEA)
    v.level((3.2, d.BEAM_LOW), d.BEAM_LOW, "underkant drager", 1.8, under=True)
    v.level((LONG - 1.1, d.RIDGE), d.RIDGE, "møne", 1.8, sea=SEA)
    v.level((9.3, d.lining(0.05)), d.lining(0.05), "", 1.8, under=True)
    v.level((9.3, d.LOFT_LOW), d.LOFT_LOW, "", 1.8, under=True)
    u = LONG + 1.05
    v.dim((u, float(d.grade(0.05, u))), (u, 0), 0, None, 1.8, False)
    v.chain([(t, d.RIDGE + 0.12) for t in (-WALL - d.OVER_FRONT, -WALL, d.POST_T, LONG + WALL, LONG + WALL + d.OVER_BACK)], 4, 1.8)
    v.chain([(t, -2.75) for t in sorted((d.STORAGE[1], d.STORAGE[3], -WALL))], -2, 1.8, -1)
    v.dim((7.0, d.LOFT), (7.0, d.lining(0.05)), 0, None, 1.8, False)
    v.dim((7.0, 0), (7.0, d.LOFT_LOW), 0, None, 1.8, False)
    v.dim((-3.2, d.STORE), (-3.2, d.ROOF_HIGH - 0.148 - 0.02), 0, None, 1.8, False)
    v.leader((0.9, d.BEAM_LOW + 0.2), (1.3, d.BEAM_LOW - 0.55), f"Mønedrager limtre GL30c {BEAM_MM}", 1.8)
    v.leader((-0.13, 0.7), (0.4, 0.55), "P1 140 x 140", 1.8)
    v.leader((d.POST_T, 2.9), (d.POST_T - 0.6, 2.75), "P2 115 x 115", 1.8, "r")
    v.leader((d.POST_T, d.LOFT - 0.15), (d.POST_T - 0.75, d.LOFT - 0.7), "HB1 140 x 225", 1.8, "r")
    if not d.JOINED:
        v.leader((-0.75, -0.85), (-1.35, -1.9), "S1", 1.8, "r")
    if d.STEEL_T is not None:
        v.leader((d.STEEL_T, d.STEEL_LOW + 0.02), (d.STEEL_T + 0.35, -0.56), f"SB1 {d.HEB_NAME}", 1.8, "l")
    v.text(((T0 + d.ROOM_OUT[3]) / 2 + 0.25, -1.45), "pumperommet,\nbak snittet", 1.7, color=GREY)
    v.text(((d.ROOM_OUT[3] + T1) / 2 - 0.1, (p.PIPE_BOX[2] + p.PIPE_BOX[3]) / 2), "kasse med rør til tanken", 1.5, color=GREY)
    s.bar(20, 14, 50, 1, 5)
    s.legend(20, 88, [("old", f"Dagens terreng ({d.GROUND})"), ("new", "Ferdig terreng"), ("digline", "Gravebunn"), ("insulation", "Isolasjon kl. 34"), ("timber", "Limtre og konstruksjonstre"), ("concrete", "Betong"), ("eps", "EPS / XPS")])
    s.notes(100, 90, 128, "Tak", [f"{q[0]}" + (f", {q[1]} mm" if q[1] and str(q[1]) not in q[0] else "") for q in d.ROOF_LAYERS], 1.7, "1", 1.45)
    s.notes(236, 90, 84, "Yttervegg, utenfra", [f"{q[0]}" + (f", {q[1]} mm" if q[1] and str(q[1]) not in q[0] else "") for q in d.WALL_LAYERS], 1.7, "1", 1.45)
    s.notes(326, 90, 82, "Gulv på grunn", [f"{q[0]}" + (f", {q[1]} mm" if q[1] else "") for q in d.FLOOR_LAYERS] + ["Fiberduk"], 1.7, "1", 1.45)
    return s


def sections_across(book):
    s = book.sheet("A-21", "Snitt C–C og D–D", "1:50")
    for at, t, name, title in ((110, d.CUTS["C"], "C", "Snitt C–C, stue"), (308.5, d.CUTS["D"], "D", "Snitt D–D, soverom og hems")):
        v = s.view(50, (at, 172), (-0.45, 0.6))
        v.look(-5.25, -1.75, 4.35, 5.1)
        p.section_across(v, t, -1.75)
        if name == "C":  # the glass front seen behind the cut
            f = d.FRONT
            v.shape([(-f, 0), (f, 0), (f, d.crown(f)), (0.07, d.crown(0.07)), (0.07, d.BEAM_LOW), (-0.07, d.BEAM_LOW), (-0.07, d.crown(0.07)), (-f, d.crown(f))], "thin", "glass")
            for x, wide in d.FRONT_POSTS:
                v.box(x - wide / 2, 0, x + wide / 2, d.BEAM_LOW if x == 0 else d.crown(abs(x) + 0.05), "thin", "timber")
            v.box(-f, d.FRONT_HEAD, f, d.FRONT_BAND, "thin", "clad")
        v.open(None)
        v.line([(-5.25, -1.75), (4.35, -1.75)], "thin")
        v.title((-5.2, 5.1), title, shift=(0, 2))
        v.level((0.0, d.RIDGE), d.RIDGE, "møne", 1.8, sea=SEA)
        v.level((1.6 if name == "C" else -1.5, 0), 0.0, "", 1.8, sea=SEA)
        v.dim((-OUT, -1.5), (OUT, -1.5), 0, None, 2.0, False)
        v.dim((-HALF, 0.55), (HALF, 0.55), 0, None, 1.9, False) if name == "C" else None
        x = 2.85
        v.dim((x, 0), (x, d.lining(x) if name == "C" else d.LOFT_LOW), 0, None, 1.8, False)
        if name == "C":
            v.dim((-0.35, 0), (-0.35, d.BEAM_LOW), 0, None, 1.8, False)
            v.leader((0.0, d.BEAM_LOW + 0.2), (0.35, d.BEAM_LOW - 0.7), f"mønedrager {BEAM_MM}", 1.8)
            v.text((-1.95, 1.0), "glassfront GF,\nsett innenfra", 1.8)
        else:
            v.dim((0.45, d.LOFT), (0.45, d.lining(0.45)), 0, None, 1.8, False)
            v.dim((0.12, 0), (0.12, d.LOFT_LOW), 0, None, 1.8, False)
            v.level((-1.6, d.LOFT), d.LOFT, "", 1.8)
            stops = p.across_walls(t)
            v.chain([(x, 1.15) for x in stops], 0, 1.7)
            for a, b in zip(stops, stops[1:]):
                room = p.room_at((a + b) / 2, t)
                if room and b - a > 1.5:
                    v.text(((a + b) / 2, 1.75), p.room_name(room["name"]), 2.0, face="B")
        v.text((2.35, d.roof_top(2.35)), SLOPE_TEXT, 2.0, angle=-d.PLAN["pitch"], shift=(0, 2.4))
    s.bar(20, 60, 50, 1, 5)
    s.notes(20, 88, 200, "Merknader", [
        "C–C: taket bæres av mønedrageren. Sperrene ligger på veggsvilla og henger i mønet med vinkelbeslag.",
        f"D–D: ingen mønedrager. Hvert sperrepar holdes sammen av hemsbjelkene, som må skjøtes for {JOINT} kN strekk over innerveggen og festes i toppsvilla.",
        "Yttervegg: 48 x 198 c/c 600, dobbel toppsvill. Vindforankring av hver sperre for sug på utstikket.",
        "Rekkefølgen på lagene står på A-20."], 1.85)
    s.legend(238, 86, [("old", f"Dagens terreng ({d.GROUND})"), ("new", "Ferdig terreng"), ("insulation", "Isolasjon"), ("timber", "Konstruksjonstre"), ("concrete", "Betong"), ("eps", "EPS / XPS")])
    s.legend(318, 86, [("glass", "Glass"), ("wall", "Innervegg"), ("gravel", "Pukk og drenerende fyll"), ("digline", "Gravebunn")])
    return s


def fronts(book):
    s = book.sheet("A-30", "Fasader", "1:100")
    x0, t0, x1, t1 = d.STORAGE

    def ground_at(v, along, a, b, low):
        us = np.linspace(a, b, 500)
        zs = np.array([float(along(u)) for u in us])
        return us, zs

    def heights(v, u, right=True):
        for z, name in ((d.RIDGE, "møne"), (d.EAVE, "gesims"), (0.0, "gulv")):
            v.level((u, z), z, name, 1.6, right, sea=SEA)

    # towards the sea: x to the left
    v = s.view(100, (84, 222), (1.4, 0.8))
    v.look(-5.6, -3.2, 8.4, 6.2)
    behind = lambda u: d.grade(-u, -0.35)
    p.soil(v, behind, -3.2, -5.6, 8.4)
    p.gable(v, -1, True)
    p.deck_side(v, -max(q[0] for q in d.DECK_RING), -min(q[0] for q in d.DECK_RING))
    v.box(-x1, d.STORE, -x0, d.DECK - 0.24, "edge", "concrete")
    for a, b in d.STORE_DOORS:
        v.box(-b, d.STORE + 0.02, -a, d.LINTEL[1], "edge", "clad")
        v.line([(-(a + b) / 2, d.STORE), (-(a + b) / 2, d.LINTEL[1])], "thin")
        p.boards(v, [(-b, d.STORE + 0.02), (-a, d.STORE + 0.02), (-a, d.LINTEL[1]), (-b, d.LINTEL[1])], 0.12)
    for name, x, t in d.POSTS:
        if name == "S2" and not X0 < x < X1:
            v.box(-x - 0.05, float(d.grade(x, t)), -x + 0.05, d.DECK - 0.24, "thin", "timber")
    across = [-q[0] for run in d.rails() for q in run]
    p.rail(v, min(across), max(across))
    p.soil(v, lambda u: d.grade(-u, d.STORAGE[1] - 0.12), -3.2, -5.6, 8.4)
    v.open(None)
    heights(v, 4.4)
    v.title((-5.6, 6.2), "Mot sjøen (nord-nordvest)", shift=(0, -2))
    # towards the road
    v = s.view(100, (84, 122), (0.6, 0.8))
    v.look(-6.4, -2.0, 7.6, 6.2)
    p.gable(v, 1, False)
    p.soil(v, lambda u: d.grade(u, LONG + WALL + 0.05), -2.0, -6.4, 7.6)
    v.open(None)
    heights(v, 4.4)
    v.title((-6.4, 6.2), "Mot veien (sør-sørøst)", shift=(0, -2))
    for at, side, sign, title in ((264, "west", 1, "Mot vest-sørvest"), (264, "east", -1, "Mot øst-nordøst")):
        y = 222 if side == "west" else 122
        v = s.view(100, (at, y), ((LONG / 2 - 2.45) * sign, 0.8))
        lo, hi = (-6.4, LONG + 1.3) if sign > 0 else (-LONG - 1.3, 6.4)
        v.look(lo, -3.2, hi, 6.2)
        face = -OUT - 0.05 if side == "west" else OUT + 0.05
        p.long_side(v, side, sign)
        p.deck_side(v, sign * min(q[1] for q in d.DECK_RING), sign * (max(q[1] for q in d.DECK_RING) if side == "west" else -WALL))
        edge = x0 if side == "west" else x1
        end = t1 if side == "west" else min(t1, -WALL)  # on the east side the foundation of the cabin hides the rest
        v.box(min(sign * t0, sign * end), d.STORE, max(sign * t0, sign * end), d.DECK - 0.24, "edge", "concrete")
        if side == "east":  # the door of the tank room
            q, r = d.ROOM_DOOR
            v.box(-r, d.SILL, -q, d.LINTEL[1], "edge", "clad")
            p.boards(v, [(-r, d.SILL), (-q, d.SILL), (-q, d.LINTEL[1]), (-r, d.LINTEL[1])], 0.12)
        for run in d.rails():
            line = [q for q in run if (q[0] < X0 if side == "west" else q[0] > 0)]
            if len(line) > 1:
                p.rail(v, sign * min(q[1] for q in line), sign * max(q[1] for q in line))
        inside = lambda u, f=face, e=edge, q=sign: float(d.grade(f, q * u)) if q * u > max(-1.2, t1 + 0.05) else float(d.grade(e + (-0.35 if e < 0 else 0.35), q * u)) if q * u > t0 else float(d.grade(-1.3, q * u))
        p.soil(v, inside, -3.2, lo, hi)
        v.open(None)
        if side == "east":
            v.leader((-sum(d.ROOM_DOOR) / 2, -1.6), (3.0, -2.75), "dør til pumperommet", 1.7, "r")
        heights(v, hi + 0.15)
        v.title((lo, 6.2), title, shift=(0, -2))
    s.notes(20, 60, 200, "Utvendig", [
        "Kledning: stående dobbeltfals eller tømmermannspanel 22 mm, farge velges. Tak: båndtekking eller torv er mulig, tegnet med tynn tekking.",
        "Terrenglinja viser ferdig terreng inntil veggen. Skråningen bak, hellene og trappa til terrassen er ikke vist. Vinduer og dører: se A-50. Kledningen stopper 250–280 mm over terreng, der 300 mm er anbefalt.",
        f"Pipe {num(d.PLAN['chimney'])} m over mønet."], 1.8)
    s.bar(20, 16, 100, 1, 5)
    return s


def roof(book):
    s = book.sheet("A-40", "Takplan", "1:50")
    v = s.view(50, (202, 176), (LONG / 2 + 0.15, 0.0))
    a, b, e = -WALL - d.OVER_FRONT, LONG + WALL + d.OVER_BACK, OUT + d.OVER_SIDE
    v.box(a, -e, b, e, "cut", "roof")
    v.backed = True
    for t in np.arange(a + 0.5, b, 0.6):
        v.line([(t, -e), (t, e)], "faint")
    v.box(-WALL, -OUT, LONG + WALL, OUT, "hidden", None)
    v.line([(a, 0), (b, 0)], "cut")
    for s_ in (-1, 1):
        v.box(a, s_ * e if s_ > 0 else -e - 0.12, b, s_ * e + 0.12 if s_ > 0 else -e, "edge", "steel")
        v.arrow((11.4, s_ * 0.6), (11.4, s_ * 2.9), "edge")
        v.text((11.4, s_ * 1.9), f"fall {SLOPE_TEXT}", 1.9, back=True)
        v.circle((-WALL - 0.75, s_ * (e + 0.06)), 0.05, "edge", BLUE)
        for t in np.arange(0.3, LONG, 1.2):
            v.box(t, s_ * (OUT - 0.02) - 0.03, min(t + 1.2, LONG), s_ * (OUT - 0.02) + 0.03, "thin", "steel")
    v.circle((FLUE_T, FLUE_X), 0.14, "cut", "wall")
    v.leader((FLUE_T, FLUE_X), (FLUE_T + 0.95, FLUE_X + 0.45), "stålpipe Ø280 utvendig, beslag og brannavstand etter godkjenning", 1.8)
    v.circle(g.SHAFT[::-1], 0.055, "edge", "white")
    v.leader(g.SHAFT[::-1], (g.SHAFT[1] + 0.35, 0.6), "lufting Ø110 og radonavtrekk Ø110", 1.8)
    v.leader((3.0, -OUT + 0.02), (3.2, -2.4), "snøfanger over inngang og terrassedør", 1.8)
    v.text((3.0, 0.0), f"møne {height(d.RIDGE)} ({above(d.RIDGE)}), lufting i mønekam", 2.0, back=True)
    v.dim((a, e), (b, e), 12, None, 2.1)
    v.chain([(a, e), (-WALL, e), (LONG + WALL, e), (b, e)], 6, 1.8)
    v.dim((b, -e), (b, e), -12, None, 2.1, side=-1)
    v.chain([(b, x) for x in (-e, -OUT, OUT, e)], -6, 1.8, -1)
    s.north(30, 270, NORTH)
    s.bar(20, 16, 50, 1, 5)
    slope = 2 * e / d.COS * (b - a)
    s.notes(20, 78, 200, "Merknader", [
        f"Takflate {num(slope, 0)} m² (målt langs taket).",
        "Lufting: 36 mm spalte fra raft til møne, med insektnett. Utstikk ved gavl med utvekslede stikkere 48 x 98 c/c 600.",
        "Renner Ø125 i forkant med nedløp Ø90 mot sjøen, til tett overvannsrør (G-50). Fall 1:200.",
        f"Snølast på mark {num(d.SNOW_GROUND, 1)} kN/m² er brukt. Torvtak veier 1,5–2,5 kN/m² ekstra og er ikke regnet inn."], 1.85)
    return s


def openings(book):
    # The windows and doors stand in two rows to the right of the glass front, smaller if there are too many of them.
    for scale in (50, 75, 100):
        m, place, line, spots = 1000 / scale, 150.0, 0, {}
        for code in CODES:
            w = SIZES[code][1]["to"] - SIZES[code][1]["from"]
            if place + w * m + 26 > 402:
                place, line = 150.0, line + 1
            spots[code] = (place + w * m / 2 + 9, 196 - 63 * line)
            place += w * m + 24
        if line < 2:
            break
    s = book.sheet("A-50", "Vinduer og dører", "1:50" if scale == 50 else f"1:50 / 1:{scale}")
    f, head, band = d.FRONT, d.FRONT_HEAD, d.FRONT_BAND
    v = s.view(50, (70, 226), (0, 1.9))
    v.shape([(-f, 0), (f, 0), (f, d.crown(f)), (0, d.crown(0)), (-f, d.crown(f))], "cut", "glass")
    v.box(-f, head, f, band, "edge", "timber")
    for x, wide in d.FRONT_POSTS:
        v.shape([(x - wide / 2, 0), (x + wide / 2, 0), (x + wide / 2, d.crown(abs(x) + wide / 2 * (x != 0))), (x - wide / 2, d.crown(abs(x) + wide / 2 * (x != 0)))], "edge", "timber")
    fields = [(a + u / 2, b - w / 2) for (a, u), (b, w) in zip(d.FRONT_POSTS, d.FRONT_POSTS[1:])]
    middle = len(fields) // 2
    for (a, b), hinge in zip(fields[middle - 1 : middle + 1], "lr"):
        tip, root = (b, a) if hinge == "l" else (a, b)
        v.line([(tip, 0.05), (root, head / 2), (tip, head)], "hidden")
    v.chain([(x, 0) for x, _ in d.FRONT_POSTS], -5, 1.8, -1)
    v.dim((-f, 0), (f, 0), -11, None, 1.9, side=-1)
    v.dim((-f, 0), (-f, d.crown(f)), 5, None, 1.8)
    v.dim((f, 0), (f, head), -5, None, 1.8, side=-1)
    v.dim((f, band), (f, d.crown(f)), -5, None, 1.8, side=-1)
    v.dim((0.35, band), (0.35, d.crown(0.35)), 0, None, 1.7, False)
    v.title((-f, 4.3), "GF glassfront, sett utenfra", shift=(0, 1))
    count = {code: sum(h["code"] == code for _, h in d.OPENINGS) for code in CODES}
    rows = [["Nr.", "Sted", "Antall", "Karmmål b x h", "Hullmål b x h", "Brystning", "Åpning", "Rømning, fri åpning", "Glass og krav"],
            ["GF", "Glassfront", "1", "etter mal på stedet", f"{mm(2 * f)} x {mm(d.crown(f))}–{mm(d.crown(0))}", "0", "midtfeltene slår ut, resten fast", "ja, dører", "herdet / laminert, 3-lags"]]
    for code in CODES:
        side, h = SIZES[code]
        w, high = h["to"] - h["from"], h["head"] - h["sill"]
        z = h["sill"] - (d.LOFT if side == "loft" else 0)
        v = s.view(scale, spots[code], (0, 0))
        a, b = -w / 2, w / 2
        v.line([(a - 0.25, 0), (b + 0.25, 0)], "cut")
        v.box(a, z, b, z + high, "cut", "clad" if h.get("door") else "glass")
        stops = [a, *[a + q - h["from"] for q in h.get("split", [])], b]
        leaves = list(zip(stops, stops[1:]))
        both = p.swings(h) and len(leaves) == 2
        for k, (q, r) in enumerate(leaves):
            v.box(q + 0.05, z + 0.05, r - 0.05, z + high - 0.05, "thin")
            hinge = "t" if h.get("opens") == "top" else "lr"[k] if both else "r" if k == len(leaves) - 1 else None
            if hinge == "t":
                v.line([(q, z + high), ((q + r) / 2, z), (r, z + high)], "hidden")
            elif hinge:
                tip, root = (r, q) if hinge == "l" else (q, r)
                v.line([(tip, z), (root, z + high / 2), (tip, z + high)], "hidden")
        v.dim((a, z + high), (b, z + high), 4, None, 1.8)
        v.dim((a, z), (a, z + high), 4, None, 1.8)
        if z > 0.01:
            v.dim((a, 0), (a, z), 4, None, 1.8)
        v.text((0, 0), f"{code}{f' x {count[code]}' if count[code] > 1 else ''}  {h['name']}", 2.0, shift=(0, -5), face="B")
        if side == "loft":
            v.text((0, 0), "mål fra hemsgulv", 1.5, shift=(0, -8.4), color=GREY)
        way = "slår inn, høyre" if h.get("door") else "slår ut" if p.swings(h) else "bunnhengslet" if h.get("opens") == "top" else "høyre felt sidehengslet" if len(leaves) > 1 else "sidehengslet"
        free = d.way_out(h)
        out = "ja, dør" if p.swings(h) else f"{num(free[0])} x {num(free[1])} = {num(sum(free))}" if d.is_way_out(h, d.LOFT if side == "loft" else 0) and h.get("opens") != "top" else "–"
        pane = "isolert dørblad, lås" if h.get("door") else "herdet, 3-lags" if p.swings(h) else "matt, 3-lags" if h.get("opens") == "top" else "3-lags"
        rows.append([code, h["name"], str(count[code]), f"{mm(w - 0.01)} x {mm(high - 0.01)}", f"{mm(w)} x {mm(high)}", mm(z), way, out, pane])
    s.table(18, 120, [12, 44, 14, 34, 38, 20, 48, 40, 50], rows, 1.85, min(5.0, 57 / len(rows)), align="llcrrrlll")
    s.notes(18, 58, 206, None, [
        "U-verdi høyst 1,2 W/m²K for hvert vindu og hver dør, snittet bør ligge på 0,8–1,0. Stiplet trekant peker mot hengslene.",
        "Rømningsvindu: minst 0,5 m bredt og 0,6 m høyt, sum minst 1,5 m, underkant høyst 1,0 m over gulvet, åpnes uten nøkkel.",
        "Glass under 0,8 m over gulvet og i dører skal være sikkerhetsglass. Mål kontrolleres på stedet før bestilling.",
        f"Innerdører: {INNER_DOORS} stk. 8 x 21 i 100 mm vegg."], 1.8)
    return s


def details(book):
    s = book.sheet("A-60", "Detaljer: fundament, raft og møne", "1:10")
    v = s.view(10, (92, 174), (OUT - 0.10, -0.40))
    v.look(OUT - 0.90, -1.35, OUT + 0.65, 0.62)
    at = p.plain("east", 0.0, d.LOFT_T)
    p.section_across(v, at, -1.35, fine=True)
    v.open("thin")
    v.backed = True
    v.title((OUT - 0.90, 0.62), "D1  Ringmur og yttervegg", shift=(0, 3))
    v.level((OUT - 0.80, 0), 0.0, "", 1.8)
    for q, r, text in (((OUT - 0.011, 0.40), (OUT + 0.10, 0.50), "kledning 22 på 23 + 23 lekter"), ((OUT - 0.0725, 0.30), (OUT + 0.10, 0.38), "vindsperre GU-X 9"), ((OUT - 0.19, 0.20), (OUT + 0.10, 0.26), "stender 48 x 198 c/c 600\nisolasjon 200 kl. 34"), ((OUT - 0.17, 0.005), (OUT + 0.10, 0.09), "svill 48 x 198 imp.\npå svillemembran"),
                       ((OUT - 0.093, -0.45), (OUT + 0.12, -0.42), "EPS 50 utvendig"), ((OUT - 0.22, -0.55), (OUT + 0.12, -0.55), "ringmur 200, B30 M60\n2+2 Ø12, bøyler Ø10 c300"), ((OUT - 0.060, -0.70), (OUT + 0.12, -0.72), "grunnmursplast"), ((OUT - 0.10, -1.0), (OUT + 0.12, -0.87), "stripe 500 x 200\n4 Ø12"), ((OUT + 0.17, -1.045), (OUT + 0.27, -1.17), "drensrør Ø110\ni pukk 8–22")):
        v.leader(q, r, text, 1.75)
    for q, r, text in (((OUT - 0.60, -0.07), (OUT - 0.74, 0.36), "parkett 14 + underlag\nbetong 100, nett K189"), ((OUT - 0.70, -0.245), (OUT - 0.88, -0.75), "2 x 125 EPS, radonsperre mellom\nføres opp på ringmuren"), ((OUT - 0.62, -0.47), (OUT - 0.88, -0.92), "pukk 200, komprimert")):
        v.leader(q, r, text, 1.75, "l")
    v.dim((OUT - 0.468, -1.22), (OUT + 0.032, -1.22), 0, None, 1.8, False)
    v.dim((OUT - 0.75, d.PIT), (OUT - 0.75, 0), 0, None, 1.8, False)
    v.dim((OUT - 0.30, 0.56), (OUT, 0.56), 0, None, 1.8, False)
    z = float(d.grade(OUT + 0.55, at))
    v.dim((OUT + 0.55, z), (OUT + 0.55, -0.03), 0, None, 1.7, False)
    # the eave
    w = s.view(10, (262, 214), (OUT + 0.02, 2.62))
    w.look(OUT - 0.72, 2.05, OUT + 0.72, 3.24)
    p.section_across(w, at, 2.0, fine=True)
    w.open("thin")
    w.backed = True
    w.title((OUT - 0.72, 3.24), "D2  Raft", shift=(0, 3))
    for q, r, text in (((OUT - 0.35, d.lining(OUT - 0.35) + 0.315 / d.COS), (OUT + 0.02, 3.14), "taktekking på 15 kryssfiner"), ((OUT - 0.05, d.lining(OUT - 0.05) + 0.287 / d.COS), (OUT + 0.18, 3.02), "36 mm luftespalte"), ((OUT + 0.02, d.lining(OUT + 0.02) + 0.264 / d.COS), (OUT + 0.28, 2.90), "undertak, teipet"),
                       ((OUT + 0.30, d.lining(OUT + 0.30) + 0.15 / d.COS), (OUT + 0.33, 2.44), "sperre 48 x 198"), ((OUT - 0.17, p.under(OUT - 0.275) - 0.05), (OUT + 0.10, 2.24), "dobbel toppsvill 2 x 48 x 198,\nvinkelbeslag og forankring")):
        w.leader(q, r, text, 1.75, "l")
    for q, r, text in (((OUT - 0.45, d.lining(OUT - 0.45) + 0.038 / d.COS), (OUT - 0.70, 2.33), "lekter 48 + isolasjon 50"), ((OUT - 0.36, d.lining(OUT - 0.36) + 0.062 / d.COS), (OUT - 0.70, 2.24), "dampsperre, teipet til vegg"), ((OUT - 0.53, d.lining(OUT - 0.53) + 0.007 / d.COS), (OUT - 0.70, 2.42), "himlingspanel 14")):
        w.leader(q, r, text, 1.75, "l")
    w.dim((OUT, 2.10), (OUT + 0.55, 2.10), 0, None, 1.8, False)
    # the ridge
    u = s.view(10, (260, 98), (0, 4.02))
    u.look(-0.72, 3.58, 0.72, 4.46)
    p.section_across(u, at, d.BEAM_LOW - 0.15, fine=True)
    u.open("thin")
    u.title((-0.72, 4.46), "D3  Møne over stua", shift=(0, 3))
    for q, r, text in (((-0.04, 3.72), (-0.70, 3.64), f"mønedrager GL30c\n{BEAM_MM}, synlig {mm(d.lining(0) - d.BEAM_LOW)}"), ((0.12, d.RIDGE - 0.02), (0.30, 4.40), "luftet mønekam"), ((0.20, d.lining(0.2) + 0.16 / d.COS), (0.14, 3.65), "sperrer i bjelkesko eller\nvinkelbeslag på drageren")):
        u.leader(q, r, text, 1.75, "l")
    u.dim((-0.07, 3.615), (0.07, 3.615), 0, None, 1.7, False)
    u.dim((-0.12, d.BEAM_LOW), (-0.12, d.BEAM_LOW + 0.405), 0, None, 1.7, False)
    s.notes(344, 280, 64, "Lufttetthet", ["Dampsperra er det tette laget. Skjøter klemmes og teipes. 48 mm påforing i taket gir plass til kabler uten hull.", "Mål: under 1,5 luftskifter ved 50 Pa, med trykktest før innvendig panel."], 1.75)
    s.notes(344, 226, 64, "Kontroller", ["Drageren går ut gjennom glassfronten og er en kuldebro. Isoleres rundt, og fuktregnes.", "Svilla stikker 41 mm ut over isolasjonen i ringmuren. Den bæres av 157 mm på betongen.", f"Kledning til terreng er ca. {round(-30 - z * 1000, -1):.0f} mm. Anbefalt er 300 mm."], 1.75)
    return s


def details_store(book):
    t0, t1 = d.STORAGE[1], d.STORAGE[3]
    lo, hi, part = t0 - 0.40, t1 + (0.72 if d.JOINED else 1.05), STORE_PART
    s = book.sheet("A-61", "Detaljer: bod og terrassekant", f"1:{part} / 1:10")
    v = s.view(part, (16 + 500 * (hi - lo) / part, 268 - 1925 / part), ((lo + hi) / 2, -0.825))
    v.look(lo, -2.75, hi, 1.10)
    p.section_long(v, -2.75, fine=True)
    v.open("thin")
    v.backed = True
    v.title((lo, 1.10), "D4  Snitt gjennom boden", shift=(0, 3))
    v.level((t0 + 0.55 * (t1 - t0), d.STORE), d.STORE, "", 1.8, sea=SEA)
    v.level((t0 + 1.0, d.DECK), d.DECK, "", 1.8, sea=SEA)
    at = t0 + 0.42 * (t1 - t0)
    v.dim((at, d.STORE), (at, d.store_ceiling(at)), 0, None, 1.8, False)
    v.dim((t0, -2.68), (t1, -2.68), 0, None, 1.8, False)
    left, right = t0 + 0.55, t1 - (2.05 if d.JOINED else 1.70)
    left -= 0.25
    marks = [((left + 0.72, d.DECK - 0.014), (left, -0.58), "terrassebord 28 x 120"), ((left + 1.05, d.store_ceiling(left) + 0.06), (left, -0.76), "bjelker 48 x 148 C24 c/c 300"), ((left + 1.40, d.store_ceiling(left) + 0.185), (left, -0.94), "kiler + membran på 18 kryssfiner"), ((left + 0.2, d.STORE - 0.1), (left, -1.72), "plate 200, Ø12 c200 OK + UK"),
             ((t1 - 0.1, -1.18), (right, -1.18), "vegg 200, B35 M45" + (", også ringmur" if d.JOINED else "")), ((t1 - 0.045, -1.36), (right, -1.36), "Ø12 c200 begge sider,\n40–50 overdekning"), ((t1 + 0.03, -0.80), (t1 + 0.12, -0.80), "XPS 50 +\nknasteplast"), ((t1 + 0.42, d.STORE - 0.20), (t1 + 0.12, d.STORE + 0.20), "dren Ø110")]
    if d.SB1:
        marks.append(((d.STEEL_T, d.STEEL_LOW + 0.02), (d.STEEL_T + 0.18, -0.60), f"SB1 {d.HEB_NAME}, fra vestveggen\ntil hjørnet av pumperommet"))
    if d.JOINED:
        marks += [((d.STORE_BACK + 0.02, d.ROOF_HIGH - 0.12), (right, -0.80), "48 x 148 boltet i veggen, bjelkesko"), ((t1 - d.STORE_WALL - 0.03, -0.99), (right, -0.99), "XPS 50 + fibersement 12")]
        v.text((t1 + 0.42, -1.32), "komprimert\npukk", 1.75, back=True)
    for q, r, text in marks:
        v.leader(q, r, text, 1.75, "l")
    x = 342 if part == 25 else 322
    w = s.view(10, (x, 214), (t0 + 0.09, -0.02))
    w.look(t0 - 0.50, -0.60, t0 + 0.67, 0.58)
    p.section_long(w, -0.6, fine=True)
    w.open("thin")
    w.backed = True
    w.title((t0 - 0.50, 0.58), "D5  Terrassekant over port", shift=(0, 3))
    for q, r, text in (((t0 + 0.03, 0.42), (t0 + 0.23, 0.48), "rekkverksstolpe i stål, boltet\ni dobbel kantbjelke,\nglass 8+8 laminert"), ((t0 + 0.18, d.DECK - 0.014), (t0 + 0.30, 0.27), "terrassebord 28 x 120"), ((t0 + 0.22, d.DECK - 0.05), (t0 + 0.30, 0.17), "kiler på ekstra membran"), ((t0 + 0.26, d.store_ceiling(t0 + 0.26) + 0.157), (t0 + 0.30, 0.07), "membran på kryssfiner 18")):
        w.leader(q, r, text, 1.75, "l")
    w.leader((t0 + 0.10, -0.25), (t0 + 0.23, -0.50), "drager 90 x 180 GL30c over portene", 1.75, "l")
    w.leader((t0 - 0.09, d.DECK - 0.15), (t0 - 0.45, -0.32), "takrenne", 1.75, "l")
    w.leader((t0 + 0.06, -0.45), (t0 - 0.45, -0.50), "port, isolert", 1.75, "l")
    k = s.view(10, (x, 96), (-0.26, -0.11))
    k.look(-0.85, -0.60, 0.33, 0.38)
    p.section_long(k, -0.6, fine=True)
    k.open("thin")
    k.backed = True
    k.title((-0.85, 0.38), "D6  Terskel i glassfronten", shift=(0, 3))
    marks = [((-0.13, 0.27), (0.00, 0.31), "P1 140 x 140, stolpesko"), ((-0.275, d.DECK - 0.012), (-0.80, 0.27), "rist 70 mm i spalten foran\nhele glassfronten"), ((-0.10, 0.015), (0.00, 0.17), "terskel, tettes med\nmembran og fugebånd")]
    if d.JOINED:
        marks += [((-0.234, -0.045), (-0.80, 0.13), "membran opp og inn\nunder terskelen"), ((-0.50, d.ROOF_HIGH - 0.09), (-0.80, -0.36), "bjelker 48 x 148 c/c 300"), ((d.STORE_BACK + 0.02, d.ROOF_HIGH - 0.13), (-0.80, -0.44), "48 x 148 med bjelkesko,\nM12 c/c 600"), ((-0.08, -0.40), (0.06, -0.52), "bodvegg 200\n= ringmur")]
    else:
        marks.append(((-0.60, d.DECK - 0.10), (-0.80, 0.10), "bjelke 48 x 148 c/c 600"))
    for q, r, text in marks:
        k.leader(q, r, text, 1.75, "l")
    up = -0.022 - (d.store_ceiling(d.STORE_BACK) + 0.168)
    s.notes(16, 268 - 3850 / part - 7, 255 if part == 25 else 208, "Merknader", [
        (f"Membranen over boden går bare {mm(up)} mm opp foran terskelen, der 150 mm er vanlig. Den må føres tett inn under hele glassfronten og falle bort fra hytta, med rist og åpen spalte foran dørene.", RED) if d.JOINED else "Membranen går 150 mm opp på bakveggen eller ned over den, slik at vann aldri kan renne inn mellom vegg og tak.",
        f"Terskelhøyden mellom terrasse og gulv er {mm(-d.DECK)} mm. Det er lavere enn vanlig 150 mm, og krever rist, god drenering under og takutstikk ({num(d.OVER_FRONT, 1)} m).",
        "Bakveggen er regnet som fri støttemur. " + ("Gulvet i stua kan i tillegg holde den i toppen når det er støpt. Den isoleres i hele høyden, så kulda i boden ikke går opp i ringmuren og gulvet." if d.JOINED else "Bjelkelaget over kan i tillegg holde den i toppen når det er ferdig."),
        *(["SB1 er varmforsinket og ligger på vestveggen og på hjørnet av pumperommet, med stålplate 180 x 150 x 15 under og 2 M12 i hver ende."] if d.SB1 else []),
        "Støp i sjøluft: eksponering XS1, overdekning 50 mm mot luft og jord, 40 mm innvendig. Fugebånd mellom plate og vegg."], 1.8)
    return s


def grids(v, top, low, right=None):
    for name, t in (("1", -WALL), ("2", d.POST_T), ("3", LONG + WALL)):
        v.axis((t, top), (t, low), name)
    for name, x in (("a", OUT), ("b", 0.0), ("c", -OUT)):
        v.axis((right or -1.9, x), (LONG + 0.9, x), name)


def loft_frame(book):
    s = book.sheet("K-10", "Bjelkelag hems og bærende vegger", "1:50")
    v = s.view(50, (212, 178), (LONG / 2 - 0.45, 0.0))
    p.outer_walls(v, tags=False, tint="soft")
    p.inner_walls(v, doors=True)
    joists = d.JOISTS
    v.backed = True
    for t in joists:
        v.box(t - 0.024, -OUT + 0.08, t + 0.024, OUT - 0.08, "thin", "timber")
    v.box(d.POST_T - 0.07, WEST_X - 0.10, d.POST_T + 0.07, EAST_X + 0.10, "cut", "timber")
    for x in (WEST_X, EAST_X):
        v.box(d.POST_T - 0.045, x - 0.045, d.POST_T + 0.045, x + 0.045, "cut", "wall")
    grids(v, 4.35, -3.9)
    v.leader((7.7, -1.9), (4.8, -2.5), f"BJ1  {len(joists)} rader 48 x 148 C24 c/c 400, skjøtt over bærevegg\nmed 2 stk. hullplater for {JOINT} kN strekk", 1.9, "r")
    v.leader((d.POST_T, (WEST_X + EAST_X) / 2), (d.POST_T - 1.1, 1.1), f"HB1  limtre GL30c 140 x 225\nunderkant {num(d.LOFT - 0.02 - d.HEADER[1], 3)}", 1.9, "r")
    v.leader((d.POST_T, WEST_X), (d.POST_T - 1.1, -0.9), "P3  90 x 90 GL30c under HB1,\nen i hver ende", 1.9, "r")
    v.text((9.3, 2.35), f"bæring: yttervegg – innervegg x = {num(EAST_X)}", 1.8, back=True)
    v.text((9.3, -1.7), f"bæring: innervegg x = {num(WEST_X)} – yttervegg", 1.8, back=True)
    v.dim((-WALL, OUT), (d.POST_T, OUT), 6, None, 2.0)
    v.dim((d.POST_T, OUT), (LONG + WALL, OUT), 6, None, 2.0)
    v.chain([(LONG + 0.7, x) for x in (-HALF, d.WEST_WALL[0], d.WEST_WALL[2], d.EAST_WALL[0], d.EAST_WALL[2], HALF)], 0, 1.7)
    s.north(30, 262, NORTH)
    s.bar(20, 16, 50, 1, 5)
    s.notes(20, 82, 204, "Merknader", [
        f"Bjelkene er også strekkbånd for taket over hemsen. Hvert sperrepar skyver ca. {JOINT} kN ut på veggen, derfor står det en sperre rett over hver bjelke (c/c 400). Sperre, toppsvill og bjelke bindes sammen med beslag i hvert punkt.",
        "Bærende innervegger: 48 x 73 C24 c/c 400 (100 mm ferdig), dobbel toppsvill, på fortykket plate. Dørhull: overligger 2 stk. 48 x 98.",
        "Avstivning: OSB på yttervegger, taket som skive til vegg i akse 2 og 3. Glassfronten i akse 1 regnes ikke med. Akse 2 trenger OSB på begge sider av veggfeltene ved entre og soverom 2.",
        "Undergulv 20 mm limt og skrudd. Nyttelast 2,0 kN/m²."], 1.8)
    return s


def roof_frame(book):
    s = book.sheet("K-20", "Takkonstruksjon", "1:50")
    v = s.view(50, (212, 178), (LONG / 2 - 0.45, 0.0))
    a, b, e = -WALL - d.OVER_FRONT, LONG + WALL + d.OVER_BACK, OUT + d.OVER_SIDE
    v.box(-WALL, -OUT, LONG + WALL, OUT, "hidden", "soft")
    v.backed = True
    for t in d.RAFTERS:
        for q in (-1, 1):
            lo = 0.0
            if abs(t - FLUE_T) < 0.2 and q * FLUE_X > 0:
                continue
            v.box(t - 0.024, q * lo, t + 0.024, q * e, "thin", "timber")
    for t in (FLUE_T - 0.36, FLUE_T + 0.30):  # doubled beside the chimney
        v.box(t - 0.024, 0, t + 0.024, math.copysign(e, FLUE_X), "thin", "timber")
    for x in (FLUE_X - 0.30, FLUE_X + 0.30):
        v.box(FLUE_T - 0.36, x - 0.024, FLUE_T + 0.36, x + 0.024, "thin", "timber")
    v.circle((FLUE_T, FLUE_X), 0.14, "edge", "wall")
    for q in (-1, 1):
        for x in np.arange(0.3, e, 0.6):
            v.box(a, q * x - 0.024, -0.17, q * x + 0.024, "thin", "board")
            v.box(LONG + 0.03, q * x - 0.024, b, q * x + 0.024, "thin", "board")
    v.box(a + 0.10, -0.07, d.POST_T + 0.07, 0.07, "cut", "timber")
    v.box(d.POST_T + 0.07, -0.018, LONG + WALL, 0.018, "thin", "board")
    v.box(-0.20, -0.07, -0.06, 0.07, "cut", "wall")
    v.box(d.POST_T - 0.0575, -0.0575, d.POST_T + 0.0575, 0.0575, "cut", "wall")
    grids(v, 4.75, -4.3)
    v.leader((2.9, 0.0), (2.0, 1.2), f"MD1  mønedrager limtre GL30c {BEAM_MM}, L = {num(d.POST_T + 0.07 - a - 0.10, 1)} m", 1.9, "l")
    v.leader((-0.13, 0.0), (0.4, -0.9), f"P1  140 x 140 GL30c, {LOADS['P1']} kN", 1.9, "l")
    v.leader((d.POST_T, 0.0), (d.POST_T + 0.5, -0.75), f"P2  115 x 115 GL30c, {LOADS['P2']} kN", 1.9, "l")
    v.leader((8.9, 2.2), (6.6, 2.75), "sperrer 48 x 198 C24, c/c 600 over stua, c/c 400 over hemsen", 1.9, "l")
    v.leader((9.5, 0.0), (8.0, 0.8), "mønebord 36 x 198, sperrepar bundet av hemsbjelker", 1.9, "l")
    v.leader((FLUE_T, FLUE_X), (FLUE_T - 2.26, FLUE_X + 0.575), "utveksling ved pipe, dobbel sperre", 1.9, "l")
    v.leader((-0.8, -2.1), (0.4, -2.75), "stikkere 48 x 98 c/c 600", 1.9, "l")
    v.chain([(a, e), (-WALL, e), (LONG + WALL, e), (b, e)], 5, 2.0)
    v.dim((-WALL, -e), (d.POST_T, -e), -5, None, 2.0, side=-1)
    v.dim((d.POST_T, -e), (LONG + WALL, -e), -5, None, 2.0, side=-1)
    s.north(30, 262, NORTH)
    s.bar(20, 16, 50, 1, 5)
    s.notes(20, 78, 204, "Merknader", [
        "Dimensjonerende last på taket: " + num(d.ROOF_DESIGN) + " kN/m² (egenlast " + num(d.DEAD_ROOF) + ", snø " + num(d.SNOW) + ").",
        "Skjev snø, snø som blåser inn mot pipe, og sug på utstikkene er ikke regnet.",
        "Undertaket er en 9 mm avstivende, diffusjonsåpen plate som er godkjent til dette, spikret som skive: 2,8 x 65 c/c 100 langs kanter. Skivekraften føres til vegg i akse 2 og 3.",
        "P1 og P2 festes med innslissede stålplater. P1 må ned i F1, P2 ned på HB1 (K-10)."], 1.8)
    return s


def deck_frame(book):
    from shapely.geometry import LineString, Polygon

    s = book.sheet("K-30", "Terrassebjelker og tak over bod", "1:50")
    v = s.view(50, (110, 170), (-2.4, -1.4))
    ring = [(t, x) for x, t in d.DECK_RING]
    shape = Polygon(ring)
    v.shape(ring, "edge", None)
    x0, t0, x1, t1 = d.STORAGE
    p.storage_plan(v, "hidden", "soft", False, False)
    for x in np.arange(min(q[0] for q in d.DECK_RING) + 0.1, OUT, 0.6):
        if x0 - 0.1 < x < x1 + 0.1:
            cut = shape.intersection(LineString([(t1, x), (3, x)]))
        else:
            cut = shape.intersection(LineString([(-8, x), (3, x)]))
        for part in getattr(cut, "geoms", [cut]):
            if part.geom_type == "LineString" and part.length > 0.4:
                (a, _), (b, _) = part.coords[0], part.coords[-1]
                a, b = min(a, b), max(a, b)
                v.box(a + 0.05, x - 0.024, b - 0.03, x + 0.024, "thin", "timber")
    bays = [d.STORE_FRONT, *([d.STEEL_T] if d.STEEL_T is not None else []), d.STORE_BACK]
    for x in np.arange(x0 + 0.024, x1, 0.3):
        for a, b in zip(bays, bays[1:]):
            v.box(a, x - 0.024, b, x + 0.024, "thin", "timber")
    if d.JOINED:
        v.box(d.STORE_BACK, x0, t1 - d.STORE_WALL, x1, "edge", "board")
    if d.STEEL_T is not None:
        v.box(d.STEEL_T - d.HEB["wide"] / 2, d.STEEL_ENDS[0], d.STEEL_T + d.HEB["wide"] / 2, d.STEEL_ENDS[1], "edge", p.STEEL)
        v.text((d.STEEL_T, d.ROOM_OUT[0] - 0.7), "SB1", 1.6, shift=(4.8, 0), face="B", color=BLUE, back=True)
        v.box(d.STEEL_T - 0.074, d.ROOM_OUT[0] + 0.02, d.STEEL_T + 0.074, x1 - 0.02, "edge", "board")
        v.text((d.STEEL_T, x1 - 0.9), "svill på veggen\ntil pumperommet", 1.5, "l", shift=(4.8, 0), color=BLUE, back=True)
    v.box(t0 + 0.055, x0, t0 + 0.145, x1, "edge", "board")
    for name, a, b in d.BEAMS:
        v.box(a[1] - 0.05, a[0], b[1] + 0.05, b[0], "edge", "board")
    for a, b in d.EDGES:
        q = LineString([(a[1], a[0]), (b[1], b[0])]).buffer(0.05, cap_style=2)
        v.shape(q.exterior.coords[:-1], "edge", "board")
    for name, x, t in d.NUMBERED:
        v.box(t - 0.05, x - 0.05, t + 0.05, x + 0.05, "edge", "wall")
        v.text((t, x), name, 1.6, shift=(4.6, 2.2), face="B", color=BLUE, back=True)
    v.line([(-0.3, -OUT), (-0.3, OUT)], "cut")
    v.text((0.35, 0.6), "hytte", 2.2, angle=90)
    v.chain([(t, OUT) for t in ((t0, d.STEEL_T, -WALL) if d.JOINED and d.STEEL_T is not None else (t0, t1, d.POSTS[0][2], -WALL))], 5, 1.9)
    v.title((-5.45, 3.4), "Bjelkeplan", shift=(-30, 14))
    rows = [["Del", "Dimensjon", "Senteravstand", "Spenn"], ["Bjelker over bod", "48 x 148 C24 imp.", "300", f"{num(d.STORE_SPAN)} m"], *([["Stålbjelke SB1", f"{d.HEB_NAME} S355, varmforsinket", "–", f"{num(d.SB1['span'])} m"]] if d.SB1 else []), ["Bjelker ellers", "48 x 148 C24 imp.", "600", f"inntil {num(d.DECK_SPAN)} m"], ["Drager over porter DR1", "90 x 180 GL30c, behandlet", "–", f"{num(d.DOOR_SPAN - 0.1)} m"], ["Dragere TD1 og TD2", "2 stk. 48 x 198 C24 imp.", "–", f"inntil {num(d.POST_GAP)} m"], ["Kantbjelker mellom ytre stolper", "2 stk. 48 x 198 C24 imp.", "–", f"inntil {num(d.EDGE_SPAN)} m"], ["Stolper S1 og S2", "98 x 98 C24 imp. i stolpesko", "–", "høyde etter terrenget, se G-30"]]
    low = s.table(214, 278, [46, 56, 34, 40], rows, 1.9, 5.0)
    low = s.notes(214, low - 6, 180, "Merknader", [
        f"Laster: egenlast {num(d.DEAD_DECK, 1)} og nyttelast {num(d.LIVE_DECK, 1)} kN/m². Snø {num(d.SNOW, 1)} kN/m² er mindre enn nyttelasten og regnes ikke samtidig med full last.",
        "Bjelkene over boden henger i bjelkesko på DR1" + (", ligger på nedre flens av SB1 med kloss boltet i steget, og henger på en 48 x 148 boltet i bakveggen med M12 c/c 600." if d.JOINED and d.SB1 else " og ligger på svill på bakveggen.") + f" De faller {mm(d.FALL)} mm mot sjøen.",
        *(["SB1 ligger på vestveggen og på hjørnet av pumperommet. Overkant er 20 mm under overkant bjelker, så taktroa ikke hviler på stålet. Videre mot øst ligger bjelkene på svill 48 x 148 på bakveggen i pumperommet."] if d.SB1 else []),
        "Kantbjelken under rekkverket er dobbel. Rekkverksstolper for 1,0 kN/m vannrett linjelast i topp, c/c høyst 1,2 m.",
        "Ved siden av boden bæres terrassen av TD1, 0,45 m foran glassfronten" + (", som ender på bodveggene. Da blir det ingen gjennomføringer i ringmuren der." if d.JOINED else ". Terrassen festes ikke i hytta, så det blir ingen gjennomføringer i ringmuren."),
        "Alt beslag og alle skruer i A4 på grunn av sjøluft.",
        "Badestamp er ikke regnet inn i denne terrassen."], 1.85)
    low = s.notes(214, low - 4, 180, "Trapp til terrenget", [f"På østsida (A-12): ca. {num(DROP)} m ned til terrenget, {STEPS} opptrinn à {mm(STEP)} mm, inntrinn 280 mm, bredde {num(d.PLAN['deck']['stair']['width'], 1)} m, håndløper på begge sider. Endelig høyde bestemmes når terrenget er ferdig."], 1.85)
    s.north(24, 40, NORTH)
    s.bar(50, 16, 50, 1, 5)
    return s


def numbers(book):
    s = book.sheet("B-10", "Beregninger, foreløpig kontroll")
    s.write(18, 274, "Foreløpig kontroll av bæring og varmetap", 4.0, face="B")
    s.write(18, 268, "Overslag for å velge dimensjoner som holder. Erstatter ikke konstruktørens beregning.", 2.1, color=RED)
    rows = [["Last", "Verdi", "Grunnlag"], ["Snø på mark", f"{num(d.SNOW_GROUND, 1)} kN/m²", "Veiledende tabell for Søgne, ikke kontrollert mot standarden"], ["Snø på tak, form 0,8", f"{num(d.SNOW, 1)} kN/m²", f"NS-EN 1991-1-3, {SLOPE_TEXT} sadeltak"], ["Egenlast tak", f"{num(d.DEAD_ROOF)} kN/m²", "Lett tekking, 250 mm isolasjon, panel"], ["Nyttelast hems / terrasse", f"{num(d.LIVE_LOFT, 1)} / {num(d.LIVE_DECK, 1)} kN/m²", "Boligrom / balkong"], ["Vindtrykk", f"{num(d.WIND, 1)} kN/m²", "Antatt, åpen kyst. Ingen kilde"], ["Jord mot vegg", "19 kN/m³, K = 0,5", "Antatt, hviletrykk, 10 kN/m² på terreng"], ["Bæreevne i grunnen", "150 kPa", "Antatt, må bekreftes"]]
    s.table(18, 262, [44, 34, 92], rows, 1.9, 4.8)
    rows = [["Bjelke", "Dimensjon", "Spenn", "Last (brudd)", "Bøyning", "Skjær", "Nedbøyning", "Grense"]]
    for c in d.CHECKS:
        rows.append([c["name"], c["size"], f"{num(c['span'])} m", f"{num(c['load'])} kN/m", f"{c['bend']:.0%}".replace("%", " %"), f"{c['shear']:.0%}".replace("%", " %"), f"{num(c['sag'], 1)} mm", f"{num(c['limit'], 1)} mm"])
    low = s.table(18, 214, [66, 38, 18, 26, 18, 16, 24, 20], rows, 1.9, 4.8, align="llrrrrrr")
    rows = [["Stolper og overganger", "Dimensjon", "Kraft (brudd)", "Utnyttet"]]
    for name, size, load, use in d.COLUMNS:
        rows.append([name, size, f"{num(load, 0)} kN", f"{use:.0%}".replace("%", " %")])
    rows.append(["Bjelke HB1 over gangen", "140x225 GL30c", f"{num(d.POST_LOFT, 0)} kN punktlast", f"{d.HEADER_USE:.0%}".replace("%", " %")])
    rows.append(["Sperrepar over hems, strekk i bjelke", "48x198 + 48x148", f"{num(d.THRUST, 1)} kN per 0,4 m", "skjøt må regnes"])
    low = s.table(18, low - 7, [66, 38, 40, 32], rows, 1.9, 4.8, align="llrr")
    rows = [["Betong og grunn", "Resultat", "Valgt"], [f"Bakvegg i bod, fri støttemur, {num(d.STEM)} m jord", f"{num(d.STEM_MOMENT, 0)} kNm/m, {num(d.STEM_STEEL, 0)} mm²/m", "Ø12 c200 = 565 mm²/m"], ["Stripefundament under langvegg", f"{num(d.STRIP_LOAD, 0)} kN/m, {num(d.STRIP_LOAD / 0.5, 0)} kPa", "500 x 200 mm"], ["P1 på bakveggen i boden", f"{num(d.POST_FRONT, 0)} kN, {num(d.POST_WALL, 0)} kPa under plata", "vegg og plate 200 mm"] if d.JOINED else ["F1 under P1", f"{num(d.POST_FRONT, 0)} kN, {num(d.POST_FRONT / 0.72, 0)} kPa", "800 x 900 x 300 mm"]]
    if d.SB1:
        rows.append(["SB1 på hjørnet av pumperommet", f"{num(d.STEEL_END, 0)} kN, {num(d.CORNER_WALL, 0)} kPa under plata", f"vegg {mm(d.ROOM_WALL)}, plate 200 mm"])
    rows.append([f"Oppdrift på tom tank, sjø ved c+{num(d.SURGE_FUTURE)}", f"{num(d.UPLIFT, 1)} kN", "fire beslag, 5 kN hver"])
    s.table(18, low - 7, [66, 56, 54], rows, 1.9, 4.8)
    x = 258
    rows = [["Varmetap", "Beregnet U", "Krav"], *[[k, num(v[0]), num(v[1])] for k, v in d.U.items()], ["Vindu og dør", "velges", "1,20"]]
    low = s.table(x, 262, [60, 40, 40], rows, 1.9, 4.8, align="lrr")
    g0, g1 = d.mean_grade(False), d.mean_grade(True)
    rows = [["Høyde over snitt terreng", "Bare hytta", "Med bod", "Grense"], ["Møne", f"{num(d.RIDGE - g0)} m", f"{num(d.RIDGE - g1)} m", "5,0 m"], ["Gesims", f"{num(d.EAVE - g0)} m", f"{num(d.EAVE - g1)} m", "3,5 m"]]
    low = s.table(x, low - 7, [54, 32, 32, 32], rows, 1.9, 4.8, align="lrrr")
    s.notes(x, low - 7, 148, "Ikke regnet, må gjøres av konstruktør", [
        ("Vind på hele bygget: velting, glidning, sug på takutstikk, og forankring av taket.", RED),
        ("Avstivning på tvers når glassfronten ikke kan ta krefter.", RED),
        ("Skråningen mot veien, med trafikklast (geotekniker).", RED),
        ("Velting og glidning av boden, og vanntrykk ved stormflo.", RED),
        (f"Knutepunkter: P1–{'bodvegg' if d.JOINED else 'F1'}, P2–HB1, {'SB1–vegg, ' if d.SB1 else ''}sperre–drager, skjøt i hemsbjelker, rekkverk.", RED),
        ("Skjev snølast, og snø som glir ned på terrassen.", RED),
        ("Brann: bæreevne R 15–30 etter brannklasse.", RED),
        ("Fukt: drager gjennom glassfronten og lav terskel.", RED)], 1.9)
    s.notes(x, 162, 148, "Metode", [
        "Trebjelker etter NS-EN 1995-1-1: fritt opplagt, klimaklasse 1–2, kmod 0,8–0,9, materialfaktor 1,25 (heltre) og 1,15 (limtre). Lastfaktorer 1,2 og 1,5.",
        "Nedbøyning er uten kryp. Grenser: L/200 for sperrer, L/300 for dragere, L/250 for gulv.",
        "U-verdier etter NS-EN ISO 6946 (snitt av øvre og nedre grense) og NS-EN ISO 13370, jord 2,0 W/mK."], 1.9)
    return s


def quantities(book):
    s = book.sheet("M-10", "Mengder")
    s.write(18, 274, "Mengder for prising", 4.0, face="B")
    s.write(18, 268, "Regnet ut fra tegningene, uten svinn. Grunnarbeidet kan endre seg mye etter innmåling og prøvegroper.", 2.1, color=RED)
    ring = 2 * (2 * (OUT - 0.218) + LONG + 2 * WALL - 0.436)
    slab = (2 * (OUT - 0.368)) * (LONG + 2 * (WALL - 0.368))
    x0, t0, x1, t1 = d.STORAGE
    long, deep = x1 - x0, t1 - t0
    under = min(x1, OUT) - max(x0, -OUT) if d.JOINED else 0.0  # so much of its back wall is the ring wall of the cabin
    piers = (long - 0.4 - sum(b - a for a, b in d.STORE_DOORS)) * 0.2
    high = d.STORE_TOP - d.STORE
    walls = (2 * deep + long - 0.4) * 0.2 * high + piers * high + under * 0.2 * (d.SLAB - d.STORE_TOP)  # m3
    inner = (d.ROOM[2] - d.ROOM[0]) + (d.ROOM[3] - d.ROOM[1]) + d.ROOM_WALL  # m along the inner walls of the tank room
    walls += inner * d.ROOM_WALL * high - (d.ROOM_DOOR[1] - d.ROOM_DOOR[0]) * (d.LINTEL[1] - d.SILL) * d.STORE_WALL
    ring -= under
    pads = 2 * 0.36 * 0.3 + (0 if d.JOINED else 0.8 * 0.9 * 0.3)
    windows = sum((h["to"] - h["from"]) * (h["head"] - h["sill"]) for _, h in d.OPENINGS)
    entrance = sum((h["to"] - h["from"]) * (h["head"] - h["sill"]) for _, h in d.OPENINGS if h.get("door"))
    sides = 2 * (LONG + 2 * WALL) * (p.under(OUT) + 0.03)
    gables = 2 * 2 * OUT * (p.under(OUT) + 0.03 + OUT * d.SLOPE / 2)
    glass = d.FRONT * (d.crown(d.FRONT) + d.crown(0))
    slope = 2 * (OUT + d.OVER_SIDE) / d.COS * (LONG + 2 * WALL + d.OVER_FRONT + d.OVER_BACK)
    rafters = 2 * len(d.RAFTERS) * (OUT + d.OVER_SIDE) / d.COS
    store_deck = long * deep
    deck = p.area(d.DECK_RING)
    left = [["Grunnarbeid", "Mengde", "Enhet"], ["Riving av dagens hytte (sett ovenfra)", num(g.TODAY.area, 0), "m²"], ["Graving, fast mål", num(g.G["dig"], 0), "m³"], ["Tilbakefylling rundt bygg", num(g.G["back"], 0), "m³"], *([["Tilbakefylling under stua, komprimert pukk", num(g.G["under"], 0), "m³"]] if g.G["under"] > 1 else []), ["Pukk under gulv i hytta, 200 mm", num(slab * 0.2 + 0.0, 1), "m³"], ["Pukk under bod, 150 mm", num(long * (deep + 0.3) * 0.15, 1), "m³"],
            ["Drensrør Ø110 med kummer", num(g.G["drain"], 0), "m"], ["Overvannsrør Ø110", num(g.G["rain"], 0), "m"], ["Steinfylt renne ved foten av skråningen", num(g.G["ditch"], 0), "m"], ["Skråning, flate som sikres og plantes til", num(g.FACTS["bank area m2"], 0), "m²"], ["Heller foran bod", num((long - 0.4) * 1.35, 1), "m²"], ["Heller ved inngang og terrassedør", num(sum((b - a) * (f - max(e, max(q[1] for q in d.DECK_RING) if a < 0 else e)) for a, e, b, f in d.PLAN["paving"]), 1), "m²"],
            ["Betong hytte", "", ""], ["Stripefundament 500 x 200", num(ring * 0.1, 1), "m³"], ["Ringmur 200 mm", num(ring * 0.2 * 0.88, 1), "m³"], ["Plate 100 mm med fortykkelser", num(slab * 0.1 + sum(q[3] - q[1] for q in (d.WEST_WALL, d.EAST_WALL)) * 0.5 * 0.1, 1), "m³"], ["Punktfundamenter F2" if d.JOINED else "Punktfundamenter F1, F2", num(pads, 1), "m³"], ["EPS i gulv, 250 mm", num(slab, 0), "m²"], ["Radonsperre", num(2 * OUT * (LONG + 2 * WALL), 0), "m²"], ["Armering, ca. 80 kg/m³ i fundament, nett i plate", num((ring * 0.1 + ring * 0.176) * 80 + slab * 3.0 * 1.15, 0), "kg"],
            ["Betong bod", "", ""], ["Plate 200 mm", num(long * (deep + 0.3) * 0.2, 1), "m³"], ["Vegger 200 mm, og 150 mm rundt pumperommet", num(walls, 1), "m³"], ["Armering, ca. 110 kg/m³", num((long * (deep + 0.3) * 0.2 + walls) * 110, 0), "kg"], ["Membran og XPS mot jord", num((2 * deep + long) * 1.9, 0), "m²"], *([["XPS og fibersement innvendig på bakveggen", num((long - 0.4) * high, 0), "m²"], ["XPS og fibersement i pumperommet", num(2 * (d.ROOM[2] - d.ROOM[0] + d.ROOM[3] - d.ROOM[1]) * high, 0), "m²"]] if d.JOINED else [])]
    s.table(18, 262, [86, 30, 14], left, 1.9, 4.7, align="lrl")
    right = [["Bygg", "Mengde", "Enhet"], ["Yttervegg, netto uten åpninger", num(sides + gables - windows - glass, 0), "m²"], ["Kledning, samme flate", num(sides + gables - windows - glass, 0), "m²"], ["Takflate", num(slope, 0), "m²"], ["Sperrer 48 x 198 C24", num(rafters, 0), "m"], ["Mønedrager 140 x 405 GL30c", num(d.POST_T + 0.27 + d.OVER_FRONT, 1), "m"], ["HB1 140 x 225 GL30c", num(EAST_X - WEST_X + 0.2, 1), "m"], ["Stolper P1, P2, P3", "4", "stk."],
             ["Hemsbjelker 48 x 148 C24", num(len(d.JOISTS) * (2 * OUT - 0.16), 0), "m"], ["Hemsgulv", num(d.AREA["loft"], 0), "m²"], ["Innervegger 100 mm (uten dører)", num(sum(max(q["box"][2] - q["box"][0], q["box"][3] - q["box"][1]) for q in d.PLAN["partitions"]) * d.CEILING - INNER_DOORS * 0.8 * 2.1, 0), "m²"], ["Parkett og fliser", num(sum(p.area(q["ring"]) for q in d.PLAN["rooms"]), 0), "m²"], ["Vinduer og terrassedør", num(windows - entrance, 1), "m²"], ["Glassfront GF", num(glass, 1), "m²"], ["Ytterdør / innerdører", f"1 / {INNER_DOORS}", "stk."],
             ["Terrasse og tak over bod", "", ""], ["Terrassebord 28 x 120", num(deck, 0), "m²"], ["Bjelker 48 x 148 imp. over bod", num(math.ceil(long / 0.3) * d.STORE_SPAN + (long if d.JOINED else 0), 0), "m"], *([[f"Stål: SB1 {d.HEB_NAME}, varmforsinket", num(d.HEB["kg"] * (d.STEEL_ENDS[1] - d.STEEL_ENDS[0]), 0), "kg"]] if d.SB1 else []), ["Bjelker 48 x 148 imp. ellers", num((deck - store_deck) / 0.6 * 1.1, 0), "m"], ["Dragere 2 x 48 x 198 imp.", num(2 * (sum(math.dist(a, b) for _, a, b in d.BEAMS) + sum(math.dist(a, b) for a, b in d.EDGES)), 0), "m"], ["Drager 90 x 180 over porter", num(long, 1), "m"], ["Membran og kryssfiner over bod", num(store_deck, 0), "m²"], ["Rekkverk terrasse", num(sum(math.dist(a, b) for run in d.rails() for a, b in zip(run, run[1:])), 0), "m"], ["Trapp til terreng, trinn", str(STEPS - 1), "stk."], ["Rekkverk hems", num(2 * HALF - 0.7, 1), "m"], ["Stolpefundamenter", str(len(d.POSTS)), "stk."]]
    s.table(162, 262, [86, 30, 14], right, 1.9, 4.7, align="lrl")
    way = lambda name: sum(math.dist(a[:2], b[:2]) for a, b in zip(d.PIPES[name][1], d.PIPES[name][1][1:]))
    thick, thin = (sum(way(name) for name, (size, _) in d.PIPES.items() if (size > 0.1) == big) for big in (True, False))
    pumped = sum(math.dist(a, b) for a, b in zip(d.PUMP[1], d.PUMP[1][1:]))
    s.table(306, 196, [72, 18, 10], [["Spillvann og pumperom", "Mengde", "Enhet"], ["Rør Ø110 under gulv og fra annekset", num(thick, 0), "m"], ["Rør Ø75", num(thin, 0), "m"], ["Pumpeledning PE 50 PN 10 til veien", num(pumped, 0), "m"], ["Vannrør PE 32 i samme grøft", num(pumped, 0), "m"], ["Varmekabel og XPS over grunne rør", num(way("annex") - 7, 0), "m"], [f"Tank {num(d.TANK_M3)} m³ under innløpet", "1", "stk."], ["Kvernpumpe med styring og alarm", "1", "stk."], ["Tett isolert dør til pumperommet", "1", "stk."]], 1.9, 4.7, align="lrl")
    s.notes(306, 262, 100, "Ikke med", ["Tilkobling til kommunens ledning", "Elektro, ventilasjon og varme", "Ovn og pipe", "Kjøkken, bad og innredning", "Sprengning (avhenger av fjelldybde)", "Veiadkomst, rigg og stillas", "Prosjektering, søknad og oppmåling", "Reparasjon av vei og hage etterpå"], 1.9)
    s.notes(306, 218, 100, "Bruk", ["Mengdene passer for et første prisoverslag fra entreprenør. Bestill ikke materialer etter denne lista før tegningene er kontrollert og godkjent."], 1.9, "")
    return s


MAKERS = {"A-10": main_floor, "A-11": loft, "A-12": store, "A-20": section_a, "A-21": sections_across, "A-30": fronts, "A-40": roof, "A-50": openings, "A-60": details, "A-61": details_store, "K-10": loft_frame, "K-20": roof_frame, "K-30": deck_frame, "B-10": numbers, "M-10": quantities}
