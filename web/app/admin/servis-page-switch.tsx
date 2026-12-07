"use client";

import { useEffect, useState } from "react";

import { api, errorText } from "@/lib/api";

import { ErrorNote } from "../components";

/** Выключатель страницы сайта /servis «Сервис и тарифы» и ссылок на неё (меню, главная, подвал). */
export function ServisPageSwitch() {
  const [on, setOn] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<{ servis_page: boolean }>("/site/settings")
      .then((d) => setOn(d.servis_page))
      .catch((err) => setError(errorText(err)));
  }, []);

  async function toggle() {
    if (on === null) return;
    setBusy(true);
    setError(null);
    try {
      const d = await api<{ servis_page: boolean }>("/admin/site/servis-page", {
        method: "PUT",
        body: { on: !on },
      });
      setOn(d.servis_page);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card" style={{ marginBottom: 16 }}>
      <div className="row between">
        <h2 style={{ margin: 0 }}>Страница «Сервис и тарифы» на сайте: {on === null ? "…" : on ? "включена" : "выключена"}</h2>
        <button type="button" className="secondary small" disabled={busy || on === null} onClick={() => void toggle()}>
          {on ? "Выключить" : "Включить"}
        </button>
      </div>
      <p className="muted" style={{ margin: "8px 0 0" }}>
        {on === false
          ? "Страницы /servis нет в меню, на главной и в подвале; по прямой ссылке посетитель видит «Раздел обновляется»."
          : "Страница moonra.pro/servis: модель «сервис без взаиморасчётов» — заказчик платит строителю напрямую, мы продаём сервис. Цены берутся из вкладки «Надзор и CRM»: выключенный там тариф не показывается."}{" "}
        {on !== false && (
          <a href="/servis" target="_blank" rel="noreferrer">
            Открыть страницу
          </a>
        )}
      </p>
      <ErrorNote text={error} />
    </div>
  );
}
