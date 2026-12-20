import { Zip, ZipDeflate, ZipPassThrough, strToU8 } from "fflate";

// Client-side downloads for /assets. Every file comes straight from the asset
// bucket (or /public for the logos in git); nothing is proxied by the app.

/** Formats that are already compressed: stored as-is in the zip. */
const STORED_EXTENSIONS = new Set(["glb", "mp3", "webp", "png", "jpg"]);
const DEFLATE_LEVEL = 6;
const REVOKE_DELAY_MS = 10_000;

export interface ZipSource {
  /** Path inside the zip; mirrors the asset path. */
  name: string;
  url: string;
  bytes: number;
}

export interface ZipText {
  name: string;
  text: string;
}

export interface ZipProgress {
  /** Bytes of asset data received so far. */
  loaded: number;
  total: number;
  /** 1-based index of the file being fetched. */
  index: number;
  count: number;
  current: string;
}

const extensionOf = (name: string) =>
  name.slice(name.lastIndexOf(".") + 1).toLowerCase();

const entryFor = (name: string) =>
  STORED_EXTENSIONS.has(extensionOf(name))
    ? new ZipPassThrough(name)
    : new ZipDeflate(name, { level: DEFLATE_LEVEL });

const fetchOk = async (url: string, signal: AbortSignal) => {
  const response = await fetch(url, { signal });

  if (!(response.ok && response.body)) {
    throw new Error(`Could not download ${url} (HTTP ${response.status})`);
  }

  return response.body;
};

/**
 * Fetches each source in turn and streams it into a zip, then returns the
 * archive. Rejects with an AbortError when `signal` aborts.
 */
export const buildZip = async ({
  sources,
  texts,
  signal,
  onProgress,
}: {
  sources: ZipSource[];
  texts: ZipText[];
  signal: AbortSignal;
  onProgress: (progress: ZipProgress) => void;
}): Promise<Blob> => {
  const chunks: Uint8Array<ArrayBuffer>[] = [];
  const { promise: finished, resolve, reject } = Promise.withResolvers<null>();

  const zip = new Zip((error, chunk, final) => {
    if (error) {
      reject(error);

      return;
    }

    // SAFETY: fflate allocates its output with `new Uint8Array(n)`, so the
    // buffer is always a plain ArrayBuffer, never a SharedArrayBuffer.
    chunks.push(chunk as Uint8Array<ArrayBuffer>);

    if (final) {
      resolve(null);
    }
  });

  // Keep a zip error from surfacing as unhandled while a fetch is pending.
  finished.catch(() => null);

  const total = sources.reduce((sum, { bytes }) => sum + bytes, 0);
  let loaded = 0;

  try {
    for (const [position, source] of sources.entries()) {
      onProgress({
        count: sources.length,
        current: source.name,
        index: position + 1,
        loaded,
        total,
      });

      // Sequential on purpose: a zip is written one entry at a time, and one
      // file in flight keeps memory and bandwidth low on weak connections.
      // oxlint-disable-next-line eslint/no-await-in-loop, react-doctor/async-await-in-loop
      const body = await fetchOk(source.url, signal);
      const entry = entryFor(source.name);
      zip.add(entry);

      const reader = body.getReader();

      for (;;) {
        // oxlint-disable-next-line eslint/no-await-in-loop, react-doctor/async-await-in-loop
        const { done, value } = await reader.read();

        if (done) {
          break;
        }

        entry.push(value);
        loaded += value.byteLength;
        onProgress({
          count: sources.length,
          current: source.name,
          index: position + 1,
          loaded,
          total,
        });
      }

      entry.push(new Uint8Array(0), true);
    }

    for (const { name, text } of texts) {
      const entry = new ZipDeflate(name, { level: DEFLATE_LEVEL });
      zip.add(entry);
      entry.push(strToU8(text), true);
    }

    zip.end();
    await finished;
  } catch (error) {
    zip.terminate();
    throw error;
  }

  return new Blob(chunks, { type: "application/zip" });
};

/** Saves a blob under `name` through a temporary object URL. */
export const saveBlob = (blob: Blob, name: string) => {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.rel = "noopener";
  document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), REVOKE_DELAY_MS);
};

/**
 * Downloads one file under its own name. The `download` attribute is ignored
 * for cross-origin links, so the file is fetched into a blob first.
 */
export const downloadFile = async (
  url: string,
  name: string,
  signal?: AbortSignal
) => {
  const response = await fetch(url, { signal });

  if (!response.ok) {
    throw new Error(`Could not download ${name} (HTTP ${response.status})`);
  }

  saveBlob(await response.blob(), name);
};

// Takes a caught value, which is untyped by nature.
// oxlint-disable-next-line anti-slop/no-unknown-parameters
export const isAbortError = (error: unknown) =>
  error instanceof DOMException && error.name === "AbortError";
