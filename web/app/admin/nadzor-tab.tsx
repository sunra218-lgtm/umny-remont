"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { api, errorText } from "@/lib/api";
import { money } from "@/lib/i18n";

import { ErrorNote, Loading } from "../components";

type TariffCode = "control" | "project" | "start" | "standard" | "lux" | "builder";
type TariffCfg = {
  price_m2: number | string;
  min_price: number | string;
  visits: number;
  cameras: number;
  base_price: number | string;
  included_m2: number | string;
  monthly_price: number | string | null;
  enabled: boolean;
};
type InspectorCfg = { one: number | string; final: number | string; pack3: number | string; all: number | string; all_visits: number };
type CountryCfg = {
  active: boolean;
  currency: string;
  locale: string;
  vat_pct: number | string;
  crm_vat_pct: number | string;
  duration_months: number;
  monthly_markup_pct: number | string;
  tariffs: Partial<Record<TariffCode, TariffCfg>>;
  crm: Record<"crew" | "company" | "pro", number | string>;
  crm_trial_days: number;
  inspector: InspectorCfg | null;
  module_discounts?: Record<string, number | string>;
};
type Config = { countries: Record<string, CountryCfg> };
type Overview = {
  plans: { object_id: string; address: string; tariff: string; billing: string; currency: string; total_minor: number; paid_minor: number; status: string }[];
  subscriptions: { org_id: string; org_name: string; plan: string; currency: string; price_minor: number; status: string; paid_until: string | null }[];
  revenue: Record<string, number>;
};

const COUNTRY_NAMES: Record<string, string> = { RU: "Россия", KZ: "Казахстан", UZ: "Узбекистан", AE: "ОАЭ" };
const TARIFFS = [
  ["control", "Контроль"],
  ["project", "Проект + Контроль"],
  ["start", "Надзор Старт"],
  ["standard", "Надзор Стандарт"],
  ["lux", "Надзор Люкс"],
  ["builder", "Строитель: «Свой объект»"],
] as const;
const MODULE_DISCOUNTS = [
  ["design", "Дизайн-проект (входит в «Проект + Контроль»)"],
  ["materials", "Материалы"],
  ["nadzor", "Контроль оплаты этапов"],
  ["inspector", "Выезды специалиста (входят в тарифы «Надзор»)"],
] as const;
const PACKS = [
  ["one", "Приёмка этапа"],
  ["final", "Финальная приёмка"],
  ["pack3", "Пакет «3 приёмки»"],
  ["all", "Пакет «Каждый этап»"],
] as const;
const TARIFF_FIELDS = [
  ["base_price", "Цена за объект"],
  ["included_m2", "Входит м²"],
  ["price_m2", "За м² (сверх)"],
  ["min_price", "Минимум"],
  ["monthly_price", "В месяц"],
  ["visits", "Выездов"],
  ["cameras", "Камер"],
] as const;
const PLANS = [
  ["crew", "Бригада"],
  ["company", "Компания"],
  ["pro", "Про"],
] as const;

/** Вкладка «Надзор и CRM»: цены по странам и сводка оплат. Цены сразу действуют для новых расчётов. */
export function NadzorTab() {
  const [cfg, setCfg] = useState<Config | null>(null);
  const [overview, setOverview] = useState<Overview | null>(null);
  const [country, setCountry] = useState("RU");
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    api<Config>("/admin/nadzor/config").then(setCfg, (err) => setError(errorText(err)));
    api<Overview>("/admin/nadzor/overview").then(setOverview, () => undefined);
  }, []);

  if (!cfg) return error ? <ErrorNote text={error} /> : <Loading />;
  const c = cfg.countries[country];

  function patch(fn: (c: CountryCfg) => void) {
    if (!cfg) return;
    const next: Config = JSON.parse(JSON.stringify(cfg));
    fn(next.countries[country]);
    setCfg(next);
    setSaved(false);
  }

  async function save() {
    setError(null);
    try {
      setCfg(await api<Config>("/admin/nadzor/config", { method: "PUT", body: cfg }));
      setSaved(true);
    } catch (err) {
      setError(errorText(err));
    }
  }

  const num = (v: string) => v.replace(",", ".");
  return (
    <>
      <section className="card">
        <h2>Модель «Надзор + CRM»: тарифы</h2>
        <p className="muted">
          Заказчик платит подрядчику напрямую, платформа берёт плату за тариф (с НДС), выезды приёмщика и подписку CRM с подрядчика. Цена тарифа = цена за объект + (площадь − входит
          м²) × цена за м², но не меньше минимума. «В месяц» — фиксированный платёж при помесячной оплате; пусто — разовая цена плюс наценка. Новые цены действуют для новых
          расчётов; уже выбранные тарифы не меняются. Страну включайте, когда готовы банк, юрлицо и приёмщики на месте.
        </p>
        <div className="tabs" role="tablist" aria-label="Страна">
          {Object.keys(cfg.countries).map((code) => (
            <button key={code} role="tab" aria-selected={code === country} className={code === country ? "tab active" : "tab"} onClick={() => setCountry(code)}>
              {COUNTRY_NAMES[code] ?? code} {cfg.countries[code].active ? "● включена" : "○ выключена"}
            </button>
          ))}
        </div>
        <div className="grid2">
          <label className="check">
            <input type="checkbox" checked={c.active} onChange={(e) => patch((x) => void (x.active = e.target.checked))} />
            <span>Страна включена (заказчики видят и могут оплатить)</span>
          </label>
          <div>
            <label>Валюта и язык</label>
            <p>
              {c.currency} · {c.locale}
            </p>
          </div>
          <div>
            <label htmlFor="vat">НДС на надзор, %</label>
            <input id="vat" inputMode="decimal" value={String(c.vat_pct)} onChange={(e) => patch((x) => void (x.vat_pct = num(e.target.value)))} />
          </div>
          <div>
            <label htmlFor="crmvat">НДС на CRM, %</label>
            <input id="crmvat" inputMode="decimal" value={String(c.crm_vat_pct)} onChange={(e) => patch((x) => void (x.crm_vat_pct = num(e.target.value)))} />
          </div>
          <div>
            <label htmlFor="months">Помесячная оплата: число платежей</label>
            <input id="months" inputMode="numeric" value={String(c.duration_months)} onChange={(e) => patch((x) => void (x.duration_months = Number(e.target.value) || 1))} />
          </div>
          <div>
            <label htmlFor="markup">Наценка за помесячную оплату, %</label>
            <input id="markup" inputMode="decimal" value={String(c.monthly_markup_pct)} onChange={(e) => patch((x) => void (x.monthly_markup_pct = num(e.target.value)))} />
          </div>
        </div>
        <div className="table-wrap" style={{ marginTop: 12 }}>
          <table>
            <thead>
              <tr>
                <th>Тариф</th>
                <th>Включён</th>
                {TARIFF_FIELDS.map(([f, label]) => (
                  <th key={f} className="num">
                    {label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {TARIFFS.map(([code, label]) => {
                const tr = c.tariffs[code];
                if (!tr) return null;
                return (
                  <tr key={code}>
                    <td>{label}</td>
                    <td>
                      <input type="checkbox" aria-label={`${label}: включён`} checked={tr.enabled} onChange={(e) => patch((x) => void (x.tariffs[code]!.enabled = e.target.checked))} />
                    </td>
                    {TARIFF_FIELDS.map(([f, flabel]) => (
                      <td key={f} className="num">
                        <input
                          className="small"
                          aria-label={`${label}: ${flabel}`}
                          inputMode="decimal"
                          value={tr[f] === null ? "" : String(tr[f])}
                          onChange={(e) =>
                            patch((x) => {
                              const t = x.tariffs[code]!;
                              const v = num(e.target.value);
                              if (f === "visits" || f === "cameras") t[f] = Number(v) || 0;
                              else if (f === "monthly_price") t[f] = v.trim() === "" ? null : v;
                              else t[f] = v;
                            })
                          }
                          style={{ maxWidth: 100 }}
                        />
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {c.inspector && (
          <>
            <h3 style={{ marginTop: 12 }}>Наш приёмщик (по желанию заказчика), {c.currency}</h3>
            <div className="grid2">
              {PACKS.map(([code, label]) => (
                <div key={code}>
                  <label htmlFor={`insp-${code}`}>{label}</label>
                  <input id={`insp-${code}`} inputMode="decimal" value={String(c.inspector![code])} onChange={(e) => patch((x) => void (x.inspector![code] = num(e.target.value)))} />
                </div>
              ))}
              <div>
                <label htmlFor="insp-all-visits">Выездов в пакете «Каждый этап»</label>
                <input id="insp-all-visits" inputMode="numeric" value={String(c.inspector.all_visits)} onChange={(e) => patch((x) => void (x.inspector!.all_visits = Number(e.target.value) || 2))} />
              </div>
            </div>
          </>
        )}
        <h3 style={{ marginTop: 12 }}>Скидка за выключенный модуль, % от цены тарифа</h3>
        <p className="muted small">
          Модули включает заказчик на объекте (например, клиента привёл дизайнер — «Дизайн» выключен). Скидка действует, только если модуль входит в тариф;
          вместе не больше 80 %.
        </p>
        <div className="grid2">
          {MODULE_DISCOUNTS.map(([code, label]) => (
            <div key={code}>
              <label htmlFor={`md-${code}`}>{label}</label>
              <input
                id={`md-${code}`}
                inputMode="decimal"
                value={String(c.module_discounts?.[code] ?? "")}
                onChange={(e) => patch((x) => void (x.module_discounts = { ...(x.module_discounts ?? {}), [code]: num(e.target.value) }))}
              />
            </div>
          ))}
        </div>
        <div className="grid2" style={{ marginTop: 12 }}>
          {PLANS.map(([code, label]) => (
            <div key={code}>
              <label htmlFor={`crm-${code}`}>
                CRM «{label}», {c.currency} в месяц
              </label>
              <input id={`crm-${code}`} inputMode="decimal" value={String(c.crm[code])} onChange={(e) => patch((x) => void (x.crm[code] = num(e.target.value)))} />
            </div>
          ))}
          <div>
            <label htmlFor="trial">Пробный период CRM, дней</label>
            <input id="trial" inputMode="numeric" value={String(c.crm_trial_days)} onChange={(e) => patch((x) => void (x.crm_trial_days = Number(e.target.value) || 0))} />
          </div>
        </div>
        <div className="row" style={{ marginTop: 12 }}>
          <button className="primary" onClick={() => void save()}>
            Сохранить тарифы
          </button>
          {saved && <span className="ok">Сохранено</span>}
        </div>
        <ErrorNote text={error} />
      </section>

      {overview && (
        <section className="card">
          <h2>Оплаты платформе</h2>
          <p>
            Получено:{" "}
            {Object.keys(overview.revenue).length === 0
              ? "пока ничего"
              : Object.entries(overview.revenue)
                  .map(([cur, v]) => money(v, cur, "ru"))
                  .join(" · ")}
          </p>
          <h3>Объекты на надзоре</h3>
          {overview.plans.length === 0 ? (
            <p className="muted">Пока нет.</p>
          ) : (
            <ul className="plain">
              {overview.plans.map((p) => (
                <li key={p.object_id} className="small">
                  <Link href={`/objects/${p.object_id}`}>{p.address}</Link> · {TARIFFS.find((t) => t[0] === p.tariff)?.[1]} ·{" "}
                  {p.billing === "monthly" ? "помесячно" : "разово"} · оплачено {money(p.paid_minor, p.currency, "ru")} из {money(p.total_minor, p.currency, "ru")}
                </li>
              ))}
            </ul>
          )}
          <h3>Подписки CRM</h3>
          {overview.subscriptions.length === 0 ? (
            <p className="muted">Пока нет.</p>
          ) : (
            <ul className="plain">
              {overview.subscriptions.map((s) => (
                <li key={s.org_id} className="small">
                  {s.org_name} · {PLANS.find((x) => x[0] === s.plan)?.[1]} · {money(s.price_minor, s.currency, "ru")}/мес ·{" "}
                  {s.status === "trial" ? "пробный период" : s.status === "active" ? "оплачена" : "закончилась"}
                  {s.paid_until && ` до ${new Date(s.paid_until).toLocaleDateString("ru-RU")}`}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </>
  );
}
