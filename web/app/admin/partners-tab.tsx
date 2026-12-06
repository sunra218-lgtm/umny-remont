"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { api, errorText } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { money } from "@/lib/i18n";

import { ErrorNote, Loading } from "../components";

type Config = {
  enabled: boolean;
  rate_pct: string | number;
  months: number;
  hold_days: number;
  cookie_days: number;
  code_days: number;
  min_payout_rub: number;
  realtor_free_objects: number;
  builder_first_free: boolean;
  builder_first_free_limit: number;
};
type Totals = { currency: string; pending_minor: number; approved_minor: number; paid_minor: number };
type Row = {
  id: string;
  name: string;
  phone: string;
  code: string;
  kind: string;
  status: "active" | "blocked";
  rate_pct: string | null;
  months: number | null;
  admin_note: string | null;
  created_at: string;
  clients: number;
  flagged: number;
  totals: Totals[];
  has_details: boolean;
};
type Reward = {
  id: string;
  client: string;
  kind: "accrual" | "clawback";
  purpose: string;
  currency: string;
  base_minor: number;
  rate_pct: string;
  amount_minor: number;
  status: string;
  available_at: string;
  created_at: string;
  cancel_reason: string | null;
  can_approve: boolean;
  flagged: boolean;
};
type Referral = { id: string; client: string; source: string; created_at: string; reward_until: string; status: string; flagged: boolean };
type Payout = { id: string; currency: string; amount_minor: number; paid_at: string; reference: string | null; receipt: string | null; note: string | null };
type Detail = {
  row: Row;
  partner: {
    rate_pct: string;
    months: number;
    details: {
      payee_type: string | null;
      payee_name: string | null;
      payee_inn: string | null;
      bank_name: string | null;
      bank_bik: string | null;
      bank_account: string | null;
      payout_email: string | null;
      consent_at: string | null;
    };
  };
  referrals: Referral[];
  rewards: Reward[];
  payouts: Payout[];
};
type Flagged = { id: string; code: string; client: string; created_at: string; flag_reason: string | null };

const KIND: Record<string, string> = { realtor: "Риэлтор", builder: "Строитель", designer: "Дизайнер", other: "Другое" };
const PAYEE: Record<string, string> = { self_employed: "Самозанятый", ip: "ИП", company: "Организация" };
const SOURCE: Record<string, string> = { link: "по ссылке", code: "ввёл код", admin: "вручную" };
const STATUS: Record<string, string> = { pending: "ждёт", approved: "к выплате", paid: "выплачено", cancelled: "отменено" };

function totalsText(totals: Totals[], key: keyof Omit<Totals, "currency">): string {
  const parts = totals.filter((t) => t[key] !== 0).map((t) => money(t[key], t.currency, "ru"));
  return parts.length ? parts.join(" + ") : "—";
}

export function PartnersTab() {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setRows(await api<Row[]>("/admin/partners"));
    } catch (err) {
      setError(errorText(err));
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);

  return (
    <>
      <ConfigCard />
      <FlaggedCard onChanged={load} />
      <RewardsCard onChanged={load} />
      <section className="card">
        <h2>Партнёры</h2>
        <p className="muted small">
          Партнёр получает ссылку moonra.pro/r/КОД. Выплаты делаете сами переводом по реквизитам, затем отмечаете здесь — партнёр видит это в кабинете.
        </p>
        <ErrorNote text={error} />
        {!rows ? (
          <Loading />
        ) : rows.length === 0 ? (
          <p className="muted">Партнёров пока нет. Они подключаются сами на странице «Партнёрам» в кабинете.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Партнёр</th>
                  <th>Код</th>
                  <th>Кто</th>
                  <th>Клиенты</th>
                  <th>Ждёт</th>
                  <th>К выплате</th>
                  <th>Выплачено</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td>
                      {r.name || "Без имени"}
                      <div className="muted small">{r.phone}</div>
                      {r.status === "blocked" && <span className="badge">заблокирован</span>}
                      {r.rate_pct !== null && <span className="badge">{Number(r.rate_pct)}%</span>}
                    </td>
                    <td>{r.code}</td>
                    <td>{KIND[r.kind] ?? r.kind}</td>
                    <td>
                      {r.clients}
                      {r.flagged > 0 && <span className="badge">проверить: {r.flagged}</span>}
                    </td>
                    <td>{totalsText(r.totals, "pending_minor")}</td>
                    <td>
                      <b>{totalsText(r.totals, "approved_minor")}</b>
                      {!r.has_details && r.totals.some((t) => t.approved_minor > 0) && <div className="muted small">нет реквизитов</div>}
                    </td>
                    <td>{totalsText(r.totals, "paid_minor")}</td>
                    <td>
                      <button type="button" className="secondary small" onClick={() => setOpen(open === r.id ? null : r.id)}>
                        {open === r.id ? "Свернуть" : "Открыть"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {open && <PartnerCard id={open} onChanged={load} />}
    </>
  );
}

function ConfigCard() {
  const [cfg, setCfg] = useState<Config | null>(null);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<Config>("/admin/partners/config").then(setCfg, (err) => setError(errorText(err)));
  }, []);
  if (!cfg) return <section className="card"><Loading /><ErrorNote text={error} /></section>;

  const num = (k: keyof Config) => (
    <input type="number" min={0} value={String(cfg[k])} onChange={(e) => { setCfg({ ...cfg, [k]: e.target.value }); setSaved(false); }} />
  );

  async function save(e: FormEvent) {
    e.preventDefault();
    if (!cfg) return;
    setError(null);
    try {
      setCfg(
        await api<Config>("/admin/partners/config", {
          method: "PUT",
          body: {
            ...cfg,
            months: Number(cfg.months),
            hold_days: Number(cfg.hold_days),
            cookie_days: Number(cfg.cookie_days),
            code_days: Number(cfg.code_days),
            min_payout_rub: Number(cfg.min_payout_rub),
            realtor_free_objects: Number(cfg.realtor_free_objects),
            builder_first_free_limit: Number(cfg.builder_first_free_limit),
          },
        }),
      );
      setSaved(true);
    } catch (err) {
      setError(errorText(err));
    }
  }

  return (
    <section className="card">
      <h2>Условия партнёрской программы</h2>
      <p className="muted small">
        Вознаграждение считается только с оплат услуг moonra (тарифы, приёмщик, CRM), не с денег за ремонт. Новые условия действуют для новых оплат; у
        партнёра можно задать свой процент в его карточке.
      </p>
      <form onSubmit={save} className="grid2">
        <label className="check" style={{ gridColumn: "1 / -1" }}>
          <input type="checkbox" checked={cfg.enabled} onChange={(e) => { setCfg({ ...cfg, enabled: e.target.checked }); setSaved(false); }} />
          <span>Программа включена (новые партнёры и клиенты принимаются)</span>
        </label>
        <div>
          <label>Процент от оплат клиента, %</label>
          {num("rate_pct")}
        </div>
        <div>
          <label>Срок начислений, месяцев</label>
          {num("months")}
        </div>
        <div>
          <label>Ожидание до подтверждения (срок на возврат), дней</label>
          {num("hold_days")}
        </div>
        <div>
          <label>Ввести код можно в течение, дней после регистрации</label>
          {num("code_days")}
        </div>
        <div>
          <label>Минимальная выплата, ₽</label>
          {num("min_payout_rub")}
        </div>
        <div>
          <label>Риэлторам: бесплатных визуализаций (объектов в месяц)</label>
          {num("realtor_free_objects")}
        </div>
        <label className="check">
          <input type="checkbox" checked={cfg.builder_first_free} onChange={(e) => { setCfg({ ...cfg, builder_first_free: e.target.checked }); setSaved(false); }} />
          <span>Строителям: первый «Свой объект» бесплатно</span>
        </label>
        <div>
          <label>Для скольких первых бригад</label>
          {num("builder_first_free_limit")}
        </div>
        <div className="row" style={{ gridColumn: "1 / -1" }}>
          <button type="submit" className="primary">
            Сохранить условия
          </button>
          {saved && <span className="ok">Сохранено</span>}
        </div>
      </form>
      <ErrorNote text={error} />
    </section>
  );
}

function FlaggedCard({ onChanged }: { onChanged: () => Promise<void> }) {
  const [items, setItems] = useState<Flagged[]>([]);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(async () => {
    try {
      setItems(await api<Flagged[]>("/admin/partners-flagged"));
    } catch (err) {
      setError(errorText(err));
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);
  if (items.length === 0 && !error) return null;

  async function review(id: string, decision: "confirm" | "reject") {
    try {
      await api(`/admin/partners-referrals/${id}/review`, { method: "POST", body: { decision } });
      await load();
      await onChanged();
    } catch (err) {
      setError(errorText(err));
    }
  }

  return (
    <section className="card">
      <h2>Проверить привязки</h2>
      <p className="muted small">
        Клиент зарегистрировался с того же интернет-адреса, что и партнёр. Возможно, это сам партнёр с другим номером. Пока не решите, начисления по этому
        клиенту не подтверждаются.
      </p>
      <ErrorNote text={error} />
      <ul className="list">
        {items.map((f) => (
          <li key={f.id}>
            <div>
              <b>{f.client}</b>
              <div className="muted small">
                партнёр {f.code} · {formatDate(f.created_at)} · {f.flag_reason}
              </div>
            </div>
            <div className="row" style={{ gap: 8 }}>
              <button type="button" className="secondary small" onClick={() => void review(f.id, "confirm")}>
                Всё в порядке
              </button>
              <button type="button" className="secondary small" onClick={() => void review(f.id, "reject")}>
                Отклонить
              </button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

function RewardsCard({ onChanged }: { onChanged: () => Promise<void> }) {
  const [items, setItems] = useState<Reward[] | null>(null);
  const [cancelId, setCancelId] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [note, setNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(async () => {
    try {
      setItems(await api<Reward[]>("/admin/partners-rewards?status=pending"));
    } catch (err) {
      setError(errorText(err));
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);
  if (!items) return null;
  const ready = items.filter((r) => r.can_approve);

  async function approveAll() {
    setError(null);
    try {
      const r = await api<{ approved: number }>("/admin/partners-rewards/approve", { method: "POST", body: { ids: ready.map((x) => x.id) } });
      setNote(`Подтверждено: ${r.approved}`);
      await load();
      await onChanged();
    } catch (err) {
      setError(errorText(err));
    }
  }

  async function cancel(id: string) {
    setError(null);
    try {
      await api(`/admin/partners-rewards/${id}/cancel`, { method: "POST", body: { reason } });
      setCancelId(null);
      setReason("");
      await load();
      await onChanged();
    } catch (err) {
      setError(errorText(err));
    }
  }

  return (
    <section className="card">
      <div className="row between">
        <h2>Начисления на подтверждение · {items.length}</h2>
        <button type="button" className="primary" disabled={ready.length === 0} onClick={() => void approveAll()}>
          Подтвердить готовые ({ready.length})
        </button>
      </div>
      <p className="muted small">Готовы те, у которых прошёл срок на возврат и клиент не на проверке. Подтверждённые переходят «к выплате».</p>
      {note && <p className="ok">{note}</p>}
      <ErrorNote text={error} />
      {items.length === 0 ? (
        <p className="muted">Новых начислений нет.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Дата</th>
                <th>Клиент</th>
                <th>Услуга</th>
                <th>Оплата</th>
                <th>Начислено</th>
                <th>Можно с</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {items.map((r) => (
                <tr key={r.id}>
                  <td>{formatDate(r.created_at)}</td>
                  <td>
                    {r.client}
                    {r.flagged && <span className="badge">на проверке</span>}
                  </td>
                  <td className="small">{r.purpose}</td>
                  <td>
                    {money(r.base_minor, r.currency, "ru")} · {Number(r.rate_pct)}%
                  </td>
                  <td>
                    <b>{money(r.amount_minor, r.currency, "ru")}</b>
                  </td>
                  <td>{r.can_approve ? "готово" : formatDate(r.available_at)}</td>
                  <td>
                    {cancelId === r.id ? (
                      <div className="row" style={{ gap: 4 }}>
                        <input placeholder="Причина" value={reason} onChange={(e) => setReason(e.target.value)} />
                        <button type="button" className="secondary small" disabled={reason.trim().length < 3} onClick={() => void cancel(r.id)}>
                          Отменить
                        </button>
                      </div>
                    ) : (
                      <button type="button" className="link" onClick={() => setCancelId(r.id)}>
                        Отменить
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function PartnerCard({ id, onChanged }: { id: string; onChanged: () => Promise<void> }) {
  const [d, setD] = useState<Detail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [rate, setRate] = useState("");
  const [months, setMonths] = useState("");
  const [note, setNote] = useState("");
  const [phone, setPhone] = useState("");
  const [pay, setPay] = useState({ currency: "RUB", reference: "", receipt: "", note: "" });

  const load = useCallback(async () => {
    try {
      const data = await api<Detail>(`/admin/partners/${id}`);
      setD(data);
      setRate(data.row.rate_pct === null ? "" : String(Number(data.row.rate_pct)));
      setMonths(data.row.months === null ? "" : String(data.row.months));
      setNote(data.row.admin_note ?? "");
    } catch (err) {
      setError(errorText(err));
    }
  }, [id]);
  useEffect(() => {
    void load();
  }, [load]);

  async function run(fn: () => Promise<unknown>) {
    setError(null);
    try {
      await fn();
      await load();
      await onChanged();
    } catch (err) {
      setError(errorText(err));
    }
  }

  if (!d) return <section className="card"><Loading /><ErrorNote text={error} /></section>;
  const det = d.partner.details;
  const toPay = d.row.totals.filter((t) => t.approved_minor > 0);
  return (
    <section className="card">
      <h2>
        {d.row.name || "Без имени"} · {d.row.code}
      </h2>
      <p className="muted small">
        {d.row.phone} · {KIND[d.row.kind] ?? d.row.kind} · с {formatDate(d.row.created_at)} · условия: {Number(d.partner.rate_pct)}% на {d.partner.months} мес.
      </p>
      <ErrorNote text={error} />

      <h3>Условия и статус</h3>
      <div className="grid2">
        <div>
          <label>Свой процент (пусто — общий)</label>
          <input type="number" min={0} max={50} value={rate} onChange={(e) => setRate(e.target.value)} />
        </div>
        <div>
          <label>Свой срок, месяцев (пусто — общий)</label>
          <input type="number" min={1} max={120} value={months} onChange={(e) => setMonths(e.target.value)} />
        </div>
        <div style={{ gridColumn: "1 / -1" }}>
          <label>Заметка (видите только вы)</label>
          <input value={note} onChange={(e) => setNote(e.target.value)} />
        </div>
      </div>
      <div className="row" style={{ gap: 8, marginTop: 8 }}>
        <button
          type="button"
          className="primary"
          onClick={() =>
            void run(() =>
              api(`/admin/partners/${id}`, {
                method: "PATCH",
                body: { rate_pct: rate === "" ? null : rate, months: months === "" ? null : Number(months), admin_note: note || null },
              }),
            )
          }
        >
          Сохранить
        </button>
        <button
          type="button"
          className="secondary"
          onClick={() => void run(() => api(`/admin/partners/${id}`, { method: "PATCH", body: { status: d.row.status === "active" ? "blocked" : "active" } }))}
        >
          {d.row.status === "active" ? "Заблокировать" : "Разблокировать"}
        </button>
      </div>

      <h3>Реквизиты для выплат</h3>
      {det.consent_at ? (
        <p>
          {PAYEE[det.payee_type ?? ""] ?? ""} {det.payee_name}, ИНН {det.payee_inn}
          <br />
          {det.bank_name ? `${det.bank_name}, ` : ""}БИК {det.bank_bik}, счёт {det.bank_account}
          {det.payout_email ? ` · ${det.payout_email}` : ""}
          <br />
          <span className="muted small">Согласие на обработку данных: {formatDate(det.consent_at)}</span>
        </p>
      ) : (
        <p className="muted">Партнёр ещё не заполнил реквизиты в своём кабинете — выплатить нельзя.</p>
      )}

      <h3>Отметить выплату</h3>
      {toPay.length === 0 ? (
        <p className="muted">Подтверждённых начислений к выплате нет.</p>
      ) : (
        <>
          <p>
            К выплате: <b>{toPay.map((t) => money(t.approved_minor, t.currency, "ru")).join(" + ")}</b>. Сначала переведите деньги по реквизитам, потом
            отметьте здесь.
          </p>
          <div className="grid2">
            <div>
              <label>Валюта</label>
              <select value={pay.currency} onChange={(e) => setPay({ ...pay, currency: e.target.value })}>
                {toPay.map((t) => (
                  <option key={t.currency}>{t.currency}</option>
                ))}
              </select>
            </div>
            <div>
              <label>Номер платёжки или перевода</label>
              <input value={pay.reference} onChange={(e) => setPay({ ...pay, reference: e.target.value })} />
            </div>
            <div>
              <label>Чек самозанятого (номер или ссылка)</label>
              <input value={pay.receipt} onChange={(e) => setPay({ ...pay, receipt: e.target.value })} />
            </div>
            <div>
              <label>Комментарий</label>
              <input value={pay.note} onChange={(e) => setPay({ ...pay, note: e.target.value })} />
            </div>
          </div>
          <button
            type="button"
            className="primary"
            style={{ marginTop: 8 }}
            disabled={!det.consent_at}
            onClick={() =>
              void run(() =>
                api(`/admin/partners/${id}/payouts`, {
                  method: "POST",
                  body: { currency: pay.currency, reference: pay.reference || null, receipt: pay.receipt || null, note: pay.note || null },
                }),
              )
            }
          >
            Выплачено
          </button>
        </>
      )}

      <h3>Привязать клиента вручную</h3>
      <p className="muted small">Если клиент пришёл от партнёра, но зарегистрировался без ссылки. Клиент должен быть уже зарегистрирован.</p>
      <div className="row" style={{ gap: 8 }}>
        <input type="tel" placeholder="+7 900 000-00-00" value={phone} onChange={(e) => setPhone(e.target.value)} />
        <button
          type="button"
          className="secondary"
          disabled={phone.replace(/\D/g, "").length < 10}
          onClick={() => void run(async () => { await api(`/admin/partners/${id}/referrals`, { method: "POST", body: { client_phone: phone } }); setPhone(""); })}
        >
          Привязать
        </button>
      </div>

      <h3>Клиенты · {d.referrals.length}</h3>
      {d.referrals.length > 0 && (
        <ul className="list">
          {d.referrals.map((r) => (
            <li key={r.id}>
              <div>
                <b>{r.client}</b>
                <div className="muted small">
                  {SOURCE[r.source] ?? r.source} · {formatDate(r.created_at)} · начисления до {formatDate(r.reward_until)}
                  {r.status === "rejected" ? " · отклонён" : ""}
                  {r.flagged ? " · на проверке" : ""}
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}

      <h3>Начисления · {d.rewards.length}</h3>
      {d.rewards.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Дата</th>
                <th>Клиент</th>
                <th>Услуга</th>
                <th>Сумма</th>
                <th>Статус</th>
              </tr>
            </thead>
            <tbody>
              {d.rewards.map((r) => (
                <tr key={r.id}>
                  <td>{formatDate(r.created_at)}</td>
                  <td>{r.client}</td>
                  <td className="small">{r.kind === "clawback" ? `Удержание: ${r.cancel_reason ?? "возврат клиенту"}` : r.purpose}</td>
                  <td>{money(r.amount_minor, r.currency, "ru")}</td>
                  <td>
                    {STATUS[r.status] ?? r.status}
                    {r.cancel_reason && r.kind !== "clawback" ? ` (${r.cancel_reason})` : ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <h3>Выплаты · {d.payouts.length}</h3>
      {d.payouts.length > 0 && (
        <ul className="list">
          {d.payouts.map((p) => (
            <li key={p.id}>
              <b>{money(p.amount_minor, p.currency, "ru")}</b>
              <span className="muted small">
                {formatDate(p.paid_at)}
                {p.reference ? ` · ${p.reference}` : ""}
                {p.receipt ? ` · чек ${p.receipt}` : ""}
                {p.note ? ` · ${p.note}` : ""}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
