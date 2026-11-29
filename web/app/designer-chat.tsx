"use client";

import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import { api, errorText } from "@/lib/api";

import { ErrorNote } from "./components";

/** Мира — виртуальный дизайнер Moonra. Карточка знакомства, следующий шаг и чат. */
export type Designer = {
  name: string;
  role: string;
  tagline: string;
  greeting: string;
  step: number;
  steps: number;
  next_step: string;
  ai: boolean;
};

type Msg = { role: "user" | "assistant"; text: string };

const QUICK = ["Что дальше?", "Сколько это будет стоить?", "Где можно сэкономить?", "Какие сроки?", "Какой пол практичнее?"];
const PHASES = ["Идея", "Стиль выбран", "Комнаты на месте", "Отделка подобрана", "Бригада выбрана", "Проект собран"];

/**
 * Знак Миры — луна, которая наполняется вместе с проектом: от тонкого серпа (идея)
 * до полной луны (дизайн собран). Тот же смысл, что у логотипа «Фаза».
 */
export function MiraAvatar({ step, steps, size = 44 }: { step: number; steps: number; size?: number }) {
  const k = Math.max(0.1, Math.min(1, steps ? step / steps : 0));
  const r = 15;
  const c = 20;
  const rx = Math.abs(1 - 2 * k) * r;
  const sweep = k < 0.5 ? 0 : 1;
  const lit =
    k >= 0.999
      ? `M${c} ${c - r}A${r} ${r} 0 1 1 ${c - 0.01} ${c - r}Z`
      : `M${c} ${c - r}A${r} ${r} 0 0 1 ${c} ${c + r}A${rx} ${r} 0 0 ${sweep} ${c} ${c - r}Z`;
  return (
    <svg width={size} height={size} viewBox="0 0 40 40" className="mira-avatar" role="img" aria-label={`Мира: ${PHASES[step] ?? ""}`}>
      <circle cx="20" cy="20" r="20" fill="var(--mira-bg, var(--accent))" />
      <circle cx={c} cy={c} r={r} fill="var(--mira-moon, var(--accent-soft))" opacity="0.18" />
      <path d={lit} fill="var(--mira-moon, var(--accent-soft))" />
    </svg>
  );
}

/** Раньше разговор хранился в браузере; теперь его помнит сервер — старую копию убираем. */
function forgetLocal(objectId: string) {
  try {
    localStorage.removeItem(`mira:${objectId}`);
  } catch {
    /* ничего страшного */
  }
}

export function DesignerChat({ objectId, refresh }: { objectId: string; refresh?: string }) {
  const [mira, setMira] = useState<Designer | null>(null);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [open, setOpen] = useState(false);
  const [full, setFull] = useState(false);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const field = useRef<HTMLTextAreaElement>(null);

  // Поле растёт вместе с текстом, чтобы длинный вопрос было видно целиком.
  useEffect(() => {
    const el = field.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 220)}px`;
  }, [text, open]);

  // На весь экран: страница под чатом не прокручивается, Esc возвращает обратно.
  useEffect(() => {
    if (!full) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: globalThis.KeyboardEvent) => e.key === "Escape" && setFull(false);
    window.addEventListener("keydown", onKey);
    field.current?.focus();
    return () => {
      document.body.style.overflow = prev;
      window.removeEventListener("keydown", onKey);
    };
  }, [full]);

  // Мира помнит разговор на сервере: он виден и после перезагрузки, и с телефона.
  useEffect(() => {
    forgetLocal(objectId);
    api<{ messages: Msg[] }>(`/objects/${objectId}/design/designer/history`)
      .then((h) => setMsgs(h.messages.map((m) => ({ role: m.role, text: m.text }))))
      .catch(() => setMsgs([]));
  }, [objectId]);

  // Шаг проекта меняется при каждой правке — обновляем знак и подсказку.
  useEffect(() => {
    api<Designer>(`/objects/${objectId}/design/designer`)
      .then(setMira)
      .catch(() => setMira(null));
  }, [objectId, refresh]);

  useEffect(() => {
    box.current?.scrollTo({ top: box.current.scrollHeight, behavior: "smooth" });
  }, [msgs, open]);

  async function ask(q: string) {
    const question = q.trim();
    if (!question || busy) return;
    const next: Msg[] = [...msgs, { role: "user", text: question }];
    setMsgs(next);
    setText("");
    setOpen(true);
    setBusy(true);
    setError(null);
    try {
      const res = await api<{ reply: string; step: number; next_step: string }>(`/objects/${objectId}/design/designer/chat`, {
        method: "POST",
        body: { text: question },
      });
      setMsgs([...next, { role: "assistant", text: res.reply }]);
      setMira((m) => (m ? { ...m, step: res.step, next_step: res.next_step } : m));
    } catch (err) {
      setError(errorText(err));
      setMsgs(msgs);
      setText(question);
    } finally {
      setBusy(false);
    }
  }

  function send(e: FormEvent) {
    e.preventDefault();
    void ask(text);
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    // Enter — отправить, Shift+Enter — новая строка (на телефоне Enter просто переносит строку).
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing && window.matchMedia("(pointer: fine)").matches) {
      e.preventDefault();
      void ask(text);
    }
  }

  async function clear() {
    try {
      await api(`/objects/${objectId}/design/designer/history`, { method: "DELETE" });
      setMsgs([]);
    } catch (err) {
      setError(errorText(err));
    }
  }

  if (!mira) return null;
  return (
    <section className={`card mira${open ? " open" : ""}${full ? " full" : ""}`} role={full ? "dialog" : undefined} aria-modal={full || undefined} aria-label={full ? "Разговор с Мирой" : undefined}>
      <div className="mira-head">
        <MiraAvatar step={mira.step} steps={mira.steps} />
        <div style={{ flex: "1 1 180px" }}>
          <b>{mira.name}</b> <span className="muted small">· {mira.role}</span>
          <div className="muted small">
            {PHASES[mira.step]} · шаг {mira.step} из {mira.steps}
          </div>
        </div>
        <div className="row">
          {open && (
            <button type="button" className="secondary" onClick={() => setFull((v) => !v)}>
              {full ? "Обычный вид" : "На весь экран"}
            </button>
          )}
          <button
            type="button"
            className={open ? "secondary" : "primary"}
            onClick={() => {
              setOpen((v) => !v);
              setFull(false);
            }}
            aria-expanded={open}
          >
            {open ? "Свернуть" : msgs.length ? "Продолжить разговор" : "Спросить Миру"}
          </button>
        </div>
      </div>
      <p className="mira-next" hidden={full}>
        <span className="muted small">Дальше: </span>
        {mira.next_step}
      </p>
      {open && (
        <div className="mira-chat">
          <div className="mira-msgs" ref={box} aria-live="polite">
            <div className="mira-msg">{mira.greeting}</div>
            {msgs.map((m, i) => (
              <div key={i} className={m.role === "user" ? "mira-msg me" : "mira-msg"}>
                {m.text}
              </div>
            ))}
            {busy && <div className="mira-msg muted">Мира думает…</div>}
          </div>
          <ErrorNote text={error} />
          <div className="chips">
            {QUICK.map((q) => (
              <button key={q} type="button" className="chip" disabled={busy} onClick={() => void ask(q)}>
                {q}
              </button>
            ))}
          </div>
          <form onSubmit={send} className="mira-form">
            <label className="sr-only" htmlFor={`mira-${objectId}`}>
              Вопрос Мире
            </label>
            <textarea
              id={`mira-${objectId}`}
              ref={field}
              rows={2}
              value={text}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={onKeyDown}
              placeholder="Например: что выбрать на пол в детскую?"
              maxLength={1000}
              disabled={busy}
            />
            <button type="submit" disabled={busy || !text.trim()}>
              Спросить
            </button>
          </form>
          <p className="muted small">
            {mira.ai
              ? "Мира — нейросеть, помнит ваш разговор по этому объекту. Цены называет только из проекта и сметы; точную смету даст инженер после замера."
              : "Мира пока подсказывает по шагам проекта; на сложные вопросы ответят куратор и инженер."}{" "}
            Не пишите сюда телефон и адрес — они не нужны.{" "}
            {msgs.length > 0 && (
              <button type="button" className="link" onClick={() => void clear()}>
                Очистить разговор
              </button>
            )}
          </p>
        </div>
      )}
    </section>
  );
}
