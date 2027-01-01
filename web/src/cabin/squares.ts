/** Large meshes of which only the part in view is drawn: in the picture, and in what the sea mirrors. */
import * as THREE from "three";

const GAP = 3000; // so many numbers between two pieces are drawn along: that is less work than to begin anew

interface Piece {
  /** Where its triangles begin in the list of corners, and how many numbers belong to them. */
  start: number;
  count: number;
  box: THREE.Box3;
  /** Cannot show from the plot. */
  late: boolean;
  /** Reaches under water. */
  wet: boolean;
}

/** The same look with something left out of its shader, by name: what is left out is work for every point, also where it changes nothing. Everything else is shared with the look it is made from. DRY is without the sea, for what nowhere reaches under water. */
export function without(look: THREE.ShaderMaterial, ...names: string[]) {
  const { uniforms } = look;
  look.uniforms = {}; // or the pictures would be copied too
  const made = look.clone();
  look.uniforms = made.uniforms = uniforms;
  made.defines = { ...look.defines, ...Object.fromEntries(names.map((name) => [name, 1])) };
  return made;
}

/** Where a square comes on a line that fills the plane, so that neighbours mostly follow each other. */
function along(x: number, y: number) {
  let d = 0;
  for (let s = 2048; s > 0; s >>= 1) {
    const [rx, ry] = [x & s ? 1 : 0, y & s ? 1 : 0];
    d += s * s * ((3 * rx) ^ ry);
    if (!ry) {
      if (rx) [x, y] = [4095 - x, 4095 - y];
      [x, y] = [y, x];
    }
  }
  return d;
}

/** A mesh cut into squares. It shares its corners with the whole one, and only the order of the triangles changes. The whole mesh stays where it is, unseen, for clicks and for what you walk on. */
export class Squares {
  readonly mesh: THREE.Mesh;
  private readonly pieces: Piece[];
  private readonly looks: { plot: THREE.Material[]; air: THREE.Material[] };

  /** The first `shown` numbers of the list are the triangles that can show from the plot. With a `middle`, the squares are put in order round it, or else from neighbour to neighbour.
   * `looks` are those of the dry and of the wet squares, seen from the plot and from the air. */
  constructor(whole: THREE.Mesh, size: number, { shown = Infinity, middle, looks }: { shown?: number; middle?: [number, number]; looks?: Squares["looks"] } = {}) {
    const { geometry, position: low, scale } = whole;
    const at = geometry.getAttribute("position") as THREE.BufferAttribute;
    const { array: from, itemSize: each } = at;
    const list = geometry.index!.array;
    const step = [scale.x, scale.y, scale.z].map((s) => (at.normalized ? s / 65535 : s));
    const numbers = new Map<number, number>(); // of the squares, by where they lie
    const of = new Uint16Array(list.length / 3); // which one each triangle belongs to
    const made: { count: number; late: boolean; wet: boolean; order: number; bounds: number[] }[] = [];
    const level = -low.z / step[2]; // of the sea, in the numbers that the corners are kept in
    for (let t = 0, i = 0; i < list.length; t++, i += 3) {
      const [a, b, c] = [list[i] * each, list[i + 1] * each, list[i + 2] * each];
      const x = Math.floor((((from[a] + from[b] + from[c]) / 3) * step[0] + low.x) / size);
      const y = Math.floor((((from[a + 1] + from[b + 1] + from[c + 1]) / 3) * step[1] + low.y) / size);
      const late = i >= shown;
      const wet = Math.min(from[a + 2], from[b + 2], from[c + 2]) <= level;
      const key = ((x + 2048) * 4096 + y + 2048) * 4 + (late ? 2 : 0) + (wet ? 1 : 0);
      let n = numbers.get(key);
      if (n === undefined) {
        numbers.set(key, (n = made.length));
        const order = middle ? Math.atan2((y + 0.5) * size - middle[1], (x + 0.5) * size - middle[0]) : along(x + 2048, y + 2048);
        made.push({ count: 0, late, wet, order, bounds: [Infinity, Infinity, Infinity, -Infinity, -Infinity, -Infinity] });
      }
      of[t] = n;
      made[n].count += 3;
      const { bounds } = made[n];
      for (let k = 0; k < 3; k++) {
        bounds[k] = Math.min(bounds[k], from[a + k], from[b + k], from[c + k]);
        bounds[k + 3] = Math.max(bounds[k + 3], from[a + k], from[b + k], from[c + k]);
      }
    }
    const next = new Uint32Array(made.length); // where the next triangle of each goes
    let start = 0;
    this.pieces = made
      .map((one, n) => ({ ...one, n }))
      .sort((a, b) => Number(a.late) - Number(b.late) || Number(a.wet) - Number(b.wet) || a.order - b.order)
      .map(({ n, count, late, wet, bounds: b }) => {
        const corner = (k: number) => new THREE.Vector3(b[k] * step[0] + low.x, b[k + 1] * step[1] + low.y, b[k + 2] * step[2] + low.z);
        next[n] = start;
        start += count;
        return { start: start - count, count, late, wet, box: new THREE.Box3(corner(0), corner(3)) };
      });
    const order = list.slice();
    for (let t = 0, i = 0; i < list.length; t++, i += 3) {
      const k = next[of[t]];
      next[of[t]] = k + 3;
      order[k] = list[i];
      order[k + 1] = list[i + 1];
      order[k + 2] = list[i + 2];
    }
    const shape = new THREE.BufferGeometry();
    for (const [name, attribute] of Object.entries(geometry.attributes)) shape.setAttribute(name, attribute);
    shape.setIndex(new THREE.BufferAttribute(order, 1));
    const look = whole.material as THREE.ShaderMaterial;
    const pair = [without(look, "DRY"), look];
    this.looks = looks ?? { plot: pair, air: pair };
    this.mesh = new THREE.Mesh(shape, this.looks.plot);
    this.mesh.name = whole.name;
    this.mesh.position.copy(low);
    this.mesh.scale.copy(scale);
    this.mesh.updateMatrixWorld();
    this.mesh.matrixAutoUpdate = false;
    this.mesh.frustumCulled = false;
    this.look(null, true);
    whole.visible = false;
    whole.parent!.add(this.mesh);
  }

  /** Leaves only what can be seen: what lies in this view, and as long as you are on the plot, what can show from there. Without a view, everything. */
  look(view: THREE.Frustum | null, plot = false) {
    const { geometry } = this.mesh;
    this.mesh.material = plot ? this.looks.plot : this.looks.air;
    geometry.clearGroups();
    let [from, to, kind] = [0, 0, 0];
    for (const { start, count, box, late, wet } of this.pieces) {
      if ((late && plot) || (view && !view.intersectsBox(box))) continue;
      if (to === 0 || start - to > GAP || Number(wet) !== kind) {
        if (to > from) geometry.addGroup(from, to - from, kind);
        [from, kind] = [start, Number(wet)];
      }
      to = start + count;
    }
    if (to > from) geometry.addGroup(from, to - from, kind);
  }
}
