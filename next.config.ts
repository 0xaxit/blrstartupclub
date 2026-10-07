import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // headless tests reach the dev server via 127.0.0.1
  allowedDevOrigins: ["127.0.0.1"],
  // the dev badge overlaps the Explore radar
  devIndicators: false,
  reactCompiler: true,
};

export default nextConfig;
