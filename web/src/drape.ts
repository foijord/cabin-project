/** Metres between samples along a parcel edge. At or below the 1 m DTM cell. */
export const BOUNDARY_SAMPLE_M = 0.5;

/** Metres the boundary is lifted above the terrain surface. Tune this one value. */
export const BOUNDARY_CLEARANCE_M = 0.5;

export interface DrapedVertex {
  x: number;
  z: number;
  /** Terrain height before the clearance lift. */
  terrain: number;
  /** terrain + clearance. */
  y: number;
}

export function sampleNearest(
  grid: Float32Array,
  width: number,
  height: number,
  x: number,
  z: number,
  cellSize = 1,
): number {
  const col = Math.round(x / cellSize);
  const row = Math.round(height - 1 - z / cellSize);
  if (col < 0 || row < 0 || col >= width || row >= height) return Number.NaN;
  return grid[row * width + col];
}

export function sampleElevation(
  grid: Float32Array,
  width: number,
  height: number,
  x: number,
  z: number,
  cellSize = 1,
): number {
  const col = x / cellSize;
  const row = height - 1 - z / cellSize;
  if (col < 0 || row < 0 || col > width - 1 || row > height - 1) return Number.NaN;
  const c0 = Math.floor(col);
  const r0 = Math.floor(row);
  const c1 = Math.min(c0 + 1, width - 1);
  const r1 = Math.min(r0 + 1, height - 1);
  const tx = col - c0;
  const ty = row - r0;
  const v00 = grid[r0 * width + c0];
  const v10 = grid[r0 * width + c1];
  const v01 = grid[r1 * width + c0];
  const v11 = grid[r1 * width + c1];
  if (![v00, v10, v01, v11].every(Number.isFinite)) return Number.NaN;
  return (
    v00 * (1 - tx) * (1 - ty) +
    v10 * tx * (1 - ty) +
    v01 * (1 - tx) * ty +
    v11 * tx * ty
  );
}

/** Bilinear land height, then the nearest cell, then 0 on sea-coded cells. */
export function sampleSurface(
  grid: Float32Array,
  width: number,
  height: number,
  x: number,
  z: number,
  cellSize = 1,
): number {
  const bilinear = sampleElevation(grid, width, height, x, z, cellSize);
  if (Number.isFinite(bilinear)) return bilinear;
  const nearest = sampleNearest(grid, width, height, x, z, cellSize);
  return Number.isFinite(nearest) ? nearest : 0;
}

/** Insert points along each edge so no span is longer than `spacing` metres. */
export function densifyClosedRing(ring: number[][], spacing: number): number[][] {
  if (ring.length < 2) return ring.map(([x, z]) => [x, z]);
  const out: number[][] = [];
  for (let index = 0; index < ring.length - 1; index += 1) {
    const [x0, z0] = ring[index];
    const [x1, z1] = ring[index + 1];
    const length = Math.hypot(x1 - x0, z1 - z0);
    const steps = Math.max(1, Math.ceil(length / spacing));
    for (let step = 0; step < steps; step += 1) {
      const t = step / steps;
      out.push([x0 + (x1 - x0) * t, z0 + (z1 - z0) * t]);
    }
  }
  const [x1, z1] = ring[ring.length - 1];
  out.push([x1, z1]);
  return out;
}

export type FlatPoint = [number, number];
export type FlatTriangle = [FlatPoint, FlatPoint, FlatPoint];

/** Keep the part of a convex polygon on the left of the directed line a → b. */
function clipLeft(polygon: FlatPoint[], a: FlatPoint, b: FlatPoint): FlatPoint[] {
  const side = (p: FlatPoint) => (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]);
  const out: FlatPoint[] = [];
  for (let index = 0; index < polygon.length; index += 1) {
    const p = polygon[index];
    const q = polygon[(index + 1) % polygon.length];
    const sp = side(p);
    const sq = side(q);
    if (sp >= 0) out.push(p);
    if ((sp > 0 && sq < 0) || (sp < 0 && sq > 0)) {
      const t = sp / (sp - sq);
      out.push([p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t]);
    }
  }
  return out;
}

/**
 * Lay flat triangles on the terrain by cutting them along the terrain mesh's own
 * triangles, so the result lies in the drawn surface instead of bridging it.
 * Input points are [east, north]. Output is x, terrain height, z per vertex, three
 * vertices per triangle. Sea-coded cells are at 0, as they are in the terrain mesh.
 */
export function drapeTriangles(
  triangles: FlatTriangle[],
  grid: Float32Array,
  width: number,
  height: number,
  cellSize = 1,
): number[] {
  const out: number[] = [];
  const at = (col: number, row: number) => {
    const value = grid[row * width + col];
    return Number.isFinite(value) ? value : 0;
  };
  const clampTo = (value: number, max: number) => Math.min(max, Math.max(0, value));
  for (const [a, b, c] of triangles) {
    const turn = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
    if (turn === 0) continue;
    const [p0, p1, p2] = turn > 0 ? [a, b, c] : [a, c, b];
    const xs = [a[0], b[0], c[0]];
    const zs = [a[1], b[1], c[1]];
    const col0 = clampTo(Math.floor(Math.min(...xs) / cellSize), width - 1);
    const col1 = clampTo(Math.ceil(Math.max(...xs) / cellSize), width - 1);
    const row0 = clampTo(Math.floor(height - 1 - Math.max(...zs) / cellSize), height - 1);
    const row1 = clampTo(Math.ceil(height - 1 - Math.min(...zs) / cellSize), height - 1);
    for (let row = row0; row < row1; row += 1) {
      for (let col = col0; col < col1; col += 1) {
        const west = col * cellSize;
        const east = west + cellSize;
        const north = (height - 1 - row) * cellSize;
        const south = north - cellSize;
        const nw = at(col, row);
        const ne = at(col + 1, row);
        const sw = at(col, row + 1);
        const se = at(col + 1, row + 1);
        // The same north-west to south-east diagonal as buildTerrain. Each half is a plane.
        const halves: Array<{ corners: FlatPoint[]; perEast: number; perSouth: number }> = [
          { corners: [[west, north], [east, south], [east, north]], perEast: ne - nw, perSouth: se - ne },
          { corners: [[west, north], [west, south], [east, south]], perEast: se - sw, perSouth: sw - nw },
        ];
        for (const half of halves) {
          let piece = clipLeft(half.corners, p0, p1);
          if (piece.length > 2) piece = clipLeft(piece, p1, p2);
          if (piece.length > 2) piece = clipLeft(piece, p2, p0);
          for (let index = 1; index + 1 < piece.length; index += 1) {
            for (const [x, z] of [piece[0], piece[index], piece[index + 1]]) {
              const elevation =
                nw + (half.perEast * (x - west)) / cellSize + (half.perSouth * (north - z)) / cellSize;
              out.push(x, elevation, z);
            }
          }
        }
      }
    }
  }
  return out;
}

export function drapeBoundary(
  ring: number[][],
  terrainAt: (x: number, z: number) => number,
  spacing = BOUNDARY_SAMPLE_M,
  clearance = BOUNDARY_CLEARANCE_M,
): DrapedVertex[] {
  return densifyClosedRing(ring, spacing).map(([x, z]) => {
    const terrain = terrainAt(x, z);
    return { x, z, terrain, y: terrain + clearance };
  });
}
