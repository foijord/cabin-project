/** What is dug out and what is filled up again, as bodies you can see through, and the new cabin as a few lines in the air above the pit. */
import * as THREE from "three";
import type { Model, Store } from "./model";
import { round } from "./pipes";

export const STEPS = ["soil", "rock", "pit", "fill"] as const;
export type Step = (typeof STEPS)[number];
export const COLORS: Record<Step, number> = { soil: 0xb8862f, rock: 0xdc5a2a, pit: 0x8b8a86, fill: 0x3a7fce };
/** From where there is little of it to where there is most. */
const SHADES = { soil: [0xc79a4b, 0x5e3d12], rock: [0xffc27a, 0x9c1b16], fill: [0xb5d8fa, 0x123f8c] };

/** The darker the thicker, with a white line for every half metre, and a little lighter where it faces the sun. */
const body = ([thin, thick]: number[], thickest: number, more: Partial<THREE.ShaderMaterialParameters>) =>
  new THREE.ShaderMaterial({
    uniforms: { thin: { value: new THREE.Color().setHex(thin, THREE.LinearSRGBColorSpace) }, thick: { value: new THREE.Color().setHex(thick, THREE.LinearSRGBColorSpace) }, thickest: { value: thickest } },
    vertexShader: "varying vec3 at; varying float share; void main() { share = uv.x; vec4 w = modelMatrix * vec4(position, 1.0); at = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }",
    fragmentShader: /* glsl */ `
      uniform vec3 thin, thick; uniform float thickest; varying vec3 at; varying float share;
      void main() {
        vec3 n = normalize(cross(dFdx(at), dFdy(at)));
        float light = 0.70 + 0.30 * abs(dot(n, vec3(-0.45, -0.40, 0.80)));
        float halves = share * thickest * 2.0, line = (1.0 - smoothstep(0.4, 1.4, abs(fract(halves + 0.5) - 0.5) / max(fwidth(halves), 1e-4))) * step(0.5, halves);
        gl_FragColor = vec4(mix(mix(thin, thick, clamp(share * thickest / 2.3, 0.0, 1.0)) * light, vec3(1.0), line * 0.75), 0.9);
      }`,
    side: THREE.DoubleSide,
    transparent: true,
    ...more,
  });

export function digging(store: Store, model: Model) {
  const group = new THREE.Group();
  const bodies: Partial<Record<Step, THREE.Group>> = {};
  for (const step of ["soil", "rock", "fill"] as const) {
    const one = (bodies[step] = new THREE.Group());
    // first only how far away it is, then the colour of what lies nearest: so you see into it once and not through every side of it
    const near = store.mesh(`dig-${step}`, body(SHADES[step], model.dig!.thickest, { colorWrite: false }));
    const seen = store.mesh(`dig-${step}`, body(SHADES[step], model.dig!.thickest, { depthWrite: false }));
    near.renderOrder = 19;
    seen.renderOrder = 20;
    one.add(near, seen);
    group.add(one);
  }
  const lines = new THREE.Group();
  const white = new THREE.MeshBasicMaterial({ color: 0xffffff });
  const runs = (model.outline ?? []).map((run) => run.map((p) => new THREE.Vector3(...(p as [number, number, number]))));
  for (const run of runs) {
    lines.add(new THREE.Mesh(round(run, 0.024), white), new THREE.Line(new THREE.BufferGeometry().setFromPoints(run), new THREE.LineBasicMaterial({ color: 0xffffff })));
  }
  group.add(lines);
  const show = (step: Step) => {
    for (const [name, one] of Object.entries(bodies)) one!.visible = name === step;
    lines.visible = step === "pit" || step === "fill";
  };
  return { group, show };
}

/** What a step means for one part of the pit. */
export function share(part: NonNullable<Model["dig"]>["parts"][number], step: Step): string {
  if (step === "pit") return `up to ${part.deepest.toFixed(1)} m deep`;
  return `${Math.round(part[step])} m³ of ${step === "fill" ? "crushed stone" : step}`;
}

/** What each step is about, in a line or two. */
export function told(model: Model): Record<Step, string> {
  const { soil, rock, fill, deepest, area, loads } = model.dig!;
  const about = (v: number, to: number) => String(Math.round(v / to) * to);
  return {
    soil: `First about ${about(soil, 1)} m³ of soil and loose stone goes.`,
    rock: `Then about ${about(rock, 5)} m³ of rock is broken out. The darker, the deeper, with a line for every half metre.`,
    pit: `The open pit: about ${about(area, 10)} m², ${deepest.toFixed(1)} m at its deepest. Soil and rock make some ${about(loads, 1)} lorry loads.`,
    fill: `About ${about(fill, 5)} m³ of crushed stone goes back, under the floors and along the walls. The white lines are the new cabin.`,
  };
}
