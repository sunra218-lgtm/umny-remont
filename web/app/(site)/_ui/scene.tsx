"use client";

import { useId, useRef, useState, type PointerEvent } from "react";

export type Light = "day" | "evening" | "cinema";
export type Palette = "warm" | "cool" | "dark";

const PALETTES: Record<Palette, { wall: string; wall2: string; floor: string; plank: string; sofa: string; sofa2: string; rug: string; accent: string }> = {
  warm: { wall: "#e7e0d5", wall2: "#ddd4c6", floor: "#b98a5e", plank: "#a67a50", sofa: "#5c6b5e", sofa2: "#4d5b4f", rug: "#d8cbb6", accent: "#c58b52" },
  cool: { wall: "#e4e7ea", wall2: "#d6dbe0", floor: "#cdb79a", plank: "#bba383", sofa: "#3f5873", sofa2: "#344a62", rug: "#eceff2", accent: "#d9b382" },
  dark: { wall: "#3a3d42", wall2: "#33363b", floor: "#6b4a33", plank: "#5c3f2b", sofa: "#a4683b", sofa2: "#8d5830", rug: "#2a2c30", accent: "#d9b382" },
};

/**
 * Комната на стадиях ремонта (рисунок, не фото).
 * stage: 0 — бетон и трассы, 1 — штукатурка, 2 — чистовая, 3 — с мебелью.
 */
export function RoomScene({ stage, light = "day", palette = "warm" }: { stage: number; light?: Light; palette?: Palette }) {
  const uid = useId().replace(/:/g, "");
  const p = PALETTES[palette];
  const raw = stage < 1;
  const wall = raw ? "#8b8d91" : stage < 2 ? "#c9c6c0" : p.wall;
  const floor = raw ? "#696b6f" : stage < 2 ? "#7a7b7e" : p.floor;
  return (
    <svg viewBox="0 0 800 600" preserveAspectRatio="xMidYMid slice" role="img" aria-label={["Черновая стадия: бетон и трассы", "Штукатурка и стяжка", "Чистовая отделка", "Готовый интерьер"][Math.min(3, Math.max(0, Math.round(stage)))]}>
      <defs>
        <pattern id={`c${uid}`} width="18" height="18" patternUnits="userSpaceOnUse">
          <circle cx="3" cy="4" r="1" fill="#000" opacity=".12" />
          <circle cx="12" cy="11" r="1.4" fill="#fff" opacity=".07" />
          <circle cx="7" cy="15" r=".8" fill="#000" opacity=".1" />
        </pattern>
        <linearGradient id={`sky${uid}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={light === "day" ? "#b9d4ea" : light === "evening" ? "#e59b6b" : "#141b33"} />
          <stop offset="1" stopColor={light === "day" ? "#e8f0f6" : light === "evening" ? "#5d3e5e" : "#0b0f1e"} />
        </linearGradient>
        <radialGradient id={`lamp${uid}`} cx="0.5" cy="0.5" r="0.5">
          <stop offset="0" stopColor="#ffd59a" stopOpacity=".75" />
          <stop offset="1" stopColor="#ffd59a" stopOpacity="0" />
        </radialGradient>
        <radialGradient id={`tv${uid}`} cx="0.5" cy="0.5" r="0.5">
          <stop offset="0" stopColor="#5b8cff" stopOpacity=".55" />
          <stop offset="1" stopColor="#5b8cff" stopOpacity="0" />
        </radialGradient>
        <linearGradient id={`win${uid}`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#fff" stopOpacity={light === "day" ? 0.35 : 0.05} />
          <stop offset="1" stopColor="#fff" stopOpacity="0" />
        </linearGradient>
      </defs>

      {/* стены и пол */}
      <rect x="0" y="0" width="800" height="430" fill={wall} />
      {stage >= 2 && <rect x="0" y="0" width="140" height="430" fill={p.wall2} />}
      {raw && <rect x="0" y="0" width="800" height="430" fill={`url(#c${uid})`} />}
      <polygon points="0,430 800,430 800,600 0,600" fill={floor} />
      {raw && <polygon points="0,430 800,430 800,600 0,600" fill={`url(#c${uid})`} />}
      {stage >= 2 &&
        [0, 1, 2, 3, 4, 5, 6, 7, 8].map((i) => <line key={i} x1={-60 + i * 110} y1="600" x2={40 + i * 95} y2="430" stroke={p.plank} strokeWidth="2" opacity=".6" />)}
      {stage >= 2 && <rect x="0" y="424" width="800" height="8" fill="#fff" opacity=".55" />}
      <rect x="0" y="0" width="800" height="16" fill="#000" opacity={raw ? 0.15 : 0.04} />

      {/* окно */}
      <rect x="470" y="70" width="230" height="270" fill={`url(#sky${uid})`} />
      {light === "day" && <circle cx="650" cy="120" r="16" fill="#fff" opacity=".7" />}
      {light === "evening" && <circle cx="640" cy="290" r="22" fill="#ffb36b" opacity=".8" />}
      {light === "cinema" && [500, 560, 620, 680, 530, 600].map((x, i) => <circle key={i} cx={x} cy={90 + (i * 37) % 120} r="1.4" fill="#fff" opacity=".8" />)}
      <rect x="470" y="70" width="230" height="270" fill={`url(#win${uid})`} />
      <rect x="466" y="66" width="238" height="278" fill="none" stroke={raw ? "#5e6064" : "#f4f4f2"} strokeWidth="8" />
      <line x1="585" y1="70" x2="585" y2="340" stroke={raw ? "#5e6064" : "#f4f4f2"} strokeWidth="6" />
      {raw && <rect x="470" y="70" width="230" height="270" fill="#cfd6db" opacity=".35" />}
      {stage >= 3 && (
        <>
          <path d="M452 56 h16 v300 q-10 -40 -16 -60 z" fill={p.rug} opacity=".9" />
          <path d="M718 56 h-16 v300 q10 -40 16 -60 z" fill={p.rug} opacity=".9" />
          <rect x="446" y="50" width="278" height="6" rx="3" fill="#2b2b2b" />
        </>
      )}

      {/* черновая стадия: штробы с кабелем, трубы, отметки размеров */}
      {raw && (
        <g>
          <path d="M120 16 V250 H300 V330" stroke="#e0793a" strokeWidth="5" fill="none" strokeLinecap="round" />
          <path d="M300 16 V120 H420 V330" stroke="#e0793a" strokeWidth="5" fill="none" strokeLinecap="round" />
          <path d="M60 430 V360 H200" stroke="#4aa3df" strokeWidth="7" fill="none" strokeLinecap="round" />
          <path d="M60 430 V380 H200" stroke="#e05a4f" strokeWidth="7" fill="none" strokeLinecap="round" opacity=".9" />
          {[[300, 330], [420, 330], [120, 250]].map(([x, y], i) => (
            <rect key={i} x={x - 11} y={y - 11} width="22" height="22" rx="11" fill="#5a5c60" stroke="#e0793a" strokeWidth="3" />
          ))}
          <g fontFamily="ui-monospace, Menlo, monospace" fontSize="13" fill="#f3f3f1">
            <line x1="760" y1="20" x2="760" y2="425" stroke="#f3f3f1" strokeWidth="1.2" strokeDasharray="4 4" />
            <text x="752" y="230" textAnchor="end">2 700 мм</text>
            <line x1="470" y1="360" x2="700" y2="360" stroke="#f3f3f1" strokeWidth="1.2" strokeDasharray="4 4" />
            <text x="585" y="380" textAnchor="middle">1 500 мм</text>
            <text x="310" y="312">220 В · 16 А</text>
          </g>
          {/* стремянка и ведро */}
          <path d="M610 590 L650 430 L690 590 M622 545 h56 M632 500 h36 M641 465 h18" stroke="#c9cbce" strokeWidth="5" fill="none" />
          <path d="M210 590 l8 -60 h56 l8 60 z" fill="#d7dadf" />
          <ellipse cx="246" cy="530" rx="28" ry="6" fill="#aeb2b7" />
        </g>
      )}

      {/* штукатурка: маяки и розетки */}
      {stage >= 1 && stage < 2 && (
        <g>
          {[90, 260, 430].map((x) => (
            <line key={x} x1={x} y1="30" x2={x} y2="420" stroke="#b3afa8" strokeWidth="3" />
          ))}
          {[[300, 330], [420, 330]].map(([x, y], i) => (
            <circle key={i} cx={x} cy={y} r="10" fill="#9e9a94" />
          ))}
          <path d="M210 590 l8 -60 h56 l8 60 z" fill="#d7dadf" />
        </g>
      )}

      {/* чистовая: розетки, плинтус, светильник */}
      {stage >= 2 && (
        <g>
          {[[300, 330], [420, 330]].map(([x, y], i) => (
            <rect key={i} x={x - 12} y={y - 12} width="24" height="24" rx="5" fill="#f7f7f5" stroke="#d0cdc8" />
          ))}
          <line x1="300" y1="0" x2="300" y2="70" stroke="#222" strokeWidth="2" />
          <path d="M272 70 h56 l-10 26 h-36 z" fill={stage >= 3 ? "#1f1f1f" : "#bdbdbd"} />
        </g>
      )}

      {/* мебель */}
      {stage >= 3 && (
        <g>
          <rect x="170" y="150" width="190" height="120" fill="#f5f2ec" stroke="#2b2b2b" strokeWidth="6" />
          <path d="M180 260 l50 -60 40 40 30 -30 50 50z" fill={p.accent} opacity=".85" />
          <circle cx="320" cy="180" r="12" fill={p.accent} opacity=".6" />
          <ellipse cx="300" cy="560" rx="250" ry="34" fill={p.rug} opacity=".9" />
          <rect x="110" y="390" width="360" height="110" rx="22" fill={p.sofa} />
          <rect x="110" y="350" width="360" height="70" rx="20" fill={p.sofa2} />
          <rect x="96" y="380" width="36" height="120" rx="16" fill={p.sofa2} />
          <rect x="448" y="380" width="36" height="120" rx="16" fill={p.sofa2} />
          <rect x="140" y="500" width="10" height="20" fill="#2a2a2a" />
          <rect x="430" y="500" width="10" height="20" fill="#2a2a2a" />
          <rect x="220" y="530" width="160" height="12" rx="6" fill="#2a2a2a" />
          <rect x="235" y="542" width="8" height="34" fill="#2a2a2a" />
          <rect x="357" y="542" width="8" height="34" fill="#2a2a2a" />
          <path d="M700 590 q-10 -80 0 -120 q30 30 18 120 z" fill="#3f6b4a" />
          <path d="M716 590 q30 -90 50 -110 q0 60 -30 110 z" fill="#4e7d58" />
          <rect x="690" y="560" width="50" height="34" rx="4" fill="#d8cdbd" />
        </g>
      )}

      {/* свет */}
      {light === "evening" && (
        <>
          <rect x="0" y="0" width="800" height="600" fill="#2a1500" opacity=".38" />
          {stage >= 2 && <circle cx="300" cy="110" r="180" fill={`url(#lamp${uid})`} />}
        </>
      )}
      {light === "cinema" && (
        <>
          <rect x="0" y="0" width="800" height="600" fill="#05070f" opacity=".72" />
          {stage >= 2 && (
            <>
              <rect x="0" y="12" width="800" height="5" fill="#d9b382" opacity=".9" />
              <rect x="0" y="0" width="800" height="40" fill="#d9b382" opacity=".12" />
            </>
          )}
          {stage >= 3 && <circle cx="265" cy="210" r="210" fill={`url(#tv${uid})`} />}
        </>
      )}
    </svg>
  );
}

/** Шторка «до / после»: тянется мышью и пальцем, управляется стрелками. */
export function BeforeAfter({
  light = "day",
  palette = "warm",
  before = 0,
  after = 3,
  labels = ["Было", "Стало"],
}: {
  light?: Light;
  palette?: Palette;
  before?: number;
  after?: number;
  labels?: [string, string];
}) {
  const [pos, setPos] = useState(50);
  const ref = useRef<HTMLDivElement>(null);
  const drag = useRef(false);
  const move = (clientX: number) => {
    const r = ref.current?.getBoundingClientRect();
    if (!r) return;
    setPos(Math.min(100, Math.max(0, ((clientX - r.left) / r.width) * 100)));
  };
  const down = (e: PointerEvent) => {
    drag.current = true;
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    move(e.clientX);
  };
  return (
    <div
      className="scene"
      ref={ref}
      onPointerDown={down}
      onPointerMove={(e) => drag.current && move(e.clientX)}
      onPointerUp={() => (drag.current = false)}
      onPointerCancel={() => (drag.current = false)}
    >
      <div className="layer">
        <RoomScene stage={before} light={light} palette={palette} />
      </div>
      <div className="layer" style={{ clipPath: `inset(0 0 0 ${pos}%)` }}>
        <RoomScene stage={after} light={light} palette={palette} />
      </div>
      <span className="tag l">{labels[0]}</span>
      <span className="tag r">{labels[1]}</span>
      <div className="handle" style={{ left: `${pos}%` }}>
        <span className="knob" aria-hidden="true">
          ⟷
        </span>
      </div>
      <input
        type="range"
        min={0}
        max={100}
        value={pos}
        onChange={(e) => setPos(Number(e.target.value))}
        aria-label="Сравнить до и после"
        style={{ pointerEvents: "none" }}
      />
    </div>
  );
}

export function LightSwitch({ value, onChange }: { value: Light; onChange: (v: Light) => void }) {
  const items: [Light, string][] = [
    ["day", "День"],
    ["evening", "Вечер"],
    ["cinema", "Кино"],
  ];
  return (
    <div className="seg" role="group" aria-label="Сценарий освещения">
      {items.map(([k, label]) => (
        <button key={k} type="button" aria-pressed={value === k} onClick={() => onChange(k)} data-cta={`light-${k}`}>
          {label}
        </button>
      ))}
    </div>
  );
}
