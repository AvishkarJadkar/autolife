import type { Metadata, Viewport } from "next";
import { Geist_Mono, Geologica } from "next/font/google";
import { Providers } from "@/components/providers";
import "./globals.css";

const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });
// Hallmark "Vantage": Geologica for everything, with the sharpened-corner axis for headings.
const geologica = Geologica({ variable: "--font-geologica", subsets: ["latin"], axes: ["SHRP"] });

export const metadata: Metadata = {
  title: { default: "Autolife", template: "%s · Autolife" },
  description: "Your personal AI chief of staff.",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f3f0ea" },
    { media: "(prefers-color-scheme: dark)", color: "#0a0f13" },
  ],
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={`${geologica.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
