"use client";

import Image from "next/image";
import { useEffect, useRef } from "react";

import type { Landmark } from "./manifest";

interface RenderDialogProps {
  landmark: Landmark;
  src: string;
  onClose: () => void;
}

// Native <dialog> gives focus trapping, Escape-to-close and the top layer.
// No close() on cleanup: it would fire onClose during Strict Mode's effect
// replay; unmounting the element removes it from the top layer anyway.
export const RenderDialog = ({ landmark, src, onClose }: RenderDialogProps) => {
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (dialog && !dialog.open) {
      dialog.showModal();
    }
  }, []);

  return (
    <dialog
      aria-labelledby="render-dialog-title"
      className="bg-background text-foreground backdrop:bg-foreground/40 m-auto h-[min(88dvh,56rem)] w-[min(94vw,96rem)] max-w-none overflow-hidden rounded-2xl p-0 shadow-2xl backdrop:backdrop-blur-sm"
      onClose={onClose}
      ref={dialogRef}
    >
      <div className="flex h-full flex-col">
        <div className="flex items-center justify-between gap-4 px-5 py-3">
          <div>
            <p className="text-muted text-xs font-medium tracking-widest uppercase">
              Cycles render
            </p>
            <h2
              className="text-lg font-bold tracking-tight"
              id="render-dialog-title"
            >
              {landmark.name}
            </h2>
          </div>
          <button
            className="bg-chip hover:bg-chip-hover focus-visible:ring-ochre rounded-full px-4 py-2 text-sm font-medium transition-colors focus-visible:ring-2 focus-visible:outline-none"
            onClick={onClose}
            type="button"
          >
            Back to live 3D
          </button>
        </div>
        <div className="relative min-h-0 flex-1">
          <Image
            alt={`Path-traced Cycles render of ${landmark.name} in Indiranagar`}
            className="object-contain"
            fill
            sizes="94vw"
            src={src}
          />
        </div>
      </div>
    </dialog>
  );
};
