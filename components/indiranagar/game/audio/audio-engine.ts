// WebAudio engine behind audio-bus.ts. One AudioContext, four buses (sfx,
// ambience, voice, ui) into a master gain and a soft compressor. Positional
// sounds use a PannerNode (inverse distance, HRTF for one-shots) plus a
// distance-driven low-pass for air absorption. Everything is fire-and-forget:
// calls made before the first user gesture, before a file has loaded, or while
// muted are dropped silently so callers never wait on audio.

import { assetUrl } from "../../asset-url";
import type {
  AudioEngine,
  LoopOptions,
  OneShotOptions,
  SoundId,
  SoundPosition,
} from "../audio-bus";
import type {
  AudioLogEntry,
  BusName,
  SoundDef,
  SoundIndex,
} from "./audio-types";

export const AUDIO_BASE = assetUrl("/indiranagar/audio");
const INDEX_URL = `${AUDIO_BASE}/index.json`;

const MAX_VOICES = 36;
const MAX_LOG = 1500;

/** Positional loops beyond this are inaudible: they are stopped, not mixed. */
const MAX_LOOP_DISTANCE = 210;
const MAX_ONE_SHOT_DISTANCE = 330;
const DEFAULT_REF = 6;
const DEFAULT_ROLLOFF = 1.3;
const FADE_IN = 0.25;
const FADE_OUT = 0.6;
const MAP_MODE_CUTOFF = 2400;
const OPEN_CUTOFF = 20_000;
const MIN_CUTOFF = 1400;
const AIR_ABSORPTION = 0.055;
const DUCK_LEVEL = 0.42;

/** A shout only ducks the street when it is this close (metres) or nearer... */
const DUCK_FULL_DISTANCE = 8;

/** ...and fades to no ducking at this distance. */
const DUCK_NONE_DISTANCE = 60;
const MIN_DUCK_DEPTH = 0.06;

/** Pre-scaled loops (traffic engines) never drop below this share of their level. */
const PRESCALED_FLOOR = 0.3;
const PRESCALED_FULL = 0.6;
const DUCK_ATTACK = 0.05;
const DUCK_RELEASE = 0.5;

const BUS_LEVEL: Readonly<Record<BusName, number>> = {
  amb: 1,
  sfx: 1,
  ui: 0.7,
  voice: 1.15,
};

const EXTENSION = ".mp3";

/** Shouts stay roughly at their recorded pitch: traffic's rate only nudges them. */
const VOICE_RATE_SHARE = 0.3;
const VOICE_JITTER = 0.012;

/** The sfx bus dips less than ambience while a shout plays, so honks do not mask it. */
const SFX_DUCK_LEVEL = 0.55;

/** Identical UI sounds inside this window (seconds) are one sound, not a flam. */
const UI_DEDUPE_SECONDS = 0.12;

/** side_kodi is the least intelligible line, so it is swapped for another this often. */
const WEAK_SHOUT = "shout_kn_side_kodi";
const WEAK_SHOUT_SWAP = 0.7;

const warmPriority = (id: string): number => {
  if (id.startsWith("shout_")) {
    return 0;
  }

  if (id.startsWith("bird_") || id.startsWith("temple_")) {
    return 1;
  }

  return 2;
};

/** Pause between warm-up batches, ms. */
const BATCH_PAUSE_MS = 60;

const sleep = (ms: number): Promise<void> =>
  // oxlint-disable-next-line promise/avoid-new
  new Promise((resolve) => {
    setTimeout(resolve, ms);
  });

const setPannerPosition = (
  panner: PannerNode,
  position: SoundPosition
): void => {
  const t = panner.context.currentTime;
  panner.positionX.setValueAtTime(position.x, t);
  panner.positionY.setValueAtTime(position.y, t);
  panner.positionZ.setValueAtTime(position.z, t);
};

const STREET_TAIL = 0.6;
const STREET_DECAY = 0.14;
const STREET_SEND = 0.16;

/** Slap-back off the buildings across the street: [delay s, gain]. */
const STREET_ECHOES = [
  [0.045, 0.5],
  [0.083, 0.35],
  [0.14, 0.22],
] as const;

/** Short synthetic street impulse; gives shouts an outdoor tail at runtime. */
const makeStreetImpulse = (ctx: AudioContext): AudioBuffer => {
  const { sampleRate } = ctx;
  const length = Math.floor(sampleRate * STREET_TAIL);
  const buffer = ctx.createBuffer(2, length, sampleRate);

  for (let channel = 0; channel < 2; channel += 1) {
    const data = buffer.getChannelData(channel);

    for (let i = 0; i < length; i += 1) {
      const t = i / sampleRate;
      const ramp = Math.min(1, t / 0.02);
      data[i] =
        (Math.random() * 2 - 1) * Math.exp(-t / STREET_DECAY) * ramp * 0.5;
    }

    for (const [delay, gain] of STREET_ECHOES) {
      data[Math.floor(delay * sampleRate) + channel * 7] += gain;
    }
  }

  return buffer;
};

const clamp01 = (value: number): number => Math.min(1, Math.max(0, value));

/** Linear level of a loop: pre-scaled callers keep a floor so distance is applied once, by the panner. */
const loopLevel = (def: SoundDef, volume: number): number => {
  if (!def.preScaled) {
    return def.gain * volume;
  }

  const share = Math.min(1, volume / PRESCALED_FULL);

  return def.gain * (PRESCALED_FLOOR + (1 - PRESCALED_FLOOR) * share);
};

const now = (): number => Math.round(performance.now()) / 1000;

const cutoffFor = (distance: number): number =>
  Math.max(MIN_CUTOFF, OPEN_CUTOFF / (1 + distance * AIR_ABSORPTION));

interface Chain {
  input: AudioNode;
  gain: GainNode;
  panner: PannerNode | null;
  filter: BiquadFilterNode | null;
}

interface LoopVoice {
  chain: Chain;
  source: AudioBufferSourceNode;
  /** Last requested linear level (for the dev timeline). */
  level: number;
  stopTimer: ReturnType<typeof setTimeout> | null;
}

interface PendingLoop {
  id: string;
  options: LoopOptions;
}

export class WebAudioEngine implements AudioEngine {
  readonly log: AudioLogEntry[] = [];
  private ctx: AudioContext | null = null;
  private master: GainNode | null = null;
  private mapFilter: BiquadFilterNode | null = null;
  private readonly buses = new Map<BusName, GainNode>();
  private duckNode: GainNode | null = null;
  private sfxDuckNode: GainNode | null = null;
  private readonly lastSprite = new Map<string, number>();
  private readonly lastPlayed = new Map<string, number>();
  private index: SoundIndex | null = null;
  private indexPromise: Promise<void> | null = null;
  private readonly buffers = new Map<string, AudioBuffer>();
  private readonly loading = new Map<string, Promise<AudioBuffer | null>>();
  private readonly failed = new Set<string>();
  private readonly loops = new Map<string, LoopVoice>();
  private readonly pendingLoops = new Map<string, PendingLoop>();
  private readonly lastFile = new Map<string, string>();
  private readonly prefetched = new Set<string>();
  private markRunning: (() => void) | null = null;

  // A one-time signal other code awaits; there is no library promise to reuse.
  // oxlint-disable-next-line promise/avoid-new
  private readonly runningPromise = new Promise<void>((resolve) => {
    this.markRunning = resolve;
  });

  private voiceCount = 0;
  private outputVolume = 1;
  private muted = false;
  private mapMode = false;
  private listenerX = 0;
  private listenerY = 0;
  private listenerZ = 0;
  private duckUntil = 0;

  /** True once the context runs (a user gesture has happened). */
  get running(): boolean {
    return this.ctx?.state === "running";
  }

  get context(): AudioContext | null {
    return this.ctx;
  }

  /** Call from a user-gesture handler; safe to call repeatedly. */
  async unlock(): Promise<void> {
    if (!this.ctx) {
      this.build();
    }

    const { ctx } = this;

    if (!ctx) {
      return;
    }

    if (ctx.state !== "running") {
      try {
        await ctx.resume();
      } catch {
        this.note("error", "context", "resume rejected");

        return;
      }
    }

    if (ctx.state === "running") {
      this.note("unlock", "context", ctx.state);
      await this.loadIndex();
      this.flushPendingLoops();
      this.markRunning?.();
    }
  }

  suspend(): void {
    if (this.ctx) {
      // Never rejects in practice; a failed suspend just keeps the context running.
      void this.ctx.suspend();
    }
  }

  setMasterVolume(volume: number, muted: boolean): void {
    this.outputVolume = volume;
    this.muted = muted;
    const { ctx, master } = this;

    if (!(ctx && master)) {
      return;
    }

    // Perceptual curve so the slider feels linear.
    const target = muted ? 0 : volume * volume;
    master.gain.setTargetAtTime(target, ctx.currentTime, 0.04);
  }

  /** Map mode is the far-away miniature: quieter and muffled. */
  setMapMode(on: boolean): void {
    this.mapMode = on;
    const { ctx, mapFilter } = this;

    if (!(ctx && mapFilter)) {
      return;
    }

    mapFilter.frequency.setTargetAtTime(
      on ? MAP_MODE_CUTOFF : OPEN_CUTOFF,
      ctx.currentTime,
      0.4
    );
  }

  /** Current ambience duck gain (1 = not ducked). Dev timeline only. */
  get duckGain(): number {
    return this.duckNode?.gain.value ?? 1;
  }

  get isMapMode(): boolean {
    return this.mapMode;
  }

  setListener(
    position: SoundPosition,
    fx: number,
    fy: number,
    fz: number
  ): void {
    const { ctx } = this;

    if (!ctx) {
      return;
    }

    this.listenerX = position.x;
    this.listenerY = position.y;
    this.listenerZ = position.z;
    const { listener } = ctx;
    const t = ctx.currentTime;

    if (listener.positionX) {
      listener.positionX.setValueAtTime(position.x, t);
      listener.positionY.setValueAtTime(position.y, t);
      listener.positionZ.setValueAtTime(position.z, t);
      listener.forwardX.setValueAtTime(fx, t);
      listener.forwardY.setValueAtTime(fy, t);
      listener.forwardZ.setValueAtTime(fz, t);
      listener.upX.setValueAtTime(0, t);
      listener.upY.setValueAtTime(1, t);
      listener.upZ.setValueAtTime(0, t);
    }
  }

  /** Lowers ambience for `seconds` (a shout is playing). */
  duck(seconds: number, depth = 1): void {
    const { ctx, duckNode, sfxDuckNode } = this;

    if (!(ctx && duckNode && sfxDuckNode)) {
      return;
    }

    const t = ctx.currentTime;
    this.duckUntil = Math.max(this.duckUntil, t + seconds);

    for (const [node, level] of [
      [duckNode, DUCK_LEVEL],
      [sfxDuckNode, SFX_DUCK_LEVEL],
    ] as const) {
      node.gain.cancelScheduledValues(t);
      node.gain.setTargetAtTime(1 - (1 - level) * depth, t, DUCK_ATTACK);
      node.gain.setTargetAtTime(1, this.duckUntil, DUCK_RELEASE / 3);
    }
  }

  /** Warms the buffer cache; resolves to false when the file is missing. */
  async preload(id: string): Promise<boolean> {
    await this.loadIndex();
    const def = this.index?.sounds[id];

    if (!def) {
      return false;
    }

    const results = await Promise.all(
      def.files.map((file) => this.loadBuffer(file))
    );

    return results.every(Boolean);
  }

  /**
   * Fetches a sound once, in the background, ahead of its first play (the
   * director calls this as the listener nears a zone). Repeat calls are free.
   */
  prefetch(id: string): void {
    if (!this.running || this.prefetched.has(id)) {
      return;
    }

    this.prefetched.add(id);
    void this.preload(id);
  }

  /** Resolves once the context first runs (after a gesture, unmuted). */
  whenRunning(): Promise<void> {
    return this.runningPromise;
  }

  /**
   * Loads every one-shot flagged lazy (or not) one after another. Loops are
   * never warmed: each is fetched when it is first asked to play at a
   * non-zero level within earshot (setLoop), so ambience beds, temple and
   * metro hums and engine loops arrive by zone proximity.
   */
  async warm(lazy: boolean, pauseMs = 0, batch = 0): Promise<void> {
    await this.loadIndex();
    const ids: string[] = [];

    for (const [id, def] of Object.entries(this.index?.sounds ?? {})) {
      if (!def.loop && Boolean(def.lazy) === lazy) {
        ids.push(id);
      }
    }

    // Shouts and birds first: they are what the player is likeliest to hear soon.
    ids.sort((first, second) => warmPriority(first) - warmPriority(second));

    if (!lazy) {
      // `batch` ids at a time (0 = all at once), with a breath between
      // batches so decoding never holds the main thread in one long task.
      const size = batch > 0 ? batch : ids.length;

      for (let i = 0; i < ids.length; i += size) {
        // oxlint-disable-next-line eslint/no-await-in-loop
        await Promise.all(ids.slice(i, i + size).map((id) => this.preload(id)));

        if (batch > 0) {
          // oxlint-disable-next-line eslint/no-await-in-loop
          await sleep(BATCH_PAUSE_MS);
        }
      }

      return;
    }

    for (const id of ids) {
      // Sequential on purpose: lazy files trickle in without competing with play.
      // oxlint-disable-next-line eslint/no-await-in-loop
      await this.preload(id);
      // oxlint-disable-next-line eslint/no-await-in-loop
      await sleep(pauseMs);
    }
  }

  /** Current level of every running loop, keyed by loop key (dev timeline). */
  loopLevels() {
    return Object.fromEntries(
      [...this.loops].map(([key, voice]) => [
        key,
        Math.round(voice.level * 100) / 100,
      ])
    );
  }

  hasSound(id: string): boolean {
    return Boolean(this.index?.sounds[id]);
  }

  playOneShot(id: SoundId, options: OneShotOptions = {}): void {
    this.play(id, options);
  }

  /** Same as playOneShot for internal ids that are not part of SoundId. */
  playSound(id: string, options: OneShotOptions = {}): void {
    this.play(id, options);
  }

  /** One-shot travelling from `from` to `to` (metro, passing bus). */
  playMoving(
    id: string,
    from: SoundPosition,
    to: SoundPosition,
    seconds: number,
    volume = 1
  ): void {
    this.play(id, { position: from, volume }, { seconds, to });
  }

  setLoop(id: SoundId, options: LoopOptions, key: string = id): void {
    this.setLoopById(id, options, key);
  }

  /** Same as setLoop for internal ids that are not part of SoundId. */
  setLoopById(id: string, options: LoopOptions, key: string = id): void {
    const { ctx } = this;

    if (!(ctx && this.running)) {
      if (options.volume > 0) {
        this.pendingLoops.set(key, { id, options });
      } else {
        this.pendingLoops.delete(key);
      }

      return;
    }

    const existing = this.loops.get(key);

    const tooFar =
      options.position !== undefined &&
      this.distanceTo(options.position) > MAX_LOOP_DISTANCE;

    if (options.volume <= 0 || tooFar) {
      this.pendingLoops.delete(key);

      if (existing) {
        this.stopLoop(key, existing);
      }

      return;
    }

    if (existing) {
      this.updateLoop(existing, id, options);

      return;
    }

    this.startLoop(id, options, key);
  }

  stopAll(): void {
    for (const [key, voice] of this.loops) {
      this.stopLoop(key, voice);
    }

    this.pendingLoops.clear();
  }

  // -- graph ---------------------------------------------------------------

  private build(): void {
    if (!globalThis.AudioContext) {
      return;
    }

    const ctx = new AudioContext({ latencyHint: "interactive" });
    const master = ctx.createGain();
    master.gain.value = this.muted ? 0 : this.outputVolume ** 2;
    const compressor = ctx.createDynamicsCompressor();
    compressor.threshold.value = -14;
    compressor.knee.value = 18;
    compressor.ratio.value = 3.5;
    compressor.attack.value = 0.006;
    compressor.release.value = 0.22;
    const mapFilter = ctx.createBiquadFilter();
    mapFilter.type = "lowpass";
    mapFilter.frequency.value = this.mapMode ? MAP_MODE_CUTOFF : OPEN_CUTOFF;
    mapFilter.Q.value = 0.4;
    mapFilter.connect(master);
    master.connect(compressor);
    compressor.connect(ctx.destination);
    const duck = ctx.createGain();
    duck.connect(mapFilter);
    const sfxDuck = ctx.createGain();
    sfxDuck.connect(mapFilter);

    for (const name of ["sfx", "amb", "voice", "ui"] as const) {
      const bus = ctx.createGain();
      bus.gain.value = BUS_LEVEL[name];
      let target: AudioNode = mapFilter;

      if (name === "amb") {
        target = duck;
      } else if (name === "sfx") {
        target = sfxDuck;
      }

      bus.connect(target);
      this.buses.set(name, bus);

      if (name === "voice") {
        const send = ctx.createGain();
        send.gain.value = STREET_SEND;
        const street = ctx.createConvolver();
        street.buffer = makeStreetImpulse(ctx);
        bus.connect(send);
        send.connect(street);
        street.connect(mapFilter);
      }
    }

    this.ctx = ctx;
    this.master = master;
    this.mapFilter = mapFilter;
    this.duckNode = duck;
    this.sfxDuckNode = sfxDuck;
  }

  private bus(name: BusName): GainNode | null {
    return this.buses.get(name) ?? null;
  }

  private loadIndex(): Promise<void> {
    this.indexPromise ??= (async () => {
      try {
        const response = await fetch(INDEX_URL);

        if (!response.ok) {
          throw new Error(`index.json ${response.status}`);
        }

        // SAFETY: index.json is written by our own process.py and versioned;
        // a wrong shape just leaves sounds unresolved (calls are skipped).
        this.index = (await response.json()) as SoundIndex;
        this.note("load", "index", `${Object.keys(this.index.sounds).length}`);
      } catch (error) {
        this.note("error", "index", String(error));
        this.indexPromise = null;
      }
    })();

    return this.indexPromise;
  }

  private loadBuffer(file: string): Promise<AudioBuffer | null> {
    const cached = this.buffers.get(file);

    if (cached) {
      return Promise.resolve(cached);
    }

    if (this.failed.has(file)) {
      return Promise.resolve(null);
    }

    const inflight = this.loading.get(file);

    if (inflight) {
      return inflight;
    }

    const { ctx } = this;

    if (!ctx) {
      return Promise.resolve(null);
    }

    const promise = (async () => {
      try {
        const response = await fetch(`${AUDIO_BASE}/${file}${EXTENSION}`);

        if (!response.ok) {
          throw new Error(`${file} ${response.status}`);
        }

        const data = await response.arrayBuffer();
        const buffer = await ctx.decodeAudioData(data);
        this.buffers.set(file, buffer);
        this.note("load", file, buffer.duration.toFixed(2));

        return buffer;
      } catch (error) {
        this.failed.add(file);
        this.note("error", file, String(error));

        return null;
      } finally {
        this.loading.delete(file);
      }
    })();

    this.loading.set(file, promise);

    return promise;
  }

  private createChain(
    def: SoundDef,
    position: SoundPosition | undefined,
    hrtf: boolean
  ): Chain | null {
    const { ctx } = this;
    const bus = this.bus(def.bus);

    if (!(ctx && bus)) {
      return null;
    }

    const gain = ctx.createGain();

    if (!position) {
      gain.connect(bus);

      return { filter: null, gain, input: gain, panner: null };
    }

    const filter = ctx.createBiquadFilter();
    filter.type = "lowpass";
    filter.Q.value = 0.3;
    const panner = ctx.createPanner();
    panner.panningModel = hrtf ? "HRTF" : "equalpower";
    panner.distanceModel = "inverse";
    panner.refDistance = def.ref ?? DEFAULT_REF;
    panner.rolloffFactor = def.rolloff ?? DEFAULT_ROLLOFF;
    panner.maxDistance = 400;
    setPannerPosition(panner, position);
    filter.frequency.value = cutoffFor(this.distanceTo(position));
    gain.connect(filter);
    filter.connect(panner);
    panner.connect(bus);

    return { filter, gain, input: gain, panner };
  }

  private distanceTo(position: SoundPosition): number {
    return Math.hypot(
      position.x - this.listenerX,
      position.y - this.listenerY,
      position.z - this.listenerZ
    );
  }

  // -- one-shots -----------------------------------------------------------

  private pickFile(id: string, def: SoundDef): string {
    if (def.files.length === 1) {
      return def.files[0];
    }

    const last = this.lastFile.get(id);
    const choices = def.files.filter((file) => file !== last);
    const file = choices[Math.floor(Math.random() * choices.length)];
    this.lastFile.set(id, file);

    return file;
  }

  private swapWeakShout(id: string): string {
    if (id !== WEAK_SHOUT || Math.random() >= WEAK_SHOUT_SWAP) {
      return id;
    }

    const others = Object.keys(this.index?.sounds ?? {}).filter(
      (key) => key.startsWith("shout_kn_") && key !== WEAK_SHOUT
    );

    return others[Math.floor(Math.random() * others.length)] ?? id;
  }

  private isDuplicateUi(id: string): boolean {
    if (!id.startsWith("ui_")) {
      return false;
    }

    const stamp = this.ctx?.currentTime ?? 0;
    const last = this.lastPlayed.get(id);

    if (last !== undefined && stamp - last < UI_DEDUPE_SECONDS) {
      return true;
    }

    this.lastPlayed.set(id, stamp);

    return false;
  }

  private pickSprite(
    id: string,
    sprite: readonly (readonly [number, number])[]
  ): readonly [number, number] {
    const last = this.lastSprite.get(id);
    const choices: number[] = [];

    for (let index = 0; index < sprite.length; index += 1) {
      if (index !== last || sprite.length === 1) {
        choices.push(index);
      }
    }

    const picked = choices[Math.floor(Math.random() * choices.length)];
    this.lastSprite.set(id, picked);

    return sprite[picked];
  }

  private play(
    id: string,
    options: OneShotOptions,
    travel?: { to: SoundPosition; seconds: number }
  ): void {
    if (!this.running || this.muted || this.outputVolume <= 0) {
      return;
    }

    const soundId = this.swapWeakShout(id);
    const def = this.index?.sounds[soundId];

    if (!def) {
      if (this.index) {
        this.note("skip", id, "unknown sound");
      }

      return;
    }

    if (this.isDuplicateUi(soundId)) {
      return;
    }

    if (this.voiceCount >= MAX_VOICES) {
      this.note("skip", id, "voice limit");

      return;
    }

    if (
      options.position &&
      this.distanceTo(options.position) > MAX_ONE_SHOT_DISTANCE &&
      !travel
    ) {
      return;
    }

    const file = this.pickFile(soundId, def);
    const buffer = this.buffers.get(file);

    if (!buffer) {
      // Not loaded yet: fetch for next time, drop this play.
      void this.loadBuffer(file);
      this.note("skip", soundId, `${file} not loaded`);

      return;
    }

    this.launch({ buffer, def, file, id: soundId, options, travel });
  }

  private launch(voice: {
    id: string;
    def: SoundDef;
    file: string;
    buffer: AudioBuffer;
    options: OneShotOptions;
    travel?: { to: SoundPosition; seconds: number };
  }): void {
    const { ctx } = this;
    const { id, def, file, buffer, options, travel } = voice;

    const chain = ctx
      ? this.createChain(def, options.position, !def.loop)
      : null;

    if (!(ctx && chain)) {
      return;
    }

    const isVoice = def.bus === "voice";
    const jitter = isVoice ? VOICE_JITTER : (def.jitter ?? 0.04);
    const requested = options.rate ?? 1;

    const baseRate = isVoice
      ? 1 + (requested - 1) * VOICE_RATE_SHARE
      : requested;

    const rate = baseRate * (1 + (Math.random() * 2 - 1) * jitter);

    const volume =
      def.gain * (options.volume ?? 1) * (0.88 + Math.random() * 0.12);

    const source = ctx.createBufferSource();
    source.buffer = buffer;
    source.playbackRate.value = rate;
    source.connect(chain.input);
    const t = ctx.currentTime;
    let offset = 0;
    let { duration } = buffer;

    if (def.sprite && def.sprite.length > 0) {
      [offset, duration] = this.pickSprite(id, def.sprite);
    }

    const audible = duration / rate;
    const level = chain.gain.gain;
    level.setValueAtTime(0, t);
    level.linearRampToValueAtTime(volume, t + 0.005);
    level.setValueAtTime(volume, t + Math.max(0.006, audible - 0.03));
    level.linearRampToValueAtTime(0, t + audible);

    if (travel && chain.panner) {
      const end = t + travel.seconds;
      chain.panner.positionX.linearRampToValueAtTime(travel.to.x, end);
      chain.panner.positionY.linearRampToValueAtTime(travel.to.y, end);
      chain.panner.positionZ.linearRampToValueAtTime(travel.to.z, end);
    }

    this.voiceCount += 1;
    source.addEventListener("ended", () => {
      this.voiceCount -= 1;
      source.disconnect();
      chain.gain.disconnect();
    });
    source.start(t, offset, duration);

    if (def.bus === "voice") {
      // Only a shout you can hear makes the street dip, and by how close it is.
      const away = options.position ? this.distanceTo(options.position) : 0;

      const depth =
        1 -
        clamp01(
          (away - DUCK_FULL_DISTANCE) /
            (DUCK_NONE_DISTANCE - DUCK_FULL_DISTANCE)
        );

      if (depth > MIN_DUCK_DEPTH) {
        this.duck(audible + 0.35, depth);
      }
    }

    this.note("oneshot", id, file, {
      volume,
      x: options.position?.x,
      z: options.position?.z,
    });
  }

  // -- loops ---------------------------------------------------------------

  private flushPendingLoops(): void {
    const pending = [...this.pendingLoops];
    this.pendingLoops.clear();

    for (const [key, { id, options }] of pending) {
      this.setLoopById(id, options, key);
    }
  }

  private startLoop(id: string, options: LoopOptions, key: string): void {
    const def = this.index?.sounds[id];
    const { ctx } = this;

    if (!(def && ctx)) {
      return;
    }

    const file = this.pickFile(id, def);
    const buffer = this.buffers.get(file);

    if (!buffer) {
      // Retry once the file arrives, if the caller still wants it.
      this.pendingLoops.set(key, { id, options });
      void this.retryLoopWhenLoaded(id, key, file);

      return;
    }

    const chain = this.createChain(def, options.position, false);

    if (!chain) {
      return;
    }

    const source = ctx.createBufferSource();
    source.buffer = buffer;
    source.loop = true;
    source.playbackRate.value = options.rate ?? 1;
    source.connect(chain.input);
    const t = ctx.currentTime;
    chain.gain.gain.setValueAtTime(0, t);
    chain.gain.gain.linearRampToValueAtTime(
      loopLevel(def, options.volume),
      t + FADE_IN
    );
    // Random start so several instances of one bed do not phase together.
    source.start(t, Math.random() * buffer.duration);
    this.loops.set(key, {
      chain,
      level: loopLevel(def, options.volume),
      source,
      stopTimer: null,
    });
    this.note("loop", id, file, {
      volume: loopLevel(def, options.volume),
      x: options.position?.x,
      z: options.position?.z,
    });
  }

  private async retryLoopWhenLoaded(
    id: string,
    key: string,
    file: string
  ): Promise<void> {
    const loaded = await this.loadBuffer(file);
    const wanted = this.pendingLoops.get(key);

    if (loaded && wanted) {
      this.pendingLoops.delete(key);
      this.setLoopById(id, wanted.options, key);
    }
  }

  private updateLoop(voice: LoopVoice, id: string, options: LoopOptions): void {
    const { ctx } = this;
    const def = this.index?.sounds[id];

    if (!(ctx && def)) {
      return;
    }

    const t = ctx.currentTime;

    if (voice.stopTimer) {
      clearTimeout(voice.stopTimer);
      voice.stopTimer = null;
    }

    voice.level = loopLevel(def, options.volume);
    voice.chain.gain.gain.cancelScheduledValues(t);
    voice.chain.gain.gain.setTargetAtTime(voice.level, t, 0.12);

    if (options.rate !== undefined) {
      voice.source.playbackRate.setTargetAtTime(options.rate, t, 0.08);
    }

    if (options.position && voice.chain.panner && voice.chain.filter) {
      setPannerPosition(voice.chain.panner, options.position);
      voice.chain.filter.frequency.setTargetAtTime(
        cutoffFor(this.distanceTo(options.position)),
        t,
        0.2
      );
    }
  }

  private stopLoop(key: string, voice: LoopVoice): void {
    const { ctx } = this;

    if (!ctx) {
      return;
    }

    const t = ctx.currentTime;
    voice.chain.gain.gain.cancelScheduledValues(t);
    voice.chain.gain.gain.setTargetAtTime(0, t, FADE_OUT / 4);
    this.loops.delete(key);
    voice.stopTimer = setTimeout(() => {
      voice.source.stop();
      voice.source.disconnect();
      voice.chain.gain.disconnect();
    }, FADE_OUT * 1000);
    this.note("loop-stop", key);
  }

  // -- log -----------------------------------------------------------------

  private note(
    kind: AudioLogEntry["kind"],
    id: string,
    note?: string,
    extra: { volume?: number; x?: number; z?: number } = {}
  ): void {
    const entry: AudioLogEntry = { id, kind, t: now() };

    if (kind === "oneshot" || kind === "loop") {
      entry.file = note;
    } else {
      entry.note = note;
    }

    if (extra.x !== undefined) {
      entry.x = Math.round(extra.x);
      entry.z = Math.round(extra.z ?? 0);
    }

    if (extra.volume !== undefined) {
      entry.volume = Math.round(extra.volume * 100) / 100;
    }

    this.log.push(entry);

    if (this.log.length > MAX_LOG) {
      this.log.splice(0, this.log.length - MAX_LOG);
    }
  }
}
