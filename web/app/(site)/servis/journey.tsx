"use client";

import { useState, type ReactNode } from "react";

import { calculate } from "@/data/site";
import { majorMoney, type Lang } from "@/lib/i18n";

import { RoomScene, type Palette } from "../_ui/scene";
import { ServisDesignLimits } from "./design-limits";

/**
 * Путь клиента по шагам для каждого тарифа сервиса без взаиморасчётов: что он получает
 * на каждом шаге, как это выглядит (примеры дизайна, сметы, материалов, отчёта) и итоговая цена.
 * Все примеры — расчёты и рисунки, подписаны как примеры: реальных кейсов здесь нет.
 * Цены сервиса — из админки (GET /nadzor/tariffs), строителя и материалов — ориентиры калькулятора сайта.
 */

export type ServiceTariff = {
  code: string;
  price_m2: string;
  base_price: string;
  included_m2: string;
  min_price: string;
  enabled: boolean;
};
export type Inspector = { one: string; final: string; pack3: string; all: string; all_visits: number } | null;

type Plan = "control" | "project" | "inspector";
type StepKey = "start" | "design" | "estimate" | "materials" | "works" | "accept" | "final";

const STEPS: { key: StepKey; in: Plan[] }[] = [
  { key: "start", in: ["control", "project", "inspector"] },
  { key: "design", in: ["project", "inspector"] },
  { key: "estimate", in: ["control", "project", "inspector"] },
  { key: "materials", in: ["control", "project", "inspector"] },
  { key: "works", in: ["control", "project", "inspector"] },
  { key: "accept", in: ["control", "project", "inspector"] },
  { key: "final", in: ["control", "project", "inspector"] },
];

const AREAS = [36, 54, 80];
const PALETTES: Palette[] = ["warm", "cool", "dark"];

const TEXT = {
  ru: {
    eyebrow: "От начала до конца",
    title: "Что вы получаете на каждом шаге",
    lead: "Выберите тариф: шаги, которые в него входят, подсвечены. Ниже каждого шага — как это выглядит в кабинете на примере квартиры.",
    plans: { control: "Контроль", project: "Проект + Контроль", inspector: "Проект + Контроль + приёмщик" } as Record<Plan, string>,
    notIncluded: "Не входит в этот тариф",
    example: "пример",
    drawing: "рисунок, не фото",
    steps: {
      start: {
        t: "Квартира и строитель",
        get: [
          "Кабинет объекта: площадь, комнаты, сроки",
          "Строителя приглашаете по ссылке, он работает в системе бесплатно",
          "Договор подряда между вами и строителем — шаблон с прямыми расчётами",
        ],
      },
      design: {
        t: "Дизайн-проект",
        get: [
          "Варианты стиля с визуализацией каждой комнаты",
          "Можно менять отделку и сравнивать варианты",
          "Ведомость материалов по комнатам: что, сколько и где купить",
        ],
      },
      estimate: {
        t: "Смета по ценам вашего строителя",
        get: [
          "Работы по этапам с понятными строками",
          "Цены — из прайса вашего строителя, а не средние по рынку",
          "Смету утверждаете вы, изменения — только допсоглашением",
        ],
      },
      materials: {
        t: "Материалы",
        get: [
          "Список с количеством и ссылками на магазины",
          "Купили сами — отмечаете покупку по чеку или накладной",
          "Видно, что куплено и что осталось",
        ],
      },
      works: {
        t: "Работы и отчёты",
        get: [
          "Строитель сдаёт этап фотоотчётом по техкарте",
          "Замечания и ответы — в карточке этапа",
          "Вся история ремонта в одном месте у вас и у строителя",
        ],
      },
      accept: {
        t: "Приёмка этапа и оплата строителю",
        get: [
          "Принимаете этап сами по отчёту или вызываете приёмщика",
          "Подписываете акт этапа",
          "Платите строителю напрямую по вашему договору — мы деньги не держим",
        ],
      },
      final: {
        t: "Финал",
        get: ["Финальная приёмка и акт", "Смета, чеки, отчёты и акты остаются в кабинете", "Итог: вы знаете, за что и сколько заплатили"],
      },
    } as Record<StepKey, { t: string; get: string[] }>,
    inspectorNote: {
      control: "Приёмщика можно заказать в любой момент, отдельно по выездам.",
      project: "Приёмщика можно заказать в любой момент, отдельно по выездам.",
      inspector: "Приёмщик выезжает на каждый этап: проверяет по техкарте, пишет замечания, подписывает акт.",
    } as Record<Plan, string>,
    styles: ["Тёплый", "Светлый", "Вечерний"],
    designCaption: "Три варианта одной комнаты. В кабинете — по каждой комнате вашей квартиры.",
    estHead: ["Этап", "Работы"],
    estStages: null as string[] | null,
    estMaterials: "Материалы (по ведомости)",
    estTotal: "Итого по смете",
    estCaption: (m2: number) =>
      `Пример для ${m2} м², новостройка, уровень «Комфорт» — ориентиры калькулятора сайта. В кабинете смета считается по прайсу вашего строителя.`,
    matHead: ["Позиция", "Кол-во", "Где купить", "Статус"],
    mat: (m2: number) => [
      ["Ламинат 33 класс", `${Math.round(m2 * 0.82)} м²`, "ссылка магазина", "куплено, чек"],
      ["Плитка для санузла", `${Math.round(m2 * 0.45)} м²`, "ссылка магазина", "куплено, накладная"],
      ["Краска для стен", `${Math.round(m2 * 0.7)} л`, "ссылка магазина", "осталось купить"],
      ["Межкомнатная дверь с коробкой", `${m2 > 60 ? 4 : m2 > 40 ? 3 : 2} шт.`, "ссылка магазина", "осталось купить"],
      ["Розетки и выключатели", `${Math.round(m2 * 0.6)} шт.`, "ссылка магазина", "осталось купить"],
    ],
    matCaption: "Фрагмент ведомости. Позиции и количества — пример; в кабинете — по вашему проекту и смете.",
    report: [
      "Этап «Штукатурка стен»",
      "Фото до и после по каждой комнате",
      "Стены по маякам, проверка правилом",
      "Замечание: угол в коридоре — исправлено",
    ],
    reportCaption: "Так выглядит отчёт этапа.",
    accept: ["Отчёт этапа проверен", "Замечаний нет", "Акт подписан", "Можно платить строителю напрямую"],
    priceEyebrow: "Итоговая цена",
    priceTitle: "Сколько стоит весь ремонт — на примере",
    priceLead: "Строителю и магазинам вы платите напрямую. Нам — только цену тарифа и выезды приёмщика.",
    area: "Площадь",
    rows: {
      works: "Работы строителю — по смете",
      materials: "Материалы — в магазинах",
      service: "Сервис moonra — тариф",
      inspector: "Приёмщик",
      total: "Весь ремонт",
      share: "Доля сервиса",
    },
    inspectorAll: (n: number) => `каждый этап, до ${n} выездов`,
    paidTo: { works: "строителю", materials: "магазинам", service: "нам", inspector: "нам" },
    priceCaption:
      "Работы и материалы — ориентиры калькулятора сайта (новостройка, «Комфорт»), а не обещание цены. Сервис и приёмщик — действующие цены тарифов.",
    compareTitle: "Сравнение по пунктам",
    compareRows: [
      ["Кабинет объекта и приглашение строителя", true, true],
      ["Договор с прямыми расчётами, акты этапов", true, true],
      ["Смета по ценам вашего строителя", true, true],
      ["Материалы со ссылками, «Купил сам» по чеку", true, true],
      ["Фотоотчёты по этапам и замечания", true, true],
      ["Дизайн-проект с визуализациями", false, true],
      ["Ведомость материалов по дизайн-проекту", false, true],
      ["Выезды приёмщика", "за доплату", "за доплату"],
    ] as [string, boolean | string, boolean | string][],
    yes: "да",
    no: "—",
  },
  en: {
    eyebrow: "From start to finish",
    title: "What you get at every step",
    lead: "Pick a plan: the steps it includes are highlighted. Under each step — how it looks in the dashboard for a sample apartment.",
    plans: { control: "Control", project: "Design + Control", inspector: "Design + Control + inspector" } as Record<Plan, string>,
    notIncluded: "Not included in this plan",
    example: "example",
    drawing: "drawing, not a photo",
    steps: {
      start: {
        t: "Apartment and builder",
        get: [
          "Project dashboard: area, rooms, dates",
          "Invite your builder by link — free for them",
          "Works contract between you and the builder, with direct payments",
        ],
      },
      design: {
        t: "Design project",
        get: [
          "Style options with a visualisation of every room",
          "Change finishes and compare options",
          "Materials list by room: what, how much, where to buy",
        ],
      },
      estimate: {
        t: "Estimate at your builder's prices",
        get: [
          "Works by stage, in clear lines",
          "Prices from your builder's price list, not market averages",
          "You approve the estimate; changes only by addendum",
        ],
      },
      materials: {
        t: "Materials",
        get: ["List with quantities and store links", "Bought it yourself — log it with a receipt", "See what's bought and what's left"],
      },
      works: {
        t: "Works and reports",
        get: [
          "The builder hands over each stage with a photo report",
          "Remarks and answers on the stage card",
          "The whole renovation history in one place",
        ],
      },
      accept: {
        t: "Stage acceptance and paying the builder",
        get: [
          "Accept the stage yourself or book an inspector",
          "Sign the stage act",
          "Pay the builder directly — we never hold your money",
        ],
      },
      final: {
        t: "Finish",
        get: [
          "Final acceptance and act",
          "Estimate, receipts, reports and acts stay in the dashboard",
          "You know exactly what you paid for",
        ],
      },
    } as Record<StepKey, { t: string; get: string[] }>,
    inspectorNote: {
      control: "Book an inspector any time, per visit.",
      project: "Book an inspector any time, per visit.",
      inspector: "The inspector visits every stage: checks against the tech card, records remarks, signs the act.",
    } as Record<Plan, string>,
    styles: ["Warm", "Light", "Evening"],
    designCaption: "Three options for one room. In the dashboard — for every room of your apartment.",
    estHead: ["Stage", "Works"],
    estStages: ["Rough works", "Engineering: electrics, plumbing, ventilation", "Finishing"],
    estMaterials: "Materials (per list)",
    estTotal: "Estimate total",
    estCaption: (m2: number) =>
      `Example for ${m2} m², new build, Comfort level — website calculator benchmarks. In the dashboard the estimate uses your builder's prices.`,
    matHead: ["Item", "Qty", "Where to buy", "Status"],
    mat: (m2: number) => [
      ["Laminate, class 33", `${Math.round(m2 * 0.82)} m²`, "store link", "bought, receipt"],
      ["Bathroom tiles", `${Math.round(m2 * 0.45)} m²`, "store link", "bought, invoice"],
      ["Wall paint", `${Math.round(m2 * 0.7)} l`, "store link", "to buy"],
      ["Interior door with frame", `${m2 > 60 ? 4 : m2 > 40 ? 3 : 2} pcs`, "store link", "to buy"],
      ["Sockets and switches", `${Math.round(m2 * 0.6)} pcs`, "store link", "to buy"],
    ],
    matCaption: "Part of the list. Items and quantities are an example; in the dashboard — from your project and estimate.",
    report: [
      "Stage “Wall plastering”",
      "Before and after photos for every room",
      "Walls on guides, checked with a straightedge",
      "Remark: hallway corner — fixed",
    ],
    reportCaption: "This is what a stage report looks like.",
    accept: ["Stage report checked", "No remarks", "Act signed", "OK to pay the builder directly"],
    priceEyebrow: "Total price",
    priceTitle: "What the whole renovation costs — an example",
    priceLead: "You pay the builder and the stores directly. You pay us only the plan price and inspector visits.",
    area: "Area",
    rows: {
      works: "Works — to the builder, per estimate",
      materials: "Materials — in stores",
      service: "moonra service — plan",
      inspector: "Inspector",
      total: "Whole renovation",
      share: "Service share",
    },
    inspectorAll: (n: number) => `every stage, up to ${n} visits`,
    paidTo: { works: "to the builder", materials: "to stores", service: "to us", inspector: "to us" },
    priceCaption:
      "Works and materials are website calculator benchmarks (new build, Comfort), not a price promise. Service and inspector are current plan prices.",
    compareTitle: "Side by side",
    compareRows: [
      ["Project dashboard and builder invite", true, true],
      ["Contract with direct payments, stage acts", true, true],
      ["Estimate at your builder's prices", true, true],
      ["Materials with store links, “bought myself” with receipt", true, true],
      ["Stage photo reports and remarks", true, true],
      ["Design project with visualisations", false, true],
      ["Materials list from the design project", false, true],
      ["Inspector visits", "extra", "extra"],
    ] as [string, boolean | string, boolean | string][],
    yes: "yes",
    no: "—",
  },
};

/** Цена тарифа сервиса для площади: base + (площадь − включено) × за м², не меньше минимума. */
export function servicePrice(t: ServiceTariff, area: number): number {
  const extra = Math.max(0, area - Number(t.included_m2)) * Number(t.price_m2);
  const p = Number(t.base_price) > 0 ? Number(t.base_price) + (Number(t.included_m2) > 0 ? extra : 0) : area * Number(t.price_m2);
  return Math.max(Number(t.min_price || 0), p);
}

function Tag({ children }: { children: ReactNode }) {
  return (
    <span className="badge" style={{ marginLeft: 8 }}>
      {children}
    </span>
  );
}

function Scene({ stage, palette, label }: { stage: number; palette: Palette; label: string }) {
  return (
    <div className="scene" style={{ aspectRatio: "4 / 3", borderRadius: 14 }}>
      <RoomScene stage={stage} palette={palette} />
      <span className="tag l">{label}</span>
    </div>
  );
}

const TABLE = { width: "100%", borderCollapse: "collapse", fontSize: 14 } as const;
const TD = { padding: "8px 6px", borderTop: "1px solid var(--line)", textAlign: "left", verticalAlign: "top" } as const;
const NUM = { ...TD, textAlign: "right", fontFamily: "var(--mono)", whiteSpace: "nowrap" } as const;

export function ServisJourney({
  lang,
  currency,
  control,
  project,
  inspector,
}: {
  lang: Lang;
  currency: string;
  control: ServiceTariff | null;
  project: ServiceTariff | null;
  inspector: Inspector;
}) {
  const T = TEXT[lang];
  const plans = (["control", "project", "inspector"] as Plan[]).filter((p) =>
    p === "control" ? control : p === "project" ? project : project && inspector,
  );
  const [plan, setPlan] = useState<Plan>(plans.includes("project") ? "project" : (plans[0] ?? "control"));
  const [area, setArea] = useState(54);
  const fmt = (v: number) => majorMoney(v, currency, lang);
  const est = calculate({ area, tier: "comfort", object: "new", options: [] });

  if (plans.length === 0) return null;

  const example = (key: StepKey): ReactNode => {
    switch (key) {
      case "design":
        return (
          <>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 8 }}>
              {PALETTES.map((p, i) => (
                <Scene key={p} stage={3} palette={p} label={T.styles[i]} />
              ))}
            </div>
            <p className="small" style={{ marginTop: 8 }}>
              {T.designCaption} <i>({T.drawing})</i>
            </p>
            <ServisDesignLimits lang={lang} />
          </>
        );
      case "estimate":
        return (
          <>
            <table style={TABLE}>
              <thead>
                <tr>
                  <th style={TD}>{T.estHead[0]}</th>
                  <th style={{ ...NUM, fontFamily: "inherit" }}>{T.estHead[1]}</th>
                </tr>
              </thead>
              <tbody>
                {est.stages.map((s, i) => (
                  <tr key={s.title}>
                    <td style={TD}>{T.estStages?.[i] ?? s.title}</td>
                    <td style={NUM}>{fmt(s.amount)}</td>
                  </tr>
                ))}
                <tr>
                  <td style={TD}>{T.estMaterials}</td>
                  <td style={NUM}>{fmt(est.materials)}</td>
                </tr>
                <tr>
                  <td style={{ ...TD, fontWeight: 700 }}>{T.estTotal}</td>
                  <td style={{ ...NUM, fontWeight: 700 }}>{fmt(est.works + est.materials)}</td>
                </tr>
              </tbody>
            </table>
            <p className="small" style={{ marginTop: 8 }}>
              {T.estCaption(area)}
            </p>
          </>
        );
      case "materials":
        return (
          <>
            <div style={{ overflowX: "auto" }}>
              <table style={TABLE}>
                <thead>
                  <tr>
                    {T.matHead.map((h) => (
                      <th key={h} style={TD}>
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {T.mat(area).map((r) => (
                    <tr key={r[0]}>
                      <td style={TD}>{r[0]}</td>
                      <td style={{ ...TD, whiteSpace: "nowrap" }}>{r[1]}</td>
                      <td style={{ ...TD, textDecoration: "underline" }}>{r[2]}</td>
                      <td style={TD}>{r[3]}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="small" style={{ marginTop: 8 }}>
              {T.matCaption}
            </p>
          </>
        );
      case "works":
        return (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 12, alignItems: "start" }}>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
              <Scene stage={0} palette="warm" label="1" />
              <Scene stage={1} palette="warm" label="2" />
            </div>
            <div>
              <b>{T.report[0]}</b>
              <ul style={{ margin: "8px 0 0", paddingLeft: 18 }}>
                {T.report.slice(1).map((r) => (
                  <li key={r}>{r}</li>
                ))}
              </ul>
              <p className="small" style={{ marginTop: 8 }}>
                {T.reportCaption} <i>({T.drawing})</i>
              </p>
            </div>
          </div>
        );
      case "accept":
        return (
          <div>
            {T.accept.map((a, i) => (
              <div className="kv" key={a}>
                <span>{a}</span>
                <span style={{ color: i === T.accept.length - 1 ? "var(--gold)" : undefined }}>✓</span>
              </div>
            ))}
            <p className="small" style={{ marginTop: 8 }}>
              {T.inspectorNote[plan]}
            </p>
          </div>
        );
      default:
        return null;
    }
  };

  const tariff = plan === "control" ? control : project;
  const service = tariff ? servicePrice(tariff, area) : 0;
  const insp = plan === "inspector" && inspector ? Number(inspector.all) : 0;
  const total = est.works + est.materials + service + insp;

  return (
    <>
      <section className="block" id="put">
        <div className="wrap">
          <div className="head">
            <span className="eyebrow">{T.eyebrow}</span>
            <h2>{T.title}</h2>
            <p className="lead">{T.lead}</p>
          </div>
          <div className="scene-bar" style={{ marginBottom: 20 }}>
            <div className="seg" role="tablist">
              {plans.map((p) => (
                <button key={p} type="button" role="tab" aria-selected={plan === p} onClick={() => setPlan(p)}>
                  {T.plans[p]}
                </button>
              ))}
            </div>
            <div className="seg" aria-label={T.area}>
              {AREAS.map((a) => (
                <button key={a} type="button" aria-pressed={area === a} onClick={() => setArea(a)}>
                  {a} {lang === "en" ? "m²" : "м²"}
                </button>
              ))}
            </div>
          </div>
          <ol style={{ listStyle: "none", padding: 0, margin: 0, display: "grid", gap: 14 }}>
            {STEPS.map((s, i) => {
              const on = s.in.includes(plan);
              const ex = on ? example(s.key) : null;
              return (
                <li key={s.key} className="card" style={{ opacity: on ? 1 : 0.5 }}>
                  <div style={{ display: "grid", gridTemplateColumns: ex ? "repeat(auto-fit, minmax(280px, 1fr))" : "1fr", gap: 20 }}>
                    <div>
                      <span className="eyebrow">{String(i + 1).padStart(2, "0")}</span>
                      <h3 style={{ margin: "6px 0 10px" }}>
                        {T.steps[s.key].t}
                        {!on && <Tag>{T.notIncluded}</Tag>}
                      </h3>
                      <ul style={{ margin: 0, paddingLeft: 18 }}>
                        {T.steps[s.key].get.map((g) => (
                          <li key={g} style={{ marginBottom: 4 }}>
                            {g}
                          </li>
                        ))}
                      </ul>
                    </div>
                    {ex && (
                      <div>
                        <span className="badge gold" style={{ marginBottom: 10, display: "inline-block" }}>
                          {T.example}
                        </span>
                        {ex}
                      </div>
                    )}
                  </div>
                </li>
              );
            })}
          </ol>
        </div>
      </section>

      <section className="block light" id="itog">
        <div className="wrap" style={{ maxWidth: 900 }}>
          <div className="head">
            <span className="eyebrow">{T.priceEyebrow}</span>
            <h2>{T.priceTitle}</h2>
            <p className="lead">{T.priceLead}</p>
          </div>
          <p className="small" style={{ marginBottom: 8 }}>
            {T.plans[plan]} · {area} м²
          </p>
          <div className="card">
            {(
              [["works", est.works], ["materials", est.materials], ["service", service], ...(insp ? [["inspector", insp]] : [])] as [
                keyof typeof T.paidTo,
                number,
              ][]
            ).map(([k, v]) => (
              <div className="kv" key={k}>
                <span>
                  {k === "service"
                    ? `${T.rows.service} «${T.plans[plan === "inspector" ? "project" : plan]}»`
                    : k === "inspector" && inspector
                      ? `${T.rows.inspector}: ${T.inspectorAll(inspector.all_visits)}`
                      : T.rows[k]}
                  <Tag>{T.paidTo[k]}</Tag>
                </span>
                <span>{fmt(v)}</span>
              </div>
            ))}
            <div className="kv" style={{ fontWeight: 700 }}>
              <span>{T.rows.total}</span>
              <span>{fmt(total)}</span>
            </div>
            <div className="kv">
              <span>{T.rows.share}</span>
              <span>
                {((100 * (service + insp)) / total).toLocaleString(lang === "en" ? "en-US" : "ru-RU", { maximumFractionDigits: 1 })}%
              </span>
            </div>
          </div>
          <p className="small" style={{ marginTop: 10 }}>
            {T.priceCaption}
          </p>

          <h3 style={{ marginTop: 40 }}>{T.compareTitle}</h3>
          <div style={{ overflowX: "auto" }}>
            <table style={TABLE}>
              <thead>
                <tr>
                  <th style={TD} />
                  {control && <th style={TD}>{T.plans.control}</th>}
                  {project && <th style={TD}>{T.plans.project}</th>}
                </tr>
              </thead>
              <tbody>
                {T.compareRows.map(([name, c, p]) => (
                  <tr key={name}>
                    <td style={TD}>{name}</td>
                    {control && <td style={TD}>{c === true ? T.yes : c === false ? T.no : c}</td>}
                    {project && <td style={TD}>{p === true ? T.yes : p === false ? T.no : p}</td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>
    </>
  );
}
