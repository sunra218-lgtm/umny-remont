import type { Metadata } from "next";

import { site } from "@/data/site";

import { Deck } from "./deck";

const title = `${site.brand} — презентация для заказчика`;
const description = `${site.slogan}: дизайн, материалы, прораб, помощник и безопасность. Ремонт под ключ с оплатой только за принятые работы. ${site.region}.`;

export const metadata: Metadata = {
  title,
  description,
  openGraph: { title, description, url: `https://${site.domain}/presentation`, type: "website", locale: "ru_RU" },
  alternates: { canonical: `https://${site.domain}/presentation` },
};

export default function PresentationPage() {
  return <Deck />;
}
