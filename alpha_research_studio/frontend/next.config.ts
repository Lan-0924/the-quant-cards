import type { NextConfig } from "next";

/**
 * Deployed on Vercel with Root Directory `alpha_research_studio/frontend`.
 * The Python simulation backend is NOT deployed here; the server-side route handler
 * `/api/studio/[...path]` forwards requests to it (STUDIO_BACKEND_URL).
 */
const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
];

const nextConfig: NextConfig = {
  poweredByHeader: false,
  reactStrictMode: true,
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
};

export default nextConfig;
