"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { builderSpecs, partnerTypes } from "@/data/site";

import { CALC_SAVE, type SavedCalc } from "./calculator";
import { Icon } from "./icons";

type Audience = "client" | "builder" | "partner" | "investor";
type Channel = "telegram" | "whatsapp" | "call";

const CHANNELS: [Channel, string][] = [
  ["telegram", "Telegram"],
  ["whatsapp", "WhatsApp"],
  ["call", "Звонок"],
];

/** Телефон так же, как на сервере: +7 9XX… */
export function normalizePhone(raw: string): string | null {
  let d = raw.replace(/\D/g, "");
  if (d.length === 11 && (d[0] === "7" || d[0] === "8")) d = "7" + d.slice(1);
  else if (d.length === 10 && d[0] === "9") d = "7" + d;
  return /^79\d{9}$/.test(d) ? "+" + d : null;
}

export function LeadForm({ audience, submitLabel = "Отправить заявку" }: { audience: Audience; submitLabel?: string }) {
  const page = usePathname();
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [channel, setChannel] = useState<Channel>("telegram");
  const [company, setCompany] = useState("");
  const [message, setMessage] = useState("");
  const [specs, setSpecs] = useState<string[]>([]);
  const [city, setCity] = useState("");
  const [team, setTeam] = useState("");
  const [ptype, setPtype] = useState(partnerTypes[0].title);
  const [consent, setConsent] = useState(false);
  const [website, setWebsite] = useState("");
  const [saved, setSaved] = useState<SavedCalc | null>(null);
  const [touched, setTouched] = useState<Record<string, boolean>>({});
  const [state, setState] = useState<"idle" | "sending" | "done">("idle");
  const [error, setError] = useState<string | null>(null);
  const [closed, setClosed] = useState(false);

  useEffect(() => {
    // Админка → «Заявки с сайта» → «Приём заявок». Выключен — форму не показываем.
    fetch("/api/v1/site/settings", { headers: { Accept: "application/json" } })
      .then((r) => (r.ok ? r.json() : null))
      .then((d: { intake_open?: boolean } | null) => setClosed(d?.intake_open === false))
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    const on = (e: Event) => setSaved((e as CustomEvent<SavedCalc>).detail);
    window.addEventListener(CALC_SAVE, on);
    return () => window.removeEventListener(CALC_SAVE, on);
  }, []);

  const nameErr = !name.trim() ? "Как к вам обращаться?" : null;
  const phoneErr = !normalizePhone(phone) ? "Нужен мобильный номер: +7 9XX XXX-XX-XX" : null;
  const companyErr = audience === "partner" && !company.trim() ? "Укажите компанию" : null;
  const consentErr = !consent ? "Без согласия мы не сможем сохранить телефон" : null;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setTouched({ name: true, phone: true, company: true, consent: true });
    if (nameErr || phoneErr || companyErr || consentErr) return;
    setState("sending");
    setError(null);
    const details: Record<string, string> = { ...(saved?.details ?? {}) };
    if (audience === "builder") {
      if (specs.length) details["Специализация"] = specs.join(", ");
      if (city.trim()) details["Город"] = city.trim();
      if (team) details["Бригада"] = team;
    }
    if (audience === "partner") details["Направление"] = ptype;
    try {
      const resp = await fetch("/api/v1/leads", {
        method: "POST",
        headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
        credentials: "same-origin",
        body: JSON.stringify({
          audience,
          name: name.trim(),
          phone: normalizePhone(phone),
          channel,
          company: company.trim() || null,
          message: message.trim() || null,
          details,
          page,
          consent,
          website,
        }),
      });
      if (!resp.ok) {
        let detail = "Не получилось отправить. Проверьте интернет и попробуйте ещё раз.";
        try {
          const p = (await resp.json()) as { detail?: string; title?: string };
          detail = p.detail ?? p.title ?? detail;
        } catch {
          /* ответ не JSON — оставляем общий текст */
        }
        throw new Error(detail);
      }
      setState("done");
    } catch (err) {
      setState("idle");
      setError(err instanceof Error ? err.message : "Не получилось отправить, попробуйте ещё раз.");
    }
  };

  if (closed) {
    return (
      <div className="panel done" role="status">
        <h3 style={{ fontSize: 22 }}>Скоро запуск</h3>
        <p className="muted" style={{ marginTop: 10 }}>
          Мы пока не принимаем заявки через сайт. Загляните чуть позже — страницы с услугами и ценами уже открыты.
        </p>
      </div>
    );
  }

  if (state === "done") {
    return (
      <div className="panel done" role="status">
        <div className="ok">
          <Icon name="check" size={28} />
        </div>
        <h3 style={{ fontSize: 22 }}>Заявка у нас</h3>
        <p className="muted" style={{ marginTop: 10 }}>
          {name.trim()}, свяжемся {channel === "call" ? "по телефону" : `в ${channel === "telegram" ? "Telegram" : "WhatsApp"}`} по номеру{" "}
          <span className="mono">{normalizePhone(phone)}</span> в рабочее время.
        </p>
        {audience === "client" && (
          <p className="muted" style={{ marginTop: 10 }}>
            Не хотите ждать? Войдите в личный кабинет по этому номеру: добавьте квартиру, соберите дизайн-проект с Мирой и
            посмотрите примерную смету уже сейчас.
            <br />
            <Link href="/login" className="btn btn-gold btn-sm" style={{ marginTop: 12 }}>
              Войти в кабинет
            </Link>
          </p>
        )}
        <button type="button" className="btn btn-ghost btn-sm" style={{ marginTop: 20 }} onClick={() => setState("idle")}>
          Отправить ещё одну
        </button>
      </div>
    );
  }

  const show = (k: string, err: string | null) => (touched[k] && err ? <span className="err">{err}</span> : null);

  return (
    <form className="panel form" onSubmit={submit} noValidate>
      {saved && (
        <div className="calc-attached">
          <span>
            Расчёт приложен: <b style={{ color: "var(--text)" }}>{saved.summary}</b>
          </span>
          <button type="button" className="chip" onClick={() => setSaved(null)} aria-label="Убрать расчёт">
            <Icon name="x" size={14} />
          </button>
        </div>
      )}
      <label className="f">
        Имя
        <input
          type="text"
          autoComplete="name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          onBlur={() => setTouched((t) => ({ ...t, name: true }))}
          aria-invalid={!!(touched.name && nameErr)}
          maxLength={100}
        />
        {show("name", nameErr)}
      </label>
      <label className="f">
        Телефон
        <input
          type="tel"
          autoComplete="tel"
          inputMode="tel"
          placeholder="+7 9__ ___-__-__"
          value={phone}
          onChange={(e) => setPhone(e.target.value)}
          onBlur={() => setTouched((t) => ({ ...t, phone: true }))}
          aria-invalid={!!(touched.phone && phoneErr)}
          maxLength={30}
        />
        {show("phone", phoneErr)}
      </label>
      <div className="f" style={{ display: "grid", gap: 6, fontSize: 14, color: "var(--muted)" }}>
        Как удобнее связаться
        <div className="seg" role="group" aria-label="Канал связи">
          {CHANNELS.map(([k, label]) => (
            <button key={k} type="button" aria-pressed={channel === k} onClick={() => setChannel(k)}>
              {label}
            </button>
          ))}
        </div>
      </div>

      {audience === "builder" && (
        <>
          <div style={{ display: "grid", gap: 8, fontSize: 14, color: "var(--muted)" }}>
            Что вы делаете
            <div className="chips">
              {builderSpecs.map((s) => (
                <button
                  key={s}
                  type="button"
                  className="chip"
                  aria-pressed={specs.includes(s)}
                  onClick={() => setSpecs((v) => (v.includes(s) ? v.filter((x) => x !== s) : [...v, s]))}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 16 }}>
            <label className="f">
              Город
              <input type="text" value={city} onChange={(e) => setCity(e.target.value)} maxLength={100} />
            </label>
            <label className="f">
              Сколько человек в бригаде
              <select value={team} onChange={(e) => setTeam(e.target.value)}>
                <option value="">Не указано</option>
                <option>Работаю один</option>
                <option>2–4</option>
                <option>5–10</option>
                <option>Больше 10</option>
              </select>
            </label>
          </div>
        </>
      )}

      {(audience === "partner" || audience === "investor") && (
        <label className="f">
          {audience === "partner" ? "Компания" : "Компания или фонд (если есть)"}
          <input
            type="text"
            autoComplete="organization"
            value={company}
            onChange={(e) => setCompany(e.target.value)}
            onBlur={() => setTouched((t) => ({ ...t, company: true }))}
            aria-invalid={!!(touched.company && companyErr)}
            maxLength={200}
          />
          {show("company", companyErr)}
        </label>
      )}
      {audience === "partner" && (
        <label className="f">
          Направление
          <select value={ptype} onChange={(e) => setPtype(e.target.value)}>
            {partnerTypes.map((p) => (
              <option key={p.key}>{p.title}</option>
            ))}
          </select>
        </label>
      )}
      {audience !== "client" && (
        <label className="f">
          {audience === "investor" ? "Что хотите обсудить" : "Комментарий"}
          <textarea value={message} onChange={(e) => setMessage(e.target.value)} maxLength={2000} />
        </label>
      )}

      <label className="hp" aria-hidden="true">
        Сайт
        <input type="text" tabIndex={-1} autoComplete="off" value={website} onChange={(e) => setWebsite(e.target.value)} />
      </label>

      <label className="consent">
        <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} aria-invalid={!!(touched.consent && consentErr)} />
        <span>
          Даю{" "}
          <Link href="/legal/consent" target="_blank">
            согласие на обработку персональных данных
          </Link>
          , чтобы со мной связались по заявке. Как мы храним данные —{" "}
          <Link href="/legal/personal-data" target="_blank">
            в политике
          </Link>
          .
          {touched.consent && consentErr && (
            <span className="err" style={{ display: "block" }}>
              {consentErr}
            </span>
          )}
        </span>
      </label>
      {error && (
        <p className="err" role="alert">
          {error}
        </p>
      )}
      <button type="submit" className="btn btn-gold" disabled={state === "sending"} data-cta={`lead-submit-${audience}`}>
        {state === "sending" ? "Отправляем…" : submitLabel}
      </button>
    </form>
  );
}
