"use client";

import { useEffect, useState } from "react";

import { features, investor } from "@/data/site";

import { Icon } from "./icons";

/** Точки-навигация по «слайдам» справа: подсвечивают текущий раздел. */
export function SlideDots({ ids }: { ids: { id: string; title: string }[] }) {
  const [on, setOn] = useState(ids[0]?.id);
  useEffect(() => {
    const io = new IntersectionObserver(
      (entries) => entries.forEach((e) => e.isIntersecting && setOn(e.target.id)),
      { rootMargin: "-45% 0px -45% 0px" },
    );
    ids.forEach(({ id }) => {
      const el = document.getElementById(id);
      if (el) io.observe(el);
    });
    return () => io.disconnect();
  }, [ids]);
  return (
    <nav className="slide-dots" aria-label="Слайды">
      {ids.map((s) => (
        <a key={s.id} href={`#${s.id}`} className={on === s.id ? "on" : undefined} title={s.title} aria-label={s.title} />
      ))}
    </nav>
  );
}

export function FeatureTabs() {
  const [role, setRole] = useState(features[0].role);
  const group = features.find((f) => f.role === role) ?? features[0];
  const total = features.reduce((s, f) => s + f.items.length, 0);
  const done = features.reduce((s, f) => s + f.items.filter((i) => i.done).length, 0);
  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap", alignItems: "center" }} className="feat-tabs">
        <div className="tabs-row" role="tablist" style={{ marginBottom: 0 }}>
          {features.map((f) => (
            <button key={f.role} type="button" role="tab" className="chip" aria-selected={f.role === role} aria-pressed={f.role === role} onClick={() => setRole(f.role)}>
              {f.role}
            </button>
          ))}
        </div>
        <span className="demo-note">
          В коде MVP: {done} из {total}
        </span>
      </div>
      <div className="cards" key={role} role="tabpanel" style={{ animation: "s-fade .35s var(--ease)" }}>
        {group.items.map((it) => (
          <div className="card feat" key={it.title}>
            <span className="mk" style={{ color: it.done ? "var(--green)" : "var(--muted)" }}>
              <Icon name={it.done ? "check" : "clock"} />
            </span>
            <div>
              <h3>{it.title}</h3>
              <p>{it.text}</p>
              <span className={it.done ? "badge green" : "badge"} style={{ marginTop: 12 }}>
                {it.done ? "готово в MVP" : "фаза 2"}
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

/** Выручка и денежный поток по периодам, базовый сценарий. */
export function CashChart() {
  const q = investor.quarters;
  const max = Math.max(...q.map((x) => x.revenue));
  const minCash = Math.min(...q.map((x) => x.cash));
  const W = 720;
  const H = 300;
  const zero = 220;
  const scaleUp = (zero - 20) / max;
  const scaleDown = (H - zero - 24) / Math.abs(minCash);
  const col = W / q.length;
  const [hover, setHover] = useState<number | null>(null);
  return (
    <figure style={{ margin: 0 }}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Выручка и чистый денежный поток по периодам, базовый сценарий" style={{ width: "100%", height: "auto" }}>
        <line x1="0" x2={W} y1={zero} y2={zero} stroke="currentColor" strokeOpacity=".25" />
        {q.map((x, i) => {
          const cx = i * col + col / 2;
          const rh = x.revenue * scaleUp;
          const ch = Math.abs(x.cash) * (x.cash < 0 ? scaleDown : scaleUp);
          return (
            <g key={x.label} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)} onFocus={() => setHover(i)} onBlur={() => setHover(null)} tabIndex={0}>
              <rect x={i * col} y={0} width={col} height={H} fill="transparent" />
              <rect x={cx - 26} y={zero - rh} width={22} height={Math.max(rh, 1)} rx="3" fill="var(--gold)" opacity={hover === null || hover === i ? 1 : 0.4} />
              <rect
                x={cx + 4}
                y={x.cash < 0 ? zero : zero - ch}
                width={22}
                height={Math.max(ch, 1)}
                rx="3"
                fill={x.cash < 0 ? "var(--red)" : "var(--green)"}
                opacity={hover === null || hover === i ? 1 : 0.4}
              />
              <text x={cx} y={H - 4} textAnchor="middle" fontSize="12" fill="var(--muted)" fontFamily="var(--mono)">
                {x.label}
              </text>
              {hover === i && (
                <text x={cx} y={Math.max(14, zero - rh - 10)} textAnchor="middle" fontSize="12" fill="currentColor" fontFamily="var(--mono)">
                  {x.revenue.toLocaleString("ru-RU")} / {x.cash > 0 ? "+" : ""}
                  {x.cash.toLocaleString("ru-RU")}
                </text>
              )}
            </g>
          );
        })}
      </svg>
      <figcaption className="legend" style={{ marginTop: 12 }}>
        <span>
          <i style={{ background: "var(--gold)" }} />
          Выручка, млн ₽
        </span>
        <span>
          <i style={{ background: "var(--red)" }} />
          Отрицательный поток
        </span>
        <span>
          <i style={{ background: "var(--green)" }} />
          Положительный поток
        </span>
      </figcaption>
    </figure>
  );
}
