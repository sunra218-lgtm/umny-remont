"use client";

import { useCallback, useEffect, useState } from "react";

import { api, download, errorText } from "@/lib/api";
import { formatDate, rub } from "@/lib/format";

import { ErrorNote } from "./components";

type PriceList = {
  org_id: string;
  org_name: string;
  can_edit: boolean;
  updated_at: string | null;
  items: { id: string; title: string; unit: string; unit_price_kop: number; in_design: boolean }[];
  design_covered: number;
  design_total: number;
};

type ImportResult = { imported: number; skipped: number; problems: string[]; price_list: PriceList };

/** Прайс бригады на работы: по нему заказчик видит стоимость своего дизайна и сравнивает бригады. */
export function PriceListPanel({ orgId }: { orgId: string }) {
  const [list, setList] = useState<PriceList | null>(null);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setList(await api<PriceList>(`/orgs/${orgId}/price-list`));
    } catch (err) {
      setError(errorText(err));
    }
  }, [orgId]);
  useEffect(() => {
    void load();
  }, [load]);

  async function upload(file: File | undefined) {
    if (!file) return;
    setBusy(true);
    setError(null);
    setDone(null);
    try {
      const form = new FormData();
      form.append("file", file);
      const r = await api<ImportResult>(`/orgs/${orgId}/price-list/import-xlsx`, { method: "POST", form });
      setList(r.price_list);
      setDone(
        `Загружено цен: ${r.imported}. Без цены: ${r.skipped}.` + (r.problems.length ? ` ${r.problems.slice(0, 3).join("; ")}` : ""),
      );
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  if (!list) return null; // у этой организации прайса быть не может или он скрыт
  if (!list.can_edit && list.items.length === 0) return null;
  return (
    <section className="card">
      <h2>Прайс на работы</h2>
      {list.items.length === 0 ? (
        <p className="muted">
          Прайса пока нет. Заказчики видят стоимость своего дизайн-проекта по ценам бригад, которые загрузили прайс, и
          могут сравнить их между собой.
        </p>
      ) : (
        <p>
          {list.items.length} работ · из работ дизайн-проекта есть {list.design_covered} из {list.design_total}
          {list.updated_at && <span className="muted small"> · обновлён {formatDate(list.updated_at)}</span>}
        </p>
      )}
      <ErrorNote text={error} />
      {done && <p className="note-warn small">{done}</p>}
      {list.can_edit && (
        <>
          <p className="muted small">
            Скачайте шаблон: в нём уже перечислены работы, которые считает дизайн-проект, и средние цены платформы для
            ориентира. Поставьте свои цены в столбце «Цена» и загрузите файл. Работы без цены считаются по средней цене.
          </p>
          <div className="row">
            <button type="button" className="secondary" onClick={() => void download(`/orgs/${orgId}/price-list/template.xlsx`)}>
              Скачать шаблон
            </button>
            <label className="secondary file-btn">
              {busy ? "Загружаем…" : "Загрузить прайс"}
              <input
                type="file"
                className="sr-only"
                accept=".xlsx"
                disabled={busy}
                onChange={(e) => {
                  void upload(e.target.files?.[0]);
                  e.target.value = "";
                }}
              />
            </label>
          </div>
        </>
      )}
      {list.items.length > 0 && (
        <>
          <button type="button" className="link" aria-expanded={open} onClick={() => setOpen(!open)}>
            {open ? "Скрыть цены" : "Показать цены"}
          </button>
          {open && (
            <ul className="list">
              {list.items.map((i) => (
                <li key={i.id} className="row between">
                  <span>{i.title}</span>
                  <b>
                    {rub(i.unit_price_kop)}/{i.unit}
                  </b>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  );
}
