"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { api, errorText } from "@/lib/api";
import { money } from "@/lib/i18n";

import { ErrorNote, Loading } from "../components";

type TariffCfg = { price_m2: number | string; min_price: number | string; visits: number; cameras: number };
type CountryCfg = {
  active: boolean;
  currency: string;
  locale: string;
  vat_pct: number | string;
  crm_vat_pct: number | string;
  duration_months: number;
  monthly_markup_pct: number | string;
  tariffs: Record<"start" | "standard" | "lux", TariffCfg>;
  crm: Record<"crew" | "company" | "pro", number | string>;
  crm_trial_days: number;
};
type Config = { countries: Record<string, CountryCfg> };
type Overview = {
  plans: { object_id: string; address: string; tariff: string; billing: string; currency: string; total_minor: number; paid_minor: number; status: string }[];
  subscriptions: { org_id: string; org_name: string; plan: string; currency: string; price_minor: number; status: string; paid_until: string | null }[];
  revenue: Record<string, number>;
};

const COUNTRY_NAMES: Record<string, string> = { RU: "Россия", KZ: "Казахстан", UZ: "Узбекистан", AE: "ОАЭ" };
const TARIFFS = [
  ["start", "Старт"],
  ["standard", "Стандарт"],
  ["lux", "Люкс"],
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
          Заказчик платит подрядчику напрямую, платформа берёт плату за надзор (за м², с НДС) и подписку CRM с подрядчика. Новые цены действуют для новых расчётов; уже
          выбранные тарифы не меняются. Страну включайте, когда готовы банк, юрлицо и эксперты на месте.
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
                <th>Тариф надзора</th>
                <th className="num">Цена за м², {c.currency}</th>
                <th className="num">Минимум за объект</th>
                <th className="num">Выездов эксперта</th>
                <th className="num">Камер</th>
              </tr>
            </thead>
            <tbody>
              {TARIFFS.map(([code, label]) => (
                <tr key={code}>
                  <td>{label}</td>
                  {(["price_m2", "min_price", "visits", "cameras"] as const).map((f) => (
                    <td key={f} className="num">
                      <input
                        className="small"
                        aria-label={`${label}: ${f}`}
                        inputMode="decimal"
                        value={String(c.tariffs[code][f])}
                        onChange={(e) =>
                          patch((x) => {
                            const v = num(e.target.value);
                            if (f === "visits" || f === "cameras") x.tariffs[code][f] = Number(v) || 0;
                            else x.tariffs[code][f] = v;
                          })
                        }
                        style={{ maxWidth: 120 }}
                      />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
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
