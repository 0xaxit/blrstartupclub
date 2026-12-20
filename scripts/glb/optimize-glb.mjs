/* oxlint-disable no-await-in-loop, unicorn/import-style -- sequential offline CLI batch over a few files */
// Post-export optimiser for the Indiranagar GLBs (run after every Blender
// export, before build-lods.mjs). Run from the repo root (gltf-transform,
// draco3dgltf and sharp are devDependencies, so `pnpm install` is the only
// setup), with toktx (KTX-Software 4.x) installed for --ktx:
//   node scripts/glb/optimize-glb.mjs IN.glb OUT.glb [--ktx none|selective|all]
//        [--max 2048] [--merge 200]
//
// Environment (all optional):
//   TOKTX           path to the toktx binary (default: `toktx` on PATH)
//   JOBS            parallel toktx processes (default 8)
//   MIN_EFFICIENCY  --ktx selective threshold, see below (default 0.03)
//
// 0. Draw calls (--merge CELL): plain (non-instanced) nodes that share a mesh
//    become one EXT_mesh_gpu_instancing node, and plain meshes with the same
//    material inside the same CELL-metre ground cell are joined into one
//    mesh (cells keep frustum culling useful). Meshes the explore camera
//    treats as see-through (camera-obstacles.ts SEE_THROUGH, by name) are
//    never joined with solid ones. Instanced props are left alone.
// 1. Geometry: Draco re-encoded at the slowest / tightest encoder setting with
//    the same quantization bits the file was exported with (read from its
//    Draco streams), so vertices land on the same grid: ~20-30% smaller
//    downloads, no visual change.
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

import { NodeIO } from "@gltf-transform/core";
import {
  ALL_EXTENSIONS,
  EXTTextureWebP,
  KHRTextureBasisu,
} from "@gltf-transform/extensions";
import {
  draco,
  flatten,
  getBounds,
  instance,
  join as joinMeshes,
} from "@gltf-transform/functions";
import draco3d from "draco3dgltf";
import sharp from "sharp";

const run = promisify(execFile);
const args = process.argv.slice(2);
const [input, output] = args;

const option = (flag, fallback) => {
  const i = args.indexOf(flag);

  return i === -1 ? fallback : args[i + 1];
};

const KTX_MODE = option("--ktx", "none");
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

const io = new NodeIO()
  .registerExtensions(ALL_EXTENSIONS)
  .registerDependencies({
    "draco3d.decoder": decoderModule,
    "draco3d.encoder": await draco3d.createEncoderModule(),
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

// --- main -----------------------------------------------------------------------

const glb = await readFile(input);
const bits = sourceDracoBits(glb);
const doc = await io.readBinary(new Uint8Array(glb));
const mergeReport = MERGE_CELL > 0 ? await mergeDrawCalls(doc, MERGE_CELL) : "";
const dir = await mkdtemp(join(tmpdir(), "optglb-"));
const report = [];

try {
  const queue = doc
    .getRoot()
    .listTextures()
    .map((texture, index) => async () => {
      const line = await processTexture(
        doc,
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
      // eslint-disable-next-line no-await-in-loop
      await queue.shift()();
    }
  });

  await Promise.all(workers);
} finally {
  await rm(dir, { force: true, recursive: true });
}

const textures = doc.getRoot().listTextures();

if (textures.some((t) => t.getMimeType() === "image/ktx2")) {
  doc.createExtension(KHRTextureBasisu).setRequired(true);
}

if (!textures.some((t) => t.getMimeType() === "image/webp")) {
  for (const ext of doc.getRoot().listExtensionsUsed()) {
    if (ext instanceof EXTTextureWebP) {
      ext.dispose();
    }
  }
}

// Same grid as the export (district.py: 12 / 11 / 8 bits, normals 8; Blender
// defaults elsewhere: 14 / 12 / 10, normals 10).
const position = bits.position ?? 14;

await doc.transform(
  draco({
    encodeSpeed: 0,
    quantizeColor: bits.color ?? (position <= 12 ? 8 : 10),
    quantizeGeneric: position <= 12 ? 10 : 12,
    quantizeNormal: position <= 12 ? 8 : 10,
    quantizePosition: position,
    quantizeTexcoord: bits.texcoord ?? (position <= 12 ? 11 : 12),
  })
);

await writeFile(output, await io.writeBinary(doc));

console.log(
  `${basename(input)} draco bits ${JSON.stringify(bits)} ${mergeReport}`
);

console.log(report.toSorted().join("\n"));
