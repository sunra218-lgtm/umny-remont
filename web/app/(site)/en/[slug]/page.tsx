import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { site } from "@/data/site";
import { getLanding, landingPath, langAlternates, landings } from "@/data/seo";

import { LandingView } from "../../_ui/seo";

export const dynamicParams = false;

export function generateStaticParams() {
  return landings.filter((l) => l.lang === "en").map((l) => ({ slug: l.slug }));
}

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }): Promise<Metadata> {
  const l = getLanding("en", (await params).slug);
  if (!l) return {};
  const path = landingPath(l);
  return {
    title: `${l.title} — Moonra`,
    description: l.description,
    keywords: l.keywords,
    alternates: { canonical: path, languages: langAlternates(l) },
    openGraph: { type: "website", locale: "en_US", url: path, title: l.title, description: l.description, siteName: `Moonra · ${site.brand}` },
  };
}

export default async function EnServicePage({ params }: { params: Promise<{ slug: string }> }) {
  const l = getLanding("en", (await params).slug);
  if (!l) notFound();
  return <LandingView l={l} />;
}
