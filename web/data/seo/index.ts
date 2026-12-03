// SEO-раздел сайта: посадочные страницы услуг (/uslugi/…, /en/…) и блог (/blog/…).

import { articlesRu } from "./articles-ru";
import { landingsEn } from "./landings-en";
import { landingsRu } from "./landings-ru";
import type { Article, Landing, Lang } from "./types";

export type { Article, Faq, Landing, Lang, Section } from "./types";

/** Основной адрес сайта для canonical, sitemap и schema.org. */
export const SITE_URL = (process.env.SITE_URL ?? "https://moonra.pro").replace(/\/$/, "");

export const landings: Landing[] = [...landingsRu, ...landingsEn];
export const articles: Article[] = articlesRu;

export const landingPath = (l: Pick<Landing, "lang" | "slug">) => (l.lang === "en" ? `/en/${l.slug}` : `/uslugi/${l.slug}`);
export const articlePath = (a: Pick<Article, "slug">) => `/blog/${a.slug}`;

export function getLanding(lang: Lang, slug: string): Landing | undefined {
  return landings.find((l) => l.lang === lang && l.slug === slug);
}

export function getArticle(slug: string): Article | undefined {
  return articles.find((a) => a.slug === slug);
}

/** Версия посадочной на другом языке — для hreflang. */
export function altLanding(l: Landing): Landing | undefined {
  if (!l.alt) return undefined;
  return landings.find((x) => x.lang !== l.lang && x.slug === l.alt);
}

export function langAlternates(l: Landing): Record<string, string> | undefined {
  const other = altLanding(l);
  if (!other) return undefined;
  const ru = l.lang === "ru" ? l : other;
  const en = l.lang === "en" ? l : other;
  return { ru: landingPath(ru), en: landingPath(en), "x-default": landingPath(ru) };
}

export const pick = <T extends { slug: string }>(list: T[], slugs: string[]) =>
  slugs.map((s) => list.find((x) => x.slug === s)).filter((x): x is T => Boolean(x));

/** Статьи, которые ведут на эту посадочную, плюс указанные вручную. */
export function articlesFor(l: Landing): Article[] {
  const out = pick(articles, l.articles);
  for (const a of articles) if (a.service === l.slug && !out.includes(a)) out.push(a);
  return out;
}

export function formatDate(iso: string, lang: Lang = "ru") {
  return new Date(`${iso}T12:00:00Z`).toLocaleDateString(lang === "en" ? "en-GB" : "ru-RU", { day: "numeric", month: "long", year: "numeric" });
}
