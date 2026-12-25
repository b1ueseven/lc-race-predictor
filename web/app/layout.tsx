import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono, Mona_Sans } from "next/font/google";
import { APP_NAME } from "@/components/Brand";
import { THEME_SCRIPT } from "@/lib/theme";
import "./globals.css";

// Athlete reports only (.report), so a sheet a family already has still looks and prints the same.
const sans = Geist({ subsets: ["latin"], variable: "--font-sans", display: "swap", preload: false });
// Everything in the app: the typeface the Gressen lettering is drawn from.
const display = Mona_Sans({ subsets: ["latin"], axes: ["wdth"], variable: "--font-display", display: "swap" });
const mono = Geist_Mono({ subsets: ["latin"], variable: "--font-mono", display: "swap" });

export const metadata: Metadata = {
  title: APP_NAME,
  description: `See what your athletes are capable of becoming. ${APP_NAME} turns race results and sprint workouts into predicted times.`,
  robots: { index: false, follow: false },
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#0f1213" },
    { media: "(prefers-color-scheme: dark)", color: "#0a0c0d" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // The theme script sets data-theme and --accent before paint, so React's
    // first render sees different attributes than the server sent.
    <html lang="en" className={`${sans.variable} ${display.variable} ${mono.variable}`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body>{children}</body>
    </html>
  );
}
