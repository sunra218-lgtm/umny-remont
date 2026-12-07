import type { Metadata } from "next";
import Link from "next/link";

import { operatorText, site } from "@/data/site";

import { DocLang } from "../lang-links";

// Версия совпадает с SUPERVISION_OFFER_VERSION на сервере (app/modules/nadzor/tariffs.py):
// она записывается при выборе тарифа. Меняете текст — меняете версию в обоих местах.
const VERSION = "2026-12-v2";
const DATE_RU = "7 декабря 2026 г.";
const DATE_EN = "7 December 2026";

export const metadata: Metadata = {
  title: `Оферта на надзор за ремонтом — ${site.brand}`,
  description: "Условия услуги «Надзор + CRM»: эксперт, проверка фото и смет, камеры. Расчёты за работы — напрямую между заказчиком и подрядчиком.",
};

// ЧЕРНОВИК: текст нужно вычитать юристу до запуска. Для других стран при запуске
// публикуется отдельная редакция по местному праву.
export default async function NadzorOffer({ searchParams }: { searchParams: Promise<{ lang?: string }> }) {
  const en = (await searchParams).lang === "en";
  return (
    <section className="block legal">
      <div className="wrap">
        <span className="eyebrow">{en ? "Document" : "Документ"}</span>
        <DocLang path="/legal/nadzor-offer" en={en} />
        {en ? <OfferEn /> : <OfferRu />}
      </div>
    </section>
  );
}

function OfferRu() {
  return (
    <>
      <h1>Публичная оферта на услуги надзора за ремонтом</h1>
      <p className="muted">
        Редакция {VERSION} от {DATE_RU}
      </p>
      <h2>1. Стороны</h2>
      <p>
        Исполнитель — {operatorText()}, сервис «{site.brand}» на сайте {site.domain}. Заказчик — человек, который выбрал тариф надзора в личном кабинете, отметил
        согласие с этой офертой и оплатил надзор. Отметка и оплата — акцепт оферты (п. 3 ст. 438 ГК РФ).
      </p>
      <h2>2. Главное: деньги за работы идут без нас</h2>
      <p>
        <b>
          Исполнитель не является стороной договора подряда между Заказчиком и подрядчиком. Исполнитель не принимает, не хранит и не передаёт деньги за работы и
          материалы и не является платёжным агентом.
        </b>{" "}
        Заказчик и подрядчик заключают договор и рассчитываются между собой напрямую. За качество, сроки и гарантию работ отвечает подрядчик по договору с Заказчиком.
      </p>
      <h2>3. Что входит в услугу</h2>
      <ul>
        <li>выезды эксперта технического надзора на объект: замер, приёмка этапов и скрытых работ, финальная приёмка — в количестве по тарифу;</li>
        <li>проверка фотоотчётов и смет подрядчика с помощью ИИ-ассистента Миры и разбор отмеченных случаев экспертом;</li>
        <li>камеры на объекте — если они входят в тариф и Заказчик дал согласие на съёмку;</li>
        <li>личный кабинет с этапами ремонта и отметкой по каждому этапу: «принят — можно платить» или «не принят — не платите».</li>
      </ul>
      <p>
        Отметка «можно платить» — рекомендация Исполнителя по итогам приёмки. Решение об оплате подрядчику Заказчик принимает сам.
      </p>
      <p>
        Дизайн-проект — если он входит в тариф или включён на объекте. Сколько вариантов дизайна, картинок комнат и видео-визуализаций входит в тариф, указано на
        странице <Link href="/servis">«Сервис и тарифы»</Link> и в личном кабинете на странице дизайна; там же видно, сколько уже использовано. Сверх этого — по
        согласованию с куратором. Варианты дизайна, которые не вошли в итоговый проект, Исполнитель использует в своих материалах только с отдельного необязательного
        согласия Заказчика и без данных о Заказчике и квартире (<Link href="/legal/content-consent">условия согласия</Link>).
      </p>
      <h2>4. Тарифы и оплата</h2>
      <p>
        Тарифы «Старт», «Стандарт» и «Люкс» с ценой за квадратный метр и минимальной ценой за объект опубликованы на странице <Link href="/nadzor">«Надзор»</Link> и в
        личном кабинете. Цена фиксируется в момент выбора тарифа и дальше не меняется. Оплата — сразу или помесячно равными платежами (помесячная оплата дороже на
        величину, указанную при выборе). Оплата — банковской картой или через СБП на сайте банка; чек приходит на телефон или почту.
      </p>
      <h2>5. Сроки</h2>
      <p>
        Надзор действует с первой оплаты до финальной приёмки, но не дольше срока ремонта по графику подрядчика плюс три месяца. Если выезды по тарифу закончились,
        дополнительный выезд оплачивается по цене, указанной в кабинете.
      </p>
      <h2>6. Отказ и возврат</h2>
      <p>
        Заказчик может отказаться от услуги в любой момент (ст. 32 Закона «О защите прав потребителей»). Исполнитель возвращает оплату за вычетом фактически оказанных
        услуг: проведённых выездов эксперта по цене выезда и дней работы кабинета и проверок пропорционально сроку.
      </p>
      <h2>7. Ответственность</h2>
      <p>
        Исполнитель отвечает за качество своих услуг надзора в пределах, установленных законом. Исполнитель не отвечает за действия подрядчика и за расчёты между
        Заказчиком и подрядчиком.
      </p>
      <h2>8. Данные и связь</h2>
      <p>
        Персональные данные обрабатываются по <Link href="/legal/personal-data">политике обработки персональных данных</Link>. Вопросы и претензии — по контактам
        внизу страницы; ответ — в течение 10 дней.
      </p>
    </>
  );
}

function OfferEn() {
  return (
    <>
      <h1>Public offer for renovation supervision services</h1>
      <p className="muted">
        Version {VERSION} of {DATE_EN}. This is a translation for convenience; for clients in Russia the Russian version prevails. A version under local law is
        published for each country at launch.
      </p>
      <h2>1. Parties</h2>
      <p>
        The Provider is the operator of the {site.brand} service at {site.domain}. The Client is the person who selected a supervision plan in their account,
        accepted this offer and paid for supervision. Ticking the box and paying constitute acceptance of the offer.
      </p>
      <h2>2. Key point: payments for the works do not go through us</h2>
      <p>
        <b>
          The Provider is not a party to the construction contract between the Client and the contractor. The Provider does not receive, hold or transfer money for
          works or materials and is not a payment agent.
        </b>{" "}
        The Client and the contractor sign their own contract and pay each other directly. The contractor is responsible for the quality, timing and warranty of
        the works.
      </p>
      <h2>3. What is included</h2>
      <ul>
        <li>site visits by a technical supervision expert: measurement, acceptance of stages and hidden works, final acceptance — as many as the plan includes;</li>
        <li>review of the contractor's photo reports and estimates by the Mira AI assistant, with flagged cases reviewed by the expert;</li>
        <li>cameras on site — if included in the plan and the Client has agreed to recording;</li>
        <li>an online dashboard with renovation stages and a status for each: “accepted — OK to pay” or “not accepted — don't pay”.</li>
      </ul>
      <p>The “OK to pay” status is the Provider's recommendation based on the acceptance. The Client decides on paying the contractor.</p>
      <p>
        Design project — if the plan includes it or it is enabled for the project. The number of design options, room images and video walkthroughs included in
        each plan is shown on the <Link href="/servis?lang=en">Service and plans</Link> page and on the design page of the dashboard, together with how many are used.
        More by agreement with the curator. Design options that did not make it into the final project are used in the Provider's own materials only with the
        Client's separate optional consent and without any data about the Client or the apartment.
      </p>
      <h2>4. Plans and payment</h2>
      <p>
        The Start, Standard and Lux plans, with a price per square metre and a minimum price per project, are published on the{" "}
        <Link href="/nadzor?lang=en">Supervision</Link> page and in the account. The price is fixed when the plan is chosen. Payment is in full or in equal monthly
        instalments (monthly payment costs more by the percentage shown when choosing). Payment is made by card or a local instant payment system on the bank's
        page.
      </p>
      <h2>5. Term</h2>
      <p>
        Supervision runs from the first payment until the final acceptance, but no longer than the contractor's schedule plus three months. Extra visits beyond the
        plan are charged at the price shown in the account.
      </p>
      <h2>6. Cancellation and refunds</h2>
      <p>
        The Client may cancel at any time. The Provider refunds the payment minus services actually provided: completed expert visits at the visit price and the
        dashboard and checks pro rata.
      </p>
      <h2>7. Liability</h2>
      <p>
        The Provider is responsible for the quality of its supervision services as provided by law and is not liable for the contractor's actions or for
        payments between the Client and the contractor.
      </p>
      <h2>8. Data and contact</h2>
      <p>
        Personal data is processed under the <Link href="/legal/personal-data">personal data policy</Link>. Questions and claims — via the contacts at the bottom of
        the page; we reply within 10 days.
      </p>
    </>
  );
}
