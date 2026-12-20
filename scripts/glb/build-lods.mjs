/* oxlint-disable no-await-in-loop, unicorn/import-style -- sequential offline CLI batch over a few files */
// Builds public/indiranagar/lods.glb: LOD1 / LOD2 geometry for every heavy
// instanced prop in the district GLBs (vehicles, people, trees, tanks...).
// components/indiranagar/instance-chunks.ts loads it after the map is up and
// swaps the far instances onto these meshes.
//
// Run from the repo root (gltf-transform, draco3dgltf and meshoptimizer are
// devDependencies, so `pnpm install` is all the setup it needs):
//   node scripts/glb/build-lods.mjs OUT.glb avenue.glb props.glb district.glb
//
// Environment (both optional):
//   MIN_TRIANGLES  skip props with fewer triangles than this (default 60)
//   MIN_TOTAL      skip props whose triangles x instance count is below this
//                  (default 3000)
//
// - Hard-surface meshes (vehicles, people, bark, tanks) are simplified with
//   meshoptimizer against an absolute error budget. The error each level
//   actually reached sets its switch distance: the distance where that error
//   is under one pixel at 1080p and the explore FOV, so the swap cannot be
//   seen at gameplay distances.
// - Alpha-tested leaf cards cannot be simplified (each card is its own
//   island), so they are thinned: a deterministic subset is kept, biased to
//   the crown's outside, and each kept card grows to keep the crown's density.
// - Each LOD node carries extras { key, level, distance, srcVertices,
//   srcIndices }. `key` is the source glTF node name (three.js keeps it as
//   userData.name), and the source counts let the runtime refuse an LOD whose
//   source GLB has since been rebuilt.
import { Document, NodeIO } from "@gltf-transform/core";
import { ALL_EXTENSIONS } from "@gltf-transform/extensions";
import { dedup, draco, prune } from "@gltf-transform/functions";
import draco3d from "draco3dgltf";
import { MeshoptSimplifier } from "meshoptimizer";

const [outFile, ...inputs] = process.argv.slice(2);

if (!outFile || inputs.length === 0) {
  throw new Error("usage: node build-lods.mjs OUT.glb SRC.glb...");
}

await MeshoptSimplifier.ready;

const io = new NodeIO()
  .registerExtensions(ALL_EXTENSIONS)
  .registerDependencies({
    "draco3d.decoder": await draco3d.createDecoderModule(),
    "draco3d.encoder": await draco3d.createEncoderModule(),
  });

// Screen-space budget: metres of error per metre of distance for one pixel at
// 1080p with the explore camera's 64 degree vertical FOV.
const EXPLORE_FOV_DEG = 64;
const SCREEN_HEIGHT = 1080;
const PIXEL_TOLERANCE = 1;

const RAD_PER_PIXEL =
  (2 * Math.tan((EXPLORE_FOV_DEG * Math.PI) / 360)) / SCREEN_HEIGHT;

const distanceForError = (error) => error / (RAD_PER_PIXEL * PIXEL_TOLERANCE);

// Planned switch distances; the error budgets follow from them.
const LEVELS = [
  { level: 1, maxRatio: 0.7, minDistance: 22, targetDistance: 32 },
  { level: 2, maxRatio: 0.6, minDistance: 60, targetDistance: 85 },
];

// Leaf-card thinning per level: kept fraction and the card growth exponent.
const CARDS = [
  { distance: 55, grow: 0.35, keep: 0.5, level: 1 },
  { distance: 130, grow: 0.38, keep: 0.25, level: 2 },
];

const MIN_TRIANGLES = Number(process.env.MIN_TRIANGLES ?? "60");
const MIN_TOTAL = Number(process.env.MIN_TOTAL ?? "3000");
const MAX_CARD_ISLAND = 4;
const CARD_SHARE = 0.9;

// three.js PropertyBinding.sanitizeNodeName
const sanitize = (name) =>
  name.replaceAll(/\s/gu, "_").replaceAll(/[[\].:/]/gu, "");

// Variant parts ("<body>__<material>") switch together.
const groupOf = (name) => {
  const cut = name.indexOf("__");

  return cut === -1 ? name : name.slice(0, cut);
};

const readPrim = (prim) => {
  const pos = prim.getAttribute("POSITION");
  const count = pos.getCount();
  const attrs = {};

  for (const semantic of prim.listSemantics()) {
    const a = prim.getAttribute(semantic);
    const size = a.getElementSize();
    const arr = new Float32Array(count * size);
    const el = [];

    for (let i = 0; i < count; i += 1) {
      a.getElement(i, el);

      for (let k = 0; k < size; k += 1) {
        arr[i * size + k] = el[k];
      }
    }

    attrs[semantic] = { arr, size };
  }

  const idx = prim.getIndices();

  const indices = idx
    ? Uint32Array.from(idx.getArray())
    : Uint32Array.from({ length: count }, (_, i) => i);

  return { attrs, count, indices };
};

// Integer hash (murmur3 finaliser) for a deterministic card order.
/* oxlint-disable no-bitwise, unicorn/prefer-math-trunc -- bit mixing is the point */
const hash01 = (n) => {
  let x = (n + 0x9e_37_79_b9) | 0;
  x = Math.imul(x ^ (x >>> 16), 0x85_eb_ca_6b);
  x = Math.imul(x ^ (x >>> 13), 0xc2_b2_ae_35);
  x ^= x >>> 16;

  return (x >>> 0) / 4_294_967_296;
};
/* oxlint-enable no-bitwise, unicorn/prefer-math-trunc */

// Union-find islands over position-welded vertices.
const islands = (indices, positions) => {
  const remap = MeshoptSimplifier.generatePositionRemap(positions, 3);
  const parent = Int32Array.from({ length: remap.length }, (_, i) => i);

  const find = (a) => {
    let x = a;

    while (parent[x] !== x) {
      parent[x] = parent[parent[x]];
      x = parent[x];
    }

    return x;
  };

  for (let t = 0; t < indices.length; t += 3) {
    const a = find(remap[indices[t]]);

    for (let k = 1; k < 3; k += 1) {
      const b = find(remap[indices[t + k]]);

      if (a !== b) {
        parent[b] = a;
      }
    }
  }

  const byRoot = new Map();

  for (let t = 0; t < indices.length; t += 3) {
    const r = find(remap[indices[t]]);
    const list = byRoot.get(r) ?? [];
    list.push(t);
    byRoot.set(r, list);
  }

  return [...byRoot.values()];
};

const isCardMesh = (prim, groups) => {
  const alpha = prim.getMaterial()?.getAlphaMode();

  if (alpha !== "MASK" && alpha !== "BLEND") {
    return false;
  }

  const small = groups.filter((g) => g.length <= MAX_CARD_ISLAND).length;

  return small / groups.length >= CARD_SHARE;
};

// Rebuild a compact vertex set from an index list (+ optional per-vertex
// position override).
const compact = (src, indices, positions = src.attrs.POSITION.arr) => {
  const map = new Int32Array(src.count).fill(-1);
  let n = 0;
  const out = new Uint32Array(indices.length);

  for (let i = 0; i < indices.length; i += 1) {
    const v = indices[i];

    if (map[v] === -1) {
      map[v] = n;
      n += 1;
    }

    out[i] = map[v];
  }

  const attrs = {};

  for (const [semantic, { arr, size }] of Object.entries(src.attrs)) {
    const from = semantic === "POSITION" ? positions : arr;
    const dst = new Float32Array(n * size);

    for (let v = 0; v < src.count; v += 1) {
      const m = map[v];

      if (m !== -1) {
        for (let k = 0; k < size; k += 1) {
          dst[m * size + k] = from[v * size + k];
        }
      }
    }

    attrs[semantic] = { arr: dst, size };
  }

  return { attrs, count: n, indices: out };
};

const thinCards = (src, groups, { keep, grow }) => {
  const pos = src.attrs.POSITION.arr;

  // Crown centre and radius from the card centroids.
  const cents = groups.map((tris) => {
    const c = [0, 0, 0];
    let k = 0;

    for (const t of tris) {
      for (let j = 0; j < 3; j += 1) {
        const v = src.indices[t + j];
        c[0] += pos[v * 3];
        c[1] += pos[v * 3 + 1];
        c[2] += pos[v * 3 + 2];
        k += 1;
      }
    }

    return c.map((x) => x / k);
  });

  const centre = [0, 1, 2].map(
    (a) => cents.reduce((s, c) => s + c[a], 0) / cents.length
  );

  const radial = cents.map((c) =>
    Math.hypot(c[0] - centre[0], (c[1] - centre[1]) * 0.7, c[2] - centre[2])
  );

  const maxR = Math.max(...radial, 1e-6);

  const scored = groups.map((tris, i) => ({
    i,
    score: hash01(i * 7919 + tris.length) * (0.35 + 0.65 * (radial[i] / maxR)),
  }));

  scored.sort((a, b) => b.score - a.score);
  const kept = scored.slice(0, Math.max(1, Math.round(groups.length * keep)));
  const scale = keep ** -grow;
  const moved = Float32Array.from(pos);
  const indices = [];
  const done = new Set();

  for (const { i } of kept) {
    const c = cents[i];

    for (const t of groups[i]) {
      for (let j = 0; j < 3; j += 1) {
        const v = src.indices[t + j];
        indices.push(v);

        if (!done.has(v)) {
          done.add(v);

          for (let a = 0; a < 3; a += 1) {
            moved[v * 3 + a] = c[a] + (pos[v * 3 + a] - c[a]) * scale;
          }
        }
      }
    }
  }

  return compact(src, Uint32Array.from(indices), moved);
};

// Attribute weights in metres of error per unit of attribute change; meshopt
// weighs attributes against positions normalised to the mesh's extent, so
// they are divided by that extent below.
const NORMAL_WEIGHT = 0.3;
const COLOR_WEIGHT = 0.25;
const UV_WEIGHT = 0.2;

const simplifyTo = (src, absError, hasTexture, allowPrune) => {
  const pos = src.attrs.POSITION.arr;
  // Attribute stream: normal (3) + colour (3) + uv (2); weights keep shading,
  // painted vertex colours and texture seams in place.
  const n = src.attrs.NORMAL?.arr;
  const col = src.attrs.COLOR_0;
  const uv = src.attrs.TEXCOORD_0?.arr;
  const stride = 8;
  const packed = new Float32Array(src.count * stride);

  for (let v = 0; v < src.count; v += 1) {
    const o = v * stride;

    if (n) {
      packed[o] = n[v * 3];
      packed[o + 1] = n[v * 3 + 1];
      packed[o + 2] = n[v * 3 + 2];
    }

    if (col) {
      packed[o + 3] = col.arr[v * col.size];
      packed[o + 4] = col.arr[v * col.size + 1];
      packed[o + 5] = col.arr[v * col.size + 2];
    }

    if (uv) {
      packed[o + 6] = uv[v * 2];
      packed[o + 7] = uv[v * 2 + 1];
    }
  }

  const scale = MeshoptSimplifier.getScale(pos, 3);
  const nw = NORMAL_WEIGHT / scale;
  const cw = col ? COLOR_WEIGHT / scale : 0;
  const uw = hasTexture ? UV_WEIGHT / scale : 0;
  const weights = [nw, nw, nw, cw, cw, cw, uw, uw];

  const [indices, error] = MeshoptSimplifier.simplifyWithAttributes(
    src.indices,
    pos,
    3,
    packed,
    stride,
    weights,
    null,
    0,
    absError,
    // Pruning drops whole small parts (a garland, a mirror); only allowed at
    // LOD2, where they are under a pixel wide.
    allowPrune
      ? ["Prune", "Permissive", "ErrorAbsolute"]
      : ["Permissive", "ErrorAbsolute"]
  );

  return { error, geo: compact(src, indices) };
};

const ACCESSOR_TYPES = { 1: "SCALAR", 2: "VEC2", 3: "VEC3", 4: "VEC4" };
const lodDoc = new Document();
const buffer = lodDoc.createBuffer();
const scene = lodDoc.createScene("lods");

const addLod = (geo, name, extras) => {
  // Everything pruned (a lamp lens at 100 m): an empty node tells the
  // runtime to draw nothing at this level.
  if (geo.indices.length < 3) {
    scene.addChild(
      lodDoc.createNode(name).setExtras({ ...extras, empty: true })
    );

    return;
  }

  const prim = lodDoc.createPrimitive();

  for (const [semantic, { arr, size }] of Object.entries(geo.attrs)) {
    prim.setAttribute(
      semantic,
      lodDoc
        .createAccessor()
        .setType(ACCESSOR_TYPES[size])
        .setArray(arr)
        .setBuffer(buffer)
    );
  }

  prim.setIndices(
    lodDoc
      .createAccessor()
      .setType("SCALAR")
      .setArray(geo.indices)
      .setBuffer(buffer)
  );
  const mesh = lodDoc.createMesh(name).addPrimitive(prim);
  const node = lodDoc.createNode(name).setMesh(mesh).setExtras(extras);
  scene.addChild(node);
};

const report = [];
let srcTotal = 0;
const lodTotal = [0, 0];

for (const file of inputs) {
  const doc = await io.read(file);
  const nameCount = new Map();

  for (const node of doc.getRoot().listNodes()) {
    const key = node.getName();
    nameCount.set(key, (nameCount.get(key) ?? 0) + 1);
  }

  const pending = new Map();

  for (const node of doc.getRoot().listNodes()) {
    const inst = node.getExtension("EXT_mesh_gpu_instancing");
    const mesh = node.getMesh();

    if (!inst || !mesh || mesh.listPrimitives().length !== 1) {
      continue;
    }

    const key = node.getName();

    if (nameCount.get(key) !== 1) {
      console.warn(`skip ${node.getName()}: name not unique`);
      continue;
    }

    const [prim] = mesh.listPrimitives();

    if (prim.getMode() !== 4 || !prim.getAttribute("POSITION")) {
      continue;
    }

    const count = inst.listAttributes()[0]?.getCount() ?? 0;
    const src = readPrim(prim);
    const tris = src.indices.length / 3;

    if (tris < MIN_TRIANGLES || tris * count < MIN_TOTAL) {
      continue;
    }

    const groups = islands(src.indices, src.attrs.POSITION.arr);
    const material = prim.getMaterial();
    const hasTexture = Boolean(material?.getBaseColorTexture());

    // UVs of an untextured material are dead weight in the download.
    const anyTexture = material
      ? material.listTextures?.().length > 0 ||
        Boolean(
          material.getBaseColorTexture() ||
          material.getEmissiveTexture() ||
          material.getNormalTexture() ||
          material.getOcclusionTexture() ||
          material.getMetallicRoughnessTexture()
        )
      : false;

    if (!anyTexture) {
      delete src.attrs.TEXCOORD_0;
    }

    const levels = [];

    if (isCardMesh(prim, groups)) {
      for (const card of CARDS) {
        const geo = thinCards(src, groups, card);
        levels.push({
          distance: card.distance,
          geo,
          kind: "cards",
          level: card.level,
        });
      }
    } else {
      let prev = tris;

      for (const spec of LEVELS) {
        const budget = spec.targetDistance * RAD_PER_PIXEL * PIXEL_TOLERANCE;

        const { error, geo } = simplifyTo(
          src,
          budget,
          hasTexture,
          spec.level === 2
        );

        const t = geo.indices.length / 3;

        if (t > prev * spec.maxRatio) {
          continue;
        }

        prev = t;
        levels.push({
          distance: Math.max(spec.minDistance, distanceForError(error)),
          error,
          geo,
          kind: "simplify",
          level: spec.level,
        });
      }
    }

    if (levels.length === 0) {
      continue;
    }

    srcTotal += tris * count;
    const group = groupOf(node.getName());
    const list = pending.get(group) ?? [];
    list.push({ count, key, levels, name: node.getName(), src, tris });
    pending.set(group, list);
  }

  for (const [group, list] of pending) {
    // Parts of one variant switch at the furthest distance any part needs.
    const dist = new Map();

    for (const item of list) {
      for (const l of item.levels) {
        dist.set(l.level, Math.max(dist.get(l.level) ?? 0, l.distance));
      }
    }

    // LOD2 must stay behind LOD1.
    if (dist.has(1) && dist.has(2)) {
      dist.set(2, Math.max(dist.get(2), dist.get(1) * 1.8));
    }

    for (const item of list) {
      for (const l of item.levels) {
        const t = l.geo.indices.length / 3;
        lodTotal[l.level - 1] += t * item.count;
        addLod(l.geo, `${sanitize(item.key)}~lod${l.level}`, {
          distance: Number(dist.get(l.level).toFixed(1)),
          key: item.key,
          level: l.level,
          srcIndices: item.src.indices.length,
          srcVertices: item.src.count,
        });
        report.push(
          `${file.split("/").pop()} ${item.name} x${item.count} ${item.tris} -> L${l.level} ${t} (${((t / item.tris) * 100).toFixed(0)}%) @${dist.get(l.level).toFixed(0)}m ${l.kind}${l.error === undefined ? "" : ` err=${(l.error * 100).toFixed(1)}cm`} group=${group}`
        );
      }
    }
  }
}

console.log(report.join("\n"));

await lodDoc.transform(
  dedup(),
  prune(),
  // Draco: the page already loads its decoder for the district GLBs, and it
  // packs these many small meshes far tighter than meshopt (1.7 vs 2.5 MB gz).
  draco({
    quantizeColor: 8,
    quantizeNormal: 8,
    quantizePosition: 12,
    quantizeTexcoord: 10,
  })
);

await io.write(outFile, lodDoc);

console.log(
  `\nsource instanced tris ${srcTotal} -> all-LOD1 ${lodTotal[0]} all-LOD2 ${lodTotal[1]} (only meshes with that level counted)`
);
