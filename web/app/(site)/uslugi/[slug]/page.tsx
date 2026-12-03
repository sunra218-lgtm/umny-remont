import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { site } from "@/data/site";
import { getLanding, landingPath, langAlternates, landings } from "@/data/seo";

import { LandingView } from "../../_ui/seo";

export const dynamicParams = false;

export function generateStaticParams() {
  return landings.filter((l) => l.lang === "ru").map((l) => ({ slug: l.slug }));
}

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }): Promise<Metadata> {
  const l = getLanding("ru", (await params).slug);
  if (!l) return {};
  const path = landingPath(l);
  return {
    title: `${l.title} — ${site.brand}`,
    description: l.description,
    keywords: l.keywords,
    alternates: { canonical: path, languages: langAlternates(l) },
    openGraph: { type: "website", locale: "ru_RU", url: path, title: l.title, description: l.description, siteName: site.brand },
  };
}

export default async function UslugaPage({ params }: { params: Promise<{ slug: string }> }) {
  const l = getLanding("ru", (await params).slug);
  if (!l) notFound();
  return <LandingView l={l} />;
}
