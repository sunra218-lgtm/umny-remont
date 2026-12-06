"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import { api, errorText } from "@/lib/api";
import { useRequireAuth } from "@/lib/auth";
import { date, money, t, useLang, type Key, type Lang } from "@/lib/i18n";

import { ErrorNote, Loading, Shell } from "../components";
import { LangSwitch } from "../nadzor";

type Kind = "realtor" | "builder" | "designer" | "other";
type PayeeType = "self_employed" | "ip" | "company";
type Program = {
  enabled: boolean;
  rate_pct: string;
  months: number;
  hold_days: number;
  code_days: number;
  min_payout_rub: number;
  realtor_free_objects: number;
  builder_first_free: boolean;
  builder_first_free_limit: number;
  builder_first_free_left: number;
};
type Totals = { currency: string; pending_minor: number; approved_minor: number; paid_minor: number };
type Details = {
  payee_type: PayeeType | null;
  payee_name: string | null;
  payee_inn: string | null;
  bank_name: string | null;
  bank_bik: string | null;
  bank_account: string | null;
  payout_email: string | null;
  consent_at: string | null;
};
type Partner = {
  id: string;
  code: string;
  kind: Kind;
  status: "active" | "blocked";
  rate_pct: string;
  months: number;
  custom_terms: boolean;
  details: Details;
  totals: Totals[];
  clients: number;
  paying_clients: number;
};
type Referral = {
  id: string;
  client: string;
  created_at: string;
  reward_until: string;
  status: string;
  flagged: boolean;
  paid_minor: Record<string, number>;
  reward_minor: Record<string, number>;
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
  status: "pending" | "approved" | "paid" | "cancelled";
  created_at: string;
};
type Payout = { id: string; currency: string; amount_minor: number; paid_at: string; reference: string | null };
type PartnerMe = {
  program: Program;
  partner: Partner | null;
  referrals: Referral[];
  rewards: Reward[];
  payouts: Payout[];
  referred: boolean;
  can_enter_code: boolean;
};

const KINDS: Kind[] = ["realtor", "builder", "designer", "other"];
const PAYEES: PayeeType[] = ["self_employed", "ip", "company"];

function sums(m: Record<string, number>, lang: Lang): string {
  const parts = Object.entries(m).map(([cur, v]) => money(v, cur, lang));
  return parts.length ? parts.join(" + ") : "—";
}

function pct(v: string): string {
  return String(Number(v));
}

export default function PartnerPage() {
  const { me } = useRequireAuth();
  const [lang, setLang] = useLang();
  const [data, setData] = useState<PartnerMe | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setData(await api<PartnerMe>("/partner/me"));
    } catch (err) {
      setError(errorText(err));
    }
  }, []);
  useEffect(() => {
    if (me) void load();
  }, [me, load]);

  if (!me || !data) return <Shell><Loading /><ErrorNote text={error} /></Shell>;
  const p = data.program;
  return (
    <Shell>
      <div className="row between">
        <h1>{t(lang, "pt.title")}</h1>
        <LangSwitch lang={lang} setLang={setLang} />
      </div>
      <ErrorNote text={error} />
      {data.partner ? (
        <PartnerCabinet data={data} partner={data.partner} lang={lang} onChanged={load} />
      ) : (
        <JoinCard program={p} lang={lang} onJoined={setData} />
      )}
      {!data.partner && <ClientCode data={data} lang={lang} onChanged={setData} />}
    </Shell>
  );
}

function Terms({ program, lang, kind }: { program: Program; lang: Lang; kind?: Kind }) {
  return (
    <>
      <p>{t(lang, "pt.lead", { rate: pct(program.rate_pct), months: program.months })}</p>
      <p className="muted small">{t(lang, "pt.only_services")}</p>
      <ul>
        {(!kind || kind === "realtor") && program.realtor_free_objects > 0 && (
          <li>{t(lang, "pt.perk.realtor", { n: program.realtor_free_objects })}</li>
        )}
        {(!kind || kind === "builder") && program.builder_first_free && program.builder_first_free_left > 0 && (
          <li>{t(lang, "pt.perk.builder", { limit: program.builder_first_free_limit, left: program.builder_first_free_left })}</li>
        )}
      </ul>
    </>
  );
}

function JoinCard({ program, lang, onJoined }: { program: Program; lang: Lang; onJoined: (d: PartnerMe) => void }) {
  const [kind, setKind] = useState<Kind>("realtor");
  const [accept, setAccept] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function join(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onJoined(await api<PartnerMe>("/partner/join", { method: "POST", body: { kind, accept_offer: accept } }));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card">
      <Terms program={program} lang={lang} />
      {!program.enabled ? (
        <p className="muted">{t(lang, "pt.closed")}</p>
      ) : (
        <form onSubmit={join}>
          <fieldset style={{ border: 0, padding: 0, margin: "8px 0" }}>
            <legend>{t(lang, "pt.kind")}</legend>
            <div className="row" style={{ flexWrap: "wrap", gap: 8 }}>
              {KINDS.map((k) => (
                <label key={k} className="check">
                  <input type="radio" name="kind" checked={kind === k} onChange={() => setKind(k)} />
                  <span>{t(lang, `pt.kind.${k}` as Key)}</span>
                </label>
              ))}
            </div>
          </fieldset>
          <label className="check">
            <input type="checkbox" checked={accept} onChange={(e) => setAccept(e.target.checked)} />
            <span>
              {t(lang, "pt.offer")}{" "}
              <Link href={lang === "en" ? "/legal/partner-offer?lang=en" : "/legal/partner-offer"} target="_blank">
                {t(lang, "pt.offer.link")}
              </Link>
            </span>
          </label>
          <ErrorNote text={error} />
          <button type="submit" className="primary" disabled={busy || !accept}>
            {t(lang, "pt.join")}
          </button>
        </form>
      )}
    </section>
  );
}

function PartnerCabinet({ data, partner, lang, onChanged }: { data: PartnerMe; partner: Partner; lang: Lang; onChanged: () => Promise<void> }) {
  const [copied, setCopied] = useState(false);
  const [origin, setOrigin] = useState("https://moonra.pro");
  useEffect(() => setOrigin(window.location.origin), []);
  const link = `${origin}/r/${partner.code}`;
  const p = data.program;

  async function copy() {
    try {
      await navigator.clipboard.writeText(link);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  }

  return (
    <>
      <section className="card">
        {partner.status === "blocked" && <p className="error">{t(lang, "pt.blocked")}</p>}
        <label htmlFor="pt-link">{t(lang, "pt.link")}</label>
        <div className="row" style={{ gap: 8 }}>
          <input id="pt-link" readOnly value={link} onFocus={(e) => e.currentTarget.select()} style={{ flex: 1 }} />
          <button type="button" className="secondary" onClick={() => void copy()}>
            {copied ? t(lang, "pt.copied") : t(lang, "pt.copy")}
          </button>
        </div>
        <p>
          <b>{t(lang, "pt.code", { code: partner.code })}</b>
        </p>
        <p className="muted small">{t(lang, "pt.link.hint", { days: p.code_days, months: partner.months })}</p>
        <p className="small">{t(lang, "pt.terms", { rate: pct(partner.rate_pct), months: partner.months })}</p>
        <Terms program={p} lang={lang} kind={partner.kind} />
      </section>

      <section className="card">
        <div className="kpis" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))", gap: 12 }}>
          {(partner.totals.length ? partner.totals : [{ currency: "RUB", pending_minor: 0, approved_minor: 0, paid_minor: 0 }]).map((tt) => (
            <div key={tt.currency} style={{ display: "contents" }}>
              <div>
                <div className="muted small">{t(lang, "pt.pending")}</div>
                <b>{money(tt.pending_minor, tt.currency, lang)}</b>
              </div>
              <div>
                <div className="muted small">{t(lang, "pt.approved")}</div>
                <b>{money(tt.approved_minor, tt.currency, lang)}</b>
              </div>
              <div>
                <div className="muted small">{t(lang, "pt.paid")}</div>
                <b>{money(tt.paid_minor, tt.currency, lang)}</b>
              </div>
            </div>
          ))}
        </div>
        <p className="muted small">{t(lang, "pt.hold", { days: p.hold_days })}</p>
      </section>

      <section className="card">
        <h2>
          {t(lang, "pt.clients")} · {partner.clients}
        </h2>
        {data.referrals.length === 0 ? (
          <p className="muted">{t(lang, "pt.clients.none")}</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>{t(lang, "pt.col.client")}</th>
                  <th>{t(lang, "pt.col.since")}</th>
                  <th>{t(lang, "pt.col.until")}</th>
                  <th>{t(lang, "pt.col.paid")}</th>
                  <th>{t(lang, "pt.col.reward")}</th>
                </tr>
              </thead>
              <tbody>
                {data.referrals.map((r) => (
                  <tr key={r.id}>
                    <td>
                      {r.client}
                      {r.status === "rejected" && <span className="badge">{t(lang, "pt.ref.rejected")}</span>}
                      {r.flagged && <span className="badge">{t(lang, "pt.ref.check")}</span>}
                    </td>
                    <td>{date(r.created_at, lang)}</td>
                    <td>{date(r.reward_until, lang)}</td>
                    <td>{sums(r.paid_minor, lang)}</td>
                    <td>{sums(r.reward_minor, lang)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="card">
        <h2>{t(lang, "pt.rewards")}</h2>
        {data.rewards.length === 0 ? (
          <p className="muted">{t(lang, "pt.rewards.none")}</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>{t(lang, "pt.col.date")}</th>
                  <th>{t(lang, "pt.col.service")}</th>
                  <th>{t(lang, "pt.col.client")}</th>
                  <th>{t(lang, "pt.col.amount")}</th>
                  <th>{t(lang, "pt.col.reward")}</th>
                  <th>{t(lang, "pt.col.status")}</th>
                </tr>
              </thead>
              <tbody>
                {data.rewards.map((r) => (
                  <tr key={r.id}>
                    <td>{date(r.created_at, lang)}</td>
                    <td>{r.kind === "clawback" ? t(lang, "pt.clawback") : r.purpose}</td>
                    <td>{r.client}</td>
                    <td>
                      {money(r.base_minor, r.currency, lang)} · {pct(r.rate_pct)}%
                    </td>
                    <td>
                      <b>{money(r.amount_minor, r.currency, lang)}</b>
                    </td>
                    <td>{t(lang, `pt.status.${r.status}` as Key)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="card">
        <h2>{t(lang, "pt.payouts")}</h2>
        {data.payouts.length === 0 ? (
          <p className="muted">{t(lang, "pt.payouts.none")}</p>
        ) : (
          <ul className="list">
            {data.payouts.map((po) => (
              <li key={po.id}>
                <b>{money(po.amount_minor, po.currency, lang)}</b>
                <span className="muted">
                  {date(po.paid_at, lang)}
                  {po.reference ? ` · ${po.reference}` : ""}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <PayoutDetailsForm partner={partner} program={p} lang={lang} onChanged={onChanged} />
    </>
  );
}

function PayoutDetailsForm({ partner, program, lang, onChanged }: { partner: Partner; program: Program; lang: Lang; onChanged: () => Promise<void> }) {
  const d = partner.details;
  const [form, setForm] = useState({
    payee_type: (d.payee_type ?? "self_employed") as PayeeType,
    payee_name: d.payee_name ?? "",
    payee_inn: d.payee_inn ?? "",
    bank_name: d.bank_name ?? "",
    bank_bik: d.bank_bik ?? "",
    bank_account: d.bank_account ?? "",
    payout_email: d.payout_email ?? "",
  });
  const [accept, setAccept] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (k: keyof typeof form, v: string) => {
    setForm((f) => ({ ...f, [k]: v }));
    setError(null);
  };

  async function run(fn: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      await onChanged();
      setAccept(false);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  function save(e: FormEvent) {
    e.preventDefault();
    void run(() =>
      api("/partner/payout-details", {
        method: "PUT",
        body: { ...form, bank_name: form.bank_name || null, payout_email: form.payout_email || null, accept_pd: accept },
      }),
    );
  }

  const digits = (v: string) => v.replace(/\D/g, "");
  return (
    <section className="card">
      <h2>{t(lang, "pt.details")}</h2>
      <p className="muted small">{t(lang, "pt.details.lead", { min: money(program.min_payout_rub * 100, "RUB", lang) })}</p>
      <p className={d.consent_at ? "ok" : "muted"}>
        {d.consent_at ? t(lang, "pt.details.saved", { date: date(d.consent_at, lang) }) : t(lang, "pt.details.none")}
      </p>
      <form onSubmit={save} className="grid2">
        <div>
          <label htmlFor="pt-type">{t(lang, "pt.payee")}</label>
          <select id="pt-type" value={form.payee_type} onChange={(e) => set("payee_type", e.target.value)}>
            {PAYEES.map((x) => (
              <option key={x} value={x}>
                {t(lang, `pt.payee.${x}` as Key)}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="pt-name">{t(lang, "pt.payee_name")}</label>
          <input id="pt-name" value={form.payee_name} onChange={(e) => set("payee_name", e.target.value)} autoComplete="name" />
        </div>
        <div>
          <label htmlFor="pt-inn">{t(lang, "pt.inn")}</label>
          <input id="pt-inn" inputMode="numeric" maxLength={12} value={form.payee_inn} onChange={(e) => set("payee_inn", digits(e.target.value))} />
        </div>
        <div>
          <label htmlFor="pt-bank">{t(lang, "pt.bank_name")}</label>
          <input id="pt-bank" value={form.bank_name} onChange={(e) => set("bank_name", e.target.value)} />
        </div>
        <div>
          <label htmlFor="pt-bik">{t(lang, "pt.bik")}</label>
          <input id="pt-bik" inputMode="numeric" maxLength={9} value={form.bank_bik} onChange={(e) => set("bank_bik", digits(e.target.value))} />
        </div>
        <div>
          <label htmlFor="pt-acc">{t(lang, "pt.account")}</label>
          <input id="pt-acc" inputMode="numeric" maxLength={20} value={form.bank_account} onChange={(e) => set("bank_account", digits(e.target.value))} />
        </div>
        <div>
          <label htmlFor="pt-email">{t(lang, "pt.email")}</label>
          <input id="pt-email" type="email" value={form.payout_email} onChange={(e) => set("payout_email", e.target.value)} autoComplete="email" />
        </div>
        <div style={{ gridColumn: "1 / -1" }}>
          <label className="check">
            <input type="checkbox" checked={accept} onChange={(e) => setAccept(e.target.checked)} />
            <span>
              {t(lang, "pt.consent")}{" "}
              <Link href={lang === "en" ? "/legal/partner-consent?lang=en" : "/legal/partner-consent"} target="_blank">
                {t(lang, "pt.consent.link")}
              </Link>
            </span>
          </label>
          <ErrorNote text={error} />
          <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
            <button type="submit" className="primary" disabled={busy || !accept}>
              {t(lang, "pt.save")}
            </button>
            {d.consent_at && (
              <button type="button" className="secondary" disabled={busy} onClick={() => void run(() => api("/partner/payout-details", { method: "DELETE" }))}>
                {t(lang, "pt.delete")}
              </button>
            )}
          </div>
        </div>
      </form>
    </section>
  );
}

function ClientCode({ data, lang, onChanged }: { data: PartnerMe; lang: Lang; onChanged: (d: PartnerMe) => void }) {
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (data.referred) {
    return (
      <section className="card">
        <p className="muted">{t(lang, "pt.client.done")}</p>
      </section>
    );
  }
  if (!data.can_enter_code) return null;

  async function bind(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onChanged(await api<PartnerMe>("/partner/bind", { method: "POST", body: { code } }));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card">
      <h2>{t(lang, "pt.client.title")}</h2>
      <p className="muted">{t(lang, "pt.client.lead")}</p>
      <form onSubmit={bind} className="row" style={{ gap: 8 }}>
        <input
          aria-label={t(lang, "pt.client.title")}
          placeholder={t(lang, "pt.client.placeholder")}
          value={code}
          maxLength={20}
          onChange={(e) => {
            setCode(e.target.value.toUpperCase());
            setError(null);
          }}
        />
        <button type="submit" className="secondary" disabled={busy || code.trim().length < 4}>
          {t(lang, "pt.client.enter")}
        </button>
      </form>
      <ErrorNote text={error} />
    </section>
  );
}
