"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { majorMoney, type Lang } from "@/lib/i18n";

import { useServisPage } from "../_ui/servis-link";

/**
 * Публичная страница модели «сервис без взаиморасчётов» (файл 09 в umny-remont-2.3):
 * заказчик платит строителю напрямую, мы продаём сервис. Цены не зашиты в страницу —
 * берутся из админки «Надзор и CRM» (GET /nadzor/tariffs), выключенные тарифы скрыты.
 */

type ServiceCode = "control" | "project" | "builder";

type Tariff = {
  code: string;
  price_m2: string;
  base_price: string;
  included_m2: string;
  monthly_price: string | null;
  enabled: boolean;
};

type Country = {
  code: string;
  currency: string;
  vat_pct: string;
  tariffs: Tariff[];
  crm: Record<"crew" | "company" | "pro", string>;
  crm_trial_days: number;
  inspector: {
    one: string;
    final: string;
    pack3: string;
    all: string;
    all_visits: number;
  } | null;
};

const TEXT = {
  ru: {
    off: "Раздел обновляется",
    offText: "Страница с тарифами сервиса скоро снова будет здесь.",
    home: "На главную",
    live: "Сервис без взаиморасчётов",
    h1a: "Платите строителю напрямую.",
    h1b: "Мы ведём ремонт как сервис.",
    sub: "Мы не держим и не замораживаем ваши деньги. Договор и оплата работ — между вами и строителем. Нам вы платите только за сервис: дизайн-проект, смету, подбор материалов, контроль этапов и приёмщика, если он нужен.",
    start: "Начать",
    tariffsBtn: "Тарифы",
    diffEyebrow: "Что это значит",
    diffTitle: "Деньги у вас, порядок — у нас",
    diff: [
      ["Деньги не замораживаются", "Ничего не резервируем и не держим у себя. Вы платите строителю сами, когда приняли этап."],
      ["Прямой договор", "Договор подряда — между вами и строителем. Мы готовим договор, отчёты и акты этапов в кабинете."],
      ["Фиксированная цена сервиса", "Наша плата — цена тарифа, а не процент от сметы. Сколько стоит ремонт, на неё не влияет."],
      ["Приёмщик по желанию", "Этап можно принять самому по фотоотчёту или заказать выезд нашего приёмщика."],
    ],
    whatEyebrow: "Что делает сервис",
    whatTitle: "Всё, кроме самих работ и расчётов за них",
    what: [
      ["Дизайн-проект", "Визуализации комнат и ведомость материалов — в тарифе «Проект + Контроль»."],
      ["Смета", "По ценам вашей бригады, по этапам, с понятными строками."],
      ["Материалы", "Позиции с артикулами и ссылками на магазины. Можно купить самому и отметить покупку по чеку."],
      ["Контроль", "Отчёты по этапам, замечания и акты в одном кабинете у вас и у строителя."],
      ["Приёмщик", "Эксперт выезжает на объект и принимает этап или весь ремонт. Платите только за заказанные выезды."],
    ],
    howEyebrow: "Как это работает",
    howTitle: "Четыре шага",
    steps: [
      ["Добавьте квартиру", "Укажите площадь и выберите тариф. Строителя можно пригласить в кабинет сразу."],
      ["Проект и смета", "Получаете смету по ценам строителя и список материалов, а в «Проект + Контроль» — ещё и дизайн-проект."],
      ["Работы по этапам", "Строитель отчитывается по каждому этапу фото в кабинете."],
      ["Приняли — заплатили", "Принимаете этап сами или с приёмщиком и платите строителю напрямую, по вашему договору."],
    ],
    tariffsEyebrow: "Тарифы",
    tariffsTitle: "Тарифы сервиса",
    names: {
      control: "Контроль",
      project: "Проект + Контроль",
      builder: "Свой объект",
    } as Record<ServiceCode, string>,
    tariffText: {
      control: "Смета по ценам вашей бригады, материалы с артикулами, отчёты по этапам, договор и акты. Приёмщик — по желанию.",
      project: "Всё из «Контроля» плюс дизайн-проект с визуализациями и ведомостью материалов.",
      builder: "Строитель ведёт в системе объект своего клиента: смета, материалы, отчёты, акты.",
    } as Record<ServiceCode, string>,
    perObject: "за весь ремонт",
    orMonthly: (p: string) => `или ${p} в месяц`,
    upTo: (m2: string, price: string) => `до ${m2} м², дальше ${price} за м²`,
    inspEyebrow: "Приёмщик",
    inspTitle: "Выезды эксперта — только когда нужны",
    insp: {
      one: "Приёмка этапа",
      final: "Финальная приёмка",
      pack3: "Три приёмки",
      all: "Каждый этап",
    },
    inspText: {
      one: "Один выезд: проверка этапа по техкарте, замечания и акт.",
      final: "Приёмка готового ремонта перед последней оплатой строителю.",
      pack3: "Три выезда в ключевые моменты ремонта.",
      all: (n: number) => `Пакет на весь ремонт: до ${n} выездов.`,
    },
    builderEyebrow: "Строителям",
    builderTitle: "Работайте с клиентом напрямую",
    builderLead:
      "На объекте заказчика, который выбрал наш сервис, строитель работает в системе бесплатно. Деньги за работы получает от заказчика сам, без нас.",
    crm: "CRM для бригады",
    crmFrom: (p: string) => `от ${p} в месяц`,
    trial: (d: number) => `первые ${d} дней бесплатно`,
    builderMore: "Подробнее для строителей",
    vat: (v: string) => `Цены с НДС ${v}%. Точную цену для вашей площади кабинет покажет до оплаты.`,
    faqTitle: "Частые вопросы",
    faq: [
      [
        "Вы держите мои деньги?",
        "Нет. В этой модели деньги за работы идут от вас строителю напрямую. Нам вы платите только за выбранный тариф и выезды приёмщика.",
      ],
      [
        "Кто отвечает за работы?",
        "Строитель — по договору с вами. Сервис помогает договориться о смете, видеть ход работ и принимать этапы, а приёмщик проверяет качество на месте.",
      ],
      ["Можно со своим строителем?", "Да. Пригласите его в кабинет объекта: для него работа на вашем объекте бесплатна."],
      ["Есть ли модель, где оплата идёт через банк?", "Да, ремонт под ключ с оплатой этапов через банк описан на главной странице."],
    ],
    finalTitle: "Начните с квартиры",
    finalText: "Добавьте квартиру в кабинете, выберите тариф и пригласите строителя.",
    offer: "Условия: оферта",
    other: "Ремонт под ключ с оплатой через банк",
  },
  en: {
    off: "Page is being updated",
    offText: "The service plans page will be back here soon.",
    home: "Home",
    live: "Service without handling your money",
    h1a: "Pay your builder directly.",
    h1b: "We run the renovation as a service.",
    sub: "We never hold or freeze your money. The works contract and payments are between you and your builder. You pay us only for the service: design project, estimate, materials, stage control and an inspector when you need one.",
    start: "Get started",
    tariffsBtn: "Plans",
    diffEyebrow: "What it means",
    diffTitle: "Your money stays with you",
    diff: [
      ["No money frozen", "We don't reserve or hold anything. You pay the builder yourself once a stage is accepted."],
      [
        "Direct contract",
        "The works contract is between you and the builder. We prepare the contract, reports and stage acts in the dashboard.",
      ],
      ["Fixed service price", "Our fee is the plan price, not a percentage of the estimate."],
      ["Inspector on demand", "Accept a stage yourself from the photo report or book our inspector's visit."],
    ],
    whatEyebrow: "What the service does",
    whatTitle: "Everything except the works and paying for them",
    what: [
      ["Design project", "Room visualisations and a materials list — in the Design + Control plan."],
      ["Estimate", "At your crew's prices, by stage, with clear lines."],
      ["Materials", "Items with product codes and store links. Buy yourself and log the purchase with a receipt."],
      ["Control", "Stage reports, remarks and acts in one dashboard for you and the builder."],
      ["Inspector", "An expert visits the site and accepts a stage or the whole renovation. Pay only for visits you book."],
    ],
    howEyebrow: "How it works",
    howTitle: "Four steps",
    steps: [
      ["Add your apartment", "Enter the area and choose a plan. Invite your builder to the dashboard right away."],
      ["Design and estimate", "Get an estimate at the builder's prices and a materials list; Design + Control adds a design project."],
      ["Works by stage", "The builder reports every stage with photos in the dashboard."],
      ["Accept, then pay", "Accept the stage yourself or with an inspector and pay the builder directly under your contract."],
    ],
    tariffsEyebrow: "Plans",
    tariffsTitle: "Service plans",
    names: {
      control: "Control",
      project: "Design + Control",
      builder: "Own project",
    } as Record<ServiceCode, string>,
    tariffText: {
      control: "Estimate at your crew's prices, materials with product codes, stage reports, contract and acts. Inspector optional.",
      project: "Everything in Control plus a design project with visualisations and a materials list.",
      builder: "The builder runs their own client's project in the system: estimate, materials, reports, acts.",
    } as Record<ServiceCode, string>,
    perObject: "per renovation",
    orMonthly: (p: string) => `or ${p} per month`,
    upTo: (m2: string, price: string) => `up to ${m2} m², then ${price} per m²`,
    inspEyebrow: "Inspector",
    inspTitle: "Expert visits only when you need them",
    insp: {
      one: "Stage acceptance",
      final: "Final acceptance",
      pack3: "Three acceptances",
      all: "Every stage",
    },
    inspText: {
      one: "One visit: stage check against the tech card, remarks and an act.",
      final: "Acceptance of the finished renovation before the last payment to the builder.",
      pack3: "Three visits at the key moments of the renovation.",
      all: (n: number) => `A package for the whole renovation: up to ${n} visits.`,
    },
    builderEyebrow: "For builders",
    builderTitle: "Work with your client directly",
    builderLead:
      "On a client's project that uses our service, the builder works in the system for free and is paid by the client directly.",
    crm: "CRM for crews",
    crmFrom: (p: string) => `from ${p} per month`,
    trial: (d: number) => `first ${d} days free`,
    builderMore: "More for builders",
    vat: (v: string) => `Prices include VAT ${v}%. The dashboard shows the exact price for your area before payment.`,
    faqTitle: "FAQ",
    faq: [
      ["Do you hold my money?", "No. In this model you pay the builder directly. You pay us only for the plan and inspector visits."],
      [
        "Who is responsible for the works?",
        "The builder, under their contract with you. The service helps agree the estimate, follow progress and accept stages; the inspector checks quality on site.",
      ],
      ["Can I bring my own builder?", "Yes. Invite them to the project dashboard: working on your project is free for them."],
      [
        "Is there a model with payments through a bank?",
        "Yes, turnkey renovation with stage payments through a bank is described on the home page.",
      ],
    ],
    finalTitle: "Start with your apartment",
    finalText: "Add the apartment in the dashboard, choose a plan and invite your builder.",
    offer: "Terms: offer",
    other: "Turnkey with payments through a bank",
  },
};

const PRICE = { fontSize: 28, fontWeight: 700, margin: "8px 0" } as const;

export function ServisLanding({ lang }: { lang: Lang }) {
  const T = TEXT[lang];
  const on = useServisPage();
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
  const tariff = (code: ServiceCode) => country?.tariffs.find((t) => t.code === code && t.enabled) ?? null;
  const customer = (["control", "project"] as const).map(tariff).filter((t): t is Tariff => t !== null);
  const builder = tariff("builder");
  const insp = country?.inspector ?? null;

  if (on === false) {
    return (
      <section className="hero">
        <div className="wrap" style={{ position: "relative", maxWidth: 800 }}>
          <h1>{T.off}</h1>
          <p className="sub">{T.offText}</p>
          <div className="cta-row">
            <Link href="/" className="btn btn-gold">
              {T.home}
            </Link>
          </div>
        </div>
      </section>
    );
  }

  return (
    <>
      <section className="hero">
        <div className="grid-bg" />
        <div className="wrap" style={{ position: "relative", maxWidth: 1000 }}>
          <p className="small" style={{ marginBottom: 12 }}>
            {lang === "en" ? <Link href="/servis">Русский</Link> : <b>Русский</b>} ·{" "}
            {lang === "en" ? <b>English</b> : <Link href="/servis?lang=en">English</Link>}
          </p>
          <span className="live">
            <span className="dot" /> {T.live}
          </span>
          <h1>
            {T.h1a} <span className="gold">{T.h1b}</span>
          </h1>
          <p className="sub" style={{ maxWidth: 760 }}>
            {T.sub}
          </p>
          <div className="cta-row">
            <a href="/objects" className="btn btn-gold" data-cta="servis-hero-start">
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
            <span className="eyebrow">{T.diffEyebrow}</span>
            <h2>{T.diffTitle}</h2>
          </div>
          <div className="cards">
            {T.diff.map(([title, text]) => (
              <div className="card" key={title}>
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
            <span className="eyebrow">{T.whatEyebrow}</span>
            <h2>{T.whatTitle}</h2>
          </div>
          <div className="cards">
            {T.what.map(([title, text]) => (
              <div className="card" key={title}>
                <h3>{title}</h3>
                <p>{text}</p>
              </div>
            ))}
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

      <section className="block" id="tariffs">
        <div className="wrap">
          <div className="head">
            <span className="eyebrow">{T.tariffsEyebrow}</span>
            <h2>{T.tariffsTitle}</h2>
          </div>
          {country && (
            <>
              <div className="cards">
                {customer.map((tr) => (
                  <div className="card" key={tr.code}>
                    <h3>{T.names[tr.code as ServiceCode]}</h3>
                    <p style={PRICE}>
                      {fmt(tr.base_price)} <span className="small">{T.perObject}</span>
                    </p>
                    <p className="small">
                      {tr.monthly_price && T.orMonthly(fmt(tr.monthly_price))}
                      {Number(tr.included_m2) > 0 && Number(tr.price_m2) > 0 && T.upTo(String(Number(tr.included_m2)), fmt(tr.price_m2))}
                    </p>
                    <p>{T.tariffText[tr.code as ServiceCode]}</p>
                  </div>
                ))}
              </div>

              {insp && (
                <>
                  <div className="head" style={{ marginTop: 40 }}>
                    <span className="eyebrow">{T.inspEyebrow}</span>
                    <h3 className="sec-sub">{T.inspTitle}</h3>
                  </div>
                  <div className="cards">
                    {(["one", "final", "pack3", "all"] as const).map((k) => (
                      <div className="card" key={k}>
                        <h3>{T.insp[k]}</h3>
                        <p style={{ ...PRICE, fontSize: 24 }}>{fmt(insp[k])}</p>
                        <p>{k === "all" ? T.inspText.all(insp.all_visits) : T.inspText[k]}</p>
                      </div>
                    ))}
                  </div>
                </>
              )}
              <p className="small" style={{ marginTop: 12 }}>
                {T.vat(String(Number(country.vat_pct)))}
              </p>
            </>
          )}
        </div>
      </section>

      <section className="block light">
        <div className="wrap">
          <div className="head">
            <span className="eyebrow">{T.builderEyebrow}</span>
            <h2>{T.builderTitle}</h2>
            <p className="lead">{T.builderLead}</p>
          </div>
          {country && (
            <div className="cards">
              {builder && (
                <div className="card">
                  <h3>{T.names.builder}</h3>
                  <p style={{ ...PRICE, fontSize: 24 }}>
                    {fmt(builder.base_price)} <span className="small">{T.perObject}</span>
                  </p>
                  <p>{T.tariffText.builder}</p>
                </div>
              )}
              <div className="card">
                <h3>{T.crm}</h3>
                <p style={{ ...PRICE, fontSize: 24 }}>{T.crmFrom(fmt(country.crm.crew))}</p>
                {country.crm_trial_days > 0 && <p>{T.trial(country.crm_trial_days)}</p>}
              </div>
            </div>
          )}
          <p style={{ marginTop: 16 }}>
            <Link href="/builders">{T.builderMore} →</Link>
          </p>
        </div>
      </section>

      <section className="block">
        <div className="wrap">
          <div className="head">
            <h2>{T.faqTitle}</h2>
          </div>
          <div className="cards">
            {T.faq.map(([qq, a]) => (
              <div className="card" key={qq}>
                <h3>{qq}</h3>
                <p>{a}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="block light">
        <div className="wrap">
          <div className="head">
            <h2>{T.finalTitle}</h2>
            <p className="lead">{T.finalText}</p>
          </div>
          <div className="cta-row">
            <a href="/objects" className="btn btn-gold" data-cta="servis-final-start">
              {T.start}
            </a>
          </div>
          <p className="small" style={{ marginTop: 16 }}>
            <Link href={`/legal/nadzor-offer${q}`}>{T.offer}</Link> · <Link href="/">{T.other}</Link>
          </p>
        </div>
      </section>
    </>
  );
}
