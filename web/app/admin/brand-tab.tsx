"use client";

import { useEffect, useState } from "react";

import { brands, DEFAULT_BRAND, isBrand, type BrandKey } from "@/data/brands";
import { api, errorText } from "@/lib/api";
import { applyBrand } from "@/lib/brand";

import { ErrorNote, Loading } from "../components";

/** Вкладка «Фирменный стиль»: администратор сам включает один из пяти стилей для сайта и всех кабинетов. */
export function BrandTab() {
  const [current, setCurrent] = useState<BrandKey | null>(null);
  const [trying, setTrying] = useState<BrandKey | null>(null);
  const [saving, setSaving] = useState<BrandKey | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  useEffect(() => {
    api<{ brand: string }>("/site/settings")
      .then((d) => setCurrent(isBrand(d.brand) ? d.brand : DEFAULT_BRAND))
      .catch((err) => setError(errorText(err)));
  }, []);

  // Уходя с вкладки после примерки, возвращаем включённый стиль.
  useEffect(() => {
    return () => {
      const saved = localStorage.getItem("brand");
      if (isBrand(saved)) document.documentElement.dataset.brand = saved;
    };
  }, []);

  function tryOn(key: BrandKey) {
    setTrying(key);
    setDone(null);
    document.documentElement.dataset.brand = key;
  }

  function cancelTry() {
    setTrying(null);
    if (current) document.documentElement.dataset.brand = current;
  }

  async function enable(key: BrandKey) {
    setError(null);
    setDone(null);
    setSaving(key);
    try {
      const d = await api<{ brand: string }>("/admin/site/brand", { method: "PUT", body: { brand: key } });
      const next = isBrand(d.brand) ? d.brand : key;
      setCurrent(next);
      setTrying(null);
      applyBrand(next);
      setDone(`Стиль «${brands.find((b) => b.key === next)?.name}» включён на сайте и во всех кабинетах.`);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(null);
    }
  }

  if (current === null && !error) return <Loading />;

  return (
    <section>
      <p className="muted" style={{ marginTop: 0 }}>
        Логотип, знак, иконка, цвета и шрифт меняются целиком: на сайте и во всех кабинетах сразу. «Примерить» показывает стиль только вам,
        пока вы на этой странице. «Включить» — для всех посетителей.
      </p>
      <ErrorNote text={error} />
      {done && <p className="devnote">{done}</p>}
      {trying && trying !== current && (
        <p className="devnote">
          Вы примеряете «{brands.find((b) => b.key === trying)?.name}». Другие видят прежний стиль.{" "}
          <button type="button" className="link" onClick={cancelTry}>
            Вернуть включённый
          </button>
        </p>
      )}
      <div className="brand-grid">
        {brands.map((b) => {
          const on = b.key === current;
          return (
            <article key={b.key} className={on ? "card brand-card on" : "card brand-card"}>
              <div className="brand-preview" style={{ background: b.dark }}>
                <img src={`/brand/${b.key}/app-icon.svg`} alt="" width={44} height={44} />
                <img src={b.logoOnDark} alt={`Логотип стиля «${b.name}»`} className="brand-preview-logo" />
              </div>
              <div className="brand-preview light" style={{ background: b.light }}>
                <img src={b.znakOnLight} alt="" width={28} height={28} />
                <img src={b.logoOnLight} alt="" className="brand-preview-logo" />
              </div>
              <div className="brand-body">
                <div className="brand-title">
                  <h3>
                    {b.num}. {b.name}
                  </h3>
                  {on && <span className="badge">Включён</span>}
                </div>
                <p className="muted">{b.idea}</p>
                <p className="brand-font" style={{ fontFamily: b.fontCss, fontWeight: b.headWeight }}>
                  Ремонт под ключ
                </p>
                <p className="muted small">Шрифт: {b.font}</p>
                <div className="swatches">
                  {b.palette.map((c) => (
                    <span key={c.hex} title={`${c.name} ${c.hex}`}>
                      <i style={{ background: c.hex }} />
                      {c.name}
                    </span>
                  ))}
                </div>
                <div className="actions">
                  {!on && (
                    <button type="button" className="primary" onClick={() => void enable(b.key)} disabled={saving !== null}>
                      {saving === b.key ? "Включаем…" : "Включить"}
                    </button>
                  )}
                  {!on && (
                    <button type="button" className="secondary" onClick={() => tryOn(b.key)} disabled={trying === b.key}>
                      {trying === b.key ? "Примеряете" : "Примерить"}
                    </button>
                  )}
                  {on && <span className="muted small">Сейчас на сайте и в кабинетах</span>}
                </div>
              </div>
            </article>
          );
        })}
      </div>
    </section>
  );
}
