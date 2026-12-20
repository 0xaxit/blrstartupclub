import { readFile, readdir, stat } from "node:fs/promises";
import path from "node:path";

import type { Metadata } from "next";
import Link from "next/link";

import { AssetBrowser } from "@/components/assets/asset-browser";
import {
  CC_BY_URL,
  LICENCES,
  OSM_COPYRIGHT_URL,
  OSM_CREDIT,
  PROJECT_CREDIT,
  categoryFor,
  formatBytes,
  licenceFor,
} from "@/components/assets/catalog";
import type { AssetEntry, LicenceId } from "@/components/assets/catalog";
import lock from "@/scripts/assets.lock.json";

// Static page: the lock file, the logo folders and the licence texts are read
// at build time. Every download goes straight to the asset bucket.

export const metadata: Metadata = {
  description:
    "Browse, preview and download the open-sourced 3D models, audio, renders and data behind the Indiranagar 3D map, with each file's licence.",
  title: "Assets — Indiranagar in 3D",
};

const ROOT = process.cwd();
const LOGO_FOLDERS = ["indiranagar/logos", "indiranagar/jobs"];
const LICENCE_FILES = ["LICENSE-ASSETS.md", "TRADEMARKS.md"];
const DRAFT_NOTICE = /^>\s*\*\*Draft\b/mu;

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
      const names = await readdir(path.join(ROOT, "public", folder));

      return Promise.all(
        names
          .filter((name) => !name.startsWith("."))
          .toSorted()
          .map(async (name) => {
            const assetPath = `${folder}/${name}`;
            const info = await stat(path.join(ROOT, "public", assetPath));

            return entry(assetPath, info.size, "site");
          })
      );
    })
  );

  return folders.flat();
};

const readLicenceFiles = () =>
  Promise.all(
    LICENCE_FILES.map(async (name) => ({
      name,
      text: await readFile(path.join(ROOT, name), "utf-8"),
    }))
  );

const LICENCE_ORDER: LicenceId[] = [
  "cc-by-4.0",
  "odbl-1.0",
  "cc0-1.0",
  "trademark",
  "game-use",
];

const LicenceSummary = ({ assets }: { assets: AssetEntry[] }) => (
  <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
    {LICENCE_ORDER.map((id) => {
      const info = LICENCES[id];
      const files = assets.filter((asset) => asset.licence.id === id);

      return (
        <li className="bg-chip rounded-2xl px-4 py-3 shadow-sm" key={id}>
          <p className="flex items-baseline justify-between gap-2 text-sm font-semibold">
            {info.url ? (
              <a
                className={link}
                href={info.url}
                rel="noopener noreferrer"
                target="_blank"
              >
                {info.label}
                <span className="sr-only"> (opens in a new tab)</span>
              </a>
            ) : (
              info.label
            )}
            <span className="text-muted font-mono text-xs tabular-nums">
              {files.length} {files.length === 1 ? "file" : "files"}
            </span>
          </p>
          <p className="text-muted mt-1 text-xs leading-5">{info.summary}</p>
        </li>
      );
    })}
  </ul>
);

const AssetsPage = async () => {
  const [logos, licenceFiles] = await Promise.all([
    readLogos(),
    readLicenceFiles(),
  ]);

  const assets = [
    ...lock.files.map((file) => entry(file.path, file.bytes, "bucket")),
    ...logos,
  ].toSorted((a, b) => a.path.localeCompare(b.path));

  const total = assets.reduce((sum, { bytes }) => sum + bytes, 0);

  const draft = licenceFiles.some(
    ({ name, text }) => name === "LICENSE-ASSETS.md" && DRAFT_NOTICE.test(text)
  );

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

      <section
        aria-labelledby="licence-heading"
        className="flex flex-col gap-4"
      >
        <h2 className="text-xl font-black tracking-tight" id="licence-heading">
          Licences and attribution
        </h2>
        {draft ? (
          <p
            className="border-ochre bg-ochre/10 rounded-2xl border-l-4 px-4 py-3 text-sm leading-6"
            role="note"
          >
            <strong>The asset licence is still a draft</strong>, pending
            confirmation by the maintainers. Until that notice is removed from
            LICENSE-ASSETS.md, treat the assets as all rights reserved.
          </p>
        ) : null}
        <p className="text-muted max-w-3xl text-sm leading-6">
          The project&apos;s original models, textures, renders and data are
          licensed under{" "}
          <a
            className={link}
            href={CC_BY_URL}
            rel="noopener noreferrer"
            target="_blank"
          >
            CC BY 4.0
            <span className="sr-only"> (opens in a new tab)</span>
          </a>
          . The street plan was drawn with OpenStreetMap as the reference, so
          the map models and data built from it also need the credit{" "}
          <a
            className={link}
            href={OSM_COPYRIGHT_URL}
            rel="noopener noreferrer"
            target="_blank"
          >
            © OpenStreetMap contributors
            <span className="sr-only"> (opens in a new tab)</span>
          </a>{" "}
          (ODbL 1.0). Brand names and logos are trademarks of their owners and
          are not licensed by this project, and the audio clips are provided for
          use with this game only. Each file below shows its own terms.
        </p>
        <LicenceSummary assets={assets} />
        <figure className="bg-chip rounded-2xl px-4 py-3 shadow-sm">
          <figcaption className="text-muted text-xs font-semibold tracking-widest uppercase">
            Attribution to copy
          </figcaption>
          <blockquote className="mt-2 font-mono text-xs leading-5 select-all">
            <p>{PROJECT_CREDIT}</p>
            <p>{OSM_CREDIT}</p>
          </blockquote>
        </figure>
      </section>

      <AssetBrowser
        assets={assets}
        licenceFiles={licenceFiles}
        version={lock.version}
      />
    </main>
  );
};

export default AssetsPage;
