/** The cabin as it is today, the groundwork and the new cabin, as a model to walk around in. */
import * as THREE from "three";
import { COLORS, digging, share, STEPS, told, type Step } from "./digging";
import { clearGlass, darkGlass, eye, ground, heaven, lookingGlass, painted, trees, type Brightness, type Shared } from "./looks";
import { farLand, PICTURES } from "./land";
import { Squares, without } from "./squares";
import { area, inside, place, Solid, Store, within, type Axes } from "./model";
import { Mover, type Stand } from "./mover";
import { pipes } from "./pipes";
import { growth, heights } from "./plants";
import "./style.css";

type Version = "whole" | "hems" | "rooms";
type StageName = "today" | "dig" | "new";
/** What is only there in one stage, and what you stand on, walk against and tap there. */
interface Stage {
  group: THREE.Group;
  ground: THREE.Object3D[];
  things: THREE.Mesh[];
  earth: Solid;
  built: Solid;
  walls: Solid;
}
const STAGES: Record<StageName, { trees: number; title: string; facts: string }> = {
  today: { trees: 2, title: "The cabin today", facts: "Measured from drone photos taken in 2024. The yard behind it is from an air photo from 2026." },
  dig: { trees: 4, title: "The groundwork", facts: "What has to go before the new cabin can be built, and what goes back." },
  new: { trees: 1, title: "The new cabin", facts: "12.7 × 6.8 m, three bedrooms and hems. Storage under the deck, which is as high as today's, and a roofed place with a fireplace by the annex." },
};
interface Spot {
  id: string;
  name: string;
  stage?: StageName;
  version?: Version;
  stand: () => Stand;
  /** How wide the view is on an upright phone, where the normal width would show too much above and below. */
  upright?: number;
  /** Whether all of it has to show, above the buttons and not behind them. */
  whole?: boolean;
}

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const canvas = $<HTMLCanvasElement>("view");
const phone = matchMedia("(pointer: coarse)").matches;

function fail(error: unknown) {
  $("loading").hidden = true;
  $("problem").hidden = false;
  $("problem-text").textContent = error instanceof Error ? error.message : String(error);
  console.error(error);
}

async function start() {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
  let ratio = Math.min(devicePixelRatio, 2);
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(50, 1, 0.06, 40000);
  const mover = new Mover(camera, canvas);
  const store = new Store((share) => {
    $("bar").style.width = `${Math.round(share * 100)}%`;
  });
  const pictures = ["horizon", "above-wide", "above-near", "cabin-out", "cabin-in", "yard-out", "yard-in", "place", "site", "neighbour", "trees", ...PICTURES];
  await store.open(pictures.map((name) => `${name}-small`));
  const { model } = store;
  const sharp = Math.min(8, renderer.capabilities.getMaxAnisotropy());

  // ---------- what there is to see ----------
  const maps = new Map(await Promise.all(pictures.map(async (name) => [name, await store.picture(`${name}-small`, sharp)] as const)));
  const sky = maps.get("horizon")!;
  for (const texture of [sky]) texture.wrapS = THREE.RepeatWrapping;
  const nothing = new THREE.DataTexture(new Uint8Array(4), 1, 1);
  nothing.needsUpdate = true;
  const depths = new THREE.DepthTexture(16, 16, THREE.UnsignedIntType);
  const reflection = new THREE.WebGLRenderTarget(16, 16, { depthBuffer: true, depthTexture: depths });
  const plain = new THREE.DataArrayTexture(new Uint8Array(6).fill(128), 1, 1, 6); // until the grain is there: no lighter and no darker
  plain.format = THREE.RedFormat;
  plain.needsUpdate = true;
  const shared: Shared = { gain: model.gain, grains: { value: plain }, sky, clear: { value: model.sky.clear.map((c) => new THREE.Vector3(...c)) }, sun: { value: new THREE.Vector3(...model.sky.sun) }, ridge: { value: new THREE.Vector3(...model.cabin.inland, model.cabin.slope) }, reflection: { value: nothing }, depths: { value: nothing }, lens: { value: new THREE.Vector2(camera.near, camera.far) }, project: { value: new THREE.Matrix4() }, time: eye.time, air: { value: new THREE.Vector3(...model.far!.air) }, airlight: { value: new THREE.Vector3(...model.far!.airlight) } };
  const uses = new Map<string, THREE.IUniform[]>(); // where each picture is shown, to put a sharper one in its place
  const groups: Record<Version, THREE.Group> = { whole: new THREE.Group(), hems: new THREE.Group(), rooms: new THREE.Group() };
  const fresh = new THREE.Group(); // what there is only with the new cabin
  fresh.add(groups.whole, groups.hems, groups.rooms);
  scene.add(fresh);

  const add = (name: string, brightness: Brightness, to: THREE.Object3D = scene) => {
    const material = painted(shared, name, maps.get(name)!, brightness);
    uses.set(name, [material.uniforms.map]);
    const mesh = store.mesh(name, material);
    to.add(mesh);
    return mesh;
  };
  const dome = new THREE.Mesh(new THREE.SphereGeometry(1, 48, 32), heaven(shared));
  dome.frustumCulled = false;
  dome.renderOrder = 8; // after all that is solid
  scene.add(dome);
  uses.set("above-wide", []);
  /** The ground with its picture: near the cabin every stage has its own, further out it is the same. */
  const soil = (name: string, window: number[]) => {
    const land = ground(shared, maps.get(name)!, window, maps.get("above-wide")!, model.above.wide, model.above.rock);
    land.uniforms.cover.value = nothing;
    uses.set(name, [land.uniforms.near]);
    uses.get("above-wide")!.push(land.uniforms.wide);
    return land;
  };
  const land = soil("above-near", model.above.near);
  /** For the plants: the ground of each stage, how high it lies, and the map of where lawn and heath are. */
  const lands = new Map<StageName, { mesh: THREE.Mesh; land: THREE.ShaderMaterial; window: number[]; high: THREE.Texture; cover: THREE.Texture | null }>();
  const earthly = (name: string, material: THREE.Material) => {
    const mesh = store.mesh(name, material);
    mesh.geometry.computeVertexNormals(); // to know what is steep
    return mesh;
  };
  const near = earthly("ground-near", land);
  const wide = earthly("ground-wide", land);
  fresh.add(near);
  scene.add(wide);
  lands.set("new", { mesh: near, land, window: model.above.near, high: heights(renderer, near, model.above.near), cover: null });
  const solid: Record<string, THREE.Mesh> = {
    out: add("cabin-out", "outside", groups.whole), in: add("cabin-in", "rooms", groups.whole),
    yard: add("yard-out", "outside", fresh), store: add("yard-in", "store", fresh), site: add("site", "outside"), place: add("place", "outside", fresh), neighbour: add("neighbour", "outside"),
  };
  const squares = [new Squares(near, 12), new Squares(wide, 40), new Squares(solid.site, 12)]; // the meshes with most triangles
  const panes = clearGlass(shared);
  const glass: THREE.Mesh[] = [];
  const dark = darkGlass(shared);
  const distant = Object.assign(without(dark), { polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -8 }); // across the bay a window and its frame are as good as in one plane: the glass goes first
  const pane = (name: string) => {
    const mesh = store.mesh(name, name === "far-dark" ? distant : name.endsWith("-dark") ? dark : panes);
    if (name.endsWith("-clear")) mesh.renderOrder = 30;
    return mesh;
  };
  const isPane = (name: string) => /-(clear|dark)$/.test(name);
  for (const name of Object.keys(model.shapes).filter(isPane)) {
    const mesh = pane(name);
    if (name === "cabin-clear" || name === "yard-clear") glass.push(mesh);
    (name.startsWith("cabin") ? groups.whole : name.startsWith("hems") ? groups.hems : name.startsWith("rooms") ? groups.rooms : /^(yard|place)/.test(name) ? fresh : scene).add(mesh);
  }

  /** What the mirror in the bathroom shows: the room, seen once from the middle of it. */
  const bath = model.cabin.rooms.find((room) => room.name === "Bathroom")?.ring ?? [];
  const [lowest, highest] = [Math.min, Math.max].map((pick) => [0, 1].map((k) => pick(...bath.map((p) => p[k]))));
  const inBath = [lowest[0] + 0.38 * (highest[0] - lowest[0]), lowest[1] + 0.42 * (highest[1] - lowest[1]), 1.45]; // not in the shower
  const mirrored_ = new THREE.WebGLCubeRenderTarget(512, { generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter });
  let mirrorDone = !("cabin-mirror" in model.shapes); // it is drawn when somebody comes indoors
  const reflect_ = () => {
    mirrorDone = true;
    const seer = new THREE.CubeCamera(0.03, 60, mirrored_);
    seer.position.copy(place(model.cabin, inBath[0], inBath[1], inBath[2]));
    const shown = [groups.whole.visible, fresh.visible];
    groups.whole.visible = fresh.visible = true;
    shared.reflection.value = shared.depths.value = nothing; // they cannot be read while they are being drawn
    const air = eye.openAir.value;
    eye.mirror.value = 1;
    eye.openAir.value = 0; // the glass of the shower mirrors the room, not the sky
    seer.update(renderer, scene);
    eye.mirror.value = 0;
    eye.openAir.value = air;
    [groups.whole.visible, fresh.visible] = shown;
  };
  if ("cabin-mirror" in model.shapes) groups.whole.add(store.mesh("cabin-mirror", lookingGlass(shared, mirrored_.texture, model.cabin, [...lowest, 0], [...highest, model.cabin.ceiling], inBath)));

  const card = new THREE.InstancedBufferGeometry();
  card.setAttribute("position", new THREE.Float32BufferAttribute([-0.5, 0, 0, 0.5, 0, 0, 0.5, 1, 0, -0.5, 1, 0], 3));
  card.setIndex([0, 1, 2, 0, 2, 3]);
  const stand = model.trees.stand;
  const feet = new THREE.InstancedBufferAttribute(new Float32Array(stand.length * 3), 3);
  const sorts = new THREE.InstancedBufferAttribute(new Float32Array(stand.length * 3), 3);
  card.setAttribute("foot", feet);
  card.setAttribute("kind", sorts);
  let stage = "new" as StageName;
  const sortedFrom = new THREE.Vector3(1e6, 0, 0);
  let sortedFor = stage;
  /** The nearest trees first, so that the ones behind them cost nothing. Some are cut down for the new cabin. */
  const sortTrees = () => {
    if (camera.position.distanceTo(sortedFrom) < 5 && sortedFor === stage) return;
    sortedFor = stage;
    sortedFrom.copy(camera.position);
    const far = (tree: number[]) => (tree[0] - sortedFrom.x) ** 2 + (tree[1] - sortedFrom.y) ** 2;
    stand.sort((a, b) => far(a) - far(b));
    let n = 0;
    for (const [x, y, z, size, kind, light, where] of stand) {
      if (!(where & STAGES[stage].trees)) continue;
      feet.setXYZ(n, x, y, z);
      sorts.setXYZ(n++, size, kind, light);
    }
    card.instanceCount = n;
    feet.needsUpdate = sorts.needsUpdate = true;
  };
  const wood = new THREE.Mesh(card, trees(shared, maps.get("trees")!, model.trees.kinds, model.trees.turns));
  uses.set("trees", [wood.material.uniforms.map]);
  wood.frustumCulled = false;
  wood.renderOrder = 5;
  scene.add(wood);

  // ---------- the land across the bay, and the sea ----------
  const far = farLand(store, shared, maps, phone);
  const bay = far.sea;
  scene.add(bay, far.group);
  for (const [name, where] of far.uses) uses.set(name, where);
  uses.set("horizon", [panes, dark].map((material) => material.uniforms.sky)); // only mirrored in glass

  // ---------- floors and walls to walk between ----------
  const { cabin, storage, deck, place: roofed } = model;
  const always = [solid.site];
  const stages = new Map<StageName, Stage>([
    ["new", { group: fresh, ground: [near, wide], things: [solid.yard, solid.store, solid.place], earth: new Solid([near, wide]), built: new Solid([solid.yard, solid.place, ...always]), walls: new Solid([solid.in, solid.out, solid.yard, solid.store, solid.place, ...always, ...glass]) }],
  ]);
  const here = () => stages.get(stage)!;
  const down = new THREE.Vector3(0, 0, -1);
  /** The height of the first surface below a point. */
  const below = (what: Solid, p: THREE.Vector3, far = 40) => {
    const hit = what.hit(p, down, far);
    return hit ? p.z - hit.far : -Infinity;
  };
  const [west, south, east, north] = model.above.wide;
  const ours = (x: number, y: number) => x > west && x < east && y > south && y < north;
  mover.ground = (x, y) => Math.max(0, ours(x, y) ? below(here().earth, new THREE.Vector3(x, y, 60), 60) : far.height(x, y)); // or the sea. A roof or a deck does not lift you
  mover.sight = (eye, aim) => {
    let high = -Infinity;
    for (let s = 0.24; s < 1; s += 0.02) high = Math.max(high, (mover.ground(aim.x + (eye.x - aim.x) * s, aim.y + (eye.y - aim.y) * s) - aim.z) / s);
    return aim.z + Math.min(high + 0.15, 1.2 * Math.hypot(eye.x - aim.x, eye.y - aim.y));
  };
  const ray = new THREE.Raycaster();
  /** What the ray meets first: the ground, something that is built, or the sea. */
  const meet = () => {
    ray.near = 0;
    ray.far = 300;
    const house = stage === "new" ? groups[version].children.filter((o) => o instanceof THREE.Mesh && !o.name.includes("-clear")) : [];
    const { ground, things } = here();
    const hit: THREE.Intersection | undefined = ray.intersectObjects([...ground, ...things, ...always, solid.neighbour, ...house, ...far.ground], false)[0];
    const { origin, direction } = ray.ray;
    const sea = origin.z > 0 && direction.z < 0 ? -origin.z / direction.z : Infinity;
    if (sea < Math.min(hit?.distance ?? Infinity, 150)) return { point: ray.ray.at(sea, new THREE.Vector3()), far: sea, hit: null };
    return hit ? { point: hit.point, far: hit.distance, hit } : null;
  };
  mover.ahead = (from, way) => {
    ray.set(from, way);
    return meet()?.far ?? null;
  };
  const upright = (hit: THREE.Intersection) => {
    const at = (hit.object as THREE.Mesh).geometry.getAttribute("position");
    const [a, b, c] = [hit.face!.a, hit.face!.b, hit.face!.c].map((i) => new THREE.Vector3().fromBufferAttribute(at, i).applyMatrix4(hit.object.matrixWorld));
    return Math.abs(b.sub(a).cross(c.sub(a)).normalize().z);
  };
  const inCabin = (p: THREE.Vector3) => {
    const [x, t, h] = within(cabin, p);
    return stage === "new" && Math.abs(x) < cabin.half + 0.2 && t > -0.2 && t < cabin.long + 0.2 && h > -0.3 && h < cabin.ridge - cabin.slope * Math.abs(x);
  };
  /** Eyes open up in a dim room, though not so far that it looks as light as a bright one. */
  const adapt = (p: THREE.Vector3) => {
    const [x, t, h] = within(cabin, p);
    const room = h > cabin.loft.floor && t > cabin.loft.from ? cabin.rooms.length : cabin.rooms.findIndex((r) => inside(r.ring, x, t));
    const light = cabin.light; // of every room, and last of the hems
    return room < 0 || !light ? 1 : Math.min(5, Math.max(0.8, (light[0] / Math.max(light[room], 1e-5)) ** 0.6));
  };
  const inStore = (p: THREE.Vector3) => {
    const [x, t, h] = within(storage, p);
    const [x0, t0, x1, t1] = storage.walls;
    return stage === "new" && x > x0 && x < x1 && t > t0 && t < t1 && h > -0.3 && h < storage.height + 0.1;
  };
  /** Whether this is under, behind or on the roof of the place outdoors. */
  const atPlace = (p: THREE.Vector3) => {
    const [x, t] = within(roofed, p);
    const [x0, t0, x1, t1] = roofed.roof;
    const more = 0.2; // the gutters reach a little further
    return stage === "new" && x > x0 - more && x < x1 + more && t > t0 - more && t < t1 + more && p.z > roofed.floor - 0.3;
  };
  const onDeck = (p: THREE.Vector3) => [[0, 0], [0.12, 0], [-0.12, 0], [0, 0.12], [0, -0.12]].some(([x, y]) => inside(deck, p.x + x, p.y + y));
  /** How high the eyes are above sea level for someone standing here. */
  const standing = (p: THREE.Vector3): number | null => {
    if (inCabin(p)) {
      const [, t, h] = within(cabin, p);
      return cabin.floor + (h > cabin.loft.floor + 0.2 && t > cabin.loft.from ? cabin.loft.floor + 0.95 : 1.6); // the living room has nothing above it to stand on
    }
    if (inStore(p)) return storage.floor + 1.55;
    if (stage === "new" && p.z > cabin.deck + 0.3 && onDeck(p)) return cabin.deck + 1.62; // also by the railing and the chairs
    if (atPlace(p)) {
      const [x, t] = within(roofed, p);
      const behind = x < roofed.walls[0] || t > roofed.walls[3] || t < roofed.walls[1]; // there you stand on the hill, and never up on its roof or its table
      return behind ? mover.ground(p.x, p.y) + 1.65 : roofed.floor + 1.62;
    }
    const from = p.clone().setZ(p.z + 0.2);
    const ground = Math.max(below(here().earth, from), below(here().built, from));
    return ground > -Infinity ? Math.max(ground, 0.2) + 1.65 : null;
  };
  /** Whether there is a house under this place, counted with a little more than its walls. */
  const overHouse = (p: THREE.Vector3) => {
    const [x, t] = within(cabin, p);
    if (stage === "new") return Math.abs(x) < cabin.half + 0.7 && t > -0.7 && t < cabin.long + 0.7;
    return stage === "today" && below(here().built, p.clone().setZ(12)) > model.today.floor + 1.6;
  };
  /** Whether this is the outside of its roof. */
  const isRoof = (p: THREE.Vector3) => {
    const [x, , h] = within(cabin, p);
    return overHouse(p) && (stage === "new" ? h > cabin.ridge - cabin.slope * Math.abs(x) - 0.15 : p.z > model.today.floor + 1.6);
  };
  mover.floor = standing;
  mover.free = (from, step) => {
    for (let tries = 0; tries < 2; tries++) {
      const far = step.length();
      if (far < 1e-6) return step;
      const hit = here().walls.hit(from.clone().setZ(from.z - 0.5), step.clone().normalize(), far + 0.25);
      if (!hit) return step;
      const n = hit.faces.setZ(0).normalize();
      step = step.clone().addScaledVector(n, -step.dot(n));
    }
    return new THREE.Vector3();
  };

  // ---------- places to go ----------
  const at = (axes: Axes, from: number[], to: number[], view: number, foot = true): Stand => ({ eye: place(axes, from[0], from[1], from[2]), aim: place(axes, to[0], to[1], to[2]), wide: view, foot });
  const drop = cabin.deck - cabin.floor;
  const spots: Spot[] = [
    { id: "sea", name: "From the sea", stand: () => ({ eye: new THREE.Vector3(-14, 43, 9), aim: place(cabin, -2.4, 1, 0.6), wide: 62, foot: false }), upright: 50 },
    { id: "rooms", name: "Rooms from above", version: "rooms", stand: () => at(cabin, [0, 12.6, 23], [0, 6.3, 0], 60, false), upright: 33, whole: true },
    { id: "hems", name: "Hems from above", version: "hems", stand: () => at(cabin, [6.5, 14, 14], [0, 6.6, 1.5], 58, false), upright: 44, whole: true },
    { id: "lawn", name: "Lawn", stand: () => ({ eye: new THREE.Vector3(1.2, 20.5, 3.6), aim: new THREE.Vector3(-5.2, 5, 4.1), wide: 72, foot: false }) },
    { id: "deck", name: "Deck", stand: () => at(cabin, [1.0, -1.2, drop + 1.62], [-3.2, -20, -0.6], 84) },
    { id: "place", name: "Outdoor place", stand: () => at(roofed, [4.1, -2.9, 1.62], [-0.3, 0.4, 1.1], 84) },
    { id: "fire", name: "By the fire", stand: () => at(roofed, [-0.8, 1.3, 1.45], [3.0, -1.4, 0.95], 88) },
    { id: "storage", name: "Storage doors", stand: () => at(storage, [8.6, -6.6, 1.7], [4.4, 0.3, 1.8], 81, false) },
    { id: "store-in", name: "In the storage", stand: () => at(storage, [1.5, 0.75, 1.55], [5.3, 4.3, 0.95], 98) },
    { id: "east", name: "East side", stand: () => at(cabin, [4.75, 4.9, 1.45], [4.4, -4.2, -1.7], 78) },
    { id: "tank", name: "Tank room", stand: () => at(storage, [11.9, 0.35, 1.85], [8.15, 1.5, 0.95], 74, false) },
    { id: "pipes", name: "Pipes", version: "rooms", stand: () => at(cabin, [18.5, -3.5, 28], [0.2, 1.2, 0], 63, false), upright: 66, whole: true },
    { id: "arrival", name: "Front door", stand: () => at(cabin, [9, 18, 3.2], [0.4, 8.6, 1.2], 67, false) },
    { id: "hall", name: "Hall", stand: () => at(cabin, [1.08, 5.96, 1.6], [3.05, 6.78, 1.0], 98) },
    { id: "living", name: "Living room", stand: () => at(cabin, [2.55, 0.45, 1.6], [-1.3, 5.6, 1.75], 94) },
    { id: "view", name: "Sea view", stand: () => at(cabin, [0.35, 5.0, 1.6], [-0.3, -6, 1.15], 88) },
    { id: "bedroom-1", name: "Bedroom 1", stand: () => at(cabin, [-0.5, 9.75, 1.6], [-2.5, 11.4, 0.95], 94) },
    { id: "bedroom-2", name: "Bedroom 2", stand: () => at(cabin, [-0.5, 8.3, 1.6], [-2.4, 6.3, 0.95], 94) },
    { id: "bedroom-3", name: "Bedroom 3", stand: () => at(cabin, [0.35, 11.2, 1.6], [2.4, 10.5, 1.0], 94) },
    { id: "bathroom", name: "Bathroom", stand: () => at(cabin, [1.3, 8.35, 1.6], [2.9, 8.6, 1.0], 98) },
    { id: "hems-in", name: "Hems", stand: () => at(cabin, [0, 11.2, cabin.loft.floor + 0.95], [0, 3, cabin.loft.floor + 0.5], 90) },
  ];
  const [sea, , , lawn] = spots;
  const old = { ...cabin, floor: model.today.floor }; // the new cabin's axes, but with heights over today's floor
  const arrival = spots.find((s) => s.id === "arrival")!;
  spots.push(
    { ...sea, id: "today", stage: "today" },
    { ...lawn, id: "today-lawn", stage: "today" },
    { id: "today-deck", name: "Deck", stage: "today", stand: () => at(old, [1.0, -1.4, 1.25], [-3.2, -20, -0.6], 84) },
    { id: "today-porch", name: "Porch", stage: "today", stand: () => at(old, [-2.2, -3.1, 1.25], [-4.7, 3.6, 0.9], 76) },
    { id: "today-east", name: "East side", stage: "today", stand: () => at(old, [4.75, 4.9, 1.36], [4.4, -4.2, -1.7], 78) },
    { id: "today-back", name: "Behind", stage: "today", stand: () => at(old, [1.5, 22, 6.4], [0.3, 10, 0], 62, false) },
    { id: "today-above", name: "From above", stage: "today", stand: () => at(old, [3, 14, 22], [0, 4.6, 0], 60, false), upright: 44, whole: true },
    { ...sea, id: "groundwork", stage: "dig" },
    { id: "dig-above", name: "From above", stage: "dig", stand: () => at(cabin, [11.0, -5.6, 21], [-4.4, 0.5, -0.6], 58, false), upright: 52, whole: true },
    { ...lawn, id: "dig-lawn", stage: "dig" },
    { id: "dig-in", name: "In the pit", stage: "dig", stand: () => at(cabin, [2.5, -4.9, -0.88], [-3.2, 1.6, -0.9], 90) },
    { ...arrival, id: "dig-back", name: "Behind", stage: "dig" },
  );

  let version: Version = "whole";
  const loaded = new Set<Version>(["whole"]);
  const load = async (which: Version) => {
    if (loaded.has(which)) return;
    loaded.add(which);
    try {
      maps.set(which, await store.picture(phone ? `${which}-small` : which, sharp));
      add(which, "open", groups[which]);
      renderer.compile(scene, camera);
    } catch (error) {
      loaded.delete(which);
      throw error;
    }
  };
  const show = async (which: Version) => {
    await load(which);
    version = which;
    for (const name of Object.keys(groups) as Version[]) groups[name].visible = name === which;
    labels.hidden = which !== "rooms" && stage !== "dig";
    if (which !== "rooms") see(false);
  };

  // ---------- the pipes, seen through the ground ----------
  const plumbing = pipes(model);
  plumbing.visible = false;
  plumbing.traverse((o) => o.layers.set(1)); // not mirrored in the sea
  camera.layers.enable(1);
  fresh.add(plumbing);
  const see = (on: boolean) => {
    plumbing.visible = on;
    $("legend").hidden = !on;
    labels.dataset.show = on ? "pipes" : stage === "dig" ? "dig" : "rooms";
  };

  // ---------- names of the rooms, on the view from above ----------
  const labels = $("labels");
  const label = (when: "rooms" | "pipes" | "dig", title: string, more: string) => {
    const tag = document.createElement("div");
    const name = document.createElement("b");
    tag.className = when;
    name.textContent = title;
    tag.append(name, more);
    labels.append(tag);
    return tag;
  };
  const names = cabin.rooms.map((room) => {
    const size = area(room.ring);
    return { tag: label("rooms", room.name, `${size.toFixed(1)} m²`), size, at: place(cabin, room.label[0], room.label[1], 1.5) };
  });
  const runs = model.pipes.map((pipe) => pipe.run);
  const [main, annex, kitchen] = runs;
  const corner = model.tank[1];
  const notes: [string, string, number[]][] = [["Tank and pump", "in its own room", corner], ["From the annex", "runs down by itself", annex[0]], ["Kitchen", "", kitchen[0]], ["Bathroom", "", main[0]], ["To the road", "and the public sewer", runs[runs.length - 2].at(-1)!]];
  const signs = notes.map(([title, more, spot], i) => ({ tag: label("pipes", title, more), size: notes.length - i, at: new THREE.Vector3(...(spot as [number, number, number])) }));
  const parts = (model.dig?.parts ?? []).map((part) => ({ part, tag: label("dig", part.name, ""), size: part.rock, at: new THREE.Vector3(...(part.at as [number, number, number])) }));
  names.sort((a, b) => b.size - a.size); // where there is no space for all, the bigger rooms keep their names
  const placeNames = () => {
    const taken: [number, number, number, number][] = [];
    const [wide, tall] = [canvas.clientWidth, canvas.clientHeight];
    for (const { tag, at: spot } of stage === "dig" ? parts : plumbing.visible ? signs : names) {
      const p = spot.clone().project(camera);
      let y = ((1 - p.y) / 2) * tall;
      const [w, h] = [tag.offsetWidth / 2 + 1, tag.offsetHeight / 2 + 1];
      let x = ((p.x + 1) / 2) * wide;
      if (labels.dataset.show !== "rooms" && x > 0 && x < wide) x = Math.min(Math.max(x, w + 6), wide - w - 6); // whole on a narrow screen
      const from = y;
      for (const box of boxes) {
        if (x + w < box.left || x - w > box.right || y + h < box.top || y - h > box.bottom) continue;
        y = box.top + box.bottom > tall ? box.top - h - 3 : box.bottom + h + 3; // up from what lies below, down from what lies on top
      }
      const free = p.z < 1 && Math.abs(y - from) < 70 && taken.every(([tx, ty, tw, th]) => Math.abs(x - tx) > w + tw || Math.abs(y - ty) > h + th);
      if (free) taken.push([x, y, w, h]);
      tag.style.visibility = free ? "visible" : "hidden";
      tag.style.transform = `translate(-50%, -50%) translate(${x}px, ${y}px)`;
    }
  };

  /** Where the panels and the buttons lie, for the names to keep clear of. */
  let boxes: DOMRect[] = [];
  let low = 0; // how much of the window the buttons at the bottom take
  const panels = [document.querySelector("header")!, ...["stages", "row", "dig", "legend"].map($)];
  const measure = () => {
    boxes = panels.map((panel) => panel.getBoundingClientRect()).filter((box) => box.width > 0);
    low = innerHeight - Math.min(...["stages", "row"].map((id) => $(id).getBoundingClientRect()).filter((box) => box.top > innerHeight / 2).map((box) => box.top), innerHeight);
    const [width, height] = [canvas.clientWidth, canvas.clientHeight];
    camera.setViewOffset(width, height, 0, 0.42 * low, width, height); // the middle of the view is the middle of what the buttons leave free
    stir();
  };
  const watch = new ResizeObserver(measure);
  for (const panel of [canvas, ...panels]) watch.observe(panel);

  /** Nothing but the view: one tap hides the buttons, the panels and the labels, and the next one brings them back. */
  const bare = $<HTMLButtonElement>("bare");
  const strip = () => {
    const on = document.body.classList.toggle("bare");
    bare.setAttribute("aria-pressed", String(on));
    const says = `${on ? "Show" : "Hide"} the buttons and labels`;
    bare.setAttribute("aria-label", says);
    bare.title = `${says} (H)`;
    measure();
  };
  bare.addEventListener("click", strip);
  addEventListener("keydown", (e) => {
    if (e.key.toLowerCase() === "h" && !e.repeat && !e.ctrlKey && !e.metaKey && !e.altKey) strip();
  });

  /** What the line at the top says: the size of the room you are in, or else what this stage is about. */
  const facts = $("facts");
  const describe = () => {
    const { loft } = cabin;
    const sitting = `${(cabin.inside - loft.floor).toFixed(2)} m from the floor to the ridge`;
    let text = "";
    if (version === "rooms" && !plumbing.visible) text = `${(2 * cabin.half * cabin.long).toFixed(0)} m² inside, on one floor.`;
    else if (version === "hems") text = `Hems, ${(2 * cabin.half * (cabin.long - loft.from)).toFixed(0)} m², ${sitting}.`;
    else if (version === "whole" && inCabin(camera.position)) {
      const [x, t, h] = within(cabin, camera.position);
      const room = cabin.rooms.find(({ ring }) => inside(ring, x, t));
      if (h > loft.floor && t > loft.from) text = `Hems, ${sitting}: room to sit, not to stand.`;
      else if (room) text = `${room.name}, ${area(room.ring).toFixed(1)} m², ${t < loft.from ? `${cabin.inside.toFixed(2)} m up to the ridge` : `${cabin.ceiling.toFixed(2)} m high`}.`;
      else return; // in a doorway it says what it said
    } else if (inStore(camera.position)) {
      const [x, t] = within(storage, camera.position);
      const [floor, tankRoom] = storage.areas;
      text = x > storage.tank[0] && t < storage.tank[1] ? `Tank room, ${tankRoom.toFixed(1)} m².` : `Storage, ${floor.toFixed(0)} m², ${storage.height.toFixed(2)} m high at the back and ${storage.head.toFixed(2)} m by the doors.`;
    } else if (atPlace(camera.position) && camera.position.z < roofed.floor + roofed.high) text = `Roofed place outdoors, ${roofed.area.toFixed(0)} m². Open towards the sea, with a fireplace at one end and glass at the other.`;
    else if (stage === "new" && mover.walking && inside(deck, camera.position.x, camera.position.y) && camera.position.z > cabin.deck) text = `Deck, ${area(deck).toFixed(0)} m². The table stands where it stands today.`;
    facts.classList.toggle("here", text !== "");
    text ||= STAGES[stage].facts;
    if (facts.textContent !== text) facts.textContent = text;
  };

  let settle = true; // after a jump the eye is adapted at once

  // ---------- buttons ----------
  const row = $("places");
  const buttons = new Map<string, HTMLButtonElement>();
  const mark = (id: string | null) => {
    for (const [name, button] of buttons) button.setAttribute("aria-pressed", String(name === id));
    if (id) buttons.get(id)!.scrollIntoView({ block: "nearest", inline: "center", behavior: "smooth" });
  };
  // ---------- what the hands do, told the first time ----------
  const hint = $("hint");
  const hands = phone
    ? ["Drag to turn, pinch to zoom, double-tap a point to circle around it", "Drag to look around, tap where you want to go, pinch to leave the ground"]
    : ["Drag to turn, scroll or pinch to zoom, double-click a point to circle around it", "Walk with W A S D and look around with the mouse, or click where you want to go. Scroll to leave the ground"];
  const known = [false, false];
  const tell = () => {
    const now = Number(mover.walking);
    if (!known[now]) hint.textContent = hands[now];
    hint.classList.toggle("gone", known[now]);
  };
  let telling = 0; // the timer while it says what the mouse does now: walking does not take that away at once
  mover.onUse = () => {
    mark(null);
    known[Number(mover.walking)] = true;
    if (!telling) hint.classList.add("gone");
  };
  let times = 0;
  mover.onLook = (on) => {
    document.body.classList.toggle("looking", on);
    clearTimeout(telling);
    telling = 0;
    if (on && document.activeElement instanceof HTMLElement) document.activeElement.blur(); // the space bar does not press "Walk" again
    if (!on || ++times > 2) return tell();
    hint.textContent = "The mouse looks around, W A S D walk, a click takes you to the dot. Esc gives the pointer back";
    hint.classList.remove("gone");
    telling = window.setTimeout(() => {
      telling = 0;
      hint.classList.add("gone");
    }, 7000);
  };

  let opened = false; // whether the roof came off because you backed out of a room
  let roomBefore = false; // whether the eyes were in the cabin in the last picture
  const close = () => {
    opened = false;
    if (version !== "whole") void show("whole").catch(fail);
  };
  const open = () => {
    const [, t, h] = within(cabin, mover.pivot);
    opened = true;
    void show(h > cabin.loft.floor && t > cabin.loft.from ? "hems" : "rooms").catch(fail);
  };
  // ---------- today, the groundwork and the new cabin ----------
  const dig = $("dig");
  const steps = new Map<Step, HTMLButtonElement>();
  let digs: ReturnType<typeof digging> | null = null;
  const choose = (step: Step) => {
    digs?.show(step);
    for (const [name, button] of steps) button.setAttribute("aria-pressed", String(name === step));
    $("dig-text").textContent = told(model)[step];
    for (const { part, tag } of parts) tag.lastChild!.textContent = share(part, step);
    stir();
  };
  if (model.dig) {
    for (const step of STEPS) {
      const button = document.createElement("button");
      button.type = "button";
      button.id = `step-${step}`;
      button.textContent = step[0].toUpperCase() + step.slice(1);
      button.style.setProperty("--color", `#${COLORS[step].toString(16).padStart(6, "0")}`);
      button.addEventListener("click", () => choose(step));
      steps.set(step, button);
      $("steps").append(button);
    }
    $("dig-note").textContent = `An estimate. It takes the ground for bedrock under ${Math.round(model.dig.soilDepth * 100)} cm of soil. Without the trenches for the pipes.`;
  }
  const fetchStage = async (name: "today" | "dig"): Promise<Stage> => {
    const [picture, main] = [`${name}-above-near`, name === "today" ? "today-house" : "dig-pit"];
    const [seen, painted_, cover] = await Promise.all([store.picture(`${picture}-small`, sharp), store.picture(`${main}-small`, sharp), store.picture(`${name}-cover-small`, 1), store.more(name)]);
    maps.set(picture, seen).set(main, painted_);
    const group = new THREE.Group();
    group.visible = false;
    const window_ = model.stages[name].above;
    const own = soil(picture, window_);
    const close_ = earthly(`${name}-ground-near`, own);
    own.uniforms.cover.value = cover;
    lands.set(name, { mesh: close_, land: own, window: window_, high: heights(renderer, close_, window_), cover });
    const thing = add(main, "outside", group);
    const windows = Object.keys(model.stages[name].shapes).filter(isPane).map(pane);
    group.add(close_, ...windows);
    for (const mesh of [close_, thing]) squares.push(new Squares(mesh, 12));
    if (name === "dig") {
      digs = digging(store, model);
      digs.group.traverse((o) => o.layers.set(1));
      group.add(digs.group);
      choose("rock");
    }
    scene.add(group);
    await renderer.compileAsync(group, camera, scene);
    const ground = name === "dig" ? [close_, thing, wide] : [close_, wide]; // the pit is ground too
    const things = name === "dig" ? [] : [thing];
    const clear = windows.filter((mesh) => mesh.name.endsWith("-clear"));
    return { group, ground, things, earth: new Solid(ground), built: new Solid([...things, ...always]), walls: new Solid([thing, ...always, ...clear]) };
  };
  const coming = new Map<StageName, Promise<Stage>>([["new", Promise.resolve(here())]]);
  /** A stage, fetched the first time somebody wants it. */
  const ready = (name: StageName) => {
    let one = coming.get(name);
    if (!one) {
      one = fetchStage(name as "today" | "dig");
      coming.set(name, one);
      one.then((made) => stages.set(name, made), () => coming.delete(name));
    }
    return one;
  };
  const switches = new Map<StageName, HTMLButtonElement>();
  let wantedStage = stage;
  /** Whether there is a floor or a roof of the new cabin where these eyes are, so that they would end up inside something. */
  const shutIn = (p: THREE.Vector3) => {
    const [x, t, h] = within(cabin, p);
    const [a, b, c] = within(storage, p);
    const [x0, t0, x1, t1] = storage.walls;
    return (Math.abs(x) < cabin.half + 0.5 && t > -0.5 && t < cabin.long + 0.5 && h < cabin.ridge + 0.5) || (a > x0 - 0.3 && a < x1 + 0.3 && b > t0 - 0.3 && b < t1 && c < storage.height + 0.4);
  };
  /** Show another stage, seen from where you are now. */
  const turnTo = async (name: StageName, stay = true) => {
    wantedStage = name;
    if (name === stage) return true;
    const button = switches.get(name)!;
    button.classList.add("busy");
    let next: Stage;
    try {
      next = await ready(name);
    } catch (error) {
      console.error(error);
      hint.textContent = error instanceof Error && error.message.includes("newer version") ? error.message : "This could not be fetched. Check the connection and try again.";
      hint.classList.remove("gone");
      return false;
    } finally {
      button.classList.remove("busy");
    }
    if (wantedStage !== name || name === stage) return false; // another one was chosen in the meantime
    opened = false;
    if (version !== "whole") await show("whole");
    see(false);
    here().group.visible = false;
    stage = name;
    next.group.visible = true;
    for (const [other, one] of switches) one.setAttribute("aria-pressed", String(other === name));
    $("title").textContent = STAGES[name].title;
    dig.hidden = name !== "dig";
    labels.hidden = name !== "dig";
    labels.dataset.show = name === "dig" ? "dig" : "rooms";
    const current = spots.find((spot) => buttons.get(spot.id)!.getAttribute("aria-pressed") === "true");
    for (const spot of spots) buttons.get(spot.id)!.hidden = (spot.stage ?? "new") !== name;
    roomBefore = inCabin(camera.position);
    stir();
    if (!stay) return true;
    const first = spots.find((spot) => (spot.stage ?? "new") === name)!;
    const twin = spots.find((spot) => (spot.stage ?? "new") === name && spot.name === current?.name);
    mark(twin?.id ?? null);
    remember((twin ?? first).id);
    if (shutIn(mover.eye)) void goTo(first);
    else if (mover.walking) {
      const high = standing(mover.eye.clone());
      if (high !== null) mover.step(mover.eye.clone().setZ(high));
    }
    return true;
  };
  const remember = (id: string) => {
    try {
      history.replaceState(null, "", `#${id}`);
    } catch {
      /* some frames do not allow it */
    }
  };
  for (const name of Object.keys(STAGES) as StageName[]) {
    const button = $<HTMLButtonElement>(`stage-${name}`);
    button.hidden = name !== "new" && !(name in model.stages);
    button.addEventListener("click", () => void turnTo(name).catch(fail));
    switches.set(name, button);
  }

  const goTo = async (spot: Spot, seconds = 1.6) => {
    if (!(await turnTo(spot.stage ?? "new", false))) return;
    mark(spot.id);
    opened = false;
    const next = spot.version ?? "whole";
    if (next !== version) await show(next).catch(fail);
    see(spot.id === "pipes");
    if (spot.id === "dig-in") choose("pit"); // from down there the rock that has to go would be all round your head
    const stand = spot.stand();
    if (spot.upright && canvas.clientWidth < canvas.clientHeight * 0.8) stand.wide = spot.upright;
    if (spot.whole) stand.wide = (Math.atan((Math.tan((stand.wide * Math.PI) / 360) * innerHeight) / (innerHeight - 0.8 * low)) * 360) / Math.PI;
    mover.go(stand, seconds);
    if (!mover.flying) roomBefore = inCabin(stand.eye);
    if (!seconds) settle = true;
    tell();
  };
  for (const spot of spots) {
    const button = document.createElement("button");
    button.type = "button";
    button.id = `go-${spot.id}`;
    button.textContent = spot.name;
    button.hidden = spot.stage !== undefined;
    button.addEventListener("click", () => {
      void goTo(spot);
      remember(spot.id);
    });
    buttons.set(spot.id, button);
    row.append(button);
  }
  /** Walk to what was tapped: onto a floor or the ground, or up to a wall as far as the way is clear. */
  const walkTo = (hit: THREE.Intersection) => {
    if (hit.point.z < 0.12) return;
    if (upright(hit) > (here().ground.includes(hit.object) ? 0.6 : 0.985)) {
      const spot = hit.point.clone().setZ(hit.point.z + 0.5);
      const high = standing(spot);
      const roof = (hit.object === solid.out && !inCabin(spot) && !inside(deck, spot.x, spot.y)) || (stage === "today" && hit.point.z > cabin.floor + 1) || (hit.object === solid.place && hit.point.z > roofed.floor + 1.9);
      if (high !== null && !roof && high - hit.point.z < 1.9) return mover.step(spot.setZ(high));
    }
    const flat = hit.point.clone().sub(mover.eye).setZ(0);
    const spot = mover.eye.clone().addScaledVector(flat.clone().normalize(), Math.max(0, flat.length() - 1.1));
    const high = standing(spot);
    if (flat.length() > 1.6 && high !== null && Math.abs(high - mover.eye.z) < 1.2) mover.step(spot.setZ(high));
  };
  let tapped: ReturnType<typeof meet> = null;
  mover.onTap = (px, py, twice) => {
    if (!twice) {
      const box = canvas.getBoundingClientRect();
      ray.setFromCamera(new THREE.Vector2(((px - box.left) / box.width) * 2 - 1, 1 - ((py - box.top) / box.height) * 2), camera);
      tapped = meet();
      if (tapped?.hit && mover.walking) {
        mover.onUse();
        walkTo(tapped.hit);
      }
    } else if (tapped) {
      // the point under the first tap, for by the second one you may already have begun to walk
      mover.circle(tapped.point);
      mover.onUse();
      if (opened && !inCabin(tapped.point)) close();
    }
  };
  const walk = $<HTMLButtonElement>("walk");
  walk.addEventListener("click", () => {
    mark(null);
    if (mover.walking) {
      const room = inCabin(mover.eye);
      mover.rise();
      if (room) open();
    } else {
      // down on your feet, a few steps in front of the point you were circling around
      const aim = mover.pivot;
      const back = mover.eye.clone().sub(aim).setZ(0);
      const way = back.lengthSq() > 0.01 ? back.clone().normalize() : new THREE.Vector3(-cabin.inland[0], -cabin.inland[1], 0);
      const spot = new THREE.Vector3();
      const put = (far: number) => {
        spot.copy(aim).addScaledVector(way, far);
        spot.z = inCabin(aim) || inStore(aim) ? aim.z + 0.3 : /* still under the roof, also along the low sides of the hems */ Math.max(aim.z, mover.ground(spot.x, spot.y)) + 0.8;
      };
      let far = Math.min(2.5, back.length());
      put(far);
      close();
      // from a point on a roof you come down outside the house, on the side you see it from
      if (isRoof(aim)) {
        while (far < 25 && overHouse(spot)) put((far += 0.25));
        put(far + 1.2);
      }
      mover.step(spot.setZ(standing(spot) ?? mover.ground(spot.x, spot.y) + 1.65));
      if (!phone) mover.lookAround();
    }
    tell();
  });

  // ---------- drawing ----------
  const virtual = new THREE.PerspectiveCamera();
  const bias = new THREE.Matrix4().set(0.5, 0, 0, 0.5, 0, 0.5, 0, 0.5, 0, 0, 0.5, 0.5, 0, 0, 0, 1);
  const resize = () => {
    renderer.setPixelRatio(ratio);
    renderer.setSize(canvas.clientWidth, canvas.clientHeight, false);
    const k = ratio * (phone ? 0.4 : 0.55);
    reflection.setSize(Math.max(16, Math.round(canvas.clientWidth * k)), Math.max(16, Math.round(canvas.clientHeight * k)));
  };
  new ResizeObserver(resize).observe(canvas);
  resize();
  const settings = {
    out: { outside: 1.32, rooms: 3.2, store: 3.0 },
    rooms: { outside: 2.0, rooms: 7.0, store: 4.0 },
    store: { outside: 1.9, rooms: 3.2, store: 4.6 },
    place: { outside: 1.85, rooms: 3.2, store: 3.0 },
  };
  let grown: ReturnType<typeof growth> | null = null; // the plants round your feet
  let last = performance.now();
  let slow = 0;
  let counted = 0;
  let loading = true; // then it halts now and then, which says nothing about how fast the machine is
  let checked = performance.now();
  let moved = performance.now();
  const before = new THREE.Matrix4();
  let awake = true;
  let due = true; // something has changed that no picture shows yet: a slow machine draws it too before it rests
  /** Something changes: draw at full pace for a while, also if the page was at rest. */
  const stir = () => {
    moved = performance.now();
    due = true;
    if (awake) return;
    awake = true;
    checked = last = moved;
    renderer.setAnimationLoop(draw);
  };
  for (const sign of ["focus", "visibilitychange", "pointerdown", "wheel", "keydown", "click", "hashchange"]) addEventListener(sign, stir, { capture: true, passive: true });
  const pivot = $("pivot");
  const dot = $("dot");
  const [view, both] = [new THREE.Frustum(), new THREE.Matrix4()];
  /** Of the ground, near and far, only what this camera sees is drawn; without one, all of it. */
  const look = (seer: THREE.Camera | null) => {
    if (seer) view.setFromProjectionMatrix(both.multiplyMatrices(seer.projectionMatrix, seer.matrixWorldInverse));
    for (const one of [...squares, far]) one.look(seer && view);
  };
  const draw = (now: number) => {
    // While nothing moves but the sea, a few pictures a second will do: it spares the battery.
    mover.update(Math.min(0.1, (now - checked) / 1000));
    checked = now;
    if (walk.getAttribute("aria-pressed") !== String(mover.walking)) walk.setAttribute("aria-pressed", String(mover.walking));
    const turning = !mover.walking && now - mover.used < 700;
    pivot.classList.toggle("on", turning);
    if (turning) {
      const p = mover.pivot.project(camera);
      pivot.style.transform = `translate(${((p.x + 1) / 2) * canvas.clientWidth}px, ${((1 - p.y) / 2) * canvas.clientHeight}px)`;
    }
    if (mover.looking) {
      const { x, y } = mover.centre;
      dot.style.transform = `translate(${x}px, ${y}px)`;
    }
    // Whoever backs out of a room still wants to see it: the roof comes off, and goes on again when you come back in.
    const roomNow = inCabin(camera.position);
    if (!mover.flying && !mover.walking && roomNow !== roomBefore) {
      if (roomNow && opened) close();
      else if (!roomNow && version === "whole" && inCabin(mover.aim)) open();
    }
    roomBefore = roomNow;
    const still = camera.matrixWorld.equals(before);
    if (!still) moved = now;
    if (now - moved > 2500 && !due) {
      if (!document.hasFocus()) {
        // You are in another window: the sea stands still too, and the machine rests. The loop is stopped after this picture and not in it: three.js
        // asks for the next one when this is done, and would go on beside the loop that starts when you come back.
        awake = false;
        setTimeout(() => awake || renderer.setAnimationLoop(null));
        return;
      }
      if (now - last < (now - moved > 40000 ? 140 : 45)) return;
    }
    due = false;
    const busy = now - moved < 1000;
    before.copy(camera.matrixWorld);
    const seconds = Math.min(0.1, (now - last) / 1000);
    last = now;
    const indoors = version === "whole" && inCabin(camera.position);
    const set = settings[indoors ? "rooms" : inStore(camera.position) ? "store" : atPlace(camera.position) && camera.position.z < roofed.floor + roofed.high ? "place" : "out"];
    const pace = settle ? 1 : 1 - Math.exp(-seconds * 3.2);
    settle = false;
    const wider = indoors ? adapt(camera.position) : 1;
    for (const name of ["outside", "rooms", "store"] as const) eye[name].value += (set[name] * (name === "rooms" ? wider : Math.sqrt(wider)) - eye[name].value) * pace;
    eye.openAir.value += ((indoors ? 0 : 1) - eye.openAir.value) * pace;
    eye.time.value = now / 1000;

    sortTrees();
    far.sort(camera, canvas.clientHeight);
    if (indoors && !mirrorDone) {
      look(null);
      reflect_();
    }
    if (grown) {
      const here_ = lands.get(stage)!;
      const { uniforms } = grown.material;
      grown.visible = here_.cover !== null && camera.position.z < 45;
      Object.assign(uniforms.near, { value: here_.land.uniforms.near.value });
      Object.assign(uniforms.cover, { value: here_.cover });
      Object.assign(uniforms.heights, { value: here_.high });
      const [x0, y0, x1, y1] = here_.window;
      uniforms.window.value.set(x0, y1, 1 / (x1 - x0), 1 / (y1 - y0));
    }
    const mirrored = camera.position.z > 0.1 && !(indoors && within(cabin, camera.position)[1] > 5.8); // no sea from the back rooms
    if (mirrored) {
      virtual.position.set(camera.position.x, camera.position.y, -camera.position.z);
      const way = camera.getWorldDirection(new THREE.Vector3());
      virtual.up.set(0, 0, -1);
      virtual.lookAt(virtual.position.clone().add(way.setZ(-way.z)));
      virtual.projectionMatrix.copy(camera.projectionMatrix);
      virtual.projectionMatrixInverse.copy(camera.projectionMatrixInverse);
      virtual.updateMatrixWorld();
      shared.project.value.copy(bias).multiply(virtual.projectionMatrix).multiply(virtual.matrixWorldInverse);
      shared.reflection.value = shared.depths.value = nothing; // they cannot be read while they are being drawn
      eye.mirror.value = 1;
      bay.visible = false;
      look(virtual);
      renderer.setRenderTarget(reflection);
      renderer.render(scene, virtual);
      renderer.setRenderTarget(null);
      shared.reflection.value = reflection.texture;
      shared.depths.value = depths;
      eye.mirror.value = 0;
      bay.visible = true;
    }
    camera.updateMatrixWorld();
    look(camera);
    renderer.render(scene, camera);
    describe();
    if (!labels.hidden) placeNames();

    if (!busy || loading) return;
    slow += seconds;
    if (++counted === 45) {
      if (slow / counted > 0.034 && ratio > 0.9) {
        ratio = Math.max(0.9, ratio * 0.8);
        resize();
      } else if (slow / counted > 0.045 && grown) {
        scene.remove(grown); // a slow machine does without the plants
        grown = null;
      }
      slow = counted = 0;
    }
  };

  const wanted = () => spots.find((s) => s.id === location.hash.slice(1));
  addEventListener("hashchange", () => {
    const spot = wanted();
    if (spot) void goTo(spot);
  });
  measure();
  await goTo(wanted() ?? spots[0], 0);
  Object.assign(eye.outside, { value: 1.32 });
  mover.update(0);
  await renderer.compileAsync(scene, camera);
  renderer.setAnimationLoop(draw);
  $("loading").classList.add("gone");
  document.documentElement.dataset.ready = "1";
  try {
    sessionStorage.removeItem("again"); // see cabin.html
  } catch {
    /* some frames do not allow it */
  }
  Object.assign(window, { cabin: { mover, spots, goTo, turnTo, choose, renderer, scene, eye, settings, camera, model, draw, stage: () => stage } }); // for looking around from the console

  // A phone can take the graphics card away from a page in the background. What was drawn into pictures then has to be drawn again.
  canvas.addEventListener("webglcontextrestored", () => {
    for (const one of lands.values()) one.high = heights(renderer, one.mesh, one.window);
    mirrorDone = false;
    stir();
  });
  // The small pictures are up. On a computer the sharp ones take their place one by one.
  const sharpen = async (names: string[]) => {
    for (const name of names) {
      const texture = await store.picture(name, sharp);
      if (name === "horizon") texture.wrapS = THREE.RepeatWrapping;
      const old = maps.get(name)!;
      for (const use of uses.get(name)!) use.value = texture;
      maps.set(name, texture);
      old.dispose();
      if (name === "cabin-in") mirrorDone = false;
      stir();
    }
  };
  const fine = !phone && renderer.capabilities.maxTextureSize >= 8192;
  /** What you only see from close by: the grain of every surface, and what grows on the ground. */
  const dress = async () => {
    const small = fine ? "" : "-small";
    const [grains, tufts, cover] = await Promise.all([store.layers(`grain${small}`, sharp), store.picture(`plants${small}`, 1), store.picture("cover-small", 1)]);
    shared.grains.value = grains;
    lands.get("new")!.cover = land.uniforms.cover.value = cover;
    const plants = growth(shared, tufts, model.plants!, phone);
    await renderer.compileAsync(plants, camera, scene);
    scene.add(plants);
    grown = plants;
    stir();
  };
  if (fine) await sharpen(["cabin-out", "yard-out", "above-near"]);
  if (model.plants) await dress().catch((error) => console.error(error)); // it does well enough without
  if (fine) await sharpen(["cabin-in", "place", "site", "yard-in", "trees", "neighbour", "above-wide", ...PICTURES, "horizon"]);
  document.documentElement.dataset.ready = fine ? "2" : "1";
  // What is drawn only from the air: its shaders are made ready now, for the picture and for what the sea mirrors, or the page would halt as you go up.
  for (const target of [null, reflection]) {
    renderer.setRenderTarget(target);
    const made = renderer.compileAsync(far.spare, camera, scene);
    renderer.setRenderTarget(null);
    await made;
  }
  // Then the other stages, so that you can go back and forth between them without waiting.
  const { saveData } = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection ?? {};
  if (!saveData)
    for (const name of ["today", "dig"] as const) {
      if (!(name in model.stages)) continue;
      try {
        await ready(name);
        if (fine) await sharpen([`${name}-above-near`, name === "today" ? "today-house" : "dig-pit"]);
      } catch (error) {
        console.error(error); // it is tried again when somebody asks for it
      }
    }
  loading = false;
  document.documentElement.dataset.ready = "3";
}

start().catch((error) => {
  // once the model is up, a picture that does not come is no reason to take it away
  if (document.documentElement.dataset.ready) console.error(error);
  else fail(error);
});
