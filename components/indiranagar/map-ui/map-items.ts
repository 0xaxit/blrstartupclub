import hotspotData from "@/data/jobs/hotspots.json";

import { isJobCompanyId } from "../game/jobs/job-types";
import type { Landmark, Manifest } from "../manifest";

export type MapItemKind = "office" | "hotspot";

export interface MapItem {
  id: string;
  kind: MapItemKind;
  name: string;
  tagline: string;
  /** Hotspot category label ("Brewpub"), empty for offices. */
  category: string;
  x: number;
  z: number;
  height: number;
  render?: string;
  /** Unit (x, z) direction towards a flattering camera, when the manifest has one. */
  view?: [number, number];
  logo: string | null;
  /** Up to three dishes / drinks for hotspots. */
  order: readonly { item: string; detail: string }[];
  /** Set for offices that have a /api/jobs/<id> feed. */
  jobsId: string | null;
}

interface HotspotInfo {
  category: string;
  order: readonly { item: string; detail: string }[];
}

const HOTSPOT_INFO: Record<string, HotspotInfo> = hotspotData.hotspots;
const ORDER_PREVIEW = 3;

// Official marks only (see public/indiranagar/logos, copied from
// blender/signs/<brand>/ and the job board's assets).
const LOGOS = new Map<string, string>([
  ["araku", "/indiranagar/logos/araku.png"],
  ["chumbak", "/indiranagar/logos/chumbak.png"],
  ["devfolio", "/indiranagar/logos/devfolio.svg"],
  ["kinara", "/indiranagar/logos/kinara.svg"],
  ["mokobara", "/indiranagar/logos/mokobara.svg"],
  ["mtr", "/indiranagar/logos/mtr.svg"],
  ["paper-and-pie", "/indiranagar/logos/paperandpie.png"],
  ["pixxel", "/indiranagar/logos/pixxel.png"],
  ["postman", "/indiranagar/logos/postman.svg"],
  ["rameshwaram", "/indiranagar/logos/rameshwaram.png"],
  ["toit", "/indiranagar/logos/toit.png"],
]);

const officeItem = ({
  id,
  name,
  tagline,
  x,
  z,
  height,
  render,
  view,
}: Landmark): MapItem => ({
  category: "",
  height,
  id,
  jobsId: isJobCompanyId(id) ? id : null,
  kind: "office",
  logo: LOGOS.get(id) ?? null,
  name,
  order: [],
  render,
  tagline,
  view,
  x,
  z,
});

export const buildMapItems = (manifest: Manifest): MapItem[] => [
  ...manifest.landmarks.map(officeItem),
  ...manifest.hotspots.map((hotspot): MapItem => {
    const info = HOTSPOT_INFO[hotspot.id.replaceAll("-", "")];

    return {
      category: info?.category ?? hotspot.category,
      height: hotspot.height,
      id: hotspot.id,
      jobsId: null,
      kind: "hotspot",
      logo: LOGOS.get(hotspot.id) ?? null,
      name: hotspot.name,
      order: info?.order.slice(0, ORDER_PREVIEW) ?? [],
      render: hotspot.render,
      tagline: hotspot.tagline,
      x: hotspot.x,
      z: hotspot.z,
    };
  }),
];

export const initialsOf = (name: string): string =>
  name
    .split(/\s+/u)
    .filter((word) => /^\p{L}/u.test(word))
    .slice(0, 2)
    .map((word) => word.charAt(0).toUpperCase())
    .join("");
