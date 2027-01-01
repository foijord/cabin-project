/** Fetches the model made by blender/web_model.py and blender/web_pack.py. Metres, x east, y north, z up from the sea. */
import * as THREE from "three";
import { gunzipSync } from "three/examples/jsm/libs/fflate.module.js";

export interface Axes {
  origin: [number, number];
  across: [number, number];
  inland: [number, number];
  floor: number;
}
interface Shape {
  points: number;
  corners: number;
  low: number[];
  step: number[];
  place: number;
  uv?: number;
  normal?: number;
  index: number;
  wide: boolean;
}
export interface Room {
  name: string;
  label: [number, number];
  ring: [number, number][];
}
export interface Model {
  gain: Record<string, number>;
  /** The way to the sun, and how much red, green and blue there is of each part of a clear sky. */
  sky: { sun: [number, number, number]; clear: [number, number, number][] };
  /** What the page calls a file: the name it has, which changes with what is in it, and its size. */
  files: Record<string, [name: string, size: number]>;
  shapes: Record<string, Shape>;
  cabin: Axes & { deck: number; half: number; long: number; wall: number; loft: { from: number; floor: number }; slope: number; ridge: number; ceiling: number; inside: number; rooms: Room[]; light?: number[] };
  storage: Axes & { walls: [number, number, number, number]; wall: number; height: number; head: number; areas: [storage: number, tankRoom: number]; tank: [number, number] };
  /** Pipes as lines of points, with how thick they are drawn, and the eight corners of the sewage tank. */
  pipes: { kind: string; thick: number; run: number[][] }[];
  tank: number[][];
  deck: [number, number][];
  /** The roofed place outdoors, in axes of its own from its middle, across with the open side at the plus end: how far its roof and its walls reach, its floor above the sea, how high it is under the eaves, and its size. */
  place: Axes & { roof: [number, number, number, number]; walls: [number, number, number, number]; floor: number; high: number; area: number };
  /** The floor of today's cabin and the boards of its terrace, above the sea. */
  today: { floor: number; boards: number };
  /** What the pictures of the ground cover, and a patch of bare rock in the near one: x, y and half its width. */
  above: { near: number[]; wide: number[]; rock: number[] };
  /** Every tree as x, y, z, size, kind, light, and the stages it stands in: 1 for the new cabin, 2 today, 4 while it is dug out, added up. */
  trees: { turns: number; kinds: [number, number, number, number][]; stand: number[][] };
  /** The place as it is today, and dug out: the shapes that are only there, in a file of their own, and what the picture of the ground covers. */
  stages: Record<string, { shapes: Record<string, Shape>; above: number[] }>;
  /** How wide and high the pictures of the plants are, in metres. */
  plants?: [number, number][];
  /** Cubic metres to dig and to fill, the deepest point, the area of the pit, lorry loads, and how much soil is taken to lie on the rock. */
  dig?: { rock: number; soil: number; fill: number; deepest: number; area: number; loads: number; soilDepth: number; thickest: number; parts: { name: string; rock: number; soil: number; fill: number; deepest: number; at: number[] }[] };
  /** The new cabin as a few lines. */
  outline?: number[][][];
  /** Lists of numbers that are not shapes, in the same file: where each begins, its rows and columns, and how many bytes a number has. */
  tables: Record<string, { at: number; rows: number; columns: number; bytes: number }>;
  /** The land across the bay: its trees, the ground that its two pictures from above cover, and what the air does to the light per metre. See land.ts. */
  far?: { shown: number[]; trees: { turns: number; kinds: [number, number, number, number][]; near: number; low: number[]; step: number[] }; square: number[]; round: number[]; air: number[]; airlight: number[] };
}

const folder = new URL("cabin/", document.baseURI);

/** Puts numbers back in order that were packed column by column, each as what it differs from the one above it, with low and high bytes apart. See folded() in web_pack.py. */
function unfold(data: ArrayBuffer, at: number, rows: number, columns: number, bytes: number) {
  const size = rows * columns * bytes;
  const packed = new Uint8Array(data.slice(at, at + size));
  const out = new Uint8Array(data, at, size);
  for (let c = 0; c < columns; c++) {
    let sum = 0;
    for (let r = 0; r < rows; r++) {
      for (let b = 0, k = c * bytes * rows + r, scale = 1; b < bytes; b++, k += rows, scale *= 256) sum += packed[k] * scale;
      if (bytes === 4) sum >>>= 0;
      else sum &= bytes === 2 ? 0xffff : 0xff;
      for (let b = 0, k = (r * columns + c) * bytes; b < bytes; b++) out[k + b] = (sum >>> (8 * b)) & 0xff;
    }
  }
}

/** Which way the grain runs at every corner, and what kind of surface it is, from the fourth number of each point. See grain_code in web_pack.py. */
function grainOf(places: Uint16Array): Int8Array {
  const out = new Int8Array(places.length);
  for (let i = 3; i < places.length; i += 4) {
    const code = places[i];
    if (!code) continue;
    const rest = code & 8191;
    const u = (Math.floor(rest / 127) - 31) / 31;
    const v = ((rest % 127) - 63) / 63;
    const [x, y] = [(u + v) / 2, (u - v) / 2];
    const z = Math.max(0, 1 - Math.abs(x) - Math.abs(y));
    const long = Math.hypot(x, y, z);
    out[i - 3] = Math.round((x / long) * 127);
    out[i - 2] = Math.round((y / long) * 127);
    out[i - 1] = Math.round((z / long) * 127);
    out[i] = code >> 13;
  }
  return out;
}

export class Store {
  model!: Model;
  private shapes = new Map<string, ArrayBuffer>(); // by stage, and what is always there under ""
  private have = 0;
  private want = 1;
  constructor(private progress: (share: number) => void) {}

  async open(first: string[]) {
    this.model = await (await this.ask("model.json", "no-cache")).json(); // always asked for again, so that it names the files of the newest version
    const size = (name: string) => this.model.files[name][1];
    this.want = [...first.map((n) => `${n}.webp`), "shapes.bin"].reduce((sum, name) => sum + size(name), 0);
    const data = this.unpack(await this.bytes("shapes.bin"), this.model.shapes);
    for (const t of Object.values(this.model.tables)) unfold(data, t.at, t.rows, t.columns, t.bytes);
    this.shapes.set("", data);
  }

  table(name: string): Uint8Array | Uint16Array {
    const { at, rows, columns, bytes } = this.model.tables[name];
    return new (bytes === 2 ? Uint16Array : Uint8Array)(this.shapes.get("")!, at, rows * columns);
  }

  /** The shapes of one more stage. */
  async more(stage: string) {
    if (!this.shapes.has(stage)) this.shapes.set(stage, this.unpack(await this.bytes(`shapes-${stage}.bin`), this.model.stages[stage].shapes));
  }

  private unpack(zipped: ArrayBuffer, shapes: Record<string, Shape>): ArrayBuffer {
    const open = gunzipSync(new Uint8Array(zipped));
    const data = open.buffer.slice(open.byteOffset, open.byteOffset + open.byteLength) as ArrayBuffer;
    for (const s of Object.values(shapes)) {
      unfold(data, s.place, s.points, 4, 2);
      if (s.uv !== undefined) unfold(data, s.uv, s.points, 2, 2);
      if (s.normal !== undefined) unfold(data, s.normal, s.points, 4, 1);
      unfold(data, s.index, s.corners, 1, s.wide ? 4 : 2);
    }
    return data;
  }

  private find(name: string): [Shape, ArrayBuffer] {
    const stage = name.split("-")[0];
    return stage in this.model.stages ? [this.model.stages[stage].shapes[name], this.shapes.get(stage)!] : [this.model.shapes[name], this.shapes.get("")!];
  }

  private async ask(name: string, cache: RequestCache = "default") {
    const answer = await fetch(new URL(name, folder), { cache });
    if (answer.status === 404 && this.model) throw new Error("There is a newer version of the model. Reload the page to see it.");
    if (!answer.ok) throw new Error(`${name} could not be fetched (${answer.status})`);
    return answer;
  }

  /** A whole file. On a weak connection a download can break off, so it is tried a few times. */
  private async bytes(name: string): Promise<ArrayBuffer> {
    for (let tries = 1; ; tries++) {
      const before = this.have;
      try {
        return await this.download(name, tries > 1);
      } catch (error) {
        this.have = before;
        if (tries === 4) throw error;
        await new Promise((resolve) => setTimeout(resolve, 700 * tries));
      }
    }
  }

  private async download(name: string, again: boolean): Promise<ArrayBuffer> {
    const answer = await this.ask(this.model.files[name][0], again ? "reload" : "default"); // a browser can remember that a file was not there
    if (!answer.body) return answer.arrayBuffer();
    const reader = answer.body.getReader();
    const parts: Uint8Array[] = [];
    let size = 0;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      parts.push(value);
      size += value.length;
      this.have += value.length;
      this.progress(Math.min(1, this.have / this.want));
    }
    const all = new Uint8Array(size);
    let at = 0;
    for (const part of parts) {
      all.set(part, at);
      at += part.length;
    }
    return all.buffer;
  }

  private async image(name: string): Promise<HTMLImageElement> {
    const address = URL.createObjectURL(new Blob([await this.bytes(`${name}.webp`)], { type: "image/webp" }));
    const image = new Image();
    image.src = address;
    await image.decode();
    URL.revokeObjectURL(address); // the picture is decoded: the address has done its work
    return image;
  }

  /** Grey pictures one under the other in a file, each to be laid out over and over again. */
  async layers(name: string, sharp: number): Promise<THREE.DataArrayTexture> {
    const image = await this.image(name);
    const [side, count] = [image.width, image.height / image.width];
    const paper = Object.assign(document.createElement("canvas"), { width: side, height: side }).getContext("2d", { willReadFrequently: true })!;
    const grey = new Uint8Array(side * side * count);
    for (let k = 0; k < count; k++) {
      paper.drawImage(image, 0, -k * side);
      const { data } = paper.getImageData(0, 0, side, side);
      for (let i = 0, at = k * side * side; i < side * side; i++) grey[at + i] = data[4 * i];
    }
    const texture = new THREE.DataArrayTexture(grey, side, side, count);
    texture.format = THREE.RedFormat;
    texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
    texture.minFilter = THREE.LinearMipmapLinearFilter;
    texture.magFilter = THREE.LinearFilter;
    texture.generateMipmaps = true;
    texture.anisotropy = sharp;
    texture.needsUpdate = true;
    return texture;
  }

  async picture(name: string, sharp: number): Promise<THREE.Texture> {
    const texture = new THREE.Texture(await this.image(name));
    texture.colorSpace = THREE.NoColorSpace;
    texture.flipY = false;
    texture.anisotropy = /^(far-)?trees/.test(name) ? 1 : sharp; // flat trees always face you
    if (name.includes("above-")) texture.wrapS = texture.wrapT = THREE.MirroredRepeatWrapping; // the ground reaches a little further than its picture
    texture.needsUpdate = true;
    return texture;
  }

  shape(name: string): THREE.BufferGeometry {
    const [s, data] = this.find(name);
    const made = new THREE.BufferGeometry();
    made.setAttribute("position", new THREE.BufferAttribute(new Uint16Array(data, s.place, s.points * 4), 4, true));
    if (s.uv !== undefined) {
      made.setAttribute("uv", new THREE.BufferAttribute(new Uint16Array(data, s.uv, s.points * 2), 2, true));
      made.setAttribute("grain", new THREE.BufferAttribute(grainOf(new Uint16Array(data, s.place, s.points * 4)), 4));
    }
    if (s.normal !== undefined) made.setAttribute("normal", new THREE.BufferAttribute(new Int8Array(data, s.normal, s.points * 4), 4, true));
    made.setIndex(new THREE.BufferAttribute(s.wide ? new Uint32Array(data, s.index, s.corners) : new Uint16Array(data, s.index, s.corners), 1));
    return made;
  }

  /** A mesh in its right place: the points are kept as fractions of the box they fill. */
  mesh(name: string, material: THREE.Material): THREE.Mesh {
    const [s] = this.find(name);
    const made = new THREE.Mesh(this.shape(name), material);
    made.position.fromArray(s.low);
    made.scale.set(s.step[0] * 65535, s.step[1] * 65535, s.step[2] * 65535);
    made.name = name;
    made.updateMatrixWorld();
    made.matrixAutoUpdate = false;
    return made;
  }
}

/** Triangles sorted into squares of one metre, so that finding the floor or a wall close by takes no time, also on a phone. */
export class Solid {
  private squares = new Map<number, number[]>();
  private corners: Float32Array;
  private from = new THREE.Vector3();
  private e1 = new THREE.Vector3();
  private e2 = new THREE.Vector3();
  private p = new THREE.Vector3();
  private q = new THREE.Vector3();

  constructor(meshes: THREE.Mesh[]) {
    const count = meshes.reduce((sum, mesh) => sum + mesh.geometry.index!.count, 0);
    this.corners = new Float32Array(count * 3);
    let n = 0;
    for (const { geometry, position, scale } of meshes) {
      const at = geometry.getAttribute("position");
      const index = geometry.index!;
      for (let i = 0; i < index.count; i++) {
        const k = index.getX(i);
        this.corners[n++] = at.getX(k) * scale.x + position.x;
        this.corners[n++] = at.getY(k) * scale.y + position.y;
        this.corners[n++] = at.getZ(k) * scale.z + position.z;
      }
    }
    const c = this.corners;
    for (let i = 0; i < c.length; i += 9) {
      const x1 = Math.floor(Math.max(c[i], c[i + 3], c[i + 6]));
      const y1 = Math.floor(Math.max(c[i + 1], c[i + 4], c[i + 7]));
      for (let x = Math.floor(Math.min(c[i], c[i + 3], c[i + 6])); x <= x1; x++)
        for (let y = Math.floor(Math.min(c[i + 1], c[i + 4], c[i + 7])); y <= y1; y++) {
          const key = x * 4096 + y;
          const square = this.squares.get(key);
          if (square) square.push(i);
          else this.squares.set(key, [i]);
        }
    }
  }

  /** The first triangle on the way: how far it is, and which way it faces. Only for steps of a metre or so, or straight up or down. */
  hit(from: THREE.Vector3, way: THREE.Vector3, far: number): { far: number; faces: THREE.Vector3 } | null {
    const { corners: c, e1, e2, p, q } = this;
    let best = far;
    let which = -1;
    const end = from.clone().addScaledVector(way, far);
    for (let x = Math.floor(Math.min(from.x, end.x)); x <= Math.floor(Math.max(from.x, end.x)); x++)
      for (let y = Math.floor(Math.min(from.y, end.y)); y <= Math.floor(Math.max(from.y, end.y)); y++)
        for (const i of this.squares.get(x * 4096 + y) ?? []) {
          e1.set(c[i + 3] - c[i], c[i + 4] - c[i + 1], c[i + 5] - c[i + 2]);
          e2.set(c[i + 6] - c[i], c[i + 7] - c[i + 1], c[i + 8] - c[i + 2]);
          p.crossVectors(way, e2);
          const det = e1.dot(p);
          if (Math.abs(det) < 1e-9) continue;
          this.from.set(from.x - c[i], from.y - c[i + 1], from.z - c[i + 2]);
          const u = this.from.dot(p) / det;
          if (u < 0 || u > 1) continue;
          q.crossVectors(this.from, e1);
          const v = way.dot(q) / det;
          if (v < 0 || u + v > 1) continue;
          const t = e2.dot(q) / det;
          if (t > 0 && t < best) {
            best = t;
            which = i;
          }
        }
    if (which < 0) return null;
    e1.set(c[which + 3] - c[which], c[which + 4] - c[which + 1], c[which + 5] - c[which + 2]);
    e2.set(c[which + 6] - c[which], c[which + 7] - c[which + 1], c[which + 8] - c[which + 2]);
    return { far: best, faces: new THREE.Vector3().crossVectors(e1, e2).normalize() };
  }
}

/** From a building's own axes (x across, t inland, h above its floor) to the world. */
export function place(axes: Axes, x: number, t: number, h: number): THREE.Vector3 {
  const [ox, oy] = axes.origin;
  return new THREE.Vector3(ox + axes.across[0] * x + axes.inland[0] * t, oy + axes.across[1] * x + axes.inland[1] * t, axes.floor + h);
}

/** The other way round. */
export function within(axes: Axes, p: THREE.Vector3): [number, number, number] {
  const dx = p.x - axes.origin[0];
  const dy = p.y - axes.origin[1];
  return [dx * axes.across[0] + dy * axes.across[1], dx * axes.inland[0] + dy * axes.inland[1], p.z - axes.floor];
}

/** How many square metres a ring of corners holds. */
export function area(ring: [number, number][]): number {
  return Math.abs(ring.reduce((sum, [x, y], i) => sum + x * ring[(i + 1) % ring.length][1] - ring[(i + 1) % ring.length][0] * y, 0)) / 2;
}

export function inside(ring: [number, number][], x: number, y: number): boolean {
  let hit = false;
  ring.forEach(([x0, y0], i) => {
    const [x1, y1] = ring[(i + 1) % ring.length];
    if (y0 > y !== y1 > y && x < ((x1 - x0) * (y - y0)) / (y1 - y0) + x0) hit = !hit;
  });
  return hit;
}
