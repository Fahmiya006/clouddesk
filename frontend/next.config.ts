import type { NextConfig } from "next";

const isDev = process.env.NODE_ENV !== "production";

// Extra origin the browser may call for the API, e.g. http://localhost:8000 in development.
// In production the API is served from the same origin (/api/v1), so 'self' covers it.
const apiOrigin = process.env.NEXT_PUBLIC_API_ORIGIN ?? (isDev ? "http://localhost:8000" : "");

// Content-Security-Policy: limits where scripts, styles and requests may come from.
// Next.js inlines small bootstrap scripts, so script-src needs 'unsafe-inline'
// (switch to per-request nonces later if we need a stricter policy).
const csp = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self'",
  `connect-src 'self'${apiOrigin ? ` ${apiOrigin}` : ""}${isDev ? " ws:" : ""}`,
  "frame-ancestors 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "object-src 'none'",
].join("; ");

const nextConfig: NextConfig = {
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
  // API mode: forward /api/* to the FastAPI backend, so the browser talks to one origin.
  async rewrites() {
    if (process.env.NEXT_PUBLIC_USE_API !== "true") return [];
    const api = (process.env.API_URL ?? "http://localhost:8000").replace(/\/$/, "");
    return [{ source: "/api/:path*", destination: `${api}/api/:path*` }];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "Content-Security-Policy", value: csp },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        ],
      },
    ];
  },
};

export default nextConfig;
