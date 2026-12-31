/** The new cabin as a model to walk around in. */
import * as THREE from "three";
import { clearGlass, darkGlass, eye, ground, heaven, painted, trees, water, type Brightness, type Shared } from "./looks";
import { inside, place, Solid, Store, within, type Axes } from "./model";
import { Mover, type Stand } from "./mover";
import { pipes } from "./pipes";
import "./style.css";

type Version = "whole" | "hems" | "rooms";
interface Spot {
  id: string;
  name: string;
  version?: Version;
  stand: () => Stand;
  /** How wide the view is on an upright phone, where the normal width would show too much above and below. */
  upright?: number;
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
  const camera = new THREE.PerspectiveCamera(50, 1, 0.06, 900);
  const mover = new Mover(camera, canvas);
  const store = new Store((share) => {
    $("bar").style.width = `${Math.round(share * 100)}%`;
  });
  const pictures = ["horizon", "above-wide", "above-near", "cabin-out", "cabin-in", "yard-out", "yard-in", "site", "neighbour", "trees"];
  await store.open(pictures.map((name) => `${name}-small`));
  const { model } = store;
  const sharp = Math.min(8, renderer.capabilities.getMaxAnisotropy());

  // ---------- what there is to see ----------
  const maps = new Map(await Promise.all(pictures.map(async (name) => [name, await store.picture(`${name}-small`, sharp)] as const)));
  const sky = maps.get("horizon")!;
  for (const texture of [sky]) texture.wrapS = THREE.RepeatWrapping;
  const nothing = new THREE.DataTexture(new Uint8Array(4), 1, 1);
  nothing.needsUpdate = true;
  const reflection = new THREE.WebGLRenderTarget(16, 16, { depthBuffer: true });
  const shared: Shared = { gain: model.gain, sky, reflection: { value: nothing }, project: { value: new THREE.Matrix4() } };
  const materials = new Map<string, THREE.ShaderMaterial>();
  const groups: Record<Version, THREE.Group> = { whole: new THREE.Group(), hems: new THREE.Group(), rooms: new THREE.Group() };
  scene.add(groups.whole, groups.hems, groups.rooms);

  const add = (name: string, brightness: Brightness, to: THREE.Object3D = scene) => {
    const material = painted(shared, name, maps.get(name)!, brightness);
    materials.set(name, material);
    const mesh = store.mesh(name, material);
    to.add(mesh);
    return mesh;
  };
  const dome = new THREE.Mesh(new THREE.SphereGeometry(1, 48, 32), heaven(shared));
  dome.frustumCulled = false;
  dome.renderOrder = -2;
  scene.add(dome);
  const land = ground(shared, maps.get("above-near")!, model.above.near, maps.get("above-wide")!, model.above.wide);
  const near = store.mesh("ground-near", land);
  const wide = store.mesh("ground-wide", land);
  scene.add(near, wide);
  const solid: Record<string, THREE.Mesh> = {
    out: add("cabin-out", "outside", groups.whole), in: add("cabin-in", "rooms", groups.whole),
    yard: add("yard-out", "outside"), store: add("yard-in", "store"), site: add("site", "outside"), neighbour: add("neighbour", "outside"),
  };
  const panes = clearGlass(shared);
  const glass: THREE.Mesh[] = [];
  const dark = darkGlass(shared);
  for (const name of Object.keys(model.shapes)) {
    if (!/-(clear|dark)$/.test(name)) continue;
    const mesh = store.mesh(name, name.endsWith("-dark") ? dark : panes);
    if (name.endsWith("-clear")) mesh.renderOrder = 30;
    if (name === "cabin-clear" || name === "yard-clear") glass.push(mesh);
    (name.startsWith("cabin") ? groups.whole : name.startsWith("hems") ? groups.hems : name.startsWith("rooms") ? groups.rooms : scene).add(mesh);
  }

  const card = new THREE.InstancedBufferGeometry();
  card.setAttribute("position", new THREE.Float32BufferAttribute([-0.5, 0, 0, 0.5, 0, 0, 0.5, 1, 0, -0.5, 1, 0], 3));
  card.setIndex([0, 1, 2, 0, 2, 3]);
  const stand = model.trees.stand;
  const feet = new THREE.InstancedBufferAttribute(new Float32Array(stand.length * 3), 3);
  const sorts = new THREE.InstancedBufferAttribute(new Float32Array(stand.length * 3), 3);
  card.setAttribute("foot", feet);
  card.setAttribute("kind", sorts);
  card.instanceCount = stand.length;
  const sortedFrom = new THREE.Vector3(1e6, 0, 0);
  /** The nearest trees first, so that the ones behind them cost nothing. */
  const sortTrees = () => {
    if (camera.position.distanceTo(sortedFrom) < 5) return;
    sortedFrom.copy(camera.position);
    const far = (tree: number[]) => (tree[0] - sortedFrom.x) ** 2 + (tree[1] - sortedFrom.y) ** 2;
    stand.sort((a, b) => far(a) - far(b));
    stand.forEach(([x, y, z, size, kind, light], i) => {
      feet.setXYZ(i, x, y, z);
      sorts.setXYZ(i, size, kind, light);
    });
    feet.needsUpdate = sorts.needsUpdate = true;
  };
  const wood = new THREE.Mesh(card, trees(shared, maps.get("trees")!, model.trees.kinds, model.trees.turns));
  materials.set("trees", wood.material);
  wood.frustumCulled = false;
  wood.renderOrder = 5;
  scene.add(wood);

  const bay = new THREE.Mesh(new THREE.PlaneGeometry(520, 520), water(shared));
  bay.renderOrder = -1;
  scene.add(bay);

  // ---------- floors and walls to walk between ----------
  const { cabin, storage, deck } = model;
  const earth = new Solid([near, wide]);
  const built = new Solid([solid.yard, solid.site]);
  const walls = new Solid([solid.in, solid.out, solid.yard, solid.store, solid.site, ...glass]);
  const down = new THREE.Vector3(0, 0, -1);
  /** The height of the first surface below a point. */
  const below = (what: Solid, p: THREE.Vector3, far = 40) => {
    const hit = what.hit(p, down, far);
    return hit ? p.z - hit.far : -Infinity;
  };
  mover.ground = (x, y) => Math.max(0, below(earth, new THREE.Vector3(x, y, 60), 60)); // or the sea. A roof or a deck does not lift you
  mover.sight = (eye, aim) => {
    let high = -Infinity;
    for (let s = 0.24; s < 1; s += 0.04) high = Math.max(high, (mover.ground(aim.x + (eye.x - aim.x) * s, aim.y + (eye.y - aim.y) * s) - aim.z) / s);
    return aim.z + Math.min(high + 0.15, 1.2 * Math.hypot(eye.x - aim.x, eye.y - aim.y));
  };
  const ray = new THREE.Raycaster();
  /** What the ray meets first: the ground, something that is built, or the sea. */
  const meet = () => {
    ray.near = 0;
    ray.far = 300;
    const house = groups[version].children.filter((o) => o instanceof THREE.Mesh && !o.name.includes("-clear"));
    const hit: THREE.Intersection | undefined = ray.intersectObjects([near, wide, solid.yard, solid.store, solid.site, solid.neighbour, ...house], false)[0];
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
    return Math.abs(x) < cabin.half + 0.2 && t > -0.2 && t < cabin.long + 0.2 && h > -0.3 && h < cabin.ridge - cabin.slope * Math.abs(x);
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
    return x > x0 && x < x1 && t > t0 && t < t1 && h > -0.3 && h < storage.height + 0.1;
  };
  /** How high the eyes are above sea level for someone standing here. */
  const standing = (p: THREE.Vector3): number | null => {
    if (inCabin(p)) return cabin.floor + (within(cabin, p)[2] > cabin.loft.floor + 0.2 ? cabin.loft.floor + 0.95 : 1.6);
    if (inStore(p)) return storage.floor + 1.55;
    if (p.z > cabin.deck + 0.3 && inside(deck, p.x, p.y)) return cabin.deck + 1.62;
    const from = p.clone().setZ(p.z + 0.2);
    const ground = Math.max(below(earth, from), below(built, from));
    return ground > -Infinity ? Math.max(ground, 0.2) + 1.65 : null;
  };
  mover.floor = standing;
  mover.free = (from, step) => {
    for (let tries = 0; tries < 2; tries++) {
      const far = step.length();
      if (far < 1e-6) return step;
      const hit = walls.hit(from.clone().setZ(from.z - 0.5), step.clone().normalize(), far + 0.25);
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
    { id: "sea", name: "From the sea", stand: () => ({ eye: new THREE.Vector3(-14, 43, 9), aim: place(cabin, -0.6, 1, 0.6), wide: 62, foot: false }), upright: 44 },
    { id: "rooms", name: "Rooms from above", version: "rooms", stand: () => at(cabin, [0, 12.6, 23], [0, 6.7, 0], 60, false), upright: 33 },
    { id: "hems", name: "Hems from above", version: "hems", stand: () => at(cabin, [6.5, 14, 14], [0, 6.6, 1.5], 58, false), upright: 44 },
    { id: "lawn", name: "Lawn", stand: () => ({ eye: new THREE.Vector3(1.2, 20.5, 3.6), aim: new THREE.Vector3(-5.2, 5, 4.1), wide: 72, foot: false }) },
    { id: "deck", name: "Deck", stand: () => at(cabin, [1.0, -1.2, drop + 1.62], [-3.2, -20, -0.6], 84) },
    { id: "storage", name: "Storage doors", stand: () => at(storage, [8.6, -6.6, 1.7], [4.4, 0.3, 1.8], 81, false) },
    { id: "store-in", name: "In the storage", stand: () => at(storage, [1.5, 0.75, 1.55], [5.3, 4.3, 0.95], 98) },
    { id: "east", name: "East side", stand: () => at(cabin, [4.75, 4.9, 1.45], [4.4, -4.2, -1.7], 78) },
    { id: "tank", name: "Tank room", stand: () => at(storage, [11.9, 0.35, 1.85], [8.15, 1.5, 0.95], 74, false) },
    { id: "pipes", name: "Pipes", version: "rooms", stand: () => at(cabin, [18.5, -3.5, 28], [0.2, 1.2, 0], 63, false), upright: 66 },
    { id: "arrival", name: "Front door", stand: () => at(cabin, [9, 18, 3.2], [0.4, 8.6, 1.2], 67, false) },
    { id: "hall", name: "Hall", stand: () => at(cabin, [2.75, 6.25, 1.6], [0.6, 6.95, 1.35], 94) },
    { id: "living", name: "Living room", stand: () => at(cabin, [2.55, 0.45, 1.6], [-1.3, 5.6, 1.75], 94) },
    { id: "view", name: "Sea view", stand: () => at(cabin, [0.35, 5.0, 1.6], [-0.3, -6, 1.15], 88) },
    { id: "bedroom-1", name: "Bedroom 1", stand: () => at(cabin, [-0.5, 9.75, 1.6], [-2.5, 11.4, 0.95], 94) },
    { id: "bedroom-2", name: "Bedroom 2", stand: () => at(cabin, [-0.5, 8.3, 1.6], [-2.4, 6.3, 0.95], 94) },
    { id: "bedroom-3", name: "Bedroom 3", stand: () => at(cabin, [0.35, 11.2, 1.6], [2.4, 10.5, 1.0], 94) },
    { id: "bathroom", name: "Bathroom", stand: () => at(cabin, [1.3, 8.35, 1.6], [2.9, 8.6, 1.0], 98) },
    { id: "hems-in", name: "Hems", stand: () => at(cabin, [0, 11.2, cabin.loft.floor + 0.95], [0, 3, cabin.loft.floor + 0.5], 90) },
  ];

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
    labels.hidden = which !== "rooms";
    if (which !== "rooms") see(false);
  };

  // ---------- the pipes, seen through the ground ----------
  const plumbing = pipes(model);
  plumbing.visible = false;
  scene.add(plumbing);
  const see = (on: boolean) => {
    plumbing.visible = on;
    $("legend").hidden = !on;
    labels.classList.toggle("pipes", on);
  };

  // ---------- names of the rooms, on the view from above ----------
  const labels = $("labels");
  const names = cabin.rooms.map((room) => {
    const size = Math.abs(room.ring.reduce((sum, [x, y], i) => sum + x * room.ring[(i + 1) % room.ring.length][1] - room.ring[(i + 1) % room.ring.length][0] * y, 0)) / 2;
    const tag = document.createElement("div");
    const name = document.createElement("b");
    name.textContent = room.name;
    tag.append(name, ` ${size.toFixed(1)} m²`);
    labels.append(tag);
    return { tag, size, at: place(cabin, room.label[0], room.label[1], 1.5) };
  });
  const runs = model.pipes.map((pipe) => pipe.run);
  const [main, annex, kitchen] = runs;
  const corner = model.tank[1];
  const notes: [string, string, number[]][] = [["Tank and pump", "in its own room", corner], ["From the annex", "runs down by itself", annex[0]], ["Kitchen", "", kitchen[0]], ["Bathroom", "", main[0]], ["To the road", "and the public sewer", runs[runs.length - 2].at(-1)!]];
  const signs = notes.map(([title, more, spot], i) => {
    const tag = document.createElement("div");
    tag.className = "sign";
    const name = document.createElement("b");
    name.textContent = title;
    tag.append(name, more);
    labels.append(tag);
    return { tag, size: notes.length - i, at: new THREE.Vector3(...(spot as [number, number, number])) };
  });
  names.sort((a, b) => b.size - a.size); // where there is no space for all, the bigger rooms keep their names
  const placeNames = () => {
    const taken: [number, number, number, number][] = [];
    for (const { tag, at: spot } of plumbing.visible ? signs : names) {
      const p = spot.clone().project(camera);
      const y = ((1 - p.y) / 2) * canvas.clientHeight;
      const [w, h] = [tag.offsetWidth / 2 + 1, tag.offsetHeight / 2 + 1];
      const side = canvas.clientWidth;
      let x = ((p.x + 1) / 2) * side;
      if (plumbing.visible && x > 0 && x < side) x = Math.min(Math.max(x, w + 6), side - w - 6); // whole on a narrow screen
      const free = p.z < 1 && taken.every(([tx, ty, tw, th]) => Math.abs(x - tx) > w + tw || Math.abs(y - ty) > h + th);
      if (free) taken.push([x, y, w, h]);
      tag.style.visibility = free ? "visible" : "hidden";
      tag.style.transform = `translate(-50%, -50%) translate(${x}px, ${y}px)`;
    }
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
    : ["Drag to turn, scroll or pinch to zoom, double-click a point to circle around it", "Drag to look around, click where you want to go, scroll to leave the ground"];
  const known = [false, false];
  const tell = () => {
    const now = Number(mover.walking);
    if (!known[now]) hint.textContent = hands[now];
    hint.classList.toggle("gone", known[now]);
  };
  mover.onUse = () => {
    mark(null);
    known[Number(mover.walking)] = true;
    hint.classList.add("gone");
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
  const goTo = async (spot: Spot, seconds = 1.6) => {
    mark(spot.id);
    opened = false;
    const next = spot.version ?? "whole";
    if (next !== version) await show(next).catch(fail);
    see(spot.id === "pipes");
    const stand = spot.stand();
    if (spot.upright && canvas.clientWidth < canvas.clientHeight * 0.8) stand.wide = spot.upright;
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
    button.addEventListener("click", () => {
      void goTo(spot);
      try {
        history.replaceState(null, "", `#${spot.id}`);
      } catch {
        /* some frames do not allow it */
      }
    });
    buttons.set(spot.id, button);
    row.append(button);
  }
  /** Walk to what was tapped: onto a floor or the ground, or up to a wall as far as the way is clear. */
  const walkTo = (hit: THREE.Intersection) => {
    if (hit.point.z < 0.12) return;
    if (upright(hit) > (hit.object === near || hit.object === wide ? 0.6 : 0.985)) {
      const spot = hit.point.clone().setZ(hit.point.z + 0.5);
      const high = standing(spot);
      const roof = hit.object === solid.out && !inCabin(spot) && !inside(deck, spot.x, spot.y);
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
      const spot = aim.clone().addScaledVector(back.clone().normalize(), Math.min(2.5, back.length()));
      spot.z = inCabin(aim) || inStore(aim) ? aim.z + 0.5 : Math.max(aim.z, mover.ground(spot.x, spot.y)) + 0.8;
      close();
      mover.step(spot.setZ(standing(spot) ?? mover.ground(spot.x, spot.y) + 1.65));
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
  };
  let last = performance.now();
  let slow = 0;
  let counted = 0;
  let checked = performance.now();
  let moved = performance.now();
  const before = new THREE.Matrix4();
  const pivot = $("pivot");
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
    // Whoever backs out of a room still wants to see it: the roof comes off, and goes on again when you come back in.
    const roomNow = inCabin(camera.position);
    if (!mover.flying && !mover.walking && roomNow !== roomBefore) {
      if (roomNow && opened) close();
      else if (!roomNow && version === "whole" && inCabin(mover.aim)) open();
    }
    roomBefore = roomNow;
    const still = camera.matrixWorld.equals(before);
    if (!still) moved = now;
    if (now - moved > 2500 && now - last < (now - moved > 40000 ? 140 : 45)) return;
    const busy = now - moved < 1000;
    before.copy(camera.matrixWorld);
    const seconds = Math.min(0.1, (now - last) / 1000);
    last = now;
    const indoors = version === "whole" && inCabin(camera.position);
    const set = settings[indoors ? "rooms" : inStore(camera.position) ? "store" : "out"];
    const pace = settle ? 1 : 1 - Math.exp(-seconds * 3.2);
    settle = false;
    const wider = indoors ? adapt(camera.position) : 1;
    for (const name of ["outside", "rooms", "store"] as const) eye[name].value += (set[name] * (name === "rooms" ? wider : Math.sqrt(wider)) - eye[name].value) * pace;
    eye.openAir.value += ((indoors ? 0 : 1) - eye.openAir.value) * pace;
    eye.time.value = now / 1000;

    sortTrees();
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
      shared.reflection.value = nothing; // it cannot be read while it is being drawn
      eye.mirror.value = 1;
      bay.visible = false;
      const seen = plumbing.visible;
      plumbing.visible = false;
      renderer.setRenderTarget(reflection);
      renderer.render(scene, virtual);
      plumbing.visible = seen;
      renderer.setRenderTarget(null);
      shared.reflection.value = reflection.texture;
      eye.mirror.value = 0;
      bay.visible = true;
    }
    renderer.render(scene, camera);
    if (version === "rooms") placeNames();

    if (!busy) return;
    slow += seconds;
    if (++counted === 45) {
      if (slow / counted > 0.034 && ratio > 0.9) {
        ratio = Math.max(0.9, ratio * 0.8);
        resize();
      }
      slow = counted = 0;
    }
  };

  const wanted = () => spots.find((s) => s.id === location.hash.slice(1));
  addEventListener("hashchange", () => {
    const spot = wanted();
    if (spot) void goTo(spot);
  });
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
  Object.assign(window, { cabin: { mover, spots, goTo, renderer, eye, settings, camera, model, draw } }); // for looking around from the console

  // The small pictures are up. On a computer the sharp ones take their place one by one.
  if (!phone && renderer.capabilities.maxTextureSize >= 8192) {
    for (const name of ["cabin-out", "yard-out", "above-near", "cabin-in", "site", "yard-in", "trees", "neighbour", "above-wide", "horizon"]) {
      const texture = await store.picture(name, sharp);
      const old = maps.get(name)!;
      if (name === "horizon") {
        texture.wrapS = THREE.RepeatWrapping;
        for (const mesh of [dome, bay]) mesh.material.uniforms.sky.value = texture;
        for (const material of [panes, dark]) material.uniforms.sky.value = texture;
      } else if (name === "above-near") land.uniforms.near.value = texture;
      else if (name === "above-wide") land.uniforms.wide.value = texture;
      else materials.get(name)!.uniforms.map.value = texture;
      maps.set(name, texture);
      old.dispose();
    }
    document.documentElement.dataset.ready = "2";
  }
}

start().catch(fail);
