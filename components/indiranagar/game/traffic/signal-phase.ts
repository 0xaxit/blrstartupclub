// Fixed-time signal plan shared by the simulation (worker) and the lamp
// overlay (main thread): both derive the light from the same clock.

export type SignalLight = "green" | "amber" | "red";

const SIGNAL_CYCLE = 46;
const SIGNAL_GREEN = 18;
const SIGNAL_AMBER = 3;
const SIGNAL_HALF = 23;
const JUNCTION_OFFSET = 7.3;

/** Light shown to approach `group` of signalled `junction` at `time`, seconds. */
export const signalLight = (
  junction: number,
  group: number,
  time: number
): SignalLight => {
  const offset = (junction * JUNCTION_OFFSET) % SIGNAL_CYCLE;
  const t = (time + offset) % SIGNAL_CYCLE;
  const start = group * SIGNAL_HALF;

  if (t >= start && t < start + SIGNAL_GREEN) {
    return "green";
  }

  if (t >= start + SIGNAL_GREEN && t < start + SIGNAL_GREEN + SIGNAL_AMBER) {
    return "amber";
  }

  return "red";
};
