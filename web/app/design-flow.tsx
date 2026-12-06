"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { api, errorText } from "@/lib/api";
import { formatDate, rub } from "@/lib/format";

import { ErrorNote } from "./components";
import type { DesignBrigade, DesignEstimate, DesignProject } from "./design";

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
