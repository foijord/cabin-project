/** What grows round your feet: short grass on the lawn, and long grass, bilberry and heather on the heath. Further away the picture of the ground shows it well enough. */
import * as THREE from "three";
import { CUT_OUT, eye, LIGHT, SCREEN, type Shared } from "./looks";

/** Every group is a grid that goes with you: how wide its squares are, how far it reaches, and whether it is the wild plants. One plant stands in every square, always at the same spot. */
const GROUPS = [
  { square: 0.075, reach: 4, wild: 0 },
  { square: 0.14, reach: 9, wild: 0 },
  { square: 0.38, reach: 30, wild: 1 },
];

/** How high the ground lies near the cabin, as a picture from straight above: the plants are put up by the graphics card, which cannot ask the shapes themselves. */
export function heights(renderer: THREE.WebGLRenderer, land: THREE.Mesh, [x0, y0, x1, y1]: number[]): THREE.Texture {
  const target = new THREE.WebGLRenderTarget(Math.round((x1 - x0) * 20), Math.round((y1 - y0) * 20), { minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter });
  const write = new THREE.ShaderMaterial({
    vertexShader: "varying float high; void main() { vec4 w = modelMatrix * vec4(position, 1.0); high = w.z; gl_Position = projectionMatrix * viewMatrix * w; }",
    fragmentShader: "varying float high; void main() { float t = clamp((high + 2.0) / 20.0, 0.0, 1.0) * 255.0; gl_FragColor = vec4(floor(t) / 255.0, fract(t), 1.0, 1.0); }", // in two steps, the second as fine as a third of a millimetre
    side: THREE.DoubleSide,
  });
  const copy = new THREE.Mesh(land.geometry, write);
  copy.position.copy(land.position);
  copy.scale.copy(land.scale);
  const scene = new THREE.Scene();
  scene.add(copy);
  const above = new THREE.OrthographicCamera(x0, x1, y1, y0, 1, 100);
  above.position.z = 60;
  above.updateMatrixWorld();
  renderer.setRenderTarget(target);
  renderer.clear();
  renderer.render(scene, above);
  renderer.setRenderTarget(null);
  write.dispose();
  return target.texture;
}

/** The plants. `few` of them on a phone. */
export function growth(shared: Shared, map: THREE.Texture, sizes: [number, number][], few: boolean) {
  const card = new THREE.InstancedBufferGeometry();
  card.setAttribute("position", new THREE.Float32BufferAttribute([-0.5, 0, 0, 0.5, 0, 0, 0.5, 1, 0, -0.5, 1, 0], 3));
  card.setIndex([0, 1, 2, 0, 2, 3]);
  const groups = GROUPS.map((g) => ({ ...g, reach: few ? g.reach * 0.6 : g.reach }));
  const spots: [far: number, i: number, j: number, group: number][] = [];
  groups.forEach(({ square, reach }, number) => {
    const n = Math.ceil(reach / square);
    for (let i = -n; i <= n; i++) for (let j = -n; j <= n; j++) if (Math.hypot(i, j) <= n) spots.push([Math.hypot(i, j) * square, i, j, number]);
  });
  spots.sort((a, b) => a[0] - b[0]); // the nearest first, so that those behind them cost nothing
  card.setAttribute("spot", new THREE.InstancedBufferAttribute(new Int16Array(spots.flatMap(([, i, j, group]) => [i, j, group, 0])), 4));
  card.instanceCount = spots.length;
  const none = new THREE.DataTexture(new Uint8Array(4), 1, 1);
  none.needsUpdate = true;
  const material = new THREE.ShaderMaterial({
    uniforms: {
      brightness: eye.outside,
      gain: { value: shared.gain["above-near"] },
      mirror: eye.mirror,
      time: eye.time,
      map: { value: map },
      heights: { value: none },
      cover: { value: none },
      near: { value: none },
      window: { value: new THREE.Vector4() },
      groups: { value: groups.map((g) => new THREE.Vector3(g.square, g.reach, g.wild)) },
      sizes: { value: sizes.map((s) => new THREE.Vector2(...s)) },
    },
    vertexShader: /* glsl */ `
      attribute vec4 spot; // which square of its grid, and which grid
      uniform sampler2D heights, cover, near; uniform vec4 window; uniform vec3 groups[${groups.length}]; uniform vec2 sizes[${sizes.length}]; uniform float time, gain;
      varying vec2 on; varying vec3 tint; varying float solid, light, plain;
      float hash(vec2 p) { p = fract(p * vec2(0.1031, 0.1030)); p += dot(p, p.yx + 33.33); return fract((p.x + p.y) * p.x); }
      void main() {
        vec3 g = groups[int(spot.z + 0.5)];
        vec2 k = floor(cameraPosition.xy / g.x) + spot.xy + 4000.0;
        vec2 p = (k - 4000.0 + 0.5 + 0.95 * (vec2(hash(k), hash(k + 57.1)) - 0.5)) * g.x;
        vec2 a = vec2(p.x - window.x, window.y - p.y) * window.zw; // counted from the top of the picture
        vec3 what = textureLod(cover, a, 0.0).rgb;
        vec2 h = textureLod(heights, vec2(a.x, 1.0 - a.y), 0.0).rg;
        float z = (floor(h.r * 255.0 + 0.5) + h.g) / 255.0 * 20.0 - 2.0;
        bool wild = g.z > 0.5;
        float far = distance(vec3(p, z), cameraPosition) / g.y;
        if (min(a.x, a.y) < 0.0 || max(a.x, a.y) > 1.0 || (wild ? what.g : what.r) < 0.8 || z < 0.25 || far > 1.0) {
          gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
          return;
        }
        float pick = hash(k + 23.7), size = (0.72 + 0.5 * hash(k + 91.3)) * (1.0 - smoothstep(0.75, 1.0, far));
        int kind = wild ? 3 + int(pick * 4.999) : int(pick * 2.999);
        vec2 s = sizes[kind] * size, way = cameraPosition.xy - p;
        float side = atan(way.y, way.x) + (hash(k + 7.9) - 0.5) * 0.9, off = length(way);
        vec3 at = vec3(p, z - 0.012) + vec3(-sin(side), cos(side), 0.0) * position.x * s.x + vec3(0.0, 0.0, position.y * s.y);
        at.xy += position.y * position.y * s.y * 0.07 * vec2(sin(time * 1.7 + p.x * 2.1 + p.y), cos(time * 1.3 + p.y * 1.9)); // a light breeze
        on = (vec2(float(kind % 4), float(kind / 4)) + vec2(0.01) + 0.98 * vec2(position.x + 0.5, 1.0 - position.y)) / vec2(4.0, 2.0);
        tint = lightIn(textureLod(near, a, 3.0).rgb, gain); // the colour and the light of the ground it stands on
        float steep = (cameraPosition.z - z) / max(off, 0.05);
        solid = (wild ? 1.0 - smoothstep(0.7, 1.7, steep) : 1.0 - smoothstep(0.35, 0.9, steep)) * (1.0 - smoothstep(7.0, 15.0, cameraPosition.z - z)) * smoothstep(0.2, 0.7, off); // seen from above it makes way for the ground
        light = wild ? mix(0.80, 1.30, position.y) : mix(0.72, 0.95, position.y); // darker by the ground
        plain = wild ? 0.0 : 0.45; // short grass is hardly to be told from the lawn it stands in
        gl_Position = projectionMatrix * viewMatrix * vec4(at, 1.0);
      }`,
    fragmentShader: /* glsl */ `
      uniform sampler2D map; varying vec2 on; varying vec3 tint; varying float solid, light, plain;
      void main() {
        vec4 c = texture2D(map, on);
        float a = clamp((c.a - 0.42) / max(fwidth(c.a), 0.10) + 0.5, 0.0, 1.0) * solid;
        if (a < 0.05) discard;
        gl_FragColor = give(tint * mix(c.rgb * c.rgb * 3.0, vec3(1.0), plain) * light, a);
      }`,
    side: THREE.DoubleSide,
    ...CUT_OUT,
  });
  material.vertexShader = LIGHT + material.vertexShader;
  material.fragmentShader = SCREEN + material.fragmentShader;
  const mesh = new THREE.Mesh(card, material);
  mesh.frustumCulled = false;
  mesh.renderOrder = 4;
  mesh.layers.set(1); // not mirrored in the sea
  return mesh;
}
