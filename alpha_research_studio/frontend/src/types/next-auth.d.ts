import "next-auth";
import "next-auth/jwt";

declare module "next-auth" {
  interface User {
    studioProvider?: "google" | "dev";
    studioSub?: string;
  }
  interface Session {
    user: {
      name?: string | null;
      email?: string | null;
      image?: string | null;
      studioProvider?: "google" | "dev";
      studioSub?: string;
    };
  }
}

declare module "next-auth/jwt" {
  interface JWT {
    studioProvider?: "google" | "dev";
    studioSub?: string;
  }
}
