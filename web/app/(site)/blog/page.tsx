import type { Metadata } from "next";

import { site } from "@/data/site";
import { SITE_URL, articlePath, articles, formatDate } from "@/data/seo";

import { Crumbs, JsonLd, LinkCards, abs, breadcrumbLd, organizationLd } from "../_ui/seo";

export const metadata: Metadata = {
  title: `Статьи о ремонте квартиры: смета, приёмка, технадзор — ${site.brand}`,
  description:
    "Статьи о ремонте квартиры: сколько стоит ремонт под ключ, как проверить смету, как принять работу у бригады, технадзор по этапам. Для заказчиков и бригад.",
  alternates: { canonical: "/blog" },
};

export default function BlogPage() {
  const sorted = [...articles].sort((a, b) => (b.updated ?? b.date).localeCompare(a.updated ?? a.date));
  const crumbs = [
    { name: "Главная", path: "/" },
    { name: "Статьи", path: "/blog" },
  ];
  const card = (a: (typeof articles)[number]) => ({ href: articlePath(a), title: a.h1, text: `${formatDate(a.date)} · ${a.description}` });
  return (
    <>
      <JsonLd
        data={{
          "@context": "https://schema.org",
          "@graph": [
            organizationLd(),
            breadcrumbLd(crumbs),
            {
              "@type": "Blog",
              name: `Статьи — ${site.brand}`,
              url: abs("/blog"),
              publisher: { "@id": `${SITE_URL}/#org` },
              blogPost: sorted.map((a) => ({ "@type": "BlogPosting", headline: a.h1, url: abs(articlePath(a)), datePublished: a.date })),
            },
          ],
        }}
      />
      <section className="hero seo-hero">
        <div className="grid-bg" />
        <div className="wrap">
          <Crumbs items={crumbs} />
          <span className="eyebrow">Статьи</span>
          <h1>Ремонт без сюрпризов: разбираем по шагам</h1>
          <p className="sub">Сколько стоит ремонт, как проверить смету и принять работу, как платить только за принятые этапы.</p>
        </div>
      </section>
      <section className="block light">
        <div className="wrap">
          <div className="head">
            <span className="eyebrow">Заказчикам</span>
            <h2>Для тех, кто делает ремонт</h2>
          </div>
          <LinkCards items={sorted.filter((a) => a.audience === "client").map(card)} lang="ru" />
          <div className="head" style={{ marginTop: 64 }}>
            <span className="eyebrow">Бригадам</span>
            <h2>Для бригад и мастеров</h2>
          </div>
          <LinkCards items={sorted.filter((a) => a.audience === "builder").map(card)} lang="ru" />
        </div>
      </section>
    </>
  );
}
