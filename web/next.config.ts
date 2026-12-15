import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  allowedDevOrigins: ["127.0.0.1"],
  async redirects() {
    return [
      { source: "/", destination: "/cardiovascular", permanent: false },
      { source: "/:section(about|ai-search|approved-leads|business-signals|clinical-trials|companies|company-atlas|funding|leads|search-history|sources|tenders)", destination: "/cardiovascular/:section", permanent: false },
    ];
  },
  async rewrites() {
    return [
      { source: "/cardiovascular", destination: "/" },
      { source: "/diabetes", destination: "/" },
      { source: "/cardiovascular/:path*", destination: "/:path*" },
      { source: "/diabetes/:path*", destination: "/:path*" },
    ];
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
};

export default nextConfig;
