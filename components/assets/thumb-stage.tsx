"use client";

import dynamic from "next/dynamic";

import { assetUrl } from "@/components/indiranagar/asset-url";

const GlbViewer = dynamic(
  async () => {
    const mod = await import("./glb-viewer");

    return mod.GlbViewer;
  },
  { ssr: false }
);

/** A fixed square for the thumbnail script to screenshot. */
export const ThumbStage = ({ path }: { path: string }) => (
  <main className="size-128" id="thumb-stage">
    <GlbViewer label={path} still url={assetUrl(`/${path}`)} />
  </main>
);
