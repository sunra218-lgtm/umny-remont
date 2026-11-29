"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { api, download, errorText } from "@/lib/api";
import { formatDate } from "@/lib/format";

import { ErrorNote } from "./components";

type Store = {
  id: string;
  code: string;
  title: string;
  url: string | null;
  is_active: boolean;
  last_run_at: string | null;
  last_result: { added?: number; updated?: number; hidden?: number; skipped?: number; problems?: string[]; error?: string } | null;
  items: number;
};

type ImportResult = { store: Store; added: number; updated: number; hidden: number; skipped: number; problems: string[] };

/** Магазины для дизайн-проекта: фид YML по адресу (обновляется раз в сутки) или файл Excel/CSV. */
export function StoresPanel() {
  const [stores, setStores] = useState<Store[] | null>(null);
  const [title, setTitle] = useState("");
  const [url, setUrl] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setStores(await api<Store[]>("/design/stores"));
    } catch (err) {
      setError(errorText(err));
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);

  async function act(fn: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    setDone(null);
    try {
      const res = await fn();
      if (res && typeof res === "object" && "added" in res) {
        const r = res as ImportResult;
        setDone(
          `${r.store.title}: новых ${r.added}, обновлено ${r.updated}, снято с продажи ${r.hidden}, ` +
            `не отделка ${r.skipped}.` + (r.problems.length ? ` Замечания: ${r.problems.slice(0, 3).join("; ")}` : ""),
        );
      }
      await load();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  function add(e: FormEvent) {
    e.preventDefault();
    void act(async () => {
      await api("/design/stores", { method: "POST", body: { title, url: url || null } });
      setTitle("");
      setUrl("");
    });
  }

  function upload(store: Store, file: File | undefined) {
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    void act(() => api<ImportResult>(`/design/stores/${store.id}/upload`, { method: "POST", form }));
  }

  return (
    <section className="card">
      <h2>Магазины для дизайн-проекта</h2>
      <p className="muted small">
        Товары магазинов попадают в каталог отделки: заказчик выбирает их в дизайне, а корзина собирается по этим
        ценам. Фид YML (формат Яндекс Маркета) обновляется раз в сутки. Если фида нет, загрузите файл по{" "}
        <button type="button" className="link" onClick={() => void download("/design/stores/template.xlsx")}>
          шаблону Excel
        </button>
        .
      </p>
      <ErrorNote text={error} />
      {done && <p className="note-warn small">{done}</p>}
      {stores === null ? null : stores.length === 0 ? (
        <p className="muted">Магазинов пока нет.</p>
      ) : (
        <ul className="list">
          {stores.map((s) => (
            <li key={s.id}>
              <div>
                <b>{s.title}</b> <span className="muted small">· товаров в каталоге: {s.items}</span>
                {!s.is_active && <span className="badge warn">отключён</span>}
                <div className="muted small">
                  {s.url ? `Фид: ${s.url}` : "Без фида — обновляется загрузкой файла"}
                  {s.last_run_at && ` · обновлён ${formatDate(s.last_run_at)}`}
                </div>
                {s.last_result?.error && <p className="error small">{s.last_result.error}</p>}
                <div className="row">
                  {s.is_active && s.url && (
                    <button type="button" className="secondary" disabled={busy} onClick={() => void act(() => api<ImportResult>(`/design/stores/${s.id}/refresh`, { method: "POST" }))}>
                      Обновить сейчас
                    </button>
                  )}
                  {s.is_active && (
                    <label className="secondary file-btn">
                      Загрузить файл
                      <input
                        type="file"
                        className="sr-only"
                        accept=".yml,.xml,.xlsx,.csv"
                        disabled={busy}
                        onChange={(e) => {
                          upload(s, e.target.files?.[0]);
                          e.target.value = "";
                        }}
                      />
                    </label>
                  )}
                  <button
                    type="button"
                    className="link"
                    disabled={busy}
                    onClick={() => void act(() => api(`/design/stores/${s.id}`, { method: "PATCH", body: { is_active: !s.is_active } }))}
                  >
                    {s.is_active ? "Отключить" : "Включить"}
                  </button>
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
      <form onSubmit={add} className="stack">
        <h3>Подключить магазин</h3>
        <label className="field-title">
          Название
          <input value={title} onChange={(e) => setTitle(e.target.value)} required minLength={2} maxLength={100} />
        </label>
        <label className="field-title">
          Адрес фида YML (https), если есть
          <input
            type="url"
            inputMode="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            pattern="https://.*"
            placeholder="https://shop.ru/export/yml.xml"
          />
        </label>
        <button type="submit" disabled={busy || title.trim().length < 2}>
          Подключить
        </button>
      </form>
    </section>
  );
}
