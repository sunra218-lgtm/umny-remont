"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { api, errorText } from "@/lib/api";
import { formatDate, rub } from "@/lib/format";

import { ErrorNote } from "./components";
import type { DesignBrigade, DesignEstimate, DesignMaterial, DesignProject } from "./design";

const SHOWN = 24;

/** Выбор отделки: текущая позиция с фото и магазином, поиск по каталогу и замена в один клик. */
export function MaterialPicker({
  label,
  current,
  options,
  style,
  pinned,
  unavailable,
  canEdit,
  busy,
  onChoose,
}: {
  label: string;
  current: DesignMaterial | undefined;
  options: DesignMaterial[];
  style: string;
  pinned: boolean;
  unavailable: boolean;
  canEdit: boolean;
  busy: boolean;
  onChoose: (materialId: string | null) => void;
}) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [onlyStyle, setOnlyStyle] = useState(true);
  const list = useMemo(() => {
    const words = q.toLowerCase().split(/\s+/).filter(Boolean);
    return options
      .filter((m) => m.id !== current?.id)
      .filter((m) => !onlyStyle || m.styles.includes(style))
      .filter((m) => words.every((w) => `${m.title} ${m.brand ?? ""} ${m.store_title ?? ""}`.toLowerCase().includes(w)))
      .sort((a, b) => Number(b.in_stock) - Number(a.in_stock) || a.price_kop - b.price_kop);
  }, [options, current, q, onlyStyle, style]);

  return (
    <div className="mat-pick">
      {current ? <MaterialRow m={current} /> : <span className="muted">Нет подходящего в каталоге</span>}
      {unavailable && <p className="error small">Этот товар больше не продаётся — выберите замену.</p>}
      {canEdit && (
        <div className="row">
          <button type="button" className="link" aria-expanded={open} disabled={busy} onClick={() => setOpen(!open)}>
            {open ? "Свернуть" : "Заменить"}
          </button>
          {pinned && (
            <button type="button" className="link" disabled={busy} onClick={() => onChoose(null)}>
              Вернуть подбор по стилю
            </button>
          )}
        </div>
      )}
      {open && (
        <div className="mat-panel">
          <div className="row">
            <input
              type="search"
              aria-label={`Поиск: ${label}`}
              placeholder="Например, дуб или Tarkett"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
            <label className="check">
              <input type="checkbox" checked={onlyStyle} onChange={(e) => setOnlyStyle(e.target.checked)} />
              Только в стиле
            </label>
          </div>
          {list.length === 0 ? (
            <p className="muted small">
              Ничего не нашли.{onlyStyle ? " Снимите галочку «Только в стиле»." : ""}
            </p>
          ) : (
            <ul className="mat-list">
              {list.slice(0, SHOWN).map((m) => (
                <li key={m.id}>
                  <MaterialRow m={m} compareTo={current} />
                  <button
                    type="button"
                    className="secondary"
                    disabled={busy}
                    onClick={() => {
                      setOpen(false);
                      onChoose(m.id);
                    }}
                  >
                    Выбрать
                  </button>
                </li>
              ))}
            </ul>
          )}
          {list.length > SHOWN && <p className="muted small">Показаны {SHOWN} из {list.length}. Уточните поиск.</p>}
        </div>
      )}
    </div>
  );
}

function MaterialRow({ m, compareTo }: { m: DesignMaterial; compareTo?: DesignMaterial }) {
  const diff = compareTo && compareTo.unit === m.unit ? m.price_kop - compareTo.price_kop : null;
  return (
    <div className="mat-row">
      {m.image_url ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img className="mat-thumb" src={m.image_url} alt="" loading="lazy" referrerPolicy="no-referrer" />
      ) : (
        <span className="mat-thumb" style={{ background: m.color }} aria-hidden="true" />
      )}
      <span>
        {m.title}
        <br />
        <span className="muted small">
          {rub(m.price_kop)}/{m.unit}
          {diff !== null && diff !== 0 && ` (${diff > 0 ? "+" : "−"}${rub(Math.abs(diff))})`}
          {m.brand && ` · ${m.brand}`}
          {m.store_title && ` · ${m.store_title}`}
        </span>
        {!m.in_stock && <span className="badge warn">нет в наличии</span>}
        {m.url && (
          <>
            {" "}
            <a className="small" href={m.url} target="_blank" rel="noreferrer noopener">
              в магазине
            </a>
          </>
        )}
      </span>
    </div>
  );
}

/** Чей прайс работ: сравнение бригад, загрузивших цены, и выбор для расчёта. */
export function BrigadePicker({
  objectId,
  project,
  estimate,
  busy,
  onPick,
}: {
  objectId: string;
  project: DesignProject;
  estimate: DesignEstimate;
  busy: boolean;
  onPick: (orgId: string | null) => void;
}) {
  const [list, setList] = useState<DesignBrigade[] | null>(null);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!open) return;
    (async () => {
      try {
        setList(await api<DesignBrigade[]>(`/objects/${objectId}/design/brigades`));
      } catch (err) {
        setError(errorText(err));
      }
    })();
  }, [open, objectId, project.version, project.pricing_org_id]);

  const by = estimate.pricing_org_name;
  return (
    <div className="boxed">
      <p>
        {by ? (
          <>
            Работы посчитаны по прайсу: <b>{by}</b>
            {project.pricing_locked && " (ваш подрядчик)"}
            {estimate.works_by_brigade < estimate.works_total && (
              <span className="muted small">
                {" "}
                · {estimate.works_total - estimate.works_by_brigade} из {estimate.works_total} работ нет в прайсе бригады,
                взяли среднюю цену платформы
              </span>
            )}
          </>
        ) : (
          <>Работы посчитаны по средним ценам платформы.</>
        )}
      </p>
      {!project.pricing_locked && (
        <button type="button" className="link" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? "Скрыть бригады" : "Сравнить цены бригад"}
        </button>
      )}
      {open && (
        <>
          <ErrorNote text={error} />
          {list === null ? (
            <p className="muted small">Считаем…</p>
          ) : list.length === 0 ? (
            <p className="muted small">
              Проверенные бригады ещё не загрузили прайсы. Как только загрузят, здесь появится сравнение.
            </p>
          ) : (
            <ul className="list">
              {list.map((b) => (
                <li key={b.org_id} className="row between">
                  <span>
                    <Link href={`/contractors/${b.org_id}`}>{b.name}</Link>
                    {b.rating !== null && <span className="muted small"> ★ {b.rating.toFixed(1)}</span>}
                    {list.length > 1 && b.total_kop === Math.min(...list.map((x) => x.total_kop)) && (
                      <span className="badge">лучшая цена</span>
                    )}
                    <br />
                    <span className="muted small">
                      работы {rub(b.works_kop)} · всего с материалами {rub(b.total_kop)}
                      {b.covered < b.works_total &&
                        ` · ${b.works_total - b.covered} из ${b.works_total} работ нет в прайсе бригады, взяли среднюю цену`}
                    </span>
                  </span>
                  {b.chosen ? (
                    <span className="badge">выбрана</span>
                  ) : (
                    project.can_edit && (
                      <button type="button" className="secondary" disabled={busy} onClick={() => onPick(b.org_id)}>
                        Считать по этой бригаде
                      </button>
                    )
                  )}
                </li>
              ))}
            </ul>
          )}
          {project.pricing_org_id && project.can_edit && (
            <button type="button" className="link" disabled={busy} onClick={() => onPick(null)}>
              Считать по средним ценам платформы
            </button>
          )}
        </>
      )}
    </div>
  );
}

const ORDER_TEXT: Record<string, string> = {
  draft: "Менеджер закупок проверяет наличие и цены в магазине и пришлёт корзину вам на подтверждение.",
  proposed: "Корзина ждёт вашего подтверждения и оплаты в резерв.",
  confirmed: "Корзина подтверждена: оплатите её, чтобы менеджер оформил заказ.",
  paid: "Корзина оплачена, деньги в резерве банка. Менеджер оформляет заказ в магазине.",
  ordered: "Материалы заказаны у магазина.",
  delivering: "Материалы едут на объект.",
  delivered: "Материалы доставлены и приняты.",
  partially_delivered: "Доставлена часть материалов, менеджер разбирается с остальным.",
  rejected: "Вы отказались от корзины. Соберите её заново, когда будете готовы.",
  expired: "Время на подтверждение вышло. Соберите корзину заново: цены могли измениться.",
};

const ESTIMATE_TEXT: Record<string, string> = {
  draft: "Смета готовится.",
  submitted: "Это предварительная смета по дизайну. Точную смету сметчик составит после замера — её вы утвердите кодом из СМС.",
  approved: "Смета утверждена.",
};

export type HandoffResult = { project: DesignProject; estimate_id: string | null; order_id: string | null; notes: string[] };

/** Шаг 6: из дизайна в дело — смета на утверждение и корзина материалов. */
export function HandoffPanel({
  objectId,
  project,
  estimate,
  busy,
  notes,
  onRun,
}: {
  objectId: string;
  project: DesignProject;
  estimate: DesignEstimate;
  busy: boolean;
  notes: string[];
  onRun: () => void;
}) {
  const h = project.handoff;
  const blocked = project.unavailable.length > 0;
  return (
    <section className="card handoff">
      <h2>7. Смета и материалы</h2>
      {!h ? (
        <p>
          Всё нравится? Соберём из дизайна смету на {rub(estimate.total_kop)} для утверждения и корзину материалов
          из магазина. Деньги за материалы лягут в резерв банка и уйдут магазину только после доставки и приёмки.
        </p>
      ) : (
        <>
          <p className="muted small">
            Собрано {h.at ? formatDate(h.at) : ""} по версии дизайна {h.version}.
          </p>
          {h.stale && (
            <p className="note-warn">
              Вы поменяли дизайн или бригаду после сборки. Соберите заново, чтобы смета и корзина совпадали с
              дизайном.
            </p>
          )}
          <ul className="list">
            {h.estimate_id && (
              <li className="row between">
                <span>
                  <b>Смета</b> {h.estimate_total_kop !== null && rub(h.estimate_total_kop)}
                  <br />
                  <span className="muted small">{ESTIMATE_TEXT[h.estimate_status ?? "draft"]}</span>
                </span>
                <Link className="button secondary" href={`/estimates/${h.estimate_id}`}>
                  Открыть смету
                </Link>
              </li>
            )}
            {h.order_id && (
              <li className="row between">
                <span>
                  <b>Материалы</b> {h.order_total_kop !== null && rub(h.order_total_kop)}
                  <br />
                  <span className="muted small">{ORDER_TEXT[h.order_status ?? "draft"] ?? h.order_status}</span>
                </span>
                {h.order_status !== "draft" && (
                  <Link className="button secondary" href={`/objects/${objectId}#materials`}>
                    К корзине
                  </Link>
                )}
              </li>
            )}
          </ul>
        </>
      )}
      {notes.map((n) => (
        <p key={n} className="note-warn">
          {n}
        </p>
      ))}
      {blocked && <p className="error">Часть выбранных товаров больше не продаётся. Замените их выше.</p>}
      {project.can_edit && (!h || h.stale || notes.length > 0) && (
        <button type="button" className="primary" disabled={busy || blocked} onClick={onRun}>
          {h ? "Собрать заново" : "Собрать смету и корзину материалов"}
        </button>
      )}
    </section>
  );
}
