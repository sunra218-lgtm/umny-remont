"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { FormEvent, useCallback, useEffect, useState } from "react";

import { api, errorText } from "@/lib/api";
import { useRequireAuth } from "@/lib/auth";
import { formatDate, KIND_LABELS, parseRub, rub, WORK_TYPE_LABELS } from "@/lib/format";
import type { ContractorFull, ContractorKind, PortfolioWork } from "@/lib/types";

import { ErrorNote, Loading, Shell } from "../../components";
import { ContractorSummary, WorkTypes } from "../../market";
import { PriceListPanel } from "../../pricelist";

/** Профиль исполнителя: о себе, выполненные работы, фото, отзывы. Руководитель его редактирует. */
export default function ContractorPage() {
  const { id } = useParams<{ id: string }>();
  const { me, loading } = useRequireAuth();
  const [c, setC] = useState<ContractorFull | null>(null);
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setC(await api<ContractorFull>(`/contractors/${id}`));
    } catch (err) {
      setError(errorText(err));
    }
  }, [id]);
  useEffect(() => {
    if (me) void load();
  }, [me, load]);

  if (loading || !me) return <Shell><Loading /></Shell>;
  return (
    <Shell>
      <p>
        <Link href="/contractors">← Все специалисты</Link>
      </p>
      <ErrorNote text={error} />
      {!c ? (
        error ? null : <Loading />
      ) : (
        <>
          <h1>{c.name}</h1>
          {c.name !== c.legal_name && <p className="muted">{c.legal_name}</p>}
          {!c.verified && <p className="error">Организация ещё не прошла проверку и не видна заказчикам.</p>}
          <section className="card">
            <ContractorSummary c={c} link={false} />
            {c.about && <p className="pre">{c.about}</p>}
            {c.can_edit && !editing && (
              <button type="button" className="secondary" onClick={() => setEditing(true)}>
                Изменить профиль
              </button>
            )}
            {editing && (
              <ProfileForm
                c={c}
                onSaved={(next) => {
                  setC(next);
                  setEditing(false);
                }}
                onCancel={() => setEditing(false)}
              />
            )}
          </section>
          {me.is_platform_admin && c.verified && <VipToggle c={c} onChanged={load} />}
          <PriceListPanel orgId={c.org_id} />
          <Works c={c} onChanged={setC} />
          <Portfolio c={c} onChanged={setC} />
          <section className="card">
            <h2>Отзывы заказчиков</h2>
            {c.review_list.length === 0 ? (
              <p className="muted">Отзывов пока нет. Их оставляют заказчики после завершения ремонта на платформе.</p>
            ) : (
              <ul className="list">
                {c.review_list.map((r, i) => (
                  <li key={i}>
                    <div>
                      <span className="stars">{"★".repeat(r.rating)}{"☆".repeat(5 - r.rating)}</span>{" "}
                      <span className="muted small">{formatDate(r.created_at)}</span>
                      {r.text && <p>{r.text}</p>}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </Shell>
  );
}

function ProfileForm({ c, onSaved, onCancel }: { c: ContractorFull; onSaved: (c: ContractorFull) => void; onCancel: () => void }) {
  const [kind, setKind] = useState(c.kind);
  const [name, setName] = useState(c.name);
  const [city, setCity] = useState(c.city ?? "");
  const [about, setAbout] = useState(c.about ?? "");
  const [types, setTypes] = useState(c.specializations);
  const [team, setTeam] = useState(c.team_size ? String(c.team_size) : "");
  const [since, setSince] = useState(c.since_year ? String(c.since_year) : "");
  const [priceM2, setPriceM2] = useState(c.price_m2_kop ? String(c.price_m2_kop / 100) : "");
  const [accepts, setAccepts] = useState(c.accepts_tasks);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const priceKop = priceM2.trim() ? parseRub(priceM2) : null;
    if (priceM2.trim() && (priceKop === null || priceKop < 10_000)) {
      setError("Цена за м² — сумма в рублях, от 100, например 9 500");
      return;
    }
    try {
      onSaved(
        await api<ContractorFull>(`/contractors/${c.org_id}/profile`, {
          method: "PUT",
          body: {
            kind,
            display_name: name,
            city: city || null,
            about: about || null,
            specializations: types,
            team_size: team ? Number(team) : null,
            since_year: since ? Number(since) : null,
            price_m2_kop: priceKop,
            accepts_tasks: accepts,
          },
        }),
      );
    } catch (err) {
      setError(errorText(err));
    }
  }

  return (
    <form onSubmit={submit} className="boxed">
      <label htmlFor="pf-kind">Кто вы</label>
      <select id="pf-kind" value={kind} onChange={(e) => setKind(e.target.value as ContractorKind)}>
        {(["company", "brigade", "master", "architect", "engineer", "specialist"] as const).map((k) => (
          <option key={k} value={k}>
            {KIND_LABELS[k]}
          </option>
        ))}
      </select>
      <p className="muted small">
        От этого зависит, какие заказы вы увидите: ремонт целиком, отдельные работы, архитектурные или инженерные проекты.
      </p>
      <label htmlFor="pf-name">Название для заказчиков</label>
      <input id="pf-name" value={name} maxLength={200} onChange={(e) => setName(e.target.value)} />
      <label htmlFor="pf-city">Город</label>
      <input id="pf-city" value={city} maxLength={100} onChange={(e) => setCity(e.target.value)} />
      <label htmlFor="pf-about">О себе</label>
      <textarea id="pf-about" rows={4} maxLength={4000} value={about} onChange={(e) => setAbout(e.target.value)} />
      <span className="field-title">Виды работ</span>
      <WorkTypes value={types} onChange={setTypes} />
      <div className="filters">
        <div>
          <label htmlFor="pf-team">Человек в команде</label>
          <input id="pf-team" inputMode="numeric" value={team} onChange={(e) => setTeam(e.target.value.replace(/\D/g, ""))} />
        </div>
        <div>
          <label htmlFor="pf-since">Работаете с года</label>
          <input id="pf-since" inputMode="numeric" maxLength={4} value={since} onChange={(e) => setSince(e.target.value.replace(/\D/g, ""))} />
        </div>
      </div>
      <label htmlFor="pf-price">Цена работ за м², от, ₽</label>
      <input id="pf-price" inputMode="decimal" value={priceM2} placeholder="9 500" onChange={(e) => setPriceM2(e.target.value)} />
      <p className="muted small">
        Ремонт под ключ без материалов. Заказчики видят её в каталоге. Точную цену объекта система считает по вашему прайсу работ.
      </p>
      <label className="check">
        <input type="checkbox" checked={accepts} onChange={(e) => setAccepts(e.target.checked)} />
        <span>Получать заказы с маркетплейса</span>
      </label>
      <ErrorNote text={error} />
      <div className="row">
        <button type="submit" className="primary" disabled={name.trim().length < 2}>
          Сохранить
        </button>
        <button type="button" className="link" onClick={onCancel}>
          Отмена
        </button>
      </div>
    </form>
  );
}

function Portfolio({ c, onChanged }: { c: ContractorFull; onChanged: (c: ContractorFull) => void }) {
  const [caption, setCaption] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function upload(file: File | undefined) {
    if (!file) return;
    setBusy(true);
    setError(null);
    const form = new FormData();
    form.append("photo", file);
    if (caption.trim()) form.append("caption", caption.trim());
    try {
      onChanged(await api<ContractorFull>(`/contractors/${c.org_id}/portfolio`, { form }));
      setCaption("");
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove(photoId: string) {
    try {
      onChanged(await api<ContractorFull>(`/contractors/${c.org_id}/portfolio/${photoId}`, { method: "DELETE" }));
    } catch (err) {
      setError(errorText(err));
    }
  }

  if (c.portfolio.length === 0 && !c.can_edit) return null;
  return (
    <section className="card">
      <h2>Фото</h2>
      {c.portfolio.length === 0 && <p className="muted">Общие фото команды и работ. Фото конкретного объекта добавляйте в «Выполненные работы».</p>}
      <ul className="portfolio">
        {c.portfolio.map((p) => (
          <li key={p.id}>
            <a href={p.url} target="_blank" rel="noreferrer">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={p.url} alt={p.caption ?? "Фото работы"} loading="lazy" />
            </a>
            {p.caption && <div className="small">{p.caption}</div>}
            {c.can_edit && (
              <button type="button" className="link small" onClick={() => void remove(p.id)}>
                Убрать
              </button>
            )}
          </li>
        ))}
      </ul>
      {c.can_edit && (
        <div className="boxed">
          <label htmlFor="pf-caption">Подпись к фото (необязательно)</label>
          <input id="pf-caption" value={caption} maxLength={200} onChange={(e) => setCaption(e.target.value)} placeholder="Например, санузел 4 м², 2025" />
          <label htmlFor="pf-photo">Фото</label>
          <input id="pf-photo" type="file" accept="image/jpeg,image/webp,image/png" disabled={busy} onChange={(e) => void upload(e.target.files?.[0])} />
          <ErrorNote text={error} />
        </div>
      )}
    </section>
  );
}

/** Администратор отмечает VIP-подрядчиков: только они берут объекты «Люкс». */
function VipToggle({ c, onChanged }: { c: ContractorFull; onChanged: () => Promise<void> }) {
  const [error, setError] = useState<string | null>(null);
  async function toggle() {
    setError(null);
    try {
      await api(`/contractors/${c.org_id}/vip`, { method: "PUT", body: { vip: !c.vip } });
      await onChanged();
    } catch (err) {
      setError(errorText(err));
    }
  }
  return (
    <section className="card">
      <h2>VIP-мастера</h2>
      <p className="muted small">
        {c.vip
          ? "Подрядчик в списке VIP: ему доступны объекты пакета «Люкс»."
          : "Объекты пакета «Люкс» берут только VIP-подрядчики с лучшими оценками и портфолио."}
      </p>
      <ErrorNote text={error} />
      <button type="button" className="secondary" onClick={() => void toggle()}>
        {c.vip ? "Убрать из VIP" : "Сделать VIP"}
      </button>
    </section>
  );
}

/** Выполненные работы: объект с фото, площадью, сроком и бюджетом. */
function Works({ c, onChanged }: { c: ContractorFull; onChanged: (c: ContractorFull) => void }) {
  const [adding, setAdding] = useState(false);
  if (c.works.length === 0 && !c.can_edit) return null;
  return (
    <section className="card">
      <h2>Выполненные работы</h2>
      {c.works.length === 0 && (
        <p className="muted">Добавьте работы с площадью, сроком и бюджетом: заказчики сравнивают по ним исполнителей.</p>
      )}
      <ul className="list">
        {c.works.map((w) => (
          <li key={w.id}>
            <WorkCard c={c} w={w} onChanged={onChanged} />
          </li>
        ))}
      </ul>
      {c.can_edit &&
        (adding ? (
          <WorkForm
            c={c}
            onSaved={(next) => {
              onChanged(next);
              setAdding(false);
            }}
            onCancel={() => setAdding(false)}
          />
        ) : (
          <button type="button" className="secondary" onClick={() => setAdding(true)}>
            Добавить работу
          </button>
        ))}
    </section>
  );
}

function WorkCard({ c, w, onChanged }: { c: ContractorFull; w: PortfolioWork; onChanged: (c: ContractorFull) => void }) {
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const facts = [
    w.area_m2 && `${w.area_m2} м²`,
    w.days && `${w.days} дн.`,
    w.budget_kop && rub(w.budget_kop),
    w.city,
    w.year && `${w.year} г.`,
  ].filter(Boolean);

  async function upload(file: File | undefined) {
    if (!file) return;
    setBusy(true);
    setError(null);
    const form = new FormData();
    form.append("photo", file);
    form.append("work_id", w.id);
    try {
      onChanged(await api<ContractorFull>(`/contractors/${c.org_id}/portfolio`, { form }));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove(path: string) {
    setError(null);
    try {
      onChanged(await api<ContractorFull>(path, { method: "DELETE" }));
    } catch (err) {
      setError(errorText(err));
    }
  }

  if (editing)
    return (
      <WorkForm
        c={c}
        initial={w}
        onSaved={(next) => {
          onChanged(next);
          setEditing(false);
        }}
        onCancel={() => setEditing(false)}
      />
    );
  return (
    <div className="grow">
      <b>{w.title}</b>
      {w.on_platform && <span className="badge">Сделано на платформе</span>}
      {facts.length > 0 && <div className="muted small">{facts.join(" · ")}</div>}
      {w.work_types.length > 0 && <div className="muted small">{w.work_types.map((t) => WORK_TYPE_LABELS[t] ?? t).join(", ")}</div>}
      {w.description && <p className="pre small">{w.description}</p>}
      {w.photos.length > 0 && (
        <ul className="portfolio">
          {w.photos.map((p) => (
            <li key={p.id}>
              <a href={p.url} target="_blank" rel="noreferrer">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={p.url} alt={p.caption ?? w.title} loading="lazy" />
              </a>
              {c.can_edit && (
                <button type="button" className="link small" onClick={() => void remove(`/contractors/${c.org_id}/portfolio/${p.id}`)}>
                  Убрать
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      <ErrorNote text={error} />
      {c.can_edit && (
        <div className="row">
          <label className="secondary file-btn">
            Добавить фото
            <input type="file" accept="image/jpeg,image/webp,image/png" className="sr-only" disabled={busy} onChange={(e) => void upload(e.target.files?.[0])} />
          </label>
          <button type="button" className="link" onClick={() => setEditing(true)}>
            Изменить
          </button>
          <button type="button" className="link" onClick={() => void remove(`/contractors/${c.org_id}/works/${w.id}`)}>
            Удалить
          </button>
        </div>
      )}
    </div>
  );
}

function WorkForm({
  c,
  initial,
  onSaved,
  onCancel,
}: {
  c: ContractorFull;
  initial?: PortfolioWork;
  onSaved: (c: ContractorFull) => void;
  onCancel: () => void;
}) {
  const [title, setTitle] = useState(initial?.title ?? "");
  const [description, setDescription] = useState(initial?.description ?? "");
  const [city, setCity] = useState(initial?.city ?? c.city ?? "");
  const [area, setArea] = useState(initial?.area_m2 ? String(initial.area_m2) : "");
  const [days, setDays] = useState(initial?.days ? String(initial.days) : "");
  const [budget, setBudget] = useState(initial?.budget_kop ? String(initial.budget_kop / 100) : "");
  const [year, setYear] = useState(initial?.year ? String(initial.year) : "");
  const [types, setTypes] = useState<string[]>(initial?.work_types ?? []);
  const [error, setError] = useState<string | null>(null);
  const fid = initial ? `wk-${initial.id}` : "wk-new";

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const budgetKop = budget.trim() ? parseRub(budget) : null;
    if (budget.trim() && budgetKop === null) {
      setError("Бюджет — сумма в рублях, например 450 000");
      return;
    }
    const body = {
      title,
      description: description || null,
      city: city || null,
      area_m2: area ? Number(area.replace(",", ".")) : null,
      days: days ? Number(days) : null,
      budget_kop: budgetKop,
      year: year ? Number(year) : null,
      work_types: types,
    };
    try {
      onSaved(
        initial
          ? await api<ContractorFull>(`/contractors/${c.org_id}/works/${initial.id}`, { method: "PUT", body })
          : await api<ContractorFull>(`/contractors/${c.org_id}/works`, { method: "POST", body }),
      );
    } catch (err) {
      setError(errorText(err));
    }
  }

  return (
    <form onSubmit={submit} className="boxed">
      <label htmlFor={`${fid}-title`}>Что сделали</label>
      <input id={`${fid}-title`} value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} placeholder="Например, двушка под ключ в ЖК «Сад»" />
      <div className="filters">
        <div>
          <label htmlFor={`${fid}-area`}>Площадь, м²</label>
          <input id={`${fid}-area`} inputMode="decimal" value={area} onChange={(e) => setArea(e.target.value.replace(/[^\d.,]/g, ""))} />
        </div>
        <div>
          <label htmlFor={`${fid}-days`}>Срок, дней</label>
          <input id={`${fid}-days`} inputMode="numeric" value={days} onChange={(e) => setDays(e.target.value.replace(/\D/g, ""))} />
        </div>
        <div>
          <label htmlFor={`${fid}-budget`}>Бюджет, ₽</label>
          <input id={`${fid}-budget`} inputMode="numeric" value={budget} onChange={(e) => setBudget(e.target.value)} />
        </div>
        <div>
          <label htmlFor={`${fid}-year`}>Год</label>
          <input id={`${fid}-year`} inputMode="numeric" maxLength={4} value={year} onChange={(e) => setYear(e.target.value.replace(/\D/g, ""))} />
        </div>
      </div>
      <label htmlFor={`${fid}-city`}>Город</label>
      <input id={`${fid}-city`} value={city} maxLength={100} onChange={(e) => setCity(e.target.value)} />
      <label htmlFor={`${fid}-desc`}>Подробнее (необязательно)</label>
      <textarea id={`${fid}-desc`} rows={3} maxLength={4000} value={description} onChange={(e) => setDescription(e.target.value)} />
      <span className="field-title">Виды работ</span>
      <WorkTypes value={types} onChange={setTypes} />
      <ErrorNote text={error} />
      <div className="row">
        <button type="submit" className="primary" disabled={title.trim().length < 3}>
          Сохранить
        </button>
        <button type="button" className="link" onClick={onCancel}>
          Отмена
        </button>
      </div>
    </form>
  );
}
