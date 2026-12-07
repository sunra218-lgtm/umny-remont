"use client";

import { useCallback, useEffect, useState } from "react";

import { api, errorText } from "@/lib/api";

import { ErrorNote } from "./components";

type Limits = { variants: number; images: number; videos: number };

export type DesignQuota = {
  on: boolean;
  tariff: string;
  tariff_title: string;
  limits: Limits;
  used: Limits & { styles: string[] };
  left: Limits;
  library_on: boolean;
  can_consent: boolean;
  consent: boolean;
};

function plural(n: number, one: string, few: string, many: string) {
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

  if (!q || (!q.on && !q.can_consent)) return null;
  return (
    <section className="card design-quota" aria-label="Что входит в тариф по дизайну">
      {q.on && (
        <>
          <h2 style={{ marginTop: 0 }}>Что входит в ваш тариф «{q.tariff_title}»</h2>
          <div className="quota-grid">
            {ROWS.map((r) => {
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
          {(q.left.images === 0 || q.left.variants === 0) && (
            <p className="small" style={{ marginBottom: 0 }}>
              Нужно больше — напишите куратору{q.tariff === "control" || q.tariff === "start" ? " или перейдите на тариф «Проект + Контроль»" : ""}.
            </p>
          )}
        </>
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
