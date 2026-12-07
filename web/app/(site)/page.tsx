import type { Metadata } from "next";

import { compareRows, dealSecurity, faq, guarantees, homeSecurity, offerPillars, pains, priceReasons, processSteps, services, site } from "@/data/site";

import { CabinetDemo } from "./_ui/cabinet";
import { Calculator } from "./_ui/calculator";
import { ClientMobileBar, Examples, HeroVisual, ScrollButton } from "./_ui/client-parts";
import { Icon } from "./_ui/icons";
import { OfferPillars } from "./_ui/offer";
import { LeadForm } from "./_ui/lead-form";
import { ServisBanner } from "./_ui/servis-link";
import { XRay } from "./_ui/xray";

export const metadata: Metadata = {
  title: `${site.brand} — ремонт под ключ: от идеи до реализации в одном месте`,
  description: `${site.slogan}. Ремонт под ключ с прозрачной сметой: оплата только за принятые работы, деньги в резерве банка, эксперты на каждом этапе, визуализация, ежедневные фото. ${site.region}.`,
};

function JsonLd() {
  const data = [
    {
      "@context": "https://schema.org",
      "@type": "Service",
      name: `${site.brand}: ремонт квартир под ключ`,
      serviceType: "Ремонт квартир и домов под ключ",
      areaServed: site.region,
      provider: { "@type": "Organization", name: site.brand, url: `https://${site.domain}` },
    },
    {
      "@context": "https://schema.org",
      "@type": "FAQPage",
      mainEntity: faq().map((f) => ({ "@type": "Question", name: f.q, acceptedAnswer: { "@type": "Answer", text: f.a } })),
    },
  ];
  return <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(data).replace(/</g, "\\u003c") }} />;
}

const GUARANTEE_ICONS = ["wallet", "file", "swap", "shield"];

export default function ClientsPage() {
  return (
    <>
      <JsonLd />

      {/* 1. Первый экран */}
      <section className="hero">
        <div className="grid-bg" />
        <div className="wrap hero-grid">
          <div>
            <span className="live">
              <span className="dot" /> Пилот · {site.region} · набираем первые объекты
            </span>
            <h1>
              {site.slogan}.<br />
              <span className="gold">Платите только за принятое.</span>
            </h1>
            <p className="sub">
              {site.subSlogan}
              <a href="#price-note" className="fn" aria-label="Что значит «лучшая цена»">
                *
              </a>
              . Вы платите только за выполненные и принятые работы: деньги этапа лежат <b>в резерве в банке</b>, подрядчик получает их после
              приёмки. Эксперты на замере и каждом этапе, <b>визуализация</b> до начала работ, <b>фото каждый день и камеры</b>.
            </p>
            <div className="cta-row">
              <ScrollButton to="calc" className="btn btn-gold" cta="hero-calc">
                Рассчитать ремонт за минуту
              </ScrollButton>
              <ScrollButton to="demo" className="btn btn-ghost" cta="hero-demo">
                Смотреть демо кабинета
              </ScrollButton>
            </div>
            <p className="hero-deck">
              <a href="/presentation" data-cta="hero-presentation">
                <Icon name="arrow" /> Презентация за 2 минуты: что вы получаете
              </a>
            </p>
            <div className="hero-facts">
              <div>
                <b>Резерв в банке</b>
                <span>оплата по актам этапов</span>
              </div>
              <div>
                <b>Фото каждый день</b>
                <span>по чек-листу, с геометкой</span>
              </div>
              <div>
                <b>Замена подрядчика</b>
                <span>выбор есть всегда</span>
              </div>
            </div>
            <p className="fn-note" id="price-note">
              * {site.priceFootnote}
            </p>
          </div>
          <HeroVisual />
        </div>
      </section>

      {/* Боли */}
      <section className="block light">
        <div className="wrap">
          <div className="head reveal">
            <span className="eyebrow">Почему ремонт пугает</span>
            <h2>Четыре страха, которые мы убрали устройством процесса</h2>
          </div>
          <div className="cards">
            {pains.map((p) => (
              <div key={p.title} className="pain reveal">
                <h3>{p.title}</h3>
                <p>{p.text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Всё в одном месте */}
      <section className="block" id="services">
        <div className="wrap">
          <div className="head reveal">
            <span className="eyebrow">Под ключ · что вы получаете</span>
            <h2>От идеи до реализации — в одном месте</h2>
            <p className="lead">
              Не нужно искать отдельно дизайнера, магазины, прораба, технадзор и охранную компанию. Пять опор ремонта собраны в
              одном договоре и одном личном кабинете.
            </p>
          </div>
          <OfferPillars pillars={offerPillars} />
          <div className="cards formats">
            {services.map((v) => (
              <div className="card reveal" key={v.title}>
                <span className="icon">
                  <Icon name={v.icon} />
                </span>
                <h3>{v.title}</h3>
                <p>{v.text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Безопасность: сделки и дома */}
      <section className="block light" id="security">
        <div className="wrap">
          <div className="head reveal">
            <span className="eyebrow">Безопасность</span>
            <h2>Под защитой и деньги, и ваш дом</h2>
            <p className="lead">
              Безопасная сделка на всё время ремонта — и системы безопасности, которые остаются с вами после новоселья.
            </p>
          </div>
          <div className="sec-split">
            <div className="card reveal">
              <span className="icon">
                <Icon name="wallet" />
              </span>
              <h3>Безопасная сделка</h3>
              <ul className="list">
                {dealSecurity.map((t) => (
                  <li key={t}>
                    <Icon name="check" />
                    {t}
                  </li>
                ))}
              </ul>
            </div>
            <div className="reveal">
              <h3 className="sec-sub">Системы безопасности — прямо в проекте ремонта</h3>
              <div className="sec-grid">
                {homeSecurity.map((h) => (
                  <div className="sec-item" key={h.title}>
                    <span className="icon">
                      <Icon name={h.icon} />
                    </span>
                    <div>
                      <b>{h.title}</b>
                      <p>{h.text}</p>
                    </div>
                  </div>
                ))}
              </div>
              <p className="fn-note" style={{ marginTop: 16 }}>
                Добавляются галочкой в дизайн-проекте: кабели и краны прокладываем на черновом этапе, датчики и камеры ставим после
                отделки. Цена под вашу квартиру — в смете, её можно прикинуть и в калькуляторе ниже.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Цена */}
      <section className="block light" id="price">
        <div className="wrap">
          <div className="head reveal">
            <span className="eyebrow">Прозрачная цена</span>
            <h2>Как мы держим лучшую цену*</h2>
            <p className="lead">Каждый пункт вы проверяете сами в кабинете — не на словах, а в смете и сравнении.</p>
          </div>
          <div className="cards">
            {priceReasons.map((r) => (
              <div className="pain good reveal" key={r.title}>
                <h3>{r.title}</h3>
                <p>{r.text}</p>
              </div>
            ))}
          </div>
          <p className="fn-note" style={{ marginTop: 20 }}>
            * {site.priceFootnote}
          </p>
        </div>
      </section>

      {/* 1а. Новая модель: сервис без взаиморасчётов (выключатель в админке «Функции») */}
      <ServisBanner />

      {/* 2. Калькулятор */}
      <section className="block" id="calc">
        <div className="wrap">
          <div className="head reveal">
            <span className="eyebrow">Калькулятор</span>
            <h2>Бюджет и срок — сразу, без звонка менеджера</h2>
            <p className="lead">Двигайте площадь, выбирайте объект и уровень отделки. Расчёт обновляется мгновенно.</p>
          </div>
          <Calculator />
        </div>
      </section>

      {/* 3. Сравнение */}
      <section className="block light">
        <div className="wrap">
          <div className="head reveal">
            <span className="eyebrow">Сравнение</span>
            <h2>Чем мы отличаемся от привычного ремонта</h2>
          </div>
          <div className="compare reveal" role="table" aria-label="Сравнение способов ремонта">
            <div className="compare-row compare-head" role="row">
              <div role="columnheader" />
              <div role="columnheader">Частная бригада</div>
              <div role="columnheader">Обычная компания</div>
              <div role="columnheader" className="us">
                {site.brand}
              </div>
            </div>
            {compareRows.map((r) => (
              <div className="compare-row" role="row" key={r.label}>
                <div className="lbl" role="rowheader">
                  {r.label}
                </div>
                <div className="bad" role="cell" data-h="Частная бригада">
                  {r.brigade}
                </div>
                <div className="bad" role="cell" data-h="Обычная компания">
                  {r.studio}
                </div>
                <div className="us" role="cell" data-h={site.brand}>
                  {r.us}
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* 4. Демо кабинета */}
      <section className="block" id="demo">
        <div className="wrap">
          <div className="head reveal">
            <span className="eyebrow">Личный кабинет</span>
            <h2>Ремонт у вас в телефоне</h2>
            <p className="lead">Покликайте: так выглядит кабинет заказчика. Камеры, деньги, график и архив скрытых работ.</p>
          </div>
          <div className="reveal">
            <CabinetDemo />
          </div>
        </div>
      </section>

      {/* 5. X-Ray */}
      <section className="block" style={{ paddingTop: 0 }}>
        <div className="wrap">
          <div className="head reveal">
            <span className="eyebrow">Паспорт скрытых работ</span>
            <h2>Видно, что внутри стен</h2>
            <p className="lead">
              Каждая трасса и узел фотографируются до закрытия и принимаются технадзором. После сдачи схема остаётся у вас — чтобы через
              пять лет не пробить кабель.
            </p>
          </div>
          <div className="reveal">
            <XRay />
          </div>
        </div>
      </section>

      {/* 6. Процесс */}
      <section className="block light">
        <div className="wrap">
          <div className="head reveal">
            <span className="eyebrow">Как идёт ремонт</span>
            <h2>Семь шагов от идеи до новоселья</h2>
          </div>
          <div className="steps reveal">
            {processSteps.map((s) => (
              <div className="step" key={s.n}>
                <b>{s.n}</b>
                <h3>{s.title}</h3>
                <p>{s.text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* 7. Примеры */}
      <section className="block" id="examples">
        <div className="wrap">
          <div className="head reveal">
            <span className="eyebrow">Примеры</span>
            <h2>Каким может быть ваш ремонт</h2>
            <p className="lead">
              Три типовых объекта, посчитанных тем же калькулятором. Реальные объекты с фото и цифрами «план / факт» появятся здесь после
              пилота.
            </p>
          </div>
          <Examples />
        </div>
      </section>

      {/* 8. Гарантии */}
      <section className="block light">
        <div className="wrap">
          <div className="head reveal">
            <span className="eyebrow">Защита денег</span>
            <h2>Финансовая и юридическая броня</h2>
          </div>
          <div className="cards">
            {guarantees().map((g, i) => (
              <div className="card reveal" key={g.title}>
                <span className="icon">
                  <Icon name={GUARANTEE_ICONS[i]} />
                </span>
                <h3>{g.title}</h3>
                <p>{g.text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* 9. FAQ */}
      <section className="block">
        <div className="wrap" style={{ maxWidth: 900 }}>
          <div className="head reveal">
            <span className="eyebrow">Вопросы</span>
            <h2>Прямые ответы на неудобные вопросы</h2>
          </div>
          <div className="faq reveal">
            {faq().map((f) => (
              <details key={f.q}>
                <summary>{f.q}</summary>
                <p>{f.a}</p>
              </details>
            ))}
          </div>
        </div>
      </section>

      {/* 10. Заявка */}
      <section className="block light" id="zayavka">
        <div className="wrap final">
          <div className="reveal">
            <span className="eyebrow">Первый шаг</span>
            <h2>Закажите выезд эксперта</h2>
            <p className="lead">Замер, осмотр стен и инженерии, разбор планировки и предварительная смета. Дальше решаете вы.</p>
            <ul className="list" style={{ marginTop: 28 }}>
              {["Точные размеры и фото объекта", "Найденные проблемы до начала работ", "Предварительная смета по вашему уровню отделки", "Никаких обязательств — договор только по вашему решению"].map(
                (t) => (
                  <li key={t}>
                    <Icon name="check" />
                    {t}
                  </li>
                ),
              )}
            </ul>
          </div>
          <div className="reveal">
            <LeadForm audience="client" submitLabel="Записаться на замер" />
          </div>
        </div>
      </section>

      <ClientMobileBar />
    </>
  );
}
