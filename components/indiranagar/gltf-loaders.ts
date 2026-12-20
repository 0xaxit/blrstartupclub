import { useGLTF } from "@react-three/drei";
import { useThree } from "@react-three/fiber";
import { WebGLRenderer } from "three";
import { DRACOLoader, KTX2Loader } from "three-stdlib";
import type { GLTFLoader } from "three-stdlib";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";

// Shared decoder setup for every GLB the site loads. The GLBs mix encodings
// (scripts/glb/optimize-glb.mjs keeps, per file, whichever of Draco and
// meshopt is smaller), so every loader is given all three decoders:
//  - KHR_draco_mesh_compression: DRACOLoader, wasm in public/draco/
//  - EXT_meshopt_compression (+ KHR_mesh_quantization): three's
//    MeshoptDecoder, which decodes synchronously in well under a millisecond
//    per MB, so it stays on the main thread
//  - KHR_texture_basisu (KTX2): KTX2Loader, transcoder in public/basis/
//    (basis_transcoder.js / .wasm from three/examples/jsm/libs/basis; the
//    three-stdlib loader calls the same KTX2File API as three's own)
//
// useGLTF caches by URL and applies the loader setup of whichever call loads
// a file first, so every call site (preloads included) goes through
// useCompressedGLTF / preloadCompressedGLTF, or configureGltfLoader for a
// GLTFLoader of its own. All of them use three-stdlib's GLTFLoader (the one
// drei's useGLTF creates) so the decoders are shared.

export const DRACO_DECODER_PATH = "/draco/";
const BASIS_TRANSCODER_PATH = "/basis/";
const TRANSCODER_WORKERS = 2;

let draco: DRACOLoader | null = null;
let ktx2: KTX2Loader | null = null;
let renderer: WebGLRenderer | null = null;

const dracoLoader = () => {
  draco ??= new DRACOLoader().setDecoderPath(DRACO_DECODER_PATH);

  return draco;
};

// KTX2Loader picks a GPU format (BC7 / ASTC / ETC2...) from the renderer's
// extensions. A preload can run before any Canvas has mounted; it then asks a
// throwaway renderer, which reports the same extensions for the same GPU.
const probeSupport = (loader: KTX2Loader) => {
  const probe = new WebGLRenderer({ canvas: document.createElement("canvas") });
  loader.detectSupport(probe);
  probe.dispose();
  probe.forceContextLoss();
};

const ktx2Loader = () => {
  if (!ktx2) {
    ktx2 = new KTX2Loader()
      .setTranscoderPath(BASIS_TRANSCODER_PATH)
      .setWorkerLimit(TRANSCODER_WORKERS);

    if (renderer) {
      ktx2.detectSupport(renderer);
    } else {
      probeSupport(ktx2);
    }
  }

  return ktx2;
};

/** Lets KTX2 detection use the app's renderer instead of a probe. */
const registerRenderer = (gl: WebGLRenderer) => {
  if (renderer) {
    return;
  }

  renderer = gl;
  ktx2?.detectSupport(gl);
};

/** Gives a (three-stdlib) GLTFLoader the Draco, meshopt and KTX2 decoders. */
export const configureGltfLoader = (loader: GLTFLoader): GLTFLoader =>
  loader
    .setDRACOLoader(dracoLoader())
    .setMeshoptDecoder(MeshoptDecoder)
    .setKTX2Loader(ktx2Loader());

/** useGLTF with every decoder this site's GLBs may need. */
export const useCompressedGLTF = (url: string) => {
  const gl = useThree((state) => state.gl);
  registerRenderer(gl);

  // Draco and meshopt stay off here: drei would set its own decoders after
  // configureGltfLoader and replace these.
  return useGLTF(url, false, false, configureGltfLoader);
};

/** useGLTF.preload with the same decoders as useCompressedGLTF. */
export const preloadCompressedGLTF = (url: string) => {
  useGLTF.preload(url, false, false, configureGltfLoader);
};
