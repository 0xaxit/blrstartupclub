"use client";

import { OrbitControls, useGLTF } from "@react-three/drei";
import { Canvas, useThree } from "@react-three/fiber";
import {
  Component,
  Suspense,
  useEffect,
  useLayoutEffect,
  useMemo,
  useState,
} from "react";
import type { ReactNode } from "react";
import { Box3, MathUtils, PerspectiveCamera, Sphere, Vector3 } from "three";
import type { Object3D } from "three";
import { OrbitControls as OrbitControlsImpl } from "three-stdlib";

import { useCompressedGLTF } from "@/components/indiranagar/gltf-loaders";

// The one 3D preview on /assets. It mounts only after a click and is dropped
// (with its cached GLB) when the user closes it or opens another one, so the
// page never holds more than one WebGL context.
//
// `still` renders one transparent frame with no controls, for
// scripts/assets/render-thumbs.mjs: the wrapper gets data-ready once the model
// is framed.

const MAX_DPR = 1.5;
const FIT_MARGIN = 1.15;
const VIEW_DIRECTION = new Vector3(1, 0.75, 1).normalize();
const NEAR_FRACTION = 0.01;
const FAR_MULTIPLE = 20;

const MIN_ZOOM = 0.25;
const MAX_ZOOM = 4;

const boundingSphere = (scene: Object3D) =>
  new Box3().setFromObject(scene).getBoundingSphere(new Sphere());

/**
 * Frames the model, which sits centred on the origin, from a three-quarter
 * view. The orbit pivot stays at the origin: panning is off, so the user can
 * only orbit and zoom around the model.
 */
const useFitCamera = (radius: number) => {
  const camera = useThree((state) => state.camera);
  const controls = useThree((state) => state.controls);
  const invalidate = useThree((state) => state.invalidate);

  useLayoutEffect(() => {
    if (!(camera instanceof PerspectiveCamera)) {
      return;
    }

    const halfFov = MathUtils.degToRad(camera.fov / 2);
    const distance = (Math.max(radius, 0.01) / Math.sin(halfFov)) * FIT_MARGIN;

    camera.position.copy(VIEW_DIRECTION).multiplyScalar(distance);
    camera.near = distance * NEAR_FRACTION;
    camera.far = distance * FAR_MULTIPLE;
    camera.lookAt(0, 0, 0);
    camera.updateProjectionMatrix();

    if (controls instanceof OrbitControlsImpl) {
      controls.target.set(0, 0, 0);
      controls.minDistance = distance * MIN_ZOOM;
      controls.maxDistance = distance * MAX_ZOOM;
      controls.update();
    }

    invalidate();
  }, [camera, controls, invalidate, radius]);
};

const Model = ({ url, onReady }: { url: string; onReady: () => void }) => {
  const { scene } = useCompressedGLTF(url);

  const sphere = useMemo(() => boundingSphere(scene), [scene]);

  useFitCamera(sphere.radius);

  useEffect(() => {
    onReady();
  }, [onReady]);

  // Drop the parsed GLB from drei's cache when the preview closes.
  useEffect(() => () => useGLTF.clear(url), [url]);

  // Centre the model on the origin, the fixed orbit pivot.
  return (
    <group position={sphere.center.clone().negate()}>
      <primitive object={scene} />
    </group>
  );
};

interface BoundaryProps {
  children: ReactNode;
  fallback: ReactNode;
}

// React has no hook for render errors, so a failed GLB load needs a class.
// oxlint-disable-next-line react/prefer-function-component, react-doctor/no-react19-deprecated-apis
class LoadBoundary extends Component<BoundaryProps, { failed: boolean }> {
  override state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  override render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}

const Loading = () => (
  <p
    className="text-muted pointer-events-none absolute inset-0 flex items-center justify-center text-sm"
    role="status"
  >
    Loading model…
  </p>
);

export const GlbViewer = ({
  url,
  label,
  still = false,
}: {
  url: string;
  label: string;
  still?: boolean;
}) => {
  const [ready, setReady] = useState(false);

  return (
    <div
      className={
        still
          ? "relative size-full"
          : "bg-tile relative h-80 w-full overflow-hidden rounded-2xl sm:h-112"
      }
      data-ready={ready ? "true" : undefined}
    >
      <LoadBoundary
        fallback={
          <p
            className="text-muted absolute inset-0 flex items-center justify-center text-sm"
            role="alert"
          >
            This model could not be loaded.
          </p>
        }
      >
        <Canvas
          aria-label={`3D preview of ${label}. Drag to orbit, scroll or pinch to zoom.`}
          camera={{ fov: 40, position: [6, 4, 6] }}
          dpr={still ? 1 : [1, MAX_DPR]}
          frameloop="demand"
          gl={{
            alpha: true,
            antialias: true,
            powerPreference: "low-power",
            preserveDrawingBuffer: still,
          }}
        >
          <hemisphereLight args={["#ffffff", "#8a8f94", 1.6]} />
          <directionalLight intensity={2.2} position={[5, 8, 4]} />
          <Suspense fallback={null}>
            <Model onReady={() => setReady(true)} url={url} />
          </Suspense>
          {still ? null : (
            <OrbitControls enablePan={false} makeDefault target={[0, 0, 0]} />
          )}
        </Canvas>
        {ready || still ? null : <Loading />}
      </LoadBoundary>
    </div>
  );
};
