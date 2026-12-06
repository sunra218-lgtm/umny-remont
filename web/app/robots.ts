import type { MetadataRoute } from "next";

import { SITE_URL } from "@/data/seo";

// Поисковикам открыт публичный сайт; кабинеты, вход, админка и API закрыты от индексации.
export default function robots(): MetadataRoute.Robots {
  return {
    rules: [
      {
        userAgent: "*",
        allow: "/",
        disallow: [
          "/api/",
          "/admin",
          "/login",
          "/objects",
          "/cabinet",
          "/partner$",
          "/r/",
          "/l/",
          "/lite",
          "/pay",
          "/camera",
          "/cameras",
          "/contractors",
          "/designer",
          "/designers",
          "/estimates",
          "/inspections",
          "/lux",
          "/market",
          "/procurement",
          "/stages",
          "/techcards",
          "/presentation",
        ],
      },
    ],
    sitemap: `${SITE_URL}/sitemap.xml`,
    host: SITE_URL,
  };
}
