import type { Metadata } from "next";

import { site } from "@/data/site";
import { articlePath, articles, landingPath, landings } from "@/data/seo";

import { Crumbs, JsonLd, LinkCards, abs, breadcrumbLd, organizationLd } from "../_ui/seo";

export const metadata: Metadata = {
  title: `Услуги: ремонт под ключ, дизайн-проект, приёмка, технадзор — ${site.brand}`,
  description:
    "Ремонт квартиры под ключ, дизайн-проект со сметой, приёмка этапов экспертом, технадзор за подрядчиком и составление сметы. Оплата только за принятые работы.",
  alternates: { canonical: "/uslugi", languages: { ru: "/uslugi", en: "/en", "x-default": "/uslugi" } },
};

export default function UslugiPage() {
  const client = landings.filter((l) => l.lang === "ru" && l.audience === "client");
  const builder = landings.filter((l) => l.lang === "ru" && l.audience === "builder");
  const crumbs = [
    { name: "Главная", path: "/" },
    { name: "Услуги", path: "/uslugi" },
  ];
  const card = (l: (typeof landings)[number]) => ({ href: landingPath(l), title: l.short, text: l.description });
  return (
    <>
      <JsonLd
        data={{
          "@context": "https://schema.org",
          "@graph": [
            organizationLd(),
            breadcrumbLd(crumbs),
            {
              "@type": "ItemList",
              itemListElement: [...client, ...builder].map((l, i) => ({ "@type": "ListItem", position: i + 1, url: abs(landingPath(l)), name: l.short })),
            },
          ],
        }}
      />
      <section className="hero seo-hero">
        <div className="grid-bg" />
        <div className="wrap">
          <Crumbs items={crumbs} />
          <span className="eyebrow">Услуги</span>
          <h1>{site.slogan}</h1>
          <p className="sub">
            Ремонт под ключ с прозрачной сметой, договорами с обеими сторонами и оплатой только за выполненные и принятые работы.
          </p>
        </div>
      </section>
      <section className="block light">
        <div className="wrap">
          <div className="head">
            <span className="eyebrow">Заказчикам</span>
            <h2>Ремонт, проект и контроль</h2>
          </div>
          <LinkCards items={client.map(card)} lang="ru" />
          <div className="head" style={{ marginTop: 64 }}>
            <span className="eyebrow">Бригадам и мастерам</span>
            <h2>Заказы и работа</h2>
          </div>
          <LinkCards items={builder.map(card)} lang="ru" />
        </div>
      </section>
      <section className="block">
        <div className="wrap">
          <div className="head">
            <span className="eyebrow">Статьи</span>
            <h2>Разбираемся в ремонте</h2>
          </div>
          <LinkCards items={articles.slice(0, 6).map((a) => ({ href: articlePath(a), title: a.h1, text: a.description }))} lang="ru" />
        </div>
      </section>
    </>
  );
}
