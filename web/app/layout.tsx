import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";

import { DEFAULT_BRAND } from "@/data/brands";
import { AuthProvider } from "@/lib/auth";
import { BrandSync, brandBootScript } from "@/lib/brand";

import { MiraHelper } from "./mira-helper";
import { RefCapture } from "./ref-capture";

// Шрифты всех пяти фирменных стилей лежат на нашем сервере; браузер скачивает только шрифт включённого стиля.
import "@fontsource/commissioner/200.css";
import "@fontsource/commissioner/300.css";
import "@fontsource/commissioner/400.css";
import "@fontsource/commissioner/600.css";
import "@fontsource/rubik/400.css";
import "@fontsource/rubik/500.css";
import "@fontsource/rubik/600.css";
import "@fontsource/unbounded/300.css";
import "@fontsource/unbounded/400.css";
import "@fontsource/manrope/400.css";
import "@fontsource/manrope/600.css";
import "@fontsource/manrope/700.css";
import "@fontsource/golos-text/400.css";
import "@fontsource/golos-text/600.css";
import "@fontsource/jetbrains-mono/400.css";
import "@fontsource/jetbrains-mono/600.css";

import "./globals.css";
import "./brands.css";

export const metadata: Metadata = {
  // Основной адрес сайта: от него строятся canonical, hreflang и картинки соцсетей.
  metadataBase: new URL(process.env.SITE_URL ?? "https://moonra.pro"),
  title: "Умный ремонт",
  description: "Ремонт квартиры под контролем: смета, фотоотчёты, оплата по этапам",
  icons: { icon: { url: `/brand/${DEFAULT_BRAND}/app-icon.svg`, type: "image/svg+xml" } },
};

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="ru" data-brand={DEFAULT_BRAND} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: brandBootScript }} />
      </head>
      <body>
        <AuthProvider>
          {children}
          <MiraHelper />
        </AuthProvider>
        <BrandSync />
        <RefCapture />
      </body>
    </html>
  );
}
