/** The pipes in the ground and the sewage tank, drawn through whatever is in front of them. */
import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import type { Model } from "./model";

const COLORS: Record<string, number> = { sewer: 0xc9602a, pressure: 0x8040c8, water: 0x2f8fe0, tank: 0xb9cbd6 };

/** One round pipe: a cylinder for every straight piece, and a ball where it turns. */
export function round(run: THREE.Vector3[], thick: number) {
  const parts: THREE.BufferGeometry[] = [];
  const up = new THREE.Vector3(0, 1, 0);
  run.forEach((a, i) => {
    parts.push(new THREE.SphereGeometry(thick, 12, 8).translate(a.x, a.y, a.z));
    const b = run[i + 1];
    if (!b || a.distanceTo(b) < 1e-4) return;
    const way = b.clone().sub(a);
    const turn = new THREE.Quaternion().setFromUnitVectors(up, way.clone().normalize());
    const middle = a.clone().add(b).multiplyScalar(0.5);
    parts.push(new THREE.CylinderGeometry(thick, thick, way.length(), 12, 1, true).applyMatrix4(new THREE.Matrix4().compose(middle, turn, new THREE.Vector3(1, 1, 1))));
  });
  return mergeGeometries(parts);
}

function box(corners: number[][], more: number) {
  const points = corners.map((c) => new THREE.Vector3(...(c as [number, number, number])));
  const middle = points.reduce((sum, p) => sum.add(p), new THREE.Vector3()).divideScalar(8);
  for (const p of points) p.add(p.clone().sub(middle).normalize().multiplyScalar(more));
  const faces = [[3, 2, 1, 0], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]];
  const at = faces.flatMap(([a, b, c, d]) => [a, b, c, a, c, d]).flatMap((k) => points[k].toArray());
  const shape = new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(at, 3));
  shape.computeVertexNormals();
  return shape;
}

export function pipes(model: Model) {
  const group = new THREE.Group();
  const paint = (color: number) =>
    new THREE.ShaderMaterial({
      uniforms: { color: { value: new THREE.Color().setHex(color, THREE.LinearSRGBColorSpace) } },
      vertexShader: "varying vec3 n; void main() { n = normal; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
      fragmentShader: "uniform vec3 color; varying vec3 n; void main() { gl_FragColor = vec4(color * (0.74 + 0.30 * max(dot(normalize(n), vec3(0.40, 0.30, 0.866)), 0.0)), 1.0); }",
      depthTest: false,
      depthWrite: false,
      transparent: true,
    });
  const white = paint(0xffffff);
  const add = (shape: THREE.BufferGeometry, material: THREE.Material, order: number) => {
    const mesh = new THREE.Mesh(shape, material);
    mesh.renderOrder = order;
    mesh.frustumCulled = false;
    group.add(mesh);
  };
  const runs = model.pipes.map((pipe) => ({ ...pipe, run: pipe.run.map((p) => new THREE.Vector3(...(p as [number, number, number]))) }));
  // first everything a little larger in white, so that it stands out from the ground
  add(box(model.tank, 0.05), white, 100);
  add(mergeGeometries(runs.map(({ run, thick }) => round(run, thick + 0.045))), white, 100);
  add(box(model.tank, 0), paint(COLORS.tank), 101);
  ["water", "sewer", "pressure"].forEach((kind, i) => {
    const some = runs.filter((pipe) => pipe.kind === kind);
    if (some.length) add(mergeGeometries(some.map(({ run, thick }) => round(run, thick))), paint(COLORS[kind]), 102 + i);
  });
  return group;
}
