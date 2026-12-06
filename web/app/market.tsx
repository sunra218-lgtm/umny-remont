"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";

import { api, errorText } from "@/lib/api";
import {
  formatDate,
  formatPhone,
  KIND_LABELS,
  ORDER_CATEGORY_HINTS,
  ORDER_CATEGORY_LABELS,
  parseRub,
  rub,
  WORK_TYPE_LABELS,
} from "@/lib/format";
import type {
  ContractorCard,
  ContractorChange,
  ContractorReview,
  MarketBid,
  MarketTask,
  OrderCategory,
  RepairObject,
} from "@/lib/types";

import { ErrorNote } from "./components";

export { KIND_LABELS };

export function Rating({ value, count }: { value: number | null; count: number }) {
  if (value === null) return <span className="muted small">Пока без оценок</span>;
  return (
    <span className="small" aria-label={`Оценка ${value} из 5`}>
      <span className="stars">{"★".repeat(Math.round(value))}{"☆".repeat(5 - Math.round(value))}</span> {value.toFixed(1)} · {count}{" "}
      {count === 1 ? "отзыв" : count < 5 ? "отзыва" : "отзывов"}
    </span>
  );
}

export function ContractorSummary({ c, link = true }: { c: ContractorCard; link?: boolean }) {
  return (
    <div className="contractor">
      {c.cover_url && (
        // eslint-disable-next-line @next/next/no-img-element
        <img className="contractor-cover" src={c.cover_url} alt="" loading="lazy" />
      )}
      <div className="grow">
        {link ? <Link href={`/contractors/${c.org_id}`}><b>{c.name}</b></Link> : <b>{c.name}</b>}
        {c.vip && <span className="badge lux-badge">VIP</span>}
        <div className="muted small">
          {KIND_LABELS[c.kind] ?? c.kind}
          {c.city && ` · ${c.city}`}
          {c.since_year && ` · с ${c.since_year} г.`}
          {c.team_size && ` · ${c.team_size} чел.`}
          {c.price_m2_kop ? ` · работы от ${rub(c.price_m2_kop)} за м²` : ""}
        </div>
        <Rating value={c.rating} count={c.reviews} />
        <div className="muted small">
          На платформе: завершено {c.objects_done}, в работе {c.objects_in_work}
          {c.works_count ? ` · работ в портфолио: ${c.works_count}` : ""}
        </div>
        {c.specializations.length > 0 && (
          <div className="muted small">{c.specializations.map((s) => WORK_TYPE_LABELS[s] ?? s).join(", ")}</div>
        )}
      </div>
    </div>
  );
}

function WorkTypes({ value, onChange }: { value: string[]; onChange: (v: string[]) => void }) {
  return (
    <div className="chips" role="group" aria-label="Виды работ">
      {Object.entries(WORK_TYPE_LABELS).map(([k, label]) => (
        <button
          key={k}
          type="button"
          className="chip"
          aria-pressed={value.includes(k)}
          onClick={() => onChange(value.includes(k) ? value.filter((x) => x !== k) : [...value, k])}
        >
          {label}
        </button>
      ))}
    </div>
  );
}

export { WorkTypes };

const OPEN = ["draft", "survey", "estimating", "contracting"];

/** Карточка объекта: подрядчик (подбор, отклики, замена), заказы специалистам, оценки. */
export function ObjectMarket({ obj, onChanged }: { obj: RepairObject; onChanged: () => Promise<void> }) {
  const owner = obj.access.is_customer || obj.access.is_admin;
  const [orders, setOrders] = useState<MarketTask[] | undefined>(undefined);
  const [changes, setChanges] = useState<ContractorChange[]>([]);
  const [error, setError] = useState<string | null>(null);
  const mode = obj.match_mode ?? "platform";
  // Бригада, по прайсу которой заказчик считал дизайн-проект: подсказка ему и администратору.
  const [designPick, setDesignPick] = useState<{ id: string; name: string } | null>(null);
  useEffect(() => {
    if (obj.contractor_org_id || !owner) return;
    void api<{ pricing_org_id: string | null; pricing_org_name: string | null } | null>(`/objects/${obj.id}/design`).then(
      (p) => setDesignPick(p?.pricing_org_id && p.pricing_org_name ? { id: p.pricing_org_id, name: p.pricing_org_name } : null),
      () => setDesignPick(null),
    );
  }, [obj.id, obj.contractor_org_id, owner]);

  async function assign(orgId: string) {
    setError(null);
    try {
      await api(`/objects/${obj.id}/contractor`, { method: "PUT", body: { contractor_org_id: orgId } });
      await onChanged();
    } catch (err) {
      setError(errorText(err));
    }
  }

  const load = useCallback(async () => {
    try {
      setOrders(await api<MarketTask[]>(`/objects/${obj.id}/market-orders`));
      if (owner) setChanges(await api<ContractorChange[]>(`/objects/${obj.id}/contractor-changes`));
    } catch (err) {
      setError(errorText(err));
    }
  }, [obj.id, owner]);
  useEffect(() => void load(), [load, obj.contractor_org_id]);

  async function setMode(m: "platform" | "market") {
    setError(null);
    try {
      await api(`/objects/${obj.id}/match-mode`, { method: "PUT", body: { mode: m } });
      await onChanged();
      await load();
    } catch (err) {
      setError(errorText(err));
    }
  }

  async function refresh() {
    await onChanged();
    await load();
  }

  if (orders === undefined) return null;
  const task = orders.find((t) => t.category === "repair") ?? null;
  const replacing = obj.status === "active" && !obj.contractor_org_id;
  const choosing = owner && !obj.contractor_org_id && (OPEN.includes(obj.status) || replacing);
  const canReplace = owner && !!obj.contractor_org_id && [...OPEN, "active"].includes(obj.status);
  const showReview = obj.access.is_customer && obj.status === "completed" && obj.contractor_org_id;
  const side = orders.filter((t) => t.category !== "repair");
  const canOrder = owner && !["completed", "cancelled"].includes(obj.status);
  const open = changes.find((c) => !c.replaced_at);

  return (
    <>
      <section className="card" id="market">
        <h2>Подрядчик</h2>
        <ErrorNote text={error} />
        {replacing && open && (
          <p className="boxed">
            Идёт замена подрядчика. Принятые этапы остались за «{open.old_name}».
            {open.stages_reset.length > 0 && ` Вернулись в работу: ${open.stages_reset.map((s) => s.title).join(", ")}.`}{" "}
            Деньги по ним в резерве банка и будут выплачены новому подрядчику после приёмки.
          </p>
        )}
        {choosing && (
          <div className="mode-pick" role="radiogroup" aria-label="Как найти подрядчика">
            <button type="button" role="radio" aria-checked={mode === "platform"} className="mode" onClick={() => void setMode("platform")}>
              <b>Подберёт платформа</b>
              <span className="muted small">Мы предложим проверенного подрядчика под ваш ремонт.</span>
            </button>
            <button type="button" role="radio" aria-checked={mode === "market"} className="mode" onClick={() => void setMode("market")}>
              <b>Выберу сам</b>
              <span className="muted small">
                Опубликуйте заявку: проверенные компании, бригады и мастера пришлют цену и сроки. <Link href="/contractors">Каталог</Link>
              </span>
            </button>
          </div>
        )}
        {obj.contractor_org_id && obj.contractor_name && (
          <p>
            <Link href={`/contractors/${obj.contractor_org_id}`}>{obj.contractor_name}</Link>
            <span className="muted small"> · проверенный подрядчик платформы</span>
          </p>
        )}
        {choosing && mode === "platform" && designPick && obj.access.is_customer && (
          <p>
            В дизайн-проекте вы считали цену по бригаде «{designPick.name}». Администратор учтёт ваш выбор и назначит
            подрядчика после замера.
          </p>
        )}
        {choosing && mode === "platform" && designPick && obj.access.is_admin && (
          <p className="boxed">
            Заказчик выбрал в дизайн-проекте: <b>{designPick.name}</b>{" "}
            <button type="button" className="secondary small" onClick={() => void assign(designPick.id)}>
              Назначить подрядчиком
            </button>
          </p>
        )}
        {choosing && mode === "platform" && !designPick && <p className="muted">Администратор платформы назначит подрядчика и сообщит вам.</p>}
        {mode === "market" && choosing && (!task || task.status !== "open") && (
          <TaskForm objectId={obj.id} area={obj.area_m2} initial={task?.status === "closed" ? task : null} category="repair" onSaved={() => void load()} />
        )}
        {task && task.status === "open" && owner && <OpenTask task={task} onChanged={refresh} />}
        {task && task.status === "awarded" && obj.contractor_org_id && (
          <p>Подрядчик выбран по заявке «{task.title}»{task.executor_name && `: ${task.executor_name}`}.</p>
        )}
        {!choosing && !task && !canReplace && !showReview && changes.length === 0 && (
          <p className="muted">Подрядчика назначает платформа.</p>
        )}
        {canReplace && <ReplaceForm objectId={obj.id} onDone={refresh} />}
        {showReview && <ReviewForm objectId={obj.id} />}
        {obj.access.is_customer &&
          changes.map((c) => <ReviewForm key={c.id} objectId={obj.id} orgId={c.old_org_id} name={c.old_name} />)}
      </section>
      {(side.length > 0 || canOrder) && (
        <section className="card" id="orders">
          <h2>Заказы специалистам</h2>
          <p className="muted small">
            Дизайн-проект, архитектура, инженерия или отдельные работы: опубликуйте заказ, и специалисты пришлют цену и срок.
            Выбирать всегда вам, а исполнителя можно поменять.
          </p>
          {side.map((t) => (
            <SideOrder key={t.id} task={t} owner={owner} isCustomer={obj.access.is_customer} objectId={obj.id} onChanged={refresh} />
          ))}
          {canOrder && <NewOrder objectId={obj.id} area={obj.area_m2} taken={side.filter((t) => t.status === "open").map((t) => t.category)} onSaved={() => void load()} />}
        </section>
      )}
    </>
  );
}

function NewOrder({ objectId, area, taken, onSaved }: { objectId: string; area: string | null; taken: string[]; onSaved: () => void }) {
  const [category, setCategory] = useState<OrderCategory | null>(null);
  const options = (["design", "architecture", "engineering", "works"] as OrderCategory[]).filter((c) => !taken.includes(c));
  if (options.length === 0) return null;
  if (!category)
    return (
      <div className="row">
        {options.map((c) => (
          <button key={c} type="button" className="secondary" onClick={() => setCategory(c)}>
            + {ORDER_CATEGORY_LABELS[c]}
          </button>
        ))}
      </div>
    );
  return (
    <div className="boxed">
      <TaskForm
        objectId={objectId}
        area={area}
        initial={null}
        category={category}
        onSaved={() => {
          setCategory(null);
          onSaved();
        }}
      />
      <button type="button" className="link" onClick={() => setCategory(null)}>
        Отмена
      </button>
    </div>
  );
}

const DEFAULT_TITLES: Record<OrderCategory, string> = {
  repair: "Ремонт квартиры",
  works: "Нужен специалист",
  design: "Дизайн-проект квартиры",
  architecture: "Архитектурный проект и перепланировка",
  engineering: "Проект инженерных систем",
};

function TaskForm({
  objectId,
  area,
  initial,
  category,
  onSaved,
}: {
  objectId: string;
  area: string | null;
  initial: MarketTask | null;
  category: OrderCategory;
  onSaved: (t: MarketTask) => void;
}) {
  const base = DEFAULT_TITLES[category];
  const [title, setTitle] = useState(initial?.title ?? (area ? `${base}, ${Number(area)} м²` : base));
  const [areaHint, setAreaHint] = useState(initial?.area_hint ?? "");
  const [description, setDescription] = useState(initial?.description ?? "");
  const [types, setTypes] = useState<string[]>(initial?.work_types ?? []);
  const [budget, setBudget] = useState(initial?.budget_kop ? String(initial.budget_kop / 100) : "");
  const [start, setStart] = useState(initial?.desired_start ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const id = `mt-${category}`;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const budgetKop = budget.trim() ? parseRub(budget) : null;
    if (budget.trim() && budgetKop === null) {
      setError("Бюджет — сумма в рублях, например 450 000");
      return;
    }
    setBusy(true);
    const body = {
      title,
      area_hint: areaHint,
      description: description || null,
      work_types: types,
      budget_kop: budgetKop,
      desired_start: start || null,
    };
    try {
      onSaved(
        category === "repair"
          ? await api<MarketTask>(`/objects/${objectId}/market-task`, { method: "PUT", body })
          : await api<MarketTask>(`/objects/${objectId}/market-orders`, { method: "POST", body: { ...body, category } }),
      );
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit}>
      <h3>{category === "repair" ? "Заявка для подрядчиков" : ORDER_CATEGORY_LABELS[category]}</h3>
      <p className="muted small">Откликнутся: {ORDER_CATEGORY_HINTS[category].toLowerCase()}.</p>
      <label htmlFor={`${id}-title`}>Что нужно сделать</label>
      <input id={`${id}-title`} value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />
      <label htmlFor={`${id}-area`}>Город и район</label>
      <input id={`${id}-area`} value={areaHint} maxLength={100} onChange={(e) => setAreaHint(e.target.value)} placeholder="Например, Москва, СВАО" />
      <p className="muted small">Точный адрес и телефон исполнитель увидит, только когда вы его выберете.</p>
      <label htmlFor={`${id}-desc`}>Подробнее (необязательно)</label>
      <textarea id={`${id}-desc`} rows={3} maxLength={4000} value={description} onChange={(e) => setDescription(e.target.value)} />
      {category !== "design" && (
        <>
          <span className="field-title">Виды работ</span>
          <WorkTypes value={types} onChange={setTypes} />
        </>
      )}
      <label htmlFor={`${id}-budget`}>Бюджет, ₽ (необязательно)</label>
      <input id={`${id}-budget`} inputMode="numeric" value={budget} onChange={(e) => setBudget(e.target.value)} />
      <label htmlFor={`${id}-start`}>Когда начать (необязательно)</label>
      <input id={`${id}-start`} type="date" value={start} onChange={(e) => setStart(e.target.value)} />
      <ErrorNote text={error} />
      <button type="submit" className="primary" disabled={busy || title.trim().length < 5 || areaHint.trim().length < 2}>
        Опубликовать
      </button>
    </form>
  );
}

function OpenTask({ task, onChanged }: { task: MarketTask; onChanged: () => Promise<void> }) {
  const [error, setError] = useState<string | null>(null);
  const active = task.bids.filter((b) => b.status === "submitted");

  async function act(path: string) {
    setError(null);
    try {
      await api(path, { method: "POST" });
      await onChanged();
    } catch (err) {
      setError(errorText(err));
    }
  }

  return (
    <div>
      <p>
        «{task.title}» опубликован {formatDate(task.created_at)}.{" "}
        {active.length === 0 ? "Откликов пока нет: исполнителям пришло уведомление." : `Откликов: ${active.length}.`}
      </p>
      <ErrorNote text={error} />
      {active.length > 0 && (
        <ul className="list">
          {active.map((b) => (
            <BidRow key={b.id} bid={b} onAccept={() => void act(`/market-bids/${b.id}/accept`)} />
          ))}
        </ul>
      )}
      <button type="button" className="link" onClick={() => void act(`/market-tasks/${task.id}/close`)}>
        Снять заказ
      </button>
    </div>
  );
}

function bidderName(bid: MarketBid): string {
  return bid.contractor?.name ?? bid.designer?.name ?? "исполнителя";
}

function BidRow({ bid, onAccept }: { bid: MarketBid; onAccept: () => void }) {
  const [sure, setSure] = useState(false);
  return (
    <li>
      <div className="grow">
        {bid.contractor && <ContractorSummary c={bid.contractor} />}
        {bid.designer && (
          <div className="contractor">
            {bid.designer.cover_url && (
              // eslint-disable-next-line @next/next/no-img-element
              <img className="contractor-cover" src={bid.designer.cover_url} alt="" loading="lazy" />
            )}
            <div className="grow">
              <Link href={`/designers/${bid.designer.user_id}`}>
                <b>{bid.designer.name}</b>
              </Link>
              <div className="muted small">
                Дизайнер интерьера{bid.designer.city && ` · ${bid.designer.city}`}
                {bid.designer.price_m2_kop && ` · от ${rub(bid.designer.price_m2_kop)} за м²`}
              </div>
              {bid.designer.styles.length > 0 && <div className="muted small">{bid.designer.styles.join(", ")}</div>}
            </div>
          </div>
        )}
        <p>
          <b>{rub(bid.price_kop)}</b> · {bid.days} дн.
          {bid.start_date && ` · начнут ${new Date(bid.start_date).toLocaleDateString("ru-RU")}`}
        </p>
        {bid.message && <p className="pre small">{bid.message}</p>}
        {sure ? (
          <div className="row">
            <button type="button" className="primary" onClick={onAccept}>
              Да, выбрать {bidderName(bid)}
            </button>
            <button type="button" className="link" onClick={() => setSure(false)}>
              Отмена
            </button>
          </div>
        ) : (
          <button type="button" className="secondary" onClick={() => setSure(true)}>
            Выбрать
          </button>
        )}
      </div>
    </li>
  );
}

function SideOrder({
  task,
  owner,
  isCustomer,
  objectId,
  onChanged,
}: {
  task: MarketTask;
  owner: boolean;
  isCustomer: boolean;
  objectId: string;
  onChanged: () => Promise<void>;
}) {
  const [error, setError] = useState<string | null>(null);
  const won = task.bids.find((b) => b.status === "accepted");

  async function done() {
    setError(null);
    try {
      await api(`/market-tasks/${task.id}/done`, { method: "POST" });
      await onChanged();
    } catch (err) {
      setError(errorText(err));
    }
  }

  if (task.status === "closed") return null;
  return (
    <div className="boxed">
      <div className="muted small">{ORDER_CATEGORY_LABELS[task.category]}</div>
      {task.status === "open" && owner ? (
        <OpenTask task={task} onChanged={onChanged} />
      ) : (
        <>
          <b>{task.title}</b>
          {task.executor_name && (
            <p>
              Исполнитель: {task.executor_name}
              {task.executor_phone && (
                <>
                  , телефон <a href={`tel:${task.executor_phone}`}>{formatPhone(task.executor_phone)}</a>
                </>
              )}
              {won && ` · ${rub(won.price_kop)}, ${won.days} дн.`}
            </p>
          )}
          {task.category === "design" && task.status === "awarded" && (
            <p className="small">
              Дизайнер работает в <Link href={`/objects/${objectId}/design`}>дизайн-проекте</Link>: там вы утверждаете проект или просите доработать.
            </p>
          )}
          {task.status === "awarded" && task.category !== "design" && owner && (
            <>
              <p className="muted small">Оплату по этому заказу вы проводите с исполнителем напрямую. Когда работа сдана, отметьте это и оцените исполнителя.</p>
              <button type="button" className="secondary" onClick={() => void done()}>
                Работа сдана
              </button>
            </>
          )}
          {task.status === "done" && isCustomer && won?.org_id && (
            <ReviewForm objectId={objectId} orgId={won.org_id} name={task.executor_name ?? undefined} />
          )}
        </>
      )}
      <ErrorNote text={error} />
    </div>
  );
}

function ReplaceForm({ objectId, onDone }: { objectId: string; onDone: () => Promise<void> }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [mode, setMode] = useState<"market" | "platform">("market");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await api(`/objects/${objectId}/contractor/replace`, { method: "POST", body: { reason, mode } });
      setOpen(false);
      await onDone();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  if (!open)
    return (
      <p>
        <button type="button" className="link" onClick={() => setOpen(true)}>
          Заменить подрядчика
        </button>
      </p>
    );
  return (
    <form onSubmit={submit} className="boxed">
      <h3>Замена подрядчика</h3>
      <ul className="small">
        <li>Принятые и оплаченные этапы остаются за нынешним подрядчиком.</li>
        <li>Начатые, но не принятые этапы вернутся в «готов к работе». Деньги по ним остаются в резерве банка и уйдут новому подрядчику только после приёмки.</li>
        <li>Нынешний подрядчик и его прорабы потеряют доступ к объекту.</li>
      </ul>
      <label htmlFor="rp-reason">Почему меняете</label>
      <textarea id="rp-reason" rows={3} maxLength={2000} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Например, срывают сроки, на объекте никого нет" />
      <span className="field-title">Кто найдёт нового</span>
      <div className="mode-pick" role="radiogroup" aria-label="Как найти нового подрядчика">
        <button type="button" role="radio" aria-checked={mode === "market"} className="mode" onClick={() => setMode("market")}>
          <b>Выберу сам</b>
          <span className="muted small">Опубликую заявку и выберу по откликам.</span>
        </button>
        <button type="button" role="radio" aria-checked={mode === "platform"} className="mode" onClick={() => setMode("platform")}>
          <b>Подберёт платформа</b>
          <span className="muted small">Администратор предложит проверенного подрядчика.</span>
        </button>
      </div>
      <ErrorNote text={error} />
      <div className="row">
        <button type="submit" className="primary" disabled={busy || reason.trim().length < 10}>
          Заменить подрядчика
        </button>
        <button type="button" className="link" onClick={() => setOpen(false)}>
          Отмена
        </button>
      </div>
    </form>
  );
}

function ReviewForm({ objectId, orgId, name }: { objectId: string; orgId?: string; name?: string }) {
  const [mine, setMine] = useState<ContractorReview | null | undefined>(undefined);
  const [rating, setRating] = useState(0);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const query = orgId ? `?org_id=${orgId}` : "";
  const fid = `rv-${orgId ?? "main"}`;
  useEffect(() => {
    api<ContractorReview | null>(`/objects/${objectId}/contractor-review${query}`).then(setMine).catch(() => setMine(null));
  }, [objectId, query]);

  async function send() {
    setError(null);
    try {
      setMine(
        await api<ContractorReview>(`/objects/${objectId}/contractor-review`, {
          method: "POST",
          body: { rating, text: text || null, org_id: orgId ?? null },
        }),
      );
    } catch (err) {
      setError(errorText(err));
    }
  }

  const who = name ? `«${name}»` : "подрядчика";
  if (mine === undefined) return null;
  if (mine)
    return (
      <p>
        Ваша оценка {name ? who : "подрядчику"}: <span className="stars">{"★".repeat(mine.rating)}</span>. Спасибо!
      </p>
    );
  return (
    <div className="boxed">
      <h3>Оцените {who}</h3>
      <div className="row" role="radiogroup" aria-label="Оценка">
        {[1, 2, 3, 4, 5].map((n) => (
          <button key={n} type="button" role="radio" aria-checked={rating === n} className="star-btn" onClick={() => setRating(n)}>
            {n <= rating ? "★" : "☆"}
            <span className="sr-only">{n}</span>
          </button>
        ))}
      </div>
      <label htmlFor={fid}>Отзыв (необязательно)</label>
      <textarea id={fid} rows={3} maxLength={2000} value={text} onChange={(e) => setText(e.target.value)} />
      <ErrorNote text={error} />
      <button type="button" className="primary" disabled={!rating} onClick={() => void send()}>
        Отправить оценку
      </button>
    </div>
  );
}
