import { BlendFunction, Effect, EffectAttribute } from "postprocessing";
import { Uniform } from "three";

// Generalised Kuwahara filter with polynomial sector weights (Kyprianidis et
// al., "Anisotropic Kuwahara Filtering with Polynomial Weighting Functions").
// Eight overlapping sectors around each pixel are averaged; sectors whose
// colours vary least win, so flat regions flatten into brush-like patches
// while edges stay put. A fixed 7×7 grid (29 taps inside the disc) is spread over `radius` CSS
// pixels (× pixelScale), so the cost does not grow with the device DPR.
const KUWAHARA_FRAGMENT = `
uniform float radius;
uniform float pixelScale;
uniform float strength;
uniform float hardness;
uniform float sharpness;

const int GRID = 3;
const float ZERO_CROSS = 0.58;
const float ZETA = 0.33;

void mainImage( const in vec4 inputColor, const in vec2 uv, out vec4 outputColor ) {
  if ( strength <= 0.001 ) {
    outputColor = inputColor;
    return;
  }

  vec2 stepUv = texelSize * pixelScale * radius * strength / float( GRID );
  float zeta = ZETA;
  float sinZero = sin( ZERO_CROSS );
  float eta = ( zeta + cos( ZERO_CROSS ) ) / ( sinZero * sinZero );

  vec4 m[ 8 ];
  vec3 s[ 8 ];
  for ( int k = 0; k < 8; k ++ ) {
    m[ k ] = vec4( 0.0 );
    s[ k ] = vec3( 0.0 );
  }

  for ( int y = -GRID; y <= GRID; y ++ ) {
    for ( int x = -GRID; x <= GRID; x ++ ) {
      vec2 v = 0.5 * vec2( float( x ), float( y ) ) / float( GRID );
      if ( dot( v, v ) > 0.25 ) {
        continue;
      }
      vec3 c = clamp( texture2D( inputBuffer, uv + vec2( float( x ), float( y ) ) * stepUv ).rgb, 0.0, 2.0 );

      float w[ 8 ];
      float sum = 0.0;
      float z;
      float vxx = zeta - eta * v.x * v.x;
      float vyy = zeta - eta * v.y * v.y;
      z = max( 0.0, v.y + vxx ); w[ 0 ] = z * z; sum += w[ 0 ];
      z = max( 0.0, -v.x + vyy ); w[ 2 ] = z * z; sum += w[ 2 ];
      z = max( 0.0, -v.y + vxx ); w[ 4 ] = z * z; sum += w[ 4 ];
      z = max( 0.0, v.x + vyy ); w[ 6 ] = z * z; sum += w[ 6 ];
      vec2 r = 0.70710678 * vec2( v.x - v.y, v.x + v.y );
      vxx = zeta - eta * r.x * r.x;
      vyy = zeta - eta * r.y * r.y;
      z = max( 0.0, r.y + vxx ); w[ 1 ] = z * z; sum += w[ 1 ];
      z = max( 0.0, -r.x + vyy ); w[ 3 ] = z * z; sum += w[ 3 ];
      z = max( 0.0, -r.y + vxx ); w[ 5 ] = z * z; sum += w[ 5 ];
      z = max( 0.0, r.x + vyy ); w[ 7 ] = z * z; sum += w[ 7 ];

      float g = exp( -3.125 * dot( v, v ) ) / max( sum, 1e-5 );
      for ( int k = 0; k < 8; k ++ ) {
        float wk = w[ k ] * g;
        m[ k ] += vec4( c * wk, wk );
        s[ k ] += c * c * wk;
      }
    }
  }

  vec4 result = vec4( 0.0 );
  for ( int k = 0; k < 8; k ++ ) {
    if ( m[ k ].w <= 0.0 ) {
      continue;
    }
    vec3 mean = m[ k ].rgb / m[ k ].w;
    vec3 variance = abs( s[ k ] / m[ k ].w - mean * mean );
    float sigma2 = variance.r + variance.g + variance.b;
    float weight = 1.0 / ( 1.0 + pow( hardness * 1000.0 * sigma2, 0.5 * sharpness ) );
    result += vec4( mean * weight, weight );
  }

  vec3 painted = result.w > 0.0 ? result.rgb / result.w : inputColor.rgb;
  outputColor = vec4( mix( inputColor.rgb, painted, min( strength * 1.5, 1.0 ) ), inputColor.a );
}
`;

const DEFAULT_RADIUS = 3;
const DEFAULT_HARDNESS = 8;
const DEFAULT_SHARPNESS = 8;

interface KuwaharaOptions {
  radius?: number;
  hardness?: number;
  sharpness?: number;
}

export class KuwaharaEffect extends Effect {
  constructor({
    radius = DEFAULT_RADIUS,
    hardness = DEFAULT_HARDNESS,
    sharpness = DEFAULT_SHARPNESS,
  }: KuwaharaOptions = {}) {
    super("KuwaharaEffect", KUWAHARA_FRAGMENT, {
      attributes: EffectAttribute.CONVOLUTION,
      blendFunction: BlendFunction.NORMAL,
      uniforms: new Map<string, Uniform>([
        ["radius", new Uniform(radius)],
        ["pixelScale", new Uniform(1)],
        ["strength", new Uniform(1)],
        ["hardness", new Uniform(hardness)],
        ["sharpness", new Uniform(sharpness)],
      ]),
    });
  }

  setStrength(value: number) {
    this.setUniform("strength", value);
  }

  setPixelScale(value: number) {
    this.setUniform("pixelScale", value);
  }

  private setUniform(name: string, value: number) {
    const uniform = this.uniforms.get(name);

    if (uniform) {
      uniform.value = value;
    }
  }
}
