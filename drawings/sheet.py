"""Drawing sheets in A3 at an exact scale. Everything drawn goes both to a PDF page and to a DXF file at full size."""
import hashlib
import math
from pathlib import Path

import ezdxf
from ezdxf.enums import TextEntityAlignment
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

FONTS = Path("/usr/share/fonts/liberation")
for face, file in (("R", "LiberationSans-Regular"), ("B", "LiberationSans-Bold"), ("I", "LiberationSans-Italic")):
    pdfmetrics.registerFont(TTFont(face, str(FONTS / f"{file}.ttf")))

MM = 72 / 25.4
W, H, EDGE = 420.0, 297.0, 10.0
INK = "#15181c"
RED = "#b3202c"
BLUE = "#1f5f99"
GREY = "#7b838b"
FILL = {"concrete": "#cdd2d6", "insulation": "#f7e7a6", "eps": "#fbd9c4", "timber": "#e0bd8c", "board": "#caa471", "glass": "#bfdfec", "earth": "#dccbb0", "gravel": "#e3ddd0",
        "rock": "#bdb4aa", "sea": "#cfe4f0", "grass": "#e6efd9", "deck": "#efe2ca", "wall": "#5d666f", "white": "#ffffff", "soft": "#eef0f2", "steel": "#8d99a6", "tile": "#d9e0e3", "gone": "#f3d9d9", "roof": "#dfe3e6", "clad": "#f3efe6"}
# pen: width in mm, colour, dash pattern in mm, DXF colour number, DXF line type
PENS = {"cut": (0.50, INK, None, 7, "CONTINUOUS"), "edge": (0.30, INK, None, 7, "CONTINUOUS"), "thin": (0.15, INK, None, 8, "CONTINUOUS"), "faint": (0.10, "#8a9299", None, 9, "CONTINUOUS"),
        "hidden": (0.18, INK, (2.0, 1.1), 8, "HIDDEN"), "axis": (0.15, RED, (7, 1.2, 1.2, 1.2), 1, "CENTER"), "dim": (0.13, "#2d3339", None, 3, "CONTINUOUS"),
        "old": (0.15, "#9a7b4f", (2.4, 1.0), 32, "HIDDEN"), "contour": (0.13, "#a88a5e", None, 32, "CONTINUOUS"), "contour5": (0.28, "#8c6d40", None, 32, "CONTINUOUS"), "new": (0.30, "#3f7d3a", None, 94, "CONTINUOUS"), "slope": (0.18, "#5f7f3f", None, 94, "CONTINUOUS"), "ditch": (0.55, "#3d8fb8", (1.2, 1.2), 4, "HIDDEN"),
        "dig": (0.22, RED, None, 1, "CONTINUOUS"), "digline": (0.45, RED, (4, 1.5), 1, "HIDDEN"), "gone": (0.30, RED, (2.5, 1.2), 1, "HIDDEN"), "pipe": (0.55, BLUE, (5, 1.5), 5, "HIDDEN"), "sewer": (0.60, "#7a4b1f", None, 34, "CONTINUOUS"), "rain": (0.50, "#2c7a70", (5, 1.2, 1, 1.2), 94, "CENTER"),
        "press": (0.60, "#7d3aa8", (3.2, 1.0), 200, "HIDDEN"), "water": (0.35, "#2a8fc9", None, 140, "CONTINUOUS"),
        "limit": (0.60, INK, (9, 1.6, 1.6, 1.6), 7, "PHANTOM"), "line": (0.60, "#c2157a", (4, 2), 6, "HIDDEN"), "steel": (0.45, "#17477a", None, 5, "CONTINUOUS"), "membrane": (0.45, "#0f7a6c", None, 4, "CONTINUOUS"), "section": (0.45, BLUE, (8, 1.5, 1.5, 1.5), 5, "CENTER")}


def width(text, size, face="R"):
    """How wide a text is in mm; `size` is the height of a capital letter in mm."""
    return pdfmetrics.stringWidth(str(text), face, size / 0.716 * MM) / MM


def wrap(text, wide, size, face="R"):
    lines = []
    for part in str(text).split("\n"):
        line = ""
        for word in part.split(" "):
            longer = f"{line} {word}" if line else word
            if line and width(longer, size, face) > wide:
                lines.append(line)
                line = word
            else:
                line = longer
        lines.append(line)
    return lines


def mm(value):
    return f"{round(value * 1000):d}".replace("-", "−")


def num(v, n=2, sign=""):
    """A number the Norwegian way. A 5 is rounded up, as on paper."""
    v = math.copysign(math.floor(abs(v) * 10**n + 0.5 + 1e-6) / 10**n, v)
    return f"{v:{sign}.{n}f}".replace(".", ",").replace("-", "−")


def height(z, plus=True):
    return num(z, 2, "+" if plus else "")


class Book:
    def __init__(self, path, info):
        self.path, self.info, self.sheets = Path(path), info, []
        self.pdf = canvas.Canvas(str(path), pagesize=(W * MM, H * MM))
        self.pdf.setTitle(info["title"])
        self.pdf.setAuthor("")

    def sheet(self, code, title, scale="", **kind):
        self.sheets.append(Sheet(self, code, title, scale, **kind))
        return self.sheets[-1]

    def close(self):
        self.pdf.save()


class Sheet:
    def __init__(self, book, code, title, scale, units="mm", shown=None):
        self.shown = shown or units
        self.book, self.pdf, self.code, self.title, self.scale, self.units = book, book.pdf, code, title, scale, units
        self.texts, self.free = [], []
        self.dxf = ezdxf.new("R2010", setup=True)
        self.dxf.header["$INSUNITS"] = 4 if units == "mm" else 6
        self.space = self.dxf.modelspace()
        self.dxf.styles.new("TEGN", dxfattribs={"font": "LiberationSans-Regular.ttf"})
        for name, (wide, _, _, color, kind) in PENS.items():
            layer = self.dxf.layers.add(f"L_{name.upper()}", color=color, linetype=kind if kind in self.dxf.linetypes else "CONTINUOUS")
            layer.dxf.lineweight = min((13, 15, 18, 20, 25, 30, 35, 40, 50, 60), key=lambda w: abs(w - wide * 100))
        for name in FILL:
            self.dxf.layers.add(f"F_{name.upper()}", color=8)
        self.dxf.layers.add("TEKST", color=7)
        self.used, self.trace, self.strays = False, [], set()
        self.frame()
        self.trace.clear()  # the title block changes with every issue

    # ---- on the paper, in mm from the lower left corner ----
    def pen(self, name):
        wide, color, dash, *_ = PENS[name]
        self.pdf.setStrokeColor(HexColor(color))
        self.pdf.setLineWidth(wide * MM)
        self.pdf.setLineCap(1 if not dash else 0)
        self.pdf.setLineJoin(1)
        self.pdf.setDash([d * MM for d in dash] if dash else [])

    def path(self, pts, pen=None, fill=None, close=False, holes=()):
        self.trace.append((pen, fill, *(f"{x:.2f} {y:.2f}" for ring in (pts, *holes) for x, y in ring)))
        x, y = max(pts, key=lambda q: max(EDGE - q[0], q[0] - W + EDGE, EDGE - q[1], q[1] - H + EDGE))
        if max(EDGE - x, x - W + EDGE, EDGE - y, y - H + EDGE) > 0.1:
            self.strays.add(f"tegning utenfor ramma ved {x:.0f},{y:.0f}")
        path = self.pdf.beginPath()
        for ring in (pts, *holes):
            path.moveTo(ring[0][0] * MM, ring[0][1] * MM)
            for x, y in ring[1:]:
                path.lineTo(x * MM, y * MM)
            if close:
                path.close()
        if pen:
            self.pen(pen)
        if fill:
            self.pdf.setFillColor(HexColor(FILL.get(fill, fill)))
        self.pdf.drawPath(path, stroke=1 if pen else 0, fill=1 if fill else 0, fillMode=0)

    def write(self, x, y, text, size=2.2, align="l", angle=0, color=INK, face="R", back=False, keep=True):
        """`y` is the baseline."""
        text = str(text)
        self.trace.append((text, f"{x:.2f} {y:.2f} {size} {angle:.1f}"))
        wide = width(text, size, face)
        shift = {"l": 0, "c": -wide / 2, "r": -wide}[align]
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        box = [(x + c * a - s * b, y + s * a + c * b) for a, b in ((shift, -0.1 * size), (shift + wide, -0.1 * size), (shift + wide, size * 1.02), (shift, size * 1.02))]
        if back:
            g = 0.5
            self.path([(x + c * a - s * b, y + s * a + c * b) for a, b in ((shift - g, -0.3 * size), (shift + wide + g, -0.3 * size), (shift + wide + g, size * 1.02 + g), (shift - g, size * 1.02 + g))], None, "white", True)
        if keep:
            self.texts.append((text, box))
        self.pdf.saveState()
        self.pdf.translate(x * MM, y * MM)
        self.pdf.rotate(angle)
        self.pdf.setFillColor(HexColor(color))
        self.pdf.setFont(face, size / 0.716 * MM)
        self.pdf.drawString(shift * MM, 0, text)
        self.pdf.restoreState()

    def notes(self, x, y, wide, title, items, size=1.9, mark="•", gap=1.55, columns=1, gutter=6):
        """A list of notes from the top down. Returns where it ended."""
        if title:
            self.write(x, y - 2.6, title, 2.6, face="B")
            y -= 6.2
        column = (wide - gutter * (columns - 1)) / columns
        blocks = []
        for k, item in enumerate(items):
            tag = mark if mark in ("•", "") else f"{k + 1}."
            color, face = INK, "R"
            if isinstance(item, tuple):
                item, color = item
            blocks.append((tag, wrap(item, column - (4.2 if tag else 0), size, face), color, face))
        total = sum(len(b[1]) * size * gap + 0.9 for b in blocks)
        at, low, col = y, y, 0
        for tag, lines, color, face in blocks:
            tall = len(lines) * size * gap + 0.9
            if columns > 1 and col < columns - 1 and y - at + tall * 0.5 > total / columns:
                col, at = col + 1, y
            left = x + col * (column + gutter)
            for j, line in enumerate(lines):
                if j == 0 and tag:
                    self.write(left, at - size, tag, size, color=color)
                self.write(left + (4.2 if tag else 0), at - size, line, size, color=color, face=face)
                at -= size * gap
            at -= 0.9
            low = min(low, at)
        return low

    def table(self, x, y, widths, rows, size=1.9, row=4.4, head=True, align=None, wrapped=False):
        """Rows from the top down; the first is the heading. Returns the lower edge."""
        total = sum(widths)
        for r, cells in enumerate(rows):
            top = head and r == 0
            lines = [wrap(c, w - 2, size, "B" if top else "R") if wrapped else [str(c)] for c, w in zip(cells, widths)]
            tall = max(row, max(len(q) for q in lines) * size * 1.5 + (row - size * 1.5))
            if top:
                self.path([(x, y), (x + total, y), (x + total, y - tall), (x, y - tall)], None, "soft", True)
            at = x
            for k, (q, w) in enumerate(zip(lines, widths)):
                a = (align or "l" * len(widths))[k]
                for j, line in enumerate(q):
                    self.write(at + {"l": 1, "c": w / 2, "r": w - 1}[a], y - (row + size) / 2 - j * size * 1.5, line, size, a, face="B" if top else "R")
                at += w
            y -= tall
            self.path([(x, y), (x + total, y)], "faint")
        return y

    def legend(self, x, y, items, size=1.9, step=4.6):
        for kind, name in items:
            if kind in PENS:
                self.path([(x, y - 1.6), (x + 9, y - 1.6)], kind)
            else:
                self.path([(x, y - 0.2), (x + 9, y - 0.2), (x + 9, y - 3.2), (x, y - 3.2)], "thin", kind, True)
            self.write(x + 11, y - 2.6, name, size)
            y -= step
        return y

    def north(self, x, y, angle, r=7):
        """`angle` is how many degrees north is turned from up, counter-clockwise."""
        a = math.radians(angle + 90)
        tip, side = (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))
        p = lambda u, v: (x + tip[0] * u + side[0] * v, y + tip[1] * u + side[1] * v)
        self.path([p(r, 0), p(-r * 0.8, r * 0.45), p(-r * 0.4, 0)], "thin", INK, True)
        self.path([p(r, 0), p(-r * 0.8, -r * 0.45), p(-r * 0.4, 0)], "thin", "white", True)
        q = p(r + 2.4, 0)
        self.write(q[0], q[1] - 1.3, "N", 2.8, "c", face="B")

    def bar(self, x, y, scale, step=1.0, count=5):
        long = step * 1000 / scale
        for k in range(count):
            self.path([(x + k * long, y), (x + (k + 1) * long, y), (x + (k + 1) * long, y + 1.2), (x + k * long, y + 1.2)], "thin", INK if k % 2 == 0 else "white", True)
        for k in range(count + 1):
            self.write(x + k * long, y + 2.0, f"{k * step:g}".replace(".", ",") + (" m" if k == count else ""), 1.7, "c", keep=False)

    def frame(self):
        info = self.book.info
        self.path([(EDGE, EDGE), (W - EDGE, EDGE), (W - EDGE, H - EDGE), (EDGE, H - EDGE)], "edge", None, True)
        x0, x1, y0, y1 = W - EDGE - 178, W - EDGE, EDGE, EDGE + 32
        self.stamp = (x0, y0, x1, y1)
        self.path([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], "edge", "white", True)
        for a, b in (((x0, y0 + 22), (x1, y0 + 22)), ((x0, y0 + 9), (x1, y0 + 9)), ((x0 + 112, y0), (x0 + 112, y0 + 22)), ((x0 + 138, y0), (x0 + 138, y0 + 9)), ((x0 + 56, y0), (x0 + 56, y0 + 9)), ((x0 + 84, y0), (x0 + 84, y0 + 9)), ((x0 + 158, y0), (x0 + 158, y0 + 9))):
            self.path([a, b], "thin")
        self.path([(x0, y0 + 22), (x1, y0 + 22), (x1, y1), (x0, y1)], "edge", "#fbe9e9", True)
        self.write((x0 + x1) / 2, y0 + 27.0, info["status"], 3.0, "c", color=RED, face="B")
        self.write((x0 + x1) / 2, y0 + 23.6, info["warning"], 1.75, "c", color=RED)
        self.write(x0 + 2, y0 + 18.4, info["project"], 2.2, face="B")
        self.write(x0 + 2, y0 + 14.8, info["place"], 1.8)
        self.write(x0 + 2, y0 + 11.2, info["builder"], 1.8)
        self.write(x0 + 114, y0 + 19.4, "Tegning", 1.4, color=GREY)
        for k, line in enumerate(wrap(self.title, 60, 2.4, "B")[:2]):
            self.write(x0 + 114, y0 + 15.6 - k * 4.0, line, 2.4, face="B")
        for x, label, value in ((0, "Høyder", info["heights"]), (56, "Målestokk A3", self.scale or "-"), (84, "Dato", info["date"]), (112, "Utgave", info["issue"]), (138, "Mål", self.shown)):
            self.write(x0 + x + 2, y0 + 6.2, label, 1.4, color=GREY)
            self.write(x0 + x + 2, y0 + 2.2, value, 1.8)
        self.write(x0 + 168, y0 + 2.8, self.code, 3.4, "c", face="B")

    def fingerprint(self):
        """The same for two sheets that show the same thing."""
        return hashlib.sha256(repr(self.trace).encode()).hexdigest()[:16]

    def view(self, scale, at, middle=(0, 0), place=None):
        return View(self, scale, at, middle, place)

    def finish(self, folder=None):
        """Turns the page, saves the DXF and returns texts that lie on top of each other or outside the frame."""
        from shapely.geometry import Polygon

        faults, shapes = sorted(self.strays)[:3], [(t, Polygon(b)) for t, b in self.texts]
        for i, (t, a) in enumerate(shapes):
            x0, y0, x1, y1 = a.bounds
            if x0 < EDGE or y0 < EDGE or x1 > W - EDGE or y1 > H - EDGE:
                faults.append(f"utenfor ramma: {t!r}")
            for u, b in shapes[i + 1:]:
                if a.intersects(b) and a.intersection(b).area > 0.12 * min(a.area, b.area):
                    faults.append(f"{t!r} oppå {u!r} ved {x0:.0f},{y0:.0f}")
        self.pdf.showPage()
        if folder and self.used:
            self.dxf.saveas(Path(folder) / f"{self.code}.dxf")
        return faults


class View:
    """A part of the sheet drawn to scale. Model units are metres."""

    def __init__(self, sheet, scale, at, middle, place):
        self.s, self.scale, self.at, self.middle = sheet, scale, at, middle
        self.k = 1000 / scale
        self.place = place or (lambda u, v: ((u - middle[0]) * 1000 + at[0] * 100, (v - middle[1]) * 1000 + at[1] * 100))
        self.unit = 1.0 if sheet.units == "m" else 1000.0
        self.window, self.backed = None, False
        a, b = self.place(0, 0), self.place(1, 0)
        self.turn = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))

    def paper(self, u, v):
        return self.at[0] + (u - self.middle[0]) * self.k, self.at[1] + (v - self.middle[1]) * self.k

    def model(self, x, y):
        return self.middle[0] + (x - self.at[0]) / self.k, self.middle[1] + (y - self.at[1]) / self.k

    def look(self, u0, v0, u1, v1, pen="thin"):
        """Shows only what is inside this window from now on, with a frame around it."""
        from shapely.geometry import box

        self.window = box(u0, v0, u1, v1)
        self.bounds = u0, v0, u1, v1

    def open(self, pen="thin"):
        """Stops cutting and draws the frame."""
        u0, v0, u1, v1 = self.bounds
        self.window = None
        if pen:
            self.box(u0, v0, u1, v1, pen)

    def line(self, pts, pen="edge"):
        self.shape(pts, pen, None, False)

    def shape(self, pts, pen="edge", fill=None, close=True, holes=()):
        self.s.used = True
        pts = [tuple(map(float, p)) for p in pts]
        if self.window is not None:
            from shapely.geometry import LineString, Polygon

            if fill:
                area = Polygon(pts, holes)
                area = (area if area.is_valid else area.buffer(0)).intersection(self.window)
                kept, self.window = self.window, None
                for part in getattr(area, "geoms", [area]):
                    if part.geom_type == "Polygon" and part.area > 1e-9:
                        self.shape(part.exterior.coords[:-1], None, fill, True, [h.coords[:-1] for h in part.interiors])
                self.window = kept
            if pen:
                kept, self.window = self.window, None
                for ring in (pts, *holes):
                    cut = LineString([*ring, ring[0]] if close else ring).intersection(kept)
                    for part in getattr(cut, "geoms", [cut]):
                        if part.geom_type == "LineString" and part.length > 1e-6:
                            self.shape(part.coords, pen, None, False)
                self.window = kept
            return
        self.s.path([self.paper(*p) for p in pts], pen, fill, close, [[self.paper(*p) for p in h] for h in holes])
        world = [self.place(*p) for p in pts]
        if fill:
            name = f"F_{fill.upper()}" if fill in FILL else "F_SOFT"
            tone = FILL.get(fill, fill).lstrip("#")
            hatch = self.s.space.add_hatch(dxfattribs={"layer": name})
            hatch.rgb = tuple(int(tone[i:i + 2], 16) for i in (0, 2, 4))
            hatch.paths.add_polyline_path(world, is_closed=True)
            for h in holes:
                hatch.paths.add_polyline_path([self.place(*p) for p in h], is_closed=True)
        if pen:
            for ring in (world, *[[self.place(*p) for p in h] for h in holes]):
                self.s.space.add_lwpolyline(ring, close=close, dxfattribs={"layer": f"L_{pen.upper()}"})

    def box(self, u0, v0, u1, v1, pen="edge", fill=None):
        self.shape([(u0, v0), (u1, v0), (u1, v1), (u0, v1)], pen, fill)

    def circle(self, c, r, pen="edge", fill=None, parts=36):
        self.shape([(c[0] + r * math.cos(k * math.tau / parts), c[1] + r * math.sin(k * math.tau / parts)) for k in range(parts)], pen, fill)

    def arc(self, c, r, a0, a1, pen="thin", parts=18):
        self.line([(c[0] + r * math.cos(math.radians(a0 + (a1 - a0) * k / parts)), c[1] + r * math.sin(math.radians(a0 + (a1 - a0) * k / parts))) for k in range(parts + 1)], pen)

    def hatch(self, ring, pen="faint", gap=2.0, angle=45, holes=()):
        """Slanting lines inside a ring; `gap` in mm on the paper."""
        from shapely.affinity import rotate
        from shapely.geometry import LineString, Polygon

        area = Polygon(ring, holes)
        if not area.is_valid:
            area = area.buffer(0)
        turned = rotate(area, -angle, origin=(0, 0))
        x0, y0, x1, y1 = turned.bounds
        step = gap / self.k
        y = math.floor(y0 / step) * step + step / 2
        while y < y1:
            cut = turned.intersection(LineString([(x0 - 1, y), (x1 + 1, y)]))
            for part in getattr(cut, "geoms", [cut]):
                if part.geom_type == "LineString" and part.length > 0:
                    self.line(rotate(part, angle, origin=(0, 0)).coords, pen)
            y += step

    def text(self, p, text, size=2.2, align="c", angle=0, color=INK, face="R", back=False, shift=(0, 0), middle=True, step=1.45):
        """Text in the drawing; several lines are split with a newline. `shift` in mm on the paper."""
        self.s.used = True
        lines = str(text).split("\n")
        x, y = self.paper(*p)
        x, y = x + shift[0], y + shift[1]
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        tall = size + (len(lines) - 1) * size * step
        spots = []
        for j in range(len(lines)):
            down = (tall / 2 if middle else tall) - size - j * size * step
            spots.append((x - s * down, y + c * down))
        if back and len(lines) > 1:  # all the white first, or the lower line cuts the one above
            for (px, py), line in zip(spots, lines):
                self.s.write(px, py, line, size, align, angle, "#ffffff", face, True, False)
        for (px, py), line in zip(spots, lines):
            self.s.write(px, py, line, size, align, angle, color, face, back and len(lines) == 1)
            q = self.place(*self.model(px, py))
            entity = self.s.space.add_text(line, height=size * self.scale / 1000 * self.unit, rotation=angle + self.turn, dxfattribs={"layer": "TEKST", "style": "TEGN"})
            entity.set_placement(q, align={"l": TextEntityAlignment.LEFT, "c": TextEntityAlignment.CENTER, "r": TextEntityAlignment.RIGHT}[align])

    def leader(self, p, q, text, size=1.9, align=None, dot=True):
        """A line from the point p to a text at q; q is given in the model, too."""
        align = align or ("l" if q[0] >= p[0] else "r")
        wide = max(width(line, size) for line in str(text).split("\n")) + 2.0
        end = (q[0] + wide / self.k, q[1]) if align == "l" and p[0] > q[0] + wide / self.k * 0.7 else (q[0] - wide / self.k, q[1]) if align == "r" and p[0] < q[0] - wide / self.k * 0.7 else q
        self.line([p, end], "thin")
        if dot:
            self.circle(p, 0.35 / self.k, "thin", INK, 10)
        self.text(q, text, size, align, shift=(1.0 if align == "l" else -1.0 if align == "r" else 0, 0), back=self.backed)

    def dim(self, p, q, off=0.0, text=None, size=1.9, ext=True, side=1):
        """Measures from p to q, with the line moved `off` mm to the left of the way from p to q. `side` puts the text on that side of the line."""
        (x0, y0), (x1, y1) = self.paper(*p), self.paper(*q)
        long = math.hypot(x1 - x0, y1 - y0)
        ux, uy = (x1 - x0) / long, (y1 - y0) / long
        nx, ny = -uy, ux
        a, b = (x0 + nx * off, y0 + ny * off), (x1 + nx * off, y1 + ny * off)
        M = lambda x, y: self.model(x, y)
        self.line([M(*a), M(*b)], "dim")
        for (sx, sy), (ex, ey) in (((x0, y0), a), ((x1, y1), b)):
            if ext and abs(off) > 2.5:
                d = math.copysign(1, off)
                self.line([M(sx + nx * d * 1.2, sy + ny * d * 1.2), M(ex + nx * d * 1.0, ey + ny * d * 1.0)], "dim")
            t = 0.85
            self.line([M(ex - (ux + nx) * t, ey - (uy + ny) * t), M(ex + (ux + nx) * t, ey + (uy + ny) * t)], "edge")
        value = text if text is not None else mm(math.dist(p, q))
        angle = math.degrees(math.atan2(uy, ux))
        flip = 1
        if angle > 90.01 or angle <= -89.99:
            angle, flip = angle + 180, -1
        gap = 0.7 if side * flip > 0 else -0.7 - size
        cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        r = math.radians(angle)
        if width(value, size) > long - 0.6:  # too tight: put it a little out from the line
            gap += (size + 0.9) * (1 if side * flip > 0 else -1)
        self.text(M(cx - math.sin(r) * gap, cy + math.cos(r) * gap), value, size, "c", angle, middle=False)

    def chain(self, pts, off, size=1.9, side=1):
        """Measures in a row between points on one line."""
        for p, q in zip(pts, pts[1:]):
            self.dim(p, q, off, None, size, True, side)

    def level(self, p, z, text="", size=1.9, right=True, under=False, sea=None):
        """A height mark: a triangle on the line with the height above the floor and, if given, above the sea."""
        x, y = self.paper(*p)
        M, d = self.model, -1 if under else 1
        self.shape([M(x, y), M(x - 1.4, y + 2.2 * d), M(x + 1.4, y + 2.2 * d)], "thin", "white")
        label = height(z) + (f" (c+{height(z - sea, False)})" if sea is not None else "") + (f" {text}" if text else "")
        end = x + (1.6 + width(label, size) + 1.0) * (1 if right else -1)
        self.line([M(x, y + 2.2 * d), M(end, y + 2.2 * d)], "thin")
        self.text(M(x + (1.8 if right else -1.8), y + (3.0 if not under else -3.0 - size)), label, size, "l" if right else "r", middle=False, back=not under)

    def spot(self, p, text, size=1.7, color=INK, shift=(1.2, 0.8), align="l"):
        x, y = self.paper(*p)
        M = self.model
        for a, b in ((-0.8, -0.8), (-0.8, 0.8)):
            self.line([M(x + a, y + b), M(x - a, y - b)], "thin")
        self.text(p, text, size, align, color=color, shift=shift, back=True)

    def axis(self, p, q, name, r=3.2):
        """A grid line with its name in a circle at p."""
        self.line([p, q], "axis")
        (x0, y0), (x1, y1) = self.paper(*p), self.paper(*q)
        long = math.hypot(x1 - x0, y1 - y0)
        c = self.model(x0 - (x1 - x0) / long * r, y0 - (y1 - y0) / long * r)
        self.circle(c, r / self.k, "thin", "white")
        self.text(c, name, 2.3, face="B")

    def arrow(self, p, q, pen="edge", size=2.2):
        (x0, y0), (x1, y1) = self.paper(*p), self.paper(*q)
        long = math.hypot(x1 - x0, y1 - y0)
        ux, uy = (x1 - x0) / long, (y1 - y0) / long
        M = self.model
        self.line([p, q], pen)
        self.shape([M(x1, y1), M(x1 - ux * size - uy * size * 0.35, y1 - uy * size + ux * size * 0.35), M(x1 - ux * size + uy * size * 0.35, y1 - uy * size - ux * size * 0.35)], pen, PENS[pen][1])

    def cutmark(self, p, q, name, look):
        """Where a section goes: short thick lines at the ends with the name and the way one looks (a direction in the model)."""
        (x0, y0), (x1, y1) = self.paper(*p), self.paper(*q)
        M = self.model
        self.line([p, q], "section")
        lx, ly = look[0] / math.hypot(*look), look[1] / math.hypot(*look)
        for x, y in ((x0, y0), (x1, y1)):
            self.arrow(M(x, y), M(x + lx * 6, y + ly * 6), "steel")
            self.text(M(x + lx * 9, y + ly * 9), name, 3.2, face="B", color=BLUE)

    def title(self, p, text, scale=True, shift=(0, 0), align="l"):
        x, y = self.paper(*p)
        x, y = x + shift[0], y + shift[1]
        label = f"{text}   1:{self.scale:g}" if scale else text
        self.s.write(x, y, label, 2.9, align, face="B")
        w = width(label, 2.9, "B")
        x0 = x if align == "l" else x - w / 2
        self.s.path([(x0, y - 1.2), (x0 + w, y - 1.2)], "edge")
