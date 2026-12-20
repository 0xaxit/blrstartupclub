import { BlendFunction, Effect } from "postprocessing";
import { Color, Uniform } from "three";

// Photographic grade for the realistic Map style, applied after tone mapping
// in gamma space. AgX keeps highlights from clipping but leaves the frame
// flat and a little grey; this restores a print-like look: a gentle S-curve,
// vibrance that favours muted colours (brand logos barely move), cool open
// shadows under a warm sun, and a soft pale wash behind the page header.
const GRADE_FRAGMENT = `
uniform float contrast;
uniform float saturation;
uniform vec3 shadowTint;
uniform float shadowTintStrength;
uniform vec3 highlightTint;
uniform float highlightTintStrength;
uniform float blackPoint;
uniform float whiteGain;
uniform vec3 washColor;
uniform float washStrength;

void mainImage( const in vec4 inputColor, const in vec2 uv, out vec4 outputColor ) {
  vec3 c = pow( max( inputColor.rgb, 0.0 ), vec3( 1.0 / 2.2 ) );
  c = whiteGain * max( c - blackPoint, 0.0 ) / ( 1.0 - blackPoint );
  vec3 curved = c * c * ( 3.0 - 2.0 * c );
  c = mix( c, curved, contrast );
  float l = dot( c, vec3( 0.2126, 0.7152, 0.0722 ) );
  float shadowWeight = 1.0 - smoothstep( 0.05, 0.5, l );
  float highlightWeight = smoothstep( 0.5, 1.0, l );
  c *= mix( vec3( 1.0 ), shadowTint, shadowTintStrength * shadowWeight );
  c *= mix( vec3( 1.0 ), highlightTint, highlightTintStrength * highlightWeight );
  float graded = dot( c, vec3( 0.2126, 0.7152, 0.0722 ) );
  float chroma = max( c.r, max( c.g, c.b ) ) - min( c.r, min( c.g, c.b ) );
  c = mix( vec3( graded ), c, 1.0 + ( saturation - 1.0 ) * ( 1.0 - chroma ) );
  vec2 corner = ( uv - vec2( 0.0, 1.0 ) ) * vec2( aspect / 0.62, 1.0 / 0.4 );
  c = mix( c, washColor, washStrength * exp( -dot( corner, corner ) ) );
  outputColor = vec4( pow( clamp( c, 0.0, 1.0 ), vec3( 2.2 ) ), inputColor.a );
}
`;

export interface RealisticGradeOptions {
  contrast?: number;
  saturation?: number;
  shadowTint?: string;
  shadowTintStrength?: number;
  highlightTint?: string;
  highlightTintStrength?: number;
  blackPoint?: number;
  /** Gain after the black point: pushes the brightest roofs toward white. */
  whiteGain?: number;
  washColor?: string;
  washStrength?: number;
}

const DEFAULTS: Required<RealisticGradeOptions> = {
  blackPoint: 0.05,
  contrast: 0.55,
  highlightTint: "#fff0dc",
  highlightTintStrength: 0.25,
  saturation: 1.22,
  shadowTint: "#c4dfe8",
  shadowTintStrength: 0.4,
  washColor: "#eef1f2",
  washStrength: 0.14,
  whiteGain: 1.02,
};

// Grade colours are display (sRGB) values used directly in gamma space.
const displayColor = (hex: string) => {
  const color = new Color();
  color.setStyle(hex, "srgb-linear");

  return color;
};

export class RealisticGradeEffect extends Effect {
  constructor(options: RealisticGradeOptions = {}) {
    const o = { ...DEFAULTS, ...options };
    super("RealisticGradeEffect", GRADE_FRAGMENT, {
      blendFunction: BlendFunction.NORMAL,
      uniforms: new Map<string, Uniform>([
        ["contrast", new Uniform(o.contrast)],
        ["saturation", new Uniform(o.saturation)],
        ["shadowTint", new Uniform(displayColor(o.shadowTint))],
        ["shadowTintStrength", new Uniform(o.shadowTintStrength)],
        ["highlightTint", new Uniform(displayColor(o.highlightTint))],
        ["highlightTintStrength", new Uniform(o.highlightTintStrength)],
        ["blackPoint", new Uniform(o.blackPoint)],
        ["whiteGain", new Uniform(o.whiteGain)],
        ["washColor", new Uniform(displayColor(o.washColor))],
        ["washStrength", new Uniform(o.washStrength)],
      ]),
    });
  }
}
