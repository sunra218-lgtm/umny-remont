"use client";

// Модель «Надзор + CRM»: выбор модели, тариф надзора, сигналы «платить / не платить»,
// подписка CRM подрядчика. Экраны сразу на двух языках (lib/i18n.ts).

import Link from "next/link";
import { useCallback, useEffect, useState, type CSSProperties } from "react";

import { api, errorText } from "@/lib/api";
import { date, LANGS, majorMoney, money, t, useLang, type Key, type Lang } from "@/lib/i18n";
import type { RepairObject } from "@/lib/types";

import { ErrorNote, Loading } from "./components";
import { moduleOn, offModules } from "./modules";

export type TariffCode = "control" | "project" | "start" | "standard" | "lux" | "builder";
type TariffInfo = {
  code: TariffCode;
  price_m2: string;
  min_price: string;
  visits: number;
  cameras: number;
  base_price: string;
  included_m2: string;
  monthly_price: string | null;
  enabled: boolean;
};
type PackCode = "one" | "final" | "pack3" | "all";
const PACKS: PackCode[] = ["one", "final", "pack3", "all"];
export type CrmPlan = "crew" | "company" | "pro";
type Country = {
  code: string;
  active: boolean;
  currency: string;
  locale: string;
  vat_pct: string;
  crm_vat_pct: string;
  duration_months: number;
  monthly_markup_pct: string;
  tariffs: TariffInfo[];
  crm: Record<CrmPlan, string>;
  crm_trial_days: number;
  inspector: (Record<PackCode, string> & { all_visits: number }) | null;
};
export type Tariffs = { countries: Country[]; default_country: string };
type Quote = { currency: string; months: number; once_minor: number; total_minor: number; installment_minor: number; visits: number; discount_pct: string; full_once_minor: number };
export type Charge = {
  id: string;
  kind: "supervision" | "crm" | "visits" | "design" | "test";
  status: "pending" | "paid" | "failed" | "refunded";
  amount_minor: number;
  currency: string;
  purpose: string;
  period: number;
  pay_url: string | null;
  paid_at: string | null;
  created_at: string;
  object_id: string | null;
  org_id: string | null;
  /** fake — имитация банка (тестовая страница), tbank — Т-Банк. */
  gateway: string;
  /** Счёт через тестовый терминал Т-Банка: деньги не списываются. */
  test_mode: boolean;
};
type Plan = {
  tariff: TariffCode;
  billing: "once" | "monthly";
  currency: string;
  country: string;
  area_m2: string;
  months: number;
  total_minor: number;
  installment_minor: number;
  paid_minor: number;
  visits_included: number;
  visits_used: number;
  cameras: number;
  status: "new" | "active" | "paid";
  next_payment_minor: number | null;
  charges: Charge[];
};
type Signal = { stage_id: string; seq: number; title: string; signal: "pay" | "paid" | "wait" | "idle" };
type SupervisionState = { work_model: "turnkey" | "nadzor"; plan: Plan | null; signals: Signal[] };

export const TARIFF_CODES: TariffCode[] = ["control", "project", "start", "standard", "lux"];

/** Цена тарифа одной строкой: «14 900 ₽ за ремонт или 4 900 ₽ в месяц», «1 700 ₽ за м²». */
function tariffPrice(tr: TariffInfo, currency: string, lang: Lang): string {
  if (Number(tr.base_price) > 0) {
    let text = t(lang, "tariff.per_object", { price: majorMoney(tr.base_price, currency, lang) });
    if (Number(tr.included_m2) > 0 && Number(tr.price_m2) > 0)
      text += " " + t(lang, "tariff.included_m2", { m2: Number(tr.included_m2), price: majorMoney(tr.price_m2, currency, lang) });
    if (tr.monthly_price) text += " " + t(lang, "tariff.or_monthly", { price: majorMoney(tr.monthly_price, currency, lang) });
    return text;
  }
  return t(lang, "tariff.per_m2", { price: majorMoney(tr.price_m2, currency, lang) });
}
export const CRM_PLANS: CrmPlan[] = ["crew", "company", "pro"];

export function useTariffs(): Tariffs | null {
  const [data, setData] = useState<Tariffs | null>(null);
  useEffect(() => {
    void api<Tariffs>("/nadzor/tariffs").then(setData, () => setData(null));
  }, []);
  return data;
}

export function activeCountry(tariffs: Tariffs | null, code?: string): Country | undefined {
  return tariffs?.countries.find((c) => c.code === (code ?? tariffs.default_country) && c.active);
}

export function LangSwitch({ lang, setLang }: { lang: Lang; setLang: (l: Lang) => void }) {
  return (
    <span className="row lang-switch" role="group" aria-label="Language" style={{ gap: 4 }}>
      {LANGS.map((l) => (
        <button key={l.code} type="button" className={lang === l.code ? "small primary" : "small secondary"} aria-pressed={lang === l.code} onClick={() => setLang(l.code)}>
          {l.label}
        </button>
      ))}
    </span>
  );
}

/** Выбор модели работы — в форме новой квартиры. */
export function WorkModelPicker({ value, onChange }: { value: "turnkey" | "nadzor"; onChange: (v: "turnkey" | "nadzor") => void }) {
  const [lang] = useLang();
  return (
    <fieldset className="model-pick" style={{ gridColumn: "1 / -1", border: 0, padding: 0, margin: 0 }}>
      <legend>
        <b>{t(lang, "model.title")}</b>
      </legend>
      <div className="grid2">
        {(["nadzor", "turnkey"] as const).map((m) => (
          <label key={m} className={value === m ? "card choice active" : "card choice"} style={{ cursor: "pointer" }}>
            <span className="row" style={{ gap: 8, alignItems: "center", flexWrap: "nowrap" }}>
              <input type="radio" name="work_model" checked={value === m} onChange={() => onChange(m)} />
              <b>{t(lang, m === "turnkey" ? "model.turnkey" : "model.nadzor")}</b>
            </span>
            <span className="muted small" style={{ display: "block", marginTop: 6 }}>
              {t(lang, m === "turnkey" ? "model.turnkey.text" : "model.nadzor.text")}
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

function sigStyle(s: Signal["signal"]): CSSProperties {
  if (s === "pay") return { background: "#e3f3ea", color: "#1f6f50", fontWeight: 600 };
  if (s === "wait") return { background: "var(--danger-soft)", color: "var(--danger)", fontWeight: 600 };
  return {};
}

/** Блок на странице объекта: модель работы, тариф надзора, оплата и сигналы по этапам. */
export function SupervisionSection({ obj, onChanged }: { obj: RepairObject; onChanged: () => Promise<void> }) {
  const [lang, setLang] = useLang();
  const tariffs = useTariffs();
  const [state, setState] = useState<SupervisionState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setState(await api<SupervisionState>(`/objects/${obj.id}/supervision`));
    } catch (err) {
      setError(errorText(err));
    }
  }, [obj.id]);
  useEffect(() => {
    void load();
  }, [load]);

  async function run(fn: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      await load();
      await onChanged();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  if (!state) return null;
  const canSwitch = (obj.access.is_customer || obj.access.is_admin) && ["draft", "survey", "estimating"].includes(obj.status) && !(state.plan && state.plan.paid_minor > 0);

  if (state.work_model !== "nadzor") {
    if (!canSwitch || !obj.access.is_customer) return null;
    return (
      <section className="card" id="supervision">
        <div className="row between">
          <h2>{t(lang, "model.title")}</h2>
          <LangSwitch lang={lang} setLang={setLang} />
        </div>
        <p>
          <b>{t(lang, "model.turnkey")}.</b> {t(lang, "model.turnkey.text")}
        </p>
        <p className="muted small">
          {t(lang, "model.nadzor")}: {t(lang, "model.nadzor.text")}
        </p>
        <button className="secondary small" disabled={busy} onClick={() => void run(() => api(`/objects/${obj.id}/work-model`, { method: "PUT", body: { work_model: "nadzor" } }))}>
          {t(lang, "model.switch")}: {t(lang, "model.nadzor")}
        </button>
        <ErrorNote text={error} />
      </section>
    );
  }

  const plan = state.plan;
  const country = activeCountry(tariffs, plan?.country);
  const isBuilder = obj.access.can_manage_team && !obj.access.is_admin && !obj.access.is_customer;
  return (
    <section className="card" id="supervision">
      <div className="row between">
        <h2>{t(lang, "sv.title")}</h2>
        <LangSwitch lang={lang} setLang={setLang} />
      </div>
      <p>{t(lang, "sv.lead")}</p>
      {plan && plan.status !== "new" ? (
        <PlanSummary plan={plan} lang={lang} />
      ) : obj.access.is_customer && country && plan?.tariff !== "builder" ? (
        <PlanChooser obj={obj} country={country} plan={plan} lang={lang} busy={busy} run={run} />
      ) : isBuilder && country ? (
        <BuilderOffer obj={obj} country={country} plan={plan} lang={lang} busy={busy} run={run} />
      ) : plan ? (
        <PlanSummary plan={plan} lang={lang} />
      ) : (
        <p className="muted">{t(lang, "sv.includes")}</p>
      )}
      {plan && (plan.tariff === "builder" ? isBuilder : obj.access.is_customer) && plan.next_payment_minor && (
        <div className="row" style={{ marginTop: 12 }}>
          <button
            className="primary"
            disabled={busy}
            onClick={() =>
              void run(async () => {
                const c = await api<Charge>(`/objects/${obj.id}/supervision/pay`, { method: "POST" });
                if (c.pay_url) location.assign(c.pay_url);
              })
            }
          >
            {t(lang, "sv.pay", { amount: money(plan.next_payment_minor, plan.currency, lang) })}
          </button>
        </div>
      )}
      {plan && plan.status !== "new" && obj.access.is_customer && country?.inspector && moduleOn(obj, "inspector") && (
        <InspectorBuy objectId={obj.id} plan={plan} country={country} lang={lang} busy={busy} run={run} />
      )}
      <Signals signals={state.signals} lang={lang} />
      {canSwitch && obj.access.is_customer && (
        <p className="small" style={{ marginTop: 12 }}>
          <button className="link" disabled={busy} onClick={() => void run(() => api(`/objects/${obj.id}/work-model`, { method: "PUT", body: { work_model: "turnkey" } }))}>
            {t(lang, "model.switch")}: {t(lang, "model.turnkey")}
          </button>
        </p>
      )}
      <ErrorNote text={error} />
    </section>
  );
}

function PlanSummary({ plan, lang }: { plan: Plan; lang: Lang }) {
  const paid = plan.paid_minor >= plan.total_minor;
  return (
    <dl className="facts">
      <dt>{t(lang, "sv.plan")}</dt>
      <dd>
        <b>{t(lang, `tariff.${plan.tariff}` as Key)}</b> · <span className="status status-active">{t(lang, `sv.status.${plan.status}` as Key)}</span>
      </dd>
      <dt>{t(lang, "sv.price")}</dt>
      <dd>
        {plan.billing === "monthly"
          ? t(lang, "sv.monthly_total", { n: plan.months, each: money(plan.installment_minor, plan.currency, lang), total: money(plan.total_minor, plan.currency, lang) })
          : money(plan.total_minor, plan.currency, lang)}
        <br />
        <span className="muted small">
          {paid ? t(lang, "sv.paid_full") : t(lang, "sv.paid_part", { paid: money(plan.paid_minor, plan.currency, lang), total: money(plan.total_minor, plan.currency, lang) })}
        </span>
      </dd>
      {plan.visits_included > 0 && (
        <>
          <dt>{t(lang, "sv.visits_label")}</dt>
          <dd>{t(lang, "sv.visits", { used: plan.visits_used, total: plan.visits_included })}</dd>
        </>
      )}
      {plan.cameras > 0 && (
        <>
          <dt>{t(lang, "sv.cameras_label")}</dt>
          <dd>{plan.cameras}</dd>
        </>
      )}
    </dl>
  );
}

function PlanChooser({
  obj,
  country,
  plan,
  lang,
  busy,
  run,
}: {
  obj: RepairObject;
  country: Country;
  plan: Plan | null;
  lang: Lang;
  busy: boolean;
  run: (fn: () => Promise<unknown>) => Promise<void>;
}) {
  // Без модуля «Дизайн» «Проект + Контроль» совпадает с «Контролем» — не предлагаем.
  const offered = country.tariffs.filter((tr) => tr.enabled && tr.code !== "builder" && (tr.code !== "project" || moduleOn(obj, "design")));
  const off = offModules(obj).join(",");
  const [tariff, setTariff] = useState<TariffCode>(plan?.tariff ?? (offered.some((tr) => tr.code === "project") ? "project" : (offered[0]?.code ?? "standard")));
  const current = offered.find((tr) => tr.code === tariff);
  const [billing, setBilling] = useState<"once" | "monthly">(plan?.billing ?? "once");
  const [area, setArea] = useState(obj.area_m2 ?? "");
  const [accept, setAccept] = useState(false);
  const [quote, setQuote] = useState<Quote | null>(null);
  const areaNum = area.replace(",", ".");

  useEffect(() => {
    if (!(Number(areaNum) > 0)) return setQuote(null);
    const q = new URLSearchParams({ tariff, billing, area_m2: areaNum, country: country.code });
    if (off) q.set("off", off);
    void api<Quote>(`/nadzor/quote?${q}`).then(setQuote, () => setQuote(null));
  }, [tariff, billing, areaNum, country.code, off]);

  return (
    <div>
      <p className="muted small">{t(lang, "sv.includes")}</p>
      <div className="tariffs">
        {offered.map((tr) => (
          <label key={tr.code} className={tariff === tr.code ? "card choice active" : "card choice"} style={{ cursor: "pointer" }}>
            <span className="row" style={{ gap: 8, alignItems: "baseline" }}>
              <input type="radio" name="tariff" checked={tariff === tr.code} onChange={() => setTariff(tr.code)} />
              <b>{t(lang, `tariff.${tr.code}` as Key)}</b>
            </span>
            <span style={{ display: "block", marginTop: 4 }}>{tariffPrice(tr, country.currency, lang)}</span>
            <span className="muted small" style={{ display: "block" }}>
              {t(lang, `tariff.${tr.code}.text` as Key)}
              {tr.visits > 0 && <> {t(lang, "tariff.visits", { n: tr.visits })}.</>}
            </span>
          </label>
        ))}
      </div>
      <div className="grid2" style={{ marginTop: 12 }}>
        <div>
          <label htmlFor="sv-area">{t(lang, "sv.area")}</label>
          <input id="sv-area" inputMode="decimal" value={area} onChange={(e) => setArea(e.target.value)} />
        </div>
        <div>
          <label htmlFor="sv-billing">{t(lang, "billing.label")}</label>
          <select id="sv-billing" value={billing} onChange={(e) => setBilling(e.target.value as "once" | "monthly")}>
            <option value="once">{t(lang, "billing.once")}</option>
            <option value="monthly">
              {current?.monthly_price
                ? t(lang, "billing.monthly_fixed", { months: country.duration_months, price: majorMoney(current.monthly_price, country.currency, lang) })
                : t(lang, "billing.monthly", { months: country.duration_months, pct: Number(country.monthly_markup_pct) })}
            </option>
          </select>
        </div>
      </div>
      {quote && (
        <p style={{ marginTop: 8 }}>
          <b>
            {billing === "monthly"
              ? t(lang, "sv.monthly_total", { n: quote.months, each: money(quote.installment_minor, quote.currency, lang), total: money(quote.total_minor, quote.currency, lang) })
              : t(lang, "sv.total", { total: money(quote.total_minor, quote.currency, lang) })}
          </b>{" "}
          <span className="muted small">{t(lang, "tariff.vat", { vat: Number(country.vat_pct) })}</span>
          {Number(quote.discount_pct) > 0 && (
            <span className="muted small" style={{ display: "block" }}>
              {t(lang, "mod.discount", { pct: Number(quote.discount_pct), full: money(quote.full_once_minor, quote.currency, lang) })}
            </span>
          )}
        </p>
      )}
      <label className="check" style={{ marginTop: 8 }}>
        <input type="checkbox" checked={accept} onChange={(e) => setAccept(e.target.checked)} />
        <span>
          {t(lang, "sv.offer")}{" "}
          <Link href={lang === "en" ? "/legal/nadzor-offer?lang=en" : "/legal/nadzor-offer"} target="_blank">
            {t(lang, "sv.offer.link")}
          </Link>
        </span>
      </label>
      <div className="row" style={{ marginTop: 8 }}>
        <button
          className={plan ? "secondary" : "primary"}
          disabled={busy || !accept || !(Number(areaNum) > 0)}
          onClick={() =>
            void run(() =>
              api(`/objects/${obj.id}/supervision`, {
                method: "POST",
                body: { tariff, billing, area_m2: areaNum, country: country.code, accept_offer: accept },
              }),
            )
          }
        >
          {plan ? t(lang, "sv.change") : t(lang, "sv.choose")}
        </button>
      </div>
    </div>
  );
}

/** «Свой объект»: строитель сам платит за ведение объекта своего клиента в системе. */
function BuilderOffer({
  obj,
  country,
  plan,
  lang,
  busy,
  run,
}: {
  obj: RepairObject;
  country: Country;
  plan: Plan | null;
  lang: Lang;
  busy: boolean;
  run: (fn: () => Promise<unknown>) => Promise<void>;
}) {
  const [accept, setAccept] = useState(false);
  const tr = country.tariffs.find((x) => x.code === "builder" && x.enabled);
  if (!tr) return <p className="muted">{t(lang, "sv.includes")}</p>;
  return (
    <div className="card choice">
      <b>{t(lang, "tariff.builder")}</b> · {tariffPrice(tr, country.currency, lang)}
      <p className="muted small">{t(lang, "tariff.builder.text")}</p>
      {!plan && (
        <>
          <label className="check">
            <input type="checkbox" checked={accept} onChange={(e) => setAccept(e.target.checked)} />
            <span>
              {t(lang, "sv.offer")}{" "}
              <Link href={lang === "en" ? "/legal/nadzor-offer?lang=en" : "/legal/nadzor-offer"} target="_blank">
                {t(lang, "sv.offer.link")}
              </Link>
            </span>
          </label>
          <button
            className="primary"
            disabled={busy || !accept}
            onClick={() =>
              void run(() =>
                api(`/objects/${obj.id}/supervision`, { method: "POST", body: { tariff: "builder", billing: "once", country: country.code, accept_offer: accept } }),
              )
            }
          >
            {t(lang, "sv.choose")}
          </button>
        </>
      )}
    </div>
  );
}

/** Наш приёмщик по желанию: разовый выезд или пакет, оплата сразу онлайн. */
function InspectorBuy({
  objectId,
  plan,
  country,
  lang,
  busy,
  run,
}: {
  objectId: string;
  plan: Plan;
  country: Country;
  lang: Lang;
  busy: boolean;
  run: (fn: () => Promise<unknown>) => Promise<void>;
}) {
  const insp = country.inspector;
  if (!insp) return null;
  const left = plan.visits_included - plan.visits_used;
  return (
    <div style={{ marginTop: 16 }}>
      <h3>{t(lang, "insp.title")}</h3>
      <p className="muted small">{t(lang, "insp.lead")}</p>
      {left > 0 && (
        <p className="ok">
          {t(lang, "insp.left", { n: left })} <Link href={`/objects/${objectId}#services`}>{t(lang, "insp.order")}</Link>
        </p>
      )}
      <div className="tariffs">
        {PACKS.map((p) => (
          <div key={p} className="card choice">
            <b>{t(lang, `insp.${p}` as Key)}</b>
            <span style={{ display: "block", marginTop: 4 }}>{majorMoney(insp[p], plan.currency, lang)}</span>
            <span className="muted small" style={{ display: "block", margin: "4px 0 8px" }}>
              {t(lang, `insp.${p}.text` as Key, { n: insp.all_visits })}
            </span>
            <button
              className="secondary small"
              disabled={busy}
              onClick={() =>
                void run(async () => {
                  const c = await api<Charge>(`/objects/${objectId}/supervision/visits`, { method: "POST", body: { pack: p } });
                  if (c.pay_url) location.assign(c.pay_url);
                })
              }
            >
              {t(lang, "insp.buy")}
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}

function Signals({ signals, lang }: { signals: Signal[]; lang: Lang }) {
  return (
    <div style={{ marginTop: 16 }}>
      <h3>{t(lang, "sig.title")}</h3>
      {signals.length === 0 ? (
        <p className="muted small">{t(lang, "sig.empty")}</p>
      ) : (
        <ul style={{ listStyle: "none", padding: 0, margin: 0 }}>
          {signals.map((s) => (
            <li key={s.stage_id} className="row between" style={{ padding: "6px 0", borderBottom: "1px solid var(--line, #e5e5e5)" }}>
              <Link href={`/stages/${s.stage_id}`}>
                {s.seq}. {s.title}
              </Link>
              <span className={`status status-${s.signal === "paid" ? "paid" : "planned"}`} style={sigStyle(s.signal)}>{t(lang, `sig.${s.signal}` as Key)}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** На странице этапа в модели надзора вместо «Денег этапа». */
export function DirectPayment({
  stage,
  access,
  onChanged,
}: {
  stage: { id: string; status: string };
  access: { is_customer: boolean; is_crew?: boolean; is_admin: boolean };
  onChanged: () => Promise<void>;
}) {
  const [lang] = useLang();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function run(path: string) {
    setBusy(true);
    setError(null);
    try {
      await api(path, { method: "POST" });
      await onChanged();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }
  const st = stage.status;
  return (
    <section className="card" id="money">
      <h2>{t(lang, "stage.direct.title")}</h2>
      <p className="muted">{t(lang, "stage.direct.lead")}</p>
      {st === "planned" ? (
        <>
          <p>{t(lang, "stage.direct.open.text")}</p>
          {(access.is_customer || access.is_crew || access.is_admin) && (
            <button className="primary" disabled={busy} onClick={() => void run(`/stages/${stage.id}/open`)}>
              {t(lang, "stage.direct.open")}
            </button>
          )}
        </>
      ) : st === "accepted" ? (
        <>
          <p className="ok">{t(lang, "stage.direct.pay")}</p>
          {access.is_customer && (
            <button className="primary" disabled={busy} onClick={() => void run(`/stages/${stage.id}/paid-direct`)}>
              {t(lang, "stage.direct.mark")}
            </button>
          )}
        </>
      ) : st === "paid" ? (
        <p className="ok">{t(lang, "stage.direct.done")}</p>
      ) : (
        <p className="error" role="status">
          {t(lang, "stage.direct.wait")}
        </p>
      )}
      <ErrorNote text={error} />
    </section>
  );
}

type CrmState = {
  subscription: { plan: CrmPlan; currency: string; price_minor: number; status: "trial" | "active" | "expired"; paid_until: string | null; charges: Charge[] } | null;
  nadzor_objects: number;
};

/** Подписка CRM в кабинете руководителя подрядчика. */
export function CrmSection({ orgId, orgName }: { orgId: string; orgName: string }) {
  const [lang, setLang] = useLang();
  const tariffs = useTariffs();
  const [state, setState] = useState<CrmState | null>(null);
  const [accept, setAccept] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setState(await api<CrmState>(`/organizations/${orgId}/crm`));
    } catch (err) {
      setError(errorText(err));
    }
  }, [orgId]);
  useEffect(() => {
    void load();
  }, [load]);

  async function run(fn: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      await load();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  const country = activeCountry(tariffs);
  if (!state || !country) return <section className="card" id="crm"><Loading /></section>;
  const sub = state.subscription;
  return (
    <section className="card" id="crm">
      <div className="row between">
        <h2>
          {t(lang, "crm.title")} · {orgName}
        </h2>
        <LangSwitch lang={lang} setLang={setLang} />
      </div>
      <p className="muted">{t(lang, "crm.lead")}</p>
      {sub && (
        <p>
          <b>
            {t(lang, "crm.current")}: {t(lang, `crm.${sub.plan}` as Key)}
          </b>{" "}
          ·{" "}
          {sub.status === "expired"
            ? t(lang, "crm.expired")
            : t(lang, sub.status === "trial" ? "crm.trial" : "crm.active", { date: sub.paid_until ? date(sub.paid_until, lang) : "" })}
          {state.nadzor_objects > 0 && <span className="muted small"> · {t(lang, "crm.nadzor_objects", { n: state.nadzor_objects })}</span>}
        </p>
      )}
      <div className="tariffs">
        {(["crew", "company", "pro"] as CrmPlan[]).map((p) => (
          <div key={p} className={sub?.plan === p ? "card choice active" : "card choice"}>
            <b>{t(lang, `crm.${p}` as Key)}</b>
            <span style={{ display: "block", marginTop: 4 }}>{t(lang, "crm.per_month", { price: majorMoney(country.crm[p], country.currency, lang) })}</span>
            <span className="muted small" style={{ display: "block", margin: "4px 0 8px" }}>
              {t(lang, `crm.${p}.text` as Key)}
            </span>
            {sub?.plan !== p && (
              <button
                className="secondary small"
                disabled={busy || !accept}
                onClick={() => void run(() => api(`/organizations/${orgId}/crm`, { method: "POST", body: { plan: p, country: country.code, accept_offer: accept } }))}
              >
                {sub ? t(lang, "crm.change") : t(lang, "crm.choose")}
              </button>
            )}
          </div>
        ))}
      </div>
      <label className="check" style={{ marginTop: 8 }}>
        <input type="checkbox" checked={accept} onChange={(e) => setAccept(e.target.checked)} />
        <span>
          {t(lang, "crm.offer")}{" "}
          <Link href={lang === "en" ? "/legal/crm-offer?lang=en" : "/legal/crm-offer"} target="_blank">
            {lang === "en" ? "Read the offer" : "Текст оферты"}
          </Link>
        </span>
      </label>
      {sub && (
        <div className="row" style={{ marginTop: 12 }}>
          <button
            className="primary"
            disabled={busy}
            onClick={() =>
              void run(async () => {
                const c = await api<Charge>(`/organizations/${orgId}/crm/pay`, { method: "POST" });
                if (c.pay_url) location.assign(c.pay_url);
              })
            }
          >
            {t(lang, "crm.pay", { amount: money(sub.price_minor, sub.currency, lang) })}
          </button>
        </div>
      )}
      {sub && sub.charges.length > 0 && (
        <details style={{ marginTop: 12 }}>
          <summary>{t(lang, "common.history")}</summary>
          <ul style={{ listStyle: "none", padding: 0, margin: 0 }}>
            {sub.charges.map((c) => (
              <li key={c.id} className="small">
                {date(c.created_at, lang)} · {money(c.amount_minor, c.currency, lang)} · {t(lang, `pay.status.${c.status}` as Key)}
              </li>
            ))}
          </ul>
        </details>
      )}
      <ErrorNote text={error} />
    </section>
  );
}
