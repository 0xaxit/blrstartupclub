"use client";

import dynamic from "next/dynamic";

import { MapNotice } from "./map-notice";

// WebGL, the manifest fetch and the camera rig are browser-only.
const IndiranagarMap = dynamic(
  async () => {
    const mod = await import("./indiranagar-map");

    return mod.IndiranagarMap;
  },
  {
    loading: () => <MapNotice>Unfolding the map…</MapNotice>,
    ssr: false,
  }
);

export const IndiranagarViewer = () => (
  <div className="relative h-full w-full">
    <IndiranagarMap />
  </div>
);
