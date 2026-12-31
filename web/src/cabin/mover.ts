/** Moves the camera: around something from outside, or on foot with the eyes at a person's height. */
import * as THREE from "three";

export interface Stand {
  eye: THREE.Vector3;
  aim: THREE.Vector3;
  /** How wide the view is, in degrees across a wide screen. */
  wide: number;
  /** On foot you turn your head where you stand. Otherwise you circle around `aim`. */
  foot: boolean;
}

const way = (yaw: number, pitch: number) => new THREE.Vector3(Math.cos(pitch) * Math.cos(yaw), Math.cos(pitch) * Math.sin(yaw), Math.sin(pitch));
const turnBetween = (a: number, b: number) => Math.atan2(Math.sin(b - a), Math.cos(b - a));

export class Mover {
  eye = new THREE.Vector3();
  yaw = 0;
  pitch = 0;
  far = 30;
  foot = false;
  wide = 70;
  /** Set by the page: what happens on a tap, whether a step is free, and how high the floor is. */
  onTap: (x: number, y: number, twice: boolean) => void = () => {};
  free: (from: THREE.Vector3, step: THREE.Vector3) => THREE.Vector3 = (_, step) => step;
  floor: (at: THREE.Vector3) => number | null = () => null;
  lowest: (x: number, y: number) => number = () => 0.4;
  onUse: () => void = () => {};

  private flight: { from: Stand & { yaw: number; pitch: number }; to: Stand & { yaw: number; pitch: number }; start: number; length: number } | null = null;
  private fingers = new Map<number, { x: number; y: number }>();
  private pressed = { x: 0, y: 0, time: 0, moved: false, pan: false };
  private lastTap = { x: 0, y: 0, time: 0 };
  private keys = new Set<string>();
  private spin = { yaw: 0, pitch: 0 };
  private bob = 0;

  constructor(private camera: THREE.PerspectiveCamera, private surface: HTMLElement) {
    camera.up.set(0, 0, 1);
    surface.addEventListener("pointerdown", (e) => this.down(e));
    surface.addEventListener("pointermove", (e) => this.move(e));
    for (const name of ["pointerup", "pointercancel"] as const) surface.addEventListener(name, (e) => this.up(e));
    surface.addEventListener("wheel", (e) => this.wheel(e), { passive: false });
    surface.addEventListener("contextmenu", (e) => e.preventDefault());
    window.addEventListener("keydown", (e) => {
      if (e.target instanceof HTMLElement && /^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName)) return;
      const key = e.key.toLowerCase();
      if (!/^(w|a|s|d|arrowup|arrowdown|arrowleft|arrowright)$/.test(key) || e.ctrlKey || e.metaKey || e.altKey) return;
      e.preventDefault();
      this.keys.add(key);
      this.onUse();
    });
    window.addEventListener("keyup", (e) => this.keys.delete(e.key.toLowerCase()));
    window.addEventListener("blur", () => this.keys.clear());
  }

  get aim() {
    return this.eye.clone().addScaledVector(way(this.yaw, this.pitch), this.far);
  }

  private angles(stand: Stand) {
    const d = stand.aim.clone().sub(stand.eye);
    return { yaw: Math.atan2(d.y, d.x), pitch: Math.atan2(d.z, Math.hypot(d.x, d.y)) };
  }

  go(stand: Stand, seconds = 1.5) {
    const to = { ...stand, ...this.angles(stand) };
    this.spin.yaw = this.spin.pitch = 0;
    if (seconds <= 0 || matchMedia("(prefers-reduced-motion: reduce)").matches) {
      this.land(to);
      return;
    }
    this.flight = { from: { eye: this.eye.clone(), aim: this.aim, wide: this.wide, foot: this.foot, yaw: this.yaw, pitch: this.pitch }, to, start: performance.now(), length: seconds * 1000 };
  }

  private land(to: Stand & { yaw: number; pitch: number }) {
    this.eye.copy(to.eye);
    this.yaw = to.yaw;
    this.pitch = to.pitch;
    this.wide = to.wide;
    this.foot = to.foot;
    this.far = Math.max(0.5, to.eye.distanceTo(to.aim));
    this.flight = null;
  }

  /** Walk to a spot and keep looking the same way. */
  step(eye: THREE.Vector3) {
    const pitch = this.foot ? this.pitch * 0.5 : Math.max(-0.15, Math.min(0.1, this.pitch));
    const far = eye.distanceTo(this.eye);
    this.go({ eye, aim: eye.clone().addScaledVector(way(this.yaw, pitch), 4), wide: this.foot ? this.wide : 84, foot: true }, Math.min(2.2, 0.55 + far * 0.09));
  }

  private down(e: PointerEvent) {
    try {
      this.surface.setPointerCapture(e.pointerId);
    } catch {
      /* the finger has already left again */
    }
    this.fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    this.pressed = { x: e.clientX, y: e.clientY, time: performance.now(), moved: this.fingers.size > 1, pan: e.button > 0 || e.shiftKey };
    this.spin.yaw = this.spin.pitch = 0;
  }

  private move(e: PointerEvent) {
    const finger = this.fingers.get(e.pointerId);
    if (!finger) return;
    const before = [...this.fingers.values()].map((f) => ({ ...f }));
    const dx = e.clientX - finger.x;
    const dy = e.clientY - finger.y;
    finger.x = e.clientX;
    finger.y = e.clientY;
    if (!this.pressed.moved && Math.hypot(e.clientX - this.pressed.x, e.clientY - this.pressed.y) < 7) return;
    if (!this.pressed.moved) this.onUse();
    this.pressed.moved = true;
    this.flight = null;
    if (this.fingers.size === 1) {
      if (this.pressed.pan) this.pan(dx, dy);
      else this.turn(dx, dy);
      return;
    }
    const now = [...this.fingers.values()];
    const gap = (f: { x: number; y: number }[]) => Math.hypot(f[0].x - f[1].x, f[0].y - f[1].y);
    this.zoom(Math.log(gap(before) / Math.max(gap(now), 1)) * (this.foot ? 1.6 : 1));
    this.pan((now[0].x + now[1].x - before[0].x - before[1].x) / 2, (now[0].y + now[1].y - before[0].y - before[1].y) / 2);
  }

  private up(e: PointerEvent) {
    const known = this.fingers.delete(e.pointerId);
    if (!known || this.pressed.moved || e.type === "pointercancel") return;
    const now = performance.now();
    if (now - this.pressed.time > 450) return;
    const twice = now - this.lastTap.time < 380 && Math.hypot(e.clientX - this.lastTap.x, e.clientY - this.lastTap.y) < 26;
    this.lastTap = { x: e.clientX, y: e.clientY, time: twice ? 0 : now };
    this.onTap(e.clientX, e.clientY, twice);
  }

  private turn(dx: number, dy: number) {
    const k = this.foot ? (this.camera.fov * Math.PI) / 180 / this.surface.clientHeight : 0.0052;
    this.spin.yaw = (this.foot ? dx : -dx) * k;
    this.spin.pitch = (this.foot ? dy : -dy) * k;
    this.apply(this.spin.yaw, this.spin.pitch);
  }

  private apply(yaw: number, pitch: number) {
    const aim = this.aim;
    this.yaw += yaw;
    this.pitch = THREE.MathUtils.clamp(this.pitch + pitch, this.foot ? -1.35 : -1.54, this.foot ? 1.3 : 0.35);
    if (!this.foot) this.eye.copy(aim).addScaledVector(way(this.yaw, this.pitch), -this.far);
  }

  private pan(dx: number, dy: number) {
    const right = new THREE.Vector3(Math.sin(this.yaw), -Math.cos(this.yaw), 0);
    const ahead = new THREE.Vector3(Math.cos(this.yaw), Math.sin(this.yaw), 0);
    const k = this.foot ? 0.006 : (2 * this.far * Math.tan((this.camera.fov * Math.PI) / 360)) / this.surface.clientHeight;
    const step = right.multiplyScalar(-dx * k).addScaledVector(ahead, dy * k);
    this.eye.add(this.foot ? this.free(this.eye, step) : step);
    if (this.foot) this.settle();
  }

  private zoom(amount: number) {
    if (this.foot) {
      const ahead = new THREE.Vector3(Math.cos(this.yaw), Math.sin(this.yaw), 0).multiplyScalar(-amount * 2.2);
      this.eye.add(this.free(this.eye, ahead));
      this.settle();
      return;
    }
    const aim = this.aim;
    this.far = THREE.MathUtils.clamp(this.far * Math.exp(amount), 2.5, 150);
    this.eye.copy(aim).addScaledVector(way(this.yaw, this.pitch), -this.far);
  }

  private wheel(e: WheelEvent) {
    e.preventDefault();
    this.flight = null;
    this.onUse();
    const unit = e.deltaMode === 1 ? 16 : 1;
    this.zoom(THREE.MathUtils.clamp(e.deltaY * unit, -120, 120) * 0.0016);
  }

  /** Put the eyes at the right height above the floor. */
  private settle() {
    const floor = this.floor(this.eye);
    if (floor !== null) this.bob = floor - this.eye.z;
  }

  update(seconds: number) {
    if (this.flight) {
      const { from, to, start, length } = this.flight;
      const s = Math.min(1, (performance.now() - start) / length);
      const e = s * s * s * (s * (s * 6 - 15) + 10);
      if (s >= 1) this.land(to);
      else {
        this.eye.lerpVectors(from.eye, to.eye, e);
        this.yaw = from.yaw + turnBetween(from.yaw, to.yaw) * e;
        this.pitch = from.pitch + (to.pitch - from.pitch) * e;
        this.wide = from.wide + (to.wide - from.wide) * e;
      }
    } else {
      if (this.fingers.size === 0 && Math.abs(this.spin.yaw) + Math.abs(this.spin.pitch) > 1e-5) {
        this.apply(this.spin.yaw, this.spin.pitch);
        const slow = Math.exp(-seconds * 7);
        this.spin.yaw *= slow;
        this.spin.pitch *= slow;
      }
      if (this.keys.size) this.walk(seconds);
      if (Math.abs(this.bob) > 0.001) {
        const part = this.bob * (1 - Math.exp(-seconds * 10));
        this.eye.z += part;
        this.bob -= part;
      }
      if (!this.foot) {
        const low = this.lowest(this.eye.x, this.eye.y);
        if (this.eye.z < low) {
          const aim = this.aim;
          this.eye.z = low;
          const d = aim.sub(this.eye);
          this.pitch = Math.atan2(d.z, Math.hypot(d.x, d.y));
          this.yaw = Math.atan2(d.y, d.x);
          this.far = d.length();
        }
      }
    }
    const aspect = this.surface.clientWidth / Math.max(1, this.surface.clientHeight);
    const across = Math.tan((this.wide * Math.PI) / 360);
    const tall = Math.max(across / Math.max(aspect, 16 / 9), Math.min(across * 0.72 / aspect, Math.tan((92 * Math.PI) / 360)));
    this.camera.fov = (Math.atan(tall) * 360) / Math.PI;
    this.camera.aspect = aspect;
    this.camera.position.copy(this.eye);
    this.camera.lookAt(this.eye.clone().add(way(this.yaw, this.pitch)));
    this.camera.updateProjectionMatrix();
    this.camera.updateMatrixWorld();
  }

  private walk(seconds: number) {
    const has = (...names: string[]) => names.some((n) => this.keys.has(n));
    const ahead = Number(has("w", "arrowup")) - Number(has("s", "arrowdown"));
    const aside = Number(has("d")) - Number(has("a"));
    this.yaw += (Number(has("arrowleft")) - Number(has("arrowright"))) * seconds * 1.5;
    if (!ahead && !aside) return;
    const speed = (this.foot ? 2.3 : this.far * 0.6) * seconds;
    const step = new THREE.Vector3(Math.cos(this.yaw) * ahead + Math.sin(this.yaw) * aside, Math.sin(this.yaw) * ahead - Math.cos(this.yaw) * aside, 0).multiplyScalar(speed);
    this.eye.add(this.foot ? this.free(this.eye, step) : step);
    if (this.foot) this.settle();
  }
}
