"use client";

import { useEffect, useState } from "react";

import { api, errorText } from "@/lib/api";

import { ErrorNote } from "../components";

import { DesignPacksSwitch } from "./design-packs-switch";
import { ServisPageSwitch } from "./servis-page-switch";

type Pick = { approval: boolean; door_kit: boolean };

const ITEMS: { key: keyof Pick; title: string; on: string; off: string }[] = [
  {
    key: "approval",
    title: "Утверждение отделки заказчиком",
    on: "Заказчик видит «утверждено N из M», утверждает каждую позицию или всю комнату. Замена товара снимает утверждение.",
    off: "Заказчик просто выбирает отделку, без отметок «утверждено». Прежние утверждения сохранятся и вернутся при включении.",
  },
  {
    key: "door_kit",
    title: "Двери комплектом",
    on: "Заказчик выбирает ширину проёма, открывание и доборы. В смету и корзину идут коробка, наличники и фурнитура, если их нет в комплекте двери.",
    off: "Дверь считается одним полотном, без размеров и комплектующих.",
  },
];

/** Выключатели функций платформы: каждую новую функцию можно включить и выключить. */
export function FunctionsTab() {
  const [pick, setPick] = useState<Pick | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Pick>("/admin/design/pick")
      .then(setPick)
      .catch((err) => setError(errorText(err)));
  }, []);

  async function toggle(key: keyof Pick) {
    if (!pick) return;
    setBusy(true);
    setError(null);
    try {
      setPick(await api<Pick>("/admin/design/pick", { method: "PUT", body: { [key]: !pick[key] } }));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <ServisPageSwitch />
      <DesignPacksSwitch />
      <div className="card">
        <h2 style={{ marginTop: 0 }}>Подбор отделки в дизайн-проекте</h2>
        <p className="muted">
          Карточка товара с фото, артикулом, характеристиками и вариантами на замену есть всегда. Остальное включается здесь для всех
          объектов сразу. Модуль «Дизайн-проект» целиком включается на каждом объекте.
        </p>
        {ITEMS.map((it) => (
          <div key={it.key} className="boxed" style={{ marginBottom: 12 }}>
            <div className="row between">
              <b>
                {it.title}: {pick ? (pick[it.key] ? "включено" : "выключено") : "…"}
              </b>
              <button type="button" className="secondary small" disabled={busy || !pick} onClick={() => void toggle(it.key)}>
                {pick?.[it.key] ? "Выключить" : "Включить"}
              </button>
            </div>
            <p className="muted small" style={{ margin: "6px 0 0" }}>
              {pick && !pick[it.key] ? it.off : it.on}
            </p>
          </div>
        ))}
        <ErrorNote text={error} />
      </div>
    </>
  );
}
