import type { Metadata } from "next";

import { landingPath, landings } from "@/data/seo";

import { Crumbs, EnContact, JsonLd, LinkCards, abs, breadcrumbLd, organizationLd } from "../_ui/seo";

export const metadata: Metadata = {
  title: "Moonra — renovation from idea to completion, pay only for accepted work",
  description:
    "Turnkey renovation, design projects with estimates, expert inspection and supervision of your contractor. Staged payments only for accepted work.",
  alternates: { canonical: "/en", languages: { ru: "/uslugi", en: "/en", "x-default": "/uslugi" } },
  openGraph: { type: "website", locale: "en_US", url: "/en", siteName: "Moonra" },
};

export default function EnHome() {
  const list = landings.filter((l) => l.lang === "en");
  const crumbs = [{ name: "Home", path: "/en" }];
  return (
    <div lang="en">
      <JsonLd
        data={{
          "@context": "https://schema.org",
          "@graph": [
            organizationLd(),
            breadcrumbLd(crumbs),
            { "@type": "ItemList", itemListElement: list.map((l, i) => ({ "@type": "ListItem", position: i + 1, url: abs(landingPath(l)), name: l.short })) },
          ],
        }}
      />
      <section className="hero seo-hero">
        <div className="grid-bg" />
        <div className="wrap">
          <Crumbs items={crumbs} />
          <span className="eyebrow">Moonra</span>
          <h1>From idea to completion in one place</h1>
          <p className="sub">
            Turnkey renovation with a transparent estimate, contracts with both sides and payment only for work that has been done and accepted.
          </p>
        </div>
      </section>
      <section className="block light">
        <div className="wrap">
          <LinkCards items={list.map((l) => ({ href: landingPath(l), title: l.short, text: l.description }))} lang="en" />
        </div>
      </section>
      <section className="block" id="zayavka">
        <div className="wrap final">
          <div>
            <span className="eyebrow">Contact</span>
            <h2>Talk to us</h2>
            <p className="lead">Tell us your city, property size and what you need. We reply in English and Russian.</p>
          </div>
          <EnContact />
        </div>
      </section>
    </div>
  );
}
