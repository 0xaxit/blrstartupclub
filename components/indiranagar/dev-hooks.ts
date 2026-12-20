// Test and profiling handles on `window` (__perf, __explore, __game,
// __traffic, __graphics, __audio). On in development; off in production
// builds unless the build was made with NEXT_PUBLIC_PERF_HOOKS=1 (profiling
// builds) or the page was opened with ?bench (scripts/bench, which measures
// the real production build). The handles only read state or drive the
// player and camera, so exposing them on request costs nothing otherwise.
const benchRequested = (): boolean => {
  try {
    return new URLSearchParams(globalThis.location?.search ?? "").has("bench");
  } catch {
    return false;
  }
};

export const DEV_HOOKS =
  process.env.NODE_ENV !== "production" ||
  process.env.NEXT_PUBLIC_PERF_HOOKS === "1" ||
  benchRequested();
