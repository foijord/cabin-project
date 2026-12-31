"""Puts names and sizes on the pictures of the new cabin: the three floor plans on one sheet, the slice through it, or the pipes in the ground.

uv run --no-project --with pillow --with numpy python blender/label_plan.py PLAN.png HEMS.png STORAGE.png OUT.png
uv run --no-project --with pillow --with numpy python blender/label_plan.py SECTION.png OUT.png
uv run --no-project --with pillow --with numpy python blender/label_plan.py pipes.png OUT.png            (with pipes-only.png and pipes.json beside it)
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import new_cabin as nc
import new_site

P = {k: np.array(v[:2]) for k, v in json.loads((Path(__file__).resolve().parent / "site.json").read_text())["points"].items()} | {k: v[:2] for k, v in new_site.corners().items()}
TODAY = {k: v[2] for k, v in json.loads((Path(__file__).resolve().parent / "site.json").read_text())["points"].items()}  # heights above the sea
across = (P["MNE"] - P["MNW"]) / np.linalg.norm(P["MNE"] - P["MNW"])
inland = np.array([across[1], -across[0]])
SEA = float((P["MN"] - P["FNE"]) @ inland) - nc.WALL  # where t = 0 lies in the plan
INK, SOFT, RED = (24, 27, 31), (88, 94, 102), (176, 32, 38)


def font(size, weight="Bold"):
    path = subprocess.run(["fc-match", "-f", "%{file}", f"Noto Sans:style={weight}"], capture_output=True, text=True, check=True).stdout
    return ImageFont.truetype(path, round(size))


class Sheet:
    def __init__(self, picture, view, scale):
        """`scale` is pixels per metre on the finished sheet."""
        self.x0, y0, x1, self.y1 = nc.PLANS[view]
        self.scale = scale
        self.image = Image.open(picture).convert("RGB").resize((round((x1 - self.x0) * scale), round((self.y1 - y0) * scale)), Image.LANCZOS)
        self.pen = ImageDraw.Draw(self.image, "RGBA")

    def at(self, x, t):
        return (x - self.x0) * self.scale, (self.y1 - SEA + t) * self.scale

    def label(self, x, t, lines, size=0.30, fill=(255, 255, 255, 232)):
        """Lines of text in a white box, centred on (x, t). The first line is the name."""
        s = self.scale
        fonts = [font(size * s), *[font(size * 0.86 * s, "Regular") for _ in lines[1:]]]
        wide = max(self.pen.textlength(text, font=f) for text, f in zip(lines, fonts))
        step = [f.size * 1.28 for f in fonts]
        cx, cy = self.at(x, t)
        pad, tall = 0.11 * s, sum(step)
        self.pen.rounded_rectangle((cx - wide / 2 - pad, cy - tall / 2 - pad * 0.5, cx + wide / 2 + pad, cy + tall / 2 + pad * 0.7), radius=0.07 * s, fill=fill)
        y = cy - tall / 2
        for text, f, high in zip(lines, fonts, step):
            self.pen.text((cx, y), text, font=f, fill=INK if f is fonts[0] else SOFT, anchor="ma")
            y += high

    def note(self, x, t, text, size=0.24, fill=INK, anchor="mm"):
        self.pen.text(self.at(x, t), text, font=font(size * self.scale), fill=fill, anchor=anchor)

    def dashes(self, a, b, color=RED, wide=0.045, every=0.4):
        p, q = np.array(self.at(*a)), np.array(self.at(*b))
        n = max(1, round(np.linalg.norm(q - p) / self.scale / every))
        for k in range(n):
            self.pen.line([tuple(p + (q - p) * k / n), tuple(p + (q - p) * (k + 0.55) / n)], fill=color, width=round(wide * self.scale))

    def arrow(self, a, b, color=RED, wide=0.05):
        p, q = np.array(self.at(*a)), np.array(self.at(*b))
        u = (q - p) / np.linalg.norm(q - p)
        side, head = np.array([-u[1], u[0]]), 0.24 * self.scale
        self.pen.line([tuple(p), tuple(q - u * head * 0.8)], fill=color, width=max(2, round(wide * self.scale)))
        self.pen.polygon([tuple(q), tuple(q - u * head + side * head * 0.45), tuple(q - u * head - side * head * 0.45)], fill=color)

    def measure(self, a, b, text, off):
        """A measuring line from a to b, with the text beside it."""
        p, q = np.array(self.at(*a)), np.array(self.at(*b))
        u = (q - p) / np.linalg.norm(q - p)
        side = np.array([-u[1], u[0]]) * 0.13 * self.scale
        self.pen.line([tuple(p), tuple(q)], fill=(255, 255, 255, 255), width=round(0.035 * self.scale))
        for end in (p, q):
            self.pen.line([tuple(end - side), tuple(end + side)], fill=(255, 255, 255, 255), width=round(0.035 * self.scale))
        self.label((a[0] + b[0]) / 2 + off[0], (a[1] + b[1]) / 2 + off[1], [text], 0.27)


class Slice(Sheet):
    """The slice: positions are (t, height above the floor)."""

    def __init__(self, picture, scale, floor):
        _, self.y0, z0, y1, self.z1 = nc.SECTION
        self.scale, self.floor = scale, floor
        self.image = Image.open(picture).convert("RGB").resize((round((y1 - self.y0) * scale), round((self.z1 - z0) * scale)), Image.LANCZOS)
        self.pen = ImageDraw.Draw(self.image, "RGBA")

    def at(self, t, z):
        return (SEA - t - self.y0) * self.scale, (self.z1 - self.floor - z) * self.scale


def deck_edge(x, t):
    """Where a point of the storage, given along the front edge of the deck, lies in the plan as (x, t)."""
    along = (P["T2"] - P["T3"]) / np.linalg.norm(P["T2"] - P["T3"])
    p = P["T3"] + along * x + np.array([along[1], -along[0]]) * t - P["MN"]
    return float(p @ across), float(p @ inland) + SEA


def area(ring):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))) / 2


def plans(plan, hems, storage, out):
    scale = 100
    left, right = Sheet(plan, "plan", scale), Sheet(hems, "plan-hems", scale)
    for room in nc.PLAN["rooms"]:
        left.label(*room["label"], [room["name"], f"{area(room['ring']):.1f} m²"], room.get("size", 0.30))
    left.label(-0.8, -2.9, ["Deck", "storage and tank room below"])
    left.label(-5.35, 2.9, ["Paved corner"], 0.24)
    left.arrow((5.35, 6.4), (3.55, 6.4))
    left.label(4.9, 5.75, ["Front door"], 0.26)
    steps = new_site.STEPS
    left.label(4.6, 1.6, ["Path"], 0.22)
    left.label(4.6, (steps[0][0] + steps[-1][0]) / 2, ["Steps"], 0.22)
    left.arrow((4.6, steps[-1][0] - 0.25), (4.6, steps[-1][0] - 1.0))
    left.arrow((3.6, 13.75), (3.6, 14.35))
    left.label(2.35, 14.05, ["To the parking"], 0.24)
    left.label(-0.5, 4.55, ["Ladder to the hems"], 0.20)
    left.measure((-4.15, -nc.WALL), (-4.15, nc.LONG + nc.WALL), f"{nc.LONG + 2 * nc.WALL:.1f} m", (0, 3.6))
    left.measure((-nc.OUT, 13.0), (nc.OUT, 13.0), f"{2 * nc.OUT:.1f} m", (-0.9, 0))
    left.arrow((0.4, -4.95), (0.4, -5.75), INK)
    left.label(1.15, -5.35, ["Sea"], 0.28)

    low = nc.LOFT["floor"]
    head = nc.lining(0) - low
    metre = (head - 1.0) / nc.SLOPE
    right.label(0, 6.45, ["Hems", f"{head:.1f} m high in the middle"], 0.30)
    right.label(-0.6, 3.78, ["Open to the living room"], 0.26)
    for x in (-metre, metre):
        right.dashes((x, 7.1), (x, 11.9))
    right.label(0, 11.25, ["At least 1 m high", f"between the red lines, {2 * metre:.1f} m wide"], 0.21)

    below = Sheet(storage, "plan-storage", scale)
    x0, t0, x1, t1 = nc.STORAGE["walls"]
    corners = new_site.DECK_RING
    mask = Image.new("L", below.image.size, 0)
    ImageDraw.Draw(mask).polygon([below.at(*p) for p in corners], fill=255)  # everything under the deck
    ImageDraw.Draw(mask).polygon([below.at(*p) for p in ((-nc.OUT, -nc.WALL), (nc.OUT, -nc.WALL), (nc.OUT, 9), (-nc.OUT, 9))], fill=255)  # and under the cabin
    ImageDraw.Draw(mask).polygon([below.at(*deck_edge(*p)) for p in ((x0, -0.01), (x1, -0.01), (x1, t1), (x0, t1))], fill=0)  # but not the room
    below.image.paste(Image.new("RGB", below.image.size, (193, 180, 160)), (0, 0), mask)
    below.pen = ImageDraw.Draw(below.image, "RGBA")
    for a, b in zip(corners, corners[1:]):
        below.dashes(a, b, INK, 0.03, 0.3)
    below.dashes((-nc.OUT, -nc.WALL), (nc.OUT, -nc.WALL), INK, 0.03, 0.3)  # the front of the cabin above
    w, room = nc.STORAGE["wall"], nc.STORAGE["room"]
    (rx, rt), (p, q) = room["walls"], room["door"]
    inside = (x1 - x0 - 2 * w) * (t1 - t0 - 2 * w - nc.STORAGE["lining"]) - (x1 - w - rx) * (rt - t0 - w)
    lined = 2 * room["lining"]
    tank_room = (x1 - w - rx - room["wall"] - lined) * (rt - room["wall"] - t0 - w - lined)
    below.label(*deck_edge(3.4, 2.7), ["Storage", f"{inside:.0f} m², {nc.STORAGE['height'] - (t1 - t0) / 100:.2f}–{nc.STORAGE['height']:.2f} m high"], 0.28)
    below.label(*deck_edge((rx + room["wall"] + x1 - w) / 2, 1.05), ["Tank room", f"{tank_room:.1f} m²"], 0.2)
    kayak = next(i["box"] for i in nc.STORAGE["furniture"] if i.get("name") == "kayak")
    below.label(*deck_edge(4.3, (kayak[1] + kayak[3]) / 2), [f"Kayak, {kayak[2] - kayak[0]:.0f} m"], 0.2)
    for a, b in nc.STORAGE["doors"]:
        below.label(*deck_edge((a + b) / 2, -0.45), [f"Doors {b - a:.1f} m"], 0.2)
    below.label(*deck_edge(x1 + 1.05, (p + q) / 2 - 0.05), ["Own door"], 0.2)
    below.label(4.6, (steps[0][0] + steps[-1][0]) / 2 + 0.3, ["Steps", f"{len(steps)} of {100 * new_site.STEP:.0f} cm"], 0.2)

    top, gap = round(0.95 * scale), round(0.35 * scale)
    sheet = Image.new("RGB", (left.image.width + gap + max(right.image.width, below.image.width), top + left.image.height), (255, 255, 255))
    sheet.paste(left.image, (0, top))
    sheet.paste(below.image, (left.image.width + gap, top))
    drop = round((left.y1 - right.y1) * scale)  # the two plans line up
    sheet.paste(right.image, (left.image.width + gap, top + drop))
    pen = ImageDraw.Draw(sheet)
    pen.text((round(0.1 * scale), round(0.16 * scale)), "Main floor", font=font(0.46 * scale), fill=INK)
    pen.text((left.image.width + gap, round(0.2 * scale)), "Under the deck", font=font(0.40 * scale), fill=INK)
    pen.text((left.image.width + gap, top + drop - round(0.75 * scale)), "Above the bedrooms", font=font(0.40 * scale), fill=INK)
    sheet.save(out)
    print(out, sheet.size)


def section(picture, out):
    scale = 100
    _, floor, store = nc.levels(new_site.site["boards"])
    s = Slice(picture, scale, floor)
    low = nc.LOFT["floor"]
    s.label(10.45, 1.75, ["Bedroom 1", f"{nc.CEILING:.2f} m high"], 0.27)
    s.label(7.2, 1.75, ["Bedroom 2", f"{nc.CEILING:.2f} m high"], 0.27)
    s.label(8.5, 3.35, ["Hems", f"{nc.lining(0) - low:.1f} m high in the middle"], 0.27)
    s.label(2.55, 3.05, ["Living room and kitchen", f"{nc.lining(0):.1f} m up to the ridge"], 0.27)
    s.label(-2.35, 0.55, ["Deck", f"{100 * nc.PLAN['deck']['lift']:.0f} cm higher than today's" if nc.PLAN["deck"]["lift"] > 0.005 else "as high as today's"], 0.25)
    t0, t1 = new_site.STORAGE[1], new_site.STORAGE[3]
    s.label((t0 + t1) / 2 - 0.1, store - floor + 0.62, ["Storage", f"{nc.STORAGE['height']:.2f} m high, floor level with the lawn"], 0.25)
    s.label(-9.35, 2.9, ["Annex"], 0.22)
    s.label(-9.35, store - floor + 0.62, ["Boathouse"], 0.22)
    s.arrow((15.0, 0.1), (16.0, 0.1))
    s.label(15.45, 0.5, ["To the parking"], 0.24)
    s.arrow((-8.6, store - floor - 0.62), (-9.6, store - floor - 0.62))
    s.label(-7.75, store - floor - 0.62, ["To the sea"], 0.24)
    ridge = TODAY["MN"] - floor
    s.dashes((15.3, ridge), (13.45, ridge))
    s.label(14.55, ridge - 0.45, ["Today's roof top", f"{nc.RIDGE - ridge:.1f} m lower"], 0.22)
    s.image.save(out)
    print(out, s.image.size)


def pipes(picture, out):
    """The pipes in the ground laid over the picture of the site, as if you could see through it."""
    picture = Path(picture)
    base = Image.open(picture).convert("RGB")
    only = Image.open(picture.with_name(f"{picture.stem}-only.png")).convert("RGBA")
    base = Image.blend(base, Image.new("RGB", base.size, (236, 238, 240)), 0.30)  # paler, so the pipes stand out
    edge = only.getchannel("A").filter(ImageFilter.MaxFilter(5))
    base.paste(Image.new("RGB", base.size, (255, 255, 255)), (0, 0), edge)
    base.paste(only.convert("RGB"), (0, 0), only.getchannel("A"))
    pen, (wide, tall) = ImageDraw.Draw(base, "RGBA"), base.size
    spots = {k: (x * wide, y * tall) for k, (x, y) in json.loads(picture.with_suffix(".json").read_text()).items()}
    u = wide / 100
    room = nc.STORAGE["room"]
    volume = (room["tank"][2] - room["tank"][0] - 0.02) * (room["tank"][3] - room["tank"][1] - 0.02) * (room["inlet"] - 0.03)
    notes = {"annex": ((2, -9), ["From the annex", "runs down by itself"]), "kitchen": ((-3, -12), ["Kitchen"]), "bath": ((-15, -15), ["Bathroom"]), "road": ((3, 9), ["Pumped to the road", "and the public sewer"]),
             "tank": ((15, 9), ["Tank with pump", f"{volume:.2f} m³, in its own room"]), "door": ((-6, 13), ["Own door to the east"])}
    for name, ((dx, dy), lines) in notes.items():
        x, y = spots[name]
        fonts = [font(1.55 * u), *[font(1.3 * u, "Regular") for _ in lines[1:]]]
        cx, cy = x + dx * u, y + dy * u
        half, high = max(pen.textlength(text, font=f) for text, f in zip(lines, fonts)) / 2 + 0.7 * u, sum(f.size * 1.3 for f in fonts) / 2 + 0.4 * u
        cx = min(max(cx, half + u), wide - half - u)
        pen.line([(x, y), (cx, cy)], fill=INK, width=max(2, round(0.16 * u)))
        pen.ellipse((x - 0.4 * u, y - 0.4 * u, x + 0.4 * u, y + 0.4 * u), fill=(255, 255, 255), outline=INK, width=max(2, round(0.16 * u)))
        pen.rounded_rectangle((cx - half, cy - high, cx + half, cy + high), radius=0.5 * u, fill=(255, 255, 255, 242))
        at = cy - high + 0.3 * u
        for text, f in zip(lines, fonts):
            pen.text((cx, at), text, font=f, fill=INK if f is fonts[0] else SOFT, anchor="ma")
            at += f.size * 1.3
    x, y = 2 * u, tall - 9.2 * u
    pen.rounded_rectangle((u, y - 0.9 * u, 31 * u, tall - u), radius=0.5 * u, fill=(255, 255, 255, 242))
    for color, text in (((201, 101, 44), "Sewage, runs down to the tank"), ((125, 60, 200), "Sewage, pumped under pressure"), ((50, 140, 225), "Drinking water")):
        pen.line([(x, y + 1.0 * u), (x + 3.5 * u, y + 1.0 * u)], fill=color, width=round(0.75 * u))
        pen.text((x + 4.5 * u, y + 1.0 * u), text, font=font(1.35 * u, "Regular"), fill=INK, anchor="lm")
        y += 2.6 * u
    base.save(out)
    print(out, base.size)


if __name__ == "__main__":
    see_through = len(sys.argv) == 3 and Path(sys.argv[1]).with_suffix(".json").exists()
    (pipes if see_through else section if len(sys.argv) == 3 else plans)(*sys.argv[1:])
