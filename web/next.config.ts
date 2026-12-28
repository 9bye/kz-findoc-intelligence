import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  async rewrites() {
    if (process.env.NODE_ENV === "development") {
      return [
        {
          source: "/api/:path*",
          destination: "http://127.0.0.1:8000/:path*",
        },
        {
          source: "/health",
          destination: "http://127.0.0.1:8000/health",
        },
      ];
    }
    return [];
  },
};

export default nextConfig;
