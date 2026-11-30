"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import { api, errorText } from "@/lib/api";
import { formatDate, rub } from "@/lib/format";
import type { RepairObject } from "@/lib/types";

import { ErrorNote } from "./components";

type Contract = {
  ready: boolean;
  waiting_for: string | null;
  version: string;
  estimate_id: string | null;
  contractor_name: string | null;
  total_kop: number;
  stages: { seq: number; title: string; planned_start: string | null; planned_end: string | null; amount_kop: number }[];
  needs_name: boolean;
  text: string | null;
  signed_at: string | null;
  can_sign: boolean;
};

function day(d: string | null): string {
  return d ? new Date(`${d}T12:00:00+03:00`).toLocaleDateString("ru-RU", { day: "numeric", month: "short" }) : "—";
}

/** Заказчику сверху страницы объекта: что сделать сейчас. Тот же следующий шаг, что у Миры. */
export function NextStep({ obj }: { obj: RepairObject }) {
  const [next, setNext] = useState<{ next_step: string; next_link: string | null } | null>(null);
  useEffect(() => {
    if (!obj.access.is_customer || ["completed", "cancelled"].includes(obj.status)) return;
    void api<{ next_step: string; next_link: string | null }>(`/objects/${obj.id}/design/designer`).then(setNext, () => setNext(null));
    // obj — новый объект после каждой перезагрузки страницы объекта (например, после подписи договора).
  }, [obj]);
  if (!next) return null;
  const link = nextLink(obj.id, next.next_link);
  return (
    <section className="card next-step" aria-live="polite">
      <h2>Ваш следующий шаг</h2>
      <p>{next.next_step}</p>
      {link && (
        <Link className="button primary" href={link.href}>
          {link.label}
        </Link>
      )}
    </section>
  );
}

function nextLink(objectId: string, link: string | null): { href: string; label: string } | null {
  if (!link) return null;
  if (link.startsWith("stage:")) return { href: `/stages/${link.slice(6)}`, label: "Открыть этап" };
  const map: Record<string, { href: string; label: string }> = {
    design: { href: `/objects/${objectId}/design`, label: "Открыть дизайн-проект" },
    services: { href: `#services`, label: "К заказу замера" },
    estimates: { href: `#estimates`, label: "К смете" },
    contract: { href: `#contract`, label: "К договору" },
  };
  return map[link] ?? null;
}

/** Договор подряда: после утверждённой полной сметы и назначенного подрядчика. */
export function ContractSection({ obj, onSigned }: { obj: RepairObject; onSigned: () => Promise<void> }) {
  const [c, setC] = useState<Contract | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [sig, setSig] = useState<{ signature_id: string; debug_code: string | null } | null>(null);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [full, setFull] = useState(false);

  const load = useCallback(async () => {
    try {
      setC(await api<Contract>(`/objects/${obj.id}/contract`));
    } catch (err) {
      setError(errorText(err));
    }
  }, [obj.id]);
  useEffect(() => void load(), [load, obj.status, obj.contractor_org_id]);

  if (!c) return error ? <ErrorNote text={error} /> : null;
  // До утверждённой сметы договор только упоминаем, когда до него уже дошли.
  if (!c.ready && !["contracting", "active"].includes(obj.status)) return null;

  async function request(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      setSig(
        await api(`/objects/${obj.id}/contract/sign/request`, {
          method: "POST",
          body: c?.needs_name ? { full_name: name.trim() } : {},
        }),
      );
      setCode("");
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  async function confirm(e: FormEvent) {
    e.preventDefault();
    if (!sig) return;
    setError(null);
    setBusy(true);
    try {
      setC(await api<Contract>(`/objects/${obj.id}/contract/sign/confirm`, { method: "POST", body: { signature_id: sig.signature_id, code } }));
      setSig(null);
      await onSigned();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card" id="contract">
      <h2>Договор подряда</h2>
      {!c.ready ? (
        <p className="muted">{c.waiting_for}</p>
      ) : (
        <>
          {c.signed_at ? (
            <p className="ok">Подписан {formatDate(c.signed_at)} простой электронной подписью.</p>
          ) : (
            <p>
              {c.can_sign
                ? "Прочитайте договор и подпишите его кодом из СМС. После подписи можно резервировать деньги на первый этап."
                : "Ждёт подписи заказчика."}
            </p>
          )}
          <dl className="facts">
            <dt>Подрядчик</dt>
            <dd>{c.contractor_name}</dd>
            <dt>Цена по смете</dt>
            <dd>{rub(c.total_kop)}</dd>
            <dt>Оплата</dt>
            <dd>по этапам через резерв в банке, подрядчику — только после вашей подписи акта</dd>
            <dt>Гарантия</dt>
            <dd>2 года на работы</dd>
          </dl>
          {c.stages.length > 0 && (
            <ul className="list small">
              {c.stages.map((s) => (
                <li key={s.seq} className="row between">
                  <span>
                    {s.seq}. {s.title}
                    <span className="muted">
                      {" "}
                      · {day(s.planned_start)} — {day(s.planned_end)}
                    </span>
                  </span>
                  <b>{rub(s.amount_kop)}</b>
                </li>
              ))}
            </ul>
          )}
          <p>
            <button type="button" className="link" onClick={() => setFull(!full)} aria-expanded={full}>
              {full ? "Свернуть текст договора" : "Читать договор полностью"}
            </button>
          </p>
          {full && <pre className="contract-text">{c.text}</pre>}
          {c.can_sign &&
            (sig ? (
              <form onSubmit={confirm} className="row">
                {sig.debug_code && (
                  <p className="devnote" style={{ width: "100%" }}>
                    Режим разработки: код — <b>{sig.debug_code}</b>
                  </p>
                )}
                <div style={{ flex: "1 1 160px" }}>
                  <label htmlFor="contract-code">Код из СМС</label>
                  <input
                    id="contract-code"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    maxLength={6}
                    value={code}
                    onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
                  />
                </div>
                <button type="submit" className="primary" style={{ alignSelf: "flex-end" }} disabled={busy || code.length !== 6}>
                  Подписать договор
                </button>
              </form>
            ) : (
              <form onSubmit={request}>
                {c.needs_name && (
                  <>
                    <label htmlFor="contract-name">Ваши фамилия, имя и отчество — они войдут в договор</label>
                    <input
                      id="contract-name"
                      autoComplete="name"
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      placeholder="Иванова Анна Сергеевна"
                    />
                  </>
                )}
                <p className="row" style={{ marginTop: 12 }}>
                  <button type="submit" className="primary" disabled={busy || (c.needs_name && name.trim().length < 5)}>
                    Получить код для подписи
                  </button>
                </p>
              </form>
            ))}
        </>
      )}
      <ErrorNote text={error} />
    </section>
  );
}
