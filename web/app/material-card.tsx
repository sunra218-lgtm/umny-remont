"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import { formatDate, qty, rub } from "@/lib/format";

import type { DesignEstimate, DesignInfo, DesignLine, DesignMaterial, DesignProject, DesignRoom, DoorOpts } from "./design";

/** Позиция дизайна: комната и что в ней (пол, стены, дверь…). */
export type SlotRef = { room: string; slot: string };

const SHOWN = 24;

/** Все позиции проекта по порядку комнат — для счётчика и «к следующему». */
export function allSlots(project: DesignProject, info: DesignInfo): SlotRef[] {
  const out: SlotRef[] = [];
  for (const room of project.rooms) {
    for (const slot of Object.keys(info.room_slots[room.type] ?? {})) {
      if (project.selections[room.key]?.[slot]) out.push({ room: room.key, slot });
    }
  }
  return out;
}

export function isApproved(project: DesignProject, ref: SlotRef): boolean {
  return (project.approved[ref.room] ?? []).includes(ref.slot);
}

/** Сколько утверждено: «12 из 30». */
export function ApprovalBar({
  project,
  info,
  busy,
  onApproveAll,
}: {
  project: DesignProject;
  info: DesignInfo;
  busy: boolean;
  onApproveAll: () => void;
}) {
  const slots = allSlots(project, info);
  const done = slots.filter((s) => isApproved(project, s)).length;
  const left = slots.length - done;
  return (
    <div className="approval-bar">
      <div>
        <b>
          Утверждено {done} из {slots.length}
        </b>
        <span className="muted small">
          {left === 0
            ? " · всё выбрано, можно собирать смету"
            : " · откройте позицию, посмотрите товар и варианты, утвердите или замените"}
        </span>
        <div className="approval-meter" aria-hidden="true">
          <span style={{ width: `${slots.length ? (done / slots.length) * 100 : 0}%` }} />
        </div>
      </div>
      {project.can_edit && left > 0 && (
        <button type="button" className="secondary small" disabled={busy} onClick={onApproveAll}>
          Утвердить всё как подобрано
        </button>
      )}
    </div>
  );
}

function Thumb({ m, big }: { m: DesignMaterial | undefined; big?: boolean }) {
  const cls = big ? "mat-photo" : "mat-thumb";
  if (m?.image_url) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img className={cls} src={m.image_url} alt="" loading="lazy" referrerPolicy="no-referrer" />;
  }
  return <span className={cls} style={{ background: m?.color ?? "transparent" }} aria-hidden="true" />;
}

function doorWarn(m: DesignMaterial | undefined, opts: DoorOpts | undefined): string | null {
  if (!m || m.kind !== "door" || !opts || m.door_widths.length === 0) return null;
  return m.door_widths.includes(opts.width) ? null : `Этой двери нет шириной ${opts.width} см`;
}

/** Строки «что нужно» в комнате: что предложено, цена, утверждено или нет. */
export function SlotList({
  room,
  info,
  project,
  byId,
  busy,
  onOpen,
  onApprove,
}: {
  room: DesignRoom;
  info: DesignInfo;
  project: DesignProject;
  byId: Map<string, DesignMaterial>;
  busy: boolean;
  onOpen: (ref: SlotRef) => void;
  onApprove: (room: string, slot: string | null) => void;
}) {
  const slots = Object.keys(info.room_slots[room.type] ?? {});
  const sel = project.selections[room.key] ?? {};
  const approval = info.pick.approval;
  const pending = approval ? slots.filter((s) => sel[s] && !isApproved(project, { room: room.key, slot: s })) : [];
  return (
    <>
      <ul className="pick-list">
        {slots.map((slot) => {
          const m = sel[slot] ? byId.get(sel[slot]) : undefined;
          const ok = isApproved(project, { room: room.key, slot });
          const gone = project.unavailable.includes(`${room.key}:${slot}`);
          const door = slot === "door" ? project.door_opts[room.key] : undefined;
          const warn = doorWarn(m, door);
          return (
            <li key={slot} className={!approval ? "plain" : ok ? "approved" : ""}>
              <button type="button" className="pick-open" onClick={() => onOpen({ room: room.key, slot })}>
                <Thumb m={m} />
                <span className="pick-text">
                  <span className="pick-slot">
                    {info.slots[slot]}
                    {door && ` · ${door.width} см`}
                    {(project.pinned[room.key] ?? []).includes(slot) && <span className="badge">ваш выбор</span>}
                  </span>
                  <span className="pick-title">{m ? m.title : "Нет подходящего в каталоге"}</span>
                  {m && (
                    <span className="muted small">
                      {rub(m.price_kop)}/{m.unit}
                      {m.store_title && ` · ${m.store_title}`}
                      {m.vendor_code && ` · арт. ${m.vendor_code}`}
                    </span>
                  )}
                </span>
              </button>
              <span className="pick-status">
                {gone ? (
                  <span className="badge warn">нет в продаже</span>
                ) : warn ? (
                  <span className="badge warn">{warn}</span>
                ) : !approval ? null : ok ? (
                  <span className="badge">✓ утверждено</span>
                ) : m ? (
                  <span className="badge wait">ждёт решения</span>
                ) : null}
                {approval && project.can_edit && m && !ok && !gone && (
                  <button type="button" className="small primary" disabled={busy} onClick={() => onApprove(room.key, slot)}>
                    Утвердить
                  </button>
                )}
                <button type="button" className="small secondary" onClick={() => onOpen({ room: room.key, slot })}>
                  Варианты
                </button>
              </span>
            </li>
          );
        })}
      </ul>
      {project.can_edit && pending.length > 1 && (
        <p className="small">
          <button type="button" className="link" disabled={busy} onClick={() => onApprove(room.key, null)}>
            Утвердить всё в комнате ({pending.length})
          </button>
        </p>
      )}
    </>
  );
}

type Sort = "cheap" | "expensive";

/** Карточка позиции: товар крупно, характеристики, сколько нужно в комнату, варианты на замену. */
export function MaterialDialog({
  at,
  info,
  project,
  catalog,
  byId,
  estimate,
  busy,
  onClose,
  onNavigate,
  onChoose,
  onApprove,
  onDoor,
}: {
  at: SlotRef | null;
  info: DesignInfo;
  project: DesignProject;
  catalog: DesignMaterial[];
  byId: Map<string, DesignMaterial>;
  estimate: DesignEstimate | null;
  busy: boolean;
  onClose: () => void;
  onNavigate: (ref: SlotRef) => void;
  onChoose: (ref: SlotRef, materialId: string | null, approve: boolean) => Promise<void>;
  onApprove: (ref: SlotRef, approved: boolean) => Promise<void>;
  onDoor: (room: string, opts: Omit<DoorOpts, "set">) => Promise<void>;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const top = useRef<HTMLDivElement>(null);
  const [viewId, setViewId] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [onlyStyle, setOnlyStyle] = useState(true);
  const [onlyStock, setOnlyStock] = useState(false);
  const [fitsDoor, setFitsDoor] = useState(true);
  const [color, setColor] = useState<string | null>(null);
  const [store, setStore] = useState("");
  const [brand, setBrand] = useState("");
  const [maxRub, setMaxRub] = useState("");
  const [sort, setSort] = useState<Sort>("cheap");
  const [shown, setShown] = useState(SHOWN);

  const room = at ? project.rooms.find((r) => r.key === at.room) : undefined;
  const currentId = at ? project.selections[at.room]?.[at.slot] : undefined;
  const current = currentId ? byId.get(currentId) : undefined;
  const viewed = (viewId && byId.get(viewId)) || current;
  const isCurrent = !viewed || viewed.id === current?.id;
  const door = at?.slot === "door" ? project.door_opts[at.room] : undefined;
  const kinds = useMemo(() => (room && at ? (info.room_slots[room.type]?.[at.slot] ?? []) : []), [room, at, info]);
  const options = useMemo(() => catalog.filter((m) => kinds.includes(m.kind)), [catalog, kinds]);

  // Новая позиция — сначала показываем то, что предложено, фильтры сначала.
  const key = at ? `${at.room}:${at.slot}` : "";
  useEffect(() => {
    setViewId(null);
    setQ("");
    setColor(null);
    setStore("");
    setBrand("");
    setMaxRub("");
    setShown(SHOWN);
    top.current?.scrollIntoView({ block: "start" });
  }, [key]);

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (at && !d.open) d.showModal();
    if (!at && d.open) d.close();
  }, [at]);

  const list = useMemo(() => {
    const words = q.toLowerCase().split(/\s+/).filter(Boolean);
    const max = Number(maxRub.replace(/\s/g, "").replace(",", ".")) || 0;
    const out = options
      .filter((m) => m.id !== current?.id)
      .filter((m) => !onlyStyle || m.styles.includes(project.style))
      .filter((m) => !onlyStock || m.in_stock)
      .filter((m) => !door || !fitsDoor || m.door_widths.length === 0 || m.door_widths.includes(door.width))
      .filter((m) => !color || m.color.toLowerCase() === color)
      .filter((m) => !store || (m.store_title ?? "Каталог платформы") === store)
      .filter((m) => !brand || m.brand === brand)
      .filter((m) => !max || m.price_kop <= max * 100)
      .filter((m) =>
        words.every((w) =>
          `${m.title} ${m.brand ?? ""} ${m.store_title ?? ""} ${m.vendor_code ?? ""} ${Object.values(m.specs).join(" ")}`
            .toLowerCase()
            .includes(w),
        ),
      );
    out.sort((a, b) => (sort === "cheap" ? a.price_kop - b.price_kop : b.price_kop - a.price_kop));
    return out.sort((a, b) => Number(b.in_stock) - Number(a.in_stock));
  }, [options, current, onlyStyle, onlyStock, fitsDoor, door, color, store, brand, maxRub, q, sort, project.style]);

  const colors = useMemo(() => [...new Set(options.map((m) => m.color.toLowerCase()))].slice(0, 14), [options]);
  const stores = useMemo(() => [...new Set(options.map((m) => m.store_title ?? "Каталог платформы"))].sort(), [options]);
  const brands = useMemo(
    () => [...new Set(options.map((m) => m.brand).filter((b): b is string => !!b))].sort(),
    [options],
  );

  const lines: DesignLine[] = useMemo(
    () =>
      at && estimate
        ? estimate.lines.filter((l) => l.room_key === at.room && l.slot === at.slot && l.kind === "material")
        : [],
    [estimate, at],
  );
  const main = lines.find((l) => l.material_id === current?.id);

  const approval = info.pick.approval;
  const ok = approval && at ? isApproved(project, at) : false;
  const order = allSlots(project, info);
  const idx = at ? order.findIndex((s) => s.room === at.room && s.slot === at.slot) : -1;
  const nextPending = approval
    ? order.slice(idx + 1).concat(order.slice(0, Math.max(idx, 0))).find((s) => !isApproved(project, s))
    : undefined;

  function view(id: string | null) {
    setViewId(id);
    top.current?.scrollIntoView({ block: "start", behavior: "smooth" });
  }

  async function approveAndNext() {
    if (!at) return;
    await onApprove(at, true);
    if (nextPending) onNavigate(nextPending);
    else onClose();
  }

  return (
    <dialog
      ref={ref}
      className="mat-dialog"
      aria-labelledby="mat-dialog-title"
      onClose={onClose}
      onClick={(e) => {
        if (e.target === ref.current) onClose(); // клик мимо окна
      }}
    >
      {at && room && (
        <div className="md-wrap">
          <header className="md-head">
            <h2 id="mat-dialog-title">
              {room.name}: {info.slots[at.slot]?.toLowerCase()}
              {ok && isCurrent && <span className="badge">✓ утверждено</span>}
            </h2>
            <button type="button" className="secondary small" onClick={onClose} aria-label="Закрыть">
              ✕
            </button>
          </header>
          <div className="md-body">
            <div ref={top} />
            {!isCurrent && (
              <p className="note-warn small">
                Вы смотрите вариант на замену. Сейчас предложено: «{current?.title ?? "—"}».{" "}
                <button type="button" className="link" onClick={() => view(null)}>
                  Вернуться к предложенному
                </button>
              </p>
            )}
            {viewed ? (
              <Product
                m={viewed}
                compareTo={isCurrent ? undefined : current}
                lines={isCurrent ? lines : []}
                main={main}
                current={current}
                door={door}
                info={info}
              />
            ) : (
              <p className="muted">В каталоге пока нет подходящего товара. Выберите из вариантов ниже.</p>
            )}

            {door && isCurrent && (
              <DoorPanel
                key={`${at.room}-${door.width}-${door.side}-${door.extension}`}
                opts={door}
                info={info}
                m={current}
                canEdit={project.can_edit}
                busy={busy}
                onSave={(o) => onDoor(at.room, o)}
              />
            )}

            <section className="md-alts" aria-label="Другие варианты">
              <h3>
                Другие варианты <span className="muted small">{list.length}</span>
              </h3>
              <div className="md-filters">
                <input
                  type="search"
                  aria-label="Поиск по вариантам"
                  placeholder="Поиск: дуб, Tarkett, артикул"
                  value={q}
                  onChange={(e) => {
                    setQ(e.target.value);
                    setShown(SHOWN);
                  }}
                />
                <label className="md-field">
                  <span className="small muted">Цена до, ₽/{viewed?.unit ?? "ед."}</span>
                  <input inputMode="decimal" value={maxRub} onChange={(e) => setMaxRub(e.target.value)} />
                </label>
                <label className="md-field">
                  <span className="small muted">Порядок</span>
                  <select value={sort} onChange={(e) => setSort(e.target.value as Sort)}>
                    <option value="cheap">Сначала дешевле</option>
                    <option value="expensive">Сначала дороже</option>
                  </select>
                </label>
                {stores.length > 1 && (
                  <label className="md-field">
                    <span className="small muted">Магазин</span>
                    <select value={store} onChange={(e) => setStore(e.target.value)}>
                      <option value="">Все</option>
                      {stores.map((s) => (
                        <option key={s}>{s}</option>
                      ))}
                    </select>
                  </label>
                )}
                {brands.length > 1 && (
                  <label className="md-field">
                    <span className="small muted">Бренд</span>
                    <select value={brand} onChange={(e) => setBrand(e.target.value)}>
                      <option value="">Все</option>
                      {brands.map((b) => (
                        <option key={b}>{b}</option>
                      ))}
                    </select>
                  </label>
                )}
              </div>
              <div className="row md-checks">
                <label className="check">
                  <input type="checkbox" checked={onlyStyle} onChange={(e) => setOnlyStyle(e.target.checked)} />
                  Только в стиле
                </label>
                <label className="check">
                  <input type="checkbox" checked={onlyStock} onChange={(e) => setOnlyStock(e.target.checked)} />
                  Только в наличии
                </label>
                {door && (
                  <label className="check">
                    <input type="checkbox" checked={fitsDoor} onChange={(e) => setFitsDoor(e.target.checked)} />
                    Есть шириной {door.width} см
                  </label>
                )}
              </div>
              {colors.length > 1 && (
                <div className="md-colors" role="group" aria-label="Цвет">
                  <button
                    type="button"
                    className={`chip${color === null ? " on" : ""}`}
                    aria-pressed={color === null}
                    onClick={() => setColor(null)}
                  >
                    Все цвета
                  </button>
                  {colors.map((c) => (
                    <button
                      key={c}
                      type="button"
                      className={`md-color${color === c ? " on" : ""}`}
                      style={{ background: c }}
                      aria-pressed={color === c}
                      aria-label={`Цвет ${c}`}
                      title={c}
                      onClick={() => setColor(color === c ? null : c)}
                    />
                  ))}
                </div>
              )}
              {list.length === 0 ? (
                <p className="muted small">
                  Ничего не нашли.
                  {onlyStyle ? " Снимите галочку «Только в стиле»." : " Уберите часть фильтров."}
                </p>
              ) : (
                <ul className="md-grid">
                  {list.slice(0, shown).map((m) => {
                    const diff = current && current.unit === m.unit ? m.price_kop - current.price_kop : null;
                    return (
                      <li key={m.id} className={viewed?.id === m.id ? "on" : ""}>
                        <button type="button" className="md-alt" onClick={() => view(m.id)}>
                          <Thumb m={m} big />
                          <span className="md-alt-title">{m.title}</span>
                          <span className="small">
                            <b>
                              {rub(m.price_kop)}/{m.unit}
                            </b>
                            {diff !== null && diff !== 0 && (
                              <span className={diff > 0 ? "muted" : "ok"}>
                                {" "}
                                ({diff > 0 ? "+" : "−"}
                                {rub(Math.abs(diff))})
                              </span>
                            )}
                          </span>
                          <span className="muted small">
                            {m.store_title ?? "Каталог платформы"}
                            {!m.styles.includes(project.style) && " · другой стиль"}
                          </span>
                          {!m.in_stock && <span className="badge warn">нет в наличии</span>}
                        </button>
                      </li>
                    );
                  })}
                </ul>
              )}
              {list.length > shown && (
                <p>
                  <button type="button" className="secondary small" onClick={() => setShown(shown + SHOWN)}>
                    Показать ещё ({list.length - shown})
                  </button>
                </p>
              )}
            </section>
          </div>
          {project.can_edit && (
            <footer className="md-foot">
              {isCurrent ? (
                <>
                  {ok ? (
                    <>
                      <span className="ok">✓ Утверждено</span>
                      <button type="button" className="link" disabled={busy} onClick={() => void onApprove(at, false)}>
                        Снять утверждение
                      </button>
                    </>
                  ) : (
                    approval &&
                    current &&
                    !project.unavailable.includes(`${at.room}:${at.slot}`) && (
                      <button type="button" className="primary" disabled={busy} onClick={() => void approveAndNext()}>
                        {nextPending ? "Утвердить и дальше →" : "Утвердить"}
                      </button>
                    )
                  )}
                  {(project.pinned[at.room] ?? []).includes(at.slot) && (
                    <button
                      type="button"
                      className="link"
                      disabled={busy}
                      onClick={() => void onChoose(at, null, false)}
                    >
                      Вернуть подбор по стилю
                    </button>
                  )}
                  {ok && nextPending && (
                    <button type="button" className="secondary" onClick={() => onNavigate(nextPending)}>
                      К следующей позиции →
                    </button>
                  )}
                </>
              ) : (
                viewed && (
                  <>
                    {approval && (
                      <button
                        type="button"
                        className="primary"
                        disabled={busy}
                        onClick={() => void onChoose(at, viewed.id, true).then(() => view(null))}
                      >
                        Выбрать и утвердить
                      </button>
                    )}
                    <button
                      type="button"
                      className={approval ? "secondary" : "primary"}
                      disabled={busy}
                      onClick={() => void onChoose(at, viewed.id, false).then(() => view(null))}
                    >
                      {approval ? "Выбрать, решу позже" : "Выбрать этот"}
                    </button>
                    <button type="button" className="link" onClick={() => view(null)}>
                      Оставить предложенное
                    </button>
                  </>
                )
              )}
            </footer>
          )}
        </div>
      )}
    </dialog>
  );
}

/** Товар крупно: фото, цена, магазин, артикул, сколько нужно в комнату, характеристики. */
function Product({
  m,
  compareTo,
  lines,
  main,
  current,
  door,
  info,
}: {
  m: DesignMaterial;
  compareTo?: DesignMaterial;
  lines: DesignLine[];
  main?: DesignLine;
  current?: DesignMaterial;
  door?: DoorOpts;
  info: DesignInfo;
}) {
  const pics = m.images.length ? m.images : m.image_url ? [m.image_url] : [];
  const [pic, setPic] = useState(0);
  useEffect(() => setPic(0), [m.id]);
  const warn = doorWarn(m, door);
  const diff = compareTo && compareTo.unit === m.unit ? m.price_kop - compareTo.price_kop : null;
  // Сколько это стоило бы в этой комнате: та же площадь, целые упаковки варианта.
  let estimateAlt: number | null = null;
  if (compareTo && main && current && current.rate > 0) {
    const need = (main.qty / current.rate) * m.rate;
    const packs = m.pack_size ? Math.ceil(need / m.pack_size - 1e-9) : null;
    const billed = packs ? packs * m.pack_size : need;
    estimateAlt = Math.round(billed * m.price_kop);
  }
  const specs = Object.entries(m.specs);
  return (
    <article className="md-product">
      <div className="md-gallery">
        {pics.length ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img className="mat-photo" src={pics[pic]} alt={m.title} referrerPolicy="no-referrer" />
        ) : (
          <div className="mat-photo md-nophoto" style={{ background: m.color }}>
            <span>Фото пока нет — показываем цвет</span>
          </div>
        )}
        {pics.length > 1 && (
          <div className="md-thumbs">
            {pics.map((u, i) => (
              <button
                key={u}
                type="button"
                className={i === pic ? "on" : ""}
                aria-label={`Фото ${i + 1}`}
                aria-pressed={i === pic}
                onClick={() => setPic(i)}
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={u} alt="" referrerPolicy="no-referrer" loading="lazy" />
              </button>
            ))}
          </div>
        )}
      </div>
      <div className="md-info">
        <h3 className="md-title">{m.title}</h3>
        <p className="md-price">
          {rub(m.price_kop)}
          <span className="muted small">/{m.unit}</span>
          {diff !== null && diff !== 0 && (
            <span className={`small ${diff > 0 ? "muted" : "ok"}`}>
              {" "}
              {diff > 0 ? "дороже на " : "дешевле на "}
              {rub(Math.abs(diff))}
            </span>
          )}
        </p>
        <dl className="md-facts">
          {m.vendor_code && (
            <>
              <dt>Артикул</dt>
              <dd>{m.vendor_code}</dd>
            </>
          )}
          <dt>Магазин</dt>
          <dd>{m.store_title ?? "Каталог платформы"}</dd>
          {m.brand && (
            <>
              <dt>Бренд</dt>
              <dd>{m.brand}</dd>
            </>
          )}
          {m.pack_title && m.pack_size !== 1 && (
            <>
              <dt>Продаётся</dt>
              <dd>{m.pack_title}</dd>
            </>
          )}
          <dt>Наличие</dt>
          <dd>{m.in_stock ? "в наличии" : <span className="badge warn">нет в наличии</span>}</dd>
          {m.price_updated_at && (
            <>
              <dt>Цена на</dt>
              <dd>{formatDate(m.price_updated_at)}</dd>
            </>
          )}
          {m.kind === "door" && m.door_widths.length > 0 && (
            <>
              <dt>Ширина полотна</dt>
              <dd>{m.door_widths.join(", ")} см</dd>
            </>
          )}
        </dl>
        {warn && <p className="note-warn small">{warn}. Выберите другую ширину проёма ниже или другую дверь.</p>}
        {lines.length > 0 && (
          <div className="md-room">
            <b className="small">В эту комнату</b>
            <ul>
              {lines.map((l) => (
                <li key={l.title}>
                  <span>
                    {l.material_id ? (m.kind === "door" ? "Полотно" : "Материал") : l.title.replace(/, \d+ см$/, "")}
                    {l.packs ? `: ${l.packs} × ${l.pack_title ?? "уп."}` : `: ${qty(l.billed_qty ?? l.qty)} ${l.unit}`}
                  </span>
                  <b>{rub(l.total_kop)}</b>
                </li>
              ))}
              {m.kind === "door" &&
                info.pick.door_kit &&
                m.kit_included.map((k) => (
                  <li key={k} className="muted">
                    <span>{info.door_kit[k]?.replace(/ \(.*\)$/, "")}</span>
                    <span>входит в дверь</span>
                  </li>
                ))}
            </ul>
            {main?.packs && main.unit !== "шт" ? (
              <p className="muted small">
                Нужно {qty(main.qty)} {main.unit} с запасом на подрезку, покупаем целыми упаковками.
              </p>
            ) : null}
          </div>
        )}
        {estimateAlt !== null && main && (
          <p className="small">
            В эту комнату ≈ <b>{rub(estimateAlt)}</b>{" "}
            <span className="muted">(сейчас {rub(main.total_kop)})</span>
          </p>
        )}
        {m.url && (
          <p className="small">
            <a href={m.url} target="_blank" rel="noreferrer noopener">
              Открыть на сайте магазина ↗
            </a>
          </p>
        )}
      </div>
      {(specs.length > 0 || m.description) && (
        <div className="md-specs">
          {specs.length > 0 && (
            <>
              <h3>Характеристики</h3>
              <dl className="md-facts">
                {specs.map(([k, v]) => (
                  <div key={k} className="md-fact">
                    <dt>{k}</dt>
                    <dd>{v}</dd>
                  </div>
                ))}
              </dl>
            </>
          )}
          {m.description && <p className="small">{m.description}</p>}
        </div>
      )}
    </article>
  );
}

/** Дверь в комнате: ширина проёма, открывание, доборы — и что докупаем к полотну. */
function DoorPanel({
  opts,
  info,
  m,
  canEdit,
  busy,
  onSave,
}: {
  opts: DoorOpts;
  info: DesignInfo;
  m: DesignMaterial | undefined;
  canEdit: boolean;
  busy: boolean;
  onSave: (o: Omit<DoorOpts, "set">) => Promise<void>;
}) {
  const [width, setWidth] = useState(opts.width);
  const [side, setSide] = useState<string | null>(opts.side);
  const [extension, setExtension] = useState(opts.extension);
  const dirty = width !== opts.width || side !== opts.side || extension !== opts.extension;
  return (
    <section className="md-door boxed">
      <h3>Размер и открывание</h3>
      {!opts.set && (
        <p className="muted small">
          Пока стоит типовой размер. Точный размер проёма подтвердит замерщик: если не знаете — оставьте как есть.
        </p>
      )}
      <fieldset disabled={!canEdit || busy}>
        <p className="small md-label">Ширина полотна</p>
        <div className="row" role="radiogroup" aria-label="Ширина полотна">
          {info.door_widths.map((w) => {
            const no = !!m && m.door_widths.length > 0 && !m.door_widths.includes(w);
            return (
              <label key={w} className={`chip${width === w ? " on" : ""}`} title={no ? "Этой двери нет в такой ширине" : undefined}>
                <input type="radio" name="door-width" checked={width === w} onChange={() => setWidth(w)} />
                {w} см{no ? " ·нет" : ""}
              </label>
            );
          })}
        </div>
        <p className="small md-label">Открывание</p>
        <div className="row" role="radiogroup" aria-label="Открывание">
          {[...Object.entries(info.door_sides), ["", "уточнит замерщик"]].map(([k, t]) => (
            <label key={k} className={`chip${(side ?? "") === k ? " on" : ""}`}>
              <input type="radio" name="door-side" checked={(side ?? "") === k} onChange={() => setSide(k || null)} />
              {t}
            </label>
          ))}
        </div>
        <label className="check">
          <input type="checkbox" checked={extension} onChange={(e) => setExtension(e.target.checked)} />
          Нужны доборы (стена толще коробки, обычно больше 7 см)
        </label>
      </fieldset>
      {canEdit && dirty && (
        <p>
          <button type="button" className="primary small" disabled={busy} onClick={() => void onSave({ width, side, extension })}>
            Сохранить размер двери
          </button>
        </p>
      )}
      <p className="muted small">
        К полотну считаем:{" "}
        {Object.entries(info.door_kit)
          .filter(([k]) => k !== "extension" || extension)
          .map(([k, t]) => `${t.replace(/ \(.*\)$/, "").toLowerCase()}${m?.kit_included.includes(k) ? " (уже в комплекте)" : ""}`)
          .join(", ")}
        .
      </p>
    </section>
  );
}
