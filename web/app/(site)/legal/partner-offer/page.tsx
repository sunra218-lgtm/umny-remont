import type { Metadata } from "next";
import Link from "next/link";

import { operatorText, site } from "@/data/site";

import { DocLang } from "../lang-links";

// Версия совпадает с OFFER_VERSION на сервере (backend/app/modules/partners/config.py).
const VERSION = "2026-12-v1";

export const metadata: Metadata = {
  title: `Оферта партнёрской программы — ${site.brand}`,
  description: "Условия партнёрской программы: вознаграждение за приведённых клиентов, порядок начисления и выплат.",
};

// ЧЕРНОВИК: текст нужно вычитать юристу до запуска (налоги, форма договора с физлицами без статуса, реклама).
export default async function PartnerOffer({ searchParams }: { searchParams: Promise<{ lang?: string }> }) {
  const en = (await searchParams).lang === "en";
  return (
    <section className="block legal">
      <div className="wrap">
        <span className="eyebrow">{en ? "Document" : "Документ"}</span>
        <DocLang path="/legal/partner-offer" en={en} />
        {en ? (
          <>
            <h1>Partner program offer</h1>
            <p className="muted">Version {VERSION}. Draft, to be reviewed by a lawyer. Translation for convenience; for Russia the Russian version prevails.</p>
            <h2>1. Parties and subject</h2>
            <p>
              The operator of {site.brand} ({site.domain}) pays the partner a reward for clients who sign up through the partner's link or code and pay for
              {" "}{site.brand} services. The partner accepts this offer by ticking the box in the partner account.
            </p>
            <h2>2. Which client counts</h2>
            <p>
              A client is linked to the partner if they sign up through the partner link, or enter the partner code in their account within the period shown
              in the account and before their first payment. A client has only one partner; the first valid link counts. Existing users, the partner
              themselves, colleagues from the partner's organization and mutual invitations are not counted.
            </p>
            <h2>3. Reward</h2>
            <p>
              The reward is the percentage of each payment of the client for {site.brand} services (plans, inspector visits, CRM subscription) during the
              period shown in the partner account. Payments for renovation works, materials and furniture are never included. A reward waits for the refund
              period shown in the account; if the client gets a refund, the reward is cancelled or deducted from the next payout.
            </p>
            <h2>4. Payout</h2>
            <p>
              Payouts are made to the bank details of a self-employed person, sole trader or company provided in the partner account. A self-employed partner
              issues a receipt in the tax app. Taxes are paid by the partner under their tax regime. Minimum payout amount is shown in the account.
            </p>
            <h2>5. Rules</h2>
            <p>
              The partner must not send messages without consent, use misleading claims (including unproven "best price"), use the {site.brand} brand in
              paid advertising, or create fake accounts. The operator may review suspicious sign-ups, cancel rewards obtained in breach of these rules and
              suspend participation.
            </p>
            <h2>6. Data</h2>
            <p>
              The partner sees clients only in a masked form (first name and the last digits of the phone). Payout details are processed under a separate
              consent. See the <Link href="/legal/personal-data">personal data policy</Link>.
            </p>
            <h2>7. Changes and termination</h2>
            <p>
              The operator may change the terms by publishing a new version; new terms apply to payments made after publication. Either party may stop
              participation at any time; confirmed rewards are paid out.
            </p>
          </>
        ) : (
          <>
            <h1>Оферта партнёрской программы</h1>
            <p className="muted">Редакция {VERSION}. Черновик: до запуска текст вычитывает юрист.</p>

            <h2>1. Стороны и предмет</h2>
            <p>
              {operatorText()} (далее — Оператор) выплачивает партнёру вознаграждение за клиентов, которые зарегистрировались на {site.domain} по ссылке
              или коду партнёра и оплатили услуги сервиса {site.brand}. Партнёр принимает оферту, отмечая галочку в кабинете партнёра. Договор
              считается заключённым с этого момента (ст. 437, 438 ГК РФ).
            </p>

            <h2>2. Какой клиент считается приведённым</h2>
            <p>
              Клиент привязывается к партнёру, если зарегистрировался по ссылке партнёра или ввёл код партнёра в своём кабинете в срок, указанный в
              кабинете, и до первой оплаты. У клиента может быть только один партнёр, засчитывается первая действительная ссылка. Не засчитываются: уже
              зарегистрированные пользователи, сам партнёр, сотрудники организации партнёра, взаимные приглашения.
            </p>

            <h2>3. Вознаграждение</h2>
            <p>
              Вознаграждение — процент от каждой оплаты клиента за услуги {site.brand} (тарифы, выезды приёмщика, подписка CRM) в течение срока,
              указанного в кабинете партнёра. Процент и срок для конкретного партнёра также видны в кабинете. С оплат за работы по ремонту, материалы
              и мебель вознаграждение не начисляется никогда.
            </p>
            <p>
              Начисление ждёт срок на возврат, указанный в кабинете. Если клиенту вернули оплату, начисление отменяется, а если уже выплачено —
              удерживается из следующей выплаты.
            </p>

            <h2>4. Выплаты</h2>
            <p>
              Выплаты — по реквизитам самозанятого, ИП или организации, которые партнёр указал в кабинете. Самозанятый формирует чек в «Мой налог»
              и передаёт его Оператору. Налоги партнёр платит сам по своему налоговому режиму. Минимальная сумма выплаты указана в кабинете. Выплата —
              в течение 10 рабочих дней после подтверждения начислений.
            </p>

            <h2>5. Правила</h2>
            <p>
              Партнёр не рассылает сообщения без согласия получателей, не использует недостоверные утверждения (в том числе «лучшая цена» без
              доказательств — ФЗ «О рекламе»), не размещает платную рекламу с брендом {site.brand}, не регистрирует клиентов на свои или чужие номера.
              Оператор вправе проверять подозрительные регистрации, отменять начисления, полученные с нарушением правил, и приостанавливать участие.
            </p>

            <h2>6. Данные</h2>
            <p>
              Партнёр видит клиентов только в сокращённом виде (имя и последние цифры телефона). Реквизиты партнёра обрабатываются по{" "}
              <Link href="/legal/partner-consent">отдельному согласию</Link>. Подробнее — в{" "}
              <Link href="/legal/personal-data">Политике обработки персональных данных</Link>.
            </p>

            <h2>7. Изменение и прекращение</h2>
            <p>
              Оператор может изменить условия, опубликовав новую редакцию; новые условия действуют для оплат после публикации. Любая сторона может
              прекратить участие в любой момент; подтверждённые начисления выплачиваются.
            </p>
          </>
        )}
      </div>
    </section>
  );
}
