/** Moves the camera: around a point, as near, as far and as high as you like, or on foot with the eyes at a person's height. Made for a touchpad and for a phone. */
import * as THREE from "three";

export interface Stand {
  eye: THREE.Vector3;
  aim: THREE.Vector3;
  /** How wide the view is, in degrees across a wide screen. */
  wide: number;
  /** On foot you turn your head where you stand. Otherwise you circle around `aim`. */
  foot: boolean;
}
interface Angles {
  yaw: number;
  pitch: number;
}
interface Flight {
  from: Stand & Angles;
  to: Stand & Angles;
  start: number;
  length: number;
  /** Whether you have turned your head on the way. Then the flight leaves it alone. */
  turned: boolean;
}
interface Point {
  x: number;
  y: number;
}

const NEAREST = 0.3;
const FARTHEST = 200; // further away the edge of the model shows
/** The fastest zoom, so that a flick on a touchpad does not throw you off: this many times 2.7 in a second. */
const FASTEST = 2.5;
/** Zooming out from a flat view also lifts it, until you look this far down. */
const RAISED = -0.4;
/** How far you turn your head for every pixel the mouse moves with no button held. */
const GLANCE = 0.0022;
/** The keys you walk with. */
const STEPS = ["w", "a", "s", "d"];
const way = (yaw: number, pitch: number) => new THREE.Vector3(Math.cos(pitch) * Math.cos(yaw), Math.cos(pitch) * Math.sin(yaw), Math.sin(pitch));
const turnBetween = (a: number, b: number) => Math.atan2(Math.sin(b - a), Math.cos(b - a));
const towards = (from: THREE.Vector3, to: THREE.Vector3): Angles => {
  const d = to.clone().sub(from);
  return { yaw: Math.atan2(d.y, d.x), pitch: Math.atan2(d.z, Math.hypot(d.x, d.y)) };
};
const gap = ([a, b]: Point[]) => Math.max(1, Math.hypot(a.x - b.x, a.y - b.y));
const middle = ([a, b]: Point[]): Point => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 });

export class Mover {
  eye = new THREE.Vector3();
  yaw = 0;
  pitch = 0;
  far = 30;
  foot = false;
  wide = 70;
  /** When the view was last turned, zoomed or moved by hand. */
  used = -1e6;
  /** Set by the page: what happens on a tap, whether a step is free, how high the eyes are above the floor, how high the ground is, how high the eyes have to be to see a point over the hills, and how far it is to what is ahead. */
  onTap: (x: number, y: number, twice: boolean) => void = () => {};
  free: (from: THREE.Vector3, step: THREE.Vector3) => THREE.Vector3 = (_, step) => step;
  floor: (at: THREE.Vector3) => number | null = () => null;
  ground: (x: number, y: number) => number = () => 0;
  sight: (eye: THREE.Vector3, aim: THREE.Vector3) => number = () => -Infinity;
  ahead: (from: THREE.Vector3, way: THREE.Vector3) => number | null = () => null;
  onUse: () => void = () => {};
  /** The mouse begins to turn your head without a button held down, or stops doing so. */
  onLook: (on: boolean) => void = () => {};

  private flight: Flight | null = null;
  private fingers = new Map<number, Point>();
  private pressed = { x: 0, y: 0, time: 0, slack: 7, moved: false, pan: false };
  private pair: { gap: number; middle: Point; does: "zoom" | "pan" | null } | null = null;
  private swipe = { time: 0, x: 0, y: 0, does: null as "zoom" | "turn" | null };
  private lastTap = { x: 0, y: 0, time: 0 };
  private keys = new Set<string>();
  private spin = { yaw: 0, pitch: 0 };
  /** What is left of a turn that was broken off: how far beside the point you circle around the eyes still look. */
  private lean = { yaw: 0, pitch: 0 };
  private push = 0;
  private bob = 0;

  constructor(private camera: THREE.PerspectiveCamera, private surface: HTMLElement) {
    camera.up.set(0, 0, 1);
    surface.addEventListener("pointerdown", (e) => this.down(e));
    surface.addEventListener("pointermove", (e) => this.move(e));
    surface.addEventListener("mousemove", (e) => this.glance(e));
    for (const name of ["pointerup", "pointercancel"] as const) surface.addEventListener(name, (e) => this.up(e));
    surface.addEventListener("wheel", (e) => this.wheel(e), { passive: false });
    surface.addEventListener("contextmenu", (e) => e.preventDefault());
    let scale = 1; // Safari has its own way of telling about a pinch on a touchpad
    for (const name of ["gesturestart", "gesturechange"])
      surface.addEventListener(name, (e) => {
        e.preventDefault();
        const now = (e as Event & { scale: number }).scale;
        if (name === "gesturechange" && !this.fingers.size) this.pinch(Math.log(scale / now));
        scale = now;
      });
    window.addEventListener("keydown", (e) => {
      if (e.target instanceof HTMLElement && /^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName)) return;
      const key = e.key.toLowerCase();
      if (!/^(w|a|s|d|\+|=|-|arrowup|arrowdown|arrowleft|arrowright)$/.test(key) || e.ctrlKey || e.metaKey || e.altKey) return;
      e.preventDefault();
      this.keys.add(key);
      if (!e.repeat && this.walking && STEPS.includes(key)) this.lookAround();
      this.onUse();
    });
    document.addEventListener("pointerlockchange", () => this.onLook(this.looking));
    window.addEventListener("keyup", (e) => this.keys.delete(e.key.toLowerCase()));
    window.addEventListener("blur", () => this.keys.clear());
  }

  /** The point you circle around, from where the eyes are now. */
  get aim() {
    return this.eye.clone().addScaledVector(way(this.yaw, this.pitch), this.far);
  }

  /** The same, or on a flight the point you will circle around. */
  get pivot() {
    return this.flight ? this.flight.to.aim.clone() : this.aim;
  }

  get flying() {
    return this.flight !== null;
  }

  /** Whether the mouse turns your head with no button held, as in a game. The pointer is gone meanwhile, and Esc brings it back. */
  get looking() {
    return document.pointerLockElement === this.surface;
  }

  /** Look around with the mouse from now on. */
  lookAround() {
    if (this.looking || !this.surface.requestPointerLock) return;
    Promise.resolve(this.surface.requestPointerLock()).catch(() => {}); // refused: then it still works while a key to walk is down, see glance()
  }

  /** Whether a key to walk is down. */
  private get stepping() {
    return STEPS.some((key) => this.keys.has(key));
  }

  /** Where in the window the middle of the view is. The buttons below are not counted, so it is a little above the middle of the picture. */
  get centre(): Point {
    const box = this.surface.getBoundingClientRect();
    const at = this.camera.projectionMatrix.elements;
    return { x: box.left + ((1 - at[8]) / 2) * box.width, y: box.top + ((1 + at[9]) / 2) * box.height };
  }

  /** Whether you are on foot, or on your way to be. */
  get walking() {
    return this.flight ? this.flight.to.foot : this.foot;
  }

  go(stand: Stand, seconds = 1.5) {
    const to = { ...stand, ...towards(stand.eye, stand.aim) };
    this.yaw += this.lean.yaw;
    this.pitch += this.lean.pitch;
    this.lean = { yaw: 0, pitch: 0 };
    this.spin.yaw = this.spin.pitch = this.push = 0;
    if (seconds <= 0 || matchMedia("(prefers-reduced-motion: reduce)").matches) {
      this.land(to, false);
      return;
    }
    this.flight = { from: { eye: this.eye.clone(), aim: this.aim, wide: this.wide, foot: this.foot, yaw: this.yaw, pitch: this.pitch }, to, start: performance.now(), length: seconds * 1000, turned: false };
  }

  private land(to: Stand & Angles, turned: boolean) {
    this.eye.copy(to.eye);
    if (!turned) {
      this.yaw = to.yaw;
      this.pitch = to.pitch;
    }
    this.wide = to.wide;
    this.foot = to.foot;
    this.far = Math.max(NEAREST, to.eye.distanceTo(to.aim));
    this.bob = 0;
    this.flight = null;
  }

  /** Walk to a spot and keep looking the same way. */
  step(eye: THREE.Vector3) {
    const pitch = this.foot ? this.pitch * 0.5 : Math.max(-0.15, Math.min(0.1, this.pitch));
    const far = eye.distanceTo(this.eye);
    this.go({ eye, aim: eye.clone().addScaledVector(way(this.yaw, pitch), 4), wide: this.foot ? this.wide : 84, foot: true }, Math.min(2.2, 0.55 + far * 0.09));
  }

  /** Make this the point to circle around, and come a little closer to it. */
  circle(point: THREE.Vector3) {
    const back = this.eye.clone().sub(point);
    const far = back.length();
    const wide = Math.min(this.wide, 72);
    const nearer = Math.min(1, (0.6 * Math.tan((this.wide * Math.PI) / 360)) / Math.tan((wide * Math.PI) / 360));
    this.go({ eye: back.setLength(Math.max(far * nearer, Math.min(far, 1.5))).add(point), aim: point.clone(), wide, foot: false }, 0.9);
    this.used = performance.now();
  }

  /** Off the ground, back and up from what is in the middle of the view. */
  rise() {
    const aim = this.eye.clone().addScaledVector(way(this.yaw, this.pitch), this.reach());
    this.go({ eye: aim.clone().addScaledVector(way(this.yaw, -0.5), -14), aim, wide: Math.min(this.wide, 72), foot: false }, 1.3);
  }

  /** How far it is to what is in the middle of the view. */
  private reach() {
    return THREE.MathUtils.clamp(this.ahead(this.eye, way(this.yaw, this.pitch)) ?? 8, 1, 20);
  }

  /** The hand takes over from a flight. The point it was going to circle around is kept, and what is left of the turn towards it eases out. */
  private takeOver() {
    const flight = this.flight;
    this.flight = null;
    if (!flight) return;
    if (flight.to.foot) {
      if (!this.foot) this.far = this.reach(); // on the way down from the air: stay up here instead
      return;
    }
    const { yaw, pitch } = towards(this.eye, flight.to.aim);
    this.lean = { yaw: turnBetween(yaw, this.yaw), pitch: this.pitch - pitch };
    this.yaw = yaw;
    this.pitch = pitch;
    this.far = this.eye.distanceTo(flight.to.aim);
    this.foot = false;
  }

  private down(e: PointerEvent) {
    if (this.looking && e.pointerType !== "touch") {
      // With no pointer a click goes to what you look at. Not while you walk with the keys: a tap on a touchpad comes easily then.
      if (e.button === 0 && !this.stepping) this.onTap(this.centre.x, this.centre.y, false);
      return;
    }
    if (this.looking) document.exitPointerLock(); // a finger on the screen points for itself
    try {
      this.surface.setPointerCapture(e.pointerId);
    } catch {
      /* the finger has already left again */
    }
    this.fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    this.pressed = { x: e.clientX, y: e.clientY, time: performance.now(), slack: e.pointerType === "touch" ? 12 : 7, moved: this.fingers.size > 1, pan: e.button > 0 || e.shiftKey };
    const both = [...this.fingers.values()];
    this.pair = both.length === 2 ? { gap: gap(both), middle: middle(both), does: null } : null;
    this.spin.yaw = this.spin.pitch = this.push = 0;
  }

  private move(e: PointerEvent) {
    const finger = this.fingers.get(e.pointerId);
    if (!finger) return;
    const before = [...this.fingers.values()].map((f) => ({ ...f }));
    const dx = e.clientX - finger.x;
    const dy = e.clientY - finger.y;
    finger.x = e.clientX;
    finger.y = e.clientY;
    if (!this.pressed.moved && Math.hypot(e.clientX - this.pressed.x, e.clientY - this.pressed.y) < this.pressed.slack) return;
    if (!this.pressed.moved) this.onUse();
    this.pressed.moved = true;
    if (this.fingers.size === 1) {
      if (this.pressed.pan) {
        this.takeOver();
        this.pan(dx, dy);
      } else {
        if (this.flight?.to.foot) this.flight.turned = true; // you can look around while you walk
        else this.takeOver();
        this.turn(dx, dy);
      }
      return;
    }
    if (!this.pair) return;
    // Two fingers either zoom or move the view, so that zooming keeps the point you circle around.
    const now = [...this.fingers.values()];
    const at = middle(now);
    if (!this.pair.does) {
      const wider = Math.abs(gap(now) - this.pair.gap);
      const moved = Math.hypot(at.x - this.pair.middle.x, at.y - this.pair.middle.y);
      if (Math.max(wider, moved) < 12) return;
      this.pair.does = wider > moved ? "zoom" : "pan";
      this.takeOver();
      this.onUse();
    }
    if (this.pair.does === "zoom") this.zoom(Math.log(gap(before) / gap(now)));
    else this.pan(at.x - middle(before).x, at.y - middle(before).y);
  }

  private up(e: PointerEvent) {
    const known = this.fingers.delete(e.pointerId);
    this.pair = null;
    if (!known || this.pressed.moved || e.type === "pointercancel") return;
    const now = performance.now();
    if (now - this.pressed.time > 450) return;
    const twice = now - this.lastTap.time < 500 && Math.hypot(e.clientX - this.lastTap.x, e.clientY - this.lastTap.y) < 4 * this.pressed.slack;
    this.lastTap = { x: e.clientX, y: e.clientY, time: twice ? 0 : now };
    this.onTap(e.clientX, e.clientY, twice);
  }

  /** How far the view turns for every pixel. */
  private get pace() {
    return this.walking ? (this.camera.fov * Math.PI) / 180 / this.surface.clientHeight : -0.0052;
  }

  /** Turn your head with the mouse, no button held: to the right when it goes right, and up when it goes up. */
  private glance(e: MouseEvent) {
    if (this.fingers.size || !this.walking || !(this.looking || this.stepping)) return;
    const yaw = -e.movementX * GLANCE;
    const pitch = -e.movementY * GLANCE;
    const flight = this.flight;
    if (flight && !flight.turned) {
      // on the way somewhere it comes on top of how the flight turns you, so that you still land looking straight ahead
      const up = THREE.MathUtils.clamp(flight.to.pitch + pitch, -1.35, 1.3) - flight.to.pitch;
      for (const end of [flight.from, flight.to]) {
        end.yaw += yaw;
        end.pitch += up;
      }
      return;
    }
    this.spin.yaw = this.spin.pitch = 0;
    this.apply(yaw, pitch);
  }

  private turn(dx: number, dy: number) {
    this.spin.yaw = dx * this.pace;
    this.spin.pitch = dy * this.pace;
    this.apply(this.spin.yaw, this.spin.pitch);
  }

  private apply(yaw: number, pitch: number) {
    const aim = this.aim;
    this.yaw += yaw;
    this.pitch = THREE.MathUtils.clamp(this.pitch + pitch, this.walking ? -1.35 : -1.54, 1.3);
    if (!this.walking) this.eye.copy(aim).addScaledVector(way(this.yaw, this.pitch), -this.far);
    this.used = performance.now();
  }

  /** On foot this walks. Otherwise the view follows the hand, up and down as well, and the point you circle around comes along. */
  private pan(dx: number, dy: number) {
    const right = new THREE.Vector3(Math.sin(this.yaw), -Math.cos(this.yaw), 0);
    if (this.foot) {
      this.stride(right.multiplyScalar(-dx * 0.006).addScaledVector(way(this.yaw, 0), dy * 0.006));
      return;
    }
    const k = (2 * this.far * Math.tan((this.camera.fov * Math.PI) / 360)) / this.surface.clientHeight;
    this.eye.addScaledVector(right, -dx * k).addScaledVector(way(this.yaw, this.pitch + Math.PI / 2), dy * k);
    this.used = performance.now();
  }

  /** Nearer to the point you circle around, or out and up from it. On foot that takes you off the ground, and the point is what is in the middle of the view. */
  private zoom(amount: number) {
    if (this.foot) {
      this.foot = false;
      this.bob = 0;
      this.far = this.reach();
    }
    const aim = this.aim;
    this.far = THREE.MathUtils.clamp(this.far * Math.exp(amount), NEAREST, FARTHEST);
    if (amount > 0 && this.pitch > RAISED) this.pitch += (RAISED - this.pitch) * (1 - Math.exp(-amount));
    this.eye.copy(aim).addScaledVector(way(this.yaw, this.pitch), -this.far);
    this.used = performance.now();
  }

  /** Zoom a bit more, spread over the next pictures. */
  private urge(amount: number) {
    this.push = THREE.MathUtils.clamp(this.push + amount, -0.5, 0.5);
  }

  private pinch(amount: number) {
    this.takeOver();
    this.onUse();
    this.urge(amount * 1.4);
  }

  /** A pinch on a touchpad comes as a wheel with the control key. Two fingers up and down zoom, and sideways they turn; which of the two is settled when they start. */
  private wheel(e: WheelEvent) {
    e.preventDefault();
    if (this.looking && this.stepping) return; // a second finger on the touchpad while you walk does not lift you off the ground
    const unit = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? 400 : 1;
    const dx = e.deltaX * unit;
    const dy = e.deltaY * unit;
    if (e.ctrlKey) {
      this.pinch(THREE.MathUtils.clamp(dy, -40, 40) / 100);
      return;
    }
    const now = performance.now();
    if (now - this.swipe.time > 180) this.swipe = { time: now, x: 0, y: 0, does: null };
    this.swipe.time = now;
    this.swipe.x += Math.abs(dx);
    this.swipe.y += Math.abs(dy);
    if (!this.swipe.does) {
      if (this.swipe.x + this.swipe.y < (this.looking ? 300 : 5)) return; // with one finger turning your head, a second one comes down by accident
      this.swipe.does = this.swipe.x > 1.5 * this.swipe.y ? "turn" : "zoom";
    }
    this.takeOver();
    this.onUse();
    if (this.swipe.does === "turn") this.apply(-0.6 * dx * this.pace, 0);
    else this.urge(Math.sign(dy) * 0.19 * (Math.min(Math.abs(dy), 120) / 120) ** 0.8); // the small steps of a touchpad count a little more than those of a wheel
  }

  /** A step on foot, as far as the way is free, with the eyes at the right height above the floor. */
  private stride(step: THREE.Vector3) {
    this.eye.add(this.free(this.eye, step));
    const floor = this.floor(this.eye);
    if (floor !== null) this.bob = floor - this.eye.z;
  }

  update(seconds: number) {
    if (this.looking && !this.walking) document.exitPointerLock(); // off the ground you need the pointer again
    const flight = this.flight;
    if (flight) {
      const { from, to, start, length, turned } = flight;
      const s = Math.min(1, (performance.now() - start) / length);
      const e = s * s * s * (s * (s * 6 - 15) + 10);
      if (s >= 1) this.land(to, turned);
      else {
        this.eye.lerpVectors(from.eye, to.eye, e);
        this.wide = from.wide + (to.wide - from.wide) * e;
        if (!turned) {
          this.yaw = from.yaw + turnBetween(from.yaw, to.yaw) * e;
          this.pitch = from.pitch + (to.pitch - from.pitch) * e;
        }
      }
    }
    if ((!flight || flight.turned) && this.fingers.size === 0 && Math.abs(this.spin.yaw) + Math.abs(this.spin.pitch) > 1e-5) {
      this.apply(this.spin.yaw, this.spin.pitch);
      const slow = Math.exp(-seconds * 7);
      this.spin.yaw *= slow;
      this.spin.pitch *= slow;
    }
    if (!this.flight) {
      if (Math.abs(this.push) > 1e-4) {
        const part = THREE.MathUtils.clamp(this.push * (1 - Math.exp(-seconds * 16)), -FASTEST * seconds, FASTEST * seconds);
        this.zoom(part);
        this.push -= part;
      }
      if (this.keys.size) this.walk(seconds);
      if (Math.abs(this.bob) > 0.001) {
        const part = this.bob * (1 - Math.exp(-seconds * 10));
        this.eye.z += part;
        this.bob -= part;
      }
      if (!this.foot) this.stayAbove(seconds);
      const less = Math.exp(-seconds * 6);
      this.lean.yaw *= less;
      this.lean.pitch *= less;
    }
    const aspect = this.surface.clientWidth / Math.max(1, this.surface.clientHeight);
    const across = Math.tan((this.wide * Math.PI) / 360);
    const tall = Math.max(across / Math.max(aspect, 16 / 9), Math.min(across * 0.72 / aspect, Math.tan((92 * Math.PI) / 360)));
    this.camera.fov = (Math.atan(tall) * 360) / Math.PI;
    this.camera.aspect = aspect;
    this.camera.position.copy(this.eye);
    this.camera.lookAt(this.eye.clone().add(way(this.yaw + this.lean.yaw, THREE.MathUtils.clamp(this.pitch + this.lean.pitch, -1.55, 1.55))));
    this.camera.updateProjectionMatrix();
    this.camera.updateMatrixWorld();
  }

  /** Not under the ground or the sea, and gently up until no hill hides the point you circle around. That point stays where it is. */
  private stayAbove(seconds: number) {
    const aim = this.aim;
    const hidden = Math.max(0, this.sight(this.eye, aim) - this.eye.z);
    const high = Math.max(this.ground(this.eye.x, this.eye.y) + 0.3, this.eye.z + hidden * (1 - Math.exp(-seconds * 8)));
    if (high <= this.eye.z + 1e-4) return;
    this.eye.z = high;
    this.pitch = towards(this.eye, aim).pitch;
    this.far = Math.max(NEAREST, this.eye.distanceTo(aim));
  }

  private walk(seconds: number) {
    const has = (...names: string[]) => Number(names.some((n) => this.keys.has(n)));
    const zoom = has("-") - has("+", "=");
    if (zoom) this.zoom(zoom * seconds * 1.4);
    const turn = has("arrowleft") - has("arrowright");
    if (turn) this.apply(turn * seconds * 1.5, 0);
    const ahead = has("w", "arrowup") - has("s", "arrowdown");
    const aside = has("d") - has("a");
    if (!ahead && !aside) return;
    const speed = (this.foot ? 2.3 : Math.max(1, this.far * 0.6)) * seconds;
    const step = new THREE.Vector3(Math.cos(this.yaw) * ahead + Math.sin(this.yaw) * aside, Math.sin(this.yaw) * ahead - Math.cos(this.yaw) * aside, 0).multiplyScalar(speed);
    if (this.foot) this.stride(step);
    else this.eye.add(step);
  }
}
