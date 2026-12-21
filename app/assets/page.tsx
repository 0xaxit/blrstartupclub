import { readFile, readdir, stat } from "node:fs/promises";
import path from "node:path";

import type { Metadata } from "next";
import Link from "next/link";

import { AssetBrowser } from "@/components/assets/asset-browser";
import {
  categoryFor,
  formatBytes,
  licenceFor,
} from "@/components/assets/catalog";
import type { AssetEntry } from "@/components/assets/catalog";
import lock from "@/scripts/assets.lock.json";

// Static page: the lock file, the logo folders and the licence texts are read
// at build time. Every download goes straight to the asset bucket.

export const metadata: Metadata = {
  description:
    "Browse, preview and download the open-sourced 3D models, audio, renders and data behind the Indiranagar 3D map, with each file's licence.",
  title: "Assets — Indiranagar in 3D",
};

// Read only while the page is prerendered at build time, so these reads must
// not pull the project into the server bundle's file trace.
const ROOT = process.cwd();

// Turbopack reads its ignore marker only inside the call.
const projectPath = (...parts: string[]) =>
  // oxlint-disable-next-line eslint/no-inline-comments
  path.join(/* turbopackIgnore: true */ ROOT, ...parts);

const THUMB_FOLDER = "asset-thumbs";
const LOGO_FOLDERS = ["indiranagar/logos", "indiranagar/jobs"];
const LICENCE_FILES = ["LICENSE-ASSETS.md", "TRADEMARKS.md"];

const link =
  "underline underline-offset-4 hover:text-foreground focus-visible:ring-ochre rounded-sm focus-visible:ring-2 focus-visible:outline-none";

const entry = (
  assetPath: string,
  bytes: number,
  source: AssetEntry["source"]
): AssetEntry => ({
  bytes,
  category: categoryFor(assetPath),
  licence: licenceFor(assetPath),
  path: assetPath,
  source,
});

const readLogos = async () => {
  const folders = await Promise.all(
    LOGO_FOLDERS.map(async (folder) => {
      const names = await readdir(projectPath("public", folder));

      return Promise.all(
        names
          .filter((name) => !name.startsWith("."))
          .toSorted()
          .map(async (name) => {
            const assetPath = `${folder}/${name}`;
            const info = await stat(projectPath("public", assetPath));

            return entry(assetPath, info.size, "site");
          })
      );
    })
  );

  return folders.flat();
};

// Thumbnails from scripts/assets/render-thumbs.mjs, keyed by model path.
const readThumbs = async () => {
  const names = await readdir(projectPath("public", THUMB_FOLDER), {
    recursive: true,
  });

  return new Set(names.filter((name) => name.endsWith(".webp")));
};

const thumbFor = (assetPath: string, thumbs: Set<string>) => {
  const name = assetPath.replace(/\.glb$/u, ".webp");

  return thumbs.has(name) ? `/${THUMB_FOLDER}/${name}` : undefined;
};

const readLicenceFiles = () =>
  Promise.all(
    LICENCE_FILES.map(async (name) => ({
      name,
      text: await readFile(projectPath(name), "utf-8"),
    }))
  );

const AssetsPage = async () => {
  const [logos, licenceFiles, thumbs] = await Promise.all([
    readLogos(),
    readLicenceFiles(),
    readThumbs(),
  ]);

  const assets = [
    ...lock.files.map((file) => ({
      ...entry(file.path, file.bytes, "bucket"),
      thumb: thumbFor(file.path, thumbs),
    })),
    ...logos,
  ].toSorted((a, b) => a.path.localeCompare(b.path));

  const total = assets.reduce((sum, { bytes }) => sum + bytes, 0);

  return (
    <main className="bg-background text-foreground mx-auto flex w-full max-w-5xl flex-col gap-8 px-4 py-8 sm:px-8 sm:py-12">
      <header className="flex flex-col gap-3">
        <Link
          className={`text-muted w-fit text-xs font-medium ${link}`}
          href="/"
        >
          ← Back to the map
        </Link>
        <p className="text-muted text-xs font-medium tracking-widest uppercase">
          blr startup club · open assets · {lock.version}
        </p>
        <h1 className="text-5xl font-black tracking-tight sm:text-6xl">
          Assets
        </h1>
        <p className="text-muted max-w-2xl text-sm leading-6">
          Every runtime file behind the Indiranagar map: {assets.length} files,{" "}
          {formatBytes(total)}. Preview any of them, download one, or pick
          several and save them as a single .zip. Downloads come straight from
          the asset bucket, and every zip carries the licence texts and an
          ATTRIBUTION.txt for the files in it.
        </p>
      </header>

      <AssetBrowser
        assets={assets}
        licenceFiles={licenceFiles}
        version={lock.version}
      />
    </main>
  );
};

export default AssetsPage;
