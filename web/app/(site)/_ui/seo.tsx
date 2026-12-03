// Общие блоки SEO-страниц: хлебные крошки, разметка schema.org, разделы текста, вопросы,
// перелинковка и заявка. Серверные компоненты: текст попадает в HTML сразу, без JavaScript.

import Link from "next/link";

import { site } from "@/data/site";
import {
  SITE_URL,
  articlePath,
  articles,
  formatDate,
  articlesFor,
  landingPath,
  landings,
  pick,
  type Article,
  type Faq,
  type Landing,
  type Lang,
  type Section,
} from "@/data/seo";

import { ClientMobileBar, ScrollButton } from "./client-parts";
import { Icon } from "./icons";
import { LeadForm } from "./lead-form";

const ICONS = ["wallet", "file", "swap", "shield", "camera", "handshake", "users", "truck"];

export const abs = (path: string) => `${SITE_URL}${path}`;

/** Разметка schema.org в формате JSON-LD. «<» экранируем, чтобы текст не закрыл тег script. */
export function JsonLd({ data }: { data: unknown }) {
  return <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(data).replace(/</g, "\\u003c") }} />;
}

export function organizationLd() {
  const c = site.contacts;
  return {
    "@type": "Organization",
    "@id": `${SITE_URL}/#org`,
    name: site.brand,
    url: SITE_URL,
    logo: abs("/icon.svg"),
    slogan: site.slogan,
    ...(c.email ? { email: c.email } : {}),
    ...(c.phone ? { telephone: c.phone.replace(/[^+\d]/g, "") } : {}),
    ...(site.company.name ? { legalName: site.company.name } : {}),
  };
}

export type Crumb = { name: string; path: string };

export function breadcrumbLd(items: Crumb[]) {
  return {
    "@type": "BreadcrumbList",
    itemListElement: items.map((c, i) => ({ "@type": "ListItem", position: i + 1, name: c.name, item: abs(c.path) })),
  };
}

export function faqLd(faq: Faq[]) {
  return {
    "@type": "FAQPage",
    mainEntity: faq.map((f) => ({ "@type": "Question", name: f.q, acceptedAnswer: { "@type": "Answer", text: f.a } })),
  };
}

export function Crumbs({ items }: { items: Crumb[] }) {
  return (
    <nav className="crumbs" aria-label="Хлебные крошки">
      {items.map((c, i) =>
        i < items.length - 1 ? (
          <span key={c.path}>
            <Link href={c.path}>{c.name}</Link>
            <span aria-hidden> / </span>
          </span>
        ) : (
          <span key={c.path} aria-current="page">
            {c.name}
          </span>
        ),
      )}
    </nav>
  );
}

export function Sections({ sections }: { sections: Section[] }) {
  return (
    <>
      {sections.map((s) => (
        <section className="prose-sec" key={s.h2}>
          <h2>{s.h2}</h2>
          {s.p?.map((t) => <p key={t}>{t}</p>)}
          {s.list && (
            <ul className="list">
              {s.list.map((t) => (
                <li key={t}>
                  <Icon name="check" />
                  {t}
                </li>
              ))}
            </ul>
          )}
          {s.steps && (
            <div className="steps prose-steps" role="list">
              {s.steps.map((st, i) => (
                <div className="step" role="listitem" key={st.t}>
                  <b>{String(i + 1).padStart(2, "0")}</b>
                  <h3>{st.t}</h3>
                  <p>{st.d}</p>
                </div>
              ))}
            </div>
          )}
          {s.after?.map((t) => <p key={t}>{t}</p>)}
        </section>
      ))}
    </>
  );
}

export function FaqList({ faq }: { faq: Faq[] }) {
  return (
    <div className="faq">
      {faq.map((f) => (
        <details key={f.q}>
          <summary>{f.q}</summary>
          <p>{f.a}</p>
        </details>
      ))}
    </div>
  );
}

export function LinkCards({ items, lang }: { items: { href: string; title: string; text: string }[]; lang: Lang }) {
  return (
    <div className="cards link-cards">
      {items.map((i) => (
        <Link className="card" href={i.href} key={i.href}>
          <h3>{i.title}</h3>
          <p>{i.text}</p>
          <span className="more">
            {lang === "en" ? "Read more" : "Подробнее"} <Icon name="arrow" size={16} />
          </span>
        </Link>
      ))}
    </div>
  );
}

const landingCard = (l: Landing) => ({ href: landingPath(l), title: l.short, text: l.description });
const articleCard = (a: Article) => ({ href: articlePath(a), title: a.h1, text: a.description });

/** Связь для англоязычных страниц: мессенджеры и почта (форма заявки принимает только российские номера). */
export function EnContact() {
  const c = site.contacts;
  return (
    <div className="panel en-contact">
      <ul className="list">
        {c.whatsapp && (
          <li>
            <Icon name="chat" />
            <a href={c.whatsapp} data-cta="en-whatsapp">
              WhatsApp
            </a>
          </li>
        )}
        {c.telegram && (
          <li>
            <Icon name="chat" />
            <a href={c.telegram} data-cta="en-telegram">
              Telegram
            </a>
          </li>
        )}
        {c.email && (
          <li>
            <Icon name="file" />
            <a href={`mailto:${c.email}`} data-cta="en-email">
              {c.email}
            </a>
          </li>
        )}
      </ul>
      <p className="note">We reply in English and Russian.</p>
    </div>
  );
}

/** Посадочная страница услуги. */
export function LandingView({ l }: { l: Landing }) {
  const en = l.lang === "en";
  const path = landingPath(l);
  const crumbs: Crumb[] = en
    ? [
        { name: "Home", path: "/en" },
        { name: l.short, path },
      ]
    : [
        { name: "Главная", path: "/" },
        { name: l.audience === "builder" ? "Бригадам" : "Услуги", path: l.audience === "builder" ? "/builders" : "/uslugi" },
        { name: l.short, path },
      ];
  const related = pick(
    landings.filter((x) => x.lang === l.lang),
    l.related,
  );
  const arts = articlesFor(l);
  const ld = {
    "@context": "https://schema.org",
    "@graph": [
      organizationLd(),
      {
        "@type": "Service",
        name: l.h1,
        serviceType: l.serviceType,
        description: l.description,
        url: abs(path),
        inLanguage: l.lang,
        provider: { "@id": `${SITE_URL}/#org` },
        ...(l.lang === "ru" && l.slug !== "tehnadzor-za-remontom" ? { areaServed: site.region } : {}),
      },
      breadcrumbLd(crumbs),
      faqLd(l.faq),
    ],
  };

  return (
    <div lang={l.lang}>
      <JsonLd data={ld} />
      <section className="hero seo-hero">
        <div className="grid-bg" />
        <div className="wrap">
          <Crumbs items={crumbs} />
          <span className="eyebrow">{l.eyebrow}</span>
          <h1>{l.h1}</h1>
          <p className="sub">{l.lead}</p>
          <div className="cta-row">
            <ScrollButton to="zayavka" className="btn btn-gold" cta={`seo-hero-${l.slug}`}>
              {l.cta.button}
            </ScrollButton>
            {l.extra && (
              <Link href={l.extra.href} className="btn btn-ghost" data-cta={`seo-extra-${l.slug}`}>
                {l.extra.label}
              </Link>
            )}
          </div>
          <div className="hero-facts">
            {l.facts.map((f) => (
              <div key={f.b}>
                <b>{f.b}</b>
                <span>{f.s}</span>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="block light">
        <div className="wrap">
          <div className="cards">
            {l.benefits.map((b, i) => (
              <div className="card" key={b.title}>
                <span className="icon">
                  <Icon name={ICONS[i % ICONS.length]} />
                </span>
                <h3>{b.title}</h3>
                <p>{b.text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="block">
        <div className="wrap prose">
          <Sections sections={l.sections} />
        </div>
      </section>

      <section className="block light">
        <div className="wrap split" style={{ alignItems: "start" }}>
          <div>
            <span className="eyebrow">{en ? "FAQ" : "Вопросы"}</span>
            <h2>{en ? "Frequently asked questions" : "Частые вопросы"}</h2>
          </div>
          <FaqList faq={l.faq} />
        </div>
      </section>

      {(arts.length > 0 || related.length > 0) && (
        <section className="block">
          <div className="wrap">
            {arts.length > 0 && (
              <>
                <div className="head">
                  <span className="eyebrow">Статьи</span>
                  <h2>Полезно прочитать</h2>
                </div>
                <LinkCards items={arts.map(articleCard)} lang={l.lang} />
              </>
            )}
            {related.length > 0 && (
              <>
                <div className="head" style={{ marginTop: arts.length ? 64 : 0 }}>
                  <span className="eyebrow">{en ? "Services" : "Ещё услуги"}</span>
                  <h2>{en ? "Related services" : "Смотрите также"}</h2>
                </div>
                <LinkCards items={related.map(landingCard)} lang={l.lang} />
              </>
            )}
          </div>
        </section>
      )}

      <section className="block light" id="zayavka">
        <div className="wrap final">
          <div>
            <span className="eyebrow">{en ? "Contact" : "Заявка"}</span>
            <h2>{l.cta.title}</h2>
            <p className="lead">{l.cta.text}</p>
          </div>
          <div>{en ? <EnContact /> : <LeadForm audience={l.audience} submitLabel={l.cta.button} />}</div>
        </div>
      </section>

      {!en && <ClientMobileBar primary={l.cta.button} primaryTo="zayavka" />}
    </div>
  );
}

/** Статья блога. */
export function ArticleView({ a }: { a: Article }) {
  const path = articlePath(a);
  const crumbs: Crumb[] = [
    { name: "Главная", path: "/" },
    { name: "Статьи", path: "/blog" },
    { name: a.h1, path },
  ];
  const service = landings.find((l) => l.lang === a.lang && l.slug === a.service);
  const related = pick(articles, a.related);
  const ld = {
    "@context": "https://schema.org",
    "@graph": [
      organizationLd(),
      {
        "@type": "Article",
        headline: a.h1,
        description: a.description,
        datePublished: a.date,
        dateModified: a.updated ?? a.date,
        inLanguage: a.lang,
        keywords: a.keywords.join(", "),
        mainEntityOfPage: abs(path),
        author: { "@id": `${SITE_URL}/#org` },
        publisher: { "@id": `${SITE_URL}/#org` },
      },
      breadcrumbLd(crumbs),
      ...(a.faq.length ? [faqLd(a.faq)] : []),
    ],
  };

  return (
    <article lang={a.lang}>
      <JsonLd data={ld} />
      <section className="block legal article">
        <div className="wrap">
          <Crumbs items={crumbs} />
          <span className="eyebrow">{a.audience === "builder" ? "Бригадам" : "Заказчикам"}</span>
          <h1>{a.h1}</h1>
          <p className="muted">
            <time dateTime={a.date}>{formatDate(a.updated ?? a.date)}</time> · {a.minutes} мин чтения
          </p>
          <p className="lead">{a.lead}</p>
          <nav className="toc" aria-label="Содержание">
            <b>Содержание</b>
            <ol>
              {a.sections.map((s, i) => (
                <li key={s.h2}>
                  <a href={`#s${i + 1}`}>{s.h2}</a>
                </li>
              ))}
            </ol>
          </nav>
          <div className="prose">
            {a.sections.map((s, i) => (
              <div id={`s${i + 1}`} key={s.h2}>
                <Sections sections={[s]} />
              </div>
            ))}
          </div>

          {service && (
            <aside className="panel article-cta">
              <span className="eyebrow">{service.eyebrow}</span>
              <h2>{service.h1}</h2>
              <p>{service.description}</p>
              <div className="cta-row">
                <Link href={landingPath(service)} className="btn btn-gold" data-cta={`blog-service-${a.slug}`}>
                  {service.cta.button}
                </Link>
                <a href="#zayavka" className="btn btn-ghost" data-cta={`blog-lead-${a.slug}`}>
                  Оставить заявку
                </a>
              </div>
            </aside>
          )}

          {a.faq.length > 0 && (
            <>
              <h2>Вопросы и ответы</h2>
              <FaqList faq={a.faq} />
            </>
          )}
        </div>
      </section>

      {related.length > 0 && (
        <section className="block light">
          <div className="wrap">
            <div className="head">
              <span className="eyebrow">Статьи</span>
              <h2>Читайте также</h2>
            </div>
            <LinkCards items={related.map(articleCard)} lang={a.lang} />
          </div>
        </section>
      )}

      <section className="block" id="zayavka">
        <div className="wrap final">
          <div>
            <span className="eyebrow">Заявка</span>
            <h2>{service?.cta.title ?? "Оставьте заявку"}</h2>
            <p className="lead">{service?.cta.text ?? "Оставьте телефон: менеджер перезвонит и ответит на вопросы."}</p>
          </div>
          <div>
            <LeadForm audience={a.audience} submitLabel={service?.cta.button ?? "Отправить заявку"} />
          </div>
        </div>
      </section>
    </article>
  );
}
