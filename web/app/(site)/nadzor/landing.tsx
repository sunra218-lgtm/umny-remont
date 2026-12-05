"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { majorMoney, type Lang } from "@/lib/i18n";

type Country = {
  code: string;
  active: boolean;
  currency: string;
  vat_pct: string;
  duration_months: number;
  monthly_markup_pct: string;
  tariffs: {
    code: "control" | "project" | "start" | "standard" | "lux" | "builder";
    price_m2: string;
    min_price: string;
    visits: number;
    cameras: number;
    base_price: string;
    included_m2: string;
    monthly_price: string | null;
    enabled: boolean;
  }[];
  crm: Record<"crew" | "company" | "pro", string>;
  crm_trial_days: number;
};

const TEXT = {
  ru: {
    live: "Новая модель · Надзор + CRM",
    h1a: "Ремонт со своим подрядчиком.",
    h1b: "Под контролем эксперта.",
    sub: "Вы платите подрядчику напрямую — только за этапы, которые принял эксперт. Мы берём фиксированную плату за надзор и не трогаем деньги за работы.",
    start: "Начать",
    tariffsBtn: "Тарифы",
    howEyebrow: "Как это работает",
    howTitle: "Четыре шага",
    steps: [
      ["Выберите тариф", "Добавьте квартиру, укажите площадь и выберите тариф надзора. Оплатить можно сразу или помесячно."],
      ["Эксперт на замере", "Эксперт снимает размеры и проверяет смету подрядчика. Мира, наш ИИ-ассистент, сверяет позиции и цены."],
      ["Работы под контролем", "Бригада ведёт фотоотчёты в приложении, Мира проверяет их каждый день, на объекте работают камеры."],
      ["Платите за принятое", "Эксперт принимает этап — в кабинете загорается «можно платить». Не принят — «не платите»."],
    ],
    includedEyebrow: "Что входит",
    includedTitle: "Надзор, а не просто выезды",
    included: [
      ["Эксперт", "Замер, приёмка этапов и скрытых работ по техкартам, финальная приёмка."],
      ["Мира", "ИИ-ассистент проверяет фотоотчёты и сметы, эксперт разбирает отмеченные случаи."],
      ["Камеры", "Онлайн-съёмка объекта в тарифах «Стандарт» и «Люкс» — с вашего согласия."],
      ["Кабинет", "Этапы, фото, замечания и понятный сигнал: можно платить подрядчику или нет."],
    ],
    tariffsEyebrow: "Тарифы",
    tariffsTitle: "Тарифы, цены с НДС",
    names: { control: "Контроль", project: "Проект + Контроль", start: "Надзор Старт", standard: "Надзор Стандарт", lux: "Надзор Люкс", builder: "Свой объект" },
    perObject: "за ремонт",
    perMonthShort: "или в месяц",
    upTo: (m2: string, price: string) => `до ${m2} м², дальше ${price} за м²`,
    tariffText: {
      control: "Смета по ценам вашей бригады, материалы с артикулами, отчёты по этапам, акты и договор. Приёмщик — по желанию.",
      project: "Всё из «Контроля» плюс дизайн-проект с визуализациями и ведомостью материалов.",
      builder: "Строитель ведёт объект своего клиента.",
      start: "Замер, приёмка скрытых работ и финальная приёмка.",
      standard: "Замер, приёмка каждого этапа, камера на объекте.",
      lux: "Выезд раз в 1–1,5 недели, тепловизор и влагомер, две камеры.",
    },
    perM2: "за м²",
    min: "не меньше",
    visits: "выездов эксперта",
    monthly: (m: number, p: string) => `Можно платить помесячно: ${m} платежа, дороже на ${p}%.`,
    vat: (v: string) => `Цены с НДС ${v}%.`,
    soon: "Скоро: Казахстан, Узбекистан, ОАЭ.",
    crmEyebrow: "Подрядчикам",
    crmTitle: "CRM для бригад и компаний",
    crmLead: "Объекты, сметы, техкарты, команда, план дня и фотоотчёты в одном кабинете. Заказчик платит вам напрямую.",
    crmNames: { crew: "Бригада", company: "Компания", pro: "Про" },
    crmText: { crew: "До 3 объектов одновременно", company: "До 10 объектов, сметчики, шаблоны", pro: "Без ограничений, приоритетные заказы" },
    perMonth: "в месяц",
    trial: (d: number) => `Первые ${d} дней бесплатно.`,
    compareEyebrow: "Две модели",
    compareTitle: "Что выбрать",
    turnkey: "Под ключ с безопасной оплатой",
    turnkeyText: "Подрядчика подбираем мы, деньги на этап лежат в банке и уходят бригаде после вашей приёмки.",
    nadzor: "Надзор + CRM",
    nadzorText: "Подрядчик ваш, платите ему напрямую. Мы отвечаем за контроль: эксперт, Мира, камеры, кабинет.",
    offer: "Условия: оферта на надзор",
    crmOffer: "оферта на CRM",
    finalTitle: "Начните с замера",
    finalText: "Добавьте квартиру в кабинете и выберите модель «Надзор + CRM».",
  },
  en: {
    live: "New model · Supervision + CRM",
    h1a: "Renovate with your own contractor.",
    h1b: "Under an expert's control.",
    sub: "You pay the contractor directly — only for stages accepted by our expert. We charge a fixed supervision fee and never touch the money for the works.",
    start: "Get started",
    tariffsBtn: "Plans",
    howEyebrow: "How it works",
    howTitle: "Four steps",
    steps: [
      ["Choose a plan", "Add your apartment, enter the area and choose a supervision plan. Pay in full or monthly."],
      ["Expert measurement", "The expert measures the site and checks the contractor's estimate. Mira, our AI assistant, verifies items and prices."],
      ["Works under control", "The crew posts photo reports in the app, Mira reviews them daily, cameras run on site."],
      ["Pay for accepted work", "When the expert accepts a stage, your dashboard shows “OK to pay”. Not accepted — “don't pay”."],
    ],
    includedEyebrow: "Included",
    includedTitle: "Supervision, not just site visits",
    included: [
      ["Expert", "Measurement, acceptance of stages and hidden works by tech cards, final acceptance."],
      ["Mira AI", "Reviews photo reports and estimates; the expert handles flagged cases."],
      ["Cameras", "Live site recording on Standard and Lux plans — with your consent."],
      ["Dashboard", "Stages, photos, remarks and a clear signal: OK to pay the contractor or not."],
    ],
    tariffsEyebrow: "Plans",
    tariffsTitle: "Plans, VAT included",
    names: { control: "Control", project: "Design + Control", start: "Supervision Start", standard: "Supervision Standard", lux: "Supervision Lux", builder: "Own project" },
    perObject: "per renovation",
    perMonthShort: "or per month",
    upTo: (m2: string, price: string) => `up to ${m2} m², then ${price} per m²`,
    tariffText: {
      control: "Estimate at your crew's prices, materials with item codes, stage reports, acts and a contract. Inspector optional.",
      project: "Everything in Control plus a design project with visualisations and a materials list.",
      builder: "The builder runs their own client's project.",
      start: "Measurement, hidden-works inspection and final acceptance.",
      standard: "Measurement, acceptance of every stage, a camera on site.",
      lux: "A visit every 1–1.5 weeks, thermal imager and moisture meter, two cameras.",
    },
    perM2: "per m²",
    min: "minimum",
    visits: "expert visits",
    monthly: (m: number, p: string) => `Monthly payment available: ${m} payments, ${p}% more.`,
    vat: (v: string) => `Prices include VAT ${v}%.`,
    soon: "Coming soon: Kazakhstan, Uzbekistan, UAE.",
    crmEyebrow: "For contractors",
    crmTitle: "CRM for crews and companies",
    crmLead: "Projects, estimates, tech cards, team, daily plan and photo reports in one place. Clients pay you directly.",
    crmNames: { crew: "Crew", company: "Company", pro: "Pro" },
    crmText: { crew: "Up to 3 active projects", company: "Up to 10 projects, estimators, templates", pro: "Unlimited, priority leads" },
    perMonth: "per month",
    trial: (d: number) => `First ${d} days free.`,
    compareEyebrow: "Two models",
    compareTitle: "Which one to choose",
    turnkey: "Turnkey with safe payment",
    turnkeyText: "We match the contractor; money for each stage is held by the bank and released after you accept the work.",
    nadzor: "Supervision + CRM",
    nadzorText: "Your own contractor, paid directly by you. We handle control: expert, Mira AI, cameras, dashboard.",
    offer: "Terms: supervision offer",
    crmOffer: "CRM offer",
    finalTitle: "Start with a measurement",
    finalText: "Add your apartment in the dashboard and choose the Supervision + CRM model.",
  },
};

export function NadzorLanding({ lang }: { lang: Lang }) {
  const T = TEXT[lang];
  const [country, setCountry] = useState<Country | null>(null);
  useEffect(() => {
    fetch("/api/v1/nadzor/tariffs")
      .then((r) => (r.ok ? r.json() : null))
      .then((d: { countries: Country[]; default_country: string } | null) => {
        if (d) setCountry(d.countries.find((c) => c.code === d.default_country) ?? null);
      })
      .catch(() => setCountry(null));
  }, []);
  const q = lang === "en" ? "?lang=en" : "";
  const fmt = (v: string | number) => (country ? majorMoney(v, country.currency, lang) : "");

  return (
    <>
      <section className="hero">
        <div className="grid-bg" />
        <div className="wrap" style={{ position: "relative", maxWidth: 1000 }}>
          <p className="small" style={{ marginBottom: 12 }}>
            {lang === "en" ? <Link href="/nadzor">Русский</Link> : <b>Русский</b>} · {lang === "en" ? <b>English</b> : <Link href="/nadzor?lang=en">English</Link>}
          </p>
          <span className="live">
            <span className="dot" /> {T.live}
          </span>
          <h1>
            {T.h1a} <span className="gold">{T.h1b}</span>
          </h1>
          <p className="sub" style={{ maxWidth: 720 }}>
            {T.sub}
          </p>
          <div className="cta-row">
            <a href="/objects" className="btn btn-gold" data-cta="nadzor-hero-start">
              {T.start}
            </a>
            <a href="#tariffs" className="btn btn-ghost">
              {T.tariffsBtn}
            </a>
          </div>
        </div>
      </section>

      <section className="block light">
        <div className="wrap">
          <div className="head">
            <span className="eyebrow">{T.howEyebrow}</span>
            <h2>{T.howTitle}</h2>
          </div>
          <div className="flow">
            {T.steps.map(([title, text], i) => (
              <div key={title}>
                <b>{String(i + 1).padStart(2, "0")}</b>
                <h3>{title}</h3>
                <p>{text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="block">
        <div className="wrap">
          <div className="head">
            <span className="eyebrow">{T.includedEyebrow}</span>
            <h2>{T.includedTitle}</h2>
          </div>
          <div className="cards">
            {T.included.map(([title, text]) => (
              <div className="card" key={title}>
                <h3>{title}</h3>
                <p>{text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="block light" id="tariffs">
        <div className="wrap">
          <div className="head">
            <span className="eyebrow">{T.tariffsEyebrow}</span>
            <h2>{T.tariffsTitle}</h2>
          </div>
          {country && (
            <>
              <div className="cards">
                {country.tariffs
                  .filter((tr) => tr.enabled && tr.code !== "builder")
                  .map((tr) => (
                  <div className="card" key={tr.code}>
                    <h3>{T.names[tr.code]}</h3>
                    {Number(tr.base_price) > 0 ? (
                      <>
                        <p style={{ fontSize: 28, fontWeight: 700, margin: "8px 0" }}>
                          {fmt(tr.base_price)} <span className="small">{T.perObject}</span>
                        </p>
                        <p className="small">
                          {tr.monthly_price && `${T.perMonthShort} ${fmt(tr.monthly_price)}`}
                          {Number(tr.included_m2) > 0 && T.upTo(String(Number(tr.included_m2)), fmt(tr.price_m2))}
                        </p>
                      </>
                    ) : (
                      <>
                        <p style={{ fontSize: 28, fontWeight: 700, margin: "8px 0" }}>
                          {fmt(tr.price_m2)} <span className="small">{T.perM2}</span>
                        </p>
                        <p className="small">
                          {T.min} {fmt(tr.min_price)} · {tr.visits} {T.visits}
                        </p>
                      </>
                    )}
                    <p>{T.tariffText[tr.code]}</p>
                  </div>
                ))}
              </div>
              <p className="small" style={{ marginTop: 12 }}>
                {T.vat(String(Number(country.vat_pct)))} {T.monthly(country.duration_months, String(Number(country.monthly_markup_pct)))} {T.soon}
              </p>
            </>
          )}
        </div>
      </section>

      <section className="block">
        <div className="wrap">
          <div className="head">
            <span className="eyebrow">{T.crmEyebrow}</span>
            <h2>{T.crmTitle}</h2>
            <p className="lead">{T.crmLead}</p>
          </div>
          {country && (
            <>
              <div className="cards">
                {(["crew", "company", "pro"] as const).map((p) => (
                  <div className="card" key={p}>
                    <h3>{T.crmNames[p]}</h3>
                    <p style={{ fontSize: 24, fontWeight: 700, margin: "8px 0" }}>
                      {fmt(country.crm[p])} <span className="small">{T.perMonth}</span>
                    </p>
                    <p>{T.crmText[p]}</p>
                  </div>
                ))}
              </div>
              {country.crm_trial_days > 0 && <p className="small" style={{ marginTop: 12 }}>{T.trial(country.crm_trial_days)}</p>}
            </>
          )}
        </div>
      </section>

      <section className="block light">
        <div className="wrap">
          <div className="head">
            <span className="eyebrow">{T.compareEyebrow}</span>
            <h2>{T.compareTitle}</h2>
          </div>
          <div className="cards">
            <div className="card">
              <h3>{T.turnkey}</h3>
              <p>{T.turnkeyText}</p>
            </div>
            <div className="card">
              <h3>{T.nadzor}</h3>
              <p>{T.nadzorText}</p>
            </div>
          </div>
        </div>
      </section>

      <section className="block">
        <div className="wrap">
          <div className="head">
            <h2>{T.finalTitle}</h2>
            <p className="lead">{T.finalText}</p>
          </div>
          <div className="cta-row">
            <a href="/objects" className="btn btn-gold" data-cta="nadzor-final-start">
              {T.start}
            </a>
          </div>
          <p className="small" style={{ marginTop: 16 }}>
            <Link href={`/legal/nadzor-offer${q}`}>{T.offer}</Link> · <Link href={`/legal/crm-offer${q}`}>{T.crmOffer}</Link>
          </p>
        </div>
      </section>
    </>
  );
}
