import type { Metadata } from "next";

import { site } from "@/data/site";

import { NadzorLanding } from "./landing";

export const metadata: Metadata = {
  title: `Надзор за ремонтом — ${site.brand}`,
  description:
    "Ремонт со своим подрядчиком под контролем эксперта: замер, приёмка этапов, проверка фото и смет, камеры. Подрядчику платите напрямую — только за принятые этапы.",
};

export default async function NadzorPage({ searchParams }: { searchParams: Promise<{ lang?: string }> }) {
  const lang = (await searchParams).lang === "en" ? "en" : "ru";
  return <NadzorLanding lang={lang} />;
}
