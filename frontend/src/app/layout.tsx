import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "PTV Investing — Stock Charting",
  description: "Custom OHLC stock charting powered by Schwab data",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
