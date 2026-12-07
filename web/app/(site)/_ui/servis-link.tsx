"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

/**
 * Включена ли страница /servis «Сервис и тарифы» (выключатель в админке → «Функции»).
 * Пока ответ не пришёл — null: ссылки не показываем, чтобы не мигали.
 */
export function useServisPage(): boolean | null {
  const [on, setOn] = useState<boolean | null>(null);
  useEffect(() => {
    let alive = true;
    fetch("/api/v1/site/settings", { headers: { Accept: "application/json" } })
      .then((r) => (r.ok ? r.json() : null))
      .then((d: { servis_page?: unknown } | null) => {
        if (alive) setOn(d ? d.servis_page !== false : false);
      })
      .catch(() => alive && setOn(false));
    return () => {
      alive = false;
    };
  }, []);
  return on;
}

/** Плашка на главной: новая модель — платите строителю напрямую, у нас только сервис. */
export function ServisBanner() {
  const on = useServisPage();
  if (!on) return null;
  return (
    <section className="block light" aria-label="Сервис без взаиморасчётов">
      <div className="wrap">
        <div
          className="card"
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: 16,
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <div style={{ maxWidth: 720 }}>
            <span className="eyebrow">Новое</span>
            <h3 style={{ margin: "6px 0" }}>Свой строитель? Платите ему напрямую, а мы ведём ремонт как сервис</h3>
            <p style={{ margin: 0 }}>
              Мы не держим ваши деньги: дизайн-проект, смета, материалы, контроль этапов и приёмщик по фиксированным тарифам.
            </p>
          </div>
          <Link href="/servis" className="btn btn-gold" data-cta="home-servis">
            Тарифы сервиса
          </Link>
        </div>
      </div>
    </section>
  );
}
