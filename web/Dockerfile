# Web image: Next.js standalone server on Node 26.
FROM node:26-slim AS base
RUN npm install --global --silent pnpm@12.26.0
WORKDIR /app

FROM base AS build
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
# HeroUI Pro's postinstall downloads the licensed components with the CI/CD token (HEROUI_AUTH_TOKEN), given as a
# build secret: it's never written to a layer or the image. This layer is cached while the lockfile is unchanged,
# so ordinary deploys don't count against HeroUI's daily download limit.
RUN --mount=type=secret,id=heroui_auth_token,env=HEROUI_AUTH_TOKEN pnpm install --frozen-lockfile
COPY . .
ENV NEXT_TELEMETRY_DISABLED=1
# Server Action IDs are hashed with this key. A fixed key (NEXT_SERVER_ACTIONS_ENCRYPTION_KEY, a build secret) keeps
# them the same across builds, so a page left open over a deploy still works; without it each build makes its own
# key and the open page's buttons fail ("Failed to find Server Action").
RUN --mount=type=secret,id=next_actions_key,env=NEXT_SERVER_ACTIONS_ENCRYPTION_KEY pnpm build

FROM node:26-slim AS run
WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME=0.0.0.0
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static
USER node
EXPOSE 3000
CMD ["node", "server.js"]
