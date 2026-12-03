// Типы SEO-страниц: посадочные страницы услуг и статьи блога.
// Тексты лежат в соседних файлах, страницы только раскладывают их по шаблону.

export type Lang = "ru" | "en";

/** Раздел текста: заголовок второго уровня, абзацы, список, шаги. */
export type Section = {
  h2: string;
  p?: string[];
  list?: string[];
  steps?: { t: string; d: string }[];
  after?: string[];
};

export type Faq = { q: string; a: string };

/** Посадочная страница под группу запросов. */
export type Landing = {
  slug: string;
  lang: Lang;
  audience: "client" | "builder";
  /** <title> — до ~60 знаков, главный запрос в начале. */
  title: string;
  /** meta description — до ~160 знаков. */
  description: string;
  eyebrow: string;
  h1: string;
  lead: string;
  /** Семантика: первый — главный запрос, дальше — дополнительные формулировки. */
  keywords: string[];
  facts: { b: string; s: string }[];
  benefits: { title: string; text: string }[];
  sections: Section[];
  faq: Faq[];
  cta: { title: string; text: string; button: string };
  /** Короткое название для меню, хлебных крошек и перелинковки. */
  short: string;
  /** Название услуги для schema.org/Service. */
  serviceType: string;
  /** Дополнительная кнопка на первом экране, например на страницу надзора. */
  extra?: { href: string; label: string };
  related: string[];
  articles: string[];
  /** slug той же страницы на другом языке (hreflang). */
  alt?: string;
};

/** Статья блога. */
export type Article = {
  slug: string;
  lang: Lang;
  audience: "client" | "builder";
  title: string;
  description: string;
  h1: string;
  lead: string;
  /** ISO-дата публикации и обновления. */
  date: string;
  updated?: string;
  minutes: number;
  keywords: string[];
  /** slug посадочной страницы, на которую ведёт статья. */
  service: string;
  sections: Section[];
  faq: Faq[];
  related: string[];
};
