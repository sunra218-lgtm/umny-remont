"use client";

import { useEffect, useState } from "react";

import { api, errorText } from "@/lib/api";

import { ErrorNote } from "../components";

type Flags = { packs_on: boolean; revisions_on: boolean };

const ITEMS: { key: keyof Flags; title: string; on: string; off: string }[] = [
  {
    key: "packs_on",
    title: "Пакеты дизайна (докупка)",
    on: "Клиент видит на странице дизайна «Пакеты дизайна» и докупает варианты, картинки и правки. Состав и цены — вкладка «Дизайн и контент». Пакеты показаны и на странице /servis.",
    off: "Купить пакет нельзя, блока нет ни в кабинете, ни на сайте. Уже купленное у клиентов остаётся.",
  },
  {
    key: "revisions_on",
    title: "Правки через Миру и «Утвердить дизайн»",
    on: "Клиент пишет, что поменять в нарисованном варианте, — нейросеть перерисовывает его (сколько правок входит в тариф — «Дизайн и контент»). Кнопка «Утвердить дизайн» фиксирует итоговый вариант.",
    off: "Блока правок и кнопки «Утвердить дизайн» нет. Отделку клиент меняет как раньше — кнопкой «Заменить».",
  },
];

/** Выключатели пакетов дизайна и правок через Миру (админка → «Функции»). */
export function DesignPacksSwitch() {
  const [flags, setFlags] = useState<Flags | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Flags>("/admin/design/packs")
      .then(setFlags)
      .catch((err) => setError(errorText(err)));
  }, []);

  async function toggle(key: keyof Flags) {
    if (!flags) return;
    setBusy(true);
    setError(null);
    try {
      setFlags(await api<Flags>("/admin/design/packs", { method: "PUT", body: { [key]: !flags[key] } }));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card" style={{ marginBottom: 16 }}>
      <h2 style={{ marginTop: 0 }}>Пакеты и правки дизайна</h2>
      {ITEMS.map((it) => (
        <div key={it.key} className="boxed" style={{ marginBottom: 12 }}>
          <div className="row between">
            <b>
              {it.title}: {flags ? (flags[it.key] ? "включено" : "выключено") : "…"}
            </b>
            <button type="button" className="secondary small" disabled={busy || !flags} onClick={() => void toggle(it.key)}>
              {flags?.[it.key] ? "Выключить" : "Включить"}
            </button>
          </div>
          <p className="muted small" style={{ margin: "6px 0 0" }}>
            {flags && !flags[it.key] ? it.off : it.on}
          </p>
        </div>
      ))}
      <ErrorNote text={error} />
    </div>
  );
}
