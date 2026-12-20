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
  async headers() {
    // The characters and the performances are the site's largest files and change rarely. A day in the
    // browser's cache, then a background check: a repeat visit to the Stage downloads nothing. Not
    // `immutable`, because a file can change without changing its name.
    const value = "public, max-age=86400, stale-while-revalidate=604800";
    // "/stage" itself is a page and keeps Next.js's own headers: only the folders of files are named.
    return ["/models/:path*", "/stage/samples/:path*", "/stage/pack/:path*"].map((source) => ({
      source,
      headers: [{ key: "Cache-Control", value }],
    }));
  },
  async rewrites() {
    return [{ source: "/engine/:path*", destination: `${API_URL}/:path*` }];
  },
};

export default nextConfig;
