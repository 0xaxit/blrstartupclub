#!/usr/bin/env node
// Publishes the large runtime assets to Cloudflare R2, or pulls them back for
// local development.
//
//   node scripts/upload-assets.mjs [--bucket NAME] [--version v3]   upload public/ assets
//   node scripts/upload-assets.mjs --pull [--base URL]              download into public/
//
// Upload uses `npx wrangler r2 object put` (run `npx wrangler login` first)
// and writes scripts/assets.lock.json (path, bytes, sha256, version). Pull
// reads that lock file and fetches each file from --base, defaulting to
// NEXT_PUBLIC_ASSET_BASE. Objects are immutable under their version prefix,
// so bump --version whenever an asset changes.
//
// Files go up and down one at a time on purpose (wrangler is spawned per
// object; keeps output readable and avoids rate limits).
/* eslint-disable no-await-in-loop */
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import {
  mkdir,
  mkdtemp,
  readdir,
  readFile,
  rm,
  writeFile,
} from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { brotliCompressSync, constants as zlibConstants } from "node:zlib";

const ROOT = path.join(import.meta.dirname, "..");
const PUBLIC_DIR = path.join(ROOT, "public");
const LOCK = path.join(ROOT, "scripts", "assets.lock.json");

// Served from R2: everything under these public/ folders.
const ASSET_DIRS = ["indiranagar", "real"];

// Small brand logos for the job board stay in public/ and in git.
const KEEP_LOCAL = ["indiranagar/jobs/", "indiranagar/logos/"];

const CONTENT_TYPES = {
  ".glb": "model/gltf-binary",
  ".hdr": "image/vnd.radiance",
  ".json": "application/json",
  ".m4a": "audio/mp4",
  ".mp3": "audio/mpeg",
  ".ogg": "audio/ogg",
  ".png": "image/png",
  ".svg": "image/svg+xml",
  ".webp": "image/webp",
};

// r2.dev cannot compress on the fly, so these types are stored brotli-encoded
// (Content-Encoding: br). Browsers decode them transparently, and Cloudflare
// decodes them for clients that do not accept br. mp3 / webp / png are
// already compressed and go up as they are.
const BROTLI_TYPES = new Set([".glb", ".hdr", ".json", ".svg"]);

// Only keep the brotli copy if it saves at least this share of the bytes.
const BROTLI_MIN_SAVING = 0.05;

const args = process.argv.slice(2);

const flag = (name, fallback) => {
  const index = args.indexOf(name);

  return index === -1 ? fallback : args[index + 1];
};

const walk = async (dir) => {
  const entries = await readdir(dir, { withFileTypes: true });

  const nested = await Promise.all(
    entries.map((entry) => {
      const entryPath = path.join(dir, entry.name);

      return entry.isDirectory() ? walk(entryPath) : [entryPath];
    })
  );

  return nested.flat();
};

const listAssets = async () => {
  const groups = await Promise.all(
    ASSET_DIRS.map((dir) => walk(path.join(PUBLIC_DIR, dir)))
  );

  return groups
    .flat()
    .map((file) => path.relative(PUBLIC_DIR, file).split("\\").join("/"))
    .filter((file) => !file.split("/").at(-1)?.startsWith("."))
    .filter((file) => !KEEP_LOCAL.some((prefix) => file.startsWith(prefix)))
    .toSorted();
};

const upload = async () => {
  const bucket = flag(
    "--bucket",
    process.env.R2_BUCKET ?? "blrstartupclub-assets"
  );

  const version = flag("--version");

  // Objects are immutable under their version prefix: never reuse one.
  if (!version) {
    throw new Error("Pass --version vN with a new, unused version prefix.");
  }

  const files = [];
  const scratch = await mkdtemp(path.join(tmpdir(), "blr-assets-"));
  let sent = 0;

  for (const asset of await listAssets()) {
    const absolute = path.join(PUBLIC_DIR, asset);
    const body = await readFile(absolute);
    const extension = path.extname(asset);
    const type = CONTENT_TYPES[extension] ?? "application/octet-stream";
    let source = absolute;
    let wireBytes = body.byteLength;
    const encoding = [];

    if (BROTLI_TYPES.has(extension)) {
      const packed = brotliCompressSync(body, {
        params: {
          [zlibConstants.BROTLI_PARAM_QUALITY]:
            zlibConstants.BROTLI_MAX_QUALITY,
          [zlibConstants.BROTLI_PARAM_SIZE_HINT]: body.byteLength,
        },
      });

      if (packed.byteLength <= body.byteLength * (1 - BROTLI_MIN_SAVING)) {
        source = path.join(scratch, asset.split("/").join("__"));
        await writeFile(source, packed);
        encoding.push("--content-encoding", "br");
        wireBytes = packed.byteLength;
      }
    }

    sent += wireBytes;

    execFileSync(
      "npx",
      [
        "wrangler",
        "r2",
        "object",
        "put",
        `${bucket}/${version}/${asset}`,
        "--file",
        source,
        "--content-type",
        type,
        ...encoding,
        "--cache-control",
        "public, max-age=31536000, immutable",
        "--remote",
      ],
      { stdio: ["ignore", "ignore", "inherit"] }
    );
    files.push({
      bytes: body.byteLength,
      path: asset,
      sha256: createHash("sha256").update(body).digest("hex"),
    });
    process.stdout.write(
      `uploaded ${version}/${asset}${encoding.length > 0 ? " (br)" : ""}\n`
    );
  }

  await rm(scratch, { force: true, recursive: true });

  await writeFile(
    LOCK,
    `${JSON.stringify({ bucket, files, version }, null, 2)}\n`
  );
  const total = files.reduce((sum, file) => sum + file.bytes, 0);
  process.stdout.write(
    `${files.length} files, ${(total / 1e6).toFixed(1)} MB (${(sent / 1e6).toFixed(1)} MB on the wire) -> ${bucket}/${version}\n`
  );
};

const pull = async () => {
  const base = (
    flag("--base", process.env.NEXT_PUBLIC_ASSET_BASE) ?? ""
  ).replace(/\/$/u, "");

  if (!base) {
    throw new Error(
      "Set NEXT_PUBLIC_ASSET_BASE or pass --base <public bucket URL>/<version>."
    );
  }

  const lock = JSON.parse(await readFile(LOCK, "utf-8"));

  for (const file of lock.files) {
    const target = path.join(PUBLIC_DIR, file.path);
    const existing = await readFile(target).catch(() => null);

    if (
      existing &&
      createHash("sha256").update(existing).digest("hex") === file.sha256
    ) {
      continue;
    }

    const response = await fetch(`${base}/${file.path}`);

    if (!response.ok) {
      throw new Error(`GET ${file.path} failed: ${response.status}`);
    }

    await mkdir(path.dirname(target), { recursive: true });
    await writeFile(target, Buffer.from(await response.arrayBuffer()));
    process.stdout.write(`pulled ${file.path}\n`);
  }
};

await (args.includes("--pull") ? pull() : upload());
