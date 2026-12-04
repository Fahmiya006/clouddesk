// Switch between demo data and the real backend.
//   NEXT_PUBLIC_USE_API=true  -> pages load data from the FastAPI backend
//   (not set)                 -> pages use the demo data in src/data/demo
export const USE_API = process.env.NEXT_PUBLIC_USE_API === "true";

// Where the Next.js SERVER reaches the API (never sent to the browser).
// Development: http://localhost:8000. Production (Docker): http://api:8000.
export const API_URL = (process.env.API_URL ?? "http://localhost:8000").replace(/\/$/, "");

// The browser always calls the API on the same origin, at /api/v1/...
// (Next.js forwards it in development; Caddy does it in production),
// so login cookies just work and no CORS setup is needed.
export const API_PREFIX = "/api/v1";
