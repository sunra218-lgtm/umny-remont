import type { MetadataRoute } from "next";

import { SITE_URL, articlePath, articles, landingPath, landings, langAlternates } from "@/data/seo";

// Карта сайта для поисковиков: публичные страницы, посадочные услуг, статьи.
// Кабинеты, вход и админка сюда не попадают.
export default function sitemap(): MetadataRoute.Sitemap {
  const url = (p: string) => `${SITE_URL}${p}`;
  const latest = articles.reduce((m, a) => ((a.updated ?? a.date) > m ? (a.updated ?? a.date) : m), "2026-12-03");
  const pages: MetadataRoute.Sitemap = [
    { url: url("/"), changeFrequency: "weekly", priority: 1 },
    { url: url("/servis"), changeFrequency: "monthly", priority: 0.9, alternates: { languages: { ru: url("/servis"), en: url("/servis?lang=en") } } },
    { url: url("/nadzor"), changeFrequency: "monthly", priority: 0.9, alternates: { languages: { ru: url("/nadzor"), en: url("/nadzor?lang=en") } } },
    { url: url("/uslugi"), changeFrequency: "weekly", priority: 0.9 },
    { url: url("/builders"), changeFrequency: "monthly", priority: 0.8 },
    { url: url("/partners"), changeFrequency: "monthly", priority: 0.6 },
    { url: url("/investors"), changeFrequency: "monthly", priority: 0.4 },
    { url: url("/blog"), lastModified: latest, changeFrequency: "weekly", priority: 0.8 },
    { url: url("/en"), changeFrequency: "monthly", priority: 0.6 },
    { url: url("/legal/personal-data"), changeFrequency: "yearly", priority: 0.2 },
    { url: url("/legal/consent"), changeFrequency: "yearly", priority: 0.2 },
    { url: url("/legal/account-consent"), changeFrequency: "yearly", priority: 0.2 },
    { url: url("/legal/marketing-consent"), changeFrequency: "yearly", priority: 0.2 },
    { url: url("/legal/terms"), changeFrequency: "yearly", priority: 0.2 },
    { url: url("/legal/partner-offer"), changeFrequency: "yearly", priority: 0.2 },
  ];
  for (const l of landings) {
    const alt = langAlternates(l);
    pages.push({
      url: url(landingPath(l)),
      changeFrequency: "monthly",
      priority: l.lang === "ru" ? 0.9 : 0.6,
      ...(alt ? { alternates: { languages: Object.fromEntries(Object.entries(alt).map(([k, v]) => [k, url(v)])) } } : {}),
    });
  }
  for (const a of articles) {
    pages.push({ url: url(articlePath(a)), lastModified: a.updated ?? a.date, changeFrequency: "monthly", priority: 0.7 });
  }
  return pages;
}
