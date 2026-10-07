// Large runtime assets (GLBs, audio, renders, sky) live in Cloudflare R2 in
// production. NEXT_PUBLIC_ASSET_BASE is the bucket's public URL including the
// version prefix (e.g. https://assets.example.com/v1). When it is unset, paths
// resolve against /public, which `node scripts/upload-assets.mjs --pull`
// fills for local development.
const ASSET_BASE = (process.env.NEXT_PUBLIC_ASSET_BASE ?? "").replace(
  /\/$/u,
  ""
);

const ABSOLUTE_URL = /^[a-z][a-z\d+.-]*:/iu;

export const assetUrl = (path: string): string =>
  ABSOLUTE_URL.test(path) ? path : `${ASSET_BASE}${path}`;
