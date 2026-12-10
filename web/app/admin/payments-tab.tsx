"use client";

import { useEffect, useState, type FormEvent } from "react";

import { api, errorText } from "@/lib/api";

import { ErrorNote, Loading } from "../components";

type Settings = {
  on: boolean;
  mode: "test" | "live";
  test_terminal: string;
  live_terminal: string;
  receipts: boolean;
  taxation: "osn" | "usn_income" | "usn_income_outcome" | "esn" | "patent";
  vat: "none" | "vat0" | "vat5" | "vat7" | "vat10" | "vat20" | "vat22";
  ffd: "1.05" | "1.2";
};

type Out = {
  settings: Settings;
  test_password_set: boolean;
  live_password_set: boolean;
  active: "tbank-test" | "tbank-live" | "server";
  webhook_url: string;
  success_url: string;
  fail_url: string;
};

type Check = { ok: boolean; text: string };

const TAXATION: [Settings["taxation"], string][] = [
  ["usn_income", "УСН «Доходы»"],
  ["usn_income_outcome", "УСН «Доходы минус расходы»"],
  ["osn", "ОСН (общая)"],
  ["patent", "Патент"],
  ["esn", "ЕСХН"],
];

const VAT: [Settings["vat"], string][] = [
  ["none", "Без НДС"],
  ["vat0", "НДС 0 %"],
  ["vat5", "НДС 5 %"],
  ["vat7", "НДС 7 %"],
  ["vat10", "НДС 10 %"],
  ["vat20", "НДС 20 %"],
  ["vat22", "НДС 22 %"],
];

const ACTIVE: Record<Out["active"], string> = {
  "tbank-test": "Т-Банк, тестовый терминал (деньги не списываются)",
  "tbank-live": "Т-Банк, боевой терминал (настоящие деньги)",
  server: "имитация банка: тестовая страница оплаты без настоящих денег",
};

/** Вкладка «Оплата»: терминал Т-Банка для оплаты тарифов, выездов, пакетов дизайна и CRM. */
export function PaymentsTab() {
  const [data, setData] = useState<Out | null>(null);
  const [form, setForm] = useState<Settings | null>(null);
  const [testPassword, setTestPassword] = useState("");
  const [livePassword, setLivePassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [check, setCheck] = useState<Record<string, Check>>({});

  function load(d: Out) {
    setData(d);
    setForm(d.settings);
    setTestPassword("");
    setLivePassword("");
  }

  useEffect(() => {
    api<Out>("/admin/payments/tbank")
      .then(load)
      .catch((err) => setError(errorText(err)));
  }, []);

  async function send(body: Record<string, unknown>, message: string) {
    setSaving(true);
    setError(null);
    setDone(null);
    try {
      load(await api<Out>("/admin/payments/tbank", { method: "PUT", body }));
      setDone(message);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
    }
  }

  async function save(e: FormEvent) {
    e.preventDefault();
    if (!form) return;
    setCheck({});
    await send(
      { ...form, test_password: testPassword.trim() || null, live_password: livePassword.trim() || null },
      "Сохранено. Новые счета пойдут по этим настройкам сразу.",
    );
  }

  async function runCheck(mode: "test" | "live") {
    setError(null);
    try {
      const c = await api<Check>(`/admin/payments/tbank/check/${mode}`, { method: "POST" });
      setCheck((old) => ({ ...old, [mode]: c }));
    } catch (err) {
      setError(errorText(err));
    }
  }

  if (!data || !form) return error ? <ErrorNote text={error} /> : <Loading />;
  const set = <K extends keyof Settings>(k: K, v: Settings[K]) => setForm({ ...form, [k]: v });
  const liveReady = Boolean(form.live_terminal && (data.live_password_set || livePassword));

  return (
    <form onSubmit={save}>
      <ErrorNote text={error} />
      {done && <p className="devnote">{done}</p>}

      <div className="card" style={{ marginBottom: 16 }}>
        <div className="row between">
          <h2 style={{ margin: 0 }}>Оплата через Т-Банк: {data.settings.on ? "включена" : "выключена"}</h2>
          <button
            type="button"
            className="secondary small"
            disabled={saving}
            onClick={() =>
              void send(
                { ...data.settings, on: !data.settings.on },
                data.settings.on ? "Оплата через Т-Банк выключена." : "Оплата через Т-Банк включена.",
              )
            }
          >
            {data.settings.on ? "Выключить" : "Включить"}
          </button>
        </div>
        <p className="muted" style={{ margin: "8px 0 0" }}>
          Новые счета сейчас идут через: <b>{ACTIVE[data.active]}</b>.
          {data.settings.on && data.active === "server" && " Оплата включена, но для выбранного режима не введены терминал и пароль."}
        </p>
        <p className="muted small" style={{ margin: "8px 0 0" }}>
          Это оплата наших услуг: тарифы сервиса и надзора, выезды приёмщика, пакеты дизайна, подписка CRM. Деньги приходят на
          расчётный счёт сразу. Уже выставленные счета оплачиваются там, где их выставили.
        </p>
      </div>

      <div className="ai-grid">
        <section className="card">
          <h3 style={{ marginTop: 0 }}>Режим</h3>
          <label className="ai-option">
            <input type="radio" name="mode" checked={form.mode === "test"} onChange={() => set("mode", "test")} />
            Тестовый терминал: проверяем оплату тестовой картой, деньги не списываются
          </label>
          <label className="ai-option">
            <input
              type="radio"
              name="mode"
              checked={form.mode === "live"}
              disabled={!liveReady}
              onChange={() => set("mode", "live")}
            />
            Боевой терминал: клиенты платят настоящими деньгами
          </label>
          {!liveReady && <p className="muted small">Боевой режим откроется, когда введёте боевой терминал и пароль.</p>}
        </section>

        <section className="card">
          <h3 style={{ marginTop: 0 }}>Тестовый терминал</h3>
          <label>
            Терминал (TerminalKey, оканчивается на DEMO)
            <input
              value={form.test_terminal}
              autoComplete="off"
              onChange={(e) => set("test_terminal", e.target.value.trim())}
            />
          </label>
          <label>
            Пароль {data.test_password_set && <span className="muted small">(введён; оставьте пустым, чтобы не менять)</span>}
            <input
              type="password"
              value={testPassword}
              autoComplete="new-password"
              onChange={(e) => setTestPassword(e.target.value)}
            />
          </label>
          <div className="row">
            <button type="button" className="secondary small" onClick={() => void runCheck("test")}>
              Проверить ключи
            </button>
            {data.test_password_set && (
              <button
                type="button"
                className="secondary small"
                disabled={saving}
                onClick={() => void send({ ...data.settings, clear_test_password: true }, "Пароль тестового терминала удалён.")}
              >
                Удалить пароль
              </button>
            )}
          </div>
          {check.test && <p className={check.test.ok ? "devnote" : "error"}>{check.test.text}</p>}
        </section>

        <section className="card">
          <h3 style={{ marginTop: 0 }}>Боевой терминал</h3>
          <label>
            Терминал (TerminalKey)
            <input
              value={form.live_terminal}
              autoComplete="off"
              onChange={(e) => set("live_terminal", e.target.value.trim())}
            />
          </label>
          <label>
            Пароль {data.live_password_set && <span className="muted small">(введён; оставьте пустым, чтобы не менять)</span>}
            <input
              type="password"
              value={livePassword}
              autoComplete="new-password"
              onChange={(e) => setLivePassword(e.target.value)}
            />
          </label>
          <div className="row">
            <button type="button" className="secondary small" onClick={() => void runCheck("live")}>
              Проверить ключи
            </button>
            {data.live_password_set && (
              <button
                type="button"
                className="secondary small"
                disabled={saving}
                onClick={() => void send({ ...data.settings, clear_live_password: true }, "Пароль боевого терминала удалён.")}
              >
                Удалить пароль
              </button>
            )}
          </div>
          {check.live && <p className={check.live.ok ? "devnote" : "error"}>{check.live.text}</p>}
        </section>

        <section className="card">
          <h3 style={{ marginTop: 0 }}>Чеки (54-ФЗ)</h3>
          <label className="ai-option">
            <input type="checkbox" checked={form.receipts} onChange={(e) => set("receipts", e.target.checked)} />
            Передавать чек в онлайн-кассу Т-Банка
          </label>
          <p className="muted small">
            Включайте, когда в личном кабинете Т-Банка подключена онлайн-касса. Без кассы банк не примет счёт с чеком. Чек
            приходит клиенту СМС на телефон, с которым он вошёл.
          </p>
          <label>
            Система налогообложения
            <select value={form.taxation} onChange={(e) => set("taxation", e.target.value as Settings["taxation"])}>
              {TAXATION.map(([k, label]) => (
                <option key={k} value={k}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label>
            НДС в чеке
            <select value={form.vat} onChange={(e) => set("vat", e.target.value as Settings["vat"])}>
              {VAT.map(([k, label]) => (
                <option key={k} value={k}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label>
            Версия формата чека (ФФД) — как в настройках кассы
            <select value={form.ffd} onChange={(e) => set("ffd", e.target.value as Settings["ffd"])}>
              <option value="1.05">1.05</option>
              <option value="1.2">1.2</option>
            </select>
          </label>
        </section>
      </div>

      <section className="card">
        <h3 style={{ marginTop: 0 }}>Что указать в личном кабинете Т-Банка</h3>
        <p className="muted small">В настройках терминала (вкладка «Терминал»):</p>
        <ul className="small">
          <li>
            Уведомления — «По протоколу HTTP», адрес: <code>{data.webhook_url}</code>
          </li>
          <li>
            Страница успешной оплаты и страница ошибки: <code>{data.success_url}</code>
          </li>
        </ul>
        <p className="muted small">
          Адреса возврата сайт всё равно передаёт банку в каждом счёте, поэтому клиент вернётся на свою страницу оплаты.
        </p>
      </section>

      <div className="row">
        <button className="primary" disabled={saving}>
          Сохранить
        </button>
      </div>
    </form>
  );
}
