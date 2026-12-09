import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone", // small self-contained server for the Docker image
  cacheComponents: true,
  partialPrefetching: true,
  experimental: {
    // the basic-auth proxy buffers request bodies up to this size; designs are uploaded whole (up to 200 MB)
    proxyClientMaxBodySize: "200mb",
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
