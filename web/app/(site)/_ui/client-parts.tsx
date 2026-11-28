"use client";

import { useState } from "react";

import { calculate, examples, range } from "@/data/site";

import { setCalculator } from "./calculator";
import { MobileBar, scrollToId } from "./chrome";
import { BeforeAfter, LightSwitch, type Light } from "./scene";

export function HeroVisual() {
  const [light, setLight] = useState<Light>("day");
  return (
    <div>
      <BeforeAfter light={light} palette="warm" labels={["Бетон и трассы", "Готовый интерьер"]} />
      <div className="scene-bar">
        <span className="demo-note">Потяните шторку · рисунок-пример</span>
        <LightSwitch value={light} onChange={setLight} />
      </div>
    </div>
  );
}

export function Examples() {
  return (
    <div className="cards" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))" }}>
      {examples.map((ex) => {
        const r = calculate(ex.input);
        return (
          <article key={ex.title} className="card reveal" style={{ padding: 0, overflow: "hidden" }}>
            <BeforeAfter palette={ex.palette} light={ex.palette === "dark" ? "evening" : "day"} labels={["До", "После"]} />
            <div style={{ padding: 22 }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 8, alignItems: "center" }}>
                <h3>{ex.title}</h3>
                <span className="badge">пример расчёта</span>
              </div>
              <p>{ex.text}</p>
              <div className="kv" style={{ marginTop: 14 }}>
                <span>Ориентир</span>
                <span>
                  {range(r.low, r.high)}
                </span>
              </div>
              <div className="kv">
                <span>Срок</span>
                <span>≈ {r.days} дн.</span>
              </div>
              <button type="button" className="btn btn-ghost btn-sm" style={{ marginTop: 14, width: "100%" }} onClick={() => setCalculator(ex.input)} data-cta="example-calc">
                Посчитать такой же
              </button>
            </div>
          </article>
        );
      })}
    </div>
  );
}

export function ScrollButton({ to, className, children, cta }: { to: string; className: string; children: React.ReactNode; cta: string }) {
  return (
    <button type="button" className={className} onClick={() => scrollToId(to)} data-cta={cta}>
      {children}
    </button>
  );
}

export function ClientMobileBar({ primary = "Рассчитать", primaryTo = "calc" }: { primary?: string; primaryTo?: string }) {
  return (
    <MobileBar>
      <button type="button" className="btn btn-gold" onClick={() => scrollToId(primaryTo)} data-cta="mbar-primary">
        {primary}
      </button>
      <button type="button" className="btn btn-ghost" onClick={() => scrollToId("zayavka")} data-cta="mbar-lead">
        Заявка
      </button>
    </MobileBar>
  );
}
