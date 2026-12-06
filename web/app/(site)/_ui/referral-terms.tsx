"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

type Program = {
  enabled: boolean;
  rate_pct: string;
  months: number;
  realtor_free_objects: number;
  builder_first_free: boolean;
  builder_first_free_limit: number;
  builder_first_free_left: number;
};

/** Условия партнёрской программы — берутся из админки, поэтому на сайте всегда актуальны. */
export function ReferralTerms() {
  const [p, setP] = useState<Program | null>(null);
  useEffect(() => {
    fetch("/api/v1/partners/program")
      .then((r) => (r.ok ? (r.json() as Promise<Program>) : null))
      .then(setP)
      .catch(() => setP(null));
  }, []);
  if (!p || !p.enabled) return null;
  const rate = String(Number(p.rate_pct));
  const steps = [
    { title: "Станьте партнёром", text: "Войдите по номеру телефона и откройте раздел «Партнёрам» в кабинете. Ссылка и код появятся сразу." },
    { title: "Отправьте ссылку клиенту", text: "Покупателю квартиры, заказчику, знакомому. Клиент регистрируется по ссылке или вводит ваш код." },
    { title: `Получайте ${rate}%`, text: `От каждой оплаты клиента за услуги moonra в течение ${p.months} мес. Все начисления видны в кабинете.` },
  ];
  return (
    <section className="block" id="referral">
      <div className="wrap">
        <div className="head">
          <span className="eyebrow">Риэлторам, строителям, дизайнерам</span>
          <h2>Приводите клиентов — получайте {rate}% от их оплат moonra</h2>
          <p className="lead">
            Вознаграждение считается только с оплат услуг сервиса (тарифы, приёмщик, CRM), не с денег за ремонт. Выплаты самозанятым, ИП и
            организациям по оферте.
          </p>
        </div>
        <div className="flow">
          {steps.map((s, i) => (
            <div key={s.title}>
              <b>{String(i + 1).padStart(2, "0")}</b>
              <h3>{s.title}</h3>
              <p>{s.text}</p>
            </div>
          ))}
        </div>
        <ul style={{ marginTop: 24 }}>
          {p.realtor_free_objects > 0 && (
            <li>Риэлторам — визуализации Миры для {p.realtor_free_objects} объектов в месяц бесплатно: покажите покупателю квартиру после ремонта.</li>
          )}
          {p.builder_first_free && p.builder_first_free_left > 0 && (
            <li>
              Строителям — пакет «Свой объект» на первый объект бесплатно для первых {p.builder_first_free_limit} бригад (осталось мест:{" "}
              {p.builder_first_free_left}).
            </li>
          )}
        </ul>
        <div className="cta-row">
          <Link href="/partner" className="btn btn-gold">
            Получить партнёрскую ссылку
          </Link>
          <Link href="/legal/partner-offer" className="btn btn-ghost">
            Условия программы
          </Link>
        </div>
      </div>
    </section>
  );
}
