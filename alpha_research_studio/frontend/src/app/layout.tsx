import type { Metadata, Viewport } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";

import { auth } from "@/auth";
import { AppShell } from "@/components/shell/app-shell";

import "./globals.css";
import { Providers } from "./providers";

const sans = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });
const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-jetbrains", display: "swap" });

export const viewport: Viewport = { themeColor: "#121a2a", colorScheme: "dark" };

export const metadata: Metadata = {
  title: { default: "QuantCard Alpha Research Studio", template: "%s · QuantCard Studio" },
  description:
    "Write, simulate and compare crypto alpha expressions on QuantCard's Binance USDT-M perpetuals research dataset.",
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const session = await auth();
  const user = session?.user?.studioSub
    ? { name: session.user.name ?? null, email: session.user.email ?? null }
    : null;
  return (
    <html lang="en" className={`${sans.variable} ${mono.variable}`}>
      <body>
        <Providers>
          <AppShell user={user}>{children}</AppShell>
        </Providers>
      </body>
    </html>
  );
}
