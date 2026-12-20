"use client";

import { useEffect, useState } from "react";

import type { JobsResponse } from "../game/jobs/job-types";

export type OfficeJobs =
  | { status: "loading" }
  | { status: "unavailable" }
  | { status: "ready"; count: number; bengaluru: number; careersUrl: string };

const cache = new Map<string, OfficeJobs>();

const summarise = (body: JobsResponse): OfficeJobs => ({
  bengaluru: body.jobs.filter(({ region }) => region === "bengaluru").length,
  careersUrl: body.careersUrl,
  count: body.jobs.length,
  status: "ready",
});

const load = async (id: string, signal: AbortSignal): Promise<OfficeJobs> => {
  try {
    const response = await fetch(`/api/jobs/${id}`, { signal });

    if (!response.ok) {
      return { status: "unavailable" };
    }

    // SAFETY: /api/jobs/<id> returns a JobsResponse (job-types.ts, shared with the route).
    return summarise((await response.json()) as JobsResponse);
  } catch {
    return { status: "unavailable" };
  }
};

/** Open-role count for an office; null id (hotspots) skips the request. */
export const useOfficeJobs = (id: string | null): OfficeJobs | null => {
  const [fetched, setFetched] = useState<{
    id: string;
    result: OfficeJobs;
  } | null>(null);

  // The jobs route is the only data layer for this card; request is aborted on change.
  // oxlint-disable-next-line react-doctor/no-fetch-in-effect
  useEffect(() => {
    if (!id || cache.has(id)) {
      return;
    }

    const controller = new AbortController();

    const run = async () => {
      const result = await load(id, controller.signal);

      if (controller.signal.aborted) {
        return;
      }

      if (result.status === "ready") {
        cache.set(id, result);
      }

      setFetched({ id, result });
    };

    run();

    return () => controller.abort();
  }, [id]);

  if (!id) {
    return null;
  }

  const cached = cache.get(id);

  if (cached) {
    return cached;
  }

  return fetched?.id === id ? fetched.result : { status: "loading" };
};
