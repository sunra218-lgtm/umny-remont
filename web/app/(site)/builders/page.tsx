import type { Metadata } from "next";

import { builderBenefits, builderFaq, builderRequirements, builderSteps, site } from "@/data/site";

import { ClientMobileBar, ScrollButton } from "../_ui/client-parts";
import { Icon } from "../_ui/icons";
import { LeadForm } from "../_ui/lead-form";
import { LiteDemo } from "../_ui/lite-demo";

export const metadata: Metadata = {
  title: `Бригадам и мастерам — ${site.brand}`,
  description: "Заказы на ремонт с деньгами в резерве банка до начала этапа. Выплата после подписи акта, понятная приёмка по техкартам.",
};

const PAY_FLOW = [
  { t: "Смета утверждена заказчиком", d: "день 0" },
  { t: "Деньги этапа зарезервированы в банке", d: "день 0" },
  { t: "Работа по техкарте, фото каждый день", d: "дни 1–14" },
  { t: "Приёмка этапа экспертом", d: "день 15" },
  { t: "Акт подписан — выплата бригаде", d: "день 15" },
];

const ICONS = ["lock", "wallet", "users", "file", "truck", "shield", "phone", "star"];

export default function BuildersPage() {
  return (
    <>
      <section className="hero">
        <div className="grid-bg" />
        <div className="wrap hero-grid">
          <div>
            <span className="live">
              <span className="dot" /> Набираем бригады и мастеров · {site.region}
            </span>
            <h1>
              Работайте, <span className="gold">а не ищите клиентов и не выбивайте деньги.</span>
            </h1>
            <p className="sub">
              Заказчик резервирует деньги этапа <b>до начала работ</b>. Сдали этап — <b>выплата после подписи акта</b>. Заказы приводит
              платформа, материалы привозит менеджер.
            </p>
            <div className="cta-row">
              <ScrollButton to="zayavka" className="btn btn-gold" cta="builders-hero-lead">
                Стать подрядчиком
              </ScrollButton>
              <ScrollButton to="app" className="btn btn-ghost" cta="builders-hero-app">
                Посмотреть приложение
              </ScrollButton>
            </div>
            <div className="hero-facts">
              <div>
                <b>Деньги в резерве</b>
                <span>до старта этапа</span>
              </div>
              <div>
                <b>Без рекламы</b>
                <span>заказы от платформы</span>
              </div>
              <div>
                <b>{site.builderFeeShort}</b>
                <span>комиссия в пилоте</span>
              </div>
            </div>
          </div>
          <div className="panel">
            <div style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
              <span className="demo-note">Этап «Электрика» · пример</span>
              <span className="badge green">деньги в резерве</span>
            </div>
            <div className="total">420 000 ₽</div>
            {PAY_FLOW.map((p, i) => (
              <div className="kv" key={p.t}>
                <span style={{ display: "flex", gap: 10, alignItems: "center" }}>
                  <span style={{ color: i < 2 ? "var(--green)" : "var(--muted)" }}>
                    <Icon name={i < 2 ? "check" : "clock"} size={18} />
                  </span>
                  {p.t}
                </span>
                <span>{p.d}</span>
              </div>
            ))}
            <p className="note">Деньги заказчика лежат в банке с первого дня этапа. После подписи акта их не нужно «выбивать».</p>
          </div>
        </div>
      </section>

      <section className="block light">
        <div className="wrap">
          <div className="head reveal">
            <span className="eyebrow">Почему с нами</span>
            <h2>Что получает бригада</h2>
          </div>
          <div className="cards">
            {builderBenefits().map((b, i) => (
              <div className="card reveal" key={b.title}>
                <span className="icon">
                  <Icon name={ICONS[i]} />
                </span>
                <h3>{b.title}</h3>
                <p>{b.text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="block">
        <div className="wrap">
          <div className="head reveal">
            <span className="eyebrow">Как это работает</span>
            <h2>От заявки до выплаты</h2>
          </div>
          <div className="steps reveal" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))" }}>
            {builderSteps.map((s) => (
              <div className="step" key={s.n}>
                <b>{s.n}</b>
                <h3>{s.title}</h3>
                <p>{s.text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="block light" id="app">
        <div className="wrap split">
          <div className="reveal">
            <span className="eyebrow">Приложение прораба</span>
            <h2>Телефон вместо отчётов и звонков</h2>
            <p className="lead">Ссылка приходит в СМС, ничего не нужно устанавливать. Нажимайте пункты в телефоне справа: так выглядит чек-лист фото на день.</p>
            <ul className="list" style={{ marginTop: 28 }}>
              {[
                "Подсказка к каждому кадру: что и как снять",
                "Техкарта с допусками и дневной план",
                "Калькулятор материалов с запасом и упаковками",
                "Вопрос инженеру с фото и голосом прямо с объекта",
                "Нет связи — фото отправятся сами, когда появится интернет",
              ].map((t) => (
                <li key={t}>
                  <Icon name="check" />
                  {t}
                </li>
              ))}
            </ul>
          </div>
          <div className="reveal">
            <LiteDemo />
          </div>
        </div>
      </section>

      <section className="block">
        <div className="wrap split" style={{ alignItems: "start" }}>
          <div className="reveal">
            <span className="eyebrow">Требования</span>
            <h2>Кого мы ищем</h2>
            <ul className="list" style={{ marginTop: 28 }}>
              {builderRequirements.map((t) => (
                <li key={t}>
                  <Icon name="check" />
                  {t}
                </li>
              ))}
            </ul>
          </div>
          <div className="faq reveal">
            {builderFaq().map((f) => (
              <details key={f.q}>
                <summary>{f.q}</summary>
                <p>{f.a}</p>
              </details>
            ))}
          </div>
        </div>
      </section>

      <section className="block light" id="zayavka">
        <div className="wrap final">
          <div className="reveal">
            <span className="eyebrow">Заявка</span>
            <h2>Станьте подрядчиком платформы</h2>
            <p className="lead">Оставьте телефон и специализацию. Менеджер перезвонит, расскажет условия и пригласит на проверку.</p>
          </div>
          <div className="reveal">
            <LeadForm audience="builder" submitLabel="Отправить заявку" />
          </div>
        </div>
      </section>

      <ClientMobileBar primary="Стать подрядчиком" primaryTo="zayavka" />
    </>
  );
}
