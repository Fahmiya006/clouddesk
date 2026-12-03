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

FROM node:24-alpine AS build
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM node:24-alpine AS runtime
WORKDIR /app
ENV NODE_ENV=production \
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
