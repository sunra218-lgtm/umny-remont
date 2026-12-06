import { calculate, range } from "@/data/site";

/**
 * Ориентир бюджета для вопроса гостя сайта («сколько стоит ремонт 60 м²?»).
 * Окно «Вопрос по ремонту» заменила Мира-помощник (app/mira-helper.tsx): она есть на всех
 * страницах, а на вопрос о цене гостю отвечает этим расчётом по калькулятору сайта.
 */
export function priceAnswer(text: string): string {
  const m = text.match(/(\d{2,3})\s*(м|кв)/i) ?? text.match(/(\d{2,3})/);
  const area = Math.min(250, Math.max(25, m ? Number(m[1]) : 60));
  const r = calculate({ area, tier: "comfort", object: "new", options: ["design"] });
  return `Для ${area} м² в новостройке, уровень «Комфорт» с дизайн-проектом: ориентир ${range(r.low, r.high)}, срок около ${r.days} дней. Точнее — в калькуляторе на главной странице, а смету инженер даст после замера.`;
}

export const isPriceQuestion = (text: string) => /стои|цен|сколько|бюджет|₽|руб/i.test(text) && !/выезд|замер|приёмщ|тариф|партн/i.test(text);
