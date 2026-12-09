"use client";

import { useEffect, useState } from "react";

/**
 * Сколько дизайна входит в тарифы сервиса: варианты дизайна, картинки комнат, видео-визуализации.
 * Числа — из админки «Дизайн и контент» (GET /design/quotas), выключенные тарифы и выключенные
 * лимиты не показываются. Страница /servis (landing.tsx) вставляет этот блок под примерами дизайна.
 */

type Quota = { code: string; title: string; variants: number; images: number; videos: number; revisions?: number };
type Pack = { key: string; title: string; about: string; price_rub: number; variants: number; images: number; revisions: number; videos: number };
type Quotas = { on: boolean; tariffs: Quota[]; packs?: Pack[]; revisions_on?: boolean };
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
    revisions: (n: number) => `${n} ${plural(n, "правка", "правки", "правок")} через Миру`,
    packsTitle: "Не хватило? Пакеты дизайна",
    packsNote: "Докупаются в кабинете на странице дизайна к любому тарифу и добавляются сразу после оплаты. Правка — пишете Мире, что поменять в понравившемся варианте, и она перерисовывает его, пока не скажете «Утвердить дизайн».",
    pack: (p: Pack) =>
      [
        p.variants ? `+${p.variants} ${plural(p.variants, "вариант", "варианта", "вариантов")}` : "",
        p.images ? `+${p.images} ${plural(p.images, "картинка", "картинки", "картинок")}` : "",
        p.revisions ? `${p.revisions} ${plural(p.revisions, "правка", "правки", "правок")}` : "",
        p.videos ? `+${p.videos} видео` : "",
      ]
        .filter(Boolean)
        .join(", "),
    price: (n: number) => `${n.toLocaleString("ru-RU")} ₽`,
    note: "Вариант — это стиль, в котором нарисованы комнаты; правки отделки внутри стиля вариант не тратят. Картинка — одна комната. Сколько уже использовано и сколько осталось, видно в кабинете на странице дизайна.",
  },
  en: {
    title: "How much design each plan includes",
    names: { control: "Control", project: "Design + Control" } as Record<string, string>,
    variants: (n: number) => `${n} design ${n === 1 ? "option" : "options"}`,
    images: (n: number) => `${n} room ${n === 1 ? "image" : "images"}`,
    videos: (n: number) => (n ? `${n} video ${n === 1 ? "walkthrough" : "walkthroughs"}` : "no video walkthrough"),
    trial: "to try",
    revisions: (n: number) => `${n} ${n === 1 ? "revision" : "revisions"} with Mira`,
    packsTitle: "Need more? Design packs",
    packsNote: "Add them to any plan from your dashboard; they apply right after payment. A revision: tell Mira what to change in the option you like and she redraws it until you press “Approve design”.",
    pack: (p: Pack) =>
      [
        p.variants ? `+${p.variants} ${p.variants === 1 ? "option" : "options"}` : "",
        p.images ? `+${p.images} ${p.images === 1 ? "image" : "images"}` : "",
        p.revisions ? `${p.revisions} ${p.revisions === 1 ? "revision" : "revisions"}` : "",
        p.videos ? `+${p.videos} video` : "",
      ]
        .filter(Boolean)
        .join(", "),
    price: (n: number) => `${n.toLocaleString("ru-RU")} ₽`,
    note: "An option is a style the rooms are drawn in; finish changes within a style don't use up an option. An image is one room. Your dashboard shows how many are used and left.",
  },
};

export function ServisDesignLimits({ lang }: { lang: "ru" | "en" }) {
  const T = TEXT[lang];
  const [rows, setRows] = useState<Quota[] | null>(null);
  const [packs, setPacks] = useState<Pack[]>([]);
  const [revOn, setRevOn] = useState(false);
  useEffect(() => {
    Promise.all([
      fetch("/api/v1/design/quotas").then((r) => (r.ok ? (r.json() as Promise<Quotas>) : null)),
      fetch("/api/v1/nadzor/tariffs").then((r) => (r.ok ? (r.json() as Promise<TariffFlags>) : null)),
    ])
      .then(([q, t]) => {
        setPacks(q?.packs ?? []);
        setRevOn(!!q?.revisions_on);
        if (!q || !q.on) return setRows([]);
        const country = t?.countries.find((c) => c.code === t.default_country);
        const enabled = (code: string) => !country || country.tariffs.some((x) => x.code === code && x.enabled);
        setRows(q.tariffs.filter((x) => (CODES as readonly string[]).includes(x.code) && enabled(x.code) && x.images > 0));
      })
      .catch(() => setRows([]));
  }, []);
  if (!rows || (rows.length === 0 && packs.length === 0)) return null;
  return (
    <div className="servis-design-limits" style={{ marginTop: 24 }}>
      {rows.length > 0 && <h3 className="sec-sub">{T.title}</h3>}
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
              {revOn && !!r.revisions && <li>{T.revisions(r.revisions)}</li>}
            </ul>
          </div>
        ))}
      </div>
      {rows.length > 0 && (
        <p className="small" style={{ marginTop: 12 }}>
          {T.note}
        </p>
      )}
      {packs.length > 0 && (
        <>
          <h3 className="sec-sub" style={{ marginTop: 20 }}>
            {T.packsTitle}
          </h3>
          <div className="cards">
            {packs.map((p) => (
              <div className="card" key={p.key}>
                <h3>{p.title}</h3>
                <p style={{ margin: "4px 0" }}>
                  <b>{T.price(p.price_rub)}</b>
                </p>
                <p className="small" style={{ margin: 0 }}>
                  {T.pack(p)}
                </p>
              </div>
            ))}
          </div>
          <p className="small" style={{ marginTop: 12 }}>
            {T.packsNote}
          </p>
        </>
      )}
    </div>
  );
}
