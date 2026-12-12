"use client";

import { useEffect, useState, type FormEvent } from "react";

import { api, errorText } from "@/lib/api";

import { ErrorNote, Loading } from "../components";

type Settings = {
  on: boolean;
  login: string;
  from_name: string;
  daily_limit: number;
  gap_minutes: number;
  weekdays_only: boolean;
  check_replies: boolean;
  signature_ru: string;
  signature_en: string;
};

type Out = {
  settings: Settings;
  password_set: boolean;
  sent_today: number;
  queued: number;
  pause_reason: string | null;
  next_send_at: string | null;
  last_error: string | null;
  statuses: Record<string, string>;
};

type Letter = {
  id: string;
  num: number;
  name: string;
  category: string;
  market: string;
  contact_hint: string;
  info: string;
  priority: number;
  email: string | null;
  lang: string;
  subject: string;
  body: string;
  preview: string;
  status: string;
  queued_at: string | null;
  sent_at: string | null;
  error: string | null;
  replied_at: string | null;
  reply_from: string | null;
  reply_subject: string | null;
  reply_text: string | null;
  note: string | null;
};

type Check = { ok: boolean; text: string };

const URL = "/admin/store-mail";
const GOOD = new Set(["replied", "interested"]);
const BAD = new Set(["failed", "declined"]);

function when(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString("ru-RU", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "";
}

function StatusBadge({ status, label }: { status: string; label: string }) {
  const cls = GOOD.has(status) ? "badge" : BAD.has(status) ? "badge warn" : status === "queued" ? "badge wait" : "badge warn";
  return (
    <span className={cls} style={{ marginLeft: 0, opacity: status === "skip" ? 0.6 : 1 }}>
      {label}
    </span>
  );
}

/** Одна строка магазина: адрес, статус, раскрывающееся письмо. */
function LetterRow({
  letter,
  statuses,
  selected,
  onSelect,
  onChange,
}: {
  letter: Letter;
  statuses: Record<string, string>;
  selected: boolean;
  onSelect: (v: boolean) => void;
  onChange: (l: Letter) => void;
}) {
  const [open, setOpen] = useState(false);
  const [email, setEmail] = useState(letter.email ?? "");
  const [subject, setSubject] = useState(letter.subject);
  const [body, setBody] = useState(letter.body);
  const [note, setNote] = useState(letter.note ?? "");
  const [msg, setMsg] = useState<Check | null>(null);
  const [busy, setBusy] = useState(false);

  async function patch(data: Record<string, unknown>, okText?: string) {
    setBusy(true);
    setMsg(null);
    try {
      const l = await api<Letter>(`${URL}/letters/${letter.id}`, { method: "PATCH", body: data });
      onChange(l);
      setEmail(l.email ?? "");
      if (okText) setMsg({ ok: true, text: okText });
    } catch (err) {
      setMsg({ ok: false, text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  async function sendTest() {
    setBusy(true);
    setMsg(null);
    try {
      setMsg(await api<Check>(`${URL}/letters/${letter.id}/test`, { method: "POST" }));
    } catch (err) {
      setMsg({ ok: false, text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  const canQueue = Boolean(letter.email && letter.body) && ["new", "failed"].includes(letter.status);
  const dirty = subject !== letter.subject || body !== letter.body || note !== (letter.note ?? "");

  return (
    <>
      <tr>
        <td>
          <input
            type="checkbox"
            aria-label={`Выбрать ${letter.name}`}
            checked={selected}
            disabled={!canQueue}
            onChange={(e) => onSelect(e.target.checked)}
          />
        </td>
        <td>
          <button type="button" aria-expanded={open}
            onClick={() => setOpen(!open)}
            style={{ textAlign: "left", background: "none", border: "none", padding: 0, color: "inherit", cursor: "pointer", font: "inherit" }}>
            {letter.num}. <b>{letter.name}</b>
          </button>
          <div className="muted small">
            {letter.market} · приоритет {letter.priority}
          </div>
        </td>
        <td style={{ minWidth: 220 }}>
          {letter.body ? (
            <input
              type="email"
              value={email}
              placeholder="адрес почты магазина"
              aria-label={`Почта ${letter.name}`}
              disabled={busy}
              onChange={(e) => setEmail(e.target.value)}
              onBlur={() => {
                if (email.trim() !== (letter.email ?? "")) void patch({ email: email.trim() || null });
              }}
            />
          ) : (
            <span className="muted small">регистрация на сайте</span>
          )}
        </td>
        <td>
          <StatusBadge status={letter.status} label={statuses[letter.status] ?? letter.status} />
          <div className="muted small">
            {letter.status === "queued" && "уйдёт по очереди"}
            {letter.sent_at && !letter.replied_at && `отправлено ${when(letter.sent_at)}`}
            {letter.replied_at && `ответ ${when(letter.replied_at)}`}
          </div>
        </td>
        <td>
          {canQueue && (
            <button type="button" className="secondary small" disabled={busy} onClick={() => void patch({ status: "queued" })}>
              В очередь
            </button>
          )}
          {letter.status === "queued" && (
            <button type="button" className="secondary small" disabled={busy} onClick={() => void patch({ status: "new" })}>
              Убрать
            </button>
          )}
        </td>
      </tr>
      {msg && !open && (
        <tr>
          <td />
          <td colSpan={4}>
            <p className={msg.ok ? "devnote" : "error"} style={{ margin: 0 }}>
              {msg.text}
            </p>
          </td>
        </tr>
      )}
      {open && (
        <tr>
          <td />
          <td colSpan={4}>
            <div className="card" style={{ margin: "4px 0 12px" }}>
              <p className="small" style={{ marginTop: 0 }}>
                <b>Где связаться:</b> {letter.contact_hint || "—"}
              </p>
              {letter.info && <p className="small muted" style={{ whiteSpace: "pre-line" }}>{letter.info}</p>}
              {letter.error && <p className="error">{letter.error}</p>}
              {letter.reply_text !== null && (
                <div className="devnote" style={{ marginBottom: 12 }}>
                  <b>Ответ от {letter.reply_from}</b>
                  {letter.reply_subject && <div className="small">Тема: {letter.reply_subject}</div>}
                  <p style={{ whiteSpace: "pre-line", marginBottom: 0 }}>{letter.reply_text || "(пустое письмо — откройте его в почте)"}</p>
                </div>
              )}
              {letter.body && (
                <>
                  <label>
                    Тема
                    <input value={subject} onChange={(e) => setSubject(e.target.value)} disabled={!["new", "failed", "queued"].includes(letter.status)} />
                  </label>
                  <label>
                    Текст письма (подпись добавится сама, её меняют в настройках выше)
                    <textarea
                      rows={12}
                      value={body}
                      onChange={(e) => setBody(e.target.value)}
                      disabled={!["new", "failed", "queued"].includes(letter.status)}
                    />
                  </label>
                </>
              )}
              <label>
                Заметка для себя
                <textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} />
              </label>
              <div className="row" style={{ justifyContent: "flex-start" }}>
                {dirty && (
                  <button type="button" className="primary small" disabled={busy} onClick={() => void patch({ subject, body, note }, "Сохранено.")}>
                    Сохранить
                  </button>
                )}
                {letter.body && (
                  <button type="button" className="secondary small" disabled={busy} onClick={() => void sendTest()}>
                    Прислать это письмо себе
                  </button>
                )}
                <label style={{ margin: 0 }}>
                  Статус{" "}
                  <select
                    value={letter.status}
                    disabled={busy}
                    onChange={(e) => void patch({ status: e.target.value }, "Статус изменён.")}
                  >
                    {Object.entries(statuses).map(([k, label]) => (
                      <option key={k} value={k}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              {msg && <p className={msg.ok ? "devnote" : "error"}>{msg.text}</p>}
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

/** Вкладка «Письма магазинам»: адресные письма о партнёрстве с info@moonra.pro, по несколько в день. */
export function StoreMailTab() {
  const [data, setData] = useState<Out | null>(null);
  const [form, setForm] = useState<Settings | null>(null);
  const [password, setPassword] = useState("");
  const [letters, setLetters] = useState<Letter[] | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [filter, setFilter] = useState("all");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [check, setCheck] = useState<Check | null>(null);
  const [saving, setSaving] = useState(false);

  function loadSettings(d: Out) {
    setData(d);
    setForm(d.settings);
    setPassword("");
  }

  const reload = () =>
    Promise.all([api<Out>(`${URL}/settings`), api<Letter[]>(`${URL}/letters`)])
      .then(([s, l]) => {
        loadSettings(s);
        setLetters(l);
      })
      .catch((err) => setError(errorText(err)));

  useEffect(() => {
    void reload();
  }, []);

  async function send(body: Record<string, unknown>, message: string) {
    setSaving(true);
    setError(null);
    setDone(null);
    try {
      loadSettings(await api<Out>(`${URL}/settings`, { method: "PUT", body }));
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
    setCheck(null);
    await send({ ...form, password: password.trim() || null }, "Настройки сохранены.");
  }

  async function action(path: string) {
    setCheck(null);
    setError(null);
    try {
      setCheck(await api<Check>(`${URL}/${path}`, { method: "POST" }));
      await reload();
    } catch (err) {
      setError(errorText(err));
    }
  }

  async function queueSelected() {
    setError(null);
    setDone(null);
    try {
      const r = await api<{ queued: number; skipped: string[] }>(`${URL}/queue`, { method: "POST", body: { ids: [...selected] } });
      setSelected(new Set());
      setDone(`Поставлено в очередь: ${r.queued}.${r.skipped.length ? " Пропущены: " + r.skipped.join("; ") : ""}`);
      await reload();
    } catch (err) {
      setError(errorText(err));
    }
  }

  if (!data || !form || !letters) return error ? <ErrorNote text={error} /> : <Loading />;
  const set = <K extends keyof Settings>(k: K, v: Settings[K]) => setForm({ ...form, [k]: v });
  const update = (l: Letter) => {
    setLetters(letters.map((x) => (x.id === l.id ? l : x)));
    void api<Out>(`${URL}/settings`).then(setData);
  };
  const counts = letters.reduce<Record<string, number>>((acc, l) => ({ ...acc, [l.status]: (acc[l.status] ?? 0) + 1 }), {});
  const shown = letters.filter((l) => filter === "all" || l.status === filter);
  const withoutEmail = letters.filter((l) => l.body && !l.email).length;

  return (
    <div>
      <ErrorNote text={error} />
      {done && <p className="devnote">{done}</p>}

      <div className="card" style={{ marginBottom: 16 }}>
        <div className="row between">
          <h2 style={{ margin: 0 }}>Письма магазинам: {data.settings.on ? "включены" : "выключены"}</h2>
          <button
            type="button"
            className="secondary small"
            disabled={saving}
            onClick={() =>
              void send(
                { ...data.settings, on: !data.settings.on },
                data.settings.on ? "Отправка писем выключена." : "Отправка писем включена.",
              )
            }
          >
            {data.settings.on ? "Выключить" : "Включить"}
          </button>
        </div>
        <p className="muted" style={{ margin: "8px 0 0" }}>
          Сегодня отправлено <b>{data.sent_today}</b> из {data.settings.daily_limit}, в очереди <b>{data.queued}</b>.{" "}
          {data.pause_reason ? `Сейчас не отправляем: ${data.pause_reason}.` : data.next_send_at ? `Следующее письмо — около ${when(data.next_send_at)}.` : "Следующее письмо уйдёт в ближайшие минуты."}
        </p>
        {data.last_error && <p className="error">Последняя ошибка почты: {data.last_error}</p>}
        <p className="muted small" style={{ margin: "8px 0 0" }}>
          Это не рассылка: каждому магазину своё письмо о партнёрстве (фид с ценами, скидки для заказчиков и бригад). Письма
          уходят с вашего ящика по одному, с паузами, только в рабочее время по Москве — так они не попадают в спам. Ответы
          магазинов отмечаются сами, а сами письма остаются в вашей почте как обычно.
        </p>
      </div>

      <details className="card" style={{ marginBottom: 16 }} open={!data.password_set}>
        <summary>
          <b>Почтовый ящик и настройки</b> {data.password_set ? "" : <span className="badge warn">нужен пароль приложения</span>}
        </summary>
        <form onSubmit={save} style={{ marginTop: 12 }}>
          <div className="ai-grid">
            <section>
              <label>
                Адрес, с которого пишем
                <input type="email" value={form.login} onChange={(e) => set("login", e.target.value.trim())} />
              </label>
              <label>
                Пароль приложения {data.password_set && <span className="muted small">(введён; оставьте пустым, чтобы не менять)</span>}
                <input type="password" value={password} autoComplete="new-password" onChange={(e) => setPassword(e.target.value)} />
              </label>
              <p className="muted small">
                Это не пароль от почты, а отдельный пароль для программ. Создаётся в Яндекс ID: войдите под {form.login} → id.yandex.ru →
                «Безопасность» → «Пароли приложений» → «Почта». Ещё нужно один раз включить в настройках почты: «Все настройки» →
                «Почтовые программы» → галочка «С сервера imap.yandex.ru по протоколу IMAP» и «Пароли приложений и OAuth-токены».
              </p>
              <label>
                Имя отправителя
                <input value={form.from_name} onChange={(e) => set("from_name", e.target.value)} />
              </label>
            </section>
            <section>
              <label>
                Писем в день (не больше 10)
                <input type="number" min={1} max={10} value={form.daily_limit} onChange={(e) => set("daily_limit", Number(e.target.value) || 1)} />
              </label>
              <label>
                Пауза между письмами, минут
                <input type="number" min={10} max={240} value={form.gap_minutes} onChange={(e) => set("gap_minutes", Number(e.target.value) || 40)} />
              </label>
              <label className="ai-option">
                <input type="checkbox" checked={form.weekdays_only} onChange={(e) => set("weekdays_only", e.target.checked)} />
                Только в будни
              </label>
              <label className="ai-option">
                <input type="checkbox" checked={form.check_replies} onChange={(e) => set("check_replies", e.target.checked)} />
                Сами отмечать ответы магазинов (проверка почты раз в 15 минут)
              </label>
            </section>
            <section>
              <label>
                Подпись (русская)
                <textarea rows={4} value={form.signature_ru} onChange={(e) => set("signature_ru", e.target.value)} />
              </label>
              <label>
                Подпись (английская, для ОАЭ)
                <textarea rows={4} value={form.signature_en} onChange={(e) => set("signature_en", e.target.value)} />
              </label>
            </section>
          </div>
          <div className="row" style={{ justifyContent: "flex-start" }}>
            <button type="submit" className="primary" disabled={saving}>
              Сохранить
            </button>
            <button type="button" className="secondary" onClick={() => void action("check")}>
              Проверить ящик
            </button>
            <button type="button" className="secondary" onClick={() => void action("check-replies")}>
              Проверить ответы сейчас
            </button>
          </div>
          {check && <p className={check.ok ? "devnote" : "error"}>{check.text}</p>}
        </form>
      </details>

      <section className="card">
        <div className="row between">
          <h3 style={{ margin: 0 }}>Магазины ({letters.length})</h3>
          <div className="row">
            <select value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Показать">
              <option value="all">Все</option>
              {Object.entries(data.statuses).map(([k, label]) =>
                counts[k] ? (
                  <option key={k} value={k}>
                    {label} ({counts[k]})
                  </option>
                ) : null,
              )}
            </select>
            <button type="button" className="primary small" disabled={!selected.size} onClick={() => void queueSelected()}>
              В очередь выбранные ({selected.size})
            </button>
          </div>
        </div>
        {withoutEmail > 0 && (
          <p className="muted small">
            У {withoutEmail} магазинов ещё нет адреса почты. Впишите адрес — и письмо можно ставить в очередь. Если магазин
            принимает заявки только через форму на сайте, отправьте текст оттуда и поставьте статус «написали через сайт».
          </p>
        )}
        <div className="table-wrap">
          <table className="small">
            <tbody>
              {shown.map((l) => (
                <LetterRow
                  key={l.id}
                  letter={l}
                  statuses={data.statuses}
                  selected={selected.has(l.id)}
                  onSelect={(v) => {
                    const next = new Set(selected);
                    if (v) next.add(l.id);
                    else next.delete(l.id);
                    setSelected(next);
                  }}
                  onChange={update}
                />
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
