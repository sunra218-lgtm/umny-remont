"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { api, errorText } from "@/lib/api";
import { useRequireAuth } from "@/lib/auth";
import { rub } from "@/lib/format";

import { ErrorNote, Loading, Shell } from "../../components";
import type { DesignInfo } from "../../design";
import type { Designer } from "../../soul";

/** Профиль дизайнера интерьера для заказчиков: стили, цена за м², портфолио. */
export default function DesignerProfilePage() {
  const { id } = useParams<{ id: string }>();
  const { me, loading } = useRequireAuth();
  const [d, setD] = useState<Designer | null>(null);
  const [styles, setStyles] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!me) return;
    api<Designer>(`/designers/${id}`)
      .then(setD)
      .catch((err) => setError(errorText(err)));
    api<DesignInfo>("/design/info")
      .then((info) => setStyles(Object.fromEntries(info.styles.map((s) => [s.key, s.title]))))
      .catch(() => undefined);
  }, [me, id]);

  if (loading || !me) return <Shell><Loading /></Shell>;
  return (
    <Shell>
      <p>
        <Link href="/contractors?category=designer">← Все специалисты</Link>
      </p>
      <ErrorNote text={error} />
      {!d ? (
        error ? null : <Loading />
      ) : (
        <>
          <h1>{d.display_name}</h1>
          <section className="card">
            <div className="muted">
              Дизайнер интерьера{d.city && ` · ${d.city}`}
              {d.since_year && ` · с ${d.since_year} г.`}
            </div>
            {d.price_m2_kop && <p>Ориентир цены: от {rub(d.price_m2_kop)} за м²</p>}
            {d.styles.length > 0 && <p className="small">Стили: {d.styles.map((s) => styles[s] ?? s).join(", ")}</p>}
            <p className="small">Утверждённых проектов на платформе: {d.projects_done}</p>
            {!d.accepts_projects && <p className="muted">Сейчас не берёт новые проекты.</p>}
            {d.about && <p className="pre">{d.about}</p>}
            <p className="muted small">
              Чтобы работать с дизайнером, разместите на странице объекта заказ «Дизайн-проект» или пригласите его в разделе
              «Ремонт с душой» дизайн-проекта.
            </p>
          </section>
          {d.photos.length > 0 && (
            <section className="card">
              <h2>Портфолио</h2>
              <ul className="portfolio">
                {d.photos.map((p) => (
                  <li key={p.id}>
                    <a href={p.url} target="_blank" rel="noreferrer">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img src={p.url} alt={p.caption ?? "Фото работы"} loading="lazy" />
                    </a>
                    {p.caption && <div className="small">{p.caption}</div>}
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}
    </Shell>
  );
}
