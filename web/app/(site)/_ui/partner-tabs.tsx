"use client";

import { useState } from "react";

import { partnerTypes } from "@/data/site";

import { Icon } from "./icons";

const ICONS: Record<string, string> = {
  materials: "box",
  furniture: "sofa",
  designers: "compass",
  experts: "ruler",
  services: "truck",
  channels: "handshake",
};

export function PartnerTabs() {
  const [key, setKey] = useState(partnerTypes[0].key);
  const t = partnerTypes.find((p) => p.key === key) ?? partnerTypes[0];
  return (
    <div>
      <div className="tabs-row" role="tablist" aria-label="Направления партнёрства">
        {partnerTypes.map((p) => (
          <button key={p.key} type="button" role="tab" className="chip" aria-selected={p.key === key} aria-pressed={p.key === key} onClick={() => setKey(p.key)}>
            {p.title}
          </button>
        ))}
      </div>
      <div className="panel split" key={t.key} role="tabpanel" style={{ animation: "s-fade .35s var(--ease)", alignItems: "start" }}>
        <div>
          <span className="icon">
            <Icon name={ICONS[t.key] ?? "check"} />
          </span>
          <h3 style={{ fontSize: 26, letterSpacing: "-0.02em" }}>{t.title}</h3>
          <p className="lead" style={{ marginTop: 10 }}>
            {t.lead}
          </p>
        </div>
        <ul className="list">
          {t.points.map((x) => (
            <li key={x}>
              <Icon name="check" />
              {x}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
