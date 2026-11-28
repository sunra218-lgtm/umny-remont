"use client";

import { useEffect, useMemo, useState } from "react";

import { calc, calculate, range, rub, type CalcInput, type ObjectKey, type TierKey } from "@/data/site";

import { scrollToId } from "./chrome";

export const CALC_SAVE = "site:calc-save";
export const CALC_SET = "site:calc-set";

export type SavedCalc = { summary: string; details: Record<string, string> };

export function calcDetails(input: CalcInput): SavedCalc {
  const r = calculate(input);
  const opts = calc.options.filter((o) => input.options.includes(o.key)).map((o) => o.title);
  const details: Record<string, string> = {
    Площадь: `${input.area} м²`,
    Объект: calc.objects[input.object].title,
    Пакет: calc.tiers[input.tier].title,
    Опции: opts.length ? opts.join(", ") : "нет",
    Ориентир: range(r.low, r.high),
    Срок: `≈ ${r.days} дн.`,
  };
  return { summary: `${input.area} м², ${calc.tiers[input.tier].title}, ${range(r.low, r.high)}`, details };
}

const COLORS = ["#d9b382", "#10b981", "#8d939b", "#5b8cff", "#c07a5a"];

export function Calculator() {
  const [input, setInput] = useState<CalcInput>({ area: calc.area.initial, tier: "comfort", object: "new", options: ["design", "cameras"] });
  const r = useMemo(() => calculate(input), [input]);
  const set = (patch: Partial<CalcInput>) => setInput((v) => ({ ...v, ...patch }));
  const toggle = (key: string) => set({ options: input.options.includes(key) ? input.options.filter((k) => k !== key) : [...input.options, key] });

  useEffect(() => {
    const onSet = (e: Event) => setInput((e as CustomEvent<CalcInput>).detail);
    window.addEventListener(CALC_SET, onSet);
    return () => window.removeEventListener(CALC_SET, onSet);
  }, []);

  const save = () => {
    window.dispatchEvent(new CustomEvent<SavedCalc>(CALC_SAVE, { detail: calcDetails(input) }));
    scrollToId("zayavka");
  };

  const pct = ((input.area - calc.area.min) / (calc.area.max - calc.area.min)) * 100;
  const parts = [
    ...r.stages.map((s) => ({ title: s.title, amount: s.amount })),
    { title: "Материалы", amount: r.materials },
    ...(r.options ? [{ title: "Услуги и опции", amount: r.options }] : []),
  ];
  const months = Math.round((r.days / 30) * 10) / 10;

  return (
    <div className="calc">
      <div className="panel">
        <div className="group">
          <div className="field-label">
            <label htmlFor="area">Площадь</label>
            <b>
              {input.area} <span style={{ fontSize: 14, color: "var(--muted)" }}>м²</span>
            </b>
          </div>
          <input
            id="area"
            className="range"
            type="range"
            min={calc.area.min}
            max={calc.area.max}
            step={calc.area.step}
            value={input.area}
            style={{ ["--p" as string]: `${pct}%` }}
            onChange={(e) => set({ area: Number(e.target.value) })}
          />
          <div className="ticks">
            <span>{calc.area.min}</span>
            <span>100</span>
            <span>175</span>
            <span>{calc.area.max}</span>
          </div>
        </div>

        <div className="group">
          <div className="field-label">
            <span>Тип объекта</span>
          </div>
          <div className="choices">
            {(Object.keys(calc.objects) as ObjectKey[]).map((k) => (
              <button key={k} type="button" className="choice" aria-pressed={input.object === k} onClick={() => set({ object: k })}>
                {calc.objects[k].title}
                <small>{calc.objects[k].note}</small>
              </button>
            ))}
          </div>
        </div>

        <div className="group">
          <div className="field-label">
            <span>Уровень отделки</span>
          </div>
          <div className="choices">
            {(Object.keys(calc.tiers) as TierKey[]).map((k) => (
              <button key={k} type="button" className="choice" aria-pressed={input.tier === k} onClick={() => set({ tier: k })}>
                {calc.tiers[k].title}
                <small>{calc.tiers[k].note}</small>
              </button>
            ))}
          </div>
        </div>

        <div className="group" style={{ marginBottom: 0 }}>
          <div className="field-label">
            <span>Услуги платформы</span>
          </div>
          {calc.options.map((o) => (
            <label key={o.key} className="toggle">
              <input type="checkbox" checked={input.options.includes(o.key)} onChange={() => toggle(o.key)} />
              <span className="switch" aria-hidden="true" />
              <span className="t">
                {o.title}
                <span>{o.hint}</span>
              </span>
              <span className="price">
                {o.perM2 ? `${rub(o.perM2)}/м²` : o.perMonth ? `${rub(o.perMonth)}/мес` : rub(o.fixed ?? 0)}
              </span>
            </label>
          ))}
        </div>
      </div>

      <div className="result" aria-live="polite">
        <div style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
          <span className="demo-note">Ориентир бюджета</span>
          {calc.pricesAreDemo && <span className="badge gold">Предварительно</span>}
        </div>
        <div className="total">
          {range(r.low, r.high)}
        </div>
        <div className="muted" style={{ fontSize: 14 }}>
          Срок около <b className="mono" style={{ color: "var(--text)" }}>{r.days} дн.</b> ({months.toLocaleString("ru-RU")} мес.)
        </div>
        <div className="bars" aria-hidden="true">
          {parts.map((p, i) => (
            <i key={p.title} style={{ flexGrow: p.amount, background: COLORS[i % COLORS.length] }} />
          ))}
        </div>
        <div style={{ marginTop: 12 }}>
          {parts.map((p, i) => (
            <div className="kv" key={p.title}>
              <span>
                <i style={{ display: "inline-block", width: 8, height: 8, borderRadius: 2, background: COLORS[i % COLORS.length], marginRight: 8 }} />
                {p.title}
              </span>
              <span>{rub(p.amount)}</span>
            </div>
          ))}
          <div className="kv" style={{ fontWeight: 600 }}>
            <span style={{ color: "var(--text)" }}>Итого</span>
            <span>{rub(r.total)}</span>
          </div>
        </div>
        <button type="button" className="btn btn-gold" style={{ width: "100%", marginTop: 20 }} onClick={save} data-cta="calc-save">
          Отправить расчёт инженеру
        </button>
        <p className="note">
          Это предварительный расчёт, не оферта. Точную смету инженер составит после замера, и она зафиксируется в договоре: без вашей
          подписи сумма не меняется.
        </p>
      </div>
    </div>
  );
}

export function setCalculator(input: CalcInput) {
  window.dispatchEvent(new CustomEvent<CalcInput>(CALC_SET, { detail: input }));
  scrollToId("calc");
}
