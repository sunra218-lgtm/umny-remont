"use client";

import { useState } from "react";

import { Icon } from "./icons";

type Pillar = { key: string; icon: string; title: string; lead: string; points: string[] };

/** Пять опор предложения: на компьютере — вкладки с подробностями, на телефоне — те же вкладки
 * лентой, листаются пальцем. */
export function OfferPillars({ pillars }: { pillars: Pillar[] }) {
  const [cur, setCur] = useState(pillars[0]?.key);
  const p = pillars.find((x) => x.key === cur) ?? pillars[0];
  if (!p) return null;
  return (
    <div className="pillars reveal">
      <div className="pillar-tabs" role="tablist" aria-label="Что входит">
        {pillars.map((x, i) => (
          <button
            key={x.key}
            type="button"
            role="tab"
            id={`pillar-tab-${x.key}`}
            aria-selected={x.key === p.key}
            aria-controls="pillar-panel"
            className={x.key === p.key ? "on" : undefined}
            onClick={() => setCur(x.key)}
          >
            <span className="icon">
              <Icon name={x.icon} />
            </span>
            <span>
              <small>{String(i + 1).padStart(2, "0")}</small>
              {x.title}
            </span>
          </button>
        ))}
      </div>
      <div className="pillar-panel card" role="tabpanel" id="pillar-panel" aria-labelledby={`pillar-tab-${p.key}`}>
        <h3>{p.lead}</h3>
        <ul className="list">
          {p.points.map((t) => (
            <li key={t}>
              <Icon name="check" />
              {t}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
