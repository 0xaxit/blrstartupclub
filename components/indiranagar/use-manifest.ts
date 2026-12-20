"use client";

import { use } from "react";

import { MANIFEST_URL, parseManifest } from "./manifest";
import type { Manifest } from "./manifest";

export type ManifestResult =
  | { status: "error"; message: string }
  | { status: "ready"; manifest: Manifest };

// `?manifest=/path/manifest.json` swaps in another same-origin export, so a
// new map can be previewed before it replaces the installed one.
const SAME_ORIGIN_PATH = /^\/(?!\/)/u;

const manifestUrl = (): string => {
  const override = new URLSearchParams(window.location.search).get("manifest");

  return override && SAME_ORIGIN_PATH.test(override) ? override : MANIFEST_URL;
};

const loadManifest = async (): Promise<ManifestResult> => {
  try {
    const response = await fetch(manifestUrl());

    if (!response.ok) {
      return {
        message: `Could not load the district map (${response.status}).`,
        status: "error",
      };
    }

    return { manifest: parseManifest(await response.json()), status: "ready" };
  } catch (error) {
    const message =
      error instanceof Error ? error.message : "Could not load the map.";

    return { message, status: "error" };
  }
};

// One request per page load, shared by every caller. The promise never
// rejects, so callers need a Suspense boundary but no error boundary.
// Client-only: the module is loaded through next/dynamic with ssr: false.
let manifestRequest: Promise<ManifestResult> | null = null;

export const useManifest = (): ManifestResult => {
  manifestRequest ??= loadManifest();

  return use(manifestRequest);
};
