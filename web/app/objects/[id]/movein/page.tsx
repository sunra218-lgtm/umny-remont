"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import { api, errorText } from "@/lib/api";
import { useRequireAuth } from "@/lib/auth";
import { parseRub, rub as rubKop } from "@/lib/format";
import type { RepairObject } from "@/lib/types";

import { ErrorNote, Loading, Shell } from "../../../components";
import { roundRub, type Movein, type MoveinInfo, type MoveinItem, type MoveinRoom } from "../../../movein";

/** Рубли без копеек: цены комплекта — ориентир. */
const rub = (kop: number) => rubKop(Math.round(kop / 100) * 100).replace(/,00(?=\D|$)/, "");

const STATE_LABEL: Record<MoveinItem["state"], string> = { proposed: "предложено", approved: "беру", bought: "куплено" };
const TIER_TEXT: Record<string, string> = {
  base: "Недорогие надёжные вещи из массовых магазинов.",
  comfort: "Хорошие материалы и техника среднего класса — выбирают чаще всего.",
  premium: "Дизайнерская мебель и техника премиум-класса, в том числе из каталога «Люкс».",
};

/** «Заезжай и живи»: комплект квартиры по комнатам со сметой и ссылками на партнёров. */
export default function MoveinPage() {
  const { id } = useParams<{ id: string }>();
  const { me, loading } = useRequireAuth();
  const [obj, setObj] = useState<RepairObject | null>(null);
  const [info, setInfo] = useState<MoveinInfo | null>(null);
  const [kit, setKit] = useState<Movein | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [tier, setTier] = useState("comfort");

  const load = useCallback(async () => {
    const k = await api<Movein>(`/objects/${id}/movein`);
    setKit(k);
    if (k.tier) setTier(k.tier);
  }, [id]);

  useEffect(() => {
    if (!me) return;
    (async () => {
      try {
        const [o, i] = await Promise.all([api<RepairObject>(`/objects/${id}`), api<MoveinInfo>("/movein/info"), load()]);
        setObj(o);
        setInfo(i);
      } catch (err) {
        setError(errorText(err));
      }
    })();
  }, [me, id, load]);

  // Пока рисуется картинка комнаты — обновляем раз в 5 секунд.
  const drawing = kit?.rooms.some((r) => r.render && ["queued", "running"].includes(r.render.status));
  useEffect(() => {
    if (!drawing) return;
    const t = setInterval(() => void load().catch(() => undefined), 5000);
    return () => clearInterval(t);
  }, [drawing, load]);

  const run = useCallback(
    async (fn: () => Promise<Movein | void>) => {
      setBusy(true);
      setError(null);
      try {
        const k = await fn();
        if (k) setKit(k);
      } catch (err) {
        setError(errorText(err));
      } finally {
        setBusy(false);
      }
    },
    [],
  );

  if (loading || !me) return <Shell><Loading /></Shell>;
  if (!obj || !info || !kit) return <Shell>{error ? <ErrorNote text={error} /> : <Loading />}</Shell>;

  const back = (
    <p>
      <Link href={`/objects/${id}`}>← К объекту</Link>
    </p>
  );
  if (!kit.enabled) {
    return (
      <Shell>
        {back}
        <h1>Заезжай и живи</h1>
        <p className="card">
          Модуль «Заезжай и живи» на этом объекте выключен. Включить его можно на <Link href={`/objects/${id}`}>странице объекта</Link> в
          блоке «Что делает сервис».
        </p>
      </Shell>
    );
  }

  const build = () => run(() => api<Movein>(`/objects/${id}/movein`, { method: "POST", body: { tier } }));
  const patch = (item: MoveinItem, body: Record<string, unknown>) =>
    run(() => api<Movein>(`/movein/items/${item.id}`, { method: "PUT", body }));
  const remove = (item: MoveinItem) => run(() => api<Movein>(`/movein/items/${item.id}`, { method: "DELETE" }));
  const draw = (room: MoveinRoom) =>
    run(() => api<Movein>(`/objects/${id}/movein/renders`, { method: "POST", body: { room_key: room.key } }));
  const go = (item: MoveinItem) =>
    run(async () => {
      // Окно открываем сразу, иначе браузер посчитает его всплывающим и заблокирует.
      const w = window.open("about:blank", "_blank");
      const { url } = await api<{ url: string }>(`/movein/items/${item.id}/go`, { method: "POST" });
      if (w) {
        w.opener = null;
        w.location.href = url;
      } else window.location.href = url;
    });

  return (
    <Shell wide>
      {back}
      <h1>Заезжай и живи</h1>
      <p className="muted">{obj.address_text}</p>
      <p>
        Всё, чтобы после ремонта сразу заехать: мебель, кухня, техника, свет, шторы, посуда, постельное бельё и полотенца. Комплект
        собран по вашим комнатам{kit.rooms.length ? "" : " из дизайн-проекта (или на типовую квартиру, если проекта нет)"}. Лишнее
        уберите, понравившееся отметьте «Беру».
      </p>
      <ErrorNote text={error} />

      {kit.can_edit && (
        <section className="card">
          <h2>{kit.rooms.length ? "Уровень комплекта" : "Выберите уровень"}</h2>
          <div className="movein-tiers" role="radiogroup" aria-label="Уровень комплекта">
            {Object.entries(info.tiers).map(([key, title]) => (
              <label key={key} className={tier === key ? "boxed movein-tier active" : "boxed movein-tier"}>
                <input type="radio" name="tier" value={key} checked={tier === key} onChange={() => setTier(key)} />
                <b>{title}</b>
                <span className="muted small">{TIER_TEXT[key]}</span>
              </label>
            ))}
          </div>
          <div className="row" style={{ marginTop: 12 }}>
            <button className="primary" disabled={busy || (kit.tier === tier && kit.rooms.length > 0)} onClick={() => void build()}>
              {kit.rooms.length ? "Пересобрать на этом уровне" : "Собрать комплект"}
            </button>
            {kit.rooms.length > 0 && (
              <span className="muted small">Что вы отметили «Беру», купили или добавили сами — останется.</span>
            )}
          </div>
        </section>
      )}

      {kit.rooms.length > 0 && (
        <section className="card">
          <div className="row between">
            <div>
              <h2 style={{ margin: 0 }}>Вся квартира: {roundRub(kit.total_kop)}</h2>
              <p className="muted small" style={{ margin: "4px 0 0" }}>
                Беру: {rub(kit.approved_kop)} · уже куплено: {rub(kit.bought_kop)}. Цены — ориентир, точная цена на сайте магазина.
              </p>
            </div>
            {kit.order ? (
              <Link className="button secondary" href={`/objects/${id}/furniture`}>
                Заказ №{kit.order.number} у менеджера: {kit.order.status_title.toLowerCase()}
              </Link>
            ) : (
              kit.can_edit &&
              kit.manager_order && (
                <button className="secondary" disabled={busy} onClick={() => void run(() => api<Movein>(`/objects/${id}/movein/manager`, { method: "POST" }))}>
                  Передать менеджеру
                </button>
              )
            )}
          </div>
          {!kit.order && kit.can_edit && kit.manager_order && (
            <p className="muted small">
              Менеджер закажет всё отмеченное «Беру» (или весь комплект, если ничего не отмечено), договорится о доставке и сборке и пришлёт
              точную цену на подтверждение.
            </p>
          )}
        </section>
      )}

      {kit.rooms.map((room) => (
        <RoomCard
          key={room.key}
          room={room}
          kit={kit}
          info={info}
          busy={busy}
          onPatch={patch}
          onRemove={remove}
          onGo={go}
          onDraw={draw}
          onAdd={(body) => run(() => api<Movein>(`/objects/${id}/movein/items`, { method: "POST", body: { ...body, room_key: room.key } }))}
        />
      ))}

      {kit.rooms.length > 0 && (
        <p className="muted small">
          Ссылки на магазины — партнёрские (реклама): если вы купите по ним, магазин платит нам комиссию. Для вас цена та же или ниже —
          у некоторых партнёров есть скидка для клиентов moonra.
        </p>
      )}
    </Shell>
  );
}

function RoomCard({
  room,
  kit,
  info,
  busy,
  onPatch,
  onRemove,
  onGo,
  onDraw,
  onAdd,
}: {
  room: MoveinRoom;
  kit: Movein;
  info: MoveinInfo;
  busy: boolean;
  onPatch: (item: MoveinItem, body: Record<string, unknown>) => Promise<void>;
  onRemove: (item: MoveinItem) => Promise<void>;
  onGo: (item: MoveinItem) => Promise<void>;
  onDraw: (room: MoveinRoom) => Promise<void>;
  onAdd: (body: Record<string, unknown>) => Promise<void>;
}) {
  const r = room.render;
  const drawing = r && ["queued", "running"].includes(r.status);
  const canDraw = kit.can_edit && kit.renderer_on && (kit.renders_left === null || kit.renders_left > 0);
  return (
    <section className="card">
      <div className="row between">
        <h2 style={{ margin: 0 }}>{room.name}</h2>
        <b>{roundRub(room.total_kop)}</b>
      </div>
      <div className="movein-room">
        <div className="movein-pic">
          {r?.url ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={r.url} alt={`${room.name} с мебелью`} />
          ) : (
            <div className="movein-pic-empty muted small">
              {drawing
                ? "Рисуем комнату с мебелью, это 1–2 минуты…"
                : r?.status === "failed"
                  ? `Не получилось: ${r.error ?? "попробуйте ещё раз"}`
                  : "Здесь будет комната с вашей отделкой, мебелью и декором."}
            </div>
          )}
          {canDraw && !drawing && (
            <button className="secondary small" disabled={busy} onClick={() => void onDraw(room)} style={{ marginTop: 8 }}>
              {r?.url ? "Нарисовать заново" : "Показать комнату с мебелью"}
            </button>
          )}
          {kit.can_edit && kit.renderer_on && kit.renders_left === 0 && (
            <p className="muted small">Картинки с мебелью закончились — менеджер дорисует по просьбе.</p>
          )}
        </div>
        <ul className="movein-items">
          {room.items.map((it) => (
            <ItemRow key={it.id} item={it} kit={kit} info={info} busy={busy} onPatch={onPatch} onRemove={onRemove} onGo={onGo} />
          ))}
        </ul>
      </div>
      {kit.can_edit && <AddItem info={info} busy={busy} onAdd={onAdd} />}
    </section>
  );
}

function ItemRow({
  item,
  kit,
  info,
  busy,
  onPatch,
  onRemove,
  onGo,
}: {
  item: MoveinItem;
  kit: Movein;
  info: MoveinInfo;
  busy: boolean;
  onPatch: (item: MoveinItem, body: Record<string, unknown>) => Promise<void>;
  onRemove: (item: MoveinItem) => Promise<void>;
  onGo: (item: MoveinItem) => Promise<void>;
}) {
  const others = kit.partners.filter((p) => p.categories.includes(item.category));
  return (
    <li className={`movein-item state-${item.state}`}>
      {item.image_url && (
        // eslint-disable-next-line @next/next/no-img-element
        <img className="movein-thumb" src={item.image_url} alt="" />
      )}
      <div className="movein-item-main">
        <div>
          <b>{item.title}</b>
          {item.qty > 1 && <span> × {item.qty}</span>}
          <span className="muted small"> · {info.categories[item.category] ?? item.category}</span>
          {item.state !== "proposed" && <span className="badge"> {STATE_LABEL[item.state]}</span>}
        </div>
        <div className="small">
          {rub(item.total_kop)}
          {item.qty > 1 && <span className="muted"> ({rub(item.price_kop)} за шт.)</span>}
          {item.source === "lux" && <span className="muted"> · каталог «Люкс», через менеджера</span>}
          {item.partner && <span className="muted"> · {item.partner}</span>}
        </div>
        {item.ad_label && <div className="muted tiny">{item.ad_label}</div>}
        <div className="row" style={{ gap: 6, marginTop: 4 }}>
          {item.has_link && item.state !== "bought" && (
            <button className="secondary small" disabled={busy} onClick={() => void onGo(item)}>
              {item.partner ? `Купить в «${item.partner}»` : "Открыть ссылку"}
            </button>
          )}
          {kit.can_edit && item.state === "proposed" && (
            <button className="secondary small" disabled={busy} onClick={() => void onPatch(item, { state: "approved" })}>
              Беру
            </button>
          )}
          {kit.can_edit && item.state === "approved" && (
            <>
              <button className="secondary small" disabled={busy} onClick={() => void onPatch(item, { state: "bought" })}>
                Купил
              </button>
              <button className="link small" disabled={busy} onClick={() => void onPatch(item, { state: "proposed" })}>
                не беру
              </button>
            </>
          )}
          {kit.can_edit && item.qty > 1 && item.state !== "bought" && (
            <button className="link small" disabled={busy} onClick={() => void onPatch(item, { qty: item.qty - 1 })} aria-label="Меньше">
              −1
            </button>
          )}
          {kit.can_edit && item.state !== "bought" && (
            <button className="link small" disabled={busy} onClick={() => void onPatch(item, { qty: item.qty + 1 })} aria-label="Больше">
              +1
            </button>
          )}
          {kit.can_edit && others.length > 1 && item.state !== "bought" && (
            <select
              aria-label="Магазин"
              className="small"
              value={item.partner_id ?? ""}
              disabled={busy}
              onChange={(e) => void onPatch(item, e.target.value ? { partner_id: e.target.value } : { partner_clear: true })}
            >
              <option value="">без магазина</option>
              {others.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                  {p.perk ? ` — ${p.perk}` : ""}
                </option>
              ))}
            </select>
          )}
          {kit.can_edit && item.state !== "bought" && (
            <button className="link small" disabled={busy} onClick={() => void onRemove(item)}>
              убрать
            </button>
          )}
        </div>
      </div>
    </li>
  );
}

function AddItem({ info, busy, onAdd }: { info: MoveinInfo; busy: boolean; onAdd: (body: Record<string, unknown>) => Promise<void> }) {
  const [open, setOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("furniture");
  const [price, setPrice] = useState("");
  const [link, setLink] = useState("");

  if (!open)
    return (
      <button className="link small" onClick={() => setOpen(true)}>
        + Добавить своё
      </button>
    );

  async function submit(e: FormEvent) {
    e.preventDefault();
    await onAdd({ title, category, price_kop: parseRub(price) ?? 0, link: link.trim() || null });
    setTitle("");
    setPrice("");
    setLink("");
    setOpen(false);
  }

  return (
    <form className="grid2 boxed" onSubmit={submit} style={{ marginTop: 8 }}>
      <div>
        <label htmlFor="mi-title">Что добавить</label>
        <input id="mi-title" value={title} onChange={(e) => setTitle(e.target.value)} required minLength={2} maxLength={300} />
      </div>
      <div>
        <label htmlFor="mi-cat">Категория</label>
        <select id="mi-cat" value={category} onChange={(e) => setCategory(e.target.value)}>
          {Object.entries(info.categories).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
      </div>
      <div>
        <label htmlFor="mi-price">Цена, ₽</label>
        <input id="mi-price" inputMode="decimal" value={price} onChange={(e) => setPrice(e.target.value)} />
      </div>
      <div>
        <label htmlFor="mi-link">Ссылка на товар</label>
        <input id="mi-link" type="url" value={link} onChange={(e) => setLink(e.target.value)} placeholder="https://" />
      </div>
      <div className="row" style={{ gridColumn: "1 / -1" }}>
        <button type="submit" className="primary small" disabled={busy}>
          Добавить
        </button>
        <button type="button" className="link small" onClick={() => setOpen(false)}>
          Отмена
        </button>
      </div>
    </form>
  );
}
