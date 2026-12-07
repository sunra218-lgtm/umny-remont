"use client";

import { useEffect, useState } from "react";

import { api, errorText } from "@/lib/api";

import { ErrorNote } from "../components";

type Frame = { n: string; dur: number; step: string; text: string; preview: string };
type Journey = { id: string; title: string; tariff: string; hook: string; narration: string; seconds: number; frames: Frame[] };
type JourneysOut = { enabled: boolean; ready: boolean; items: Journey[] };

/** Готовые ролики «Путь клиента по тарифам»: свои кадры (экраны moonra с плашкой «Пример») и
 *  фиксированная озвучка. Завод только собирает ролик: приближение, голос, субтитры, логотип. */
export function FactoryJourneys({ connected, onOrdered }: { connected: boolean; onOrdered: (d: unknown) => void }) {
  const [data, setData] = useState<JourneysOut | null>(null);
  const [voice, setVoice] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);

  useEffect(() => {
    api<JourneysOut>("/admin/factory/journeys")
      .then(setData)
      .catch((err) => setError(errorText(err)));
  }, []);

  async function toggle() {
    if (!data) return;
    setBusy("switch");
    setError(null);
    try {
      setData(await api<JourneysOut>("/admin/factory/journeys/switch", { method: "PUT", body: { on: !data.enabled } }));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(null);
    }
  }

  async function order(id: string, orientation: "vertical" | "horizontal") {
    setBusy(id + orientation);
    setError(null);
    setNote(null);
    try {
      const d = await api(`/admin/factory/journeys/${id}/order`, { method: "POST", body: { voice, orientation } });
      onOrdered(d);
      setNote(`Ролик ${id} (${orientation === "vertical" ? "9:16" : "16:9"}) заказан. Он придёт в Telegram-бот завода на приёмку, после «Принять» появится ниже в «Рекламных роликах».`);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(null);
    }
  }

  if (!data) return error ? <ErrorNote text={error} /> : null;

  return (
    <section className="card">
      <div className="row between">
        <h3 style={{ margin: 0 }}>Готовые ролики «Путь клиента по тарифам»: {data.enabled ? "включены" : "выключены"}</h3>
        <button type="button" className="secondary small" disabled={busy !== null} onClick={() => void toggle()}>
          {data.enabled ? "Выключить" : "Включить"}
        </button>
      </div>
      <ErrorNote text={error} />
      {note && <p className="devnote">{note}</p>}
      {data.enabled && (
        <>
          <p className="muted small">
            Пять роликов по 40–50 секунд: клиент проходит весь путь — тариф, дизайн, смета, материалы, этапы, приёмка, итоговая цена.
            Кадры — настоящие экраны moonra на примере квартиры 54,3 м², на каждом плашка «Пример». Текст озвучки готов и
            проверен на закон о рекламе; завод только собирает ролик из кадров. Картинки и видео не генерируются — платится
            только озвучка.
          </p>
          {!data.ready && (
            <p className="note-warn">Завод забирает кадры с сайта по https: на сервере нужен PUBLIC_BASE_URL=https://moonra.pro.</p>
          )}
          <label style={{ maxWidth: 320 }}>
            Звук
            <select value={voice ? "1" : "0"} onChange={(e) => setVoice(e.target.value === "1")}>
              <option value="1">С озвучкой и субтитрами</option>
              <option value="0">Без голоса, только субтитры</option>
            </select>
          </label>
          <div className="factory-journeys">
            {data.items.map((j) => (
              <article key={j.id} className="card" style={{ margin: 0 }}>
                <p className="muted small" style={{ marginTop: 0 }}>
                  {j.id} · {j.tariff} · {String(j.seconds + 2.5).replace(".", ",")} с
                </p>
                <h4 style={{ margin: "0 0 6px" }}>{j.title}</h4>
                <div className="journey-strip">
                  {j.frames.map((f) => (
                    <img key={f.n} src={f.preview} alt={`${f.step}: ${f.text}`} title={`${f.step}: ${f.text} · ${f.dur} с`} loading="lazy" />
                  ))}
                </div>
                <p className="small" style={{ margin: "6px 0" }}>
                  <b>Первая фраза:</b> {j.hook}
                </p>
                <button type="button" className="link" onClick={() => setOpen(open === j.id ? null : j.id)}>
                  {open === j.id ? "Скрыть текст и кадры" : "Текст и кадры"}
                </button>
                {open === j.id && (
                  <>
                    <p className="small" style={{ whiteSpace: "pre-wrap" }}>{j.narration}</p>
                    <ol className="small muted">
                      {j.frames.map((f) => (
                        <li key={f.n}>
                          {f.step}: {f.text} · {f.dur} с
                        </li>
                      ))}
                    </ol>
                  </>
                )}
                <p className="actions">
                  <button type="button" className="primary small" disabled={!connected || !data.ready || busy !== null} onClick={() => void order(j.id, "vertical")}>
                    {busy === j.id + "vertical" ? "Отправляю…" : "Заказать 9:16"}
                  </button>{" "}
                  <button type="button" className="secondary small" disabled={!connected || !data.ready || busy !== null} onClick={() => void order(j.id, "horizontal")}>
                    {busy === j.id + "horizontal" ? "Отправляю…" : "Заказать 16:9"}
                  </button>
                </p>
              </article>
            ))}
          </div>
        </>
      )}
    </section>
  );
}
