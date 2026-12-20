import { BlendFunction, Effect, EffectAttribute } from "postprocessing";
import { Color, Uniform } from "three";

// Faint ink lines from depth discontinuities: a relative Laplacian of view
// depth picks out silhouettes and outer corners without tracing flat surfaces. The
// line is a warm sepia multiply, never black, and only fades in up close.
// Depth is point-sampled and not antialiased, so a raw edge mask is a hard
// one-pixel stair-step that crawls and pops under any camera motion. The mask
// is tent-filtered over the pixel and its four neighbours (13 shared taps),
// which gives the line soft shoulders that slide instead of flickering. The
// weights sum past one, so a pixel on a line (two of its neighbours are on
// it too) keeps nearly full ink.
// Only the positive Laplacian inks (the pixel is nearer than its neighbours,
// i.e. the silhouette of the front object). The negative side is the
// background just behind that silhouette: inking it too doubled every line
// into a two-sided halo, and on thin geometry (spokes, rails, branches) the
// halo was what popped on and off as the camera moved.
// At eye level the ink also fades out with view distance: far facades pack
// window grids, rails and branches into a few pixels, and their lines would
// alias into shimmer while walking. Near silhouettes keep the full line.
const INK_FRAGMENT = `
uniform float strength;
uniform float texelStep;
uniform float threshold;
uniform vec3 inkColor;
uniform float fadeNear;
uniform float fadeFar;

float viewDistance( const in vec2 uv ) {
  return -getViewZ( readDepth( uv ) );
}

float edgeAt( const in float c, const in float l, const in float r, const in float d, const in float u ) {
  float laplacian = l + r + d + u - 4.0 * c;
  return smoothstep( threshold, threshold * 3.0, max( laplacian, 0.0 ) / max( c, 1e-3 ) );
}

void mainImage( const in vec4 inputColor, const in vec2 uv, const in float depth, out vec4 outputColor ) {
  if ( strength <= 0.001 || depth >= 0.9999 ) {
    outputColor = inputColor;
    return;
  }
  vec2 x = vec2( texelSize.x * texelStep, 0.0 );
  vec2 y = vec2( 0.0, texelSize.y * texelStep );
  float c = -getViewZ( depth );
  float l = viewDistance( uv - x );
  float r = viewDistance( uv + x );
  float d = viewDistance( uv - y );
  float u = viewDistance( uv + y );
  float lu = viewDistance( uv - x + y );
  float ru = viewDistance( uv + x + y );
  float ld = viewDistance( uv - x - y );
  float rd = viewDistance( uv + x - y );
  float edge = 0.6 * edgeAt( c, l, r, d, u ) + 0.15 * (
    edgeAt( l, viewDistance( uv - 2.0 * x ), c, ld, lu )
    + edgeAt( r, c, viewDistance( uv + 2.0 * x ), rd, ru )
    + edgeAt( d, ld, rd, viewDistance( uv - 2.0 * y ), c )
    + edgeAt( u, lu, ru, c, viewDistance( uv + 2.0 * y ) )
  );
  edge = min( edge, 1.0 ) * ( 1.0 - smoothstep( fadeNear, fadeFar, c ) );
  vec3 inked = inputColor.rgb * inkColor;
  outputColor = vec4( mix( inputColor.rgb, inked, edge * strength ), inputColor.a );
}
`;

const DEFAULT_INK_COLOR = "#6b4a36";
const DEFAULT_INK_THRESHOLD = 0.012;
const DEFAULT_INK_OPACITY = 0.7;

// Tap spacing in CSS pixels.
const INK_WIDTH = 1;

// No distance fade by default: the map view fades ink by zoom instead.
const NO_FADE_NEAR = 1e8;
const NO_FADE_FAR = 2e8;

interface InkOptions {
  inkColor?: string;
  threshold?: number;
}

export class InkEdgeEffect extends Effect {
  private readonly opacityScale = DEFAULT_INK_OPACITY;

  constructor({
    inkColor = DEFAULT_INK_COLOR,
    threshold = DEFAULT_INK_THRESHOLD,
  }: InkOptions = {}) {
    super("InkEdgeEffect", INK_FRAGMENT, {
      attributes: EffectAttribute.DEPTH,
      blendFunction: BlendFunction.NORMAL,
      uniforms: new Map<string, Uniform>([
        ["strength", new Uniform(0)],
        ["texelStep", new Uniform(1)],
        ["threshold", new Uniform(threshold)],
        ["inkColor", new Uniform(new Color(inkColor))],
        ["fadeNear", new Uniform(NO_FADE_NEAR)],
        ["fadeFar", new Uniform(NO_FADE_FAR)],
      ]),
    });
  }

  setStrength(value: number) {
    const uniform = this.uniforms.get("strength");

    if (uniform) {
      uniform.value = value * this.opacityScale;
    }
  }

  /** Ink fades from full at `near` to none at `far` metres from the eye. */
  setDistanceFade(near = NO_FADE_NEAR, far = NO_FADE_FAR) {
    const nearUniform = this.uniforms.get("fadeNear");
    const farUniform = this.uniforms.get("fadeFar");

    if (nearUniform && farUniform) {
      nearUniform.value = near;
      farUniform.value = far;
    }
  }

  /** Line width follows the pixel ratio, snapped to whole depth texels. */
  setPixelScale(value: number) {
    const uniform = this.uniforms.get("texelStep");

    if (uniform) {
      uniform.value = Math.max(1, Math.round(value * INK_WIDTH));
    }
  }
}
