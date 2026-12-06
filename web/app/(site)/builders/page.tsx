import type { Metadata } from "next";

import { builderBenefits, builderFaq, builderRequirements, builderSteps, site } from "@/data/site";

import { ClientMobileBar, ScrollButton } from "../_ui/client-parts";
import { Icon } from "../_ui/icons";
import { LeadForm } from "../_ui/lead-form";
import { LiteDemo } from "../_ui/lite-demo";

export const metadata: Metadata = {
  title: `Бригадам и мастерам — ${site.brand}`,
  description: "Строительным компаниям и бригадам: витрина в маркетплейсе с ценой за м², свой прайс работ, клиенты из дизайн-проектов заказчиков. Договор и оплата — напрямую.",
};

const PAY_FLOW = [
  { t: "Заказчик сделал дизайн-проект", d: "60 м²" },
  { t: "Смета посчитана по вашему прайсу", d: "1 240 000 ₽" },
  { t: "Вы в сравнении бригад у заказчика", d: "2-е место" },
  { t: "Заказчик выбрал вас — договор", d: "напрямую" },
  { t: "Этапы, отчёты, акты в приложении", d: "4 мес." },
];

const ICONS = ["star", "file", "users", "wallet", "shield", "lock", "phone", "star"];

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
              Выставьте компанию в маркетплейсе — <span className="gold">клиенты увидят цену своего ремонта по вашему прайсу.</span>
            </h1>
            <p className="sub">
              Витрина с <b>ценой за м²</b>, ваш <b>прайс работ</b> в системе, сметы и акты бесплатно на объектах заказчиков. Договор и оплата —
              напрямую с заказчиком, процент со сметы мы не берём.
            </p>
            <div className="cta-row">
              <a href="/join" className="btn btn-gold" data-cta="builders-hero-join">
                Зарегистрировать компанию
              </a>
              <ScrollButton to="app" className="btn btn-ghost" cta="builders-hero-app">
                Посмотреть приложение
              </ScrollButton>
            </div>
            <div className="hero-facts">
              <div>
                <b>Цена за м²</b>
                <span>на витрине маркетплейса</span>
              </div>
              <div>
                <b>Ваш прайс</b>
                <span>в сметах заказчиков</span>
              </div>
              <div>
                <b>{site.builderFeeShort}</b>
                <span>комиссия в пилоте</span>
              </div>
            </div>
          </div>
          <div className="panel">
            <div style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
              <span className="demo-note">Как к вам приходит клиент · пример</span>
              <span className="badge green">по вашему прайсу</span>
            </div>
            <div className="total">от 9 500 ₽/м²</div>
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
            <p className="note">Заказчик сравнивает бригады по цене своего ремонта, а не по обещаниям. Ваша цена за м² и прайс работают на вас.</p>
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
            <h2>От регистрации до клиента</h2>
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
            <span className="eyebrow">Регистрация</span>
            <h2>Станьте подрядчиком платформы</h2>
            <p className="lead">
              Зарегистрируйте компанию сами за пару минут: <a href="/join">moonra.pro/join</a>. Или оставьте телефон — менеджер перезвонит и
              поможет.
            </p>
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
