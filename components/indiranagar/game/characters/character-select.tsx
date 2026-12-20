"use client";

import { Canvas, useFrame } from "@react-three/fiber";
import Image from "next/image";
import {
  Suspense,
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";
import type { KeyboardEvent, SyntheticEvent } from "react";
import type { Group } from "three";

import { getGraphics, useGraphics } from "../../graphics/graphics-settings";
import { useGameContext } from "../game-context";
import { gameStore, useGameState } from "../game-store";
import {
  CHARACTER_STORAGE_KEY,
  preloadCharacter,
  storedCharacterId,
} from "./character-assets";
import { CharacterModel } from "./character-model";
import {
  CHARACTERS,
  DEFAULT_CHARACTER_ID,
  characterById,
  characterPortraitUrl,
} from "./roster";

// GTA / fighting-game style picker shown while the game phase is "select":
// a lit turntable of the highlighted character playing its idle, the roster
// as a radio group of portrait cards, and a Play button. Picking writes
// { characterId, phase: "playing" } and calls explore.play() inside the
// click / key handler, because pointer lock needs a user gesture. A native
// modal <dialog> gives focus trapping and the top layer.

const TURNTABLE_SPEED = 0.35;
const CAMERA_POSITION: [number, number, number] = [0, 1.2, 3.7];
const CAMERA_FOV = 32;
const MODEL_LIFT = -0.95;
const PEDESTAL_RADIUS = 0.75;
const PORTRAIT_PX = 96;
const STAGE_BACKGROUND = "#17141c";
const PEDESTAL_COLOUR = "#2a2530";
const SKY_COLOUR = "#ffe9cf";
const GROUND_COLOUR = "#2b2440";
const RIM_COLOUR = "#8fb7ff";
const KEY_LIGHT: [number, number, number] = [2.5, 4, 3];
const RIM_LIGHT: [number, number, number] = [-3, 2, -2];
const SHADOW_MAP_PX = 1024;

const storeId = (id: string) => {
  try {
    window.localStorage.setItem(CHARACTER_STORAGE_KEY, id);
  } catch {
    // Private mode / blocked storage: the pick still applies this session.
  }
};

const prefersReducedMotion = (): boolean => {
  try {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch {
    return false;
  }
};

interface StageProps {
  characterId: string;
  onReady: (characterId: string) => void;
}

const Turntable = ({ characterId, onReady }: StageProps) => {
  const group = useRef<Group>(null);
  const [still] = useState(prefersReducedMotion);
  useFrame((_, delta) => {
    if (group.current && !still) {
      group.current.rotation.y += delta * TURNTABLE_SPEED;
    }
  });

  return (
    <group position-y={MODEL_LIFT} ref={group}>
      <CharacterModel
        animation="idle"
        characterId={characterId}
        onReady={() => onReady(characterId)}
        placeholder={false}
      />
      <mesh receiveShadow rotation-x={-Math.PI / 2}>
        <circleGeometry args={[PEDESTAL_RADIUS, 48]} />
        <meshStandardMaterial color={PEDESTAL_COLOUR} roughness={0.9} />
      </mesh>
    </group>
  );
};

/** Gap between warming one character model and the next, ms. */
const PRELOAD_STAGGER_MS = 350;

const Stage = ({ characterId, onReady }: StageProps) => {
  const { profile } = useGraphics();

  return (
    <Canvas
      camera={{ fov: CAMERA_FOV, position: CAMERA_POSITION }}
      className="!absolute inset-0"
      dpr={profile.dpr}
      shadows={profile.shadows ? "percentage" : false}
    >
      <color args={[STAGE_BACKGROUND]} attach="background" />
      <hemisphereLight args={[SKY_COLOUR, GROUND_COLOUR, 1.3]} />
      <directionalLight
        castShadow
        intensity={2.6}
        position={KEY_LIGHT}
        shadow-mapSize-height={SHADOW_MAP_PX}
        shadow-mapSize-width={SHADOW_MAP_PX}
      />
      <directionalLight
        color={RIM_COLOUR}
        intensity={0.9}
        position={RIM_LIGHT}
      />
      <Suspense fallback={null}>
        <Turntable characterId={characterId} onReady={onReady} />
      </Suspense>
    </Canvas>
  );
};

const STAGE_PORTRAIT_PX = 192;

// Shown over the turntable while the highlighted character's GLB streams in:
// the portrait on a soft accent glow with a slow pulse, so the stage is never
// an empty box or a stand-in capsule. Fades out once the model is on screen.
const StagePlaceholder = ({
  characterId,
  name,
  visible,
}: {
  characterId: string;
  name: string;
  visible: boolean;
}) => (
  <div
    className="stage-placeholder pointer-events-none absolute inset-0 flex flex-col items-center justify-center gap-4 transition-opacity duration-500 data-[visible=false]:opacity-0 motion-reduce:transition-none"
    data-visible={visible}
  >
    <div className="relative">
      <span className="animate-ping-slow absolute -inset-3 rounded-full border-2 border-(--accent) opacity-40 motion-reduce:animate-none" />
      <Image
        alt=""
        className="relative size-36 rounded-full border-4 border-(--accent) object-cover shadow-2xl md:size-44"
        height={STAGE_PORTRAIT_PX}
        priority
        src={characterPortraitUrl(characterId)}
        unoptimized
        width={STAGE_PORTRAIT_PX}
      />
    </div>
    <p className="m-0 animate-pulse text-xs tracking-widest uppercase opacity-70 motion-reduce:animate-none">
      Getting {name} ready…
    </p>
  </div>
);

const cardClass =
  "flex min-h-11 cursor-pointer flex-col items-center gap-1.5 rounded-xl border-2 border-white/15 bg-white/5 p-2 text-inherit transition hover:bg-white/10 focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-ochre data-[checked=true]:-translate-y-0.5 data-[checked=true]:border-(--accent) data-[checked=true]:bg-white/15 motion-reduce:transition-none";

declare module "react" {
  interface CSSProperties {
    "--accent"?: string;
  }
}

// A character must be picked to play: Escape does not dismiss the picker.
const preventCancel = (event: SyntheticEvent<HTMLDialogElement>) => {
  event.preventDefault();
};

export const CharacterSelect = () => {
  const { phase } = useGameState();
  const { explore } = useGameContext();
  const titleId = useId();
  const bioId = useId();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [selected, setSelected] = useState<string>(DEFAULT_CHARACTER_ID);

  const [readyIds, setReadyIds] = useState<ReadonlySet<string>>(
    () => new Set()
  );

  const markReady = useCallback((id: string) => {
    setReadyIds((current) =>
      current.has(id) ? current : new Set(current).add(id)
    );
  }, []);

  const cardRefs = useRef<Map<string, HTMLButtonElement>>(new Map());
  const open = phase === "select";

  useEffect(() => {
    if (!open) {
      return;
    }

    const initial =
      gameStore.getState().characterId ??
      storedCharacterId() ??
      DEFAULT_CHARACTER_ID;

    setSelected(initial);
    // Warm the models one at a time (the pick first) so the picker opens
    // without parsing every GLB in one go; Low warms only the pick.
    preloadCharacter(initial);
    const timers: ReturnType<typeof setTimeout>[] = [];

    if (getGraphics().profile.preloadCharacters) {
      for (const [index, character] of CHARACTERS.entries()) {
        if (character.id !== initial) {
          timers.push(
            setTimeout(
              () => preloadCharacter(character.id),
              (index + 1) * PRELOAD_STAGGER_MS
            )
          );
        }
      }
    }

    const dialog = dialogRef.current;

    if (dialog && !dialog.open) {
      dialog.showModal();
    }

    // Land keyboard users on the current pick.
    requestAnimationFrame(() => cardRefs.current.get(initial)?.focus());

    return () => {
      for (const timer of timers) {
        clearTimeout(timer);
      }

      if (dialog?.open) {
        dialog.close();
      }
    };
  }, [open]);

  const confirm = useCallback(
    (id: string) => {
      storeId(id);
      dialogRef.current?.close();
      gameStore.update({ characterId: id, phase: "playing" });
      // Still inside the user gesture, so pointer lock is allowed.
      explore.play();
    },
    [explore]
  );

  const move = useCallback(
    (step: number) => {
      const index = CHARACTERS.findIndex((c) => c.id === selected);

      const next =
        CHARACTERS[(index + step + CHARACTERS.length) % CHARACTERS.length];

      setSelected(next.id);
      cardRefs.current.get(next.id)?.focus();
    },
    [selected]
  );

  const onRosterKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === "ArrowRight" || event.key === "ArrowDown") {
      event.preventDefault();
      move(1);
    } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
      event.preventDefault();
      move(-1);
    } else if (event.key === "Enter") {
      event.preventDefault();
      confirm(selected);
    }
  };

  if (!open) {
    return null;
  }

  const info = characterById(selected);

  return (
    <dialog
      aria-describedby={bioId}
      aria-labelledby={titleId}
      className="text-background bg-foreground fixed inset-0 m-0 grid h-dvh max-h-none w-screen max-w-none grid-rows-[42vh_1fr] overflow-y-auto border-0 p-0 backdrop:bg-black/60 md:grid-cols-[minmax(0,1.2fr)_minmax(320px,1fr)] md:grid-rows-1 md:overflow-hidden"
      onCancel={preventCancel}
      ref={dialogRef}
      style={{ "--accent": info.colour }}
    >
      <div aria-hidden="true" className="relative min-h-0">
        <Stage characterId={info.id} onReady={markReady} />
        <StagePlaceholder
          characterId={info.id}
          name={info.name}
          visible={!readyIds.has(info.id)}
        />
      </div>
      <div className="bg-foreground/90 md:to-foreground/85 flex flex-col justify-start gap-2.5 px-4 pt-4 pb-6 md:justify-center md:bg-transparent md:bg-linear-to-r md:from-transparent md:p-12">
        <p className="m-0 text-xs tracking-widest uppercase opacity-70">
          Choose your character
        </p>
        <p className="m-0 text-sm font-bold tracking-wider text-(--accent) uppercase">
          {info.role}
        </p>
        <h2
          className="m-0 text-4xl leading-none font-extrabold tracking-tight md:text-6xl"
          id={titleId}
        >
          {info.name}
        </h2>
        <p
          className="m-0 mb-2 max-w-[34ch] leading-relaxed opacity-90"
          id={bioId}
        >
          {info.blurb}
        </p>
        <div
          aria-label="Characters"
          className="grid grid-cols-3 gap-2.5"
          onKeyDown={onRosterKeyDown}
          role="radiogroup"
        >
          {CHARACTERS.map((character) => {
            const checked = character.id === selected;

            return (
              <button
                aria-checked={checked}
                aria-label={`${character.name}, ${character.role}`}
                className={cardClass}
                data-checked={checked}
                key={character.id}
                onClick={() => setSelected(character.id)}
                onDoubleClick={() => confirm(character.id)}
                ref={(node) => {
                  if (node) {
                    cardRefs.current.set(character.id, node);
                  } else {
                    cardRefs.current.delete(character.id);
                  }
                }}
                role="radio"
                style={{ "--accent": character.colour }}
                tabIndex={checked ? 0 : -1}
                type="button"
              >
                <Image
                  alt=""
                  className="bg-foreground aspect-square h-auto w-full rounded-lg object-cover"
                  height={PORTRAIT_PX}
                  src={characterPortraitUrl(character.id)}
                  unoptimized
                  width={PORTRAIT_PX}
                />
                <span className="text-sm font-semibold">{character.name}</span>
              </button>
            );
          })}
        </div>
        <button
          className="focus-visible:outline-ochre text-foreground mt-3 min-h-11 self-stretch rounded-full border-0 bg-(--accent) px-6 py-3.5 text-lg font-extrabold focus-visible:outline-3 focus-visible:outline-offset-2 md:self-start"
          onClick={() => confirm(selected)}
          type="button"
        >
          Play as {info.name}
        </button>
        <p className="m-0 hidden text-xs opacity-60 md:block">
          Arrow keys to browse, Enter to play. Double-click a card to play
          straight away.
        </p>
      </div>
    </dialog>
  );
};
