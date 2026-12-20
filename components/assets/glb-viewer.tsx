"use client";

import { OrbitControls, useGLTF } from "@react-three/drei";
import { Canvas, useThree } from "@react-three/fiber";
import {
  Component,
  Suspense,
  useEffect,
  useLayoutEffect,
  useState,
} from "react";
import type { ReactNode } from "react";
import { Box3, MathUtils, PerspectiveCamera, Sphere, Vector3 } from "three";
import type { Object3D } from "three";
import { OrbitControls as OrbitControlsImpl } from "three-stdlib";

import {
  DRACO_DECODER_PATH,
  extendGltfLoader,
} from "@/components/indiranagar/gltf-loaders";

// The one 3D preview on /assets. It mounts only after a click and is dropped
// (with its cached GLB) when the user closes it or opens another one, so the
// page never holds more than one WebGL context.

const MAX_DPR = 1.5;
const FIT_MARGIN = 1.15;
const VIEW_DIRECTION = new Vector3(1, 0.75, 1).normalize();
const NEAR_FRACTION = 0.01;
const FAR_MULTIPLE = 20;

/** Frames the whole model from a three-quarter view and orbits around it. */
const useFitCamera = (scene: Object3D) => {
  const camera = useThree((state) => state.camera);
  const controls = useThree((state) => state.controls);
  const invalidate = useThree((state) => state.invalidate);

  useLayoutEffect(() => {
    if (!(camera instanceof PerspectiveCamera)) {
      return;
    }

    const sphere = new Box3()
      .setFromObject(scene)
      .getBoundingSphere(new Sphere());

    const halfFov = MathUtils.degToRad(camera.fov / 2);

    const distance =
      (Math.max(sphere.radius, 0.01) / Math.sin(halfFov)) * FIT_MARGIN;

    camera.position
      .copy(sphere.center)
      .addScaledVector(VIEW_DIRECTION, distance);
    camera.near = distance * NEAR_FRACTION;
    camera.far = distance * FAR_MULTIPLE;
    camera.lookAt(sphere.center);
    camera.updateProjectionMatrix();

    if (controls instanceof OrbitControlsImpl) {
      controls.target.copy(sphere.center);
      controls.update();
    }

    invalidate();
  }, [camera, controls, invalidate, scene]);
};

const Model = ({ url, onReady }: { url: string; onReady: () => void }) => {
  const gl = useThree((state) => state.gl);

  const { scene } = useGLTF(
    url,
    DRACO_DECODER_PATH,
    true,
    extendGltfLoader(gl)
  );

  useFitCamera(scene);

  useEffect(() => {
    onReady();
  }, [onReady]);

  // Drop the parsed GLB from drei's cache when the preview closes.
  useEffect(() => () => useGLTF.clear(url), [url]);

  return <primitive object={scene} />;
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

export const GlbViewer = ({ url, label }: { url: string; label: string }) => {
  const [ready, setReady] = useState(false);

  return (
    <div className="bg-foreground/5 relative h-72 w-full overflow-hidden rounded-2xl sm:h-96">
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
          aria-label={`3D preview of ${label}. Drag to orbit, scroll to zoom.`}
          camera={{ fov: 40, position: [6, 4, 6] }}
          dpr={[1, MAX_DPR]}
          frameloop="demand"
          gl={{ antialias: true, powerPreference: "low-power" }}
        >
          <hemisphereLight args={["#ffffff", "#8a8f94", 1.6]} />
          <directionalLight intensity={2.2} position={[5, 8, 4]} />
          <Suspense fallback={null}>
            <Model onReady={() => setReady(true)} url={url} />
          </Suspense>
          <OrbitControls makeDefault />
        </Canvas>
        {ready ? null : <Loading />}
      </LoadBoundary>
    </div>
  );
};
