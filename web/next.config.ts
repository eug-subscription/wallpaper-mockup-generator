import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone", // small self-contained server for the Docker image
  cacheComponents: true,
  partialPrefetching: true,
  experimental: {
    // the proxy (sign-in) buffers request bodies up to this size; designs are uploaded whole (up to 200 MB), with
    // the form's other fields beside them, so a 200 MB design still fits
    proxyClientMaxBodySize: "201mb",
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
