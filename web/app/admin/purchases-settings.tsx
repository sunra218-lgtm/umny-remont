"use client";

import { useEffect, useState } from "react";

import { api, errorText } from "@/lib/api";
import type { PurchasesSettings } from "@/lib/types";

import { ErrorNote } from "../components";

/** Переключатели «Купил сам» и «Найти дешевле» и ссылки поиска (можно вписать партнёрские). */
export function PurchasesSettingsCard() {
  const [cfg, setCfg] = useState<PurchasesSettings | null>(null);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<PurchasesSettings>("/admin/purchases/settings")
      .then(setCfg)
      .catch((err) => setError(errorText(err)));
  }, []);

  async function save(next: PurchasesSettings) {
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      setCfg(await api<PurchasesSettings>("/admin/purchases/settings", { method: "PUT", body: next }));
      setSaved(true);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  if (!cfg) return <ErrorNote text={error} />;
  const setLink = (n: number, patch: Partial<{ title: string; url: string }>) =>
    setCfg({ ...cfg, links: cfg.links.map((l, i) => (i === n ? { ...l, ...patch } : l)) });

  return (
    <div className="card" style={{ marginBottom: 16 }}>
      <h2 style={{ marginTop: 0 }}>Закупки по смете</h2>
      <p className="muted">Переключение действует сразу для всех объектов.</p>
      <div className="row between">
        <div>
          <b>«Купил сам»: {cfg.own_enabled ? "включено" : "выключено"}</b>
          <div className="small muted">Заказчик и строитель вносят покупки с фото чека или накладной, видно «по смете / куплено / осталось».</div>
        </div>
        <button type="button" className="secondary" disabled={busy} onClick={() => void save({ ...cfg, own_enabled: !cfg.own_enabled })}>
          {cfg.own_enabled ? "Выключить" : "Включить"}
        </button>
      </div>
      <div className="row between" style={{ marginTop: 12 }}>
        <div>
          <b>«Найти дешевле»: {cfg.search_enabled ? "включено" : "выключено"}</b>
          <div className="small muted">Цены того же товара во всех подключённых магазинах и ссылки на поиск.</div>
        </div>
        <button type="button" className="secondary" disabled={busy} onClick={() => void save({ ...cfg, search_enabled: !cfg.search_enabled })}>
          {cfg.search_enabled ? "Выключить" : "Включить"}
        </button>
      </div>
      <h3>Ссылки «Поискать ещё»</h3>
      <p className="small muted">
        {"{q}"} заменяется названием товара. Получите партнёрскую ссылку в сети (Яндекс Маркет, Admitad, Pampadu) — впишите её сюда, и покупки по ссылке принесут комиссию.
      </p>
      {cfg.links.map((l, n) => (
        <div key={n} className="row purchase-row">
          <input aria-label="Название" value={l.title} style={{ maxWidth: 180 }} onChange={(e) => setLink(n, { title: e.target.value })} />
          <input aria-label="Адрес поиска" value={l.url} onChange={(e) => setLink(n, { url: e.target.value })} />
          <button type="button" className="secondary small" onClick={() => setCfg({ ...cfg, links: cfg.links.filter((_, i) => i !== n) })}>
            Убрать
          </button>
        </div>
      ))}
      <div className="row">
        <button type="button" className="secondary small" onClick={() => setCfg({ ...cfg, links: [...cfg.links, { title: "", url: "https://" }] })}>
          Добавить ссылку
        </button>
        <button type="button" disabled={busy} onClick={() => void save(cfg)}>
          {busy ? "Сохраняем…" : "Сохранить ссылки"}
        </button>
        {saved && <span className="ok">Сохранено</span>}
      </div>
      <ErrorNote text={error} />
    </div>
  );
}
