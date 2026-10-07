// Test and profiling handles on `window` (__perf, __explore, __game,
// __traffic, __graphics). On in development; off in production builds unless
// the build was made with NEXT_PUBLIC_PERF_HOOKS=1 (profiling builds only).
export const DEV_HOOKS =
  process.env.NODE_ENV !== "production" ||
  process.env.NEXT_PUBLIC_PERF_HOOKS === "1";
