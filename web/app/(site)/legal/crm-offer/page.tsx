import type { Metadata } from "next";
import Link from "next/link";

import { operatorText, site } from "@/data/site";

import { DocLang } from "../lang-links";

// Версия совпадает с CRM_OFFER_VERSION на сервере (app/modules/nadzor/tariffs.py).
const VERSION = "2026-12-v1";

export const metadata: Metadata = {
  title: `Оферта на подписку CRM для подрядчиков — ${site.brand}`,
  description: "Условия подписки CRM для строительных бригад и компаний: тарифы Бригада, Компания, Про.",
};

// ЧЕРНОВИК: текст нужно вычитать юристу до запуска.
export default async function CrmOffer({ searchParams }: { searchParams: Promise<{ lang?: string }> }) {
  const en = (await searchParams).lang === "en";
  return (
    <section className="block legal">
      <div className="wrap">
        <span className="eyebrow">{en ? "Document" : "Документ"}</span>
        <DocLang path="/legal/crm-offer" en={en} />
        {en ? (
          <>
            <h1>Public offer for the contractor CRM subscription</h1>
            <p className="muted">Version {VERSION}. Translation for convenience; for Russia the Russian version prevails.</p>
            <h2>1. Subject</h2>
            <p>
              The operator of {site.brand} ({site.domain}) gives the contractor online access to the CRM: projects, estimates, tech cards, team, daily plans, photo
              reports and client communication. Access is a service; no software is transferred.
            </p>
            <h2>2. Plans and payment</h2>
            <p>
              Crew, Company and Pro plans are paid monthly in advance at the price shown in the account. A new plan price applies from the next paid month. A free
              trial may be offered; it does not renew automatically. There is no automatic charge: each month is paid by the contractor's owner.
            </p>
            <h2>3. Payments with clients</h2>
            <p>
              In the Supervision model the client pays the contractor directly. The operator does not receive or transfer money for the works and is not a party to
              the contract between the contractor and the client.
            </p>
            <h2>4. Cancellation</h2>
            <p>
              The contractor may stop paying at any time; access remains until the end of the paid month. Data can be exported on request within 30 days after the
              end of the subscription.
            </p>
            <h2>5. Data</h2>
            <p>
              Data is processed under the <Link href="/legal/personal-data">personal data policy</Link>.
            </p>
          </>
        ) : (
          <>
            <h1>Публичная оферта на подписку CRM для подрядчиков</h1>
            <p className="muted">Редакция {VERSION}</p>
            <h2>1. Предмет</h2>
            <p>
              {operatorText()} (сервис «{site.brand}», {site.domain}) предоставляет подрядчику удалённый доступ к CRM: объекты, сметы, техкарты, команда, план дня,
              фотоотчёты и связь с заказчиком. Доступ — услуга, программа подрядчику не передаётся.
            </p>
            <h2>2. Тарифы и оплата</h2>
            <p>
              Тарифы «Бригада», «Компания» и «Про» оплачиваются помесячно вперёд по цене, указанной в кабинете. Новая цена тарифа действует со следующего
              оплаченного месяца. Может действовать бесплатный пробный период; он не продлевается сам. Автоматических списаний нет: каждый месяц оплачивает
              руководитель подрядчика. Акцепт оферты — отметка согласия в кабинете.
            </p>
            <h2>3. Расчёты с заказчиками</h2>
            <p>
              В модели «Надзор» заказчик платит подрядчику напрямую. Исполнитель не принимает и не передаёт деньги за работы и не является стороной договора между
              подрядчиком и заказчиком.
            </p>
            <h2>4. Отказ</h2>
            <p>
              Подрядчик может прекратить оплату в любой момент; доступ сохраняется до конца оплаченного месяца. Выгрузку данных можно запросить в течение 30 дней
              после окончания подписки.
            </p>
            <h2>5. Данные</h2>
            <p>
              Персональные данные — по <Link href="/legal/personal-data">политике обработки персональных данных</Link>.
            </p>
          </>
        )}
      </div>
    </section>
  );
}
