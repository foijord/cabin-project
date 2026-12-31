# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "ezdxf", "laspy[lazrs]"]
# ///
"""Puts a survey of the plot into the ground that the 3D model and the drawings use.

    uv run blender/ground.py points.csv     or .txt, .dxf, .las or .laz, one or more files
    uv run blender/ground.py --remove       back to the national data alone

A text file has one point on each line: east, north, height, in EUREF89 UTM 32 and NN2000, with commas, semicolons, tabs or spaces between.
From a DXF file it takes every point, line and polyline that has a height. From a laser file (LAS, LAZ) it takes the points marked as ground, and
keeps the middle height in each square of 25 cm. What is measured replaces the national data from 2013 where the points
lie, and the difference fades out over 2 m round them. The result is ground.npz, which new_site.py reads.
"""
import re
import sys
from pathlib import Path

import numpy as np
from scipy.interpolate import LinearNDInterpolator, NearestNDInterpolator
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
OUT = HERE / "ground.npz"
CELL, FADE, GAP = 0.25, 2.0, 5.0  # metres: the grid, how far the difference fades out, and how far apart points may be and still count as one surface


def read(path):
    if path.suffix.lower() in (".las", ".laz"):
        import laspy

        cloud = laspy.read(path)
        ground = np.asarray(cloud.classification) == 2
        if not ground.any():
            sys.exit(f"{path.name} has no points marked as ground, so trees and roofs would count as ground. Ask for a classified file.")
        points = np.stack([cloud.x, cloud.y, cloud.z], 1)[ground]
        points = points[np.lexsort((points[:, 2], *np.floor(points[:, :2] / CELL).T))]
        _, first, count = np.unique(np.floor(points[:, :2] / CELL), axis=0, return_index=True, return_counts=True)
        return points[first + count // 2].tolist()
    if path.suffix.lower() == ".dxf":
        import ezdxf

        rows = []
        for e in ezdxf.readfile(path).modelspace():
            kind = e.dxftype()
            if kind == "POINT":
                rows.append(tuple(e.dxf.location))
            elif kind == "LINE":
                rows += [tuple(e.dxf.start), tuple(e.dxf.end)]
            elif kind == "POLYLINE" and e.is_3d_polyline:
                rows += [tuple(p) for p in e.points()]
            elif kind == "LWPOLYLINE" and e.dxf.elevation:
                rows += [(x, y, e.dxf.elevation) for x, y in e.get_points("xy")]
        return [p for p in rows if p[2]]
    rows = []
    for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        if ";" in line or "\t" in line:
            line = line.replace(",", ".")  # then a comma is a decimal sign
        numbers = [float(q) for q in re.split(r"[;,\s]+", line.strip()) if re.fullmatch(r"-?\d+(\.\d+)?", q)]
        spot = next((k for k, v in enumerate(numbers) if v > 100000), None)  # after a point number, if there is one
        if spot is not None and len(numbers) >= spot + 3:
            rows.append(tuple(numbers[spot : spot + 3]))
    return rows


def main(files):
    import new_site

    points = np.array([p for f in files for p in read(Path(f))], float).reshape(-1, 3)
    if len(points) and np.median(points[:, 0]) > 1e6:  # north first
        points = points[:, [1, 0, 2]]
    x, y, z = points[:, 0] - new_site.E0, points[:, 1] - new_site.N0, points[:, 2]
    grid = new_site.grid
    inside = (abs(x - new_site.W0 - grid["width"] / 4) < grid["width"] / 4 - 3) & (abs(y - new_site.S0 - grid["height"] / 4) < grid["height"] / 4 - 3) & (z > -5) & (z < 60)
    print(f"{len(points)} points read, {int(inside.sum())} of them on the map")
    if inside.sum() < 10:
        sys.exit("Too few points on the map. Are they in EUREF89 UTM 32 (east about 425 000, north about 6 435 700)?")
    x, y, z = x[inside], y[inside], z[inside]
    keep = np.unique(np.round(np.stack([x, y], 1), 3), axis=0, return_index=True)[1]
    x, y, z = x[keep], y[keep], z[keep]

    old = new_site.national(x, y)
    off = z - old
    print(f"Against the national data: {np.median(off):+.2f} m in the middle, half within {np.percentile(abs(off), 50):.2f} m, nine of ten within {np.percentile(abs(off), 90):.2f} m, at most {abs(off).max():.2f} m")
    if abs(np.median(off)) > 0.4:
        print("LOOK AT  the whole survey lies higher or lower than the national data. Is it in NN2000, and not NN1954 or heights from a GPS?")
    for k in np.argsort(-abs(off))[:8]:
        if abs(off[k]) > 1.0:
            print(f"LOOK AT  east {x[k] + new_site.E0:.2f}, north {y[k] + new_site.N0:.2f}: {z[k]:.2f} measured, {old[k]:.2f} before")

    # on a grid that has a line on every line of the national one, so nothing is lost between them
    pad = FADE + CELL
    c0, c1 = (int(np.floor((x.min() - pad - new_site.W0) / CELL)), int(np.ceil((x.max() + pad - new_site.W0) / CELL)))
    r0, r1 = (int(np.floor((y.min() - pad - new_site.S0) / CELL)), int(np.ceil((y.max() + pad - new_site.S0) / CELL)))
    gx, gy = np.meshgrid(new_site.W0 + np.arange(c0, c1 + 1) * CELL, new_site.S0 + np.arange(r0, r1 + 1) * CELL)
    spots = np.stack([x, y], 1)
    measured = LinearNDInterpolator(spots, z)(gx, gy) - new_site.national(gx, gy)
    far = cKDTree(spots).query(np.stack([gx, gy], -1))[0]
    good = np.isfinite(measured) & (far < GAP / 2)
    if not good.any():
        sys.exit("The points are too far apart to make a surface")
    where = np.stack([gx[good], gy[good]], 1)
    away = cKDTree(where).query(np.stack([gx, gy], -1))[0]
    shift = np.where(good, measured, NearestNDInterpolator(where, measured[good])(gx, gy) * np.clip(1 - away / FADE, 0, 1))
    np.savez_compressed(OUT, west=gx[0, 0], south=gy[0, 0], cell=CELL, shift=np.nan_to_num(shift).astype("f4"), measured=good)
    print(f"{good.sum() * CELL**2:.0f} m2 of ground now comes from the survey. Saved {OUT.name}; make the drawings again.")


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    sys.dont_write_bytecode = True
    if sys.argv[1:] == ["--remove"]:
        OUT.unlink(missing_ok=True)
        print("The ground is the national data alone")
    elif len(sys.argv) < 2 or sys.argv[1].startswith("-"):
        sys.exit(__doc__)
    else:
        main(sys.argv[1:])
