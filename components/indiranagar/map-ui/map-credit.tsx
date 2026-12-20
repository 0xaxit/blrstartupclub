import Link from "next/link";

const OSM_COPYRIGHT_URL = "https://www.openstreetmap.org/copyright";

const linkClass =
  "hover:text-foreground focus-visible:ring-ochre rounded-sm underline-offset-2 hover:underline focus-visible:ring-2 focus-visible:outline-none";

/**
 * Map data credit (ODbL: the street plan was drawn with OpenStreetMap as the
 * reference) and the link to /assets. A thin strip on the bottom edge, kept
 * clear of the HUD in Map and Explore (the phone landmark bar sits above it
 * at bottom-5); modal cards may cover it.
 */
export const MapCredit = () => (
  <p className="bg-chip/80 text-muted absolute right-0 bottom-0 z-20 flex gap-2 rounded-tl-md px-2 py-0.5 text-xs leading-4 backdrop-blur-sm">
    <a
      className={linkClass}
      href={OSM_COPYRIGHT_URL}
      rel="noopener noreferrer"
      target="_blank"
    >
      © OpenStreetMap contributors
      <span className="sr-only"> (opens in a new tab)</span>
    </a>
    <span aria-hidden="true">·</span>
    <Link className={linkClass} href="/assets">
      Assets
    </Link>
  </p>
);
