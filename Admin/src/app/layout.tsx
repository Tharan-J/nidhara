import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Nidhara Admin Dashboard",
  description:
    "Internal operations, business overview, and agent workflow monitoring for Nidhara.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
