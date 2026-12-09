"use client";

import { useCallback, useEffect, useState } from "react";

import { api, errorText } from "@/lib/api";

import { ErrorNote } from "./components";

type Limits = { variants: number; images: number; videos: number; revisions: number };

export type DesignPack = {
  key: string;
  title: string;
  about: string;
  price_rub: number;
  variants: number;
  images: number;
  revisions: number;
  videos: number;
};

export type DesignQuota = {
  on: boolean;
  tariff: string;
  tariff_title: string;
  limits: Limits;
  extra: Limits;
  used: Limits & { styles: string[] };
  left: Limits;
  packs_on: boolean;
  packs: DesignPack[];
  bought: { id: string; title: string; status: string; price_minor: number; created_at: string }[];
  revisions_on: boolean;
  finalized_at: string | null;
  library_on: boolean;
  can_consent: boolean;
  consent: boolean;
};

export function rub(n: number) {
  return `${n.toLocaleString("ru-RU")} ₽`;
}

/** Что входит в пакет — одной строкой: «+1 вариант, +10 картинок, 2 правки». */
export function packParts(p: Pick<DesignPack, "variants" | "images" | "revisions" | "videos">) {
  const parts: string[] = [];
  if (p.variants) parts.push(`+${p.variants} ${plural(p.variants, "вариант", "варианта", "вариантов")} дизайна`);
  if (p.images) parts.push(`+${p.images} ${plural(p.images, "картинка", "картинки", "картинок")}`);
  if (p.revisions) parts.push(`${p.revisions} ${plural(p.revisions, "правка", "правки", "правок")}`);
  if (p.videos) parts.push(`+${p.videos} видео`);
  return parts.join(", ");
}

export function plural(n: number, one: string, few: string, many: string) {
  const m10 = n % 10;
  const m100 = n % 100;
  if (m10 === 1 && m100 !== 11) return one;
  if (m10 >= 2 && m10 <= 4 && (m100 < 10 || m100 >= 20)) return few;
  return many;
}

const ROWS: { key: keyof Limits; title: string; hint: string }[] = [
  {
    key: "variants",
    title: "Варианты дизайна",
    hint: "Вариант — это стиль, в котором Мира нарисовала комнаты. Правки отделки внутри стиля вариант не тратят.",
  },
  {
    key: "images",
    title: "Картинки комнат",
    hint: "Одна картинка — одна комната. Перерисовка после правок тоже считается. Неудачные не считаются.",
  },
  {
    key: "revisions",
    title: "Правки через Миру",
    hint: "Пишете Мире, что поменять в нарисованном варианте, — она перерисует его. Картинки правки не тратят картинки.",
  },
  {
    key: "videos",
    title: "Видео-визуализации",
    hint: "Ролик-презентация проекта из готовых картинок комнат.",
  },
];

/** Что входит в тариф по дизайну и сколько осталось: варианты, картинки, ролики.
 *  Лимиты задаёт администратор (админка → «Дизайн и контент»). Выключены — блока нет. */
export function DesignQuotaCard({ objectId, refresh }: { objectId: string; refresh?: string }) {
  const [q, setQ] = useState<DesignQuota | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [buying, setBuying] = useState<string | null>(null);
  const [buyError, setBuyError] = useState<string | null>(null);

  async function buy(key: string) {
    setBuying(key);
    setBuyError(null);
    try {
      const c = await api<{ pay_url: string | null }>(`/objects/${objectId}/design/packs/${key}`, { method: "POST" });
      if (c.pay_url) window.location.href = c.pay_url;
    } catch (err) {
      setBuyError(errorText(err));
    } finally {
      setBuying(null);
    }
  }

  const load = useCallback(() => {
    api<DesignQuota>(`/objects/${objectId}/design/quota`)
      .then(setQ)
      .catch(() => setQ(null));
  }, [objectId]);
  useEffect(load, [load, refresh]);

  async function consent(agree: boolean) {
    setBusy(true);
    setError(null);
    try {
      setQ(await api<DesignQuota>(`/objects/${objectId}/design/content-consent`, { method: "PUT", body: { agree } }));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  if (!q || (!q.on && !q.can_consent && !q.packs_on)) return null;
  const rows = ROWS.filter((r) => r.key !== "revisions" || q.revisions_on || q.limits.revisions > 0);
  const extraAny = q.extra.variants + q.extra.images + q.extra.revisions + q.extra.videos > 0;
  return (
    <section className="card design-quota" aria-label="Что входит в тариф по дизайну">
      {q.on && (
        <>
          <h2 style={{ marginTop: 0 }}>Что входит в ваш тариф «{q.tariff_title}»</h2>
          <div className="quota-grid">
            {rows.map((r) => {
              const total = q.limits[r.key];
              const used = q.used[r.key];
              const left = q.left[r.key];
              const pct = total > 0 ? Math.min(100, Math.round((used / total) * 100)) : 0;
              return (
                <div key={r.key} className="quota-item">
                  <div className="muted small">{r.title}</div>
                  {total > 0 ? (
                    <>
                      <div className="quota-num">
                        <b>{left}</b> <span className="muted">из {total} осталось</span>
                      </div>
                      <div className="quota-bar" aria-hidden="true">
                        <span style={{ width: `${pct}%` }} />
                      </div>
                      <div className="muted small">
                        {q.extra[r.key] > 0 && `из них ${q.extra[r.key]} из пакетов · `}
                        использовано {used}
                        {r.key === "variants" && q.used.styles.length > 0 && ` (${q.used.styles.length} ${plural(q.used.styles.length, "стиль", "стиля", "стилей")})`}
                      </div>
                    </>
                  ) : (
                    <div className="quota-num muted">не входит в тариф</div>
                  )}
                  <p className="muted small" style={{ margin: "6px 0 0" }}>
                    {r.hint}
                  </p>
                </div>
              );
            })}
          </div>
          {extraAny && (
            <p className="muted small" style={{ marginBottom: 0 }}>
              Купленные пакеты: {q.bought.filter((b) => b.status === "paid").map((b) => b.title).join(", ")}.
            </p>
          )}
          {!q.packs_on && (q.left.images === 0 || q.left.variants === 0) && (
            <p className="small" style={{ marginBottom: 0 }}>
              Нужно больше — напишите куратору{q.tariff === "control" || q.tariff === "start" ? " или перейдите на тариф «Проект + Контроль»" : ""}.
            </p>
          )}
        </>
      )}
      {q.packs_on && q.packs.length > 0 && (
        <div style={{ marginTop: q.on ? 16 : 0 }} id="design-packs">
          <h3 style={{ margin: "0 0 4px" }}>Пакеты дизайна</h3>
          <p className="muted small" style={{ marginTop: 0 }}>
            Хочется больше вариантов или довести понравившийся до идеала — докупите пакет. Он добавляется к тарифу сразу после оплаты.
          </p>
          <div className="quota-grid">
            {q.packs.map((p) => (
              <div key={p.key} className="quota-item">
                <b>{p.title}</b>
                <div className="quota-num">
                  <b>{rub(p.price_rub)}</b>
                </div>
                <div className="small">{packParts(p)}</div>
                {p.about && (
                  <p className="muted small" style={{ margin: "6px 0 8px" }}>
                    {p.about}
                  </p>
                )}
                <button type="button" className="small" disabled={buying !== null} onClick={() => void buy(p.key)}>
                  {buying === p.key ? "Открываем оплату…" : "Купить"}
                </button>
              </div>
            ))}
          </div>
          <ErrorNote text={buyError} />
        </div>
      )}
      {q.can_consent && (
        <div className="boxed" style={{ marginTop: q.on ? 16 : 0 }}>
          <label className="row" style={{ alignItems: "flex-start", gap: 10, flexWrap: "nowrap", justifyContent: "flex-start" }}>
            <input type="checkbox" checked={q.consent} disabled={busy} onChange={(e) => void consent(e.target.checked)} style={{ marginTop: 4, width: 18, height: 18, flex: "none" }} />
            <span>
              Разрешаю moonra использовать непринятые варианты дизайна (картинки комнат и ролики, которые не вошли в итоговый проект)
              в своих роликах и публикациях — без моего имени, адреса, плана и любых данных о квартире.{" "}
              <a href="/legal/content-consent" target="_blank" rel="noreferrer">
                Условия
              </a>
              . Это необязательно: без согласия всё работает так же. Отозвать можно здесь же в любой момент.
            </span>
          </label>
          <ErrorNote text={error} />
        </div>
      )}
    </section>
  );
}

type Revision = {
  id: string;
  style: string;
  room_key: string | null;
  text: string;
  created_at: string;
  status: "queued" | "done" | "failed";
};

type RoomRef = { key: string; name: string };

/** Правки через Миру и «Утвердить дизайн». Клиент пишет своими словами, что поменять в
 *  нарисованном варианте, — нейросеть перерисовывает его с учётом прежних правок. Выключается
 *  в админке → «Функции». В «Ремонте с душой» блока нет (там дизайнер-человек). */
export function DesignRevisionsCard({
  objectId,
  rooms,
  style,
  styleTitle,
  drawing,
  canEdit,
  refresh,
  onChanged,
}: {
  objectId: string;
  rooms: RoomRef[];
  style: string;
  styleTitle: string;
  drawing: boolean;
  canEdit: boolean;
  refresh?: string;
  onChanged: () => void;
}) {
  const [q, setQ] = useState<DesignQuota | null>(null);
  const [revs, setRevs] = useState<Revision[]>([]);
  const [text, setText] = useState("");
  const [room, setRoom] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    Promise.all([api<DesignQuota>(`/objects/${objectId}/design/quota`), api<Revision[]>(`/objects/${objectId}/design/revisions`)])
      .then(([a, b]) => {
        setQ(a);
        setRevs(b);
      })
      .catch(() => setQ(null));
  }, [objectId]);
  useEffect(load, [load, refresh]);

  async function act(fn: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      load();
      onChanged();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  if (!q || !q.revisions_on) return null;
  const final = !!q.finalized_at;
  const drawn = q.used.styles.includes(style);
  const names = new Map(rooms.map((r) => [r.key, r.name]));
  const left = q.left.revisions;
  const noLimit = !q.on;
  const canSend = canEdit && drawn && !drawing && !final && (noLimit || left > 0) && text.trim().length >= 3;

  return (
    <section className="card" aria-label="Правки через Миру">
      <div className="row between" style={{ alignItems: "baseline" }}>
        <h2 style={{ margin: 0 }}>Правки через Миру</h2>
        {!noLimit && (
          <span className="muted small">
            осталось правок: <b>{left}</b> из {q.limits.revisions}
          </span>
        )}
      </div>
      {final ? (
        <div className="boxed" style={{ marginTop: 12 }}>
          <b>Дизайн утверждён{styleTitle ? ` — «${styleTitle}»` : ""}.</b>{" "}
          <span className="muted">
            {new Date(q.finalized_at as string).toLocaleDateString("ru-RU")} вы зафиксировали этот вариант как итоговый. Бригаду, смету и
            ролик можно делать дальше.
          </span>
          {canEdit && (
            <p style={{ margin: "10px 0 0" }}>
              <button type="button" className="secondary small" disabled={busy} onClick={() => void act(() => api(`/objects/${objectId}/design/reopen`, { method: "POST" }))}>
                Вернуть на доработку
              </button>
            </p>
          )}
        </div>
      ) : (
        <>
          <p className="muted" style={{ marginTop: 6 }}>
            Не всё нравится на картинках? Напишите своими словами, что поменять в варианте{styleTitle ? ` «${styleTitle}»` : ""}, — Мира
            перерисует его. Каждая следующая правка учитывает прежние. Когда вариант нравится — нажмите «Утвердить дизайн».
          </p>
          {!drawn ? (
            <p className="small">Сначала нарисуйте хотя бы одну комнату этого варианта — правка меняет готовые картинки.</p>
          ) : (
            <>
              <label className="small" htmlFor="rev-text">
                Что поменять
              </label>
              <textarea
                id="rev-text"
                rows={3}
                maxLength={1000}
                value={text}
                disabled={!canEdit || busy}
                onChange={(e) => setText(e.target.value)}
                placeholder="Например: стены светлее, пол потемнее, убрать ковёр, больше зелени"
                style={{ width: "100%" }}
              />
              <div className="row" style={{ gap: 10, marginTop: 8, flexWrap: "wrap" }}>
                <label className="small">
                  Где:{" "}
                  <select value={room} onChange={(e) => setRoom(e.target.value)} disabled={!canEdit || busy}>
                    <option value="">весь вариант</option>
                    {rooms.map((r) => (
                      <option key={r.key} value={r.key}>
                        {r.name}
                      </option>
                    ))}
                  </select>
                </label>
                <button
                  type="button"
                  disabled={!canSend || busy}
                  onClick={() =>
                    void act(async () => {
                      await api(`/objects/${objectId}/design/revisions`, { method: "POST", body: { text, room_key: room || null } });
                      setText("");
                    })
                  }
                >
                  {busy ? "Отправляем…" : drawing ? "Мира рисует…" : "Отправить Мире"}
                </button>
                {canEdit && (
                  <button type="button" className="secondary" disabled={busy || drawing} onClick={() => void act(() => api(`/objects/${objectId}/design/finalize`, { method: "POST" }))}>
                    Утвердить дизайн
                  </button>
                )}
              </div>
              {!noLimit && left === 0 && (
                <p className="small" style={{ marginBottom: 0 }}>
                  Правки закончились.{" "}
                  {q.packs_on && q.packs.some((p) => p.revisions > 0) ? (
                    <a href="#design-packs">Докупить правки в «Пакетах дизайна»</a>
                  ) : (
                    "Нужно больше — напишите куратору."
                  )}
                </p>
              )}
            </>
          )}
        </>
      )}
      <ErrorNote text={error} />
      {revs.length > 0 && (
        <details style={{ marginTop: 12 }}>
          <summary className="small">Ваши правки ({revs.length})</summary>
          <ul className="small" style={{ margin: "8px 0 0", paddingLeft: 18 }}>
            {revs.map((r) => (
              <li key={r.id}>
                {new Date(r.created_at).toLocaleDateString("ru-RU")} · {r.room_key ? names.get(r.room_key) ?? "комната" : "весь вариант"}: «{r.text}»
                {r.status === "queued" && <span className="muted"> — рисуется</span>}
                {r.status === "failed" && <span className="muted"> — не получилось, правка не списана</span>}
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
