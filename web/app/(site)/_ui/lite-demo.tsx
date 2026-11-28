"use client";

import { useState } from "react";

import { Icon } from "./icons";

const ITEMS = [
  { t: "Общий план комнаты", h: "С порога, видно все стены" },
  { t: "Штробы и кабель", h: "Рулетка в кадре: от угла и от пола" },
  { t: "Подрозетники", h: "Крупно, уровень по горизонтали" },
  { t: "Распределительная коробка", h: "Скрутки под СИЗ или клеммы" },
  { t: "Щит с подписями групп", h: "Автоматы подписаны" },
];

/** Приложение прораба: чек-лист фото на сегодня. Демо, ничего не отправляет. */
export function LiteDemo() {
  const [done, setDone] = useState<number[]>([0, 1]);
  const [sent, setSent] = useState(false);
  const all = done.length === ITEMS.length;
  return (
    <div className="phone" aria-label="Демо приложения бригады">
      <div className="ph-top">
        <span style={{ opacity: 0.8 }}>ЖК «Пример», кв. 58 · сегодня</span>
        <b>Электрика: фото для приёмки</b>
        <span style={{ opacity: 0.8 }}>
          {done.length} из {ITEMS.length} кадров
        </span>
      </div>
      <ul>
        {ITEMS.map((it, i) => (
          <li key={it.t}>
            <button
              type="button"
              aria-pressed={done.includes(i)}
              onClick={() => {
                setSent(false);
                setDone((d) => (d.includes(i) ? d.filter((x) => x !== i) : [...d, i]));
              }}
            >
              <span className="ck">{done.includes(i) && <Icon name="check" size={14} />}</span>
              <span>
                {it.t}
                <small>{it.h}</small>
              </span>
            </button>
          </li>
        ))}
      </ul>
      <div className="ph-foot">
        <button type="button" className="ph-btn" disabled={!all || sent} onClick={() => setSent(true)}>
          {sent ? "Отправлено на приёмку ✓" : all ? "Сдать этап на приёмку" : "Снимите все кадры"}
        </button>
      </div>
    </div>
  );
}
