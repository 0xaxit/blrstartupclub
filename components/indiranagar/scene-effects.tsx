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
import {
  AgXToneMapping,
  MathUtils,
  NeutralToneMapping,
  NoToneMapping,
  Vector2,
} from "three";

import { GhibliGradeEffect } from "./ghibli-grade-effect";
import type { QualityProfile } from "./graphics/graphics-settings";
import { InkEdgeEffect } from "./ink-edge-effect";
import { KuwaharaEffect } from "./kuwahara-effect";
import type { ManifestBounds } from "./manifest";
import { RealisticGradeEffect } from "./realistic-grade-effect";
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

// Realistic Map: tight, dark contact occlusion where walls meet the ground
// and under canopies, like the soft occlusion of an aerial photograph.
const REAL_AO_RADIUS = 4;

// From the high aerial a few metres of occlusion is a pixel or two, so the
// radius grows with the orbit distance (metres of radius per metre away).
const REAL_AO_RADIUS_PER_DISTANCE = 0.006;
const REAL_AO_RADIUS_MAX = 8;
const REAL_AO_DISTANCE_FALLOFF = 0.8;
const REAL_AO_INTENSITY = 2;
const REAL_AO_COLOR = "#16130f";

// Crisp, never painterly: an edge-aware unsharp mask in the resolve.
const REAL_SHARPEN = 0.4;
const REAL_EXPOSURE = 0.78;
const REAL_VIGNETTE_DARKNESS = 0.22;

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
const createRealisticGrade = () => new RealisticGradeEffect();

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

const RealisticGrade = () => {
  const effect = useOwnedEffect(createRealisticGrade);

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
  radius = AO_RADIUS,
  falloff = AO_DISTANCE_FALLOFF,
  radiusPerDistance = 0,
}: {
  color?: string;
  halfRes: boolean;
  intensity: number;
  quality: NonNullable<QualityProfile["ao"]>;
  radius?: number;
  falloff?: number;
  /** Grow the radius with the Map orbit distance (0 keeps it fixed). */
  radiusPerDistance?: number;
}) => {
  const ref = useRef<ComponentRef<typeof N8AO>>(null);
  const viewFocus = useViewFocus();
  useFrame(({ camera }) => {
    const pass = ref.current;
    const focus = radiusPerDistance > 0 ? viewFocus(camera) : null;

    if (!(pass && focus) || focus.explore) {
      return;
    }

    const wanted = MathUtils.clamp(
      focus.distance * radiusPerDistance,
      radius,
      REAL_AO_RADIUS_MAX
    );

    // Quantised so the configuration proxy is not touched every frame.
    const stepped = Math.round(wanted * 2) / 2;

    if (pass.configuration.aoRadius !== stepped) {
      pass.configuration.aoRadius = stepped;
    }
  });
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
      aoRadius={radius}
      color={color}
      depthAwareUpsampling
      distanceFalloff={falloff}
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
  fxaa = true,
  exposure = 1,
}: {
  sharpen: number;
  tone: ResolveTone;
  fxaa?: boolean;
  exposure?: number;
}) => {
  const [effect] = useState(
    () => new ResolveEffect({ exposure, fxaa, sharpen, tone })
  );

  useEffect(() => () => effect.dispose(), [effect]);
  useEffect(() => effect.setSharpen(sharpen), [effect, sharpen]);
  useEffect(() => effect.setExposure(exposure), [effect, exposure]);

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

/**
 * Low: no composer. The scene renders straight to the canvas and the
 * renderer tone maps in each material's shader with the same curve the
 * resolve pass would use, so there is no HDR scene buffer and no full-screen
 * pass. The grade, AA and vignette go with the composer.
 */
const DirectTone = ({
  tone,
  exposure = 1,
}: {
  tone: ResolveTone;
  exposure?: number;
}) => {
  const gl = useThree((state) => state.gl);
  useLayoutEffect(() => {
    gl.toneMapping = tone === "agx" ? AgXToneMapping : NeutralToneMapping;
    gl.toneMappingExposure = exposure;

    return () => {
      gl.toneMapping = NoToneMapping;
      gl.toneMappingExposure = 1;
    };
  }, [exposure, gl, tone]);

  return null;
};

// The realistic Map look (the default): contact AO, then one resolve pass
// that tone maps with AgX and sharpens (FXAA too on presets without MSAA),
// then the photographic grade. No tilt-shift or painterly blur: the aerial
// reads crisp at every zoom, and distance is carried by the fog's haze.
// The HDR scene buffer stays half-float so the sunlit highlights reach the
// tone curve unclipped.
export const RealisticEffects = ({ profile }: { profile: QualityProfile }) =>
  profile.postprocessing ? (
    <EffectComposer multisampling={profile.msaa}>
      {profile.ao ? (
        <AmbientOcclusion
          color={REAL_AO_COLOR}
          falloff={REAL_AO_DISTANCE_FALLOFF}
          halfRes={profile.aoHalfRes}
          intensity={REAL_AO_INTENSITY}
          quality={profile.ao}
          radius={REAL_AO_RADIUS}
          radiusPerDistance={REAL_AO_RADIUS_PER_DISTANCE}
        />
      ) : null}
      <FinalResolve
        exposure={REAL_EXPOSURE}
        fxaa={profile.msaa === 0}
        sharpen={Math.max(profile.sharpen, REAL_SHARPEN)}
        tone="agx"
      />
      <RealisticGrade />
      {profile.temporal ? <TemporalStability /> : null}
      {profile.vignette ? (
        <Vignette darkness={REAL_VIGNETTE_DARKNESS} offset={VIGNETTE_OFFSET} />
      ) : null}
    </EffectComposer>
  ) : (
    <DirectTone exposure={REAL_EXPOSURE} tone="agx" />
  );

// Kuwahara runs first on the linear HDR frame (it samples its input buffer,
// so it needs its own pass), then the tilt-shift, then a neutral tone curve
// that keeps hues intact and the Ghibli grade in display space.
// At eye level (Explore) the Kuwahara and tilt-shift passes are dropped
// entirely: signage must stay readable and the frame budget goes to 60 fps.
// On Low there is no composer at all (DirectTone).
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
}) =>
  profile.postprocessing ? (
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
  ) : (
    <DirectTone tone="neutral" />
  );
