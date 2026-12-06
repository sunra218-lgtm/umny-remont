import type { Metadata } from "next";

import { bankIn, site, supplierFlow } from "@/data/site";

import { ClientMobileBar, ScrollButton } from "../_ui/client-parts";
import { Icon } from "../_ui/icons";
import { LeadForm } from "../_ui/lead-form";
import { PartnerTabs } from "../_ui/partner-tabs";
import { ReferralTerms } from "../_ui/referral-terms";

export const metadata: Metadata = {
  title: `Партнёрам — ${site.brand}`,
  description: "Поставщики материалов и мебели, дизайнеры, эксперты и сервисы: заказы с точной спецификацией из сметы и оплатой через банк.",
};

const WHY = [
  { icon: "file", title: "Точный заказ", text: "Позиции и количество считаются из сметы и техкарт, а не «на глаз» прораба. Меньше возвратов и пересортов." },
  { icon: "wallet", title: "Оплата без дебиторки", text: `Деньги заказчика зарезервированы ${bankIn()} до заказа. После приёмки на объекте оплата уходит вам.` },
  { icon: "calendar", title: "Спрос по графику", text: "Заказы привязаны к этапам ремонта: вы заранее видите, что и когда понадобится." },
  { icon: "eye", title: "Витрина в проектах", text: "Ваши товары и услуги попадают в дизайн-проекты и сметы заказчиков платформы." },
];

export default function PartnersPage() {
  return (
    <>
      <section className="hero">
        <div className="grid-bg" />
        <div className="wrap" style={{ position: "relative", maxWidth: 1000 }}>
          <span className="live">
            <span className="dot" /> Партнёрская программа · {site.region}
          </span>
          <h1>
            Ремонт собирается из партнёров. <span className="gold">Станьте одним из них.</span>
          </h1>
          <p className="sub" style={{ maxWidth: 720 }}>
            Поставщики материалов и мебели, дизайнеры и архитекторы, эксперты, сервисы и застройщики. Платформа приводит заказчиков,
            считает спецификацию, а оплата идёт <b>через резерв в банке</b>.
          </p>
          <div className="cta-row">
            <ScrollButton to="zayavka" className="btn btn-gold" cta="partners-hero-lead">
              Стать партнёром
            </ScrollButton>
            <ScrollButton to="referral" className="btn btn-ghost" cta="partners-hero-referral">
              Привести клиента
            </ScrollButton>
          </div>
        </div>
      </section>

      <ReferralTerms />

      <section className="block light">
        <div className="wrap">
          <div className="head reveal">
            <span className="eyebrow">Зачем</span>
            <h2>Что вы получаете</h2>
          </div>
          <div className="cards">
            {WHY.map((w) => (
              <div className="card reveal" key={w.title}>
                <span className="icon">
                  <Icon name={w.icon} />
                </span>
                <h3>{w.title}</h3>
                <p>{w.text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="block" id="types">
        <div className="wrap">
          <div className="head reveal">
            <span className="eyebrow">Направления</span>
            <h2>С кем мы работаем</h2>
          </div>
          <div className="reveal">
            <PartnerTabs />
          </div>
        </div>
      </section>

      <section className="block light">
        <div className="wrap">
          <div className="head reveal">
            <span className="eyebrow">Поставщикам</span>
            <h2>Как к вам приходит заказ</h2>
            <p className="lead">Шесть шагов от сметы до оплаты. Всё видно в кабинете поставщика.</p>
          </div>
          <div className="flow reveal">
            {supplierFlow.map((f, i) => (
              <div key={f.title}>
                <b>{String(i + 1).padStart(2, "0")}</b>
                <h3>{f.title}</h3>
                <p>{f.text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="block" id="zayavka">
        <div className="wrap final">
          <div className="reveal">
            <span className="eyebrow">Заявка</span>
            <h2>Обсудим партнёрство</h2>
            <p className="lead">Расскажите, что вы предлагаете. Мы пришлём условия и порядок подключения: договор, каталог или API, расчёты.</p>
          </div>
          <div className="reveal">
            <LeadForm audience="partner" submitLabel="Отправить заявку" />
          </div>
        </div>
      </section>

      <ClientMobileBar primary="Стать партнёром" primaryTo="zayavka" />
    </>
  );
}
