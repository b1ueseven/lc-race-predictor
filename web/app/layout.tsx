import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Race Predictor for Coaches",
  description: "Predictions and improvement opportunities for your team",
  robots: { index: false, follow: false },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
