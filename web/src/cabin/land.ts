/** The land across the bay, with its trees and houses, the sea out to the horizon, and the air in between. All of it stands where it really is, so it shifts as it should when you walk about. Made by blender/far_model.py. */
import * as THREE from "three";
import { AIR, BEHIND_ALL, CUT_OUT, GRAIN, material, PLACE, SEA, sea as water_, type Shared } from "./looks";
import type { Store } from "./model";
import { Squares, without } from "./squares";

/** The pictures this needs, by the names they have in the model. */
export const PICTURES = ["far", "far-above-square", "far-above-round", "far-trees"];

const TWO_TRIANGLES = [0, 1, 2, 0, 2, 3]; // of a tree's four corners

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
  /** What is only drawn from the air, to make its shaders ready before somebody goes up. */
  spare: THREE.Group;
  /** What a click can meet. */
  ground: THREE.Mesh[];
  /** Where each picture is shown, to put a sharper one in its place. */
  uses: Map<string, THREE.IUniform[]>;
  /** How high the land lies, for the eyes to stay above it. 0 on the sea. */
  height: (x: number, y: number) => number;
  /** Leaves only the land that lies in this view; without one, all of it. */
  look: (view: THREE.Frustum | null) => void;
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
  const air = { air: shared.air, airlight: shared.airlight };
  const water = water_(shared);
  const above = { square: picture("far-above-square"), round_: picture("far-above-round"), squareWindow: window_(far.square), roundWindow: window_(far.round), gains: { value: new THREE.Vector2(shared.gain["far-above-square"], shared.gain["far-above-round"]) } };

  const shore = material(shared, "outside", { map: picture("far"), gain: { value: shared.gain.far }, grains: shared.grains, ...above, ...air, ...water }, /* glsl */ `
    varying vec2 on; varying vec3 at;
    void main() { on = uv; vec4 w = modelMatrix * vec4(position, 1.0); at = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }`, SEA + GRAIN + AIR + ABOVE + /* glsl */ `
    uniform sampler2D map; varying vec2 on; varying vec3 at;
    void main() {
      vec3 c = lightIn(texture2D(map, on).rgb, gain), dx = dFdx(at), dy = dFdy(at);
      #ifndef PLAIN
      if (max(length(dx), length(dy)) < 0.03) { mat3x2 m = flatOn(normalize(cross(dx, dy))); c *= grainAt(3, m * at, m * dx, m * dy, 0.8); } // the islets, from the jetty
      #endif
      #ifndef FROM_PLOT
      float down = downOn(at);
      if (down > 0.0 && at.z > 0.6) c = mix(c, fromAbove(at.xy), down * 0.85);
      #endif
      #ifndef DRY
      if (at.z < 0.0) {
        if (mirror > 0.5) discard;
        #ifdef SHALLOW
        if (at.z < -0.35) discard; // further down it is the bottom of the near ground that you see round the islets
        #endif
        vec3 p = surfaceAbove(at);
        c = mirrored(drowned(c, at), p, ripples(p));
      }
      #endif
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

  const sea = new THREE.Mesh(new THREE.PlaneGeometry(48000, 48000), material(shared, "outside", { ...air, ...water }, BEHIND_ALL, SEA + AIR + /* glsl */ `
    varying vec3 at;
    void main() { gl_FragColor = give(hazed(mirrored(DEEP, at, ripples(at)), at), 1.0); }`, { depthWrite: false }));
  sea.renderOrder = 9; // after the sky, and both only where there is nothing else: it is the sea that takes the most work
  sea.frustumCulled = false;

  const group = new THREE.Group();
  const whole = [store.mesh("far", shore), store.mesh("far-things", shore), store.mesh("far-ground-square", rest), store.mesh("far-ground-round", rest)]; // the shore, its houses and stones, and what is only seen from the air
  group.add(...whole);
  const middle: [number, number] = [-6, 8]; // of the plot: from there what you see lies side by side in the list
  const air_ = [without(shore, "DRY"), shore];
  const islets = [air_[0], without(shore, "SHALLOW")];
  const wet = without(shore, "FROM_PLOT"); // nobody there looks down on it
  const squares = [
    new Squares(whole[0], 160, { middle, looks: { plot: [without(shore, "FROM_PLOT", "DRY", "PLAIN"), wet], air: air_ } }), // and nobody comes as close as the grain shows, but for the islets
    new Squares(whole[1], 160, { middle, looks: { plot: [without(shore, "FROM_PLOT", "DRY"), without(wet, "SHALLOW")], air: islets } }),
    new Squares(whole[2], 320, { middle, looks: { plot: [rest, rest], air: [rest, rest] }, shown: far.shown[0] }),
    new Squares(whole[3], 3500, { middle, looks: { plot: [rest, rest], air: [rest, rest] }, shown: far.shown[1] }),
  ];

  // ---------- trees ----------
  const { turns, kinds, near, low, step } = far.trees;
  const place = store.table("far-place") as Uint16Array; // x, y, foot, and which column of the sheet
  const looks = store.table("far-looks") as Uint8Array; // how wide and how high next to its picture, its tone, and its light
  const count = place.length / 4;
  // All of them are one mesh, four corners each with the same numbers, and only its list of corners is put in order. It is drawn faster than the same picture many times over.
  const card = new THREE.BufferGeometry();
  const four = <T extends Uint16Array | Uint8Array>(into: T, each: number, from: T, row: number, first: number) => {
    for (let i = 0; i < count; i++) for (let corner = 0; corner < 4; corner++) for (let k = 0; k < each; k++) into[(i * 4 + corner) * each + k] = from[i * row + first + k];
    return into;
  };
  card.setAttribute("tree", new THREE.BufferAttribute(four(new Uint16Array(count * 16), 4, place, 4, 0), 4));
  card.setAttribute("size", new THREE.BufferAttribute(four(new Uint8Array(count * 8), 2, looks, 6, 0), 2, true));
  card.setAttribute("tone", new THREE.BufferAttribute(four(new Uint8Array(count * 16), 4, looks, 6, 2), 4, true));
  const corners = new THREE.BufferAttribute(count * 4 > 65535 ? new Uint32Array(count * 6) : new Uint16Array(count * 6), 1);
  corners.setUsage(THREE.DynamicDrawUsage);
  card.setIndex(corners);
  const all = Float32Array.from({ length: count * 3 }, (_, i) => place[Math.floor(i / 3) * 4 + (i % 3)] * step[i % 3] + low[i % 3]);
  const tall = Float32Array.from({ length: count }, (_, i) => (looks[i * 6 + 1] / 127.5) * kinds[place[i * 4 + 3]][1]);
  const order = new Uint32Array(count);
  const away = new Uint16Array(count); // in steps that grow with the distance
  const steps = new Uint32Array(1025);
  const from = new THREE.Vector3(1e9, 0, 0);
  let plot = false; // whether the eyes are on it
  const sort = (camera: THREE.PerspectiveCamera, screen: number) => {
    const eye = camera.position;
    const off = Math.max(0, Math.hypot(eye.x + 6, eye.y - 8) - 40);
    if (eye.distanceTo(from) < Math.max(4, off * 0.05)) return;
    from.copy(eye);
    plot = off === 0 && eye.z < 14; // there only the trees that can show from it
    wood.material = plot ? trees.plot : trees.air;
    const dot = screen / (2 * Math.tan((camera.fov * Math.PI) / 360)); // points of the screen to a radian
    const least = (phone ? 5 : 3) / dot;
    const upTo = plot ? near : count;
    steps.fill(0);
    for (let i = 0; i < upTo; i++) {
      const [x, y, z] = [all[i * 3] - eye.x, all[i * 3 + 1] - eye.y, all[i * 3 + 2] - eye.z];
      const d = Math.sqrt(x * x + y * y + z * z);
      away[i] = tall[i] < least * d ? 1024 : Math.min(1023, Math.floor(Math.log2(1 + d / 20) * 145)); // 1024: too small to see
      steps[away[i]]++;
    }
    const n = upTo - steps[1024];
    for (let k = 0, sum = 0; k < 1025; k++) [steps[k], sum] = [sum, sum + steps[k]]; // where each step begins
    for (let i = 0; i < upTo; i++) if (away[i] < 1024) order[steps[away[i]]++] = i;
    for (let k = 0; k < n * 6; k++) corners.array[k] = order[(k / 6) | 0] * 4 + TWO_TRIANGLES[k % 6];
    card.setDrawRange(0, n * 6);
    corners.clearUpdateRanges();
    corners.addUpdateRange(0, n * 6);
    corners.needsUpdate = true;
  };
  const [n, m] = [kinds.length.toFixed(1), turns.toFixed(1)];
  const wood = new THREE.Mesh(card, material(shared, "outside", { map: picture("far-trees"), gain: { value: shared.gain["far-trees"] }, kinds: { value: kinds.map((k) => new THREE.Vector4(...k)) }, low: three(low), step_: three(step), ...air }, /* glsl */ `
    attribute vec4 tree, tone; attribute vec2 size; // where it stands and its column of the sheet; how light; how wide and high
    uniform vec3 low, step_; // the places are kept in steps
    uniform vec3 air, airlight;
    uniform vec4 kinds[${kinds.length}]; // how wide and high the picture is in metres, and the part of it that the tree fills
    varying vec2 one, two; varying float share, solid, high; varying vec3 look, haze;
    void main() {
      vec4 foot = vec4(tree.xyz * step_ + low, tree.w), k = kinds[int(foot.w + 0.5)];
      int corner = gl_VertexID & 3; // from the left one at the foot, all the way round
      vec2 way = cameraPosition.xy - foot.xy, part = vec2(corner == 1 || corner == 2 ? 0.5 : -0.5, corner > 1 ? 1.0 : 0.0) * k.zw;
      float side = atan(way.y, way.x), turn = mod(side / 6.2831853 * ${m} + 0.7 * fract(foot.x * 3.7) - 0.35 + ${m}, ${m}), row = floor(turn); // from the side you see, or the sun would shine on the wrong one
      share = smoothstep(0.35, 0.65, turn - row);
      #ifdef FROM_PLOT
      row = mod(row + step(0.5, turn - row), ${m}); // from there you see them from one side only: no need to mix two pictures
      #endif
      vec3 at = foot.xyz + vec3(-sin(side), cos(side), 0.0) * (part.x * k.x * size.x * 2.0) + vec3(0.0, 0.0, part.y * k.y * size.y * 2.0);
      vec2 grid = vec2(${n}, ${m}), tile = mix(vec2(0.006), vec2(0.994), vec2(part.x + 0.5, 1.0 - part.y));
      one = (vec2(foot.w, row) + tile) / grid;
      two = (vec2(foot.w, mod(row + 1.0, ${m})) + tile) / grid;
      float steep = (cameraPosition.z - foot.z - k.y * size.y) / max(length(way), 0.1);
      solid = (1.0 - smoothstep(1.2, 2.4, steep)) * smoothstep(1.5, 4.0, length(way));
      vec3 left = exp(-length(cameraPosition - at) * air);
      high = at.z;
      haze = airlight * (1.0 - left);
      look = left * tone.rgb * 2.0 * tone.a * mix(0.55, 1.08, smoothstep(0.0, 0.75, part.y)); // dark under the others, light at the top
      gl_Position = projectionMatrix * viewMatrix * vec4(at, 1.0);
    }`, /* glsl */ `
    uniform sampler2D map; varying vec2 one, two; varying float share, solid, high; varying vec3 look, haze;
    void main() {
      if (mirror > 0.5 && high < 0.0) discard;
      vec4 c = texture2D(map, one);
      #ifndef FROM_PLOT
      c = mix(c, texture2D(map, two), share);
      #endif
      float a = clamp((c.a - 0.40) / max(fwidth(c.a), 0.08) + 0.5, 0.0, 1.0) * solid;
      if (a < 0.04) discard;
      gl_FragColor = give(lightIn(c.rgb, gain) * look + haze, a);
    }`, CUT_OUT));
  const trees = { plot: without(wood.material, "FROM_PLOT"), air: wood.material };
  wood.frustumCulled = false;
  wood.renderOrder = 6;
  group.add(wood);

  // ---------- how high it is ----------
  const [x0, y0, x1, y1] = far.square;
  const cell = 10;
  const row = Math.ceil((x1 - x0) / cell);
  const high = new Float32Array(row * Math.ceil((y1 - y0) / cell));
  const tallest = high.length / row - 1;
  for (const mesh of whole.slice(0, 3)) {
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
  const spare = new THREE.Group();
  spare.add(new THREE.Mesh(whole[0].geometry, [...air_, islets[1]]), new THREE.Mesh(card, trees.air));
  return { group, spare, sea, ground: whole, uses, height, sort, look: (view) => squares.forEach((one) => one.look(view, plot)) };
}

/** The noise of the sea alone. */
const SEA_NOISE = /* glsl */ `
float hash(vec2 p) { p = fract(p * vec2(0.1031, 0.1030)); p += dot(p, p.yx + 33.33); return fract((p.x + p.y) * p.x); }
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}`;
