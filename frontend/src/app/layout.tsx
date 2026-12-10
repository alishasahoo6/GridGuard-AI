import type { Metadata } from "next";
import "./globals.css";
import { AppShell } from "@/components/layout/AppShell";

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
      <body className="min-h-screen bg-[#0B0F17] text-[#F8FAFC] antialiased">
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
