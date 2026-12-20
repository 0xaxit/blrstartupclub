/* oxlint-disable no-await-in-loop, unicorn/import-style -- sequential offline CLI batch over a few files */
// Post-export optimiser for the Indiranagar GLBs (run after every Blender
// export, before build-lods.mjs). Run from the repo root (gltf-transform,
// draco3dgltf, meshoptimizer and sharp are devDependencies, so
// `pnpm install` is the only setup), with toktx (KTX-Software 4.x) installed
// for --ktx:
//   node scripts/glb/optimize-glb.mjs IN.glb OUT.glb [--ktx none|selective|all]
//        [--max 2048] [--merge 200] [--geometry auto|meshopt|draco]
//
// IN and OUT may be the same file (it is read whole before writing).
//
// Environment (all optional):
//   TOKTX              path to the toktx binary (default: `toktx` on PATH)
//   JOBS               parallel toktx processes (default 8)
//   MIN_EFFICIENCY     --ktx selective threshold, see below (default 0.03)
//   MESHOPT_TOLERANCE  --geometry auto, see below (default 0.05)
//
// 0. Draw calls (--merge CELL): plain (non-instanced) nodes that share a mesh
//    become one EXT_mesh_gpu_instancing node, and plain meshes with the same
//    material inside the same CELL-metre ground cell are joined into one
//    mesh (cells keep frustum culling useful). Meshes the explore camera
//    treats as see-through (camera-obstacles.ts SEE_THROUGH, by name) are
//    never joined with solid ones. Instanced props are left alone.
// 1. Geometry. --geometry auto (default) encodes both of the below and keeps
//    meshopt unless it comes out more than MESHOPT_TOLERANCE larger than
//    Draco; a Draco file that is not changed otherwise and would not shrink
//    is left byte for byte as it was. R2 serves GLBs without HTTP
//    compression, and meshopt is built to be gzipped, so raw it loses to
//    Draco on most of these files (district.glb: 5.4 MB vs 2.9 MB).
//    --geometry meshopt: EXT_meshopt_compression with KHR_mesh_quantization
//    and filters. Positions are quantized per mesh to 2 more bits than the
//    source's Draco grid (at least 14), normals to 8-bit octahedral, UVs in
//    [0, 1] to 14 bits; UVs on untextured materials are dropped and tiling
//    UVs become int16 with a KHR_texture_transform scale (quantizeTilingUvs).
//    Meshes drawn through EXT_mesh_gpu_instancing keep float positions and
//    UVs: the quantization scale would otherwise move into their instance
//    matrices / materials, and instance-chunks.ts draws lods.glb geometry
//    (plain float mesh space) with those same instances and materials.
//    Note that the texture transforms give each such material its own
//    texture clone at runtime, which stops gltf-batching.ts merging
//    materials that differed only in colour; auto never picked meshopt for
//    a file with tiling UVs.
//    --geometry draco: Draco re-encoded at the slowest / tightest encoder
//    setting with the same quantization bits the file was exported with
//    (read from its Draco streams), so vertices land on the same grid.
// 2. Textures: longest side capped at --max (2048); `plates` atlases outside
//    avenue.glb capped at 1024 like the avenue's own.
// 3. --ktx selective (needs KTX2Loader at runtime): colour textures whose
//    KTX2 upload saves at least MIN_EFFICIENCY MB of VRAM per extra KB of
//    download move to KTX2 (ETC1S for paint / photos, UASTC for anything with
//    text); the rest stay WebP. --ktx all converts everything.
//    Sizes are rounded to powers of two so every mip is whole 4x4 blocks.
import { execFile } from "node:child_process";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { basename, join } from "node:path";
import { promisify } from "node:util";

import { NodeIO, TextureInfo } from "@gltf-transform/core";
import {
  ALL_EXTENSIONS,
  EXTMeshoptCompression,
  EXTTextureWebP,
  KHRTextureBasisu,
  KHRTextureTransform,
} from "@gltf-transform/extensions";
import {
  cloneDocument,
  dedup,
  draco,
  flatten,
  getBounds,
  instance,
  join as joinMeshes,
  listTextureInfoByMaterial,
  prune,
  quantize,
  reorder,
} from "@gltf-transform/functions";
import draco3d from "draco3dgltf";
import { MeshoptDecoder, MeshoptEncoder } from "meshoptimizer";
import sharp from "sharp";

const run = promisify(execFile);
const args = process.argv.slice(2);
const [input, output] = args;

const option = (flag, fallback) => {
  const i = args.indexOf(flag);

  return i === -1 ? fallback : args[i + 1];
};

const KTX_MODE = option("--ktx", "none");
const GEOMETRY = option("--geometry", "auto");

if (!["auto", "draco", "meshopt"].includes(GEOMETRY)) {
  throw new Error(`--geometry must be auto, meshopt or draco, not ${GEOMETRY}`);
}

// --geometry auto keeps meshopt (faster decode) unless it is this much larger.
const MESHOPT_TOLERANCE = Number(process.env.MESHOPT_TOLERANCE ?? "0.05");

// GLBs whose meshes the runtime bakes with BufferGeometry.applyMatrix4, which
// writes back through the attribute's own type: on normalized int16 positions
// (meshopt quantization) every vertex past +-1 m would clamp. traffic
// templates.ts does this to vehicles.glb. --geometry auto keeps these Draco.
const FLOAT_GEOMETRY = /^vehicles\.glb$/u;

const MERGE_CELL = Number(option("--merge", "0"));
const MAX_SIZE = Number(option("--max", "2048"));
const PLATES_MAX = 1024;
const TOKTX = process.env.TOKTX ?? "toktx";
const JOBS = Number(process.env.JOBS ?? "8");

// MB of VRAM saved per KB of extra download below which a texture stays WebP.
const MIN_EFFICIENCY = Number(process.env.MIN_EFFICIENCY ?? "0.03");
const WEBP_QUALITY = 85;
const MIPS = 4 / 3;
const MB = 1024 * 1024;

// Text-bearing textures (by texture or material name) need UASTC.
const TEXT_TEXTURE =
  /sign|logo|badge|board|menu|mural|neon|kannada|poster|plate|gantry|route|bmtc|chalk|word|emblem|cafe|gstin|timings|park|toran|valance|before|tins|tex_2586|metro|ax_|ad_|shelter|no_parking|fr_art|fr_signs|hazard/u;

const TEXT_MATERIAL = /^img_|logo|sign|badge|mural/u;

const decoderModule = await draco3d.createDecoderModule();

await MeshoptDecoder.ready;

await MeshoptEncoder.ready;

const io = new NodeIO()
  .registerExtensions(ALL_EXTENSIONS)
  .registerDependencies({
    "draco3d.decoder": decoderModule,
    "draco3d.encoder": await draco3d.createEncoderModule(),
    "meshopt.decoder": MeshoptDecoder,
    "meshopt.encoder": MeshoptEncoder,
  });

// --- Draco bits of the source ------------------------------------------------

const sourceDracoBits = (glb) => {
  const jsonLength = glb.readUInt32LE(12);
  const json = JSON.parse(glb.subarray(20, 20 + jsonLength).toString());
  const binStart = 20 + jsonLength + 8;
  const bits = {};

  const semantics = {
    COLOR_0: "color",
    POSITION: "position",
    TEXCOORD_0: "texcoord",
  };

  const d = decoderModule;

  for (const mesh of json.meshes ?? []) {
    for (const prim of mesh.primitives) {
      const ext = prim.extensions?.KHR_draco_mesh_compression;

      if (!ext || Object.keys(bits).length === 3) {
        continue;
      }

      const view = json.bufferViews[ext.bufferView];
      const start = binStart + (view.byteOffset ?? 0);
      const bytes = glb.subarray(start, start + view.byteLength);
      const buffer = new d.DecoderBuffer();
      buffer.Init(new Int8Array(bytes), bytes.length);
      const decoder = new d.Decoder();

      for (const type of ["POSITION", "TEX_COORD", "COLOR"]) {
        decoder.SkipAttributeTransform(d[type]);
      }

      const dmesh = new d.Mesh();
      decoder.DecodeBufferToMesh(buffer, dmesh);

      for (const [semantic, key] of Object.entries(semantics)) {
        if (ext.attributes[semantic] === undefined || bits[key]) {
          continue;
        }

        const attr = decoder.GetAttributeByUniqueId(
          dmesh,
          ext.attributes[semantic]
        );

        const q = new d.AttributeQuantizationTransform();

        if (q.InitFromAttribute(attr)) {
          bits[key] = q.quantization_bits();
        }

        d.destroy(q);
      }

      d.destroy(dmesh);
      d.destroy(decoder);
      d.destroy(buffer);
    }
  }

  return bits;
};

// --- textures -----------------------------------------------------------------

const pot = (n) => 2 ** Math.round(Math.log2(Math.max(4, n)));

const usage = (doc, texture) => {
  const slots = new Set();
  const materials = [];

  for (const material of doc.getRoot().listMaterials()) {
    const pairs = [
      ["color", material.getBaseColorTexture()],
      ["color", material.getEmissiveTexture()],
      ["normal", material.getNormalTexture()],
      ["data", material.getOcclusionTexture()],
      ["data", material.getMetallicRoughnessTexture()],
    ];

    for (const [slot, tex] of pairs) {
      if (tex === texture) {
        slots.add(slot);
        materials.push(material.getName());
      }
    }
  }

  return { materials, slots };
};

const toKtx = async (dir, index, source, mode, linear) => {
  const meta = await sharp(source).metadata();
  const scale = Math.min(1, MAX_SIZE / Math.max(meta.width, meta.height));
  const width = Math.min(MAX_SIZE, pot(meta.width * scale));
  const height = Math.min(MAX_SIZE, pot(meta.height * scale));
  const png = join(dir, `${index}.png`);
  const ktx = join(dir, `${index}.ktx2`);
  await sharp(source)
    .resize(width, height, { fit: "fill", kernel: "lanczos3" })
    .png()
    .toFile(png);

  const common = [
    "--t2",
    "--genmipmap",
    "--assign_oetf",
    linear ? "linear" : "srgb",
    "--assign_primaries",
    linear ? "none" : "bt709",
  ];

  const codec =
    mode === "uastc"
      ? [
          "--encode",
          "uastc",
          "--uastc_quality",
          "2",
          "--uastc_rdo_l",
          "1",
          "--zcmp",
          "18",
        ]
      : ["--encode", "etc1s", "--clevel", "2", "--qlevel", "160"];

  await run(TOKTX, [...common, ...codec, ktx, png]);

  return { bytes: await readFile(ktx), height, width };
};

const capWebp = async (texture, max) => {
  const source = Buffer.from(texture.getImage());
  const meta = await sharp(source).metadata();

  if (Math.max(meta.width, meta.height) <= max) {
    return null;
  }

  const bytes = await sharp(source)
    .resize(max, max, { fit: "inside", kernel: "lanczos3" })
    .webp({ quality: WEBP_QUALITY })
    .toBuffer();

  texture.setImage(new Uint8Array(bytes)).setMimeType("image/webp");
  const after = await sharp(bytes).metadata();

  return `webp  ${texture.getName()} ${meta.width}x${meta.height} -> ${after.width}x${after.height} (cap)`;
};

const processTexture = async (doc, dir, texture, index, fileName) => {
  const { materials, slots } = usage(doc, texture);
  const name = texture.getName();
  const isPlates = name === "plates" && fileName !== "avenue.glb";
  const capped = await capWebp(texture, isPlates ? PLATES_MAX : MAX_SIZE);

  const wantKtx =
    KTX_MODE === "all" || (KTX_MODE === "selective" && slots.has("color"));

  if (!wantKtx) {
    return capped;
  }

  const linear = !slots.has("color");

  const text =
    slots.has("normal") ||
    TEXT_TEXTURE.test(name) ||
    materials.some((m) => TEXT_MATERIAL.test(m));

  const mode = text ? "uastc" : "etc1s";
  const source = Buffer.from(texture.getImage());
  const meta = await sharp(source).metadata();

  const { bytes, width, height } = await toKtx(
    dir,
    index,
    source,
    mode,
    linear
  );

  // UASTC -> BC7 is 1 byte per texel; ETC1S -> BC1 is half that.
  const vramBefore = (meta.width * meta.height * 4 * MIPS) / MB;
  const vramAfter = (width * height * (mode === "uastc" ? 1 : 0.5) * MIPS) / MB;
  const extraKb = Math.max(1, (bytes.length - source.length) / 1024);
  const efficiency = (vramBefore - vramAfter) / extraKb;
  const line = `${mode.padEnd(5)} ${name} ${meta.width}x${meta.height} -> ${width}x${height} ${(source.length / 1024).toFixed(0)}KB -> ${(bytes.length / 1024).toFixed(0)}KB vram ${vramBefore.toFixed(1)} -> ${vramAfter.toFixed(1)} MB eff ${efficiency.toFixed(3)}`;

  if (KTX_MODE === "selective" && efficiency < MIN_EFFICIENCY) {
    return `keep  ${line}`;
  }

  texture.setImage(new Uint8Array(bytes)).setMimeType("image/ktx2");

  return line;
};

// --- draw-call merging ------------------------------------------------------------

// Same test as components/indiranagar/game/player/camera-obstacles.ts.
const SEE_THROUGH =
  /leaf|shrub|decal|debris|reed|litter|trash|cable|wire|flat_|grass|bloom|oil|mark_|flag|bunting|glow|light_cone|shadow/iu;

const mergeDrawCalls = async (doc, cell) => {
  const root = doc.getRoot();
  const count = () => root.listNodes().filter((n) => n.getMesh()).length;
  const before = count();
  await doc.transform(instance({ min: 2 }));

  // instance() leaves the new batch nodes unnamed; name them after a source.
  for (const node of root.listNodes()) {
    const batch = node.getExtension("EXT_mesh_gpu_instancing");

    if (batch && !node.getName()) {
      node.setName(`${node.getMesh()?.getName() ?? "mesh"}~inst`);
    }
  }

  await doc.transform(flatten());
  const [scene] = root.listScenes();
  const groups = new Map();

  for (const node of scene.listChildren()) {
    const mesh = node.getMesh();

    if (
      !mesh ||
      node.getExtension("EXT_mesh_gpu_instancing") ||
      node.getSkin()
    ) {
      continue;
    }

    const { min, max } = getBounds(node);
    const x = Math.floor((min[0] + max[0]) / 2 / cell);
    const z = Math.floor((min[2] + max[2]) / 2 / cell);

    const see =
      SEE_THROUGH.test(node.getName()) || SEE_THROUGH.test(mesh.getName());

    const key = `${x},${z},${see ? "see" : "solid"}`;
    let group = groups.get(key);

    if (!group) {
      group = doc.createNode(`merge~${key}`);
      scene.addChild(group);
      groups.set(key, group);
    }

    group.addChild(node);
  }

  await doc.transform(joinMeshes({ keepNamed: false }));

  return `draw merge: ${before} mesh nodes -> ${count()}`;
};

// --- geometry -------------------------------------------------------------------

// Same grid as the export (district.py: 12 / 11 / 8 sourceBits, normals 8; Blender
// defaults elsewhere: 14 / 12 / 10, normals 10).
const dracoGeometry = async (gltf, sourceBits) => {
  const position = sourceBits.position ?? 14;

  for (const ext of gltf.getRoot().listExtensionsUsed()) {
    if (ext.extensionName === "EXT_meshopt_compression") {
      ext.dispose();
    }
  }

  await gltf.transform(
    draco({
      encodeSpeed: 0,
      quantizeColor: sourceBits.color ?? (position <= 12 ? 8 : 10),
      quantizeGeneric: position <= 12 ? 10 : 12,
      quantizeNormal: position <= 12 ? 8 : 10,
      quantizePosition: position,
      quantizeTexcoord: sourceBits.texcoord ?? (position <= 12 ? 11 : 12),
    })
  );
};

const MESHOPT_PATTERN =
  /^(?:POSITION|TEXCOORD|JOINTS|WEIGHTS|COLOR)(?:_\d+)?$/u;

const MESHOPT_TARGETS =
  /^(?:POSITION|TEXCOORD|JOINTS|WEIGHTS|COLOR|NORMAL|TANGENT)(?:_\d+)?$/u;

const isInstanced = (mesh) =>
  mesh
    .listParents()
    .some((parent) => parent.getExtension?.("EXT_mesh_gpu_instancing"));

// quantize() moves each mesh's position scale / offset into its parents, and
// for an instanced mesh into every instance matrix. To keep those meshes in
// float, each one's POSITION is swapped for a stand-in whose bounds are the
// unit cube (an identity quantization transform) while quantize() runs, then
// put back.
const unitCubeStandIn = (gltf, accessor) => {
  const array = new Float32Array(accessor.getCount() * 3);
  array.set([-1, -1, -1, 1, 1, 1]);

  return gltf.createAccessor().setType("VEC3").setArray(array);
};

// meshopt's vertex codec packs byte-wise deltas, so float data with noisy low
// mantissa sourceBits barely shrinks. Float attributes it cannot quantize (tiling
// UVs outside [0, 1], instanced positions) are snapped to a grid instead:
// still float32 on the wire and in VRAM, but the low bytes repeat.
const UV_GRID = 1 / 4096;

const snap = (accessor, grid) => {
  const array = accessor.getArray();

  if (!(array instanceof Float32Array)) {
    return;
  }

  for (let i = 0; i < array.length; i += 1) {
    array[i] = Math.round(array[i] / grid) * grid;
  }

  accessor.setArray(array);
};

const positionGrid = (accessor, sourceBits) => {
  const min = accessor.getMin([]);
  const max = accessor.getMax([]);
  const extent = Math.max(...max.map((v, i) => v - min[i]), 1e-6);

  // Power of two, so grid points stay exact in float.
  return 2 ** Math.floor(Math.log2(extent / 2 ** sourceBits));
};

const snapFloats = (gltf, position) => {
  for (const mesh of gltf.getRoot().listMeshes()) {
    for (const prim of mesh.listPrimitives()) {
      for (const semantic of prim.listSemantics()) {
        const accessor = prim.getAttribute(semantic);

        if (accessor.getComponentType() !== 5126) {
          continue;
        }

        if (semantic.startsWith("TEXCOORD")) {
          snap(accessor, UV_GRID);
        } else if (semantic === "POSITION") {
          snap(accessor, positionGrid(accessor, position));
        }
      }
    }
  }
};

// --- UVs ------------------------------------------------------------------------

const texturedInfos = (material) =>
  material ? listTextureInfoByMaterial(material) : [];

const texcoordSemantics = (prim) =>
  prim.listSemantics().filter((semantic) => semantic.startsWith("TEXCOORD"));

// A primitive whose material samples no texture never reads its UVs.
const dropUnusedUvs = (gltf) => {
  let dropped = 0;

  for (const mesh of gltf.getRoot().listMeshes()) {
    for (const prim of mesh.listPrimitives()) {
      if (texturedInfos(prim.getMaterial()).length > 0) {
        continue;
      }

      for (const semantic of texcoordSemantics(prim)) {
        dropped += prim.getAttribute(semantic).getCount();
        prim.setAttribute(semantic, null);
      }
    }
  }

  return dropped;
};

const INT16_MAX = 32_767;

const outsideUnit = (uv) =>
  uv.getMin([]).some((v) => v < 0) || uv.getMax([]).some((v) => v > 1);

const primsByMaterial = (gltf) => {
  const byMaterial = new Map();

  for (const mesh of gltf.getRoot().listMeshes()) {
    for (const prim of mesh.listPrimitives()) {
      const material = prim.getMaterial();

      if (material) {
        const entry = byMaterial.get(material) ?? {
          instanced: false,
          prims: [],
        };

        entry.instanced ||= isInstanced(mesh);
        entry.prims.push(prim);
        byMaterial.set(material, entry);
      }
    }
  }

  return byMaterial;
};

const tilingCandidate = (infos, instanced, prims) => {
  const uvs = prims.map((prim) => prim.getAttribute("TEXCOORD_0"));

  return (
    !instanced &&
    infos.length > 0 &&
    infos.every((info) => info.getTexCoord() === 0) &&
    prims.every((prim) => texcoordSemantics(prim).length === 1) &&
    uvs.every(Boolean) &&
    uvs.some(outsideUnit)
  );
};

// Whole-tile shift per primitive (REPEAT only) and the grid step that keeps
// every shifted UV of the material inside int16.
const uvLayout = (infos, uvs) => {
  const repeat = infos.every(
    (info) =>
      info.getWrapS() === TextureInfo.WrapMode.REPEAT &&
      info.getWrapT() === TextureInfo.WrapMode.REPEAT
  );

  let reach = 0;

  const shifts = uvs.map((uv) => {
    const min = uv.getMin([]);
    const max = uv.getMax([]);

    const shift = repeat
      ? [0, 1].map((axis) => Math.round((min[axis] + max[axis]) / 2))
      : [0, 0];

    for (const axis of [0, 1]) {
      reach = Math.max(
        reach,
        Math.abs(min[axis] - shift[axis]),
        Math.abs(max[axis] - shift[axis])
      );
    }

    return shift;
  });

  const step = 2 ** Math.ceil(Math.log2(Math.max(reach, 1e-6) / INT16_MAX));

  return { shifts, step };
};

const intUvs = (gltf, uv, [su, sv], step) => {
  const out = new Int16Array(uv.getCount() * 2);
  const el = [0, 0];

  for (let v = 0; v < uv.getCount(); v += 1) {
    uv.getElement(v, el);
    out[v * 2] = Math.round((el[0] - su) / step);
    out[v * 2 + 1] = Math.round((el[1] - sv) / step);
  }

  return gltf
    .createAccessor(uv.getName())
    .setType("VEC2")
    .setArray(out)
    .setNormalized(false)
    .setBuffer(uv.getBuffer());
};

// Tiling UVs (world-scale, far outside [0, 1]) cannot use normalized
// quantization, and float UVs do not compress. They become integer int16 UVs
// on a power-of-two grid, with that grid's size as a KHR_texture_transform
// scale on every texture of the material. With REPEAT wrapping, each
// primitive is first shifted by whole tiles to centre it on 0; integer shifts
// are exact on the grid, so neighbouring primitives still meet.
// Materials drawn by instanced meshes are skipped: lods.glb geometry (float
// UVs) is drawn with those same materials.
const quantizeTilingUvs = (gltf) => {
  const transforms = gltf.createExtension(KHRTextureTransform);
  let converted = 0;

  for (const [material, { instanced, prims }] of primsByMaterial(gltf)) {
    const infos = texturedInfos(material);

    if (!tilingCandidate(infos, instanced, prims)) {
      continue;
    }

    const uvs = prims.map((prim) => prim.getAttribute("TEXCOORD_0"));
    const { shifts, step } = uvLayout(infos, uvs);

    if (step > 1) {
      continue;
    }

    for (const [i, prim] of prims.entries()) {
      prim.setAttribute("TEXCOORD_0", intUvs(gltf, uvs[i], shifts[i], step));
      converted += uvs[i].getCount();
    }

    for (const info of infos) {
      const transform =
        info.getExtension("KHR_texture_transform") ??
        transforms.createTransform();

      const [x, y] = transform.getScale();
      transform.setScale([x * step, y * step]);
      info.setExtension("KHR_texture_transform", transform);
    }
  }

  if (converted === 0) {
    transforms.dispose();
  }

  return converted;
};

const meshoptGeometry = async (gltf, sourceBits) => {
  const source = sourceBits.position ?? 14;
  const position = Math.min(16, Math.max(14, source + 2));
  const kept = [];

  // lods.glb has no materials: its UVs are read with the source GLBs' ones.
  const droppedUvs =
    gltf.getRoot().listMaterials().length > 0 ? dropUnusedUvs(gltf) : 0;

  await gltf.transform(reorder({ encoder: MeshoptEncoder, target: "size" }));

  // Before quantize(), while in-range UVs are still float.
  const tilingUvs = quantizeTilingUvs(gltf);

  for (const mesh of gltf.getRoot().listMeshes()) {
    if (!isInstanced(mesh)) {
      continue;
    }

    for (const prim of mesh.listPrimitives()) {
      const original = prim.getAttribute("POSITION");

      if (original) {
        kept.push([prim, original]);
        prim.setAttribute("POSITION", unitCubeStandIn(gltf, original));
      }
    }
  }

  await gltf.transform(
    quantize({
      cleanup: false,
      pattern: MESHOPT_PATTERN,
      patternTargets: MESHOPT_TARGETS,
      quantizeColor: 8,
      quantizeNormal: 8,
      quantizePosition: position,
      quantizeTexcoord: 14,
      quantizeWeight: 8,
    })
  );

  for (const [prim, original] of kept) {
    prim.getAttribute("POSITION")?.dispose();
    prim.setAttribute("POSITION", original);
  }

  snapFloats(gltf, position);

  await gltf.transform(
    prune({
      keepAttributes: true,
      keepIndices: true,
      keepLeaves: true,
      keepSolidTextures: true,
      propertyTypes: ["Accessor", "Skin", "Material"],
    }),
    dedup({
      keepUniqueNames: true,
      propertyTypes: ["Accessor", "Material", "Skin"],
    })
  );

  for (const ext of gltf.getRoot().listExtensionsUsed()) {
    if (ext.extensionName === "KHR_draco_mesh_compression") {
      ext.dispose();
    }
  }

  gltf
    .createExtension(EXTMeshoptCompression)
    .setRequired(true)
    .setEncoderOptions({ method: EXTMeshoptCompression.EncoderMethod.FILTER });

  return `meshopt position ${position} bits, ${kept.length} instanced primitives kept float, ${droppedUvs} unused UVs dropped, ${tilingUvs} tiling UVs to int16`;
};

// --- main -----------------------------------------------------------------------

const processTextures = async (gltf) => {
  const dir = await mkdtemp(join(tmpdir(), "optglb-"));
  const report = [];

  try {
    const queue = gltf
      .getRoot()
      .listTextures()
      .map((texture, index) => async () => {
        const line = await processTexture(
          gltf,
          dir,
          texture,
          index,
          basename(input)
        );

        if (line) {
          report.push(line);
        }
      });

    const workers = Array.from({ length: JOBS }, async () => {
      while (queue.length > 0) {
        await queue.shift()();
      }
    });

    await Promise.all(workers);
  } finally {
    await rm(dir, { force: true, recursive: true });
  }

  const textures = gltf.getRoot().listTextures();

  if (textures.some((t) => t.getMimeType() === "image/ktx2")) {
    gltf.createExtension(KHRTextureBasisu).setRequired(true);
  }

  if (!textures.some((t) => t.getMimeType() === "image/webp")) {
    for (const ext of gltf.getRoot().listExtensionsUsed()) {
      if (ext instanceof EXTTextureWebP) {
        ext.dispose();
      }
    }
  }

  return report;
};

const encode = async (gltf, sourceBits, mode) => {
  const copy = cloneDocument(gltf);

  const note =
    mode === "draco"
      ? (await dracoGeometry(copy, sourceBits), "draco")
      : await meshoptGeometry(copy, sourceBits);

  return { bytes: await io.writeBinary(copy), mode, note };
};

const kb = (bytes) => `${(bytes.length / 1024).toFixed(0)} KB`;

// --geometry auto: both encodings, meshopt kept unless it is more than
// MESHOPT_TOLERANCE larger than Draco.
const encodeGeometry = async (gltf, sourceBits) => {
  if (GEOMETRY !== "auto") {
    return encode(gltf, sourceBits, GEOMETRY);
  }

  if (FLOAT_GEOMETRY.test(basename(input))) {
    const dracoed = await encode(gltf, sourceBits, "draco");

    return { ...dracoed, note: "auto: draco (geometry baked at runtime)" };
  }

  const meshopt = await encode(gltf, sourceBits, "meshopt");
  const dracoed = await encode(gltf, sourceBits, "draco");

  const pick =
    meshopt.bytes.length <= dracoed.bytes.length * (1 + MESHOPT_TOLERANCE)
      ? meshopt
      : dracoed;

  return {
    ...pick,
    note: `auto: meshopt ${kb(meshopt.bytes)} / draco ${kb(dracoed.bytes)} -> ${pick.mode} (${pick.note})`,
  };
};

const glb = await readFile(input);
const sourceBits = sourceDracoBits(glb);
const gltf = await io.readBinary(new Uint8Array(glb));

const mergeReport =
  MERGE_CELL > 0 ? await mergeDrawCalls(gltf, MERGE_CELL) : "";

const report = await processTextures(gltf);
const encoded = await encodeGeometry(gltf, sourceBits);

// Re-encoding an already tight Draco file can come out a few KB larger; an
// untouched file then stays byte for byte as it was.
const untouched =
  GEOMETRY === "auto" &&
  encoded.mode === "draco" &&
  MERGE_CELL === 0 &&
  report.length === 0 &&
  Object.keys(sourceBits).length > 0 &&
  glb.length <= encoded.bytes.length;

await writeFile(output, untouched ? glb : encoded.bytes);

console.log(
  `${basename(input)} source draco bits ${JSON.stringify(sourceBits)}: ${encoded.note}${untouched ? ", source kept (no smaller)" : ""} ${mergeReport}`
);

console.log(report.toSorted().join("\n"));
