"""The finest detail of every kind of surface: blades of grass, crushed stone, crystals in the rock, fibres in wood. The page lays it over the
baked pictures close by, where those get coarse.

Each layer covers a square of SIZES metres and goes on without a seam on all sides. It holds how much lighter or darker a spot is than the
centimetres round it, so it adds nothing where it is too far away to be seen. All of it is drawn here, from chance and a few rules.
"""
import numpy as np
from PIL import Image, ImageDraw

N = 1024  # points along one side
SIZES = {"lawn": 0.9, "heath": 1.1, "gravel": 0.75, "rock": 0.8, "wood": 0.55, "cloth": 0.30}  # metres; the page has the same list
BLUR = {"lawn": 0.022, "heath": 0.030, "gravel": 0.030, "rock": 0.024, "wood": 0.016, "cloth": 0.010}  # what is wider than this is in the baked pictures already


def waves(shape):
    fy, fx = np.meshgrid(np.fft.fftfreq(shape[0]) * shape[0], np.fft.rfftfreq(shape[1]) * shape[1], indexing="ij")
    return fx, fy


def noise(rng, low, high, slope=1.0, stretch=1.0):
    """Clouds with between `low` and `high` waves along a side, mean 0 and spread 1. With `stretch` they are that much longer up than across."""
    fx, fy = waves((N, N))
    f = np.hypot(fx, fy * stretch)
    keep = np.where((f >= low) & (f <= high), 1 / np.maximum(f, 1) ** slope, 0)
    out = np.fft.irfft2(np.fft.rfft2(rng.normal(size=(N, N))) * keep, s=(N, N))
    return (out - out.mean()) / out.std()


def blurred(a, metres, size):
    fx, fy = waves(a.shape)
    return np.fft.irfft2(np.fft.rfft2(a) * np.exp(-2 * (np.pi * metres * np.hypot(fx, fy) / size) ** 2), s=a.shape)


def cells(rng, count):
    """Points strewn evenly, `count` along a side: how far it is to the nearest and to the next, which one it is, and the way to it."""
    spots = rng.uniform(0.08, 0.92, (count, count, 2))
    y, x = np.mgrid[0:N, 0:N] * count / N
    row, column = np.floor(y).astype(int), np.floor(x).astype(int)
    first, second = np.full((N, N), 9.0), np.full((N, N), 9.0)
    which, dx, dy = np.zeros((N, N), int), np.zeros((N, N)), np.zeros((N, N))
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            r, c = (row + a) % count, (column + b) % count
            v, u = row + a + spots[r, c, 0] - y, column + b + spots[r, c, 1] - x
            far = np.hypot(u, v)
            near = far < first
            second = np.where(near, first, np.minimum(second, far))
            which, dx, dy = np.where(near, r * count + c, which), np.where(near, u, dx), np.where(near, v, dy)
            first = np.where(near, far, first)
    return first, second, which, dx, dy


def strewn(rng, count, draw, dark):
    """Things drawn one on top of the other, `draw` giving the outlines and shades of the pieces of each. What reaches over one side comes in on the other."""
    big = 2 * N
    picture = Image.new("L", (big, big), dark)
    pen = ImageDraw.Draw(picture)
    for _ in range(count):
        pieces = [(np.asarray(outline) * big, shade) for outline, shade in draw(rng)]
        low, high = pieces[0][0].min(0), pieces[0][0].max(0)
        for a in ([0, big] if low[0] < 0 else [0, -big] if high[0] > big else [0]):
            for b in ([0, big] if low[1] < 0 else [0, -big] if high[1] > big else [0]):
                for outline, shade in pieces:
                    pen.polygon([(float(x + a), float(y + b)) for x, y in outline], fill=int(np.clip(shade, 0, 255)))
    return np.asarray(picture.resize((N, N), Image.BOX)).astype(float) / 255


def lawn(rng):
    def blade(rng):
        root, way, long, wide = rng.uniform(size=2), rng.uniform(0, 2 * np.pi), rng.uniform(0.018, 0.050) / SIZES["lawn"], rng.uniform(0.0022, 0.0040) / SIZES["lawn"]
        along = np.array([np.cos(way), np.sin(way)])
        side = np.array([-along[1], along[0]]) * wide / 2
        bend = side * rng.normal(0, 2.5)
        return [([root - side, root + side, root + along * long * 0.6 + bend + side * 0.8, root + along * long + bend * 1.8, root + along * long * 0.6 + bend - side * 0.8], 118 + 42 * rng.normal() + 34 * np.cos(way - 0.8))]
    return strewn(rng, 34000, blade, 34)


def heath(rng):
    def leaf(rng):
        root, way = rng.uniform(size=2), rng.uniform(0, 2 * np.pi)
        stalk = rng.uniform() < 0.28
        long, wide = (rng.uniform(0.03, 0.09), 0.0022) if stalk else (rng.uniform(0.010, 0.024), rng.uniform(0.006, 0.012))
        along = np.array([np.cos(way), np.sin(way)]) * long / SIZES["heath"]
        side = np.array([-along[1], along[0]]) * wide / long / 2
        ring = [(0, 0), (0.3, 1), (0.7, 0.8), (1, 0), (0.7, -0.8), (0.3, -1)]
        return [([root + along * a + side * b for a, b in ring], 112 + 46 * rng.normal() + (22 if stalk else 0))]
    return strewn(rng, 26000, leaf, 30)


def gravel(rng):
    def broken(rng):
        """A stone from a crusher: a crooked outline with one face up, and the faces round it light towards the sun and dark away from it."""
        at, size, n = rng.uniform(size=2), rng.choice([0.006, 0.009, 0.012, 0.015], p=[0.3, 0.3, 0.25, 0.15]) * rng.uniform(0.8, 1.2) / SIZES["gravel"], rng.integers(5, 8)
        turn = np.sort((np.arange(n) + rng.uniform(-0.35, 0.35, n)) * 2 * np.pi / n)
        rim = np.stack([np.cos(turn), np.sin(turn) * rng.uniform(0.6, 0.95)], 1) * rng.uniform(0.8, 1.1, (n, 1)) * size
        way = rng.uniform(0, 2 * np.pi)
        rim = rim @ np.array([[np.cos(way), np.sin(way)], [-np.sin(way), np.cos(way)]])
        top, shade = rim * rng.uniform(0.45, 0.65) + rng.normal(0, 0.12, 2) * size, rng.uniform(95, 165)
        pieces = [(at + rim * 1.12, 26)]  # the gap round it
        for k in range(n):
            j = (k + 1) % n
            out = rim[k] + rim[j]
            pieces.append(([at + rim[k], at + rim[j], at + top[j], at + top[k]], shade * (0.78 + 0.42 * (out[0] * 0.75 - out[1] * 0.65) / np.hypot(*out))))
        return [*pieces, (at + top, shade * 1.12)]
    return strewn(rng, 10500, broken, 26) * (1 + 0.06 * noise(rng, 60, 400, 0.4))


def rock(rng):
    crystals = rng.uniform(0.80, 1.18, 230 * 230)[cells(rng, 230)[2]]
    dark = 1 - 0.40 * (rng.uniform(size=290 * 290) < 0.07)[cells(rng, 290)[2]] - 0.25 * (rng.uniform(size=170 * 170) < 0.05)[cells(rng, 170)[2]]  # biotite
    light = 1 + 0.28 * (rng.uniform(size=110 * 110) < 0.05)[cells(rng, 110)[2]]  # feldspar
    pits = 1 - 0.45 * np.clip((noise(rng, 14, 120, 0.7) - 1.5) / 0.9, 0, 1)
    return crystals * dark * light * pits * (1 + 0.13 * noise(rng, 12, 160, 0.6))


def wood(rng):
    fibre = 0.085 * noise(rng, 25, 430, 0.55, 34) + 0.055 * noise(rng, 8, 90, 0.7, 18)
    pores = np.clip((noise(rng, 90, 420, 0.2, 22) - 1.55) / 0.8, 0, 1)
    return (1 + fibre) * (1 - 0.32 * pores)


def cloth(rng):
    y, x = np.mgrid[0:N, 0:N] / N
    threads = 150  # along a side: 2 mm each
    over = (np.floor(x * threads) + np.floor(y * threads)) % 2
    round_ = np.where(over > 0, np.abs(np.sin(np.pi * x * threads)), np.abs(np.sin(np.pi * y * threads)))
    return (0.72 + 0.38 * np.sqrt(round_)) * (1 + 0.08 * noise(rng, 20, 300, 0.5))


def sheet():
    """All layers one under the other, as grey from 0 to 2 times the light round about."""
    out = []
    for number, (name, make) in enumerate((("lawn", lawn), ("heath", heath), ("gravel", gravel), ("rock", rock), ("wood", wood), ("cloth", cloth))):
        a = make(np.random.default_rng(50 + number))
        a = a / np.maximum(blurred(a, BLUR[name], SIZES[name]), 1e-3)
        out.append(a / a.mean())
    return (np.concatenate(out).clip(0, 2) / 2 * 255).round().astype("u1")


if __name__ == "__main__":
    import sys
    Image.fromarray(sheet()).save(sys.argv[1])
