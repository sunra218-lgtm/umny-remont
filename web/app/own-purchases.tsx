"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { api, errorText } from "@/lib/api";
import { parseRub, qty, rub } from "@/lib/format";
import type { OwnPurchases, PlanLine, PriceSearch, RepairObject } from "@/lib/types";

import { ErrorNote } from "./components";

const DOC_LABELS: Record<string, string> = { receipt: "Чек", invoice: "Накладная", other: "Документ" };

/** «Купил сам» и «Найти дешевле» на странице объекта (docs/purchases.md). */
export function OwnPurchasesSection({ obj }: { obj: RepairObject }) {
  const [data, setData] = useState<OwnPurchases | null>(null);
  const [adding, setAdding] = useState(false);
  const [search, setSearch] = useState<PlanLine | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setData(await api<OwnPurchases>(`/objects/${obj.id}/own-purchases`));
    } catch (err) {
      setError(errorText(err));
    }
  }, [obj.id]);
  useEffect(() => void load(), [load]);

  if (!data) return error ? <ErrorNote text={error} /> : null;
  if (!data.own_enabled && !data.search_enabled) return null;
  if (data.plan.length === 0 && data.purchases.length === 0 && !data.can_add) return null;

  async function remove(id: string) {
    setError(null);
    try {
      await api(`/own-purchases/${id}`, { method: "DELETE" });
      await load();
    } catch (err) {
      setError(errorText(err));
    }
  }

  return (
    <section className="card" id="own-purchases">
      <h2>Материалы по смете</h2>
      {data.own_enabled && (
        <p className="muted">
          Купили материалы сами — внесите покупку с фото чека или накладной. Видно, что уже куплено по смете и что осталось. Деньги идут напрямую в магазин, не через платформу.
        </p>
      )}
      {data.plan.length > 0 && (
        <>
          <p className="small muted">{data.estimate_title}</p>
          <ul className="list plan-lines">
            {data.plan.map((l) => {
              const done = Number(l.left_qty) === 0;
              return (
                <li key={l.estimate_item_id}>
                  <div>
                    <b>{l.title}</b>
                    {l.room && <span className="small muted"> · {l.room}</span>}
                    <div className="small">
                      По смете {qty(l.qty)} {l.unit} на {rub(l.total_kop)}
                      {data.own_enabled && (
                        <>
                          {" · "}куплено {qty(l.bought_qty)} {l.unit}
                          {" · "}
                          {done ? <span className="ok">всё куплено</span> : <b>осталось {qty(l.left_qty)} {l.unit}</b>}
                        </>
                      )}
                    </div>
                  </div>
                  {data.search_enabled && (
                    <button type="button" className="secondary small" onClick={() => setSearch(l)}>
                      Найти дешевле
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
          {data.own_enabled && (
            <p>
              По смете материалов на <b>{rub(data.plan_total_kop)}</b>, куплено по смете на <b>{rub(data.bought_in_plan_kop)}</b>
              {data.bought_total_kop > data.bought_in_plan_kop && <>, всего покупок на {rub(data.bought_total_kop)}</>}.
            </p>
          )}
        </>
      )}
      {search && <PriceSearchBox objectId={obj.id} line={search} onClose={() => setSearch(null)} />}
      {data.search_enabled && data.plan.length === 0 && <FreeSearch objectId={obj.id} />}

      {data.own_enabled && (
        <>
          {adding ? (
            <PurchaseForm
              objectId={obj.id}
              plan={data.plan}
              onCancel={() => setAdding(false)}
              onSaved={() => {
                setAdding(false);
                void load();
              }}
            />
          ) : (
            data.can_add && (
              <button type="button" onClick={() => setAdding(true)}>
                Купил сам — внести покупку
              </button>
            )
          )}
          {data.purchases.length > 0 && (
            <>
              <h3>Покупки</h3>
              <ul className="list">
                {data.purchases.map((p) => (
                  <li key={p.id}>
                    <div>
                      <b>
                        {p.store} · {rub(p.total_kop)}
                      </b>
                      <div className="small muted">
                        {new Date(p.purchased_on).toLocaleDateString("ru-RU")} · {DOC_LABELS[p.doc_kind] ?? "Документ"}
                        {p.by_receipt_qr ? " по QR-коду" : ""} · внёс(ла) {p.author_name ?? "участник"}
                      </div>
                      {p.items.length > 0 && (
                        <div className="small">
                          {p.items.map((i) => `${i.title} — ${qty(i.qty)} ${i.unit}`).join("; ")}
                        </div>
                      )}
                      {p.note && <div className="small muted">{p.note}</div>}
                    </div>
                    <div className="row">
                      {p.doc_url && (
                        <a className="button secondary small" href={p.doc_url} target="_blank" rel="noreferrer">
                          {p.doc_is_pdf ? "Открыть PDF" : "Фото документа"}
                        </a>
                      )}
                      {p.can_delete && (
                        <button type="button" className="secondary small" onClick={() => void remove(p.id)}>
                          Удалить
                        </button>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
      <ErrorNote text={error} />
    </section>
  );
}

type Row = { line: string; title: string; unit: string; qty: string; price: string };
const EMPTY_ROW: Row = { line: "", title: "", unit: "шт", qty: "", price: "" };

/** Строка QR-кода кассового чека → сумма и дата (t=20261205T1530&s=4500.00&…). */
function parseQr(raw: string): { sum: string; date: string } | null {
  const m = Object.fromEntries(raw.split("&").map((p) => p.split("=", 2) as [string, string]));
  if (!m.t || !m.s || !m.fn || !m.i || !m.fp) return null;
  return { sum: m.s.replace(".", ","), date: `${m.t.slice(0, 4)}-${m.t.slice(4, 6)}-${m.t.slice(6, 8)}` };
}

type Detector = { detect: (src: ImageBitmap) => Promise<{ rawValue: string }[]> };

/** Пробуем прочитать QR-код чека прямо в браузере (Chrome, Android, Safari 17+). */
async function readQr(file: File): Promise<string | null> {
  const Ctor = (globalThis as unknown as { BarcodeDetector?: new (o: { formats: string[] }) => Detector }).BarcodeDetector;
  if (!Ctor || !file.type.startsWith("image/")) return null;
  try {
    const bmp = await createImageBitmap(file);
    const codes = await new Ctor({ formats: ["qr_code"] }).detect(bmp);
    return codes.map((c) => c.rawValue).find((v) => parseQr(v)) ?? null;
  } catch {
    return null;
  }
}

function PurchaseForm({
  objectId,
  plan,
  onCancel,
  onSaved,
}: {
  objectId: string;
  plan: PlanLine[];
  onCancel: () => void;
  onSaved: () => void;
}) {
  const [store, setStore] = useState("");
  const [day, setDay] = useState(new Date().toISOString().slice(0, 10));
  const [kind, setKind] = useState("receipt");
  const [total, setTotal] = useState("");
  const [note, setNote] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [qr, setQr] = useState<string | null>(null);
  const [rows, setRows] = useState<Row[]>([{ ...EMPTY_ROW }]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function pickFile(f: File | null) {
    setFile(f);
    setQr(null);
    if (!f) return;
    const code = await readQr(f);
    const parsed = code ? parseQr(code) : null;
    if (code && parsed) {
      setQr(code);
      setTotal(parsed.sum);
      setDay(parsed.date);
      setKind("receipt");
    }
  }

  function setRow(n: number, patch: Partial<Row>) {
    setRows((rs) => rs.map((r, i) => (i === n ? { ...r, ...patch } : r)));
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const items = [];
    for (const r of rows) {
      if (!r.line && !r.title.trim() && !r.qty && !r.price) continue;
      const price = parseRub(r.price);
      const amount = Number(r.qty.replace(",", "."));
      if (price === null || !(amount > 0)) {
        setError("У каждой позиции укажите количество и цену за единицу");
        return;
      }
      items.push(
        r.line
          ? { estimate_item_id: r.line, qty: String(amount), unit_price_kop: price }
          : { title: r.title.trim(), unit: r.unit || "шт", qty: String(amount), unit_price_kop: price },
      );
    }
    const sum = total.trim() ? parseRub(total) : null;
    if (total.trim() && sum === null) {
      setError("Сумма — число, например 4 500 или 4500,50");
      return;
    }
    if (!file && !qr) {
      setError("Приложите фото чека или накладной");
      return;
    }
    const form = new FormData();
    form.append(
      "data",
      JSON.stringify({ store, purchased_on: day, doc_kind: kind, qr, total_kop: sum, note: note.trim() || null, items }),
    );
    if (file) form.append("doc", file);
    setBusy(true);
    try {
      await api(`/objects/${objectId}/own-purchases`, { form });
      onSaved();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="card inset" onSubmit={(e) => void submit(e)}>
      <h3 style={{ marginTop: 0 }}>Новая покупка</h3>
      <label>
        Фото чека или накладной (или PDF)
        <input type="file" accept="image/*,application/pdf" capture="environment" onChange={(e) => void pickFile(e.target.files?.[0] ?? null)} />
      </label>
      {qr && <p className="ok small">QR-код чека прочитан: сумма и дата заполнены сами.</p>}
      <div className="grid2">
        <label>
          Магазин
          <input required maxLength={200} value={store} onChange={(e) => setStore(e.target.value)} placeholder="Например, Лемана ПРО" />
        </label>
        <label>
          Дата покупки
          <input type="date" required value={day} onChange={(e) => setDay(e.target.value)} />
        </label>
        <label>
          Документ
          <select value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="receipt">Кассовый чек</option>
            <option value="invoice">Накладная или счёт</option>
            <option value="other">Другое</option>
          </select>
        </label>
        <label>
          Сумма по документу, ₽
          <input inputMode="decimal" value={total} onChange={(e) => setTotal(e.target.value)} placeholder="Посчитаем по позициям" />
        </label>
      </div>
      <h4>Что куплено</h4>
      <p className="small muted">Выберите строку сметы — так будет видно, сколько осталось купить. Если товара нет в смете, напишите название.</p>
      {rows.map((r, n) => (
        <div key={n} className="row purchase-row">
          <select aria-label="Строка сметы" value={r.line} onChange={(e) => setRow(n, { line: e.target.value })}>
            <option value="">Не из сметы</option>
            {plan.map((l) => (
              <option key={l.estimate_item_id} value={l.estimate_item_id}>
                {l.title} (осталось {qty(l.left_qty)} {l.unit})
              </option>
            ))}
          </select>
          {!r.line && (
            <>
              <input aria-label="Название" placeholder="Название" value={r.title} onChange={(e) => setRow(n, { title: e.target.value })} />
              <input aria-label="Единица" placeholder="шт" style={{ width: 70 }} value={r.unit} onChange={(e) => setRow(n, { unit: e.target.value })} />
            </>
          )}
          <input aria-label="Количество" inputMode="decimal" placeholder="Кол-во" style={{ width: 90 }} value={r.qty} onChange={(e) => setRow(n, { qty: e.target.value })} />
          <input aria-label="Цена за единицу, ₽" inputMode="decimal" placeholder="Цена, ₽" style={{ width: 110 }} value={r.price} onChange={(e) => setRow(n, { price: e.target.value })} />
        </div>
      ))}
      <button type="button" className="secondary small" onClick={() => setRows((rs) => [...rs, { ...EMPTY_ROW }])}>
        Добавить позицию
      </button>
      <label>
        Комментарий
        <input maxLength={2000} value={note} onChange={(e) => setNote(e.target.value)} />
      </label>
      <ErrorNote text={error} />
      <div className="row">
        <button type="submit" disabled={busy}>
          {busy ? "Сохраняем…" : "Сохранить покупку"}
        </button>
        <button type="button" className="secondary" onClick={onCancel}>
          Отмена
        </button>
      </div>
    </form>
  );
}

function Offers({ result }: { result: PriceSearch }) {
  return (
    <>
      {result.offers.length === 0 ? (
        <p className="muted">В подключённых магазинах такого товара пока не нашли. Посмотрите по ссылкам ниже.</p>
      ) : (
        <ul className="list">
          {result.offers.map((o, n) => (
            <li key={n}>
              <div>
                <b>{rub(o.price_kop)}</b> за {o.unit} · {o.store}
                {o.cheaper_by_kop > 0 && <span className="ok"> · дешевле сметы на {rub(o.cheaper_by_kop)}</span>}
                {!o.in_stock && <span className="muted"> · нет в наличии</span>}
                <div className="small muted">{o.title}</div>
              </div>
              {o.url && (
                <a className="button secondary small" href={o.url} target="_blank" rel="noreferrer sponsored">
                  Купить в магазине
                </a>
              )}
            </li>
          ))}
        </ul>
      )}
      <p className="small">
        Поискать ещё:{" "}
        {result.links.map((l, n) => (
          <span key={l.title}>
            {n > 0 && " · "}
            <a href={l.url} target="_blank" rel="noreferrer sponsored">
              {l.title}
            </a>
          </span>
        ))}
      </p>
      <p className="small muted">Цены магазинов обновляются из их каталогов и могут отличаться в момент покупки.</p>
    </>
  );
}

function PriceSearchBox({ objectId, line, onClose }: { objectId: string; line: PlanLine; onClose: () => void }) {
  const [result, setResult] = useState<PriceSearch | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setResult(null);
    api<PriceSearch>(`/objects/${objectId}/price-search?item_id=${line.estimate_item_id}`)
      .then(setResult)
      .catch((err) => setError(errorText(err)));
  }, [objectId, line.estimate_item_id]);
  return (
    <div className="card inset" role="region" aria-label="Найти дешевле">
      <div className="row between">
        <h3 style={{ margin: 0 }}>Где купить: {line.title}</h3>
        <button type="button" className="secondary small" onClick={onClose}>
          Закрыть
        </button>
      </div>
      <p className="small muted">В смете: {rub(line.unit_price_kop)} за {line.unit}</p>
      {result ? <Offers result={result} /> : !error && <p className="muted">Ищем…</p>}
      <ErrorNote text={error} />
    </div>
  );
}

function FreeSearch({ objectId }: { objectId: string }) {
  const [q, setQ] = useState("");
  const [result, setResult] = useState<PriceSearch | null>(null);
  const [error, setError] = useState<string | null>(null);
  async function go(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      setResult(await api<PriceSearch>(`/objects/${objectId}/price-search?q=${encodeURIComponent(q)}`));
    } catch (err) {
      setError(errorText(err));
    }
  }
  return (
    <form onSubmit={(e) => void go(e)}>
      <label>
        Найти дешевле
        <div className="row">
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Например, ламинат дуб 33 класс" minLength={2} required />
          <button type="submit" className="secondary">
            Найти
          </button>
        </div>
      </label>
      {result && <Offers result={result} />}
      <ErrorNote text={error} />
    </form>
  );
}
