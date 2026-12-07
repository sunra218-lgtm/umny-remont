"use client";

import { useEffect, useState, type FormEvent } from "react";

import { api, errorText } from "@/lib/api";

import { ErrorNote, Loading } from "../components";
import { FactoryJourneys } from "./factory-journeys";

type Promo = {
  id: string;
  audience: "clients" | "builders" | "partners" | "app";
  lang: string;
  market: string | null;
  idea: string | null;
  voice: boolean;
  orientation: "vertical" | "horizontal";
  status: "processing" | "done" | "failed";
  video_url: string | null;
  title: string | null;
  caption: string | null;
  hashtags: string | null;
  requested_at: string;
};

type FactoryOut = {
  connected: boolean;
  url: string | null;
  from_env: boolean;
  key_fingerprint: string | null;
  default_url: string;
  videos: Promo[];
};

const AUDIENCES: [Promo["audience"], string][] = [
  ["clients", "Заказчикам: ремонт под ключ"],
  ["builders", "Бригадам и мастерам: заказы и честная оплата"],
  ["partners", "Партнёрам: дизайнеры, эксперты, магазины"],
  ["app", "Про приложение и кабинет"],
];

const LANGS: [string, string][] = [
  ["ru", "Русский"],
  ["en", "English"],
  ["kk", "Қазақша"],
  ["uz", "O‘zbekcha"],
  ["vi", "Tiếng Việt"],
  ["id", "Bahasa Indonesia"],
  ["ms", "Bahasa Melayu"],
  ["th", "ไทย"],
  ["ar", "العربية"],
];

type Idea = { title: string; hook: string; idea: string };

const STATUS: Record<Promo["status"], string> = {
  processing: "Делается или ждёт приёмки в Telegram",
  done: "Готов",
  failed: "Не получился",
};

/** Вкладка «Контент-завод»: связь с заводом и рекламные ролики о самой платформе. */
export function FactoryTab() {
  const [data, setData] = useState<FactoryOut | null>(null);
  const [url, setUrl] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [audience, setAudience] = useState<Promo["audience"]>("clients");
  const [lang, setLang] = useState("ru");
  const [market, setMarket] = useState("");
  const [idea, setIdea] = useState("");
  const [voice, setVoice] = useState(true);
  const [orientation, setOrientation] = useState<Promo["orientation"]>("vertical");
  const [ideas, setIdeas] = useState<Idea[] | null>(null);
  const [thinking, setThinking] = useState(false);

  function load() {
    api<FactoryOut>("/admin/factory")
      .then((d) => {
        setData(d);
        setUrl(d.url ?? d.default_url);
      })
      .catch((err) => setError(errorText(err)));
  }
  useEffect(load, []);

  async function run<T>(fn: () => Promise<T>, done?: (v: T) => void) {
    setBusy(true);
    setError(null);
    setNote(null);
    try {
      const v = await fn();
      done?.(v);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  const save = (newKey: boolean) =>
    run(
      () => api<FactoryOut>("/admin/factory", { method: "PUT", body: { url: url.trim(), new_key: newKey } }),
      (d) => {
        setData(d);
        setNote({ ok: true, text: newKey ? "Создан новый ключ. Внесите новый отпечаток на завод." : "Сохранено." });
      },
    );

  const check = () =>
    run(
      () => api<{ ok: boolean; message: string }>("/admin/factory/check", { method: "POST" }),
      (c) => setNote({ ok: c.ok, text: c.message }),
    );

  // ИИ-помощник: без черновика — новые идеи, с черновиком — улучшает его и даёт варианты.
  async function suggest() {
    setThinking(true);
    setError(null);
    try {
      const r = await api<{ ideas: Idea[] }>("/admin/factory/ideas", {
        method: "POST",
        body: { audience, lang, market: market.trim() || null, draft: idea.trim() || null, voice },
      });
      setIdeas(r.ideas);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setThinking(false);
    }
  }

  const order = (e: FormEvent) => {
    e.preventDefault();
    void run(
      () =>
        api<FactoryOut>("/admin/factory/videos", {
          method: "POST",
          body: { audience, lang, market: market.trim() || null, idea: idea.trim() || null, voice, orientation },
        }),
      (d) => {
        setData(d);
        setIdea("");
        setIdeas(null);
        setNote({ ok: true, text: "Заказ отправлен. Готовый ролик придёт в Telegram-бот завода на приёмку, после «Принять» он появится здесь." });
      },
    );
  };

  if (!data) return error ? <ErrorNote text={error} /> : <Loading />;

  return (
    <div>
      <ErrorNote text={error} />
      {note && <p className={note.ok ? "devnote" : "note-warn"}>{note.text}</p>}

      <section className="card">
        <h3 style={{ marginTop: 0 }}>Подключение</h3>
        <p className="muted small">
          Контент-завод делает ролики: для заказчиков — по их дизайн-проекту (кнопка на странице дизайна), для нас — рекламу
          платформы, в том числе каждый день по контент-плану. Заводу уходит только обезличенное описание проекта и картинки
          комнат.
        </p>
        <p>
          Состояние: {data.connected ? <span className="badge">подключён</span> : <span className="badge warn">не подключён</span>}
          {data.from_env && <span className="muted small"> (адрес и ключ из настроек сервера)</span>}
        </p>
        <label>
          Адрес завода
          <input value={url} onChange={(e) => setUrl(e.target.value)} inputMode="url" autoComplete="off" />
        </label>
        {data.key_fingerprint && (
          <>
            <p className="muted small" style={{ marginBottom: 4 }}>
              Отпечаток ключа (это не пароль, его можно пересылать). Его вносит на завод команда установки:
            </p>
            <pre className="code-block" style={{ whiteSpace: "pre-wrap", wordBreak: "break-all" }}>
              {data.key_fingerprint}
            </pre>
          </>
        )}
        <p className="actions">
          <button type="button" className="primary" disabled={busy || !url.trim()} onClick={() => void save(false)}>
            {data.key_fingerprint ? "Сохранить адрес" : "Подключить и создать ключ"}
          </button>{" "}
          <button type="button" className="secondary" disabled={busy || !data.connected} onClick={() => void check()}>
            Проверить связь
          </button>{" "}
          {data.key_fingerprint && (
            <button type="button" className="link" disabled={busy} onClick={() => void save(true)}>
              Создать новый ключ
            </button>
          )}
        </p>
      </section>

      <form className="card" onSubmit={order}>
        <h3 style={{ marginTop: 0 }}>Заказать рекламный ролик</h3>
        <label>
          Для кого
          <select value={audience} onChange={(e) => setAudience(e.target.value as Promo["audience"])}>
            {AUDIENCES.map(([k, t]) => (
              <option key={k} value={k}>
                {t}
              </option>
            ))}
          </select>
        </label>
        <label>
          Язык
          <select value={lang} onChange={(e) => setLang(e.target.value)}>
            {LANGS.map(([k, t]) => (
              <option key={k} value={k}>
                {t}
              </option>
            ))}
          </select>
        </label>
        <label>
          Рынок (необязательно)
          <input value={market} onChange={(e) => setMarket(e.target.value)} placeholder="Москва, Алматы, Дубай, Бали…" maxLength={40} />
        </label>
        <label>
          Идея или тема (необязательно)
          <textarea value={idea} onChange={(e) => setIdea(e.target.value)} rows={3} maxLength={1000} placeholder="Например: плохого подрядчика можно заменить, деньги за непринятое остаются у вас" />
        </label>
        <p className="actions">
          <button type="button" className="secondary" disabled={thinking || busy} onClick={() => void suggest()}>
            {thinking ? "Думаю…" : idea.trim() ? "Улучшить описание (ИИ)" : "Предложить идеи (ИИ)"}
          </button>
          <span className="muted small">
            {" "}
            {idea.trim() ? "Помощник доработает ваш текст и предложит варианты." : "Напишите пару слов или оставьте пустым — помощник предложит темы."}
          </span>
        </p>
        {ideas && (
          <div className="factory-ideas">
            {ideas.map((x, i) => (
              <article key={i} className="card" style={{ margin: 0 }}>
                <h4 style={{ margin: "0 0 4px" }}>{x.title}</h4>
                <p className="small" style={{ margin: "0 0 4px" }}>
                  <b>Первая фраза:</b> {x.hook}
                </p>
                <p className="small muted" style={{ margin: "0 0 8px" }}>
                  {x.idea}
                </p>
                <button type="button" className="link" onClick={() => setIdea(`${x.title}. Первая фраза: «${x.hook}». ${x.idea}`.slice(0, 1000))}>
                  Взять эту идею
                </button>
              </article>
            ))}
          </div>
        )}
        <fieldset className="factory-choice">
          <legend>Звук</legend>
          <div className="tiles">
            <label className={voice ? "active" : ""}>
              <input type="radio" name="voice" checked={voice} onChange={() => setVoice(true)} />
              <span>
                С озвучкой
                <small>Голос за кадром и субтитры</small>
              </span>
            </label>
            <label className={!voice ? "active" : ""}>
              <input type="radio" name="voice" checked={!voice} onChange={() => setVoice(false)} />
              <span>
                Без озвучки
                <small>Только субтитры, музыку добавите в соцсети</small>
              </span>
            </label>
          </div>
        </fieldset>
        <fieldset className="factory-choice">
          <legend>Формат</legend>
          <div className="tiles">
            <label className={orientation === "vertical" ? "active" : ""}>
              <input type="radio" name="orientation" checked={orientation === "vertical"} onChange={() => setOrientation("vertical")} />
              <span>
                Вертикальный 9:16
                <small>Reels, Shorts, TikTok, Telegram</small>
              </span>
            </label>
            <label className={orientation === "horizontal" ? "active" : ""}>
              <input type="radio" name="orientation" checked={orientation === "horizontal"} onChange={() => setOrientation("horizontal")} />
              <span>
                Горизонтальный 16:9
                <small>YouTube, сайт</small>
              </span>
            </label>
          </div>
        </fieldset>
        <p className="muted small">
          Ролик 20 секунд плюс заставка с логотипом и moonra.pro, логотип в углу всего ролика (текущий фирменный стиль). Около
          $0,4. Завод не пишет «лучшая цена», «скидка» и обещания, которые нельзя подтвердить (закон о рекламе).
        </p>
        <button type="submit" className="primary" disabled={busy || !data.connected}>
          Заказать ролик
        </button>
      </form>

      <FactoryJourneys connected={data.connected} onOrdered={(d) => setData(d as FactoryOut)} />

      <section className="card">
        <h3 style={{ marginTop: 0 }}>Рекламные ролики</h3>
        {data.videos.length === 0 ? (
          <p className="muted">Пока роликов нет.</p>
        ) : (
          <div className="factory-videos">
            {data.videos.map((v) => (
              <article key={v.id} className="card" style={{ margin: 0 }}>
                <p className="muted small" style={{ marginTop: 0 }}>
                  {AUDIENCES.find(([k]) => k === v.audience)?.[1]} · {v.lang.toUpperCase()}
                  {v.market ? ` · ${v.market}` : ""} · {v.orientation === "horizontal" ? "16:9" : "9:16"}
                  {v.voice ? "" : " · без голоса"} · {new Date(v.requested_at).toLocaleString("ru-RU")}
                </p>
                {v.video_url ? (
                  <video src={v.video_url} controls preload="metadata" style={{ width: "100%", maxWidth: v.orientation === "horizontal" ? 560 : 320, borderRadius: 8 }} />
                ) : (
                  <p>
                    <span className={v.status === "failed" ? "badge warn" : "badge"}>{STATUS[v.status]}</span>
                  </p>
                )}
                {v.title && <h4 style={{ marginBottom: 4 }}>{v.title}</h4>}
                {v.caption && <p className="small" style={{ whiteSpace: "pre-wrap" }}>{v.caption}</p>}
                {v.hashtags && <p className="muted small">{v.hashtags}</p>}
                {v.video_url && (
                  <p className="actions">
                    <a className="secondary" href={v.video_url} download target="_blank" rel="noreferrer">
                      Скачать
                    </a>{" "}
                    {v.caption && (
                      <button
                        type="button"
                        className="link"
                        onClick={() => void navigator.clipboard?.writeText(`${v.caption}\n\n${v.hashtags ?? ""}`.trim())}
                      >
                        Скопировать подпись
                      </button>
                    )}
                  </p>
                )}
                {v.idea && <p className="muted small">Идея: {v.idea}</p>}
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
