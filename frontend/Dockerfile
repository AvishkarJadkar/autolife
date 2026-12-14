# Autolife web image: the Next.js server in standalone mode.
# The /api proxy target is fixed when the image is built: pass --build-arg BACKEND_URL
# (default http://api:8000, the API service in docker-compose.prod.yml).
FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund

FROM node:22-alpine AS build
WORKDIR /app
ARG BACKEND_URL=http://api:8000
ENV BACKEND_URL=$BACKEND_URL \
    NEXT_OUTPUT=standalone \
    NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:22-alpine
WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME=0.0.0.0
RUN addgroup -S autolife && adduser -S -G autolife -u 10001 autolife
COPY --from=build --chown=autolife:autolife /app/.next/standalone ./
COPY --from=build --chown=autolife:autolife /app/.next/static ./.next/static
USER autolife
EXPOSE 3000
CMD ["node", "server.js"]
