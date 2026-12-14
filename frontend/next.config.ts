import type { NextConfig } from "next";
import { loadEnvConfig } from "@next/env";
import path from "node:path";

// Single source of configuration: the repo-root .env (see .env.example).
loadEnvConfig(path.resolve(process.cwd(), ".."));

const backendUrl = process.env.BACKEND_URL ?? "http://localhost:8000";

function contentSecurityPolicy(): string {
  const always = ["frame-ancestors 'none'", "object-src 'none'", "base-uri 'self'", "form-action 'self'"];
  if (process.env.NODE_ENV !== "production") return always.join("; ");
  return [...always, "script-src 'self' 'unsafe-inline'", "connect-src 'self'", "worker-src 'self' blob:"].join(
    "; ",
  );
}

const nextConfig: NextConfig = {
  // The Docker image runs the self-contained server (see Dockerfile); `npm run start` doesn't.
  output: process.env.NEXT_OUTPUT === "standalone" ? "standalone" : undefined,
  // Assistant replies stream over the /api proxy; a slow (e.g. local) model can take minutes.
  experimental: { proxyTimeout: 10 * 60_000 },
  turbopack: {
    rules: {
      "*.css": { loaders: ["@tailwindcss/turbopack"] },
    },
  },
  // All API calls are same-origin (/api/*) and proxied to FastAPI, so session
  // cookies stay first-party and tokens never reach browser JavaScript.
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${backendUrl}/api/:path*` }];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Frame-Options", value: "DENY" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), geolocation=(), microphone=(self)" },
          // Defence in depth: no framing, plugins, <base> hijacking or off-site form posts.
          // In production, scripts may only come from this site (Next.js needs its inline
          // bootstrap scripts) and the page may only talk to this site, so injected markup
          // can't load a remote script or send data elsewhere. Images stay open: emails show
          // remote images inside their sandboxed frame, which inherits this policy.
          { key: "Content-Security-Policy", value: contentSecurityPolicy() },
          ...(process.env.NODE_ENV === "production"
            ? [{ key: "Strict-Transport-Security", value: "max-age=31536000; includeSubDomains" }]
            : []),
        ],
      },
    ];
  },
};

export default nextConfig;
