import { BlendFunction, Effect, EffectAttribute } from "postprocessing";
import { Uniform } from "three";

// The cheap presets' whole post chain starts here: one convolution effect that
// tone maps the linear HDR frame with the same three.js curve the High/Ultra
// ToneMappingEffect uses (so every preset shares one look), anti-aliases it
// with FXAA on the tone-mapped luma, and lightly sharpens flat areas to win
// back the texture detail a sub-native render loses. The grade, ink and
// vignette effects that follow merge into the same EffectPass, so Low costs
// a single full-screen pass after the scene.
//
// FXAA is the classic console variant (Lottes, FXAA 3.11 PC/console path):
// four half-texel bilinear corner taps give the local luma range and edge
// direction; pixels under the contrast threshold exit early, edge pixels take
// two or four more taps along the edge. Nine taps at most, each tone mapped
// first so the edge test sees display contrast, not HDR contrast.
const RESOLVE_FRAGMENT = `
#include <tonemapping_pars_fragment>
uniform float sharpenAmount;
uniform float resolveExposure;

#define FXAA_EDGE_THRESHOLD 0.125
#define FXAA_EDGE_THRESHOLD_MIN 0.0312
#define FXAA_REDUCE_MIN ( 1.0 / 128.0 )
#define FXAA_REDUCE_MUL ( 1.0 / 8.0 )
#define FXAA_SPAN_MAX 8.0

vec3 resolveTone( const in vec3 c ) {
  return RESOLVE_TONE( max( c * resolveExposure, 0.0 ) );
}

vec3 resolveTap( const in vec2 uv ) {
  return resolveTone( texture2D( inputBuffer, uv ).rgb );
}

float resolveLuma( const in vec3 c ) {
  return sqrt( dot( c, vec3( 0.299, 0.587, 0.114 ) ) );
}

void mainImage( const in vec4 inputColor, const in vec2 uv, out vec4 outputColor ) {
  vec3 rgbM = resolveTone( inputColor.rgb );
  vec2 h = 0.5 * texelSize;
  vec3 rgbNW = resolveTap( uv + vec2( -h.x, h.y ) );
  vec3 rgbNE = resolveTap( uv + h );
  vec3 rgbSW = resolveTap( uv - h );
  vec3 rgbSE = resolveTap( uv + vec2( h.x, -h.y ) );
  float lumaM = resolveLuma( rgbM );
  float lumaNW = resolveLuma( rgbNW );
  float lumaNE = resolveLuma( rgbNE );
  float lumaSW = resolveLuma( rgbSW );
  float lumaSE = resolveLuma( rgbSE );
  float lumaMin = min( lumaM, min( min( lumaNW, lumaNE ), min( lumaSW, lumaSE ) ) );
  float lumaMax = max( lumaM, max( max( lumaNW, lumaNE ), max( lumaSW, lumaSE ) ) );
  float range = lumaMax - lumaMin;

#ifdef RESOLVE_SHARPEN_ONLY
  // MSAA already anti-aliased the frame: sharpen everywhere, backing off as
  // local contrast rises (CAS-style) so hard edges never ring or halo.
  vec3 tentAll = 0.25 * ( rgbNW + rgbNE + rgbSW + rgbSE );
  float adaptAll = 1.0 - smoothstep( 0.04, 0.32, range );
  vec3 sharpAll = rgbM + sharpenAmount * ( 0.35 + 0.65 * adaptAll ) * ( rgbM - tentAll );
  outputColor = vec4( clamp( sharpAll, 0.0, 1.0 ), inputColor.a );
  return;
#endif

  if ( range < max( FXAA_EDGE_THRESHOLD_MIN, lumaMax * FXAA_EDGE_THRESHOLD ) ) {
    // Flat area: the four corner taps average to a 3x3 tent, so M - tent is
    // an unsharp mask. It fades out as local contrast rises (CAS-style), so
    // it lifts texture without ringing on edges.
    vec3 tent = 0.25 * ( rgbNW + rgbNE + rgbSW + rgbSE );
    float adapt = 1.0 - range / max( FXAA_EDGE_THRESHOLD_MIN, lumaMax * FXAA_EDGE_THRESHOLD );
    vec3 sharp = rgbM + sharpenAmount * adapt * ( rgbM - tent );
    outputColor = vec4( clamp( sharp, 0.0, 1.0 ), inputColor.a );
    return;
  }

  vec2 dir = vec2(
    -( ( lumaNW + lumaNE ) - ( lumaSW + lumaSE ) ),
    ( lumaNW + lumaSW ) - ( lumaNE + lumaSE )
  );
  float dirReduce = max( ( lumaNW + lumaNE + lumaSW + lumaSE ) * ( 0.25 * FXAA_REDUCE_MUL ), FXAA_REDUCE_MIN );
  float rcpDirMin = 1.0 / ( min( abs( dir.x ), abs( dir.y ) ) + dirReduce );
  dir = clamp( dir * rcpDirMin, -FXAA_SPAN_MAX, FXAA_SPAN_MAX ) * texelSize;

  vec3 rgbA = 0.5 * ( resolveTap( uv + dir * ( 1.0 / 3.0 - 0.5 ) ) + resolveTap( uv + dir * ( 2.0 / 3.0 - 0.5 ) ) );
  vec3 rgbB = rgbA * 0.5 + 0.25 * ( resolveTap( uv - dir * 0.5 ) + resolveTap( uv + dir * 0.5 ) );
  float lumaB = resolveLuma( rgbB );
  vec3 resolved = ( lumaB < lumaMin || lumaB > lumaMax ) ? rgbA : rgbB;
  outputColor = vec4( resolved, inputColor.a );
}
`;

/** Tone curves the resolve can apply, named after three.js's. */
export type ResolveTone = "agx" | "neutral";

const TONE_FUNCTIONS: Record<ResolveTone, string> = {
  agx: "AgXToneMapping(texel)",
  neutral: "NeutralToneMapping(texel)",
};

interface ResolveOptions {
  tone?: ResolveTone;
  /** Unsharp amount on flat areas, 0 (off) to about 0.5. */
  sharpen?: number;
  /**
   * False when the frame is already multisampled: skip FXAA and sharpen the
   * whole frame (edge-aware) instead of only its flat areas.
   */
  fxaa?: boolean;
  /** Linear exposure applied before the tone curve. */
  exposure?: number;
}

export class ResolveEffect extends Effect {
  constructor({
    tone = "neutral",
    sharpen = 0,
    fxaa = true,
    exposure = 1,
  }: ResolveOptions = {}) {
    const defines = new Map([["RESOLVE_TONE(texel)", TONE_FUNCTIONS[tone]]]);

    if (!fxaa) {
      defines.set("RESOLVE_SHARPEN_ONLY", "");
    }

    super("ResolveEffect", RESOLVE_FRAGMENT, {
      attributes: EffectAttribute.CONVOLUTION,
      blendFunction: BlendFunction.SRC,
      defines,
      uniforms: new Map<string, Uniform>([
        ["sharpenAmount", new Uniform(sharpen)],
        ["resolveExposure", new Uniform(exposure)],
      ]),
    });
  }

  setExposure(value: number) {
    const uniform = this.uniforms.get("resolveExposure");

    if (uniform) {
      uniform.value = value;
    }
  }

  setSharpen(value: number) {
    const uniform = this.uniforms.get("sharpenAmount");

    if (uniform) {
      uniform.value = value;
    }
  }
}
