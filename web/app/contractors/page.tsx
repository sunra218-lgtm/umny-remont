"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { api, errorText } from "@/lib/api";
import { useRequireAuth } from "@/lib/auth";
import { CATALOG_LABELS, KIND_LABELS, rub, WORK_TYPE_LABELS } from "@/lib/format";
import type { SpecialistCard } from "@/lib/types";

import { ErrorNote, Loading, Shell } from "../components";
import { Rating } from "../market";

/** Общий каталог исполнителей: компании, бригады, мастера, дизайнеры, архитекторы, инженеры, смежные. */
export default function SpecialistsPage() {
  const { me, loading } = useRequireAuth();
  const [items, setItems] = useState<SpecialistCard[] | null>(null);
  const [category, setCategory] = useState("");
  const [work, setWork] = useState("");
  const [q, setQ] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const c = new URLSearchParams(window.location.search).get("category");
    if (c && c in CATALOG_LABELS) setCategory(c);
  }, []);

  useEffect(() => {
    if (!me) return;
    const params = new URLSearchParams();
    if (category) params.set("category", category);
    if (work && category !== "designer") params.set("work_type", work);
    if (q.trim().length >= 2) params.set("q", q.trim());
    const t = window.setTimeout(() => {
      api<SpecialistCard[]>(`/market/specialists?${params}`)
        .then(setItems)
        .catch((err) => setError(errorText(err)));
    }, 250);
    return () => window.clearTimeout(t);
  }, [me, category, work, q]);

  if (loading || !me) return <Shell><Loading /></Shell>;
  return (
    <Shell>
      <h1>Специалисты</h1>
      <p className="muted">
        Все исполнители прошли проверку платформы. За ремонт деньги получают только после приёмки этапа, оценки ставят
        заказчики. Если исполнитель подвёл, его можно заменить: выбор есть всегда.
      </p>
      <div className="chips" role="group" aria-label="Кто нужен">
        <button type="button" className="chip" aria-pressed={category === ""} onClick={() => setCategory("")}>
          Все
        </button>
        {Object.entries(CATALOG_LABELS).map(([k, label]) => (
          <button key={k} type="button" className="chip" aria-pressed={category === k} onClick={() => setCategory(k)}>
            {label}
          </button>
        ))}
      </div>
      <div className="filters">
        <div>
          <label htmlFor="ct-q">Поиск</label>
          <input id="ct-q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Название или город" />
        </div>
        {category !== "designer" && (
          <div>
            <label htmlFor="ct-work">Виды работ</label>
            <select id="ct-work" value={work} onChange={(e) => setWork(e.target.value)}>
              <option value="">Любые</option>
              {Object.entries(WORK_TYPE_LABELS).map(([k, v]) => (
                <option key={k} value={k}>{v}</option>
              ))}
            </select>
          </div>
        )}
      </div>
      <ErrorNote text={error} />
      {items === null ? (
        error ? null : <Loading />
      ) : items.length === 0 ? (
        <section className="card empty">
          <p>Под эти условия исполнителей нет. Попробуйте убрать фильтр.</p>
        </section>
      ) : (
        <ul className="cards">
          {items.map((c) => (
            <li key={`${c.category}-${c.id}`} className="card">
              <SpecialistRow c={c} />
            </li>
          ))}
        </ul>
      )}
    </Shell>
  );
}

function SpecialistRow({ c }: { c: SpecialistCard }) {
  const href = c.category === "designer" ? `/designers/${c.id}` : `/contractors/${c.id}`;
  return (
    <div className="contractor">
      {c.cover_url && (
        // eslint-disable-next-line @next/next/no-img-element
        <img className="contractor-cover" src={c.cover_url} alt="" loading="lazy" />
      )}
      <div className="grow">
        <Link href={href}>
          <b>{c.name}</b>
        </Link>
        {c.vip && <span className="badge lux-badge">VIP</span>}
        <div className="muted small">
          {KIND_LABELS[c.category] ?? c.category}
          {c.city && ` · ${c.city}`}
          {c.since_year && ` · с ${c.since_year} г.`}
          {c.price_m2_kop && ` · от ${rub(c.price_m2_kop)} за м²`}
        </div>
        {c.category !== "designer" && <Rating value={c.rating} count={c.reviews} />}
        <div className="muted small">
          {c.category === "designer" ? `Утверждённых проектов: ${c.done}` : `Завершено на платформе: ${c.done}`}
          {c.works_count > 0 && ` · ${c.category === "designer" ? "фото работ" : "работ в портфолио"}: ${c.works_count}`}
          {!c.accepts && " · сейчас не берёт заказы"}
        </div>
        {c.tags.length > 0 && <div className="muted small">{c.tags.join(", ")}</div>}
      </div>
    </div>
  );
}
