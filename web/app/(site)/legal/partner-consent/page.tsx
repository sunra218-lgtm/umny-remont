import type { Metadata } from "next";
import Link from "next/link";

import { operatorText, pdContact, site } from "@/data/site";

import { DocLang } from "../lang-links";

// Версия совпадает с PAYOUT_CONSENT_VERSION на сервере (backend/app/modules/partners/config.py).
const VERSION = "2026-12-v1";

export const metadata: Metadata = {
  title: `Согласие на обработку данных для выплат партнёру — ${site.brand}`,
  description: "Согласие партнёра на обработку реквизитов для выплаты вознаграждения.",
};

// Отдельное согласие (ч. 1 ст. 9 152-ФЗ): галочка у формы реквизитов в кабинете партнёра ведёт сюда.
export default async function PartnerConsent({ searchParams }: { searchParams: Promise<{ lang?: string }> }) {
  const en = (await searchParams).lang === "en";
  return (
    <section className="block legal">
      <div className="wrap">
        <span className="eyebrow">{en ? "Document" : "Документ"}</span>
        <DocLang path="/legal/partner-consent" en={en} />
        {en ? (
          <>
            <h1>Consent to processing of data for partner payouts</h1>
            <p className="muted">Version {VERSION}. Translation for convenience; the Russian version prevails.</p>
            <p>
              By saving payout details in the partner account I consent to the operator of {site.brand} ({site.domain}) processing my full name or company
              name, tax ID, bank name, bank code, account number and e-mail in order to calculate and pay partner rewards, keep accounting and tax records
              and exchange documents. Data is stored on servers in Russia and passed only to the bank for the transfer and to authorities when required by
              law. The consent is valid while I take part in the program and for the period required by accounting law. I may withdraw it at any time by
              deleting the details in my account or by writing to the operator; after that rewards cannot be paid until new details are given.
            </p>
          </>
        ) : (
          <>
            <h1>Согласие на обработку данных для выплат партнёру</h1>
            <p className="muted">Редакция {VERSION}</p>
            <p>
              Сохраняя реквизиты в кабинете партнёра и отмечая галочку согласия, я свободно, своей волей и в своём интересе даю конкретное,
              предметное, информированное, сознательное и однозначное согласие на обработку моих персональных данных Оператору — {operatorText()}.
            </p>
            <h2>Какие данные</h2>
            <p>ФИО или название организации; ИНН; статус (самозанятый, ИП, организация); банк, БИК, номер счёта; адрес электронной почты; номер телефона из кабинета.</p>
            <h2>Для чего</h2>
            <p>
              Чтобы рассчитывать и выплачивать вознаграждение по партнёрской программе, вести бухгалтерский и налоговый учёт, обмениваться актами и
              чеками.
            </p>
            <h2>Что Оператор может делать с данными</h2>
            <p>
              Сбор, запись, систематизация, накопление, хранение, уточнение, извлечение, использование, передача (предоставление), блокирование,
              удаление, уничтожение — с использованием средств автоматизации и без них. Данные хранятся на серверах в России.
            </p>
            <h2>Кому данные могут быть переданы</h2>
            <p>Банку — для перевода вознаграждения; государственным органам — в случаях, установленных законом. Трансграничная передача не ведётся.</p>
            <h2>Срок и отзыв</h2>
            <p>
              Согласие действует, пока я участвую в партнёрской программе, и далее в течение срока хранения первичных учётных документов (5 лет). Я
              могу отозвать согласие в любой момент: удалить реквизиты в кабинете партнёра или написать {pdContact()}. После отзыва выплаты
              невозможны, пока я не укажу реквизиты снова.
            </p>
            <p className="muted" style={{ marginTop: 32 }}>
              Условия программы — в <Link href="/legal/partner-offer">оферте партнёрской программы</Link>. Как Оператор хранит и защищает данные —
              в <Link href="/legal/personal-data">Политике обработки персональных данных</Link>.
            </p>
          </>
        )}
      </div>
    </section>
  );
}
