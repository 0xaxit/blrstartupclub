// Global wind model: a slow, noise-driven breeze (Ghibli, not a storm).
// Strength wanders between ~0.2 and ~0.6 over tens of seconds, the
// direction drifts around a prevailing westerly, and every so often a gust
// swells in, holds and dies away. Pure and allocation-free per step.

const TAU = Math.PI * 2;

// Prevailing direction the wind blows toward (matches the store default).
const BASE_ANGLE = Math.atan2(-0.6, 0.8);
const DIRECTION_DRIFT = 0.55;
const MIN_STRENGTH = 0.2;
const STRENGTH_RANGE = 0.4;

// Mean seconds between gusts; stronger breezes gust more often.
const GUST_INTERVAL = 18;
const MAX_GUSTS = 3;

// The shader clock runs faster in stronger wind (integrated, so no jumps).
const CLOCK_BASE = 0.65;
const CLOCK_GAIN = 0.9;
const GUST_VEER = 0.25;

export interface WindSample {
  strength: number;
  gust: number;
  dirX: number;
  dirZ: number;
  /** Integrated shader clock. */
  clock: number;
}

/** One gust: its own size, veer and attack / hold / release times. */
export interface Gust {
  age: number;
  peak: number;
  veer: number;
  attack: number;
  hold: number;
  release: number;
}

export interface WindField {
  time: number;
  clock: number;
  gusts: Gust[];
  nextGust: number;
  random: () => number;
}

// Smooth 1D value noise, [-1, 1].
const hash = (n: number) => {
  const s = Math.sin(n * 127.1 + 311.7) * 43_758.5453;

  return (s - Math.floor(s)) * 2 - 1;
};

const noise = (x: number) => {
  const i = Math.floor(x);
  const f = x - i;
  const u = f * f * (3 - 2 * f);

  return hash(i) * (1 - u) + hash(i + 1) * u;
};

const fbm = (x: number, seed: number) =>
  noise(x + seed) * 0.65 + noise(x * 2.03 + seed * 1.7) * 0.35;

// Small deterministic PRNG (Park–Miller) so tests can reproduce a run.
const PRNG_MODULUS = 2_147_483_647;
const PRNG_MULTIPLIER = 16_807;

const parkMiller = (seed: number) => {
  let state = Math.max(1, Math.floor(seed) % PRNG_MODULUS);

  return () => {
    state = (state * PRNG_MULTIPLIER) % PRNG_MODULUS;

    return (state - 1) / (PRNG_MODULUS - 1);
  };
};

export const createRandom = parkMiller;

export const createWindField = (seed = 7): WindField => {
  const random = parkMiller(seed);

  return {
    clock: 0,
    gusts: [],
    nextGust: 4 + random() * GUST_INTERVAL,
    random,
    time: 0,
  };
};

const gustEnvelope = (gust: Gust) => {
  const { age, attack, hold, release } = gust;

  if (age < attack) {
    const u = age / attack;

    return u * u * (3 - 2 * u);
  }

  if (age < attack + hold) {
    return 1;
  }

  const u = (age - attack - hold) / release;

  if (u >= 1) {
    return 0;
  }

  const v = 1 - u;

  return v * v * (3 - 2 * v);
};

const startGust = (field: WindField): Gust => {
  const { random } = field;
  const roll = random();

  return {
    age: 0,
    attack: 0.8 + random() * 1.8,
    hold: 0.4 + random() * 2.2,
    // Most gusts are modest; strong ones are rare.
    peak: 0.25 + roll * roll * 0.65,
    release: 2 + random() * 3.5,
    veer: (random() * 2 - 1) * GUST_VEER,
  };
};

/** Advances the field by dt seconds and writes the sample into `out`. */
export const stepWind = (field: WindField, dt: number, out: WindSample) => {
  field.time += dt;
  const { time } = field;

  const strength =
    MIN_STRENGTH + STRENGTH_RANGE * (0.5 + 0.5 * fbm(time * 0.035, 3.1));

  field.nextGust -= dt * (0.6 + strength);

  if (field.nextGust <= 0) {
    // A gust may start while the last one fades: they overlap, never reset.
    if (field.gusts.length >= MAX_GUSTS) {
      field.gusts.shift();
    }

    field.gusts.push(startGust(field));
    // Irregular spacing: 0.3x to 2.2x the mean.
    field.nextGust =
      GUST_INTERVAL * (0.3 + field.random() * field.random() * 3.8);
  }

  let calm = 1;
  let veer = 0;

  for (const gust of field.gusts) {
    gust.age += dt;
    const level = gust.peak * gustEnvelope(gust);
    calm *= 1 - level;
    veer += gust.veer * gustEnvelope(gust);
  }

  field.gusts = field.gusts.filter(
    (gust) => gust.age < gust.attack + gust.hold + gust.release
  );
  // Leaves in a real breeze never sit perfectly still: a faint flutter of
  // turbulence rides on top of the scripted gusts.
  const turbulence = 0.06 * (0.5 + 0.5 * fbm(time * 0.6, 9.4));
  const gust = Math.min(1, 1 - calm + turbulence);

  const angle = BASE_ANGLE + DIRECTION_DRIFT * fbm(time * 0.012, 17.3) + veer;
  field.clock += dt * (CLOCK_BASE + CLOCK_GAIN * (strength + gust * 0.5));

  // Keep the float clock small enough for GPU precision (sin() periods in
  // the shader are all long multiples of this wrap).
  if (field.clock > TAU * 1000) {
    field.clock -= TAU * 1000;
  }

  out.strength = strength;
  out.gust = gust;
  out.dirX = Math.cos(angle);
  out.dirZ = Math.sin(angle);
  out.clock = field.clock;
};
