"use client";

import { useState } from "react";

import { rub } from "@/lib/format";

import { roughRub, type DesignProject } from "./design";

export type SecurityOffer = {
  key: string;
  title: string;
  about: string;
  note: string;
  selected: boolean;
  total_kop: number;
  items: string[];
};

/** Безопасность дома: заказчик галочкой добавляет системы в ремонт — они попадают в оценку,
 * смету и корзину материалов вместе с отделкой. */
export function SecurityPanel({
  project,
  busy,
  onSave,
}: {
  project: DesignProject;
  busy: boolean;
  onSave: (systems: string[]) => void;
}) {
  const offer = project.security_offer ?? [];
  const [open, setOpen] = useState<string | null>(null);
  const chosen = new Set(project.security ?? []);
  const sum = offer.filter((o) => chosen.has(o.key)).reduce((s, o) => s + o.total_kop, 0);
  const all = offer.reduce((s, o) => s + o.total_kop, 0);

  function toggle(key: string) {
    const next = new Set(chosen);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    onSave(offer.map((o) => o.key).filter((k) => next.has(k)));
  }

  return (
    <section className="card">
      <h2>4. Безопасность дома</h2>
      <p className="muted">
        Добавьте системы прямо в ремонт: кабели и краны проложим на черновом этапе, датчики и камеры поставим после
        отделки, а не будем потом штробить готовые стены. Цена посчитана под ваши комнаты и попадёт в смету и корзину
        материалов.
      </p>
      <div className="security-grid">
        {offer.map((o) => {
          const on = chosen.has(o.key);
          return (
            <div key={o.key} className={`security-card${on ? " on" : ""}`}>
              <label className="security-pick">
                <input
                  type="checkbox"
                  checked={on}
                  disabled={busy || !project.can_edit}
                  onChange={() => toggle(o.key)}
                />
                <span>
                  <b>{o.title}</b>
                  <span className="security-price">+ {roughRub(o.total_kop)}</span>
                </span>
              </label>
              <p className="small">{o.about}</p>
              <button
                type="button"
                className="link small"
                aria-expanded={open === o.key}
                onClick={() => setOpen(open === o.key ? null : o.key)}
              >
                {open === o.key ? "Скрыть состав" : "Что входит"}
              </button>
              {open === o.key && (
                <>
                  <ul className="small security-items">
                    {o.items.map((it) => (
                      <li key={it}>{it}</li>
                    ))}
                    <li>Монтаж и настройка. Итого с оборудованием: {rub(o.total_kop)}</li>
                  </ul>
                  <p className="muted small">{o.note}</p>
                </>
              )}
            </div>
          );
        })}
      </div>
      <p>
        {chosen.size > 0 ? (
          <>
            Добавлено: <b>{rub(sum)}</b> — уже в оценке ремонта ниже.
          </>
        ) : (
          <span className="muted">Пока ничего не добавлено. Всё вместе — около {roughRub(all)}.</span>
        )}
      </p>
      {project.can_edit && chosen.size < offer.length && (
        <p>
          <button type="button" className="secondary" disabled={busy} onClick={() => onSave(offer.map((o) => o.key))}>
            Добавить всё
          </button>
        </p>
      )}
      <p className="muted small">
        Цены — ориентир по Москве: оборудование и работа. Точную модель замка, домофона и камер подберёт эксперт на
        замере. Подключение к пульту охраны — по отдельному договору с охранной организацией.
      </p>
    </section>
  );
}
