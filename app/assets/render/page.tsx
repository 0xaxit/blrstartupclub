import { notFound } from "next/navigation";

import { ThumbStage } from "@/components/assets/thumb-stage";

// Dev-only stage for scripts/assets/render-thumbs.mjs: one model, one
// transparent still frame. Production builds answer 404.

const RenderPage = async ({
  searchParams,
}: {
  searchParams: Promise<{ path?: string }>;
}) => {
  if (process.env.NODE_ENV === "production") {
    notFound();
  }

  const { path } = await searchParams;

  if (!path?.endsWith(".glb")) {
    notFound();
  }

  return <ThumbStage path={path} />;
};

export default RenderPage;
