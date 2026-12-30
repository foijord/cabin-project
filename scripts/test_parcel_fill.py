#!/usr/bin/env python3
"""The parcel fill must lie on the drawn terrain, not bridge it.

The draped pieces must cover the same area as the flat parcel, and every
point of them, including the middle of each piece, must sit on the terrain
mesh. A fill triangulated from the boundary corners alone fails this.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

NODE = r"""
import { readFileSync } from "node:fs";
import { ShapeUtils, Vector2 } from "./web/node_modules/three/build/three.module.js";
import { drapeTriangles } from "./web/src/drape.ts";

const scene = JSON.parse(readFileSync("./web/public/data/scene.json", "utf8"));
const bin = readFileSync("./web/public/data/terrain.bin");
const grid = new Float32Array(bin.buffer, bin.byteOffset, bin.byteLength / 4);
const { width, height, cellSizeM: cell } = scene.terrain;

// Height of the terrain mesh itself: two planes per cell, split north-west to south-east, sea at 0.
const at = (col, row) => {
  const value = grid[row * width + col];
  return Number.isFinite(value) ? value : 0;
};
const meshHeight = (x, z) => {
  const u = x / cell;
  const v = height - 1 - z / cell;
  const col = Math.min(width - 2, Math.max(0, Math.floor(u)));
  const row = Math.min(height - 2, Math.max(0, Math.floor(v)));
  const [s, t] = [u - col, v - row];
  const [nw, ne, sw, se] = [at(col, row), at(col + 1, row), at(col, row + 1), at(col + 1, row + 1)];
  return s >= t ? nw + (ne - nw) * s + (se - ne) * t : nw + (se - sw) * s + (sw - nw) * t;
};
const areaOf = (p, q, r) => Math.abs((q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])) / 2;

const ring = scene.teig.polygons[0].exterior.slice(0, -1);
const flat = ShapeUtils.triangulateShape(ring.map(([x, z]) => new Vector2(x, z)), [])
  .map((corners) => corners.map((index) => ring[index]));
const flatArea = flat.reduce((sum, [p, q, r]) => sum + areaOf(p, q, r), 0);

const worstGap = (positions) => {
  let worst = 0;
  for (let i = 0; i < positions.length; i += 9) {
    const [x0, y0, z0, x1, y1, z1, x2, y2, z2] = positions.slice(i, i + 9);
    const probes = [[x0, y0, z0], [x1, y1, z1], [x2, y2, z2], [(x0 + x1 + x2) / 3, (y0 + y1 + y2) / 3, (z0 + z1 + z2) / 3]];
    for (const [x, y, z] of probes) worst = Math.max(worst, Math.abs(y - meshHeight(x, z)));
  }
  return worst;
};

const draped = drapeTriangles(flat, grid, width, height, cell);
let area = 0;
for (let i = 0; i < draped.length; i += 9) {
  area += areaOf([draped[i], draped[i + 2]], [draped[i + 3], draped[i + 5]], [draped[i + 6], draped[i + 8]]);
}
if (Math.abs(area - flatArea) > 0.01) throw new Error(`draped area ${area} differs from the parcel's ${flatArea}`);
const gap = worstGap(draped);
if (gap > 1e-3) throw new Error(`fill leaves the terrain by ${gap} m`);

// The check has to be able to fail: corners on the ground, straight sheets between them.
const bridged = worstGap(flat.flatMap((corners) => corners.flatMap(([x, z]) => [x, meshHeight(x, z), z])));
if (bridged < 0.5) throw new Error("the undraped sheet should leave the terrain, so this check proves nothing");

console.log(JSON.stringify({
  ok: true,
  areaM2: Number(area.toFixed(1)),
  triangles: draped.length / 9,
  worstGapM: Number(gap.toExponential(1)),
  undrapedGapM: Number(bridged.toFixed(2)),
}));
"""


def main() -> None:
    subprocess.run(
        ["node", "--experimental-strip-types", "--input-type=module", "-e", NODE],
        cwd=ROOT,
        check=True,
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
