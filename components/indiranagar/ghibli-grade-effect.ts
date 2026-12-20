import { BlendFunction, Effect } from "postprocessing";
import { Color, Uniform } from "three";

// Ghibli colour grade, applied after tone mapping in gamma space: shadows
// lift toward blue-violet, highlights warm toward cream, and colour gets a
// gentle vibrance boost so the palette reads luminous rather than muddy.
const GRADE_FRAGMENT = `
uniform vec3 shadowTint;
uniform vec3 highlightTint;
uniform float shadowLift;
uniform float highlightWarmth;
uniform float saturation;
uniform vec3 washColor;
uniform float washStrength;

void mainImage( const in vec4 inputColor, const in vec2 uv, out vec4 outputColor ) {
  vec3 c = pow( max( inputColor.rgb, 0.0 ), vec3( 1.0 / 2.2 ) );
  float l = dot( c, vec3( 0.2126, 0.7152, 0.0722 ) );
  float shadowWeight = 1.0 - smoothstep( 0.0, 0.55, l );
  float highlightWeight = smoothstep( 0.45, 1.0, l );
  c = mix( c, shadowTint, shadowLift * shadowWeight );
  c *= mix( vec3( 1.0 ), highlightTint, highlightWarmth * highlightWeight );
  // Vibrance rather than flat saturation: muted colours gain the most, while
  // already-vivid brand colours and yellow tanks barely move.
  float graded = dot( c, vec3( 0.2126, 0.7152, 0.0722 ) );
  float chroma = max( c.r, max( c.g, c.b ) ) - min( c.r, min( c.g, c.b ) );
  c = mix( vec3( graded ), c, 1.0 + ( saturation - 1.0 ) * ( 1.0 - chroma ) );
  // A soft pale wash in the top-left corner keeps the page header legible
  // over sky and street alike.
  vec2 corner = ( uv - vec2( 0.0, 1.0 ) ) * vec2( aspect / 0.62, 1.0 / 0.4 );
  c = mix( c, washColor, washStrength * exp( -dot( corner, corner ) ) );
  outputColor = vec4( pow( clamp( c, 0.0, 1.0 ), vec3( 2.2 ) ), inputColor.a );
}
`;

const DEFAULT_SHADOW_TINT = "#4a5088";
const DEFAULT_HIGHLIGHT_TINT = "#fff4e6";
const DEFAULT_SHADOW_LIFT = 0.16;
const DEFAULT_HIGHLIGHT_WARMTH = 1;
const DEFAULT_SATURATION = 1.18;
const DEFAULT_WASH_COLOR = "#f2f3ee";
const DEFAULT_WASH_STRENGTH = 0.5;

interface GradeOptions {
  shadowTint?: string;
  highlightTint?: string;
  shadowLift?: number;
  highlightWarmth?: number;
  saturation?: number;
  washColor?: string;
  washStrength?: number;
}

// Grade colours are authored as display (sRGB) values; the shader works in
// gamma space, so they are passed through without linear conversion.
const displayColor = (hex: string) => {
  const color = new Color();
  color.setStyle(hex, "srgb-linear");

  return color;
};

export class GhibliGradeEffect extends Effect {
  constructor({
    shadowTint = DEFAULT_SHADOW_TINT,
    highlightTint = DEFAULT_HIGHLIGHT_TINT,
    shadowLift = DEFAULT_SHADOW_LIFT,
    highlightWarmth = DEFAULT_HIGHLIGHT_WARMTH,
    saturation = DEFAULT_SATURATION,
    washColor = DEFAULT_WASH_COLOR,
    washStrength = DEFAULT_WASH_STRENGTH,
  }: GradeOptions = {}) {
    super("GhibliGradeEffect", GRADE_FRAGMENT, {
      blendFunction: BlendFunction.NORMAL,
      uniforms: new Map<string, Uniform>([
        ["shadowTint", new Uniform(displayColor(shadowTint))],
        ["highlightTint", new Uniform(displayColor(highlightTint))],
        ["shadowLift", new Uniform(shadowLift)],
        ["highlightWarmth", new Uniform(highlightWarmth)],
        ["saturation", new Uniform(saturation)],
        ["washColor", new Uniform(displayColor(washColor))],
        ["washStrength", new Uniform(washStrength)],
      ]),
    });
  }
}
