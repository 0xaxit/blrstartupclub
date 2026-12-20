import { NextResponse } from "next/server";

import { isJobCompanyId } from "@/components/indiranagar/game/jobs/job-types";

import { loadJobs } from "../_lib/load-jobs";

// Cached one hour in-process, and at the CDN for the same time.
const CACHE_CONTROL = "public, s-maxage=3600, stale-while-revalidate=600";

export const GET = async (
  request: Request,
  ctx: RouteContext<"/api/jobs/[company]">
) => {
  const { company } = await ctx.params;

  if (!isJobCompanyId(company)) {
    return NextResponse.json({ error: "Unknown company" }, { status: 404 });
  }

  // ?fresh skips the cache; dev only, so it cannot be used to hammer upstreams.
  const fresh =
    process.env.NODE_ENV !== "production" &&
    new URL(request.url).searchParams.has("fresh");

  try {
    const body = await loadJobs(company, fresh);

    return NextResponse.json(body, {
      headers: {
        "cache-control":
          body.status === "live" && !body.stale && !fresh
            ? CACHE_CONTROL
            : "no-store",
      },
    });
  } catch {
    return NextResponse.json(
      { error: "Listings are unavailable right now" },
      { headers: { "cache-control": "no-store" }, status: 502 }
    );
  }
};
