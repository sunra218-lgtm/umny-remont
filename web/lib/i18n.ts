"use client";

// Языки интерфейса. Платформа международная: новые разделы пишем сразу с переводами.
// Сейчас переведены модель «Надзор + CRM» и её страница на сайте; остальные экраны пока
// на русском и переводятся по мере работы (добавьте ключи в DICT и вызывайте t()).

import { useCallback, useEffect, useState } from "react";

export type Lang = "ru" | "en";
export const LANGS: { code: Lang; label: string }[] = [
  { code: "ru", label: "RU" },
  { code: "en", label: "EN" },
];

const DICT = {
  ru: {
    "model.title": "Как вести ремонт",
    "model.turnkey": "Под ключ с безопасной оплатой",
    "model.turnkey.text": "Деньги на этап лежат в банке и уходят бригаде только после вашей приёмки.",
    "model.nadzor": "Надзор + CRM",
    "model.nadzor.text": "Подрядчику платите напрямую сами. Мы берём фиксированную плату за надзор: эксперт, Мира, камеры, кабинет.",
    "model.switch": "Сменить модель",
    "model.locked": "Модель меняется только до утверждения сметы.",
    "tariff.start": "Старт",
    "tariff.standard": "Стандарт",
    "tariff.lux": "Люкс",
    "tariff.start.text": "Замер, приёмка скрытых работ и финальная приёмка.",
    "tariff.standard.text": "Замер, приёмка каждого этапа по техкарте, камера на объекте.",
    "tariff.lux.text": "Выезд раз в 1–1,5 недели, тепловизор и влагомер, две камеры, исполнительная документация.",
    "tariff.per_m2": "{price} за м²",
    "tariff.min": "не меньше {price}",
    "tariff.visits": "Выездов эксперта: {n}",
    "tariff.cameras": "Камер: {n}",
    "tariff.vat": "Цены с НДС {vat}%",
    "billing.label": "Как платить",
    "billing.once": "Оплатить сразу",
    "sv.plan": "Тариф",
    "sv.price": "Стоимость",
    "sv.visits_label": "Выезды эксперта",
    "sv.cameras_label": "Камеры",
    "billing.monthly": "Помесячно, {months} платежа (+{pct}%)",
    "sv.title": "Надзор за ремонтом",
    "sv.lead": "Подрядчику за работы вы платите напрямую, по вашему договору с ним. Платформа деньги за работы не принимает и не передаёт. Мы следим, чтобы платить было за что.",
    "sv.includes": "Что входит: эксперт делает замер и принимает этапы, Мира проверяет фотоотчёты и сметы, камеры на объекте, кабинет с сигналом «этап не принят — не платите».",
    "sv.area": "Площадь, м²",
    "sv.total": "Итого: {total}",
    "sv.monthly_total": "{n} × {each} = {total}",
    "sv.offer": "Я принимаю условия оферты на надзор и понимаю, что расчёты за работы идут напрямую между мной и подрядчиком.",
    "sv.offer.link": "Текст оферты",
    "sv.choose": "Выбрать тариф",
    "sv.pay": "Оплатить {amount}",
    "sv.paid_full": "Надзор оплачен полностью.",
    "sv.paid_part": "Оплачено {paid} из {total}.",
    "sv.visits": "использовано {used} из {total}",
    "sv.change": "Сменить тариф",
    "sv.status.new": "Ждёт оплаты",
    "sv.status.active": "Действует",
    "sv.status.paid": "Оплачен",
    "sig.title": "Можно ли платить подрядчику",
    "sig.pay": "Принят — можно платить",
    "sig.paid": "Оплачен вами",
    "sig.wait": "Не принят — не платите",
    "sig.idle": "Не начат",
    "sig.empty": "Этапы появятся вместе с полной сметой.",
    "stage.direct.title": "Оплата этапа",
    "stage.direct.lead": "Вы платите подрядчику напрямую. Платформа подскажет, когда этап можно оплачивать.",
    "stage.direct.open": "Открыть этап",
    "stage.direct.open.text": "Откройте этап, когда договоритесь с подрядчиком о начале работ.",
    "stage.direct.mark": "Я оплатил подрядчику",
    "stage.direct.pay": "Этап принят экспертом и вами — можно оплатить его подрядчику.",
    "stage.direct.wait": "Этап ещё не принят — не платите подрядчику за него.",
    "stage.direct.done": "Вы отметили, что оплатили этап подрядчику.",
    "crm.title": "CRM для подрядчика",
    "crm.lead": "Объекты, сметы, техкарты, команда, план дня и фотоотчёты в одном кабинете. В модели «Надзор» вы получаете оплату от заказчика напрямую.",
    "crm.crew": "Бригада",
    "crm.company": "Компания",
    "crm.pro": "Про",
    "crm.crew.text": "До 3 объектов одновременно, 1 руководитель и прорабы.",
    "crm.company.text": "До 10 объектов, сметчики, техкарты и шаблоны смет.",
    "crm.pro.text": "Без ограничений по объектам, приоритетные заказы и поддержка.",
    "crm.per_month": "{price} в месяц",
    "crm.offer": "Я принимаю условия оферты на подписку CRM.",
    "crm.choose": "Подключить",
    "crm.change": "Перейти на этот тариф",
    "crm.current": "Ваш тариф",
    "crm.trial": "Пробный период до {date}",
    "crm.active": "Оплачено до {date}",
    "crm.expired": "Подписка закончилась",
    "crm.pay": "Оплатить месяц — {amount}",
    "crm.nadzor_objects": "Объектов в модели «Надзор»: {n}",
    "pay.title": "Оплата услуги платформы",
    "pay.test": "Тестовый режим: банк ещё не подключён, деньги не списываются.",
    "pay.do": "Оплатить {amount}",
    "pay.cancel": "Отменить оплату",
    "pay.wait": "Ждём подтверждение от банка, обычно это несколько секунд.",
    "pay.fail": "Банк сообщил, что оплата не прошла. Можно вернуться и оплатить ещё раз.",
    "pay.status.pending": "Ждёт оплаты",
    "pay.status.paid": "Оплачено",
    "pay.status.failed": "Не оплачено",
    "pay.status.refunded": "Возвращено",
    "pay.back": "Вернуться",
    "common.history": "Платежи",
  },
  en: {
    "model.title": "How to run the renovation",
    "model.turnkey": "Turnkey with safe payment",
    "model.turnkey.text": "Money for each stage is held by the bank and released to the crew only after you accept the work.",
    "model.nadzor": "Supervision + CRM",
    "model.nadzor.text": "You pay the contractor directly. We charge a fixed fee for supervision: expert, Mira AI, cameras, dashboard.",
    "model.switch": "Change model",
    "model.locked": "The model can be changed only before the estimate is approved.",
    "tariff.start": "Start",
    "tariff.standard": "Standard",
    "tariff.lux": "Lux",
    "tariff.start.text": "Measurement, hidden-works inspection and final acceptance.",
    "tariff.standard.text": "Measurement, acceptance of every stage by tech card, a camera on site.",
    "tariff.lux.text": "A visit every 1–1.5 weeks, thermal imager and moisture meter, two cameras, as-built documentation.",
    "tariff.per_m2": "{price} per m²",
    "tariff.min": "minimum {price}",
    "tariff.visits": "Expert visits: {n}",
    "tariff.cameras": "Cameras: {n}",
    "tariff.vat": "Prices include VAT {vat}%",
    "billing.label": "Payment",
    "billing.once": "Pay in full",
    "sv.plan": "Plan",
    "sv.price": "Price",
    "sv.visits_label": "Expert visits",
    "sv.cameras_label": "Cameras",
    "billing.monthly": "Monthly, {months} payments (+{pct}%)",
    "sv.title": "Renovation supervision",
    "sv.lead": "You pay the contractor for the works directly, under your own contract with them. The platform does not receive or transfer money for the works. We make sure you only pay for work that is done right.",
    "sv.includes": "Included: an expert measures the site and accepts stages, Mira AI reviews photo reports and estimates, cameras on site, a dashboard that says “stage not accepted — don't pay”.",
    "sv.area": "Area, m²",
    "sv.total": "Total: {total}",
    "sv.monthly_total": "{n} × {each} = {total}",
    "sv.offer": "I accept the supervision offer and understand that payments for the works go directly between me and the contractor.",
    "sv.offer.link": "Read the offer",
    "sv.choose": "Choose plan",
    "sv.pay": "Pay {amount}",
    "sv.paid_full": "Supervision is paid in full.",
    "sv.paid_part": "Paid {paid} of {total}.",
    "sv.visits": "{used} of {total} used",
    "sv.change": "Change plan",
    "sv.status.new": "Awaiting payment",
    "sv.status.active": "Active",
    "sv.status.paid": "Paid",
    "sig.title": "Can I pay the contractor?",
    "sig.pay": "Accepted — OK to pay",
    "sig.paid": "Paid by you",
    "sig.wait": "Not accepted — don't pay",
    "sig.idle": "Not started",
    "sig.empty": "Stages will appear with the full estimate.",
    "stage.direct.title": "Stage payment",
    "stage.direct.lead": "You pay the contractor directly. The platform tells you when a stage is OK to pay.",
    "stage.direct.open": "Open stage",
    "stage.direct.open.text": "Open the stage once you agree with the contractor to start the works.",
    "stage.direct.mark": "I have paid the contractor",
    "stage.direct.pay": "The stage is accepted by the expert and you — you can pay the contractor.",
    "stage.direct.wait": "The stage is not accepted yet — don't pay the contractor for it.",
    "stage.direct.done": "You marked this stage as paid to the contractor.",
    "crm.title": "Contractor CRM",
    "crm.lead": "Projects, estimates, tech cards, team, daily plan and photo reports in one place. In the Supervision model the client pays you directly.",
    "crm.crew": "Crew",
    "crm.company": "Company",
    "crm.pro": "Pro",
    "crm.crew.text": "Up to 3 active projects, one owner and foremen.",
    "crm.company.text": "Up to 10 projects, estimators, tech cards and estimate templates.",
    "crm.pro.text": "Unlimited projects, priority leads and support.",
    "crm.per_month": "{price} per month",
    "crm.offer": "I accept the CRM subscription offer.",
    "crm.choose": "Subscribe",
    "crm.change": "Switch to this plan",
    "crm.current": "Your plan",
    "crm.trial": "Free trial until {date}",
    "crm.active": "Paid until {date}",
    "crm.expired": "Subscription has ended",
    "crm.pay": "Pay for a month — {amount}",
    "crm.nadzor_objects": "Projects in the Supervision model: {n}",
    "pay.title": "Platform service payment",
    "pay.test": "Test mode: the bank is not connected yet, no money is charged.",
    "pay.do": "Pay {amount}",
    "pay.cancel": "Cancel payment",
    "pay.wait": "Waiting for the bank to confirm, usually a few seconds.",
    "pay.fail": "The bank reported that the payment failed. You can go back and pay again.",
    "pay.status.pending": "Awaiting payment",
    "pay.status.paid": "Paid",
    "pay.status.failed": "Not paid",
    "pay.status.refunded": "Refunded",
    "pay.back": "Go back",
    "common.history": "Payments",
  },
} as const;

export type Key = keyof (typeof DICT)["ru"];

export function t(lang: Lang, key: Key, vars: Record<string, string | number> = {}): string {
  const raw: string = DICT[lang][key] ?? DICT.ru[key] ?? key;
  return raw.replace(/\{(\w+)\}/g, (_, name: string) => String(vars[name] ?? `{${name}}`));
}

function detect(): Lang {
  try {
    const saved = localStorage.getItem("lang");
    if (saved === "ru" || saved === "en") return saved;
  } catch {
    // нет доступа к хранилищу — берём язык браузера
  }
  if (typeof navigator !== "undefined" && !navigator.language.toLowerCase().startsWith("ru")) return "en";
  return "ru";
}

/** Язык интерфейса: выбор человека (запоминается в браузере) или язык браузера. */
export function useLang(initial?: Lang): [Lang, (l: Lang) => void] {
  const [lang, setLangState] = useState<Lang>(initial ?? "ru");
  useEffect(() => {
    if (!initial) setLangState(detect());
    const onChange = () => setLangState(detect());
    window.addEventListener("langchange", onChange);
    return () => window.removeEventListener("langchange", onChange);
  }, [initial]);
  const setLang = useCallback((l: Lang) => {
    try {
      localStorage.setItem("lang", l);
    } catch {
      // не запомнится — ничего страшного
    }
    setLangState(l);
    window.dispatchEvent(new Event("langchange"));
  }, []);
  return [lang, setLang];
}

const LOCALE: Record<Lang, string> = { ru: "ru-RU", en: "en-US" };

/** Сумма в минимальных единицах валюты (копейки, тиыны, филсы) → «102 000 ₽», «AED 7,200». */
export function money(minor: number, currency: string, lang: Lang): string {
  const major = minor / 100;
  return new Intl.NumberFormat(LOCALE[lang], {
    style: "currency",
    currency,
    minimumFractionDigits: Number.isInteger(major) ? 0 : 2,
    maximumFractionDigits: 2,
  }).format(major);
}

export function majorMoney(major: number | string, currency: string, lang: Lang): string {
  return money(Math.round(Number(major) * 100), currency, lang);
}

export function date(iso: string, lang: Lang): string {
  return new Date(iso).toLocaleDateString(LOCALE[lang], { day: "numeric", month: "long", year: "numeric" });
}
