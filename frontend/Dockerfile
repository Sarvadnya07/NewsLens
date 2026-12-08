# ==============================================================================
# NewsLens India — Frontend & Reverse Proxy Dockerfile
# Multi-stage: Node 20 builder -> Caddy 2.9 minimal web server
# ==============================================================================

# ------------------------------------------------------------------------------
# Stage 1: Frontend Asset Builder
# ------------------------------------------------------------------------------
FROM node:20-alpine AS builder

WORKDIR /build

# Enable Corepack and pnpm
RUN corepack enable && corepack prepare pnpm@latest --activate

# Copy package manifests and lockfile
COPY package.json pnpm-lock.yaml ./

# Install dependencies strictly from lockfile
RUN pnpm install --frozen-lockfile

# Copy frontend source code and configuration
COPY . .

# Build production assets (TypeScript validation + Vite bundle)
RUN pnpm run build

# ------------------------------------------------------------------------------
# Stage 2: Production Caddy Web Server
# ------------------------------------------------------------------------------
FROM caddy:2.9-alpine AS runtime

# Copy compiled static assets from builder stage
COPY --from=builder /build/dist /srv

# Copy reverse proxy configuration
COPY Caddyfile /etc/caddy/Caddyfile

EXPOSE 80 443

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD wget --no-verbose --tries=1 --spider http://localhost/ || exit 1

CMD ["caddy", "run", "--config", "/etc/caddy/Caddyfile", "--adapter", "caddyfile"]
