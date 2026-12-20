"use client";

import { Bounds, Center, OrbitControls, useGLTF } from "@react-three/drei";
import { Canvas, useThree } from "@react-three/fiber";
import { Component, Suspense, useEffect, useState } from "react";
import type { ReactNode } from "react";

import {
  DRACO_DECODER_PATH,
  extendGltfLoader,
} from "@/components/indiranagar/gltf-loaders";

// The one 3D preview on /assets. It mounts only after a click and is dropped
// (with its cached GLB) when the user closes it or opens another one, so the
// page never holds more than one WebGL context.

const MAX_DPR = 1.5;
const FIT_MARGIN = 1.2;

const Model = ({ url, onReady }: { url: string; onReady: () => void }) => {
  const gl = useThree((state) => state.gl);

  const { scene } = useGLTF(
    url,
    DRACO_DECODER_PATH,
    true,
    extendGltfLoader(gl)
  );

  useEffect(() => {
    onReady();

    return () => useGLTF.clear(url);
  }, [url, onReady]);

  return (
    <Bounds clip fit margin={FIT_MARGIN} observe>
      <Center>
        <primitive object={scene} />
      </Center>
    </Bounds>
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
