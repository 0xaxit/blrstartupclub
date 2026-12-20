"use client";

import {
  setAudioMuted,
  setAudioVolume,
  useAudioSettings,
} from "./audio-settings";

// Sound toggle (also bound to the M key by AudioSystem) and volume slider.
// Plain DOM so it works with keyboard and screen readers; it is mounted into
// document.body by AudioSystem because the system itself lives in the canvas.

const SpeakerIcon = ({ muted }: { muted: boolean }) => (
  <svg
    aria-hidden="true"
    className="size-[1.15rem]"
    fill="none"
    stroke="currentColor"
    strokeLinecap="round"
    strokeLinejoin="round"
    strokeWidth="2"
    viewBox="0 0 24 24"
  >
    <path d="M11 5 6 9H2v6h4l5 4V5z" />
    {muted ? (
      <path d="m22 9-6 6m0-6 6 6" />
    ) : (
      <path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13" />
    )}
  </svg>
);

// Sits beside the Map / Explore toggle on desktop (top centre, growing to the
// right) and top-left on phones, where the toggle is top-right. The slider
// opens on hover or focus and grow away from the toggle.
export const AudioControls = () => {
  const { muted, volume } = useAudioSettings();

  return (
    <div
      aria-label="Sound"
      className="group bg-chip text-foreground fixed top-2 left-2 z-[60] flex items-center gap-1 rounded-full p-0.5 text-xs shadow-sm backdrop-blur sm:top-5 sm:left-[calc(50%+5.4rem)] sm:p-1"
      role="group"
    >
      <button
        aria-keyshortcuts="M"
        aria-label={muted ? "Turn sound on (M)" : "Mute sound (M)"}
        aria-pressed={muted}
        className="hover:bg-foreground/10 focus-visible:outline-foreground grid size-8 cursor-pointer place-items-center rounded-full focus-visible:outline-2 focus-visible:outline-offset-2"
        onClick={() => {
          setAudioMuted(!muted);
        }}
        type="button"
      >
        <SpeakerIcon muted={muted} />
      </button>
      <div className="bg-chip text-foreground pointer-events-none absolute top-full left-0 mt-1 flex items-center gap-2 rounded-full px-3 py-1.5 opacity-0 shadow-sm backdrop-blur group-focus-within:pointer-events-auto group-focus-within:opacity-100 group-hover:pointer-events-auto group-hover:opacity-100 max-sm:pointer-events-auto max-sm:opacity-100">
        <input
          aria-label="Master volume"
          aria-valuetext={`${Math.round(volume * 100)} percent`}
          className="accent-foreground m-0 w-20 max-sm:hidden"
          max={1}
          min={0}
          onChange={(event) => {
            setAudioVolume(Number(event.currentTarget.value));

            if (muted) {
              setAudioMuted(false);
            }
          }}
          step={0.05}
          type="range"
          value={muted ? 0 : volume}
        />
      </div>
    </div>
  );
};
