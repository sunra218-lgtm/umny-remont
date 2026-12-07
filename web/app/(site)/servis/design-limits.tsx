"use client";

import { useEffect, useState } from "react";

/**
 * Сколько дизайна входит в тарифы сервиса: варианты дизайна, картинки комнат, видео-визуализации.
 * Числа — из админки «Дизайн и контент» (GET /design/quotas), выключенные тарифы и выключенные
 * лимиты не показываются. Страница /servis (landing.tsx) вставляет этот блок под примерами дизайна.
 */

type Quota = { code: string; title: string; variants: number; images: number; videos: number };
type Quotas = { on: boolean; tariffs: Quota[] };
type TariffFlags = { countries: { code: string; tariffs: { code: string; enabled: boolean }[] }[]; default_country: string };

const CODES = ["control", "project"] as const;

function plural(n: number, one: string, few: string, many: string) {
  const m10 = n % 10;
  const m100 = n % 100;
  if (m10 === 1 && m100 !== 11) return one;
  if (m10 >= 2 && m10 <= 4 && (m100 < 10 || m100 >= 20)) return few;
  return many;
}

const TEXT = {
  ru: {
    title: "Сколько дизайна входит в тариф",
    names: { control: "Контроль", project: "Проект + Контроль" } as Record<string, string>,
    variants: (n: number) => `${n} ${plural(n, "вариант", "варианта", "вариантов")} дизайна`,
    images: (n: number) => `${n} ${plural(n, "картинка", "картинки", "картинок")} комнат`,
    videos: (n: number) => (n ? `${n} ${plural(n, "видео-визуализация", "видео-визуализации", "видео-визуализаций")}` : "без видео-визуализации"),
    trial: "на пробу",
    note: "Вариант — это стиль, в котором нарисованы комнаты; правки отделки внутри стиля вариант не тратят. Картинка — одна комната. Сколько уже использовано и сколько осталось, видно в кабинете на странице дизайна.",
  },
  en: {
    title: "How much design each plan includes",
    names: { control: "Control", project: "Design + Control" } as Record<string, string>,
    variants: (n: number) => `${n} design ${n === 1 ? "option" : "options"}`,
    images: (n: number) => `${n} room ${n === 1 ? "image" : "images"}`,
    videos: (n: number) => (n ? `${n} video ${n === 1 ? "walkthrough" : "walkthroughs"}` : "no video walkthrough"),
    trial: "to try",
    note: "An option is a style the rooms are drawn in; finish changes within a style don't use up an option. An image is one room. Your dashboard shows how many are used and left.",
  },
};

export function ServisDesignLimits({ lang }: { lang: "ru" | "en" }) {
  const T = TEXT[lang];
  const [rows, setRows] = useState<Quota[] | null>(null);
  useEffect(() => {
    Promise.all([
      fetch("/api/v1/design/quotas").then((r) => (r.ok ? (r.json() as Promise<Quotas>) : null)),
      fetch("/api/v1/nadzor/tariffs").then((r) => (r.ok ? (r.json() as Promise<TariffFlags>) : null)),
    ])
      .then(([q, t]) => {
        if (!q || !q.on) return setRows([]);
        const country = t?.countries.find((c) => c.code === t.default_country);
        const enabled = (code: string) => !country || country.tariffs.some((x) => x.code === code && x.enabled);
        setRows(q.tariffs.filter((x) => (CODES as readonly string[]).includes(x.code) && enabled(x.code) && x.images > 0));
      })
      .catch(() => setRows([]));
  }, []);
  if (!rows || rows.length === 0) return null;
  return (
    <div className="servis-design-limits" style={{ marginTop: 24 }}>
      <h3 className="sec-sub">{T.title}</h3>
      <div className="cards">
        {rows.map((r) => (
          <div className="card" key={r.code}>
            <h3>{T.names[r.code] ?? r.title}</h3>
            <ul style={{ margin: "8px 0 0", paddingLeft: 18 }}>
              <li>
                <b>{T.variants(r.variants)}</b>
                {r.code === "control" && ` ${T.trial}`}
              </li>
              <li>{T.images(r.images)}</li>
              <li>{T.videos(r.videos)}</li>
            </ul>
          </div>
        ))}
      </div>
      <p className="small" style={{ marginTop: 12 }}>
        {T.note}
      </p>
    </div>
  );
}
