import NextAuth from "next-auth";
import type { NextAuthConfig } from "next-auth";
import Credentials from "next-auth/providers/credentials";
import Google from "next-auth/providers/google";

import { devLoginEnabled } from "@/lib/server/env";
import { syncAccount } from "@/lib/server/sync";

/**
 * Auth.js (v5) configuration.
 *
 * - Google is the only production sign-in method. Anyone with a verified Google account can
 *   sign in; the studio account is created on the first successful sign-in (backend
 *   `POST /auth/sync`, called from the `signIn` callback).
 * - Sessions use the JWT strategy (encrypted cookie, no Auth.js database).
 * - `STUDIO_DEV_LOGIN=1` adds a local test identity for development; it is disabled on Vercel
 *   and rejected by a production backend.
 */
const providers: NextAuthConfig["providers"] = [Google];

if (devLoginEnabled()) {
  providers.push(
    Credentials({
      id: "dev",
      name: "Local test identity",
      credentials: { email: { label: "Email", type: "email" } },
      authorize: async (credentials) => {
        const email = String(credentials?.email ?? "").trim().toLowerCase();
        if (!/^[^@\s]+@[^@\s]+$/.test(email)) return null;
        return { id: `dev:${email}`, email, name: email.split("@")[0] };
      },
    }),
  );
}

export const authConfig: NextAuthConfig = {
  providers,
  session: { strategy: "jwt", maxAge: 14 * 24 * 3600 },
  pages: { signIn: "/signin", error: "/signin" },
  trustHost: true,
  callbacks: {
    async signIn({ account, profile, user }) {
      if (account?.provider === "google") {
        if (!profile?.email || profile.email_verified !== true || !profile.sub) return false;
        return syncAccount({
          provider: "google",
          sub: profile.sub,
          email: profile.email,
          name: (profile.name as string | undefined) ?? null,
        });
      }
      if (account?.provider === "dev" && devLoginEnabled() && user?.email && user.id) {
        return syncAccount({ provider: "dev", sub: user.id, email: user.email, name: user.name ?? null });
      }
      return false;
    },
    async jwt({ token, account, profile, user }) {
      if (account?.provider === "google" && profile?.sub) {
        token.studioProvider = "google";
        token.studioSub = profile.sub;
        token.email = profile.email ?? token.email;
        token.name = (profile.name as string | undefined) ?? token.name;
      } else if (account?.provider === "dev" && user?.id) {
        token.studioProvider = "dev";
        token.studioSub = user.id;
      }
      return token;
    },
    async session({ session, token }) {
      if (session.user) {
        session.user.studioProvider = token.studioProvider as "google" | "dev" | undefined;
        session.user.studioSub = token.studioSub as string | undefined;
      }
      return session;
    },
  },
};

export const { handlers, auth, signIn, signOut } = NextAuth(authConfig);
