"use client";

import { useFrame, useThree } from "@react-three/fiber";
import {
  EffectComposer,
  N8AO,
  TiltShift2,
  ToneMapping,
  Vignette,
} from "@react-three/postprocessing";
import { ToneMappingMode } from "postprocessing";
import type { Effect } from "postprocessing";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { ComponentRef } from "react";
import { MathUtils, Vector2 } from "three";

import { GhibliGradeEffect } from "./ghibli-grade-effect";
import type { QualityProfile } from "./graphics/graphics-settings";
import { InkEdgeEffect } from "./ink-edge-effect";
import { KuwaharaEffect } from "./kuwahara-effect";
import type { ManifestBounds } from "./manifest";
import { ResolveEffect } from "./resolve-effect";
import type { ResolveTone } from "./resolve-effect";
import {
  overviewDistance,
  useAspect,
  useCameraControls,
  useViewFocus,
} from "./scene-view";
import { TemporalAAPass } from "./temporal-aa-effect";

// Mild miniature look: tilt-shift blur fades in as the camera reaches the
// overview and is gone by the time you are near street level.
const TILT_BLUR = 0.12;
const TILT_TAPER = 0.6;
const TILT_START_FRACTION = 0.5;
const TILT_FULL_FRACTION = 0.9;
/** TiltShift2's default tap count. */
const TILT_SAMPLES = 10;
const TILT_IDLE_BLUR = 1e-4;
// Taps while the blur is idle. Not 1 (or 2): TiltShift2 weights its taps by
// a per-pixel random offset, and with fewer than three the weights can sum
// to zero, which turns random pixels into NaN / white specks. Three taps
// always have a positive weight sum, and at zero radius they all read the
// same pixel, so the output is exact.
const TILT_IDLE_SAMPLES = 3;
const VIGNETTE_OFFSET = 0.35;
const VIGNETTE_DARKNESS = 0.4;
const AO_RADIUS = 2.5;
const AO_DISTANCE_FALLOFF = 1;
const AO_INTENSITY = 1.6;
// In the Ghibli style AO is only a faint cool contact tint.
const GHIBLI_AO_INTENSITY = 0.8;
const GHIBLI_AO_COLOR = "#2a2d5c";

// Painterly (Kuwahara) filter: full strength from mid-zoom out, gone by the
// time a landmark fills the screen so its signage stays crisp.
const PAINTERLY_RADIUS = 4;
const PAINTERLY_START_FRACTION = 0.18;
const PAINTERLY_FULL_FRACTION = 0.55;
// Ink lines do the opposite: present up close, gone before the overview.
const INK_FULL_FRACTION = 0.08;
const INK_END_FRACTION = 0.25;
// At eye level ink fades out with distance (metres from the eye), so dense
// far facades do not shimmer while walking.
const INK_EXPLORE_FADE_NEAR = 25;
const INK_EXPLORE_FADE_FAR = 70;

// Temporal anti-aliasing (reprojected history; see temporal-aa-effect.ts,
// whose jitter is off by default). When jitter is on, the projection is
// offset by a sub-pixel amount
// after every other frame callback (camera rigs, fog, near/far) has run and
// before the composer renders (priority 1), then restored once the frame is
// out, so pointer picking, pins and the next frame see the true camera.
const TAA_JITTER_PRIORITY = 0.5;
const TAA_RESTORE_PRIORITY = 2;

// Resolution scaling lives in the graphics governor, which only lowers the
// pixel ratio when frames are GPU bound and raises it again when there is
// headroom (see graphics/graphics-governor.tsx).

// Our custom effects are constructed here and mounted as <primitive>s rather
// than through @react-three/postprocessing's wrapEffect. wrapEffect registers
// each class with r3f under "@react-three/postprocessing/<class name>-<n>",
// with a counter separate from the one the library's own effects use; in a
// minified build class names shrink to a letter or two, so a custom effect
// and a built-in one (e.g. TiltShift2) can land on the same key and r3f then
// constructs the wrong class. A primitive never touches that registry.
// None of these effects own GPU resources (EffectPass owns the material), so
// reusing an instance across a StrictMode remount is safe.
const useOwnedEffect = <T extends Effect>(create: () => T): T => {
  const [effect] = useState(create);
  useEffect(() => () => effect.dispose(), [effect]);
  return effect;
};

const createKuwahara = () => new KuwaharaEffect({ radius: PAINTERLY_RADIUS });
const createInkEdges = () => new InkEdgeEffect();
const createGhibliGrade = () => new GhibliGradeEffect();

const MiniatureTiltShift = ({ bounds }: { bounds: ManifestBounds }) => {
  const controls = useCameraControls();
  const aspect = useAspect();
  const effectRef = useRef<ComponentRef<typeof TiltShift2>>(null);
  const overview = overviewDistance(bounds, aspect);

  useFrame(() => {
    const effect = effectRef.current;
    if (!(controls && effect)) {
      return;
    }
    effect.blur =
      TILT_BLUR *
      MathUtils.smoothstep(
        controls.distance,
        overview * TILT_START_FRACTION,
        overview * TILT_FULL_FRACTION
      );
    // Below the overview the blur is zero, so a few taps give the same pixel.
    effect.samples =
      effect.blur > TILT_IDLE_BLUR ? TILT_SAMPLES : TILT_IDLE_SAMPLES;
  });

  return (
    <TiltShift2
      blur={TILT_BLUR}
      end={[1, 0.5]}
      ref={effectRef}
      start={[0, 0.5]}
      taper={TILT_TAPER}
    />
  );
};

const PainterlyFilter = ({ bounds }: { bounds: ManifestBounds }) => {
  const controls = useCameraControls();
  const aspect = useAspect();
  const effect = useOwnedEffect(createKuwahara);
  const overview = overviewDistance(bounds, aspect);

  useFrame(({ gl }) => {
    if (!controls) {
      return;
    }
    effect.setPixelScale(gl.getPixelRatio());
    effect.setStrength(
      MathUtils.smoothstep(
        controls.distance,
        overview * PAINTERLY_START_FRACTION,
        overview * PAINTERLY_FULL_FRACTION
      )
    );
  });

  return <primitive dispose={null} object={effect} />;
};

const InkLines = ({ bounds }: { bounds: ManifestBounds }) => {
  const viewFocus = useViewFocus();
  const aspect = useAspect();
  const effect = useOwnedEffect(createInkEdges);
  const overview = overviewDistance(bounds, aspect);

  useFrame(({ gl, camera }) => {
    const focus = viewFocus(camera);
    if (!focus) {
      return;
    }
    effect.setPixelScale(gl.getPixelRatio());
    if (focus.explore) {
      effect.setDistanceFade(INK_EXPLORE_FADE_NEAR, INK_EXPLORE_FADE_FAR);
    } else {
      effect.setDistanceFade();
    }
    effect.setStrength(
      1 -
        MathUtils.smoothstep(
          focus.distance,
          overview * INK_FULL_FRACTION,
          overview * INK_END_FRACTION
        )
    );
  });

  return <primitive dispose={null} object={effect} />;
};

const GhibliGrade = () => {
  const effect = useOwnedEffect(createGhibliGrade);
  return <primitive dispose={null} object={effect} />;
};

const TemporalStability = () => {
  const camera = useThree(({ camera: current }) => current);
  const [pass, setPass] = useState<TemporalAAPass | null>(null);
  const [bufferSize] = useState(() => new Vector2());

  useEffect(() => {
    const created = new TemporalAAPass(camera);
    setPass(created);
    return () => {
      created.restore();
      created.dispose();
    };
  }, [camera]);

  useFrame(({ gl }) => {
    if (pass) {
      gl.getDrawingBufferSize(bufferSize);
      pass.jitter(bufferSize.x, bufferSize.y);
    }
  }, TAA_JITTER_PRIORITY);
  useFrame(() => pass?.restore(), TAA_RESTORE_PRIORITY);

  return pass ? <primitive object={pass} /> : null;
};

/**
 * Ambient occlusion with N8AO's transparency mode off. Left on (N8AO turns it
 * on by itself whenever any material in the scene is transparent, and then
 * re-checks with a full scene traversal every frame) it re-renders the whole
 * scene twice more per frame to separate transparent surfaces; the map's
 * only transparent materials are foliage cards, water and pins, where a
 * missing contact shadow is invisible.
 */
const AmbientOcclusion = ({
  color,
  halfRes,
  intensity,
  quality,
}: {
  color?: string;
  halfRes: boolean;
  intensity: number;
  quality: NonNullable<QualityProfile["ao"]>;
}) => {
  const ref = useRef<ComponentRef<typeof N8AO>>(null);
  // Every render: the pass is rebuilt when the camera changes. Setting the
  // same values again is a no-op inside N8AO's configuration proxy.
  useLayoutEffect(() => {
    const pass = ref.current;
    if (!pass) {
      return;
    }
    // Not in N8AO's typings: stops the per-frame scene traversal that would
    // switch transparency mode back on.
    Object.assign(pass, { autoDetectTransparency: false });
    pass.configuration.transparencyAware = false;
  });
  return (
    <N8AO
      aoRadius={AO_RADIUS}
      color={color}
      depthAwareUpsampling
      distanceFalloff={AO_DISTANCE_FALLOFF}
      halfRes={halfRes}
      intensity={intensity}
      quality={quality}
      ref={ref}
    />
  );
};

const FinalResolve = ({
  sharpen,
  tone,
}: {
  sharpen: number;
  tone: ResolveTone;
}) => {
  const [effect] = useState(() => new ResolveEffect({ sharpen, tone }));
  useEffect(() => () => effect.dispose(), [effect]);
  useEffect(() => effect.setSharpen(sharpen), [effect, sharpen]);
  return <primitive dispose={null} object={effect} />;
};

/**
 * Tone mapping for the frame. With MSAA (High, Ultra) it is the stock
 * ToneMappingEffect; without (Low, Medium) the resolve effect tone maps with
 * the same curve and anti-aliases and sharpens in the same pass.
 */
const ToneResolve = ({
  profile,
  tone,
}: {
  profile: QualityProfile;
  tone: ResolveTone;
}) =>
  profile.msaa > 0 ? (
    <ToneMapping
      mode={tone === "agx" ? ToneMappingMode.AGX : ToneMappingMode.NEUTRAL}
    />
  ) : (
    <FinalResolve sharpen={profile.sharpen} tone={tone} />
  );

// Every preset runs the composer, so tone mapping and the grade are the same
// on Low as on Ultra; the cheap presets swap MSAA for the one-pass resolve.
// The HDR scene buffer stays half-float: tone mapping needs the values above
// 1, and an 8-bit target would clip the sunlit highlights first.
export const RealisticEffects = ({
  bounds,
  explore,
  profile,
}: {
  bounds: ManifestBounds;
  explore: boolean;
  profile: QualityProfile;
}) => (
  <EffectComposer multisampling={profile.msaa}>
    {profile.ao ? (
      <AmbientOcclusion
        halfRes={profile.aoHalfRes}
        intensity={AO_INTENSITY}
        quality={profile.ao}
      />
    ) : null}
    {explore || !profile.tiltShift ? null : (
      <MiniatureTiltShift bounds={bounds} />
    )}
    <ToneResolve profile={profile} tone="agx" />
    {profile.temporal ? <TemporalStability /> : null}
    {profile.vignette ? (
      <Vignette darkness={VIGNETTE_DARKNESS} offset={VIGNETTE_OFFSET} />
    ) : null}
  </EffectComposer>
);

// Kuwahara runs first on the linear HDR frame (it samples its input buffer,
// so it needs its own pass), then the tilt-shift, then a neutral tone curve
// that keeps hues intact and the Ghibli grade in display space.
// At eye level (Explore) the Kuwahara and tilt-shift passes are dropped
// entirely: signage must stay readable and the frame budget goes to 60 fps.
// On Low this is a single pass after the scene: resolve, grade, vignette.
export const GhibliEffects = ({
  bounds,
  painterly,
  explore,
  profile,
}: {
  bounds: ManifestBounds;
  painterly: boolean;
  explore: boolean;
  profile: QualityProfile;
}) => (
  <EffectComposer multisampling={profile.msaa}>
    {profile.ao ? (
      <AmbientOcclusion
        color={GHIBLI_AO_COLOR}
        halfRes={profile.aoHalfRes}
        intensity={GHIBLI_AO_INTENSITY}
        quality={profile.ao}
      />
    ) : null}
    {painterly && profile.painterly && !explore ? (
      <PainterlyFilter bounds={bounds} />
    ) : null}
    {explore || !profile.tiltShift ? null : (
      <MiniatureTiltShift bounds={bounds} />
    )}
    <ToneResolve profile={profile} tone="neutral" />
    <GhibliGrade />
    {profile.ink ? <InkLines bounds={bounds} /> : null}
    {profile.temporal ? <TemporalStability /> : null}
    {profile.vignette ? (
      <Vignette darkness={VIGNETTE_DARKNESS * 0.6} offset={VIGNETTE_OFFSET} />
    ) : null}
  </EffectComposer>
);
