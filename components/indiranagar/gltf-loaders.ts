import type { WebGLRenderer } from "three";
import { KTX2Loader } from "three-stdlib";
import type { GLTFLoader } from "three-stdlib";

// Shared decoder setup for every useGLTF call on the Indiranagar GLBs.
// useGLTF caches by URL and applies the loader extensions of whichever call
// loads a file first, so every call site for these files must pass the same
// `extendGltfLoader(gl)`; otherwise a KTX2 texture can reach a loader that
// cannot transcode it.
//
//   const gl = useThree((state) => state.gl);
//   useGLTF(url, DRACO_DECODER_PATH, true, extendGltfLoader(gl));
//
// Draco stays on the useGLTF argument; meshopt is built into drei's loader.

export const DRACO_DECODER_PATH = "/draco/";

// basis_transcoder.js / .wasm, copied from three/examples/jsm/libs/basis
// (three-stdlib's KTX2Loader drives the same KTX2File transcoder API).
const BASIS_TRANSCODER_PATH = "/basis/";
const TRANSCODER_WORKERS = 2;

let ktx2: KTX2Loader | null = null;

const ktx2Loader = (gl: WebGLRenderer) => {
  if (!ktx2) {
    ktx2 = new KTX2Loader()
      .setTranscoderPath(BASIS_TRANSCODER_PATH)
      .setWorkerLimit(TRANSCODER_WORKERS)
      .detectSupport(gl);
  }

  return ktx2;
};

const extenders = new WeakMap<WebGLRenderer, (loader: GLTFLoader) => void>();

/** Loader extension for useGLTF: KTX2 / Basis textures. Stable per renderer. */
export const extendGltfLoader = (gl: WebGLRenderer) => {
  let extend = extenders.get(gl);

  if (!extend) {
    extend = (loader: GLTFLoader) => {
      loader.setKTX2Loader(ktx2Loader(gl));
    };

    extenders.set(gl, extend);
  }

  return extend;
};
