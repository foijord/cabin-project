/** The land across the bay, with its trees and houses, the sea out to the horizon, and the air in between. All of it stands where it really is, so it shifts as it should when you walk about. Made by blender/far_model.py. */
import * as THREE from "three";
import { CUT_OUT, GRAIN, material, PLACE, SEA, sea as water_, type Shared } from "./looks";
import type { Store } from "./model";

/** The pictures this needs, by the names they have in the model. */
export const PICTURES = ["far", "far-above-square", "far-above-round", "far-trees"];

const AIR = /* glsl */ `
uniform vec3 air, airlight; // how much of the light is lost per metre, and what comes instead
vec3 hazed(vec3 c, vec3 at) { vec3 left = exp(-length(cameraPosition - at) * air); return c * left + airlight * (1.0 - left); }`;

/** What the land looks like from straight above, with the trees on it: fine in the square round the bay, coarse further out. */
const ABOVE = /* glsl */ `
uniform sampler2D square, round_; uniform vec4 squareWindow, roundWindow; uniform vec2 gains;
vec2 on_(vec2 p, vec4 w) { return vec2(p.x - w.x, w.y - p.y) * w.zw; }
vec3 fromAbove(vec2 p) {
  vec2 a = on_(p, squareWindow), b = min(a, 1.0 - a);
  float inside = smoothstep(0.0, 0.02, min(b.x, b.y));
  vec3 c = vec3(0.0);
  if (inside < 1.0) c = lightIn(texture2D(round_, on_(p, roundWindow)).rgb, gains.y);
  if (inside > 0.0) c = mix(c, lightIn(texture2D(square, clamp(a, 0.0, 1.0)).rgb, gains.x), inside);
  return c;
}
/** 0 as you look along the land, 1 as you look down on it: then the trees, which are flat, give way to the picture that has them from above. */
float downOn(vec3 at) { vec3 v = cameraPosition - at; return smoothstep(1.2, 2.4, v.z / max(length(v.xy), 0.1)); }`;

export interface Far {
  group: THREE.Group;
  /** The sea, which is drawn before everything else. */
  sea: THREE.Mesh;
  /** What a click can meet. */
  ground: THREE.Mesh[];
  /** Where each picture is shown, to put a sharper one in its place. */
  uses: Map<string, THREE.IUniform[]>;
  /** How high the land lies, for the eyes to stay above it. 0 on the sea. */
  height: (x: number, y: number) => number;
  /** Puts the trees in order for these eyes: the nearest first, and none that would be smaller than a few points of the screen. */
  sort: (camera: THREE.PerspectiveCamera, tall: number) => void;
}

export function farLand(store: Store, shared: Shared, maps: Map<string, THREE.Texture>, phone: boolean): Far {
  const far = store.model.far!;
  const uses = new Map<string, THREE.IUniform[]>(PICTURES.map((name) => [name, []]));
  const picture = (name: string) => {
    const use = { value: maps.get(name)! };
    uses.get(name)!.push(use);
    return use;
  };
  const three = (v: number[]) => ({ value: new THREE.Vector3(v[0], v[1], v[2]) });
  const window_ = (w: number[]) => ({ value: new THREE.Vector4(w[0], w[3], 1 / (w[2] - w[0]), 1 / (w[3] - w[1])) });
  const air = { air: three(far.air), airlight: three(far.airlight) };
  const water = water_(shared);
  const above = { square: picture("far-above-square"), round_: picture("far-above-round"), squareWindow: window_(far.square), roundWindow: window_(far.round), gains: { value: new THREE.Vector2(shared.gain["far-above-square"], shared.gain["far-above-round"]) } };

  const shore = material(shared, "outside", { map: picture("far"), gain: { value: shared.gain.far }, grains: shared.grains, ...above, ...air, ...water }, /* glsl */ `
    varying vec2 on; varying vec3 at;
    void main() { on = uv; vec4 w = modelMatrix * vec4(position, 1.0); at = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }`, SEA + GRAIN + AIR + ABOVE + /* glsl */ `
    uniform sampler2D map; varying vec2 on; varying vec3 at;
    void main() {
      vec3 c = lightIn(texture2D(map, on).rgb, gain), dx = dFdx(at), dy = dFdy(at);
      if (max(length(dx), length(dy)) < 0.03) { mat3x2 m = flatOn(normalize(cross(dx, dy))); c *= grainAt(3, m * at, m * dx, m * dy, 0.8); } // the islets, from the jetty
      float down = downOn(at);
      if (down > 0.0 && at.z > 0.6) c = mix(c, fromAbove(at.xy), down * 0.85);
      if (at.z < 0.0) {
        if (mirror > 0.5) discard;
        vec3 p = surfaceAbove(at);
        c = mirrored(drowned(c, at), p, ripples(p));
      }
      gl_FragColor = give(hazed(c, at), 1.0);
    }`);

  const rest = material(shared, "outside", { ...above, ...air }, PLACE, SEA_NOISE + AIR + ABOVE + /* glsl */ `
    varying vec3 at;
    void main() {
      if (at.z < 0.0) discard;
      vec3 c = fromAbove(at.xy);
      float wood = 1.0 - smoothstep(0.10, 0.20, dot(c, vec3(0.2126, 0.7152, 0.0722))), wide = max(length(dFdx(at.xy)), length(dFdy(at.xy)));
      c *= mix(1.0, 0.62 + 0.76 * noise(at.xy * 0.34), wood * (1.0 - smoothstep(0.6, 2.2, wide))); // crowns, where they are large enough to see
      gl_FragColor = give(hazed(c, at), 1.0);
    }`);

  const sea = new THREE.Mesh(new THREE.PlaneGeometry(48000, 48000), material(shared, "outside", { ...air, ...water }, PLACE, SEA + AIR + /* glsl */ `
    varying vec3 at;
    void main() { gl_FragColor = give(hazed(mirrored(vec3(0.002, 0.010, 0.009), at, ripples(at)), at), 1.0); }`, { depthWrite: false, depthTest: false }));
  sea.renderOrder = -1;
  sea.frustumCulled = false;

  const group = new THREE.Group();
  const ground = [store.mesh("far", shore), store.mesh("far-things", shore), store.mesh("far-ground-square", rest), store.mesh("far-ground-round", rest)]; // the shore, its houses and stones, and what is only seen from the air
  group.add(...ground);
  const wide = [2, 3].map((k) => ({ shape: ground[k].geometry, shown: far.shown[k - 2], all: ground[k].geometry.index!.count }));

  // ---------- trees ----------
  const { turns, kinds, near, low, step } = far.trees;
  const place = store.table("far-place") as Uint16Array; // x, y, foot, and which column of the sheet
  const looks = store.table("far-looks") as Uint8Array; // how wide and how high next to its picture, its tone, and its light
  const count = place.length / 4;
  const card = new THREE.InstancedBufferGeometry();
  card.setAttribute("position", new THREE.Float32BufferAttribute([-0.5, 0, 0, 0.5, 0, 0, 0.5, 1, 0, -0.5, 1, 0], 3));
  card.setIndex([0, 1, 2, 0, 2, 3]);
  const feet = new THREE.InstancedBufferAttribute(new Float32Array(count * 4), 4);
  const sizes = new THREE.InstancedBufferAttribute(new Uint8Array(count * 2), 2, true);
  const tones = new THREE.InstancedBufferAttribute(new Uint8Array(count * 4), 4, true);
  card.setAttribute("foot", feet);
  card.setAttribute("size", sizes);
  card.setAttribute("tone", tones);
  const all = Float32Array.from({ length: count * 3 }, (_, i) => place[Math.floor(i / 3) * 4 + (i % 3)] * step[i % 3] + low[i % 3]);
  const tall = Float32Array.from({ length: count }, (_, i) => (looks[i * 6 + 1] / 127.5) * kinds[place[i * 4 + 3]][1]);
  const order = Uint32Array.from({ length: count }, (_, i) => i);
  const away = new Float32Array(count);
  const from = new THREE.Vector3(1e9, 0, 0);
  const sort = (camera: THREE.PerspectiveCamera, screen: number) => {
    const eye = camera.position;
    const off = Math.max(0, Math.hypot(eye.x + 6, eye.y - 8) - 40);
    if (eye.distanceTo(from) < Math.max(4, off * 0.05)) return;
    from.copy(eye);
    const plot = off === 0 && eye.z < 14; // on the plot only what can show from it
    for (const { shape, shown, all: every } of wide) shape.setDrawRange(0, plot ? shown : every);
    const dot = screen / (2 * Math.tan((camera.fov * Math.PI) / 360)); // points of the screen to a radian
    const least = (phone ? 5 : 3) / dot;
    let n = 0;
    for (let i = 0; i < (plot ? near : count); i++) {
      const d = Math.hypot(all[i * 3] - eye.x, all[i * 3 + 1] - eye.y, all[i * 3 + 2] - eye.z);
      if (tall[i] < least * d) continue;
      away[i] = d;
      order[n++] = i;
    }
    order.subarray(0, n).sort((a, b) => away[a] - away[b]);
    for (let k = 0; k < n; k++) {
      const i = order[k];
      feet.setXYZW(k, all[i * 3], all[i * 3 + 1], all[i * 3 + 2], place[i * 4 + 3]);
      sizes.array[k * 2] = looks[i * 6];
      sizes.array[k * 2 + 1] = looks[i * 6 + 1];
      for (let c = 0; c < 4; c++) tones.array[k * 4 + c] = looks[i * 6 + 2 + c];
    }
    card.instanceCount = n;
    feet.needsUpdate = sizes.needsUpdate = tones.needsUpdate = true;
  };
  const [n, m] = [kinds.length.toFixed(1), turns.toFixed(1)];
  const wood = new THREE.Mesh(card, material(shared, "outside", { map: picture("far-trees"), gain: { value: shared.gain["far-trees"] }, kinds: { value: kinds.map((k) => new THREE.Vector4(...k)) }, ...air }, /* glsl */ `
    attribute vec4 foot, tone; attribute vec2 size;
    uniform vec4 kinds[${kinds.length}]; // how wide and high the picture is in metres, and the part of it that the tree fills
    varying vec2 one, two; varying float share, solid; varying vec3 at, look;
    void main() {
      vec4 k = kinds[int(foot.w + 0.5)];
      vec2 way = cameraPosition.xy - foot.xy, part = vec2(position.x * k.z, position.y * k.w);
      float side = atan(way.y, way.x), turn = mod(side / 6.2831853 * ${m} + 0.7 * fract(foot.x * 3.7) - 0.35 + ${m}, ${m}), row = floor(turn); // from the side you see, or the sun would shine on the wrong one
      share = smoothstep(0.35, 0.65, turn - row);
      at = foot.xyz + vec3(-sin(side), cos(side), 0.0) * (part.x * k.x * size.x * 2.0) + vec3(0.0, 0.0, part.y * k.y * size.y * 2.0);
      vec2 grid = vec2(${n}, ${m}), tile = mix(vec2(0.006), vec2(0.994), vec2(part.x + 0.5, 1.0 - part.y));
      one = (vec2(foot.w, row) + tile) / grid;
      two = (vec2(foot.w, mod(row + 1.0, ${m})) + tile) / grid;
      float steep = (cameraPosition.z - foot.z - k.y * size.y) / max(length(way), 0.1);
      solid = (1.0 - smoothstep(1.2, 2.4, steep)) * smoothstep(1.5, 4.0, length(way));
      look = tone.rgb * 2.0 * tone.a * mix(0.55, 1.08, smoothstep(0.0, 0.75, part.y)); // dark under the others, light at the top
      gl_Position = projectionMatrix * viewMatrix * vec4(at, 1.0);
    }`, AIR + /* glsl */ `
    uniform sampler2D map; varying vec2 one, two; varying float share, solid; varying vec3 at, look;
    void main() {
      if (mirror > 0.5 && at.z < 0.0) discard;
      vec4 c = mix(texture2D(map, one), texture2D(map, two), share);
      float a = clamp((c.a - 0.40) / max(fwidth(c.a), 0.08) + 0.5, 0.0, 1.0) * solid;
      if (a < 0.04) discard;
      gl_FragColor = give(hazed(lightIn(c.rgb, gain) * look, at), a);
    }`, CUT_OUT));
  wood.frustumCulled = false;
  wood.renderOrder = 6;
  group.add(wood);

  // ---------- how high it is ----------
  const [x0, y0, x1, y1] = far.square;
  const cell = 10;
  const row = Math.ceil((x1 - x0) / cell);
  const high = new Float32Array(row * Math.ceil((y1 - y0) / cell));
  const tallest = high.length / row - 1;
  for (const mesh of ground.slice(0, 3)) {
    const at = mesh.geometry.getAttribute("position");
    const index = mesh.geometry.index!.array;
    const { position: p, scale: s } = mesh;
    const [xs, ys, zs] = [0, 1, 2].map(() => new Float32Array(at.count)); // in squares of the map, and metres up
    for (let i = 0; i < at.count; i++) {
      xs[i] = (at.getX(i) * s.x + p.x - x0) / cell;
      ys[i] = (at.getY(i) * s.y + p.y - y0) / cell;
      zs[i] = at.getZ(i) * s.z + p.z;
    }
    for (let i = 0; i < index.length; i += 3) {
      const [a, b, c] = [index[i], index[i + 1], index[i + 2]];
      const z = Math.max(zs[a], zs[b], zs[c]);
      const [left, right] = [Math.max(0, Math.floor(Math.min(xs[a], xs[b], xs[c]))), Math.min(row - 1, Math.floor(Math.max(xs[a], xs[b], xs[c])))];
      const last = Math.min(tallest, Math.floor(Math.max(ys[a], ys[b], ys[c])));
      for (let y = Math.max(0, Math.floor(Math.min(ys[a], ys[b], ys[c]))); y <= last; y++) for (let x = left; x <= right; x++) if (high[y * row + x] < z) high[y * row + x] = z;
    }
  }
  const height = (x: number, y: number) => {
    const [i, j] = [Math.floor((x - x0) / cell), Math.floor((y - y0) / cell)];
    return i < 0 || j < 0 || i >= row || j * row + i >= high.length ? 0 : high[j * row + i];
  };
  return { group, sea, ground, uses, height, sort };
}

/** The noise of the sea alone. */
const SEA_NOISE = /* glsl */ `
float hash(vec2 p) { p = fract(p * vec2(0.1031, 0.1030)); p += dot(p, p.yx + 33.33); return fract((p.x + p.y) * p.x); }
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}`;
