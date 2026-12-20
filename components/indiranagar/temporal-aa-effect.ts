import { CopyMaterial, Pass } from "postprocessing";
import {
  BasicDepthPacking,
  HalfFloatType,
  LinearFilter,
  Matrix4,
  NoBlending,
  ShaderMaterial,
  Uniform,
  Vector2,
  WebGLRenderTarget,
} from "three";
import type {
  Camera,
  DepthPackingStrategies,
  Texture,
  WebGLRenderer,
} from "three";

// Temporal anti-aliasing. The map is full of sub-pixel detail (leaf cards,
// bare branches, rails, window grids, lane dashes) that MSAA cannot resolve:
// each frame samples it at slightly different places while the camera pans,
// so pixels blink on and off. Each frame is blended into a reprojected
// history, so a moving view converges to a supersampled average instead of
// flickering (the motion itself supplies the sub-pixel sample offsets).
//
// Projection jitter is supported but off by default (JITTER_SPREAD = 0).
// Measured on an RTX 3090 it bought nothing while moving, and at rest it made thin
// detail sparkle: a leaf edge or kerb seen only at a few of the 16 offsets
// shifts the whole 3x3 neighbourhood, the variance clip then throws the
// history away, and the pixel spikes once per jitter cycle. Without jitter a
// still frame is exactly the 4x MSAA frame, so standing still is rock steady.
//
// History is reprojected with depth and the previous camera (the world is
// static; vehicles and the player are handled by the neighbourhood clip).
// Colour history outside the current 3×3 neighbourhood's variance box is
// clipped toward the mean, which removes ghosting on disocclusion.

const RESOLVE_VERTEX = `
varying vec2 vUv;
void main() {
  vUv = position.xy * 0.5 + 0.5;
  gl_Position = vec4( position.xy, 1.0, 1.0 );
}
`;

const RESOLVE_FRAGMENT = `
#include <packing>
uniform sampler2D inputBuffer;
uniform sampler2D historyBuffer;
uniform sampler2D depthBuffer;
uniform mat4 reprojection;
uniform vec2 texelSize;
uniform float historyWeight;
uniform float motionWeight;
uniform float clipGamma;
uniform float sharpness;
uniform float hasHistory;
varying vec2 vUv;

float readDepth( const in vec2 uv ) {
  #if DEPTH_PACKING == 3201
    return unpackRGBAToDepth( texture2D( depthBuffer, uv ) );
  #else
    return texture2D( depthBuffer, uv ).r;
  #endif
}

vec3 toYCoCg( const in vec3 c ) {
  return vec3( dot( c, vec3( 0.25, 0.5, 0.25 ) ), dot( c, vec3( 0.5, 0.0, -0.5 ) ), dot( c, vec3( -0.25, 0.5, -0.25 ) ) );
}

vec3 fromYCoCg( const in vec3 c ) {
  return vec3( c.x + c.y - c.z, c.x + c.z, c.x - c.y - c.z );
}

// Five-tap Catmull-Rom (bilinear taps at the weighted centres): keeps the
// history sharp so repeated resampling while panning does not blur the map.
vec4 sampleHistory( const in vec2 uv ) {
  vec2 size = 1.0 / texelSize;
  vec2 samplePos = uv * size;
  vec2 texPos1 = floor( samplePos - 0.5 ) + 0.5;
  vec2 f = samplePos - texPos1;
  vec2 w0 = f * ( -0.5 + f * ( 1.0 - 0.5 * f ) );
  vec2 w1 = 1.0 + f * f * ( -2.5 + 1.5 * f );
  vec2 w2 = f * ( 0.5 + f * ( 2.0 - 1.5 * f ) );
  vec2 w3 = f * f * ( -0.5 + 0.5 * f );
  vec2 w12 = w1 + w2;
  vec2 offset12 = w2 / w12;
  vec2 texPos0 = ( texPos1 - 1.0 ) * texelSize;
  vec2 texPos3 = ( texPos1 + 2.0 ) * texelSize;
  vec2 texPos12 = ( texPos1 + offset12 ) * texelSize;
  vec4 result = texture2D( historyBuffer, vec2( texPos12.x, texPos0.y ) ) * w12.x * w0.y
    + texture2D( historyBuffer, vec2( texPos0.x, texPos12.y ) ) * w0.x * w12.y
    + texture2D( historyBuffer, vec2( texPos12.x, texPos12.y ) ) * w12.x * w12.y
    + texture2D( historyBuffer, vec2( texPos3.x, texPos12.y ) ) * w3.x * w12.y
    + texture2D( historyBuffer, vec2( texPos12.x, texPos3.y ) ) * w12.x * w3.y;
  float weight = w12.x * w0.y + w0.x * w12.y + w12.x * w12.y + w3.x * w12.y + w12.x * w3.y;
  return max( result / weight, vec4( 0.0 ) );
}

// Pull the history toward the neighbourhood mean until it sits in the box.
vec3 clipToBox( const in vec3 history, const in vec3 lo, const in vec3 hi ) {
  vec3 centre = 0.5 * ( hi + lo );
  vec3 extent = 0.5 * ( hi - lo ) + 1e-4;
  vec3 offset = history - centre;
  vec3 unit = abs( offset / extent );
  float largest = max( unit.x, max( unit.y, unit.z ) );
  return largest > 1.0 ? centre + offset / largest : history;
}

void main() {
  vec4 current = texture2D( inputBuffer, vUv );
  vec3 m1 = vec3( 0.0 );
  vec3 m2 = vec3( 0.0 );
  vec3 boxMin = vec3( 1e4 );
  vec3 boxMax = vec3( -1e4 );
  float alphaMin = 1.0;
  float alphaMax = 0.0;
  float closest = 1.0;
  for ( int y = -1; y <= 1; y ++ ) {
    for ( int x = -1; x <= 1; x ++ ) {
      vec2 uv = vUv + vec2( float( x ), float( y ) ) * texelSize;
      vec4 tap = texture2D( inputBuffer, uv );
      vec3 c = toYCoCg( tap.rgb );
      m1 += c;
      m2 += c * c;
      boxMin = min( boxMin, c );
      boxMax = max( boxMax, c );
      alphaMin = min( alphaMin, tap.a );
      alphaMax = max( alphaMax, tap.a );
      closest = min( closest, readDepth( uv ) );
    }
  }
  if ( hasHistory < 0.5 ) {
    gl_FragColor = current;
    return;
  }
  // Nearest depth in the neighbourhood, so silhouettes carry the motion of
  // the foreground object rather than the background behind them.
  vec4 previous = reprojection * vec4( vUv * 2.0 - 1.0, closest * 2.0 - 1.0, 1.0 );
  vec2 previousUv = previous.xy / previous.w * 0.5 + 0.5;
  if ( previous.w <= 0.0 || any( lessThan( previousUv, vec2( 0.0 ) ) ) || any( greaterThan( previousUv, vec2( 1.0 ) ) ) ) {
    gl_FragColor = current;
    return;
  }
  vec3 mean = m1 / 9.0;
  vec3 sigma = sqrt( max( m2 / 9.0 - mean * mean, 0.0 ) );
  vec3 lo = max( boxMin, mean - clipGamma * sigma );
  vec3 hi = min( boxMax, mean + clipGamma * sigma );
  vec4 history = sampleHistory( previousUv );
  vec3 clipped = clipToBox( toYCoCg( history.rgb ), lo, hi );
  // Fast motion trusts the current frame more, so pans stay crisp.
  float pixels = length( ( previousUv - vUv ) / texelSize );
  float weight = mix( historyWeight, motionWeight, smoothstep( 2.0, 24.0, pixels ) );
  // The history is resampled every frame the view moves (and, with jitter,
  // averages a one-pixel box), so the incoming frame is unsharp-masked
  // against its neighbourhood first to keep the crisp look of an MSAA frame.
  vec3 incoming = toYCoCg( current.rgb );
  incoming = clamp( incoming + sharpness * ( incoming - mean ), boxMin, boxMax );
  vec3 color = mix( incoming, clipped, weight );
  float alpha = mix( current.a, clamp( history.a, alphaMin, alphaMax ), weight );
  gl_FragColor = vec4( fromYCoCg( color ), alpha );
}
`;

// Halton (2, 3): an even spread of sub-pixel offsets that never repeats a
// position within the cycle.
const JITTER_SAMPLES = 16;

const halton = (index: number, base: number): number => {
  let fraction = 1;
  let result = 0;
  let i = index;

  while (i > 0) {
    fraction /= base;
    result += fraction * (i % base);
    i = Math.floor(i / base);
  }

  return result;
};

const JITTER: readonly (readonly [number, number])[] = Array.from(
  { length: JITTER_SAMPLES },
  (_, index) =>
    [halton(index + 1, 2) - 0.5, halton(index + 1, 3) - 0.5] as const
);

const HISTORY_WEIGHT = 0.9;
const MOTION_WEIGHT = 0.75;
const CLIP_GAMMA = 1.25;

// Light unsharp mask on the incoming frame: offsets the Catmull-Rom
// resampling blur of the history while panning, without haloing at rest.
const SHARPNESS = 0.3;

// Fraction of a pixel the jitter pattern spans (0 = no jitter; see above).
const JITTER_SPREAD = 0;

const createHistory = () => {
  const target = new WebGLRenderTarget(1, 1, {
    depthBuffer: false,
    magFilter: LinearFilter,
    minFilter: LinearFilter,
    stencilBuffer: false,
    type: HalfFloatType,
  });

  target.texture.name = "TemporalAA.History";

  return target;
};

interface TemporalAAOptions {
  historyWeight?: number;
  motionWeight?: number;
  clipGamma?: number;
  sharpness?: number;
  jitterSpread?: number;
}

export class TemporalAAPass extends Pass {
  private viewCamera: Camera;
  jitterSpread: number;
  private readonly resolveMaterial: ShaderMaterial;
  private readonly copyMaterial = new CopyMaterial();
  private readonly histories = [createHistory(), createHistory()] as const;
  private readIndex = 0;
  private hasHistory = false;
  private frame = 0;
  private jittered = false;
  private readonly unjittered = new Matrix4();
  private readonly unjitteredInverse = new Matrix4();
  private readonly viewProjection = new Matrix4();
  private readonly previousViewProjection = new Matrix4();
  private readonly reprojection = new Matrix4();

  constructor(
    camera: Camera,
    {
      historyWeight = HISTORY_WEIGHT,
      motionWeight = MOTION_WEIGHT,
      clipGamma = CLIP_GAMMA,
      sharpness = SHARPNESS,
      jitterSpread = JITTER_SPREAD,
    }: TemporalAAOptions = {}
  ) {
    super("TemporalAAPass");
    this.viewCamera = camera;
    this.jitterSpread = jitterSpread;
    this.needsDepthTexture = true;
    this.resolveMaterial = new ShaderMaterial({
      blending: NoBlending,
      defines: { DEPTH_PACKING: BasicDepthPacking.toFixed(0) },
      depthTest: false,
      depthWrite: false,
      fragmentShader: RESOLVE_FRAGMENT,
      uniforms: {
        clipGamma: new Uniform(clipGamma),
        depthBuffer: new Uniform<Texture | null>(null),
        hasHistory: new Uniform(0),
        historyBuffer: new Uniform<Texture | null>(null),
        historyWeight: new Uniform(historyWeight),
        inputBuffer: new Uniform<Texture | null>(null),
        motionWeight: new Uniform(motionWeight),
        reprojection: new Uniform(new Matrix4()),
        sharpness: new Uniform(sharpness),
        texelSize: new Uniform(new Vector2(1, 1)),
      },
      vertexShader: RESOLVE_VERTEX,
    });
    this.fullscreenMaterial = this.resolveMaterial;
  }

  override get mainCamera(): Camera {
    return this.viewCamera;
  }

  override set mainCamera(value: Camera) {
    this.viewCamera = value;
    this.hasHistory = false;
  }

  /** Forget the history, e.g. after a cut. */
  reset() {
    this.hasHistory = false;
  }

  /**
   * Before the scene renders: offset the projection by this frame's
   * sub-pixel sample. `width`/`height` are the drawing buffer in pixels.
   */
  jitter(width: number, height: number) {
    const camera = this.viewCamera;

    if (this.jittered) {
      this.restore();
    }

    if (this.jitterSpread <= 0) {
      return;
    }

    this.unjittered.copy(camera.projectionMatrix);
    this.unjitteredInverse.copy(camera.projectionMatrixInverse);
    const [jx, jy] = JITTER[this.frame % JITTER_SAMPLES];
    this.frame += 1;
    const { elements } = camera.projectionMatrix;
    // Column 2 scales with view depth, so this shifts the image by a fixed
    // number of pixels (perspective and orthographic alike, via column 3).
    const perspective = elements[11] === -1;
    const spread = this.jitterSpread * 2;
    elements[perspective ? 8 : 12] += (jx * spread) / width;
    elements[perspective ? 9 : 13] += (jy * spread) / height;
    camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
    this.jittered = true;
  }

  /** After the frame: put the unjittered projection back. */
  restore() {
    if (!this.jittered) {
      return;
    }

    this.viewCamera.projectionMatrix.copy(this.unjittered);
    this.viewCamera.projectionMatrixInverse.copy(this.unjitteredInverse);
    this.jittered = false;
  }

  override setDepthTexture(
    depthTexture: Texture,
    depthPacking: DepthPackingStrategies = BasicDepthPacking
  ) {
    this.resolveMaterial.uniforms.depthBuffer.value = depthTexture;
    this.resolveMaterial.defines.DEPTH_PACKING = depthPacking.toFixed(0);
    this.resolveMaterial.needsUpdate = true;
  }

  override setSize(width: number, height: number) {
    for (const history of this.histories) {
      history.setSize(width, height);
    }

    this.resolveMaterial.uniforms.texelSize.value.set(1 / width, 1 / height);
    this.hasHistory = false;
  }

  override render(
    renderer: WebGLRenderer,
    inputBuffer: WebGLRenderTarget | null,
    outputBuffer: WebGLRenderTarget | null
  ) {
    if (!inputBuffer) {
      return;
    }

    const camera = this.viewCamera;

    const projection = this.jittered
      ? this.unjittered
      : camera.projectionMatrix;

    this.viewProjection.multiplyMatrices(projection, camera.matrixWorldInverse);
    this.reprojection
      .copy(this.viewProjection)
      .invert()
      .premultiply(this.previousViewProjection);

    const read = this.histories[this.readIndex];
    const write = this.histories[1 - this.readIndex];
    const { uniforms } = this.resolveMaterial;
    uniforms.inputBuffer.value = inputBuffer.texture;
    uniforms.historyBuffer.value = read.texture;
    uniforms.reprojection.value.copy(this.reprojection);
    uniforms.hasHistory.value = this.hasHistory ? 1 : 0;
    this.fullscreenMaterial = this.resolveMaterial;
    renderer.setRenderTarget(write);
    renderer.render(this.scene, this.camera);

    this.copyMaterial.inputBuffer = write.texture;
    this.fullscreenMaterial = this.copyMaterial;
    renderer.setRenderTarget(this.renderToScreen ? null : outputBuffer);
    renderer.render(this.scene, this.camera);
    this.fullscreenMaterial = this.resolveMaterial;

    this.previousViewProjection.copy(this.viewProjection);
    this.readIndex = 1 - this.readIndex;
    this.hasHistory = true;
  }

  override dispose() {
    for (const history of this.histories) {
      history.dispose();
    }

    super.dispose();
  }
}
