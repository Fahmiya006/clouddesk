# syntax=docker/dockerfile:1
# ---------------------------------------------------------------------------
# CloudDesk dashboard (Next.js): PRODUCTION image.
#
# Build context is the frontend/ folder:
#   docker build -f deploy/frontend.Dockerfile -t clouddesk-web ./frontend
#
# Stage 1 installs every package and runs "next build".
# Stage 2 installs only runtime packages and copies the built app, then runs
# "next start" as a non-root user.
# ---------------------------------------------------------------------------

FROM node:25-alpine AS build
WORKDIR /app
# true = the dashboard shows real data from the API (production).
# false = built-in demo data. Next.js bakes NEXT_PUBLIC_* values into the
# build, so this must be set here, at build time, not when the container runs.
ARG NEXT_PUBLIC_USE_API=true
ENV NEXT_TELEMETRY_DISABLED=1 \
    NEXT_PUBLIC_USE_API=$NEXT_PUBLIC_USE_API
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# public/ may be empty, and git doesn't keep empty folders; make sure it exists.
RUN mkdir -p public && npm run build

FROM node:25-alpine AS runtime
WORKDIR /app
ARG NEXT_PUBLIC_USE_API=true
ENV NODE_ENV=production \
    NEXT_PUBLIC_USE_API=$NEXT_PUBLIC_USE_API \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME=0.0.0.0
COPY package.json package-lock.json ./
RUN npm ci --omit=dev && npm cache clean --force
COPY --from=build --chown=node:node /app/.next ./.next
COPY --from=build --chown=node:node /app/public ./public
COPY --from=build /app/next.config.ts ./
USER node

EXPOSE 3000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1:3000/ || exit 1

CMD ["npx", "next", "start", "-p", "3000"]
