import type { Metadata } from "next";

import { site } from "@/data/site";

import { ServisLanding } from "./landing";

export const metadata: Metadata = {
  title: `Сервис и тарифы: ремонт без взаиморасчётов — ${site.brand}`,
  description:
    "Платите строителю напрямую, мы не держим ваши деньги. Дизайн-проект, смета по ценам вашей бригады, материалы с артикулами, отчёты и акты, приёмщик по желанию — по фиксированным тарифам.",
  alternates: {
    canonical: "/servis",
    languages: { ru: "/servis", en: "/servis?lang=en" },
  },
};

export default async function ServisPage({ searchParams }: { searchParams: Promise<{ lang?: string }> }) {
  const lang = (await searchParams).lang === "en" ? "en" : "ru";
  return <ServisLanding lang={lang} />;
}
