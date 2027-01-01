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

/** From what is stored in a picture to light. */
export const LIGHT = /* glsl */ `
vec3 lightIn(vec3 t, float gain) { vec3 x = t * t; return x / (max(vec3(0.004), 1.0 - x) * gain); }
`;
/** From light to what the screen shows. */
export const SCREEN = LIGHT + /* glsl */ `
uniform float brightness, mirror;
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
}
`;
const SHOW = SCREEN + "uniform float gain;";

/** The finest detail of a surface, laid over its picture where you are so close that the picture gets coarse. It says how much lighter or darker a spot is than what is round it, so from further away it is 1. */
export const GRAIN = /* glsl */ `
uniform highp sampler2DArray grains;
const float SQUARE[6] = float[6](0.9, 1.1, 0.75, 0.8, 0.55, 0.30); // metres that a layer covers: lawn, heath, crushed stone, rock, wood, cloth. The same list as in grain.py
float grainAt(int layer, vec2 p, vec2 px, vec2 py, float much) {
  float s = 1.0 / SQUARE[layer];
  return 1.0 + much * (2.0 * textureGrad(grains, vec3(p * s, float(layer)), px * s, py * s).r - 1.0);
}
/** The two directions along the plane that a surface faces most. */
mat3x2 flatOn(vec3 n) {
  vec3 a = abs(n);
  return a.z >= max(a.x, a.y) ? mat3x2(1, 0, 0, 1, 0, 0) : a.x > a.y ? mat3x2(0, 0, 1, 0, 0, 1) : mat3x2(1, 0, 0, 0, 0, 1);
}`;

/** The light of a clear sky, as clear_sky() in web_pack.py has it: a picture of it would show streaks. `row` is 0 at the horizon and 1 straight up. */
const CLEAR = /* glsl */ `
uniform vec3 clear[18], sun;
vec3 clearSky(vec3 d, float row) {
  float towards = dot(d, sun), glow = pow(1.5776 - 1.52 * towards, -1.5), high = max(row, 0.17);
  vec3 light = vec3(0.0);
  for (int i = 5; i >= 0; i--) light = light * high + clear[i] + clear[i + 6] * towards * towards + clear[i + 12] * glow;
  return light;
}`;
const SKY = CLEAR + /* glsl */ `
uniform sampler2D sky; uniform float skyGain;
vec3 skyIn(vec3 d) {
  float up = asin(clamp(d.z, -1.0, 1.0)) / 1.5707963, row = sign(up) * sqrt(abs(up)); // the picture has most of its rows close to the horizon
  // how much of the sky is seen past the land: 1 where there is nothing else
  vec3 share = lightIn(textureLod(sky, vec2(0.5 + atan(d.x, d.y) / 6.2831853, 0.5 - 0.5 * row), 0.0).rgb * sqrt(skyGain / (1.0 + skyGain)), skyGain);
  share = mix(share, vec3(1.0), smoothstep(0.70, 0.86, min(share.r, min(share.g, share.b)))); // close to the trees, compression leaves bare sky a step or two short of white
  return share * clearSky(d, row);
}`;
/** Roofing of black steel, pressed like pans. What the picture has is the light it scatters, and that is little: what you see is mostly the sky mirrored in its waves, which changes as you move. */
const STEEL = CLEAR + /* glsl */ `
uniform vec3 ridge; // which way the ridges run, and how steep the roofs are
const float WAVE = 0.183, ROW = 0.35, LIP = 0.03; // metres from one wave to the next, and they are counted from the middle of the scene; from one row to the next, and how high its lip is. See pans() in build_scene.py
vec3 steel(vec3 c, vec3 p) {
  vec3 dx = dFdx(p), dy = dFdy(p), side = vec3(ridge.xy, 0.0), across = vec3(ridge.y, -ridge.x, 0.0), face = normalize(cross(dx, dy));
  face *= sign(face.z);
  float wide = length(dx), tall = length(dy), lip = 1.0 - step(0.6, face.z); // how large a spot this is on the roof, and whether it is the lip of a row
  vec3 out_ = normalize(vec3(0.0, 0.0, 1.0) + across * ridge.z * sign(dot(face, across))); // square to the slope, on whichever side of the ridge this is
  float turn = 6.2831853 * dot(p, side) / WAVE, high = 0.5 + 0.5 * cos(turn);
  float steep = -0.036 * 1.7 * pow(max(high, 0.001), 0.7) * 0.5 * sin(turn) * 6.2831853 / WAVE;
  vec3 v = normalize(cameraPosition - p);
  float over = max(dot(out_, v), 0.01), thin = 1.0 - smoothstep(3.0, 9.0, ROW * over / min(wide, tall)); // 1 where a row takes up less than a few pixels, as when you look along the roof
  steep *= (1.0 - lip) * (1.0 - 0.8 * thin) * (1.0 - smoothstep(0.2, 0.55, max(wide, tall) / WAVE)); // too far away to see one wave from the next
  vec3 n = normalize(out_ - side * steep), r = reflect(-v, n);
  float up_ = asin(clamp(r.z, -1.0, 1.0)) / 1.5707963, lit = smoothstep(0.005, 0.012, dot(c, vec3(0.3, 0.6, 0.1)));
  vec3 round_ = clearSky(r, sign(up_) * sqrt(abs(up_))) * smoothstep(-0.05, 0.45, r.z); // low down it mirrors the dark trees
  vec3 dark = c * 0.5;
  c += round_ * (0.032 + 0.28 * pow(1.0 - max(dot(n, v), 0.0), 5.0));
  c = mix(vec3(dot(c, vec3(0.3, 0.6, 0.1))), c, 0.45); // black paint takes on less of the blue than a mirror would
  c += lit * vec3(1.0, 0.94, 0.85) * 0.9 * pow(max(dot(r, sun), 0.0), 90.0);
  float front = LIP * sqrt(1.0 - over * over);
  return mix(c, dark, mix(lip, front / (ROW * over + front), thin)); // rows too thin to tell apart would flicker: there it is as dark as all its lips make it
}`;

/** The air between you and what is far off. */
export const AIR = /* glsl */ `
uniform vec3 air, airlight; // how much of the light is lost per metre, and what comes instead
vec3 hazed(vec3 c, vec3 at) { vec3 left = exp(-length(cameraPosition - at) * air); return c * left + airlight * (1.0 - left); }`;

/** The surface of the sea: ripples, the shore and sky mirrored in them, and what lies below seen through it. */
export const SEA = /* glsl */ `
const vec3 DEEP = vec3(0.002, 0.010, 0.009); // what comes up from where no bottom is seen
uniform sampler2D reflection, depths; uniform mat4 project; uniform float time; uniform vec2 lens; // the nearest and the furthest that is drawn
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
float swell(vec2 p, vec3 k) {
  float h = k.x * noise(p * 0.55 + time * vec2(0.11, 0.07));
  if (k.y > 0.0) h += 0.5 * k.y * noise(p * 1.7 - time * vec2(0.19, 0.24));
  if (k.z > 0.0) h += 0.22 * k.z * noise(p * 4.6 + time * vec2(0.5, -0.33));
  return h;
}
vec2 ripples(vec3 p) {
  float far = length(cameraPosition - p), e = 0.03 + far * 0.004;
  vec3 k = apart(p);
  if (k.x <= 0.0) return vec2(0.0); // most of the sea
  float h = swell(p.xy, k);
  return vec2(swell(p.xy + vec2(e, 0.0), k) - h, swell(p.xy + vec2(0.0, e), k) - h) / e * 0.075 / (1.0 + far * 0.02);
}
/** Where the line of sight to something under water goes through the surface. */
vec3 surfaceAbove(vec3 at) { return at + (cameraPosition - at) * (-at.z / max(0.05, cameraPosition.z - at.z)); }
/** The light left after the way down to a depth and up again. */
vec3 drowned(vec3 c, vec3 at) {
  float up = normalize(cameraPosition - at).z;
  return c * exp(at.z * (1.25 + 1.0 / sqrt(1.0 - (1.0 - up * up) / 1.777)) * vec3(0.46, 0.276, 0.244)) + DEEP * (1.0 - exp(at.z * 0.5));
}
/** How far what is mirrored in a spot lies behind it, as a share of the whole way to the eye: 0 where the water meets the shore, 1 for the sky. A wave moves the mirrored picture by that much less. */
float behind(vec4 q) {
  float z = texture2D(depths, clamp(q.xy / q.w, 0.002, 0.998)).r;
  return z >= 1.0 ? 1.0 : clamp(1.0 - q.w * (lens.y - z * (lens.y - lens.x)) / (lens.x * lens.y), 0.0, 1.0);
}
vec3 mirrored(vec3 below, vec3 p, vec2 tilt) {
  vec3 v = normalize(cameraPosition - p), n = normalize(vec3(-tilt, 1.0));
  float shine = 0.02 + 0.98 * pow(1.0 - max(dot(n, v), 0.0), 5.0);
  vec4 q = project * vec4(p, 1.0);
  float much = behind(q);
  vec2 on = q.xy / q.w - tilt * vec2(0.5, 1.0) * much;
  float blur = (0.004 + 0.030 * (1.0 - dot(apart(p), vec3(0.45, 0.35, 0.2)))) * much, row = noise(p.xy * 0.35 + time * 0.05) - 0.5;
  vec3 sum = vec3(0.0);
  for (int i = 0; i < 5; i++) sum += lightIn(texture2D(reflection, clamp(on - vec2(0.0, max(float(i) + row, 0.0) * blur), 0.002, 0.998)).rgb, 2.0);
  return mix(below, sum / 5.0, shine); // the waves that show from far off are those that lean towards you: they mirror what is higher up, never what is under the horizon
}`;

/** For leaves and blades of grass, whose edges cover only a part of a pixel. How much they cover must not be left in the picture itself, or the page behind it shines through there. */
export const CUT_OUT: Partial<THREE.ShaderMaterialParameters> = {
  alphaToCoverage: true,
  blending: THREE.CustomBlending,
  blendSrc: THREE.OneFactor,
  blendDst: THREE.ZeroFactor,
  blendSrcAlpha: THREE.ZeroFactor,
  blendDstAlpha: THREE.OneFactor,
};

export const PLACE = /* glsl */ `
varying vec3 at;
void main() { vec4 w = modelMatrix * vec4(position, 1.0); at = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }`;

/** For the sky and the sea, which are drawn last: as far off as anything can be, so only where there is nothing else. */
export const BEHIND_ALL = /* glsl */ `
varying vec3 at;
void main() { vec4 w = modelMatrix * vec4(position, 1.0); at = w.xyz; gl_Position = (projectionMatrix * viewMatrix * w).xyww; }`;

export interface Shared {
  /** The finest detail of six kinds of surface, one behind the other. */
  grains: { value: THREE.Texture };
  /** How much each picture's dark parts were lifted when it was packed. */
  gain: Record<string, number>;
  sky: THREE.Texture;
  /** What a clear sky is made of, and where the sun stands. */
  clear: { value: THREE.Vector3[] };
  sun: { value: THREE.Vector3 };
  /** Which way the ridges of the new roofs run, east and north, and how much they fall for every metre out. */
  ridge: { value: THREE.Vector3 };
  /** What the air does to the light, per metre: how much is lost, and what comes instead. */
  air: { value: THREE.Vector3 };
  airlight: { value: THREE.Vector3 };
  /** What the sea mirrors, and how to find a spot in that picture. */
  reflection: { value: THREE.Texture };
  /** How far off everything in that picture is, and the nearest and the furthest that it can hold. */
  depths: { value: THREE.Texture };
  lens: { value: THREE.Vector2 };
  project: { value: THREE.Matrix4 };
  time: { value: number };
}
export const sea = (shared: Shared) => ({ reflection: shared.reflection, depths: shared.depths, lens: shared.lens, project: shared.project, time: shared.time });

export function material(shared: Shared, brightness: Brightness, uniforms: Record<string, THREE.IUniform>, vertexShader: string, fragmentShader: string, more: Partial<THREE.ShaderMaterialParameters> = {}) {
  return new THREE.ShaderMaterial({
    uniforms: { brightness: eye[brightness], gain: { value: 1 }, skyGain: { value: shared.gain.horizon }, clear: shared.clear, sun: shared.sun, mirror: eye.mirror, ...uniforms },
    vertexShader,
    fragmentShader: SHOW + fragmentShader,
    side: THREE.DoubleSide,
    ...more,
  });
}

/** Walls, floors, furniture: a picture with the light in it, and close by the grain of what they are made of. */
export function painted(shared: Shared, name: string, map: THREE.Texture, brightness: Brightness) {
  return material(shared, brightness, { map: { value: map }, gain: { value: shared.gain[name] }, grains: shared.grains, ridge: shared.ridge, ...sea(shared) }, /* glsl */ `
    attribute vec4 grain; // which way it runs, and what kind of surface it is
    varying vec2 on; varying vec3 at; flat varying vec3 along; flat varying int kind;
    void main() { on = uv; along = grain.xyz; kind = int(grain.w + 0.5); vec4 w = modelMatrix * vec4(position, 1.0); at = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }`, SEA + GRAIN + STEEL + /* glsl */ `
    uniform sampler2D map; varying vec2 on; varying vec3 at; flat varying vec3 along; flat varying int kind;
    float closeBy() {
      vec3 dx = dFdx(at), dy = dFdy(at);
      if (kind == 0 || max(length(dx), length(dy)) > 0.025) return 1.0;
      vec3 n = normalize(cross(dx, dy));
      if (kind <= 2) { // wood, bare or painted: the fibres run along the boards
        vec3 u = normalize(cross(n, along)), v = normalize(along);
        return grainAt(4, vec2(dot(at, u), dot(at, v)), vec2(dot(dx, u), dot(dx, v)), vec2(dot(dy, u), dot(dy, v)), kind == 1 ? 1.0 : 0.45);
      }
      mat3x2 m = flatOn(n);
      vec2 p = m * at, px = m * dx, py = m * dy;
      if (kind == 3) return grainAt(3, p, px, py, 0.85);
      if (kind == 4) return grainAt(2, p, px, py, 0.9);
      if (kind == 5) return grainAt(5, p, px, py, 0.7);
      if (kind == 6) return grainAt(3, p * 1.7, px * 1.7, py * 1.7, 0.6);
      return grainAt(3, p, px, py, 0.35);
    }
    void main() {
      vec3 c = lightIn(texture2D(map, on).rgb, gain);
      if (kind == 0 && dot(along, along) > 1.0) c = steel(c, at);
      else c *= closeBy();
      #ifndef DRY
      if (at.z < 0.0) {
        if (mirror > 0.5) discard;
        vec3 p = surfaceAbove(at);
        c = mirrored(drowned(c, at), p, ripples(p));
      }
      #endif
      gl_FragColor = give(c, 1.0);
    }`);
}

/** The ground, seen from above: a fine picture near the cabin and a coarser one further out. The bottom of the sea is part of it. */
export function ground(shared: Shared, near: THREE.Texture, nearWindow: number[], wide: THREE.Texture, wideWindow: number[], rock: number[]) {
  const window = (w: number[]) => new THREE.Vector4(w[0], w[3], 1 / (w[2] - w[0]), 1 / (w[3] - w[1]));
  return material(shared, "outside", { air: shared.air, airlight: shared.airlight, near: { value: near }, wide: { value: wide }, gain: { value: shared.gain["above-near"] }, nearWindow: { value: window(nearWindow) }, wideWindow: { value: window(wideWindow) }, rock: { value: new THREE.Vector3(...(rock as [number, number, number])) }, cover: { value: null }, grains: shared.grains, ...sea(shared) }, /* glsl */ `
    varying vec3 at, facing;
    void main() {
      vec4 w = modelMatrix * vec4(position, 1.0);
      at = w.xyz;
      facing = normal / vec3(modelMatrix[0][0], modelMatrix[1][1], modelMatrix[2][2]); // the points are kept as shares of a box, which is not a cube
      gl_Position = projectionMatrix * viewMatrix * w;
    }`, SEA + AIR + GRAIN + /* glsl */ `
    uniform sampler2D cover; // where there is lawn, heath and crushed stone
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
    float closeBy(vec3 n, float steep, vec3 dx, vec3 dy) {
      if (max(length(dx), length(dy)) > 0.03) return 1.0;
      vec2 a = on(at.xy, nearWindow), b = min(a, 1.0 - a);
      vec3 k = min(b.x, b.y) < 0.0 ? vec3(0.0) : smoothstep(0.12, 0.40, textureLod(cover, a, 0.0).rgb) * (1.0 - steep);
      float bare = max(0.0, 1.0 - k.r - k.g - k.b), sum = 0.0;
      if (k.r > 0.01) sum += k.r * grainAt(0, at.xy, dx.xy, dy.xy, 0.75);
      if (k.g > 0.01) sum += k.g * grainAt(1, at.xy, dx.xy, dy.xy, 0.75);
      if (k.b > 0.01) sum += k.b * grainAt(2, at.xy, dx.xy, dy.xy, 0.85);
      if (bare > 0.01) { mat3x2 m = flatOn(n); sum += bare * grainAt(3, m * at, m * dx, m * dy, 0.85); }
      return sum / max(k.r + k.g + k.b + bare, 0.01);
    }
    void main() {
      vec3 c, n = normalize(facing);
      #ifndef DRY
      if (at.z < 0.0) {
        if (mirror > 0.5) discard;
        vec3 p = surfaceAbove(at);
        vec2 tilt = ripples(p);
        vec2 q = on(at.xy, wideWindow), rim = min(q, 1.0 - q) / wideWindow.zw; // metres to the end of this ground: towards it the bottom fades into the open sea
        c = hazed(mirrored(mix(DEEP, drowned(land(at.xy + tilt * min(-at.z, 2.5) * 0.8), at), smoothstep(2.0, 40.0, min(rim.x, rim.y))), p, tilt), p);
      } else
      #endif
      {
        c = land(at.xy);
        float steep = 1.0 - smoothstep(0.42, 0.66, abs(n.z)), dots = float(textureSize(near, 0).x) * nearWindow.z; // of the picture, in a metre
        vec3 dx = dFdx(at), dy = dFdy(at);
        float coarse = log2(max(1.0, dots * max(length(dx), length(dy))));
        if (steep > 0.0) c = mix(c, upright(n, coarse, log2(dots * 0.47)), steep);
        c *= closeBy(n, steep, dx, dy);
      }
      gl_FragColor = give(c, 1.0);
    }`);
}

/** The clear sky. */
export function heaven(shared: Shared) {
  return material(shared, "outside", {}, /* glsl */ `
    varying vec3 way;
    void main() { way = position; vec4 p = projectionMatrix * mat4(mat3(viewMatrix)) * vec4(position, 1.0); gl_Position = p.xyww; }`, CLEAR + /* glsl */ `
    varying vec3 way;
    void main() { vec3 d = normalize(way); gl_FragColor = give(clearSky(d, sqrt(max(asin(clamp(d.z, -1.0, 1.0)) / 1.5707963, 0.0))), 1.0); }`, { depthWrite: false });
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

/** The mirror in the bathroom. What it shows was seen once from the middle of the room, and is put back onto its walls, floor and ceiling. */
export function lookingGlass(shared: Shared, room: THREE.CubeTexture, axes: { origin: number[]; across: number[]; inland: number[]; floor: number }, low: number[], high: number[], middle: number[]) {
  const three = (v: number[]) => ({ value: new THREE.Vector3(v[0], v[1], v[2]) });
  const two = (v: number[]) => ({ value: new THREE.Vector2(v[0], v[1]) });
  return material(shared, "rooms", { room: { value: room }, low: three(low), high: three(high), middle: three(middle), origin: two(axes.origin), across: two(axes.across), inland: two(axes.inland), ground: { value: axes.floor } }, PANE, /* glsl */ `
    uniform samplerCube room; uniform vec3 low, high, middle; uniform vec2 origin, across, inland; uniform float ground;
    varying vec3 at, facing;
    vec3 own(vec3 v) { return vec3(dot(v.xy, across), dot(v.xy, inland), v.z); } // in the axes of the cabin
    void main() {
      vec3 v = normalize(at - cameraPosition), n = normalize(facing);
      vec3 p = own(at - vec3(origin, ground)), r = own(reflect(v, n));
      vec3 far = max((low - p) / r, (high - p) / r);
      vec3 d = p + r * min(far.x, min(far.y, far.z)) - middle;
      gl_FragColor = give(lightIn(textureCube(room, vec3(across * d.x + inland * d.y, d.z)).rgb, 2.0) * vec3(0.90, 0.93, 0.92), 1.0);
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
    }`, CUT_OUT);
}
