# CloudDesk frontend

Next.js 16 + TypeScript + Tailwind CSS 4 + shadcn/ui + Recharts + TanStack Table.
All libraries are free and open source. The app uses demo data only; it does not need the backend yet.

## Run it

```bash
npm install      # first time only
npm run dev      # then open http://localhost:3000
```

Other commands: `npm run build` (production build), `npm run lint` (check code).

### Low on memory?

`npm run dev` rebuilds pages as you edit and uses about 1 GB of RAM.
To just look at the app, run `npm run preview` instead (builds once, then serves it): about 120 MB.

Pages: `/login`, `/register`, `/dashboard`, `/servers`, `/applications`, `/uptime`,
`/alerts`, `/incidents`, `/logs`, `/analytics`, `/team`, `/settings`.

## Where things live

```
src/
  app/                     Pages (Next.js App Router)
    (app)/layout.tsx       Sidebar + top bar around every logged-in page
    (app)/dashboard/       Dashboard page, loading.tsx (skeleton), error.tsx
  components/
    ui/                    shadcn/ui building blocks (button, card, table, select…)
    common/                Our shared pieces: stat card, badges, empty/error states
    charts/                MetricChart (Recharts, interactive)
    data-table/            DataTable: search, filters, sorting, pagination
    layout/                App shell, sidebar, nav list (nav.ts)
  features/<page>/         Parts used only by one page (dashboard, servers, alerts…)
  services/                Data access: demo or real API (live.ts), browser actions (actions.ts)
  lib/api/                 API helpers for the server (server.ts) and browser (client.ts)
  data/demo/               Demo data (servers, incidents, alerts, metrics)
  types/                   TypeScript types shared by everything
  lib/                     Small helpers (cn, time formatting)
```

## Demo data or the real API

By default the app shows demo data, so it runs without the backend.
To use the real FastAPI backend, copy `.env.example` to `.env.local` and set:

```
NEXT_PUBLIC_USE_API=true          # load data from the API (needs a rebuild to change)
API_URL=http://localhost:8000     # where the Next.js server reaches the API (prod: http://api:8000)
```

Then start the backend and run `npm run dev` (or `npm run preview`). Sign in on /login.

How it works:

- Pages call functions in `src/services/`. Each one checks `USE_API` and either
  returns demo data or calls `src/services/live.ts`, which fetches the API and
  reshapes the answer into the same types. Pages and components don't change.
- Buttons and forms (create, acknowledge, resolve, mute, team, profile) go through
  `src/services/actions.ts` in the browser.
- The browser only talks to its own address (`/api/v1/...`). In development Next.js
  forwards that to `API_URL`; in production Caddy does. So login cookies work and
  no CORS setup is needed.
- Login lives in HttpOnly cookies set by the API. JavaScript never sees or stores a
  token (nothing in localStorage).
- `src/proxy.ts` sends signed-out visitors to /login. When the short-lived access
  cookie expires, /refresh swaps the refresh cookie for a new one and returns you
  to the page you were on.

What the backend doesn't have yet (shown as "Coming soon" or left out in API mode):
notification settings, API keys, password change, email invites (you can add
people who already have an account), "check now" (the button shows the latest
check instead), per-disk sizes, server region/IP. Chart times are shown in UTC.

## Adding more shadcn/ui components

`npx shadcn@latest add dialog` (or any component name). Settings are in `components.json`.
