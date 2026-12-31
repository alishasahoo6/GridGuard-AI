import type { Metadata } from "next";
import "./globals.css";
import { AppShell } from "@/components/layout/AppShell";
import { ThemeProvider } from "@/components/layout/ThemeProvider";
import { OperatorAuthProvider } from "@/components/layout/OperatorAuthContext";

export const metadata: Metadata = {
  title: "GridGuard AI | Enterprise Grid Operations",
  description:
    "Intelligent Electricity Theft Detection and Smart Grid Anomaly Monitoring",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-[var(--bg-canvas)] text-[var(--text-primary)] antialiased">
        <ThemeProvider>
          <OperatorAuthProvider>
            <AppShell>{children}</AppShell>
          </OperatorAuthProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
