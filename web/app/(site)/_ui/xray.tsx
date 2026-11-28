"use client";

import { useState } from "react";

type Layer = "power" | "water" | "low" | "air";

const LAYERS: { key: Layer; title: string; color: string }[] = [
  { key: "power", title: "Электрика", color: "#e0793a" },
  { key: "water", title: "Вода и отопление", color: "#4aa3df" },
  { key: "low", title: "Слаботочка, умный дом", color: "#10b981" },
  { key: "air", title: "Вентиляция", color: "#b493ff" },
];

const SPOTS: { id: string; layer: Layer; x: number; y: number; title: string; what: string; check: string }[] = [
  {
    id: "panel",
    layer: "power",
    x: 640,
    y: 70,
    title: "Электрощит",
    what: "Автоматы по группам, УЗО на мокрые зоны, место под модули умного дома.",
    check: "Фото щита с подписанными автоматами, схема групп в паспорте объекта.",
  },
  {
    id: "kitchen",
    layer: "power",
    x: 520,
    y: 300,
    title: "Розетки кухни",
    what: "Отдельные линии под духовку, варочную панель и посудомойку.",
    check: "Трасса фотографируется до штукатурки с привязкой к углу и полу.",
  },
  {
    id: "collector",
    layer: "water",
    x: 150,
    y: 330,
    title: "Коллектор и защита от протечек",
    what: "Разводка воды через коллектор, краны с приводом и датчики на полу.",
    check: "Опрессовка с фото манометра до и после, акт технадзора.",
  },
  {
    id: "floor",
    layer: "water",
    x: 250,
    y: 410,
    title: "Тёплый пол санузла",
    what: "Контур под плиткой, терморегулятор у входа.",
    check: "Фото укладки и замер сопротивления до заливки.",
  },
  {
    id: "wifi",
    layer: "low",
    x: 400,
    y: 180,
    title: "Слаботочный щит и Wi-Fi",
    what: "Интернет-кабель в каждую комнату, место под роутер и точки доступа.",
    check: "Кабели в гофре, схема к щиту, проверка линий тестером.",
  },
  {
    id: "light",
    layer: "low",
    x: 200,
    y: 150,
    title: "Сценарии света и шторы",
    what: "Проводка под диммируемые линии и электрокарнизы — устройства можно добавить позже.",
    check: "Фото закладных до закрытия потолка.",
  },
  {
    id: "vent",
    layer: "air",
    x: 560,
    y: 200,
    title: "Приток и вытяжка",
    what: "Приточная установка или клапаны, вытяжка в санузле и на кухне.",
    check: "Фото воздуховодов и проверка тяги перед закрытием.",
  },
];

const PATHS: Record<Layer, string[]> = {
  power: ["M640 70 H460 V140 H260", "M640 70 V300 H520", "M520 300 H430 V380", "M460 140 V60 H120 V140"],
  water: ["M150 330 H300 V420", "M150 330 V250 H90", "M300 380 H470 V330"],
  low: ["M640 90 H400 V180", "M400 180 H200 V150", "M400 180 V300 H330"],
  air: ["M700 200 H560 V120 H300", "M560 200 V370 H330"],
};

export function XRay() {
  const [on, setOn] = useState<Record<Layer, boolean>>({ power: true, water: true, low: true, air: false });
  const [active, setActive] = useState("collector");
  const spot = SPOTS.find((s) => s.id === active) ?? SPOTS[0];
  const color = (l: Layer) => LAYERS.find((x) => x.key === l)!.color;

  return (
    <div className="xray">
      <div>
        <div className="plan">
          <svg viewBox="0 0 760 480" role="img" aria-label="План квартиры со скрытыми трассами">
            <defs>
              <pattern id="xr-grid" width="20" height="20" patternUnits="userSpaceOnUse">
                <path d="M20 0H0V20" fill="none" stroke="#1a1f29" strokeWidth="1" />
              </pattern>
            </defs>
            <rect width="760" height="480" fill="url(#xr-grid)" />
            {/* стены */}
            <g stroke="#3c4250" strokeWidth="8" fill="none">
              <rect x="60" y="40" width="660" height="400" />
              <path d="M340 40 V250 M340 300 V440 M60 260 H190 M240 260 H340 M480 220 V440 M480 220 H720" />
            </g>
            <g fill="#5d6472" fontSize="13" fontFamily="ui-monospace, Menlo, monospace">
              <text x="80" y="70">СПАЛЬНЯ 14,2 м²</text>
              <text x="360" y="70">ГОСТИНАЯ 21,8 м²</text>
              <text x="80" y="290">САНУЗЕЛ 4,6</text>
              <text x="500" y="250">КУХНЯ 11,4 м²</text>
              <text x="360" y="420">ПРИХОЖАЯ</text>
            </g>
            {LAYERS.map((l) =>
              PATHS[l.key].map((d, i) => (
                <path key={l.key + i} className="wire flow" d={d} stroke={l.color} style={{ opacity: on[l.key] ? 1 : 0.06 }} />
              )),
            )}
            {SPOTS.map((s) => (
              <g
                key={s.id}
                className="hot"
                role="button"
                tabIndex={on[s.layer] ? 0 : -1}
                aria-label={s.title}
                aria-pressed={active === s.id}
                onClick={() => setActive(s.id)}
                onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), setActive(s.id))}
                style={{ opacity: on[s.layer] ? 1 : 0.15, pointerEvents: on[s.layer] ? "auto" : "none" }}
              >
                <circle className="ring" cx={s.x} cy={s.y} r={13} fill={color(s.layer)} opacity={active === s.id ? 0.35 : 0.18} />
                <circle cx={s.x} cy={s.y} r={6} fill={color(s.layer)} stroke="#0d1016" strokeWidth="2" />
              </g>
            ))}
          </svg>
        </div>
        <div className="chips" style={{ marginTop: 14 }}>
          {LAYERS.map((l) => (
            <button key={l.key} type="button" className="chip" aria-pressed={on[l.key]} onClick={() => setOn((v) => ({ ...v, [l.key]: !v[l.key] }))}>
              <i style={{ display: "inline-block", width: 8, height: 8, borderRadius: 4, background: l.color, marginRight: 8 }} />
              {l.title}
            </button>
          ))}
        </div>
      </div>
      <div className="panel" key={spot.id} style={{ animation: "s-fade .35s var(--ease)" }}>
        <span className="badge" style={{ color: color(spot.layer), borderColor: color(spot.layer) }}>
          {LAYERS.find((l) => l.key === spot.layer)!.title}
        </span>
        <h3 style={{ marginTop: 16, fontSize: 22 }}>{spot.title}</h3>
        <p className="muted" style={{ marginTop: 10 }}>
          {spot.what}
        </p>
        <div className="kv" style={{ marginTop: 20, display: "block" }}>
          <span className="demo-note" style={{ display: "block", marginBottom: 6 }}>
            Что остаётся в паспорте
          </span>
          <span style={{ fontFamily: "var(--font)", whiteSpace: "normal" }}>{spot.check}</span>
        </div>
        <p className="note">Нажимайте на точки плана и включайте слои. Пример планировки.</p>
      </div>
    </div>
  );
}
