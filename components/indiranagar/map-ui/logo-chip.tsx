import Image from "next/image";

import { initialsOf } from "./map-items";
import type { MapItem } from "./map-items";

const SIZES = {
  lg: { box: "size-14", image: "size-11", px: 44 },
  md: { box: "size-9", image: "size-7", px: 28 },
  sm: { box: "size-6", image: "size-4", px: 16 },
} as const;

interface LogoChipProps {
  item: MapItem;
  size: keyof typeof SIZES;
  className?: string;
}

/** Official logo on a white badge; initials only when no official asset is on disk. */
export const LogoChip = ({ item, size, className = "" }: LogoChipProps) => {
  const { box, image, px } = SIZES[size];

  const ring =
    item.kind === "office" ? "ring-marker-office" : "ring-marker-hotspot";

  return (
    <span
      aria-hidden="true"
      className={`${box} ${ring} relative inline-flex shrink-0 items-center justify-center overflow-hidden rounded-full bg-white text-xs font-black text-black shadow-md ring-2 ${className}`}
    >
      {item.logo ? (
        <Image
          alt=""
          className={`${image} object-contain`}
          height={px}
          src={item.logo}
          unoptimized
          width={px}
        />
      ) : (
        initialsOf(item.name)
      )}
    </span>
  );
};
