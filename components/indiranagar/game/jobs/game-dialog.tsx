"use client";

import type { KeyboardEvent, MouseEvent, ReactNode } from "react";
import { createContext, use, useEffect, useMemo, useRef } from "react";

import { playOneShot } from "../audio-bus";
import { useGameContext } from "../game-context";
import { gameStore } from "../game-store";

interface GameDialogProps {
  labelId: string;
  className: string;
  children: ReactNode;
}

const EXIT_MS = 150;

const FOCUSABLE =
  'a[href], button:not([disabled]), select:not([disabled]), summary, [tabindex]:not([tabindex="-1"])';

const ENTER_MS = 240;
const FADE: Keyframe[] = [{ opacity: 0 }, { opacity: 1 }];
const FADE_OUT: Keyframe[] = [{ opacity: 1 }, { opacity: 0 }];

const POP_IN: Keyframe[] = [
  { opacity: 0, transform: "translateY(1.5rem) scale(0.96)" },
  { opacity: 1, transform: "none" },
];

const POP_OUT: Keyframe[] = [
  { opacity: 1, transform: "none" },
  { opacity: 0, transform: "translateY(1rem) scale(0.97)" },
];

const noop = (): void => undefined;

const RequestCloseContext = createContext<() => void>(noop);

/** Closes the panel and hands the mouse back to the game. */
export const useCloseInteraction = (): (() => Promise<void>) => {
  const { explore } = useGameContext();

  return async () => {
    gameStore.update({ interactionOpen: false, phase: "playing" });
    // play() handles a refused pointer lock itself; nothing to catch here.
    await explore.play();
  };
};

/** Close with the exit animation; use this for Close buttons. */
export const useRequestClose = (): (() => void) => use(RequestCloseContext);

/** The Close button; must render inside a GameDialog. */
export const CloseButton = ({ className }: { className: string }) => {
  const requestClose = useRequestClose();

  return (
    <button className={className} onClick={requestClose} type="button">
      Close
    </button>
  );
};

/**
 * For an id with no data: ends the interaction straight away so the game never
 * sits in the board phase behind an invisible panel.
 */
export const AutoClose = () => {
  const close = useCloseInteraction();
  useEffect(() => {
    close();
    // Runs once per mount.
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return null;
};

const prefersReducedMotion = (): boolean =>
  window.matchMedia("(prefers-reduced-motion: reduce)").matches;

const isTyping = (target: EventTarget): boolean =>
  target instanceof HTMLSelectElement || target instanceof HTMLInputElement;

// Native modal <dialog>: inert background, top layer and Esc. Tab is wrapped by
// hand because the native trap lets focus leave to browser chrome. First focus
// goes to the heading (data-autofocus), never a button, so a stray Space or
// Enter (the jump key) cannot close the panel the moment it opens.
export const GameDialog = ({
  labelId,
  className,
  children,
}: GameDialogProps) => {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const closingRef = useRef(false);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const close = useCloseInteraction();

  useEffect(() => {
    const dialog = dialogRef.current;

    if (!dialog) {
      return;
    }

    if (!dialog.open) {
      dialog.showModal();
    }

    dialog.querySelector<HTMLElement>("[data-autofocus]")?.focus();
    playOneShot("ui_open", { volume: 0.6 });

    if (!prefersReducedMotion()) {
      dialog.animate(POP_IN, {
        duration: ENTER_MS,
        easing: "cubic-bezier(0.2, 0.9, 0.3, 1.08)",
      });
      dialog.animate(FADE, { duration: ENTER_MS, pseudoElement: "::backdrop" });
    }

    // A pending exit timer must never outlive the panel: it would close the
    // next panel, or call play() after the game has left Explore.
    return () => {
      if (timerRef.current !== null) {
        clearTimeout(timerRef.current);
        timerRef.current = null;
      }
    };
  }, []);

  const requestClose = useMemo(
    () => () => {
      const dialog = dialogRef.current;

      if (closingRef.current || !dialog) {
        return;
      }

      closingRef.current = true;
      playOneShot("ui_close", { volume: 0.6 });

      if (prefersReducedMotion()) {
        close();

        return;
      }

      dialog.animate(POP_OUT, {
        duration: EXIT_MS,
        easing: "ease-in",
        fill: "forwards",
      });
      dialog.animate(FADE_OUT, {
        duration: EXIT_MS,
        fill: "forwards",
        pseudoElement: "::backdrop",
      });
      timerRef.current = setTimeout(close, EXIT_MS);
    },
    [close]
  );

  const onKeyDown = (event: KeyboardEvent<HTMLDialogElement>) => {
    if (event.key === "e" || event.key === "E") {
      if (!(event.repeat || isTyping(event.target))) {
        // Stop the player's own E handler from reopening it.
        event.stopPropagation();
        event.preventDefault();
        requestClose();
      }

      return;
    }

    if (event.key !== "Tab") {
      return;
    }

    const items = [
      ...event.currentTarget.querySelectorAll<HTMLElement>(FOCUSABLE),
    ];

    const first = items.at(0);
    const last = items.at(-1);

    if (!(first && last)) {
      return;
    }

    const active = document.activeElement;
    const outside = !event.currentTarget.contains(active);

    if (event.shiftKey && (active === first || outside)) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && (active === last || outside)) {
      event.preventDefault();
      first.focus();
    }
  };

  // Clicks on the dialog element itself land on the backdrop: the panel fills
  // the rest of it.
  const onBackdropClick = (event: MouseEvent<HTMLDialogElement>) => {
    if (event.target === event.currentTarget) {
      requestClose();
    }
  };

  return (
    <RequestCloseContext value={requestClose}>
      {/* The dialog handles Escape natively; keydown adds E and Tab wrapping. */}
      {/* oxlint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-noninteractive-element-interactions */}
      <dialog
        aria-labelledby={labelId}
        className={`backdrop:bg-black/55 backdrop:backdrop-blur-sm backdrop:backdrop-saturate-50 ${className}`}
        onCancel={(event) => {
          event.preventDefault();
          requestClose();
        }}
        onClick={onBackdropClick}
        onClose={close}
        onKeyDown={onKeyDown}
        ref={dialogRef}
      >
        {children}
      </dialog>
    </RequestCloseContext>
  );
};
