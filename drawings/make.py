# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "shapely", "contourpy", "ezdxf", "reportlab"]
# ///
"""From the plan file to a checked set of drawings.

    uv run drawings/make.py                           a draft, compared with the last issue
    uv run drawings/make.py --pictures                the same, with pictures from the 3D model
    uv run drawings/make.py --issue "Hva er endret"   a numbered issue that is never overwritten: P1, P2 ...

The sizes come from blender/new_cabin.json. See README.md.
"""
import argparse
import datetime
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True
PLAN = Path(os.environ.get("CABIN_PLAN", HERE.parent / "blender/new_cabin.json"))
STORE = Path(os.environ.get("CABIN_DRAWINGS", Path.home() / "cabin-renders/drawings"))
PICTURES = ["terrace", "arrival", "living", "rooms"]  # views in blender/build_scene.py
ACCEPTED = "BRYTER REGEL"

# how the numbers from design.facts() are written on the front page: name, unit, decimals
NAMES = {"length outside": ("Utvendig lengde", "m", 2), "width outside": ("Utvendig bredde", "m", 2), "floor area m2": ("Innvendig areal", "m²", 1), "footprint m2": ("Fotavtrykk av veggene", "m²", 1), "deck m2": ("Terrasse", "m²", 1),
         "storage m2": ("Bod", "m²", 1), "tank room m2": ("Pumperom", "m²", 1), "tank m3": ("Tank i pumperommet", "m³", 2), "room height": ("Romhøyde i hovedetasjen", "m", 2), "storage headroom": ("Høyde i boden", "m", 2), "hems m2": ("Hems", "m²", 1), "hems height": ("Høyde på hemsen", "m", 2), "floor above sea": ("Gulvhøyde c+", "m", 2), "deck above sea": ("Terrassehøyde c+", "m", 2),
         "storage floor above sea": ("Bodgulv c+", "m", 2), "ridge above sea": ("Møne c+", "m", 2), "eaves above sea": ("Gesims c+", "m", 2), "roof pitch": ("Takvinkel", "°", 1), "cabin to boundary": ("Hytte til eiendomsgrense", "m", 2),
         "bank to boundary": ("Skråningen til eiendomsgrense", "m", 2), "bank height behind": ("Høyden på skråningen mot veien", "m", 1), "cabin to building line": ("Hytte til byggegrense", "m", 2), "storage to building line": ("Bod til byggegrense", "m", 2), "dug m3": ("Graving", "m³", 0)}
# parts of the plan where a change shows no number above
PARTS = {"partitions": "Innervegger er flyttet", "openings": "Vinduer og dører er flyttet eller endret", "furniture": "Møbleringen er endret", "deck": "Terrassen er endret", "place": "Uteplassen med tak er ny", "bank": "Skråningen bak hytta er endret", "storage": "Boden er endret",
         "ladder": "Stigen er flyttet", "stove": "Ovnen er flyttet", "paving": "Hellene er endret", "walk": "Stien og trappa på østsida er endret", "front": "Glassfronten er endret", "overhang": "Takutstikkene er endret", "chimney": "Pipa er endret", "pipes": "Avløpsplanen er endret", "rail": "Rekkverkshøyden er endret"}

# what is in the plan but not yet on the sheets. Nothing can be issued before it is drawn and taken out here
NOT_DRAWN = ["the roofed place outdoors with its fireplace, deck and stairs (`place` in the plan) is only an outline on the site plan: it needs a plan, sections, facades, a roof and foundations of its own, and the ground plans its digging",
             "the roofs are covered with black steel pans, which the facades, the roof plan and the details do not show",
             "the drain from the annex starts at its toilet and hangs under the floor as far as the outer wall (`under_floor` in the plan), which the pipe sheets do not show",
             "the path from the yard behind down to the front door (`arrival` in the plan) is on no sheet: draw it on the ground plans and the site plan",
             "the path and the steps on the east side are in the plan but on no sheet: draw them on A-12, V-20, the ground plans and the facades, and take away the stone slope behind the yard",
             "the roof over the storage is a concrete slab in the plan, but joists, a girder and the steel beam SB1 on A-12, the sections, the details, the framing plan, the loads on the ground, the quantities and V-20"]


def last_issue():
    done = [(int(m[1]), q) for q in STORE.glob("P*") if (m := re.fullmatch(r"P(\d+)", q.name)) and (q / "record.json").exists()]
    if not done:
        return 0, None
    number, folder = max(done)
    return number, json.loads((folder / "record.json").read_text())


def differences(old, new):
    """Every number that is not the same: (name, before, after)."""
    out = []
    for name in dict.fromkeys([*old, *new]):
        a, b = old.get(name), new.get(name)
        if a == b or (isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(a - b) < 0.004):
            continue
        out.append((name, a, b))
    return out


def in_norwegian(changes, before, plan, rooms):
    from sheet import num

    out, told = [], set()
    for name, a, b in changes:
        if name == "ground":
            out.append("Dagens terreng er nå målt inn på stedet." if b == "innmålt" else "Dagens terreng er igjen hentet fra 2013.")
        elif name in NAMES and b is not None:
            label, unit, digits = NAMES[name]
            if a is None:
                out.append(f"{label}: nytt, {num(b, digits)} {unit}.")
            elif num(a, digits) != num(b, digits):
                out.append(f"{label}: fra {num(a, digits)} til {num(b, digits)} {unit}.")
        elif name.startswith("room: "):
            label = name[6:-3]
            label = rooms.get(label, label)
            out.append(f"{label}: ny, {num(b, 1)} m²." if a is None else f"{label}: utgår." if b is None else f"{label}: fra {num(a, 1)} til {num(b, 1)} m².")
        elif name.startswith("opening "):
            words = lambda v: re.sub(r"(\d)\.(\d)", r"\1,\2", v).replace("sill", "brystning").replace("pcs", "stk")
            told.add("openings")
            out.append(f"{name[8:]}: ny, {words(b)}." if a is None else f"{name[8:]}: utgår." if b is None else f"{name[8:]}: fra {words(a)} til {words(b)}.")
    for part, text in PARTS.items():
        if before.get(part) != plan.get(part) and part not in told:
            out.append((text if part in before else text.rsplit(" er ", 1)[0] + " er ny") + ".")
    return out


def draw(folder, info, wanted=(), cad=True):
    """Draws the sheets. Returns what every sheet holds, as a hash, and the texts that lie on top of each other."""
    import ground_sheets as g
    import house_sheets as h
    import pipe_sheets as q
    import sheet

    makers = {"A-00": h.front, "G-10": g.situation, "G-20": g.digging, "G-30": g.foundations, "G-40": g.ground_sections, "G-50": g.drains, "V-10": q.overview, "V-11": q.under_floor, "V-20": q.tank_room, **h.MAKERS}
    listed = {code: scale for code, _, scale in h.CONTENTS}
    assert list(makers) == list(listed), "the list on the front page is not the same as the sheets"
    if cad:
        (folder / "dxf").mkdir(parents=True, exist_ok=True)
    book = sheet.Book(folder / "tegninger.pdf", info)
    prints, faults = {}, []
    for code, make in makers.items():
        if wanted and code not in wanted:
            continue
        page = make(book)
        faults += [f"{code}: {fault}" for fault in page.finish(folder / "dxf" if cad else None)]
        if (page.scale or "–") != listed[code]:
            faults.append(f"{code}: the front page says {listed[code]}, the sheet {page.scale}")
        prints[code] = page.fingerprint()
    book.close()
    return prints, faults


def check_cad(folder, d):
    """Opens every CAD file again and measures in it."""
    import ezdxf

    faults, corners, count = [], {}, 0
    for file in sorted((folder / "dxf").glob("*.dxf")):
        count += 1
        doc = ezdxf.readfile(file)
        audit = doc.audit()
        if audit.errors or audit.fixes:
            faults.append(f"{file.name}: {len(audit.errors)} errors, {len(audit.fixes)} repairs")
        lines = [[(q[0], q[1]) for q in ([e.dxf.start, e.dxf.end] if e.dxftype() == "LINE" else e.get_points())] for e in doc.modelspace() if e.dxftype() in ("LINE", "LWPOLYLINE")]
        corners[file.stem] = {(round(x, 4), round(y, 4)) for line in lines for x, y in line}, {round(max(q[v] for q in line) - min(q[v] for q in line)) for line in lines for v in (0, 1)}
    long, wide = round(1000 * (d.LONG + 2 * d.WALL)), round(2000 * d.OUT)
    for code, sizes in {"A-10": (long, wide), "A-21": (wide,), "K-20": (long,), "A-12": (round(1000 * (d.STORAGE[2] - d.STORAGE[0])), round(1000 * (d.STORAGE[3] - d.STORAGE[1])))}.items():
        if code in corners:
            faults += [f"{code}.dxf has no line of {size} mm" for size in sizes if not any(abs(size - q) <= 1 for q in corners[code][1])]
    if "G-30" in corners:  # the points a surveyor would use, worked out again from the address point
        for x in (-d.OUT + 0.068, d.OUT - 0.068):
            for t in (-d.WALL + 0.068, d.LONG + d.WALL - 0.068):
                e, n = (float(q) for q in d.world(x, t))
                off = min(math.hypot(a - e - d.scene["property"]["easting"], b - n - d.scene["property"]["northing"]) for a, b in corners["G-30"][0])
                if off > 0.001:
                    faults.append(f"G-30.dxf: the corner at {x:.2f}, {t:.2f} is {off * 1000:.0f} mm off")
    return count, faults


def pictures(folder):
    """Pictures of the same plan from the 3D model, one Blender at a time. Returns what in the model is not as the plan says, see check_model.py."""
    folder.mkdir(parents=True, exist_ok=True)
    scripts = [part for file in ("blender/build_scene.py", "drawings/check_model.py") for part in ("--python", str(HERE.parent / file))]
    done = subprocess.run(["blender", "-b", "--python-exit-code", "3", *scripts, "--", "--variant", "new", "--view", ",".join(PICTURES), "--width", "1600", "--samples", "48", "--out", str(folder / "VIEW.png")], stdout=subprocess.PIPE, text=True)
    said = [line for line in done.stdout.splitlines() if line.startswith(("MEASURED ", "MODEL "))]
    missing = [view for view in PICTURES if not (folder / f"{view}.png").exists()]
    if done.returncode or not said or missing:
        print(done.stdout[-3000:])
        raise SystemExit("Blender stopped before the pictures were made and checked")
    print("PICTURES", len(PICTURES), "from the 3D model;", said[0].removeprefix("MEASURED "))
    return [f"3D model: {line.removeprefix('MODEL ')}" for line in said[1:]]


def main():
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--issue", metavar="WHAT", help="make a numbered issue; WHAT is written on the front page, in Norwegian")
    ask.add_argument("--anyway", action="store_true", help="issue it even if a rule is broken; the front page then says which")
    ask.add_argument("--only", default="", metavar="CODES", help="draw only these sheets, such as A-10,A-50; not for an issue")
    ask.add_argument("--pictures", action="store_true", help="also make pictures from the 3D model")
    ask.add_argument("--check", action="store_true", help="only check the rules and list what has changed, draw nothing")
    opts = ask.parse_args()
    if opts.issue and opts.only:
        ask.error("an issue is always the whole set")

    import design as d
    import ground_sheets as g
    import parts as p

    number, before = last_issue()
    facts = g.FACTS
    broken = [q for q in d.rules(facts) if not q[1]]
    print("RULES")
    for name, _, text, note in broken:
        print(f"  BROKEN  {name}: {text}" + (f"  ({note})" if note else ""))
    print(f"  {len(d.rules(facts)) - len(broken)} of {len(d.rules(facts))} are met")
    plan = json.loads(PLAN.read_text())
    if before:
        before["facts"].setdefault("room height", before["plan"].get("ceiling"))  # the first issues did not note it
    changes = differences(before["facts"], facts) if before else []
    if before:
        print(f"CHANGED SINCE P{number}")
        for name, a, b in changes:
            print(f"  {name}: {a} -> {b}")
        moved = [k for k in dict.fromkeys([*before["plan"], *plan]) if before["plan"].get(k) != plan.get(k) and k != "note"]
        print(f"  parts of the plan that differ: {', '.join(moved)}" if moved else "  the plan is the same")
    if opts.check:
        return 1 if broken else 0

    name = f"P{number + 1}" if opts.issue else "Utkast"
    info = {"title": f"Ny hytte Kalsneset 27 – tegninger, {name}", "status": "FORELØPIG – IKKE FOR BYGGING", "warning": "Skal kontrolleres av landmåler, konstruktør og ansvarlig prosjekterende før bruk. Se A-00.",
            "project": "Ny hytte, Kalsneset 27", "place": "Gnr. 437 bnr. 109, Kristiansand", "builder": "Riving av hovedhytte, nybygg med bod under terrasse", "heights": f"±0,000 = {p.above(0)} (NN2000, ikke innmålt)",
            "date": datetime.date.today().strftime("%d.%m.%Y"), "issue": name, "edition": f"Foreløpig utgave {name}" if opts.issue else "Utkast, ikke utgitt ennå", "changes title": f"Endret siden P{number}" if before else "Utgaver", "changes": ["Ingen utgave er laget ennå."]}
    wanted = {q.strip().upper() for q in opts.only.split(",") if q.strip()}
    STORE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=STORE, prefix="making-") as making:
        folder = Path(making) / "set"
        folder.mkdir()
        prints, _ = draw(folder, info, cad=False)  # once to see which sheets differ, then again with the list on the front page
        redrawn = [code for code in prints if code != "A-00" and before and before["sheets"].get(code) != prints[code]]
        if before:
            told = in_norwegian(changes, before["plan"], plan, p.ROOMS)
            room = 9
            info["changes"] = [*([opts.issue] if opts.issue else []), *told[:room], *([f"… og {len(told) - room} mål til, se tegningene."] if len(told) > room else []), f"Tegninger som er endret: {', '.join(redrawn)}." if redrawn else "Ingen andre tegninger er endret."]
        elif opts.issue:
            info["changes"] = [f"P1: {opts.issue}"]
        info["changes"] += [(f"{ACCEPTED}: {q[0]}" + (f" ({q[2]})" if q[2] else ""), "#b3202c") for q in broken]
        prints, faults = draw(folder, info, wanted)
        faults += NOT_DRAWN
        count, wrong = check_cad(folder, d)
        print(f"DRAWN  {len(prints)} sheets, {count} CAD files" + (f"; different from P{number}: {', '.join(redrawn) or 'none'}" if before else ""))
        for q in [*faults, *wrong]:
            print("  LOOK AT", q)
        stop = faults or wrong or (broken and not opts.anyway)
        if opts.pictures and not (opts.issue and stop):
            wrong = pictures(folder / "pictures")
            for q in wrong:
                print("  LOOK AT", q)
            stop = stop or wrong
        if opts.issue and stop:
            print("NOT ISSUED: fix the points above" + (", or add --anyway for a broken rule" if broken and not opts.anyway else ""))
            return 1
        (folder / "plan.json").write_text(PLAN.read_text())
        (folder / "record.json").write_text(json.dumps({"issue": name, "date": info["date"], "note": opts.issue or "", "facts": facts, "sheets": prints, "broken": [q[0] for q in broken], "plan": plan}, ensure_ascii=False, indent=1))
        (folder / "tegninger.pdf").rename(folder / f"tegninger-{name}.pdf")
        with zipfile.ZipFile(folder / f"cad-{name}.zip", "w", zipfile.ZIP_DEFLATED) as z:
            for file in sorted((folder / "dxf").glob("*.dxf")):
                z.write(file, file.name)
        shutil.rmtree(folder / "dxf")
        home = STORE / (name if opts.issue else "draft")
        if not opts.issue and home.exists():
            shutil.rmtree(home)
        folder.rename(home)
    print("SAVED ", home)
    return 1 if broken or faults or wrong else 0


if __name__ == "__main__":
    sys.exit(main())
