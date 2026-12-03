import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { site } from "@/data/site";
import { articlePath, articles, getArticle } from "@/data/seo";

import { ArticleView } from "../../_ui/seo";

export const dynamicParams = false;

export function generateStaticParams() {
  return articles.map((a) => ({ slug: a.slug }));
}

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }): Promise<Metadata> {
  const a = getArticle((await params).slug);
  if (!a) return {};
  const path = articlePath(a);
  return {
    title: `${a.title} — ${site.brand}`,
    description: a.description,
    keywords: a.keywords,
    alternates: { canonical: path },
    openGraph: {
      type: "article",
      locale: "ru_RU",
      url: path,
      title: a.title,
      description: a.description,
      siteName: site.brand,
      publishedTime: a.date,
      modifiedTime: a.updated ?? a.date,
    },
  };
}

export default async function ArticlePage({ params }: { params: Promise<{ slug: string }> }) {
  const a = getArticle((await params).slug);
  if (!a) notFound();
  return <ArticleView a={a} />;
}
