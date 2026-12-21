"use client";

import dynamic from "next/dynamic";
import Image from "next/image";
import { useDeferredValue, useEffect, useRef, useState } from "react";

import { assetUrl } from "@/components/indiranagar/asset-url";

import {
  CATEGORIES,
  LICENCES,
  attributionText,
  extensionOf,
  fileName,
  formatBytes,
  titleOf,
} from "./catalog";
import type { AssetCategory, AssetEntry } from "./catalog";
import { buildZip, downloadFile, isAbortError, saveBlob } from "./zip-download";
import type { ZipProgress, ZipText } from "./zip-download";

// WebGL is browser-only and heavy: load the viewer code on the first click.
const GlbViewer = dynamic(
  async () => {
    const mod = await import("./glb-viewer");

    return mod.GlbViewer;
  },
  {
    loading: () => (
      <p
        className="bg-tile flex h-80 items-center justify-center rounded-2xl text-sm text-white/60 sm:h-112"
        role="status"
      >
        Loading 3D viewer…
      </p>
    ),
    ssr: false,
  }
);

const focusRing =
  "focus-visible:ring-ochre focus-visible:ring-2 focus-visible:outline-none";

const chipButton = `rounded-full px-3 py-1.5 text-xs font-semibold transition-colors ${focusRing}`;
const solidButton = `bg-foreground text-background hover:bg-foreground/85 rounded-full px-4 py-2 text-sm font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${focusRing}`;
const quietButton = `text-foreground hover:bg-chip-hover rounded-full px-3 py-1.5 text-xs font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${focusRing}`;

const PREVIEW_IMAGE = new Set(["webp", "png", "svg", "jpg"]);
const THUMB_WIDTH = 160;
const THUMB_HEIGHT = 100;
const THUMB_SIZE = 432;

type CategoryFilter = AssetCategory | "all";

type ZipJob =
  | { status: "idle" }
  | { status: "running"; progress: ZipProgress | null }
  | { status: "done"; name: string }
  | { status: "cancelled" }
  | { status: "error"; message: string };

const hrefFor = (asset: AssetEntry) =>
  asset.source === "bucket" ? assetUrl(`/${asset.path}`) : `/${asset.path}`;

const totalBytes = (assets: AssetEntry[]) =>
  assets.reduce((sum, { bytes }) => sum + bytes, 0);

const plural = (count: number, word: string) =>
  `${count} ${word}${count === 1 ? "" : "s"}`;

const matches = (asset: AssetEntry, query: string) => {
  if (!query) {
    return true;
  }

  const haystack =
    `${asset.path} ${titleOf(asset.path)} ${LICENCES[asset.licence.id].label}`.toLowerCase();

  return query
    .toLowerCase()
    .split(/\s+/u)
    .every((word) => haystack.includes(word));
};

// Takes a caught value, which is untyped by nature.
// oxlint-disable-next-line anti-slop/no-unknown-parameters
const messageOf = (error: unknown) =>
  error instanceof Error ? error.message : "The download failed.";

const LicenceBadge = ({ asset }: { asset: AssetEntry }) => {
  const info = LICENCES[asset.licence.id];

  const tone = {
    "cc-by-4.0": "bg-licence-open/10 text-licence-open",
    "cc0-1.0": "bg-licence-open/10 text-licence-open",
    "odbl-1.0": "bg-licence-data/10 text-licence-data",
    trademark: "bg-ochre/15 text-foreground",
    "game-use": "bg-foreground/10 text-foreground",
  }[asset.licence.id];

  return (
    <span
      className={`rounded-full px-2 py-0.5 text-xs font-semibold whitespace-nowrap ${tone}`}
    >
      {info.short}
    </span>
  );
};

const Preview = ({ asset }: { asset: AssetEntry }) => {
  const ext = extensionOf(asset.path);
  const href = hrefFor(asset);
  const name = fileName(asset.path);

  if (PREVIEW_IMAGE.has(ext)) {
    return (
      <a
        className={`bg-foreground/5 block shrink-0 overflow-hidden rounded-xl ${focusRing}`}
        href={href}
        rel="noopener noreferrer"
        target="_blank"
      >
        <Image
          alt={`Preview of ${name}`}
          className="h-[100px] w-[160px] object-contain"
          height={THUMB_HEIGHT}
          loading="lazy"
          src={href}
          unoptimized
          width={THUMB_WIDTH}
        />
        <span className="sr-only"> (opens full size in a new tab)</span>
      </a>
    );
  }

  if (ext === "mp3") {
    return (
      // Sound effects have no spoken content to caption beyond their file name.
      // oxlint-disable-next-line jsx-a11y/media-has-caption
      <audio
        aria-label={`Play ${name}`}
        className="h-9 w-full max-w-64 shrink-0"
        controls
        preload="none"
        src={href}
      />
    );
  }

  return null;
};

const AssetRow = ({
  asset,
  checked,
  saving,
  onCheck,
  onSave,
}: {
  asset: AssetEntry;
  checked: boolean;
  saving: boolean;
  onCheck: (path: string, checked: boolean) => void;
  onSave: (asset: AssetEntry) => void;
}) => {
  const id = `asset-${asset.path.replaceAll(/[^a-z\d]+/giu, "-")}`;
  const name = fileName(asset.path);

  return (
    <li className="bg-chip rounded-2xl px-4 py-3 shadow-sm">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <div className="flex min-w-0 flex-1 basis-64 items-start gap-3">
          <input
            checked={checked}
            className="accent-foreground mt-1 size-4 shrink-0 cursor-pointer"
            id={id}
            onChange={(event) => onCheck(asset.path, event.target.checked)}
            type="checkbox"
          />
          <label className="min-w-0 cursor-pointer" htmlFor={id}>
            <span className="block truncate text-sm font-semibold">{name}</span>
            <span className="text-muted block truncate font-mono text-xs">
              {asset.path}
            </span>
          </label>
        </div>
        <Preview asset={asset} />
        <div className="flex shrink-0 items-center gap-2">
          <LicenceBadge asset={asset} />
          <span className="text-muted w-16 text-right font-mono text-xs tabular-nums">
            {formatBytes(asset.bytes)}
          </span>
          <button
            className={quietButton}
            disabled={saving}
            onClick={() => onSave(asset)}
            type="button"
          >
            {saving ? "Saving…" : "Download"}
            <span className="sr-only"> {name}</span>
          </button>
          <a
            className={`text-muted hover:text-foreground text-xs font-medium underline underline-offset-4 ${focusRing}`}
            href={hrefFor(asset)}
            rel="noopener noreferrer"
            target="_blank"
          >
            Open
            <span className="sr-only"> {name} in a new tab</span>
          </a>
        </div>
      </div>
      {asset.licence.notes.length > 0 ? (
        <ul className="text-muted mt-2 ml-7 flex flex-col gap-0.5 text-xs leading-5">
          {asset.licence.notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      ) : null}
    </li>
  );
};

const ModelCard = ({
  asset,
  checked,
  onCheck,
  onOpen,
}: {
  asset: AssetEntry;
  checked: boolean;
  onCheck: (path: string, checked: boolean) => void;
  onOpen: (asset: AssetEntry) => void;
}) => {
  const id = `model-${asset.path.replaceAll(/[^a-z\d]+/giu, "-")}`;
  const title = titleOf(asset.path);

  return (
    <li className="flex flex-col gap-2">
      <div className="relative">
        <button
          className={`bg-tile group block aspect-square w-full overflow-hidden rounded-2xl ring-1 ring-white/10 transition hover:ring-white/40 ${focusRing}`}
          onClick={() => onOpen(asset)}
          type="button"
        >
          {asset.thumb ? (
            <Image
              alt=""
              className="size-full object-contain p-6 transition-transform duration-300 group-hover:scale-105"
              height={THUMB_SIZE}
              loading="lazy"
              src={asset.thumb}
              unoptimized
              width={THUMB_SIZE}
            />
          ) : (
            <span className="flex size-full items-center justify-center text-sm text-white/50">
              No preview
            </span>
          )}
          <span className="sr-only">Open 3D preview of {title}</span>
        </button>
        <input
          aria-label={`Select ${title}`}
          checked={checked}
          className="accent-foreground absolute top-3 left-3 size-4 cursor-pointer"
          id={id}
          onChange={(event) => onCheck(asset.path, event.target.checked)}
          type="checkbox"
        />
      </div>
      <p className="flex min-w-0 items-center gap-2 px-1">
        <span className="truncate text-sm font-medium">{title}</span>
        <span className="bg-foreground/10 text-muted shrink-0 rounded-md px-1.5 py-0.5 font-mono text-xs tabular-nums">
          {formatBytes(asset.bytes)}
        </span>
      </p>
    </li>
  );
};

const ModelDialog = ({
  asset,
  saving,
  onClose,
  onSave,
}: {
  asset: AssetEntry | null;
  saving: boolean;
  onClose: () => void;
  onSave: (asset: AssetEntry) => void;
}) => {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current;

    if (asset && dialog && !dialog.open) {
      dialog.showModal();
    }

    if (!asset && dialog?.open) {
      dialog.close();
    }
  }, [asset]);

  const title = asset ? titleOf(asset.path) : "";

  return (
    <dialog
      aria-labelledby="model-dialog-title"
      className="bg-background text-foreground m-auto w-full max-w-4xl rounded-3xl p-0 shadow-2xl backdrop:bg-black/60 backdrop:backdrop-blur-sm"
      onClick={(event) => {
        // A click on the backdrop lands on the dialog element itself.
        if (event.target === event.currentTarget) {
          onClose();
        }
      }}
      onClose={onClose}
      ref={ref}
    >
      {asset ? (
        <div className="flex flex-col gap-4 p-4 sm:p-6">
          <div className="flex items-start gap-4">
            <div className="min-w-0 flex-1">
              <h3
                className="truncate text-xl font-black tracking-tight"
                id="model-dialog-title"
              >
                {title}
              </h3>
              <p className="text-muted truncate font-mono text-xs">
                {asset.path}
              </p>
            </div>
            <button className={quietButton} onClick={onClose} type="button">
              Close
            </button>
          </div>
          <GlbViewer key={asset.path} label={title} url={hrefFor(asset)} />
          <div className="flex flex-wrap items-center gap-3">
            <LicenceBadge asset={asset} />
            <span className="text-muted font-mono text-xs tabular-nums">
              {formatBytes(asset.bytes)}
            </span>
            <span className="text-muted text-xs">
              Drag to orbit, scroll or pinch to zoom.
            </span>
            <div className="ml-auto flex items-center gap-2">
              <a
                className={`text-muted hover:text-foreground text-xs font-medium underline underline-offset-4 ${focusRing}`}
                href={hrefFor(asset)}
                rel="noopener noreferrer"
                target="_blank"
              >
                Open
                <span className="sr-only"> {title} in a new tab</span>
              </a>
              <button
                className={solidButton}
                disabled={saving}
                onClick={() => onSave(asset)}
                type="button"
              >
                {saving ? "Saving…" : "Download"}
              </button>
            </div>
          </div>
          {asset.licence.notes.length > 0 ? (
            <ul className="text-muted flex flex-col gap-0.5 text-xs leading-5">
              {asset.licence.notes.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}
    </dialog>
  );
};

const GroupCheckbox = ({
  id,
  label,
  assets,
  selected,
  onChange,
}: {
  id: string;
  label: string;
  assets: AssetEntry[];
  selected: Set<string>;
  onChange: (assets: AssetEntry[], checked: boolean) => void;
}) => {
  const count = assets.filter(({ path }) => selected.has(path)).length;
  const all = assets.length > 0 && count === assets.length;
  const some = count > 0 && !all;

  return (
    <span className="flex items-center gap-2">
      <input
        checked={all}
        className="accent-foreground size-4 cursor-pointer"
        disabled={assets.length === 0}
        id={id}
        onChange={(event) => onChange(assets, event.target.checked)}
        ref={(element) => {
          if (element) {
            element.indeterminate = some;
          }
        }}
        type="checkbox"
      />
      <label className="cursor-pointer text-xs font-semibold" htmlFor={id}>
        {label}
      </label>
    </span>
  );
};

const ZipStatus = ({
  job,
  onCancel,
  onDismiss,
}: {
  job: ZipJob;
  onCancel: () => void;
  onDismiss: () => void;
}) => {
  if (job.status === "idle") {
    return null;
  }

  if (job.status === "running") {
    const { progress } = job;
    const value = progress ? progress.loaded : 0;
    const max = progress ? Math.max(progress.total, 1) : 1;

    return (
      <div className="flex w-full flex-wrap items-center gap-3">
        <progress
          aria-label="Zip download progress"
          className="accent-ochre h-2 min-w-40 flex-1"
          max={max}
          value={value}
        />
        <span className="text-muted font-mono text-xs tabular-nums">
          {progress
            ? `${progress.index}/${progress.count} · ${formatBytes(progress.loaded)} of ${formatBytes(progress.total)}`
            : "Starting…"}
        </span>
        <button className={quietButton} onClick={onCancel} type="button">
          Cancel
        </button>
      </div>
    );
  }

  const text = {
    cancelled: "Download cancelled.",
    done: job.status === "done" ? `Saved ${job.name}.` : "",
    error: job.status === "error" ? job.message : "",
  }[job.status];

  return (
    <p className="flex items-center gap-2 text-xs">
      <span
        className={
          job.status === "error" ? "text-danger font-semibold" : "text-muted"
        }
      >
        {text}
      </span>
      <button className={quietButton} onClick={onDismiss} type="button">
        Dismiss
      </button>
    </p>
  );
};

export const AssetBrowser = ({
  assets,
  licenceFiles,
  version,
}: {
  assets: AssetEntry[];
  licenceFiles: ZipText[];
  version: string;
}) => {
  const [query, setQuery] = useState("");
  const deferredQuery = useDeferredValue(query.trim());
  const [filter, setFilter] = useState<CategoryFilter>("all");
  const [selected, setSelected] = useState<Set<string>>(() => new Set());
  const [openModel, setOpenModel] = useState<AssetEntry | null>(null);
  const [savingPath, setSavingPath] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [job, setJob] = useState<ZipJob>({ status: "idle" });
  const abortRef = useRef<AbortController | null>(null);

  const visible = assets.filter(
    (asset) =>
      (filter === "all" || asset.category === filter) &&
      matches(asset, deferredQuery)
  );

  const chosen = assets.filter(({ path }) => selected.has(path));
  const running = job.status === "running";

  const setChecked = (paths: string[], checked: boolean) => {
    setSelected((current) => {
      const next = new Set(current);

      for (const path of paths) {
        if (checked) {
          next.add(path);
        } else {
          next.delete(path);
        }
      }

      return next;
    });
  };

  const toggleGroup = (group: AssetEntry[], checked: boolean) =>
    setChecked(
      group.map(({ path }) => path),
      checked
    );

  const saveOne = async (asset: AssetEntry) => {
    setSavingPath(asset.path);
    setSaveError(null);

    try {
      await downloadFile(hrefFor(asset), fileName(asset.path));
    } catch (error) {
      setSaveError(messageOf(error));
    } finally {
      setSavingPath(null);
    }
  };

  const downloadZip = async () => {
    if (chosen.length === 0 || running) {
      return;
    }

    const controller = new AbortController();
    abortRef.current = controller;
    setJob({ progress: null, status: "running" });

    const pageUrl = `${window.location.origin}/assets`;

    const name =
      chosen.length === assets.length
        ? `indiranagar-assets-${version}.zip`
        : `indiranagar-assets-${version}-selection.zip`;

    try {
      const blob = await buildZip({
        onProgress: (progress) => setJob({ progress, status: "running" }),
        signal: controller.signal,
        sources: chosen.map((asset) => ({
          bytes: asset.bytes,
          name: asset.path,
          url: hrefFor(asset),
        })),
        texts: [
          ...licenceFiles,
          { name: "ATTRIBUTION.txt", text: attributionText(chosen, pageUrl) },
        ],
      });

      saveBlob(blob, name);
      setJob({ name, status: "done" });
    } catch (error) {
      setJob(
        isAbortError(error)
          ? { status: "cancelled" }
          : { message: messageOf(error), status: "error" }
      );
    } finally {
      abortRef.current = null;
    }
  };

  const cancelZip = () => abortRef.current?.abort();

  const counts = new Map<CategoryFilter, number>([["all", assets.length]]);

  for (const { category } of assets) {
    counts.set(category, (counts.get(category) ?? 0) + 1);
  }

  const sections: ((typeof CATEGORIES)[number] & { items: AssetEntry[] })[] =
    [];

  for (const category of CATEGORIES) {
    const items = visible.filter((asset) => asset.category === category.id);

    if (items.length > 0) {
      sections.push({ ...category, items });
    }
  }

  return (
    <>
      <section
        aria-label="Filter assets"
        className="bg-background/95 ring-foreground/10 sticky top-0 z-10 -mx-4 flex flex-col gap-3 px-4 py-3 shadow-sm ring-1 backdrop-blur sm:mx-0 sm:rounded-2xl"
      >
        <div className="flex flex-wrap items-center gap-3">
          <label className="sr-only" htmlFor="asset-search">
            Search assets
          </label>
          <input
            className={`bg-background/70 ring-foreground/10 min-w-0 flex-1 basis-56 rounded-full px-4 py-2 text-sm ring-1 ${focusRing}`}
            id="asset-search"
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search files or licences"
            type="search"
            value={query}
          />
          <div
            aria-label="Category"
            className="flex flex-wrap gap-1"
            role="group"
          >
            {[{ id: "all" as const, label: "All" }, ...CATEGORIES].map(
              ({ id, label }) => (
                <button
                  aria-pressed={filter === id}
                  className={`${chipButton} ${filter === id ? "bg-foreground text-background" : "text-foreground hover:bg-chip-hover"}`}
                  key={id}
                  onClick={() => setFilter(id)}
                  type="button"
                >
                  {label}{" "}
                  <span className="font-mono opacity-60">
                    {counts.get(id) ?? 0}
                  </span>
                </button>
              )
            )}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <GroupCheckbox
            assets={visible}
            id="select-shown"
            label={`Select all shown (${visible.length})`}
            onChange={toggleGroup}
            selected={selected}
          />
          <p aria-live="polite" className="text-muted text-xs">
            <span className="text-foreground font-semibold">
              {plural(chosen.length, "file")}
            </span>{" "}
            selected · {formatBytes(totalBytes(chosen))}
          </p>
          <div className="ml-auto flex items-center gap-2">
            <button
              className={quietButton}
              disabled={chosen.length === 0 || running}
              onClick={() => setSelected(new Set())}
              type="button"
            >
              Clear
            </button>
            <button
              className={solidButton}
              disabled={chosen.length === 0 || running}
              onClick={downloadZip}
              type="button"
            >
              Download .zip
            </button>
          </div>
        </div>
        <div aria-live="polite" className="empty:hidden">
          <ZipStatus
            job={job}
            onCancel={cancelZip}
            onDismiss={() => setJob({ status: "idle" })}
          />
          {saveError ? (
            <p className="text-danger text-xs font-semibold" role="alert">
              {saveError}
            </p>
          ) : null}
        </div>
      </section>

      {sections.length === 0 ? (
        <p className="text-muted py-16 text-center text-sm" role="status">
          No assets match “{query}”.
        </p>
      ) : null}

      {sections.map(({ id, label, items }) => (
        <section
          aria-labelledby={`heading-${id}`}
          className="flex flex-col gap-3"
          key={id}
        >
          <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
            <h2
              className="text-xl font-black tracking-tight"
              id={`heading-${id}`}
            >
              {label}
            </h2>
            <p className="text-muted font-mono text-xs tabular-nums">
              {plural(items.length, "file")} · {formatBytes(totalBytes(items))}
            </p>
            <span className="ml-auto">
              <GroupCheckbox
                assets={items}
                id={`select-${id}`}
                label={`Select all ${label.toLowerCase()}`}
                onChange={toggleGroup}
                selected={selected}
              />
            </span>
          </div>
          {id === "models" ? (
            <ul className="grid grid-cols-2 gap-x-4 gap-y-6 sm:grid-cols-3">
              {items.map((asset) => (
                <ModelCard
                  asset={asset}
                  checked={selected.has(asset.path)}
                  key={asset.path}
                  onCheck={(path, checked) => setChecked([path], checked)}
                  onOpen={setOpenModel}
                />
              ))}
            </ul>
          ) : (
            <ul className="flex flex-col gap-2">
              {items.map((asset) => (
                <AssetRow
                  asset={asset}
                  checked={selected.has(asset.path)}
                  key={asset.path}
                  onCheck={(path, checked) => setChecked([path], checked)}
                  onSave={saveOne}
                  saving={savingPath === asset.path}
                />
              ))}
            </ul>
          )}
        </section>
      ))}

      <ModelDialog
        asset={openModel}
        onClose={() => setOpenModel(null)}
        onSave={saveOne}
        saving={openModel !== null && savingPath === openModel.path}
      />
    </>
  );
};
