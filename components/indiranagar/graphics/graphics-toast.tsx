"use client";

import { useEffect } from "react";

import { dismissGraphicsToast, useGraphics } from "./graphics-settings";

const TOAST_MS = 7000;

// Small polite live-region toast: "Lowered graphics to keep it smooth".
export const GraphicsToast = () => {
  const { toast } = useGraphics();
  const id = toast?.id;

  useEffect(() => {
    if (id === undefined) {
      return;
    }

    const timer = setTimeout(() => dismissGraphicsToast(id), TOAST_MS);

    return () => clearTimeout(timer);
  }, [id]);

  return (
    <div
      aria-atomic="true"
      aria-live="polite"
      className="pointer-events-none absolute top-16 left-1/2 z-50 -translate-x-1/2 px-4"
      role="status"
    >
      {toast ? (
        <div className="bg-foreground text-background pointer-events-auto flex items-center gap-3 rounded-full py-2 pr-2 pl-4 text-xs font-medium shadow-lg">
          <span>{toast.message}</span>
          <button
            aria-label="Dismiss"
            className="focus-visible:ring-ochre hover:bg-background/20 rounded-full px-2 py-1 transition-colors focus-visible:ring-2 focus-visible:outline-none"
            onClick={() => dismissGraphicsToast(toast.id)}
            type="button"
          >
            OK
          </button>
        </div>
      ) : null}
    </div>
  );
};
