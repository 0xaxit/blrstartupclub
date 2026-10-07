import { z } from "zod";

import type { JobsResponse } from "./job-types";
import { JOB_COMPANY_IDS } from "./job-types";

const jobSchema = z.object({
  id: z.string(),
  location: z.string(),
  postedAt: z.string().optional(),
  region: z.enum(["bengaluru", "india", "other"]),
  remote: z.boolean(),
  team: z.string(),
  title: z.string(),
  type: z.string(),
  updatedAt: z.string().optional(),
  url: z.string(),
});

// Validates the API route's JSON (client) and the stored snapshots (server).
export const jobsResponseSchema: z.ZodType<JobsResponse> = z.object({
  careersUrl: z.string(),
  company: z.enum(JOB_COMPANY_IDS),
  fetchedAt: z.string(),
  jobs: z.array(jobSchema),
  name: z.string(),
  note: z.string().optional(),
  source: z.string(),
  stale: z.boolean().optional(),
  status: z.enum(["live", "historical", "snapshot", "no-feed"]),
});
