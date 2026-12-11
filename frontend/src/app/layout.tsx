import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: "Opentrade Quant Terminal",
  description:
    "Deterministic multi-market backtesting with 4M-context SubQ Savant forensics",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="antialiased">{children}</body>
    </html>
  );
}
