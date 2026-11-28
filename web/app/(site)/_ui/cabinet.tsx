"use client";

import { useState } from "react";

import { rub } from "@/data/site";

import { Icon } from "./icons";
import { RoomScene } from "./scene";

type Tab = "photo" | "money" | "plan" | "hidden";

const TABS: [Tab, string][] = [
  ["photo", "Камеры и фото"],
  ["money", "Деньги"],
  ["plan", "График"],
  ["hidden", "Скрытые работы"],
];

// Демо-данные: примерный объект, чтобы показать, как выглядит кабинет.
const FEED = [
  { day: "Сегодня, 18:40", stage: "Электрика: штробы, кабель", n: 14, status: "ok" as const, st: 0 },
  { day: "Вчера, 19:05", stage: "Электрика: разводка по щиту", n: 11, status: "ok" as const, st: 0 },
  { day: "26 ноября", stage: "Сантехника: опрессовка", n: 9, status: "wait" as const, st: 0 },
  { day: "25 ноября", stage: "Демонтаж завершён", n: 18, status: "ok" as const, st: 0 },
];

const STAGES = [
  { title: "Демонтаж и подготовка", amount: 180000, status: "paid" },
  { title: "Электрика и сантехника", amount: 420000, status: "reserved" },
  { title: "Штукатурка и стяжка", amount: 390000, status: "next" },
  { title: "Чистовая отделка", amount: 610000, status: "next" },
];

const PLAN = [
  { title: "Демонтаж", who: "Бригада · прораб", start: 0, len: 10, done: 100 },
  { title: "Электрика", who: "Электрик · технадзор", start: 9, len: 14, done: 72 },
  { title: "Сантехника", who: "Сантехник · технадзор", start: 12, len: 10, done: 55 },
  { title: "Штукатурка, стяжка", who: "Бригада", start: 24, len: 20, done: 0 },
  { title: "Плитка", who: "Плиточник", start: 42, len: 16, done: 0 },
  { title: "Чистовая", who: "Бригада · эксперт", start: 56, len: 30, done: 0 },
];

const HIDDEN = [
  { title: "Трасса кабеля, кухня", note: "Фото до штукатурки, привязка к углу и полу, сечение 2,5 мм²", n: 6, ok: true },
  { title: "Разводка воды, санузел", note: "Опрессовка 6 атм, 30 минут — без падения давления", n: 8, ok: true },
  { title: "Гидроизоляция пола", note: "Заход на стены 200 мм, фото слоёв", n: 5, ok: false },
  { title: "Слаботочка и интернет", note: "Кабели в гофре, схема к щиту", n: 4, ok: true },
];

export function CabinetDemo() {
  const [tab, setTab] = useState<Tab>("photo");
  return (
    <div className="demo">
      <div className="demo-top">
        <span className="dots" aria-hidden="true">
          <i />
          <i />
          <i />
        </span>
        <b style={{ fontSize: 14 }}>Двухкомнатная, 58 м²</b>
        <span className="badge green">
          <span className="dot" style={{ width: 6, height: 6 }} /> идут работы
        </span>
        <span className="demo-note" style={{ marginLeft: "auto" }}>
          Демо-данные
        </span>
      </div>
      <div className="demo-tabs" role="tablist" aria-label="Разделы кабинета">
        {TABS.map(([k, label]) => (
          <button key={k} role="tab" type="button" aria-selected={tab === k} onClick={() => setTab(k)} data-cta={`demo-${k}`}>
            {label}
          </button>
        ))}
      </div>
      <div className="demo-body" key={tab} role="tabpanel">
        {tab === "photo" && <PhotoTab />}
        {tab === "money" && <MoneyTab />}
        {tab === "plan" && <PlanTab />}
        {tab === "hidden" && <HiddenTab />}
      </div>
    </div>
  );
}

function PhotoTab() {
  const [t, setT] = useState(35);
  const stage = t < 30 ? 0 : t < 55 ? 1 : t < 85 ? 2 : 3;
  return (
    <div className="two">
      <div>
        <div className="scene" style={{ aspectRatio: "16 / 10" }}>
          <div className="layer">
            <RoomScene stage={stage} palette="warm" />
          </div>
          <span className="rec">
            <i /> Камера 1 · гостиная
          </span>
        </div>
        <div style={{ marginTop: 14 }}>
          <div className="field-label">
            <label htmlFor="tl">Таймлапс ремонта</label>
            <span className="mono">день {Math.round((t / 100) * 86)} из 86</span>
          </div>
          <input id="tl" className="range" type="range" min={0} max={100} value={t} style={{ ["--p" as string]: `${t}%` }} onChange={(e) => setT(Number(e.target.value))} />
        </div>
      </div>
      <div>
        <h3 style={{ marginBottom: 6 }}>Фотоотчёты по чек-листу</h3>
        <p className="muted" style={{ fontSize: 14, marginBottom: 12 }}>
          Каждый вечер прораб снимает обязательные кадры. Фото с геометкой и временем, старые снимки не пройдут.
        </p>
        <div className="feed">
          {FEED.map((f, i) => (
            <div className="feed-row" key={i}>
              <div className="thumb">
                <RoomScene stage={f.st} />
              </div>
              <div className="grow">
                {f.stage}
                <span>
                  {f.day} · {f.n} фото
                </span>
              </div>
              <span className={`status ${f.status}`}>{f.status === "ok" ? "принято" : "на проверке"}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function MoneyTab() {
  const total = STAGES.reduce((s, x) => s + x.amount, 0);
  const paid = STAGES.filter((s) => s.status === "paid").reduce((s, x) => s + x.amount, 0);
  const reserved = STAGES.filter((s) => s.status === "reserved").reduce((s, x) => s + x.amount, 0);
  return (
    <div className="two">
      <div>
        <div className="demo-note">Бюджет по смете</div>
        <div className="total" style={{ fontSize: 34 }}>
          {rub(total)}
        </div>
        <div className="money-bar">
          <i style={{ flexGrow: paid, background: "var(--green)" }} />
          <i style={{ flexGrow: reserved, background: "var(--gold)" }} />
          <i style={{ flexGrow: total - paid - reserved, background: "var(--bg-3)" }} />
        </div>
        <div className="legend">
          <span>
            <i style={{ background: "var(--green)" }} />
            Оплачено {rub(paid)}
          </span>
          <span>
            <i style={{ background: "var(--gold)" }} />В резерве {rub(reserved)}
          </span>
          <span>
            <i style={{ background: "var(--bg-3)" }} />
            Впереди {rub(total - paid - reserved)}
          </span>
        </div>
        <div className="kv" style={{ marginTop: 22 }}>
          <span>Изменений сметы без вашей подписи</span>
          <span style={{ color: "var(--green)" }}>0</span>
        </div>
        <div className="kv">
          <span>Версия сметы</span>
          <span>v3 · подписана 12.11</span>
        </div>
      </div>
      <div className="feed">
        {STAGES.map((s) => (
          <div className="feed-row" key={s.title}>
            <div className="grow">
              {s.title}
              <span className="mono">{rub(s.amount)}</span>
            </div>
            <span className={`status ${s.status === "paid" ? "ok" : s.status === "reserved" ? "wait" : "next"}`}>
              {s.status === "paid" ? "акт подписан" : s.status === "reserved" ? "в резерве" : "впереди"}
            </span>
          </div>
        ))}
        <p className="note">Деньги этапа лежат в банке. Подрядчик получит их, когда вы подпишете акт кодом из СМС.</p>
      </div>
    </div>
  );
}

function PlanTab() {
  const span = 86;
  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap", marginBottom: 12 }}>
        <span className="muted" style={{ fontSize: 14 }}>
          Сдача по договору: <b className="mono" style={{ color: "var(--text)" }}>20 февраля</b>
        </span>
        <span className="badge green">в графике</span>
      </div>
      {PLAN.map((p) => (
        <div className="gantt-row" key={p.title}>
          <div>
            {p.title}
            <span>{p.who}</span>
          </div>
          <div className="track">
            <i style={{ left: `${(p.start / span) * 100}%`, width: `${(p.len / span) * 100}%` }}>
              <b style={{ width: `${p.done}%` }} />
            </i>
          </div>
          <span className="mono" style={{ textAlign: "right", fontSize: 13 }}>
            {p.done}%
          </span>
        </div>
      ))}
      <p className="note">Куратор видит отставание раньше вас: нет фото, этап вышел за срок, приёмка затянулась — и сообщает.</p>
    </div>
  );
}

function HiddenTab() {
  return (
    <div className="two">
      <div className="plan" style={{ background: "#0d1016" }}>
        <MiniPlan />
      </div>
      <div className="feed">
        {HIDDEN.map((h) => (
          <div className="feed-row" key={h.title}>
            <span style={{ color: h.ok ? "var(--green)" : "var(--gold)" }}>
              <Icon name={h.ok ? "shield" : "clock"} />
            </span>
            <div className="grow">
              {h.title}
              <span>{h.note}</span>
            </div>
            <span className={`status ${h.ok ? "ok" : "wait"}`}>{h.ok ? `${h.n} фото · принято` : "ждёт технадзор"}</span>
          </div>
        ))}
        <p className="note">Стену закрывают только после приёмки технадзором. Через пять лет вы откроете архив и увидите, где идёт кабель.</p>
      </div>
    </div>
  );
}

function MiniPlan() {
  return (
    <svg viewBox="0 0 400 280" role="img" aria-label="Схема скрытых трасс">
      <rect x="20" y="20" width="360" height="240" fill="none" stroke="#3a3f4a" strokeWidth="6" />
      <line x1="220" y1="20" x2="220" y2="170" stroke="#3a3f4a" strokeWidth="5" />
      <line x1="220" y1="200" x2="220" y2="260" stroke="#3a3f4a" strokeWidth="5" />
      <line x1="20" y1="150" x2="150" y2="150" stroke="#3a3f4a" strokeWidth="5" />
      <path className="wire flow" d="M370 40 H240 V120 H120 V60 H40" stroke="#e0793a" />
      <path className="wire flow" d="M240 120 V240 H330" stroke="#e0793a" />
      <path className="wire" d="M40 250 H150 V170" stroke="#4aa3df" strokeWidth="3" />
      <path className="wire" d="M48 250 H158 V170" stroke="#e05a4f" strokeWidth="3" />
      <path className="wire" d="M370 60 H300 V200" stroke="#10b981" strokeDasharray="2 5" />
      <text x="360" y="34" textAnchor="end" fill="#9aa1ac" fontSize="11" fontFamily="ui-monospace, monospace">
        ЩР
      </text>
    </svg>
  );
}
