/** How things are drawn. The daylight is already in the pictures, so nothing here computes light: it only shows it. */
import * as THREE from "three";

/** What the eye is set to. Outdoors is far brighter than indoors, so each has its own setting, as eyes adjust. */
export const eye = {
  outside: { value: 1.32 },
  rooms: { value: 2 },
  store: { value: 2 },
  open: { value: 1.45 },
  mirror: { value: 0 },
  time: { value: 0 },
  /** 1 out of doors, 0 in a room, where the glass mirrors the room and not the sky. */
  openAir: { value: 1 },
};
export type Brightness = "outside" | "rooms" | "store" | "open";

const SHOW = /* glsl */ `
uniform float brightness, gain, mirror;
vec3 lightIn(vec3 t, float gain) { vec3 x = t * t; return x / (max(vec3(0.004), 1.0 - x) * gain); }
vec3 neutral(vec3 c) {
  float low = min(c.r, min(c.g, c.b));
  c -= low < 0.08 ? low - 6.25 * low * low : 0.04;
  float peak = max(c.r, max(c.g, c.b));
  if (peak < 0.76) return c;
  float squeezed = 1.0 - 0.0576 / (peak - 0.52);
  c *= squeezed / peak;
  return mix(c, vec3(squeezed), 1.0 - 1.0 / (0.15 * (peak - squeezed) + 1.0));
}
vec3 show(vec3 c) {
  c = clamp(neutral(max(c, 0.0) * brightness), 0.0, 1.0);
  c = mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
  // a grain too fine to see, so that the sky does not fall into steps
  return pow(c, vec3(0.8)) + (fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715)))) - 0.5) / 255.0;
}
/** Onto the screen; or, for the picture mirrored in the sea, as light that can still be added to. */
vec4 give(vec3 c, float a) {
  if (mirror < 0.5) return vec4(show(c), a);
  vec3 x = max(c, 0.0) * 2.0;
  return vec4(sqrt(x / (1.0 + x)), a);
}`;

const SKY = /* glsl */ `
uniform sampler2D sky; uniform float skyGain;
vec3 skyIn(vec3 d) {
  float up = asin(clamp(d.z, -1.0, 1.0)) / 1.5707963; // the picture has most of its rows close to the horizon
  vec2 at = vec2(0.5 + atan(d.x, d.y) / 6.2831853, 0.5 - 0.5 * sign(up) * sqrt(abs(up)));
  return lightIn(textureLod(sky, at, 0.0).rgb, skyGain);
}`;

/** The surface of the sea: ripples, the shore and sky mirrored in them, and what lies below seen through it. */
const SEA = /* glsl */ `
uniform sampler2D reflection; uniform mat4 project; uniform float time;
float hash(vec2 p) { p = fract(p * vec2(0.1031, 0.1030)); p += dot(p, p.yx + 33.33); return fract((p.x + p.y) * p.x); }
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
/** How much of the long, the middling and the short waves can still be told apart from here. The rest only blurs what is mirrored. */
vec3 apart(vec3 p) {
  float far = length(cameraPosition - p), dot_ = 0.0012 * far * far / max(abs(cameraPosition.z - p.z), 0.3);
  return 1.0 - smoothstep(0.15, 0.8, dot_ * vec3(0.55, 1.7, 4.6));
}
float swell(vec2 p, vec3 k) { return k.x * noise(p * 0.55 + time * vec2(0.11, 0.07)) + 0.5 * k.y * noise(p * 1.7 - time * vec2(0.19, 0.24)) + 0.22 * k.z * noise(p * 4.6 + time * vec2(0.5, -0.33)); }
vec2 ripples(vec3 p) {
  float far = length(cameraPosition - p), e = 0.03 + far * 0.004;
  vec3 k = apart(p);
  float h = swell(p.xy, k);
  return vec2(swell(p.xy + vec2(e, 0.0), k) - h, swell(p.xy + vec2(0.0, e), k) - h) / e * 0.075 / (1.0 + far * 0.02);
}
/** Where the line of sight to something under water goes through the surface. */
vec3 surfaceAbove(vec3 at) { return at + (cameraPosition - at) * (-at.z / max(0.05, cameraPosition.z - at.z)); }
/** The light left after the way down to a depth and up again. */
vec3 drowned(vec3 c, vec3 at) {
  float up = normalize(cameraPosition - at).z;
  return c * exp(at.z * (1.25 + 1.0 / sqrt(1.0 - (1.0 - up * up) / 1.777)) * vec3(0.46, 0.276, 0.244)) + vec3(0.002, 0.010, 0.009) * (1.0 - exp(at.z * 0.5));
}
vec3 mirrored(vec3 below, vec3 p, vec2 tilt) {
  vec3 v = normalize(cameraPosition - p), n = normalize(vec3(-tilt, 1.0));
  float shine = 0.02 + 0.98 * pow(1.0 - max(dot(n, v), 0.0), 5.0);
  vec4 q = project * vec4(p, 1.0);
  vec2 on = q.xy / q.w - tilt * vec2(0.5, 1.0);
  float blur = 0.004 + 0.030 * (1.0 - dot(apart(p), vec3(0.45, 0.35, 0.2))), row = noise(p.xy * 0.35 + time * 0.05) - 0.5;
  vec3 sum = vec3(0.0);
  for (int i = 0; i < 5; i++) sum += lightIn(texture2D(reflection, clamp(on + vec2(0.0, (float(i) - 2.0 + row) * blur), 0.002, 0.998)).rgb, 2.0);
  return mix(below, sum / 5.0, shine);
}`;

const PLACE = /* glsl */ `
varying vec3 at;
void main() { vec4 w = modelMatrix * vec4(position, 1.0); at = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }`;

export interface Shared {
  /** How much each picture's dark parts were lifted when it was packed. */
  gain: Record<string, number>;
  sky: THREE.Texture;
  /** What the sea mirrors, and how to find a spot in that picture. */
  reflection: { value: THREE.Texture };
  project: { value: THREE.Matrix4 };
}
const sea = (shared: Shared) => ({ reflection: shared.reflection, project: shared.project, time: eye.time });

function material(shared: Shared, brightness: Brightness, uniforms: Record<string, THREE.IUniform>, vertexShader: string, fragmentShader: string, more: Partial<THREE.ShaderMaterialParameters> = {}) {
  return new THREE.ShaderMaterial({
    uniforms: { brightness: eye[brightness], gain: { value: 1 }, skyGain: { value: shared.gain.horizon }, mirror: eye.mirror, ...uniforms },
    vertexShader,
    fragmentShader: SHOW + fragmentShader,
    side: THREE.DoubleSide,
    ...more,
  });
}

/** Walls, floors, furniture: a picture with the light in it. */
export function painted(shared: Shared, name: string, map: THREE.Texture, brightness: Brightness) {
  return material(shared, brightness, { map: { value: map }, gain: { value: shared.gain[name] }, ...sea(shared) }, /* glsl */ `
    varying vec2 on; varying vec3 at;
    void main() { on = uv; vec4 w = modelMatrix * vec4(position, 1.0); at = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }`, SEA + /* glsl */ `
    uniform sampler2D map; varying vec2 on; varying vec3 at;
    void main() {
      vec3 c = lightIn(texture2D(map, on).rgb, gain);
      if (at.z < 0.0) {
        if (mirror > 0.5) discard;
        vec3 p = surfaceAbove(at);
        c = mirrored(drowned(c, at), p, ripples(p));
      }
      gl_FragColor = give(c, 1.0);
    }`);
}

/** The ground, seen from above: a fine picture near the cabin and a coarser one further out. The bottom of the sea is part of it. */
export function ground(shared: Shared, near: THREE.Texture, nearWindow: number[], wide: THREE.Texture, wideWindow: number[], rock: number[]) {
  const window = (w: number[]) => new THREE.Vector4(w[0], w[3], 1 / (w[2] - w[0]), 1 / (w[3] - w[1]));
  return material(shared, "outside", { near: { value: near }, wide: { value: wide }, gain: { value: shared.gain["above-near"] }, nearWindow: { value: window(nearWindow) }, wideWindow: { value: window(wideWindow) }, rock: { value: new THREE.Vector3(...(rock as [number, number, number])) }, ...sea(shared) }, /* glsl */ `
    varying vec3 at, facing;
    void main() {
      vec4 w = modelMatrix * vec4(position, 1.0);
      at = w.xyz;
      facing = normal / vec3(modelMatrix[0][0], modelMatrix[1][1], modelMatrix[2][2]); // the points are kept as shares of a box, which is not a cube
      gl_Position = projectionMatrix * viewMatrix * w;
    }`, SEA + /* glsl */ `
    uniform sampler2D near, wide; uniform vec4 nearWindow, wideWindow; uniform vec3 rock; varying vec3 at, facing;
    vec2 on(vec2 p, vec4 w) { return vec2(p.x - w.x, w.y - p.y) * w.zw; }
    vec3 land(vec2 p) {
      vec2 a = on(p, nearWindow), b = min(a, 1.0 - a);
      return mix(lightIn(texture2D(wide, on(p, wideWindow)).rgb, gain), lightIn(texture2D(near, clamp(a, 0.0, 1.0)).rgb, gain), smoothstep(0.0, 0.02, min(b.x, b.y)));
    }
    /** A picture taken from above says little about what stands upright. There the rock from a flat place is put up against it, as light as it is round about. */
    vec3 grain(vec2 p, float coarse, float metre) { // only its grain and cracks, not what is lighter or darker over half a metre
      vec2 a = on(rock.xy + abs(mod(p, 4.0 * rock.z) - 2.0 * rock.z) - rock.z, nearWindow);
      return lightIn(textureLod(near, a, coarse).rgb, gain) / max(lightIn(textureLod(near, a, max(coarse, metre)).rgb, gain), vec3(1e-4));
    }
    vec2 moved(float k) { return 11.0 * vec2(hash(vec2(k, 1.7)), hash(vec2(k, 8.3))); }
    vec3 patchOf(vec2 p, float coarse, float metre) { // here one piece of the patch and there another, so that nothing comes back
      float k = noise(p * 0.8 + 3.0) * 7.0, i = floor(k);
      vec3 c = mix(grain(p + moved(i), coarse, metre), grain(p + moved(i + 1.0), coarse, metre), smoothstep(0.25, 0.75, k - i));
      return c * (0.80 + 0.40 * noise(p * vec2(0.8, 1.7) + 20.0)) * (0.88 + 0.24 * noise(p * 4.1));
    }
    vec3 upright(vec3 n, float coarse, float metre) {
      vec2 a = on(at.xy, nearWindow), b = min(a, 1.0 - a);
      vec3 round_ = mix(lightIn(textureLod(wide, on(at.xy, wideWindow), 3.0).rgb, gain), lightIn(textureLod(near, clamp(a, 0.0, 1.0), metre).rgb, gain), smoothstep(0.0, 0.02, min(b.x, b.y)));
      float side = smoothstep(0.35, 0.65, abs(n.x) / (abs(n.x) + abs(n.y)));
      vec3 c = side < 1.0 ? patchOf(at.xz, coarse, metre) : vec3(0.0);
      if (side > 0.0) c = mix(c, patchOf(at.yz + 5.0, coarse, metre), side);
      float green = clamp((2.0 * round_.g / max(round_.r + round_.b, 1e-4) - 1.0) * 6.0, 0.0, 1.0); // the colour of what is round about too, but not of grass
      return c * mix(round_, dot(round_, vec3(0.2126, 0.7152, 0.0722)) * vec3(1.0, 1.0, 0.98), green);
    }
    void main() {
      vec3 c, n = normalize(facing);
      if (at.z < 0.0) {
        if (mirror > 0.5) discard;
        vec3 p = surfaceAbove(at);
        vec2 tilt = ripples(p);
        c = mirrored(drowned(land(at.xy + tilt * min(-at.z, 2.5) * 0.8), at), p, tilt);
      } else {
        c = land(at.xy);
        float steep = 1.0 - smoothstep(0.42, 0.66, abs(n.z)), dots = float(textureSize(near, 0).x) * nearWindow.z; // of the picture, in a metre
        float coarse = log2(max(1.0, dots * max(length(dFdx(at)), length(dFdy(at)))));
        if (steep > 0.0) c = mix(c, upright(n, coarse, log2(dots * 0.47)), steep);
      }
      gl_FragColor = give(c, 1.0);
    }`);
}

/** The sky, the bay and the far shore, as one picture all the way round. */
export function heaven(shared: Shared) {
  return material(shared, "outside", { sky: { value: shared.sky } }, /* glsl */ `
    varying vec3 way;
    void main() { way = position; vec4 p = projectionMatrix * mat4(mat3(viewMatrix)) * vec4(position, 1.0); gl_Position = p.xyww; }`, SKY + /* glsl */ `
    varying vec3 way;
    void main() { gl_FragColor = give(skyIn(normalize(way)), 1.0); }`, { depthWrite: false, depthTest: false });
}

/** The open sea, where the bottom is too deep to be seen. It is drawn first, and everything else on top of it. */
export function water(shared: Shared) {
  return material(shared, "outside", { sky: { value: shared.sky }, ...sea(shared) }, PLACE, SKY + SEA + /* glsl */ `
    varying vec3 at;
    void main() {
      vec3 c = mirrored(vec3(0.002, 0.010, 0.009), at, ripples(at));
      gl_FragColor = give(mix(c, skyIn(normalize(at - cameraPosition)), smoothstep(120.0, 210.0, length(at.xy))), 1.0);
    }`, { depthWrite: false, depthTest: false });
}

const PANE = /* glsl */ `
varying vec3 at, facing;
void main() { vec4 w = modelMatrix * vec4(position, 1.0); at = w.xyz; facing = normal; gl_Position = projectionMatrix * viewMatrix * w; }`;

/** Windows and the railing: you see through them, and the sky in them. */
export function clearGlass(shared: Shared) {
  return material(shared, "outside", { sky: { value: shared.sky }, openAir: eye.openAir }, PANE, SKY + /* glsl */ `
    uniform float openAir; varying vec3 at, facing;
    void main() {
      if (mirror > 0.5 && at.z < 0.0) discard;
      vec3 v = normalize(cameraPosition - at), n = normalize(facing);
      if (dot(n, v) < 0.0) n = -n;
      float shine = 0.03 + 0.6 * pow(1.0 - dot(n, v), 5.0);
      gl_FragColor = vec4(give(mix(vec3(0.05), skyIn(reflect(-v, n)), openAir), 1.0).rgb * shine, 0.05 + shine * 0.95);
    }`, { transparent: true, depthWrite: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor });
}

/** The windows of the houses whose rooms are not modelled. */
export function darkGlass(shared: Shared) {
  return material(shared, "outside", { sky: { value: shared.sky } }, PANE, SKY + /* glsl */ `
    varying vec3 at, facing;
    void main() {
      if (mirror > 0.5 && at.z < 0.0) discard;
      vec3 v = normalize(cameraPosition - at), n = normalize(facing);
      if (dot(n, v) < 0.0) n = -n;
      gl_FragColor = give(vec3(0.012, 0.015, 0.018) + skyIn(reflect(-v, n)) * (0.05 + 0.9 * pow(1.0 - dot(n, v), 5.0)), 1.0);
    }`);
}

/** Trees are flat pictures that turn towards you, taken from eight sides. Seen from above they make way for the ground. */
export function trees(shared: Shared, map: THREE.Texture, kinds: [number, number, number, number][], turns: number) {
  const [n, m] = [kinds.length.toFixed(1), turns.toFixed(1)];
  return material(shared, "outside", { map: { value: map }, gain: { value: shared.gain.trees }, kinds: { value: kinds.map((k) => new THREE.Vector4(...k)) } }, /* glsl */ `
    attribute vec3 foot, kind; // where it stands; and its size, what kind it is, and how much light its neighbours leave it
    uniform vec4 kinds[${kinds.length}]; // how wide and high the picture is in metres, and the part of it that the tree fills
    varying vec2 one, two; varying float share, solid, high, light;
    void main() {
      vec4 k = kinds[int(kind.y + 0.5)];
      vec2 way = cameraPosition.xy - foot.xy, part = vec2(position.x * k.z, position.y * k.w);
      float side = atan(way.y, way.x), turn = mod(side / 6.2831853 * ${m} + ${m}, ${m}), row = floor(turn);
      share = smoothstep(0.3, 0.7, turn - row);
      vec3 p = foot + (vec3(-sin(side), cos(side), 0.0) * (part.x * k.x) + vec3(0.0, 0.0, part.y * k.y)) * kind.x;
      vec2 grid = vec2(${n}, ${m}), tile = mix(vec2(0.004), vec2(0.996), vec2(part.x + 0.5, 1.0 - part.y));
      one = (vec2(kind.y, row) + tile) / grid;
      two = (vec2(kind.y, mod(row + 1.0, ${m})) + tile) / grid;
      float steep = (cameraPosition.z - foot.z - k.y * kind.x * 0.5) / max(length(way), 0.1);
      solid = (1.0 - smoothstep(1.2, 2.4, steep)) * smoothstep(1.5, 4.0, length(way));
      light = kind.z * mix(0.75, 1.0, part.y);
      high = p.z;
      gl_Position = projectionMatrix * viewMatrix * vec4(p, 1.0);
    }`, /* glsl */ `
    uniform sampler2D map; varying vec2 one, two; varying float share, solid, high, light;
    void main() {
      if (mirror > 0.5 && high < 0.0) discard;
      vec4 c = mix(texture2D(map, one), texture2D(map, two), share);
      float a = clamp((c.a - 0.42) / max(fwidth(c.a), 0.08) + 0.5, 0.0, 1.0) * solid;
      if (a < 0.04) discard;
      gl_FragColor = give(lightIn(c.rgb, gain) * light, a);
    }`, { alphaToCoverage: true });
}
