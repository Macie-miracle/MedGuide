import type { Metadata } from "next";
import { Noto_Sans, Noto_Sans_Khmer } from "next/font/google";
import { AppProviders } from "@/components/app-context";
import { Shell } from "@/components/shell";
import "./globals.css";

const noto = Noto_Sans({ variable: "--font-noto", subsets: ["latin"], display: "swap" });
const notoKhmer = Noto_Sans_Khmer({
  variable: "--font-noto-khmer",
  subsets: ["khmer"],
  display: "swap",
});

export const metadata: Metadata = {
  title: { default: "MediGuide", template: "%s · MediGuide" },
  description:
    "Medicine reference, treatment guidance and daily medicine news for Cambodia. Information, not medical advice.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${noto.variable} ${notoKhmer.variable}`}>
      <body>
        <AppProviders>
          <Shell>{children}</Shell>
        </AppProviders>
      </body>
    </html>
  );
}
