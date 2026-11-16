import type { NextConfig } from "next";

// The browser only ever talks to its own origin at /engine/*; this rewrite
// forwards those calls to the recognition API (docs/API_CONTRACT.md).
const API_URL = (process.env.API_URL ?? "http://localhost:8000").replace(/\/+$/, "");

const nextConfig: NextConfig = {
  // Always define the mock flag at build time ("1" or "0"), so the bundler can
  // remove the in-browser mock from production bundles entirely.
  env: {
    NEXT_PUBLIC_API_MOCK: process.env.NEXT_PUBLIC_API_MOCK === "1" ? "1" : "0",
  },
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [{ source: "/engine/:path*", destination: `${API_URL}/:path*` }];
  },
};

export default nextConfig;
